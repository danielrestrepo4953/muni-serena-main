import unicodedata

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from gestion_institucional.delegados import actualizar_titular, validar_delegados_legacy
from gestion_institucional.models import Delegacion
from loginApp.models import SecurityProfile
from rolCRUDApp.models import UserRole, rol
from rolCRUDApp.permisos import roles_asignables
from sgr_project.crypto import huella_rut
from sgr_project.forms import SgrForm
from sgr_project.validators import es_cargo_alcalde, validar_correo, validar_nombre, validar_rut

User = get_user_model()


def _base_username(nombre, apellido):
    base = f'{nombre or ""} {apellido or ""}'.strip()
    base = unicodedata.normalize('NFKD', base).encode('ascii', 'ignore').decode()
    base = ''.join(ch for ch in base if ch.isalnum()).lower()
    base = base.lstrip('0123456789')[:30]
    return base or 'usuario'


def generar_username_unico(nombre, apellido):
    base = _base_username(nombre, apellido)
    username = base
    contador = 1
    while User.objects.filter(username__iexact=username).exists():
        contador += 1
        username = f'{base}{contador}'
    return username


class CuentaForm(SgrForm):
    email = forms.EmailField(
        label='Correo electrónico',
        validators=[validar_correo],
        widget=forms.EmailInput(attrs={'class': 'form-control'}),
    )
    first_name = forms.CharField(
        label='Nombre', required=True,
        validators=[validar_nombre],
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    last_name = forms.CharField(
        label='Apellido paterno', required=True,
        validators=[validar_nombre],
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    roles = forms.ModelChoiceField(
        label='Rol',
        queryset=rol.objects.filter(estado=True),
        required=True,
        empty_label='Seleccione un rol',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    delegacion = forms.ModelChoiceField(
        label='Delegación',
        queryset=Delegacion.objects.filter(activo=True),
        required=False,
        empty_label='Sin delegación',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    rut = forms.CharField(
        label='RUT institucional',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '12.345.678-9'}),
    )
    is_active = forms.BooleanField(label='Cuenta activa', required=False, initial=True)

    def __init__(self, *args, user=None, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance = user
        self.actor = actor
        if actor is not None:
            self.fields['roles'].queryset = roles_asignables(actor)
        if user is not None:
            self.fields['email'].initial = user.email
            self.fields['first_name'].initial = user.first_name
            self.fields['last_name'].initial = user.last_name
            self.fields['is_active'].initial = user.is_active
            self.fields['roles'].initial = user.asignaciones_roles.values_list(
                'rol_id', flat=True
            ).first()
            perfil_seguridad = getattr(user, 'security_profile', None)
            if perfil_seguridad is not None:
                self.fields['delegacion'].initial = perfil_seguridad.delegacion_id
                self.fields['rut'].initial = perfil_seguridad.rut

    def clean_rut(self):
        rut = (self.cleaned_data.get('rut') or '').strip()
        if not rut:
            return ''
        validar_rut(rut)
        perfil_actual = getattr(self.instance, 'security_profile', None) if self.instance is not None else None
        repetidos = SecurityProfile.objects.filter(rut_hash=huella_rut(rut))
        if perfil_actual is not None:
            repetidos = repetidos.exclude(pk=perfil_actual.pk)
        if repetidos.exists():
            raise ValidationError('Ese RUT ya está registrado en otra cuenta.')
        return rut

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        qs = User.objects.filter(email__iexact=email)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError('Ese correo ya está registrado en otra cuenta.')
        return email

    def clean(self):
        datos = super().clean()
        rol_elegido = datos.get('roles')
        if (
            datos.get('delegacion') is None
            and rol_elegido is not None
            and not es_cargo_alcalde(rol_elegido.nombre)
        ):
            self.add_error(
                'delegacion',
                'Asigna una delegación a la cuenta. Solo el Alcalde puede quedar sin delegación.',
            )
        delegacion = datos.get('delegacion')
        if delegacion and rol_elegido and rol_elegido.funcion_institucional == 'delegado' and datos.get('is_active', True):
            try:
                validar_delegados_legacy(delegacion, self.instance.pk if self.instance else None)
            except ValidationError as error:
                self.add_error('delegacion', error)
        return datos

    @transaction.atomic
    def save(self):
        from loginApp.security import generar_password_temporal

        data = self.cleaned_data
        user = self.instance if self.instance is not None else User()
        es_nueva = user.pk is None
        delegaciones = {d.pk: d for d in Delegacion.objects.select_for_update().order_by('pk')}
        destino = data.get('delegacion')
        destino = delegaciones[destino.pk] if destino else None
        es_delegado = data['roles'].funcion_institucional == 'delegado' and data.get('is_active', True)
        if es_delegado:
            validar_delegados_legacy(destino, user.pk)
        perfil_previo = getattr(user, 'security_profile', None) if user.pk else None
        delegacion_anterior = perfil_previo.delegacion_id if perfil_previo else None
        if es_nueva:
            user.username = generar_username_unico(
                data.get('first_name', ''), data.get('last_name', ''),
            )
        user.email = data['email']
        user.first_name = data.get('first_name', '')
        user.last_name = data.get('last_name', '')
        user.is_active = data.get('is_active', True)
        self.password_generada = None
        if es_nueva:
            self.password_generada = generar_password_temporal()
            user.set_password(self.password_generada)
        user.save()

        rol_elegido = data['roles']
        actuales = set(user.asignaciones_roles.values_list('rol_id', flat=True))
        UserRole.objects.filter(user=user).exclude(rol=rol_elegido).delete()
        if rol_elegido.pk not in actuales:
            UserRole.objects.create(user=user, rol=rol_elegido, asignado_por=self.actor)

        perfil, _ = SecurityProfile.objects.get_or_create(user=user)
        actualizar_titular(user, destino if es_delegado else None)
        perfil.delegacion = destino
        perfil.rut = data.get('rut', '')
        if es_nueva:
            perfil.correo_verificado = True
            # La contraseña generada es temporal: el primer acceso obliga a cambiarla.
            perfil.debe_cambiar_contrasena = True
        perfil.save()
        if perfil.delegacion_id:
            perfil.delegaciones_autorizadas.set([perfil.delegacion_id])
        else:
            perfil.delegaciones_autorizadas.clear()

        # La ficha de desempeño sigue a la cuenta: así las fichas personales
        # coinciden con los usuarios reales del sistema (RF-008).
        from ficha_desempeno.models import Funcionario
        from catalogosApp.models import Cargo

        cargo_ref = Cargo.objects.filter(nombre__iexact=rol_elegido.nombre).first()
        funcionario, _ = Funcionario.objects.update_or_create(
            cuenta=user,
            defaults={
                'nombre': user.get_full_name() or user.get_username(),
                'cargo': rol_elegido.nombre,
                'cargo_ref': cargo_ref,
                'delegacion': perfil.delegacion,
            },
        )
        from ficha_desempeno.services import sincronizar_items_de_funcionario

        sincronizar_items_de_funcionario(funcionario, delegacion_anterior=delegacion_anterior)
        return user
