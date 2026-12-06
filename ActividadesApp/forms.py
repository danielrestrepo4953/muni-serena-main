from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.utils import timezone
from django.db.models import Q
from PIL import Image, UnidentifiedImageError

from agenda_colectiva.models import Compromiso
from configurarMetasApp.models import periodo_cerrado_en
from ficha_desempeno.models import Funcionario, ItemDesempeno
from gestion_institucional.models import Delegacion
from loginApp.security import es_vision_global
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

    delegacion = forms.ModelChoiceField(
        label='Delegación de la actividad', queryset=Delegacion.objects.none(), required=False,
        widget=forms.Select(attrs={'class': 'form-select', 'data-actividad-delegacion': ''}),
    )
    funcionario = forms.ModelChoiceField(
        label='Funcionario que recibe el avance', queryset=Funcionario.objects.none(), required=False,
        widget=forms.Select(attrs={'class': 'form-select', 'data-actividad-funcionario': ''}),
    )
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
        fields = ['fecha', 'descripcion', 'delegacion', 'funcionario', 'vecino', 'contacto', 'telefono', 'item', 'compromiso']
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

    def __init__(self, *args, user=None, funcionario=None, actor=None, delegacion_activa=None, origen_movil=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user or getattr(self.instance, 'cuenta', None)
        self.actor = actor or self.user
        self.origen_movil = origen_movil
        self.global_ = es_vision_global(self.actor)
        self.funcionario_base = funcionario or (
            self.instance.funcionario if self.instance.pk else
            (Funcionario.objects.filter(cuenta=self.user).select_related('delegacion').first() if self.user else None)
        )
        origen = self.initial.get('compromiso')
        base_id = self.funcionario_base.delegacion_id if self.funcionario_base else None
        self.delegacion_base_id = (
            self.instance.delegacion_id if self.instance.pk else getattr(origen, 'territorio_id', None)
        ) or getattr(delegacion_activa, 'pk', None) or base_id
        delegaciones = Delegacion.objects.filter(activo=True)
        if not self.global_:
            delegaciones = delegaciones.filter(pk=self.delegacion_base_id)
            self.fields['delegacion'].disabled = True
            self.fields['funcionario'].disabled = True
        self.fields['delegacion'].queryset = delegaciones
        self.initial['delegacion'] = self.delegacion_base_id
        destino = self.data.get(self.add_prefix('delegacion'), '') if self.is_bound and self.global_ else ''
        territorio_id = int(destino) if str(destino).isascii() and str(destino).isdigit() and len(str(destino)) <= 18 else self.delegacion_base_id
        if not delegaciones.filter(pk=territorio_id).exists():
            territorio_id = None

        funcionarios = Funcionario.objects.filter(delegacion_id=territorio_id, cuenta__is_active=True).order_by('nombre')
        self.fields['funcionario'].queryset = funcionarios
        if self.funcionario_base and funcionarios.filter(pk=self.funcionario_base.pk).exists():
            self.initial['funcionario'] = self.funcionario_base.pk
        recibido = self.data.get(self.add_prefix('funcionario')) if self.is_bound and self.global_ else None
        funcionario_id = str(recibido or self.initial.get('funcionario') or '')
        funcionario_elegido = funcionarios.filter(pk=int(funcionario_id)).first() if funcionario_id.isascii() and funcionario_id.isdigit() and len(funcionario_id) <= 18 else None
        self.fields['item'].queryset = self.items_disponibles(funcionario_elegido)
        self.fields['item'].required = False
        self.fields['item'].empty_label = 'Sin ítem asignado aún'
        vecinos = Vecino.objects.filter(territorio_id=territorio_id)
        vecino_inicial = self.instance.vecino_id or getattr(origen, 'vecino_padron_id', None)
        admitidos = vecinos.filter(Q(estado=True) | Q(pk=vecino_inicial))
        if self.actor is not None:
            vecino_recibido = str(self.data.get(self.add_prefix('vecino'), '') if self.is_bound else vecino_inicial or '')
            admitidos = admitidos.filter(pk=int(vecino_recibido)) if vecino_recibido.isascii() and vecino_recibido.isdigit() and len(vecino_recibido) <= 18 else admitidos.none()
        self.fields['vecino'].queryset = admitidos
        compromisos = Compromiso.objects.filter(territorio_id=territorio_id)
        autorizados = Q(responsable_id=funcionario_elegido.cuenta_id) if funcionario_elegido else Q(pk__in=[])
        if self.instance.pk and self.instance.compromiso_id:
            autorizados |= Q(pk=self.instance.compromiso_id)
        self.fields['compromiso'].queryset = compromisos.filter(autorizados).order_by('fecha_compromiso', 'pk')

        hoy = timezone.localdate()
        self.initial['fecha'] = self.initial.get('fecha') or hoy
        self.fields['fecha'].widget.attrs['max'] = hoy.isoformat()
        for campo in ('contacto', 'telefono'):
            self.fields[campo].required = False
            self.fields[campo].disabled = True
            self.fields[campo].widget.attrs['readonly'] = True
        if self.instance.pk:
            self.fields['evidencias_eliminar'].queryset = self.instance.evidencias.order_by('-subido_en')
        if origen and getattr(origen, 'vecino_padron_id', None):
            self.initial['vecino'] = origen.vecino_padron_id

    @staticmethod
    def items_disponibles(funcionario):
        from configurarMetasApp.models import periodo_vigente
        from gestorPeriodosApp.models import ProgramacionPeriodo

        if funcionario is None:
            return ItemDesempeno.objects.none()
        items = funcionario.items.filter(estado=True)
        periodo = periodo_vigente(delegacion=funcionario.delegacion)
        programacion = getattr(periodo, 'programacion', None)
        if programacion:
            items = items.filter(programacion=programacion)
        elif ProgramacionPeriodo.objects.filter(delegacion_id=funcionario.delegacion_id).exists():
            return items.none()
        return items.order_by('nombre')

    def clean_fecha(self):
        fecha = self.cleaned_data['fecha']

        if fecha > timezone.localdate():
            raise ValidationError('La fecha no puede ser futura.')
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
        datos = super().clean()
        delegacion = datos.get('delegacion')
        funcionario = datos.get('funcionario') or self.funcionario_base
        if delegacion is None:
            self.add_error('delegacion', 'Selecciona una delegación activa.')
        if funcionario is None:
            self.add_error('funcionario', 'Selecciona un funcionario para registrar la actividad.')
        elif datos.get('item') and (not delegacion or funcionario.delegacion_id != delegacion.pk):
            self.add_error('item', 'El ítem debe pertenecer a un funcionario de la delegación seleccionada.')
        if delegacion and datos.get('fecha') and periodo_cerrado_en(datos['fecha'], delegacion=delegacion):
            self.add_error('fecha', 'El período está cerrado: no se pueden registrar actividades en esa fecha.')
        vecino = datos.get('vecino')
        compromiso = datos.get('compromiso')
        if compromiso and self.origen_movil:
            datos['contacto'] = compromiso.vecino
            datos['telefono'] = compromiso.telefono
        elif vecino or compromiso:
            fuente = vecino or compromiso
            datos['contacto'] = fuente.nombre if vecino else fuente.vecino
            datos['telefono'] = fuente.telefono
        elif not self.origen_movil and self.instance.pk and not self.instance.vecino_id and self.instance.contacto:
            datos['contacto'] = self.instance.contacto
            datos['telefono'] = self.instance.telefono
        else:
            self.add_error('vecino', 'Selecciona un vecino registrado.')
        self.instance.funcionario = funcionario
        self.instance.cuenta_id = getattr(funcionario, 'cuenta_id', None)
        return datos

    def save(self, commit=True):
        actividad = super().save(commit=False)
        if actividad._state.adding:
            actividad.registrado_por = self.actor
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
                    subido_por=self.actor,
                )
        return actividad
