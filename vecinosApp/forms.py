import re

from django import forms
from django.forms.models import ModelChoiceIteratorValue
from django.db import models
from django.db import transaction

from gestion_institucional.models import Delegacion
from rolCRUDApp.decorators import user_has_role_permission
from sgr_project.forms import SgrModelForm
from .models import JuntaVecinal, MiembroDirectiva, Vecino, vecino_tiene_cargo_directiva


def puede_seleccionar_delegacion(user):
    return user_has_role_permission(user, 'acceso.elegir_delegacion_vecinos')


class VecinoDelegacionSelect(forms.Select):
    template_name = 'vecinosApp/widgets/vecino_select.html'

    def id_for_label(self, id_):
        return f'{id_}-buscar' if id_ else ''

    def optgroups(self, name, value, attrs=None):
        opciones = [self.create_option(name, '', '---------', not any(value), 0, attrs=attrs)]
        ids = [pk for pk in value if re.fullmatch(r'[0-9]{1,19}', str(pk))]
        for vecino in self.choices.queryset.filter(pk__in=ids):
            rut = re.sub(r'[^0-9Kk]', '', vecino.rut or '').upper()
            etiqueta = f'{vecino.nombre} · {rut[:2]}.***.***-{rut[-1]}' if len(rut) > 3 else vecino.nombre
            if not vecino.estado:
                etiqueta += ' (asignación actual inactiva)'
            opcion = self.create_option(
                name, ModelChoiceIteratorValue(vecino.pk, vecino), etiqueta, True, 1, attrs=attrs,
            )
            opcion['attrs']['data-territorio'] = str(vecino.territorio_id)
            opciones.append(opcion)
        return [(None, opciones, 0)]


