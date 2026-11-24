from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from agenda_colectiva.models import Compromiso
from configurarMetasApp.models import periodo_cerrado_en
from ficha_desempeno.models import Funcionario, ItemDesempeno
from sgr_project.forms import SgrModelForm
from vecinosApp.models import Vecino

from .models import Actividad, EvidenciaActividad


EXTENSIONES_EVIDENCIA = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'pdf', 'xls', 'xlsx', 'doc', 'docx', 'txt']
TAMANO_MAXIMO_EVIDENCIA = 5 * 1024 * 1024


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        if not data:
            return []
        if isinstance(data, (list, tuple)):
            return [self._validar(archivo, initial) for archivo in data]
        return [self._validar(data, initial)]

    def _validar(self, archivo, initial=None):
        archivo = super().clean(archivo, initial)
        if archivo.size > TAMANO_MAXIMO_EVIDENCIA:
            raise ValidationError('Cada archivo de evidencia debe pesar como máximo 5 MB.')
        if not archivo.name:
            raise ValidationError('El archivo de evidencia no tiene nombre válido.')

        extension = archivo.name.rsplit('.', 1)[-1].lower() if '.' in archivo.name else ''
        archivo.seek(0)
        cabecera = archivo.read(8)
        archivo.seek(0)
        if extension in {'jpg', 'jpeg', 'png', 'webp', 'gif'}:
            try:
                Image.open(archivo).verify()
            except (UnidentifiedImageError, OSError, ValueError):
                raise ValidationError('El archivo de imagen no es válido.')
            finally:
                archivo.seek(0)
        elif extension == 'pdf' and not cabecera.startswith(b'%PDF-'):
            raise ValidationError('El archivo PDF no es válido.')
        elif extension in {'docx', 'xlsx'} and not cabecera.startswith(b'PK'):
            raise ValidationError('El archivo de Office no es válido.')
        elif extension in {'doc', 'xls'} and not cabecera.startswith(b'\xd0\xcf\x11\xe0'):
            raise ValidationError('El archivo de Office no es válido.')
        return archivo


