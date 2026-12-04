from django import forms
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Exists, OuterRef

from catalogosApp.models import Cargo
from ficha_desempeno.models import Funcionario
from ficha_desempeno.services import sincronizar_items_de_funcionario
from gestorPeriodosApp.services import extender_programaciones_a_delegacion
from loginApp.security import obtener_perfil
from rolCRUDApp.models import UserRole, rol
from rolCRUDApp.permisos import roles_asignables

from sgr_project.forms import SgrModelForm

from .delegados import validar_titular
from .models import Delegacion

User = get_user_model()

ROL_DELEGADO = 'Delegado'


def delegados_disponibles():
    """Cuentas activas con el rol Delegado, para asignarlas como delegado/a a cargo."""
    return (
        User.objects.filter(
            is_active=True,
            asignaciones_roles__rol__estado=True,
            asignaciones_roles__rol__funcion_institucional=rol.FuncionInstitucional.DELEGADO,
        )
        .distinct()
        .order_by('first_name', 'last_name', 'username')
    )


class SelectorDelegado(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opcion = super().create_option(name, value, label, selected, index, subindex, attrs)
        cuenta = getattr(value, 'instance', None)
        if cuenta and not cuenta.tiene_rol_delegado:
            opcion['attrs']['data-cambiar-rol'] = '1'
        return opcion


class DelegacionForm(SgrModelForm):
    confirmar_delegado = forms.IntegerField(required=False, widget=forms.HiddenInput)
    textos_coherentes = ('nombre', 'comuna')

    delegado = forms.ModelChoiceField(
        label='Delegado/a a cargo',
        queryset=User.objects.none(),
        required=False,
        empty_label='Sin delegado asignado',
        widget=SelectorDelegado(attrs={'class': 'form-select', 'data-selector-delegado': ''}),
        help_text='Si eliges una cuenta con otro rol, se solicitará confirmación para cambiarlo a Delegado.',
    )
    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        ocupados = Delegacion.objects.exclude(pk=self.instance.pk).filter(delegado_id=OuterRef('pk'))
        roles = UserRole.objects.filter(user_id=OuterRef('pk'), rol__estado=True, rol__funcion_institucional=rol.FuncionInstitucional.DELEGADO)
        self.fields['delegado'].queryset = User.objects.filter(
            is_active=True, is_superuser=False,
        ).exclude(Exists(ocupados)).annotate(tiene_rol_delegado=Exists(roles)).order_by('first_name', 'last_name', 'username')

    def rol_para_nombrar(self, delegado):
        if delegado and not delegados_disponibles().filter(pk=delegado.pk).exists():
            posibles = roles_asignables(self.actor) if self.actor is not None else rol.objects.none()
            destino = posibles.filter(funcion_institucional=rol.FuncionInstitucional.DELEGADO).order_by('pk').first()
            if destino is None:
                raise forms.ValidationError('Tu cuenta no puede otorgar el rol Delegado o el rol no está activo.')
            if self.cleaned_data.get('confirmar_delegado') != delegado.pk:
                raise forms.ValidationError('Confirma el cambio de rol a Delegado antes de guardar.')
            return destino
        return None

    def clean(self):
        datos = super().clean()
        self.rol_para_nombrar(datos.get('delegado'))
        return datos

    class Meta:
        model = Delegacion
        fields = [
            'nombre', 'comuna', 'delegado', 'direccion', 'tipo', 'color',
            'latitud', 'longitud',
        ]
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'comuna': forms.TextInput(attrs={'class': 'form-control'}),
            'direccion': forms.TextInput(attrs={'class': 'form-control'}),
            'tipo': forms.Select(attrs={'class': 'form-select'}),
            'color': forms.TextInput(attrs={'type': 'color', 'class': 'form-control form-control-color'}),
            'latitud': forms.NumberInput(attrs={
                'class': 'form-control', 'step': '0.000001', 'placeholder': 'Ej. -29.902700',
            }),
            'longitud': forms.NumberInput(attrs={
                'class': 'form-control', 'step': '0.000001', 'placeholder': 'Ej. -71.251900',
            }),
        }

    def clean_delegado(self):
        delegado = self.cleaned_data['delegado']
        if delegado:
            validar_titular(self.instance, delegado.pk)
        if delegado and Delegacion.objects.filter(delegado=delegado).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Este usuario ya está a cargo de otra delegación.')
        return delegado

    @transaction.atomic
    def save(self, commit=True):
        delegacion = super().save(commit=False)
        delegado = self.cleaned_data.get('delegado')
        if delegado is not None:
            delegacion.encargado = delegado.get_full_name() or delegado.get_username()
        if not commit:
            return delegacion

        # El procesador de períodos toma primero los mismos bloqueos.
        anteriores = list(Delegacion.objects.select_for_update().order_by('pk').values_list('pk', 'delegado_id'))
        delegado_anterior = dict(anteriores).get(delegacion.pk)
        if delegado and delegado_anterior not in (None, delegado.pk):
            raise forms.ValidationError('Retira al titular antes de asignar otro delegado.')
        es_nueva = delegacion.pk is None
        if delegado and any(
            otro_id == delegado.pk and pk != delegacion.pk for pk, otro_id in anteriores
        ):
            raise forms.ValidationError('Este usuario ya está a cargo de otra delegación.')

        rol_funcionario = None
        if delegado_anterior != delegacion.delegado_id:
            cuentas = [pk for pk in (delegado_anterior, delegacion.delegado_id) if pk]
            list(User.objects.select_for_update().filter(pk__in=cuentas).order_by('pk'))
            nuevo_rol = self.rol_para_nombrar(delegado)
            if nuevo_rol:
                UserRole.objects.filter(user=delegado).exclude(rol=nuevo_rol).delete()
                UserRole.objects.get_or_create(user=delegado, rol=nuevo_rol, defaults={'asignado_por': self.actor})
            if delegado_anterior:
                rol_funcionario = rol.objects.filter(funcion_institucional=rol.FuncionInstitucional.SALIDA_DELEGADO, estado=True).order_by('pk').first()
                if rol_funcionario is None:
                    raise forms.ValidationError('Debe existir un rol Funcionario activo para retirar al delegado.')
                UserRole.objects.filter(user_id=delegado_anterior).exclude(rol=rol_funcionario).delete()
                UserRole.objects.get_or_create(user_id=delegado_anterior, rol=rol_funcionario)
                if not delegado:
                    delegacion.encargado = ''

        delegacion.save()
        if delegado and delegado.pk != delegado_anterior:
            perfil = obtener_perfil(delegado)
            perfil.delegacion = delegacion
            perfil.save(update_fields=['delegacion'])
            perfil.delegaciones_autorizadas.set([delegacion])
        if es_nueva:
            extender_programaciones_a_delegacion(delegacion)
        if delegado and delegado.pk != delegado_anterior:
            self._sincronizar_ficha(delegado.pk, ROL_DELEGADO, delegacion)
        if rol_funcionario:
            self._sincronizar_ficha(delegado_anterior, rol_funcionario.nombre)
        return delegacion

    @staticmethod
    def _sincronizar_ficha(cuenta_id, nombre_rol, delegacion=None):
        ficha = Funcionario.objects.select_for_update().filter(cuenta_id=cuenta_id).first()
        if ficha is None:
            return
        delegacion_anterior = ficha.delegacion_id
        ficha.cargo = nombre_rol
        ficha.cargo_ref = Cargo.objects.filter(nombre__iexact=nombre_rol).first()
        if delegacion:
            ficha.delegacion = delegacion
        ficha.save(update_fields=['cargo', 'cargo_ref', 'delegacion'])
        sincronizar_items_de_funcionario(ficha, delegacion_anterior=delegacion_anterior)