class VecinoForm(SgrModelForm):
    direcciones = ('direccion',)

    class Meta:
        model = Vecino
        fields = ['nombre', 'rut', 'direccion', 'telefono', 'territorio', 'estado']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'rut': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '12.345.678-9'}),
            'direccion': forms.TextInput(attrs={'class': 'form-control'}),
            'telefono': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: +56 9 1234 5678'}),
            'territorio': forms.Select(attrs={'class': 'form-select'}),
            'estado': forms.Select(attrs={'class': 'form-select'}, choices=((True, 'Activo'), (False, 'Inactivo'))),
        }

    def __init__(self, *args, delegacion_fija=None, permitir_delegacion=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.delegacion_fija = delegacion_fija
        self.permitir_delegacion = permitir_delegacion
        delegaciones_activas = Delegacion.objects.filter(activo=True)
        if permitir_delegacion:
            self.fields['territorio'].queryset = delegaciones_activas
        elif delegacion_fija is not None:
            territorio = self.fields['territorio']
            if self.instance.pk and self.instance.territorio_id == delegacion_fija.pk:
                territorio.queryset = Delegacion.objects.filter(pk=delegacion_fija.pk)
                territorio.help_text = 'Se conserva la delegación registrada del vecino.'
            else:
                territorio.queryset = delegaciones_activas.filter(pk=delegacion_fija.pk)
                territorio.help_text = 'La delegación se asigna automáticamente según tu cuenta.'
            territorio.empty_label = None
            territorio.initial = delegacion_fija
        else:
            self.fields['territorio'].queryset = Delegacion.objects.none()
            self.fields['territorio'].help_text = 'Tu cuenta no tiene una delegación activa asignada.'

    def clean_telefono(self):
        import re

        telefono = re.sub(r'[\s().-]', '', self.cleaned_data['telefono'])
        if not re.fullmatch(r'(?:\+?56)?9[0-9]{8}', telefono):
            raise forms.ValidationError('Ingresa un móvil chileno válido (por ejemplo, +56912345678).')
        return telefono

    def clean_territorio(self):
        territorio = self.cleaned_data.get('territorio')
        if not self.permitir_delegacion:
            if self.delegacion_fija is None:
                raise forms.ValidationError('No tienes una delegación activa asignada.')
            if territorio is None or territorio.pk != self.delegacion_fija.pk:
                raise forms.ValidationError('La delegación se asigna automáticamente según tu sesión.')
            return self.delegacion_fija
        return territorio

    def save(self, commit=True):
        with transaction.atomic():
            vecino = super().save(commit=False)
            if vecino.pk:
                list(Vecino.objects.select_for_update().filter(pk=vecino.pk))
            tiene_cargo = vecino_tiene_cargo_directiva(vecino.pk)
            if tiene_cargo:
                vecino.junta_vecinal = None
            if commit:
                vecino.save()
                self.save_m2m()
            return vecino

    def clean_nombre(self):
        nombre = (self.cleaned_data.get('nombre') or '').strip()
        if not re.fullmatch(r'[A-Za-zÁÉÍÓÚáéíóúÑñÜü ]+', nombre):
            raise forms.ValidationError('El nombre solo puede contener letras, acentos y espacios.')
        return nombre

    def clean_rut(self):
        from sgr_project.crypto import indice_ciego
        from sgr_project.validators import validar_rut

        rut = (self.cleaned_data.get('rut') or '').strip().upper()
        if not rut:
            raise forms.ValidationError('El RUT es obligatorio.')
        validar_rut(rut)
        existentes = Vecino.objects.filter(rut_hash=indice_ciego(rut))
        if self.instance.pk:
            existentes = existentes.exclude(pk=self.instance.pk)
        if existentes.exists():
            raise forms.ValidationError('Ya existe un vecino registrado con ese RUT.')
        return rut


class JuntaVecinalForm(SgrModelForm):
    telefonos = ('telefono',)
    direcciones = ('direccion',)

    class Meta:
        model = JuntaVecinal
        fields = [
            'nombre', 'numero_personalidad_juridica', 'direccion', 'territorio',
            'presidente_vecino', 'secretario', 'tesorero',
            'telefono', 'socios_activos', 'fecha_constitucion', 'fecha_inscripcion',
            'numero_registro_directorio', 'activa',
        ]
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'numero_personalidad_juridica': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: N° 1234'}),
            'direccion': forms.TextInput(attrs={'class': 'form-control'}),
            'territorio': forms.Select(attrs={
                'class': 'form-select', 'data-junta-territorio': True,
            }),
            'presidente_vecino': VecinoDelegacionSelect(attrs={
                'class': 'form-select', 'data-junta-vecino-select': True, 'data-vecino-select': True,
            }),
            'secretario': VecinoDelegacionSelect(attrs={
                'class': 'form-select', 'data-junta-vecino-select': True, 'data-vecino-select': True,
            }),
            'tesorero': VecinoDelegacionSelect(attrs={
                'class': 'form-select', 'data-junta-vecino-select': True, 'data-vecino-select': True,
            }),
            'telefono': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: +56 9 1234 5678'}),
            'socios_activos': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'fecha_constitucion': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'fecha_inscripcion': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'numero_registro_directorio': forms.TextInput(attrs={'class': 'form-control'}),
            'activa': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, territorios_permitidos=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.cargos_previos = {
            getattr(self.instance, f'{campo}_id')
            for campo in ('presidente_vecino', 'secretario', 'tesorero')
            if self.instance.pk and getattr(self.instance, f'{campo}_id', None)
        }
        if territorios_permitidos is None:
            territorios_permitidos = Delegacion.objects.filter(activo=True)
        self.fields['territorio'].queryset = territorios_permitidos
        vecinos = Vecino.objects.select_related('territorio').filter(
            estado=True, territorio__in=territorios_permitidos,
        )
        if self.instance.pk:
            asignados = [
                getattr(self.instance, f'{campo}_id')
                for campo in ('presidente_vecino', 'secretario', 'tesorero')
                if getattr(self.instance, f'{campo}_id')
            ]
            vecinos = Vecino.objects.select_related('territorio').filter(
                models.Q(estado=True, territorio__in=territorios_permitidos)
                | models.Q(pk__in=asignados),
            )
        for campo in ('presidente_vecino', 'secretario', 'tesorero'):
            self.fields[campo].queryset = vecinos.order_by('nombre')

    def clean(self):
        cleaned_data = super().clean()
        territorio = cleaned_data.get('territorio')
        cargos = (
            ('presidente_vecino', 'Presidente'),
            ('secretario', 'Secretario'),
            ('tesorero', 'Tesorero'),
        )
        vistos = {}
        for campo, cargo in cargos:
            vecino = cleaned_data.get(campo)
            if vecino is None:
                continue
            asignado_actual = getattr(self.instance, f'{campo}_id', None) == vecino.pk
            if not vecino.estado and not asignado_actual:
                self.add_error(campo, 'Solo se pueden seleccionar vecinos activos.')
            if territorio and vecino.territorio_id != territorio.pk:
                self.add_error(campo, 'El vecino debe pertenecer a la delegación de la junta.')
            repetido = MiembroDirectiva.objects.filter(
                vecino=vecino, cargo=cargo, activo=True,
            )
            if self.instance.pk:
                repetido = repetido.exclude(junta=self.instance)
            if repetido.exists():
                self.add_error(
                    campo,
                    'Esta persona ya tiene el mismo cargo en otra organización comunitaria.',
                )
        return cleaned_data

    def save(self, commit=True):
        with transaction.atomic():
            campos_cargos = ('presidente_vecino', 'secretario', 'tesorero')
            cargos_previos = self.cargos_previos
            cargos_nuevos = {
                self.cleaned_data.get(campo).pk
                for campo in campos_cargos
                if self.cleaned_data.get(campo) is not None
            }
            list(Vecino.objects.select_for_update().filter(
                pk__in=cargos_previos | cargos_nuevos,
            ))
            junta = super().save(commit=commit)
            if not commit:
                return junta
            cargos = (
                ('presidente_vecino', MiembroDirectiva.PRESIDENTE),
                ('secretario', MiembroDirectiva.SECRETARIO),
                ('tesorero', MiembroDirectiva.TESORERO),
            )
            for campo, cargo in cargos:
                vecino_id = getattr(junta, f'{campo}_id', None)
                miembros = list(
                    MiembroDirectiva.objects.select_for_update()
                    .filter(junta=junta, cargo=cargo)
                    .order_by('pk')
                )
                objetivo = next(
                    (miembro for miembro in miembros if miembro.vecino_id == vecino_id),
                    miembros[0] if miembros else None,
                )
                for miembro in miembros:
                    if miembro is not objetivo and miembro.activo:
                        MiembroDirectiva.objects.filter(pk=miembro.pk).update(activo=False)
                if objetivo is None and vecino_id is not None:
                    MiembroDirectiva.objects.create(
                        junta=junta,
                        vecino_id=vecino_id,
                        cargo=cargo,
                        activo=junta.activa,
                    )
                elif objetivo is not None and vecino_id is not None:
                    MiembroDirectiva.objects.filter(pk=objetivo.pk).update(
                        vecino_id=vecino_id,
                        activo=junta.activa,
                    )
                elif objetivo is not None and objetivo.activo:
                    MiembroDirectiva.objects.filter(pk=objetivo.pk).update(activo=False)
            if not junta.activa:
                MiembroDirectiva.objects.filter(
                    junta=junta,
                    cargo=MiembroDirectiva.DIRECTOR,
                    activo=True,
                ).update(activo=False)
            cargos_actuales = {
                getattr(junta, f'{campo}_id')
                for campo, _ in cargos
                if junta.activa and getattr(junta, f'{campo}_id')
            }
            Vecino.objects.filter(
                pk__in=cargos_previos | cargos_actuales,
            ).exclude(junta_vecinal=None).update(junta_vecinal=None)
            return junta
