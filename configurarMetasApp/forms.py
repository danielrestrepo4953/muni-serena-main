from django import forms
from django.utils import timezone
from rolCRUDApp.models import rol
from gestion_institucional.models import Delegacion
from sgr_project.forms import SgrForm
from .models import Periodo


class PeriodoForm(SgrForm):
    limite_felicitaciones = forms.IntegerField(
        label='Felicitaciones que afectan el puntaje', min_value=0, required=False,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Sin límite'}),
    )
    limite_penalizaciones = forms.IntegerField(
        label='Penalizaciones que afectan el puntaje', min_value=0, required=False,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Sin límite'}),
    )
    nombre = forms.CharField(
        label='Nombre del período',
        min_length=3,
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ej. Evaluación anual 2026',
        }),
    )
    umbral_minimo_cumplimiento = forms.DecimalField(
        label='Umbral mínimo de cumplimiento (%)',
        min_value=0, max_value=100, max_digits=5, decimal_places=2, initial=80,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'Ej: 80'}),
    )
    maximo_computable = forms.DecimalField(
        label='Máximo computable (%)',
        min_value=0, max_value=999.99, max_digits=5, decimal_places=2, initial=150,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'Ej: 150'}),
    )
    semaforo_verde = forms.DecimalField(
        label='Umbral verde (%)',
        min_value=0, max_value=100, max_digits=5, decimal_places=2, initial=80,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'Ej: 80'}),
    )
    semaforo_ambar = forms.DecimalField(
        label='Umbral ámbar (%)',
        min_value=0, max_value=100, max_digits=5, decimal_places=2, initial=60,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'Ej: 60'}),
    )

    def __init__(self, *args, periodo=None, instancia=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.periodo = periodo
        self.instancia = instancia
        if instancia is not None:
            from gestorPeriodosApp.models import ProgramacionPeriodo

            filas = list(instancia.programaciones.filter(delegacion__activo=True).order_by('pk'))
            primera = filas[0]
            for nombre, etiqueta in (('fecha_inicio', 'Inicio programado'), ('fecha_fin', 'Término programado')):
                self.fields[nombre] = forms.DateField(
                    label=etiqueta, initial=getattr(primera, nombre),
                    widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
                )
            if any(fila.estado == ProgramacionPeriodo.ESTADO_ACTIVO for fila in filas):
                self.fields['fecha_inicio'].disabled = True
                self.fields['nombre'].disabled = True
                self.fields['maximo_computable'].disabled = True
            else:
                self.fields['fecha_inicio'].widget.attrs['min'] = timezone.localdate().isoformat()

    def clean(self):
        datos = super().clean()
        inicio = datos.get('fecha_inicio')
        if inicio and self.instancia and not self.fields['fecha_inicio'].disabled and inicio < timezone.localdate():
            self.add_error('fecha_inicio', 'El inicio debe ser hoy o una fecha futura. Ajusta también el término si corresponde.')
        if inicio and datos.get('fecha_fin') and datos['fecha_fin'] <= inicio:
            self.add_error('fecha_fin', 'El término debe ser posterior al inicio.')
        verde = datos.get('semaforo_verde')
        ambar = datos.get('semaforo_ambar')
        if verde is not None and ambar is not None and ambar >= verde:
            self.add_error('semaforo_ambar', 'El umbral ámbar debe ser menor que el umbral verde.')
        minimo = datos.get('umbral_minimo_cumplimiento')
        maximo = datos.get('maximo_computable')
        if minimo is not None and maximo is not None and minimo > maximo:
            self.add_error('umbral_minimo_cumplimiento', 'El umbral mínimo no puede superar el máximo computable.')
        if self.instancia and datos.get('fecha_inicio') and datos.get('fecha_fin'):
            from gestorPeriodosApp.models import ProgramacionPeriodo

            if ProgramacionPeriodo.objects.exclude(instancia=self.instancia).filter(
                delegacion__activo=True,
                estado__in=[ProgramacionPeriodo.ESTADO_PROGRAMADO, ProgramacionPeriodo.ESTADO_ACTIVO],
                fecha_inicio__lte=datos['fecha_fin'], fecha_fin__gte=datos['fecha_inicio'],
            ).exists():
                self.add_error('fecha_fin', 'Las fechas se superponen con otra programación.')
            if self.fields['fecha_inicio'].disabled and datos.get('fecha_fin', timezone.localdate()) < timezone.localdate():
                self.add_error('fecha_fin', 'El término de un período activo no puede quedar en el pasado.')
        return datos


class SelectorDelegacionItem(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opcion = super().create_option(name, value, label, selected, index, subindex, attrs)
        delegacion = getattr(value, 'instance', None)
        if delegacion:
            opcion['attrs']['data-color-delegacion'] = delegacion.color
        return opcion


class ItemForm(SgrForm):
    delegacion = forms.ModelChoiceField(
        label='Delegación del ítem', required=False, empty_label='Configuración común',
        queryset=Delegacion.objects.filter(activo=True).order_by('nombre'),
        widget=SelectorDelegacionItem(attrs={'class': 'form-select'}),
    )
    id = forms.IntegerField(required=False, widget=forms.HiddenInput)
    roles = forms.ModelMultipleChoiceField(
        label='Roles asignados',
        queryset=rol.objects.order_by('nombre'),
        required=True,
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
        help_text='Selecciona los roles a los que pertenecen este ítem y su meta.',
    )
    nombre = forms.CharField(
        label='Nombre del ítem',
        min_length=3,
        max_length=120,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ej. Cumplimiento de compromisos',
        }),
    )
    descripcion = forms.CharField(
        label='Descripción',
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 2,
            'placeholder': 'Detalle opcional del ítem',
        }),
    )
    meta = forms.DecimalField(
        label='Meta numérica',
        min_value=0.01,
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ej: 100',
            'step': '0.01',
            'min': '0',
        }),
    )
    ponderacion = forms.DecimalField(
        label='Ponderación (%)',
        min_value=0,
        max_value=100,
        max_digits=5,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ej: 20',
            'step': '0.01',
            'min': '0',
            'max': '100',
        }),
    )
    estado = forms.BooleanField(
        label='Activo',
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
