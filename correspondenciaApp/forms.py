import os
import zipfile
from datetime import timedelta

from django import forms
from django.db.models import Q
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from agenda_colectiva.models import Compromiso
from catalogosApp.models import Unidad
from ficha_desempeno.models import Funcionario
from gestion_institucional.models import Delegacion
from sgr_project.forms import SgrModelForm
from .models import EXTENSIONES_ADJUNTO, Carta

TAMANO_MAXIMO_ADJUNTO = 10 * 1024 * 1024

_FIRMA_OLE = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'


def _contenido_valido(archivo, extension):
    """Comprueba que el contenido real coincida con la extensión declarada."""
    archivo.seek(0)
    cabecera = archivo.read(16)
    archivo.seek(0)

    if extension in {'png', 'jpg', 'jpeg', 'webp'}:
        try:
            with Image.open(archivo) as imagen:
                imagen.verify()
            archivo.seek(0)
            with Image.open(archivo) as imagen:
                imagen.load()
        except (UnidentifiedImageError, OSError, ValueError):
            return False
        finally:
            archivo.seek(0)
        return True

    if extension == 'pdf':
        archivo.seek(0, os.SEEK_END)
        tamano = archivo.tell()
        archivo.seek(max(0, tamano - 1024))
        cola = archivo.read()
        archivo.seek(0)
        return cabecera.startswith(b'%PDF-') and b'%%EOF' in cola

    if extension in {'docx', 'xlsx'}:
        try:
            with zipfile.ZipFile(archivo) as paquete:
                nombres = paquete.namelist()
        except (zipfile.BadZipFile, OSError):
            return False
        finally:
            archivo.seek(0)
        prefijo = 'word/' if extension == 'docx' else 'xl/'
        return '[Content_Types].xml' in nombres and any(
            nombre.startswith(prefijo) for nombre in nombres
        )

    if extension in {'doc', 'xls'}:
        return cabecera.startswith(_FIRMA_OLE)

    if extension == 'txt':
        archivo.seek(0)
        muestra = archivo.read(4096)
        archivo.seek(0)
        if b'\x00' in muestra:
            return False
        try:
            muestra.decode('utf-8')
        except UnicodeDecodeError:
            try:
                muestra.decode('utf-16')
            except UnicodeDecodeError:
                return False
        return True

    return False


