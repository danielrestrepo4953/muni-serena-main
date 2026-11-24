from django import forms

from catalogosApp.models import SubAtencion, TipoAtencion
from gestion_institucional.models import Delegacion
from sgr_project.forms import SgrModelForm
from .models import AtencionCiudadana


class AtencionCiudadanaForm(SgrModelForm):
    class Meta:
        model = AtencionCiudadana
        fields = ['solicitante', 'tipo', 'subatencion', 'descripcion', 'delegacion']
        widgets = {
            'solicitante': forms.TextInput(attrs={'class': 'form-control'}),
            'tipo': forms.Select(attrs={'class': 'form-select'}),
            'subatencion': forms.Select(attrs={'class': 'form-select'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'delegacion': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, delegacion_fija=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.delegacion_fija = delegacion_fija
        self.fields['tipo'].queryset = TipoAtencion.objects.filter(estado=True)
        self.fields['subatencion'].queryset = SubAtencion.objects.filter(estado=True)
        if delegacion_fija is not None:
            self.fields.pop('delegacion')
        else:
            self.fields['delegacion'].queryset = Delegacion.objects.filter(activo=True)

    def clean(self):
        cleaned = super().clean()
        tipo = cleaned.get('tipo')
        sub = cleaned.get('subatencion')
        if tipo and sub and sub.tipo_atencion_id != tipo.pk:
            self.add_error('subatencion', 'La sub atención no corresponde al tipo de atención seleccionado.')
        return cleaned
