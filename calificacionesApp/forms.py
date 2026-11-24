from decimal import Decimal, InvalidOperation
import re

from django import forms

from sgr_project.forms import SgrForm, SgrModelForm, aplicar_texto_sugerido
from .models import FACTORES, CalificacionTributaria


class CalificacionForm(SgrModelForm):
    """Ingreso manual de montos y factores (HDU, escenarios 2 y 3)."""

    class Meta:
        model = CalificacionTributaria
        fields = [
            'mercado', 'origen', 'ejercicio', 'instrumento', 'secuencia_evento',
            'dividendo', 'fecha_pago', 'descripcion', 'isfut', 'tipo_sociedad',
            'valor_historico', 'factor_actualizacion', 'fuente',
        ]
        widgets = {
            'mercado': forms.Select(attrs={'class': 'form-select'}),
            'origen': forms.Select(attrs={'class': 'form-select'}),
            'ejercicio': forms.NumberInput(attrs={'class': 'form-control', 'min': 2000, 'max': 2100, 'placeholder': 'Ej: 2026'}),
            'instrumento': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: BOLSA'}),
            'secuencia_evento': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. 10001'}),
            'dividendo': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: 12345'}),
            'fecha_pago': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'descripcion': forms.TextInput(attrs={'class': 'form-control'}),
            'isfut': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'tipo_sociedad': forms.Select(attrs={'class': 'form-select'}),
            'valor_historico': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'Ej: 1500000.00'}),
            'factor_actualizacion': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.00000001', 'placeholder': 'Ej: 1.23456789'}),
            'fuente': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for i in FACTORES:
            self.fields[f'monto_{i}'] = forms.DecimalField(
                label=f'Monto {i}', required=False, max_digits=18, decimal_places=2,
                widget=forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'step': '0.01', 'placeholder': 'Ej: 0.00'}),
            )
            self.fields[f'factor_{i}'] = forms.DecimalField(
                label=f'Factor {i}', required=False, max_digits=18, decimal_places=8,
                widget=forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'step': '0.00000001', 'placeholder': 'Ej: 1.00000000'}),
            )
        if self.instance.pk:
            for i in FACTORES:
                if str(i) in self.instance.montos:
                    self.fields[f'monto_{i}'].initial = self.instance.montos[str(i)]
                if str(i) in self.instance.factores:
                    self.fields[f'factor_{i}'].initial = self.instance.factores[str(i)]
        aplicar_texto_sugerido(self)

    def clean_secuencia_evento(self):
        secuencia = (self.cleaned_data.get('secuencia_evento') or '').strip()
        if not re.fullmatch(r'\d{1,20}', secuencia):
            raise forms.ValidationError('La secuencia del evento debe contener solo números.')
        return secuencia

    def clean(self):
        datos = super().clean()
        montos = {str(i): str(datos.get(f'monto_{i}') if datos.get(f'monto_{i}') is not None else '0') for i in FACTORES}
        factores = {str(i): str(datos.get(f'factor_{i}') if datos.get(f'factor_{i}') is not None else '0') for i in FACTORES}

        suma = Decimal('0')
        for i in FACTORES:
            try:
                valor = Decimal(str(datos.get(f'factor_{i}') or 0))
            except (InvalidOperation, TypeError, ValueError):
                self.add_error(f'factor_{i}', 'Valor de factor no válido.')
                continue
            if valor < 0 or valor > 1:
                self.add_error(f'factor_{i}', 'El factor debe estar entre 0 y 1.')
            if 8 <= i <= 16:
                suma += valor
        if suma > Decimal('1.00000001'):
            self.add_error('factor_8', 'La suma de los factores 8 al 16 no puede superar 1.')

        self.montos = montos
        self.factores = factores
        return datos

    def save(self, commit=True):
        objeto = super().save(commit=False)
        objeto.montos = self.montos
        objeto.factores = self.factores
        if commit:
            objeto.save()
        return objeto


class CargaMasivaForm(SgrForm):
    """Carga masiva de calificaciones desde un archivo CSV (escenarios 8, 9 y 10)."""

    archivo = forms.FileField(
        label='Archivo CSV',
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': '.csv'}),
    )
    origen = forms.ChoiceField(
        label='Origen de los registros',
        choices=CalificacionTributaria.ORIGENES,
        initial=CalificacionTributaria.ORIGEN_CORREDOR,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def clean_archivo(self):
        archivo = self.cleaned_data['archivo']
        if not archivo.name.lower().endswith('.csv'):
            raise forms.ValidationError('El archivo debe tener formato CSV.')
        if archivo.size > 5 * 1024 * 1024:
            raise forms.ValidationError('El archivo supera el tamaño máximo permitido (5 MB).')
        return archivo