class CompromisoCartaSelect(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        if hasattr(value, 'instance'):
            attrs = {**(attrs or {}), 'data-territorio-id': value.instance.territorio_id}
        return super().create_option(name, value, label, selected, index, subindex, attrs)


class ResponsableCartaSelect(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        if hasattr(value, 'instance'):
            attrs = {
                **(attrs or {}),
                'data-territorio-id': value.instance.delegacion_id or '',
            }
        return super().create_option(name, value, label, selected, index, subindex, attrs)


class CartaForm(SgrModelForm):
    telefonos = ('fono_contacto',)
    textos_coherentes = ('encargado_seguimiento', 'estatus', 'pronunciamiento', 'derivada_a')
    plazo_fuente = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = Carta
        fields = [
            'fecha_recepcion', 'remitente', 'fono_contacto', 'asunto',
            'fecha_actividad', 'encargado_seguimiento', 'dirigida_a',
            'pronunciamiento', 'derivada_a', 'unidad', 'observacion', 'estatus',
            'territorio', 'estado', 'fecha_respuesta', 'responsable', 'archivo', 'dias_plazo',
            'compromiso',
        ]
        widgets = {
            'fecha_recepcion': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'remitente': forms.TextInput(attrs={'class': 'form-control'}),
            'fono_contacto': forms.TextInput(attrs={'class': 'form-control'}),
            'asunto': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'fecha_actividad': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'encargado_seguimiento': forms.TextInput(attrs={'class': 'form-control'}),
            'dirigida_a': forms.TextInput(attrs={'class': 'form-control'}),
            'pronunciamiento': forms.TextInput(attrs={'class': 'form-control'}),
            'derivada_a': forms.TextInput(attrs={'class': 'form-control'}),
            'unidad': forms.Select(attrs={'class': 'form-select'}),
            'observacion': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'estatus': forms.TextInput(attrs={'class': 'form-control'}),
            'territorio': forms.Select(attrs={
                'class': 'form-select',
                'disabled': 'disabled',
                'data-territorio-carta': 'true',
            }),
            'estado': forms.Select(attrs={'class': 'form-select'}),
            'fecha_respuesta': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'responsable': ResponsableCartaSelect(attrs={
                'class': 'form-select',
                'data-responsable-carta': 'true',
            }),
            'archivo': forms.FileInput(attrs={'class': 'form-control'}),
            'dias_plazo': forms.NumberInput(attrs={'class': 'form-control'}),
            'compromiso': CompromisoCartaSelect(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            fecha_recepcion = self.instance.fecha_recepcion or timezone.localdate()
            dias_plazo = (
                self.instance.dias_plazo
                if self.instance.dias_plazo is not None else 15
            )
            self.initial['fecha_recepcion'] = fecha_recepcion
            self.initial['fecha_respuesta'] = (
                self.instance.fecha_respuesta or fecha_recepcion + timedelta(days=dias_plazo)
            )
        self.fields['plazo_fuente'].widget.attrs.update({'data-plazo-fuente': 'true'})
        self.fields['compromiso'].required = False
        self.fields['compromiso'].empty_label = 'Crear compromiso automáticamente'
        self.fields['compromiso'].help_text = (
            'Si no seleccionas un compromiso disponible, se creará uno automáticamente '
            'con los datos de esta carta.'
        )
        self.fields['territorio'].queryset = Delegacion.objects.all()
        self.fields['territorio'].required = False
        self.fields['territorio'].disabled = True
        self.fields['unidad'].queryset = Unidad.objects.filter(estado=True)
        self.fields['responsable'].queryset = Funcionario.objects.filter(
            delegacion__isnull=False,
        ).select_related('delegacion', 'cuenta')
        compromisos_disponibles = Compromiso.objects.filter(
            tipo_tubo='Cartas',
        ).filter(
            Q(carta__isnull=True)
            | Q(pk=getattr(self.instance, 'compromiso_id', None))
        )
        self.fields['compromiso'].queryset = compromisos_disponibles.select_related(
            'territorio',
        ).order_by('-pk')
        self.fields['compromiso'].widget.attrs.update({
            'data-compromiso-selector': 'true',
        })
        for campo in self.fields.values():
            if campo.required and not isinstance(campo.widget, forms.CheckboxInput):
                campo.widget.attrs.setdefault('required', 'required')

    def clean_archivo(self):
        archivo = self.cleaned_data.get('archivo')
        if not archivo:
            return archivo
        if getattr(archivo, 'size', 0) > TAMANO_MAXIMO_ADJUNTO:
            raise forms.ValidationError('El adjunto supera el tamaño máximo de 10 MB.')
        extension = os.path.splitext(archivo.name)[1].lower().lstrip('.')
        if extension not in EXTENSIONES_ADJUNTO:
            raise forms.ValidationError('El tipo de archivo no está permitido.')
        if not _contenido_valido(archivo, extension):
            raise forms.ValidationError(
                'El contenido del archivo no coincide con su extensión o está dañado.',
            )
        archivo.seek(0)
        return archivo

    def clean(self):
        cleaned = super().clean()
        responsable = cleaned.get('responsable')
        territorio = responsable.delegacion if responsable else None
        if responsable and territorio is None:
            self.add_error('responsable', 'El responsable debe pertenecer a un territorio.')
        cleaned['territorio'] = territorio

        recepcion = cleaned.get('fecha_recepcion')
        respuesta = cleaned.get('fecha_respuesta')
        dias_plazo = cleaned.get('dias_plazo')
        if recepcion and dias_plazo is not None:
            fuente = cleaned.get('plazo_fuente')
            if fuente == 'dias_plazo' or respuesta is None:
                respuesta = recepcion + timedelta(days=dias_plazo)
            else:
                dias_plazo = (respuesta - recepcion).days

            if dias_plazo < 0:
                self.add_error(
                    'fecha_respuesta',
                    'La fecha objetivo no puede ser anterior a la fecha de recepción.',
                )
            elif dias_plazo > 32767:
                self.add_error('dias_plazo', 'El plazo excede el máximo permitido de 32767 días.')
            else:
                cleaned['dias_plazo'] = dias_plazo
                cleaned['fecha_respuesta'] = respuesta

        compromiso = cleaned.get('compromiso')
        if compromiso is None:
            if territorio is None:
                self.add_error(
                    'territorio',
                    'Selecciona un responsable con territorio para crear el compromiso automáticamente.',
                )
        elif territorio is None:
            self.add_error('responsable', 'Selecciona un responsable antes de asociar el compromiso.')
        elif compromiso.territorio_id != territorio.pk and not (
            self.instance.pk
            and self.instance.compromiso_creado_automaticamente
            and compromiso.pk == self.instance.compromiso_id
        ):
            self.add_error(
                'compromiso',
                'El compromiso asociado debe pertenecer al mismo territorio de la carta.',
            )
        return cleaned