class ActividadForm(SgrModelForm):
    """Registro de una actividad por el funcionario vinculado a la cuenta."""

    vecino = forms.ModelChoiceField(
        label='Vecino solicitante',
        queryset=Vecino.objects.none(),
        required=False,
        empty_label='Seleccione un vecino',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    evidencias = MultipleFileField(
        required=False,
        validators=[FileExtensionValidator(allowed_extensions=EXTENSIONES_EVIDENCIA)],
        widget=MultipleFileInput(attrs={'class': 'form-control', 'multiple': True}),
        help_text='Archivos permitidos: imagenes, PDF, Excel, Word y texto.',
    )
    evidencias_eliminar = forms.ModelMultipleChoiceField(
        label='Evidencias a eliminar',
        queryset=EvidenciaActividad.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Actividad
        fields = ['fecha', 'descripcion', 'contacto', 'telefono', 'item', 'compromiso']
        labels = {
            'fecha': 'Fecha de la actividad',
            'descripcion': 'Actividad realizada',
            'contacto': 'Contacto solicitante',
            'telefono': 'Telefono del solicitante',
            'item': 'Item de medicion',
            'compromiso': 'Compromiso relacionado',
        }
        widgets = {
            'fecha': forms.DateInput(
                format='%Y-%m-%d',
                attrs={'class': 'form-control', 'type': 'date'},
            ),
            'descripcion': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'maxlength': 200,
                'minlength': 20,
            }),
            'contacto': forms.TextInput(attrs={'class': 'form-control'}),
            'telefono': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: +56 9 1234 5678',
                'inputmode': 'tel',
            }),
            'item': forms.Select(attrs={'class': 'form-select'}),
            'compromiso': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, user=None, funcionario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user or getattr(self.instance, 'cuenta', None)
        self.funcionario = funcionario or (
            Funcionario.objects.filter(cuenta=self.user).select_related('delegacion').first()
            if self.user is not None else None
        )

        hoy = timezone.localdate()
        fecha_inicial = self.initial.get('fecha') or hoy
        self.initial['fecha'] = fecha_inicial
        self.fields['fecha'].initial = fecha_inicial
        self.fields['fecha'].widget.attrs['max'] = hoy.isoformat()
        self.fields['contacto'].required = False
        self.fields['telefono'].required = False
        self.fields['item'].required = False
        self.fields['item'].empty_label = 'Sin ítem asignado aún'
        self.fields['vecino'].queryset = Vecino.objects.none()

        if self.funcionario is not None:
            items = self.funcionario.items.filter(estado=True)
            from configurarMetasApp.models import periodo_vigente
            from gestorPeriodosApp.models import ProgramacionPeriodo

            periodo = periodo_vigente(delegacion=self.funcionario.delegacion)
            if periodo is not None and getattr(periodo, 'programacion', None) is not None:
                items = items.filter(programacion=periodo.programacion)
            elif self.funcionario.delegacion_id and ProgramacionPeriodo.objects.filter(
                delegacion_id=self.funcionario.delegacion_id,
            ).exists():
                items = items.none()
            self.fields['item'].queryset = items.order_by('nombre')
            if self.funcionario.delegacion_id is not None and self.user is not None:
                self.fields['vecino'].queryset = Vecino.objects.filter(
                    territorio_id=self.funcionario.delegacion_id,
                    estado=True,
                ).order_by('nombre')
                self.fields['compromiso'].queryset = Compromiso.objects.filter(
                    territorio_id=self.funcionario.delegacion_id,
                    responsable=self.user,
                ).select_related('territorio').order_by('fecha_compromiso', 'id')

        if self.instance.pk:
            self.fields['evidencias_eliminar'].queryset = self.instance.evidencias.order_by('-subido_en')
            vecino_actual = self.fields['vecino'].queryset.filter(
                nombre=self.instance.contacto,
            ).first()
            if vecino_actual is not None:
                self.initial['vecino'] = vecino_actual.pk

        self.instance.cuenta = self.user
        self.instance.funcionario = self.funcionario

    def clean_fecha(self):
        fecha = self.cleaned_data['fecha']

        if fecha > timezone.localdate():
            raise ValidationError('La fecha no puede ser futura.')
        delegacion = self.funcionario.delegacion if self.funcionario else None
        if periodo_cerrado_en(fecha, delegacion=delegacion):
            raise ValidationError('El período está cerrado: no se pueden registrar actividades en esa fecha.')
        return fecha

    def clean_descripcion(self):
        descripcion = ' '.join(self.cleaned_data['descripcion'].split())
        cantidad_letras = sum(caracter.isalpha() for caracter in descripcion)
        if cantidad_letras < 20:
            raise ValidationError('La actividad debe contener al menos 20 letras.')
        if len(descripcion) > 200:
            raise ValidationError('La actividad no puede superar los 200 caracteres.')
        return descripcion

    def clean(self):
        cleaned_data = super().clean()
        if self.funcionario is None:
            raise ValidationError('La cuenta no tiene un funcionario asociado para registrar actividades.')

        vecino = cleaned_data.get('vecino')
        compromiso = cleaned_data.get('compromiso')
        if compromiso is not None:
            cleaned_data['contacto'] = compromiso.vecino
            cleaned_data['telefono'] = compromiso.telefono
            self.instance.contacto = compromiso.vecino
            self.instance.telefono = compromiso.telefono
        elif vecino is not None:
            cleaned_data['contacto'] = vecino.nombre
            cleaned_data['telefono'] = vecino.telefono
            self.instance.contacto = vecino.nombre
            self.instance.telefono = vecino.telefono
        else:
            self.add_error('vecino', 'Seleccione un vecino o un compromiso relacionado.')
        return cleaned_data

    def save(self, commit=True):
        actividad = super().save(commit=False)
        actividad.cuenta = self.user
        actividad.funcionario = self.funcionario
        if commit:
            actividad.full_clean()
            actividad.save()
            for evidencia in self.cleaned_data.get('evidencias_eliminar', []):
                evidencia.archivo.delete(save=False)
                evidencia.delete()
            for archivo in self.cleaned_data.get('evidencias', []):
                EvidenciaActividad.objects.create(
                    actividad=actividad,
                    archivo=archivo,
                    subido_por=self.user,
                )
        return actividad
