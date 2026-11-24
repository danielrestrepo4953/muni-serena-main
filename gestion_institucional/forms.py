from django import forms
from django.contrib.auth import get_user_model

from sgr_project.forms import SgrModelForm

from .models import Delegacion

User = get_user_model()

ROL_DELEGADO = 'Delegado'


def delegados_disponibles():
    """Cuentas activas con el rol Delegado, para asignarlas como delegado/a a cargo."""
    return (
        User.objects.filter(
            is_active=True,
            asignaciones_roles__rol__estado=True,
            asignaciones_roles__rol__nombre=ROL_DELEGADO,
        )
        .distinct()
        .order_by('first_name', 'last_name', 'username')
    )


class DelegacionForm(SgrModelForm):
    textos_coherentes = ('nombre', 'comuna')

    delegado = forms.ModelChoiceField(
        label='Delegado/a a cargo',
        queryset=User.objects.none(),
        required=False,
        empty_label='Sin delegado asignado',
        widget=forms.Select(attrs={'class': 'form-select'}),
        help_text='Solo se listan cuentas de acceso con el rol Delegado.',
    )
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['delegado'].queryset = delegados_disponibles()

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

    def save(self, commit=True):
        delegacion = super().save(commit=False)
        delegado = self.cleaned_data.get('delegado')
        if delegado is not None:
            delegacion.encargado = delegado.get_full_name() or delegado.get_username()
        if commit:
            delegacion.save()
        return delegacion

