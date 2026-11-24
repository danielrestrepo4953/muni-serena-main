from django import forms
from rolCRUDApp.models import rol
from sgr_project.forms import SgrForm
from .models import Periodo


class PeriodoForm(SgrForm):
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

    def __init__(self, *args, periodo=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.periodo = periodo

    def clean(self):
        datos = super().clean()
        verde = datos.get('semaforo_verde')
        ambar = datos.get('semaforo_ambar')
        if verde is not None and ambar is not None and ambar >= verde:
            self.add_error('semaforo_ambar', 'El umbral ámbar debe ser menor que el umbral verde.')
        minimo = datos.get('umbral_minimo_cumplimiento')
        maximo = datos.get('maximo_computable')
        if minimo is not None and maximo is not None and minimo > maximo:
            self.add_error('umbral_minimo_cumplimiento', 'El umbral mínimo no puede superar el máximo computable.')
        return datos


class ItemForm(SgrForm):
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
