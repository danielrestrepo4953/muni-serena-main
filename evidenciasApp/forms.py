from django import forms
from PIL import Image, UnidentifiedImageError

from agenda_colectiva.models import Compromiso
from configurarMetasApp.models import ItemMeta
from sgr_project.forms import SgrForm, SgrModelForm
from sgr_project.validators import validar_texto_coherente
from .models import Evidencia

FORMATOS_IMAGEN = {'jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tiff'}
TAMANO_IMAGEN = 1.5 * 1024 * 1024  # 1.5 MB

# Alias de compatibilidad: atencion_social reutiliza estas constantes.
FORMATOS_PERMITIDOS = FORMATOS_IMAGEN
TAMANO_MAXIMO = TAMANO_IMAGEN


class EvidenciaUploadForm(SgrForm):
    titulo = forms.CharField(
        label='Título',
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. Reparación de luminaria'}),
    )
    compromiso = forms.ModelChoiceField(
        label='Compromiso vinculado',
        queryset=Compromiso.objects.all(),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    item_meta = forms.ModelChoiceField(
        label='Ítem de meta al que aporta',
        queryset=ItemMeta.objects.filter(estado=True),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    imagen = forms.FileField(
        label='Archivo',
        widget=forms.FileInput(attrs={'class': 'form-control'}),
    )

    def __init__(self, *args, delegacion=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.delegacion = delegacion
        if delegacion is not None:
            self.fields['compromiso'].queryset = Compromiso.objects.filter(
                territorio=delegacion,
            ).select_related('territorio').order_by('fecha_compromiso', 'id')
        else:
            self.fields['compromiso'].queryset = Compromiso.objects.select_related('territorio').all()

    def clean_titulo(self):
        titulo = (self.cleaned_data.get('titulo') or '').strip()
        if len(titulo) < 3:
            raise forms.ValidationError('Ingrese un título de al menos 3 caracteres.')
        validar_texto_coherente(titulo)
        return titulo

    def clean_imagen(self):
        imagen = self.cleaned_data.get('imagen')
        if not imagen:
            raise forms.ValidationError('Debe adjuntar una fotografía.')
        extension = imagen.name.rsplit('.', 1)[-1].lower() if '.' in imagen.name else ''
        if extension not in FORMATOS_IMAGEN:
            raise forms.ValidationError(
                'Formato no permitido. Solo se aceptan fotografías '
                '(jpg, jpeg, png, webp, gif, bmp, tiff).'
            )
        if imagen.size > TAMANO_IMAGEN:
            raise forms.ValidationError('La fotografía supera el tamaño máximo de 1.5 MB.')
        try:
            imagen.seek(0)
            archivo = Image.open(imagen)
            archivo.verify()
        except (UnidentifiedImageError, OSError, ValueError):
            raise forms.ValidationError('El archivo no es una imagen válida.')
        finally:
            imagen.seek(0)
        return imagen


class EvidenciaEditForm(SgrModelForm):
    """Edita metadatos de una evidencia sin reemplazar el archivo ni su estado."""

    class Meta:
        model = Evidencia
        fields = ['titulo', 'item_meta', 'compromiso']
        widgets = {
            'titulo': forms.TextInput(attrs={'class': 'form-control'}),
            'item_meta': forms.Select(attrs={'class': 'form-select'}),
            'compromiso': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['item_meta'].queryset = ItemMeta.objects.filter(estado=True).order_by('nombre')
        self.fields['compromiso'].queryset = Compromiso.objects.select_related('territorio').order_by('id')

    def clean_titulo(self):
        titulo = (self.cleaned_data.get('titulo') or '').strip()
        if len(titulo) < 3:
            raise forms.ValidationError('Ingrese un título de al menos 3 caracteres.')
        validar_texto_coherente(titulo)
        return titulo


def validar_adjunto_compromiso(archivo):
    from zipfile import BadZipFile, ZipFile

    extension = archivo.name.rsplit('.', 1)[-1].lower()
    if archivo.size > 10 * 1024 * 1024:
        raise forms.ValidationError('El archivo supera los 10 MB.')
    try:
        if extension in FORMATOS_IMAGEN:
            with Image.open(archivo) as imagen:
                imagen.verify()
            return
        if extension == 'pdf' and archivo.read(5) == b'%PDF-':
            return
        if extension in ('doc', 'xls') and archivo.read(8) == bytes.fromhex('D0CF11E0A1B11AE1'):
            flujos = ('WordDocument',) if extension == 'doc' else ('Workbook', 'Book')
            contenido = archivo.read()
            if any(flujo.encode('utf-16-le') in contenido for flujo in flujos):
                return
        entrada = {'docx': 'word/document.xml', 'xlsx': 'xl/workbook.xml'}.get(extension)
        if entrada:
            with ZipFile(archivo) as documento:
                if {'[Content_Types].xml', entrada}.issubset(documento.namelist()):
                    return
    except (BadZipFile, UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        pass
    finally:
        archivo.seek(0)
    raise forms.ValidationError('Selecciona una imagen válida, PDF, DOC, DOCX, XLS o XLSX.')
