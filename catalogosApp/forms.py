from django import forms
from django.contrib.auth import get_user_model

from sgr_project.forms import SgrModelForm

from .models import ActividadServicio, AreaApoyo, Cargo, SubAtencion, TipoAtencion, Unidad

User = get_user_model()


class UsuariosAreaApoyoWidget(forms.CheckboxSelectMultiple):
    template_name = 'catalogosApp/widgets/area_apoyo_usuarios.html'
    option_template_name = 'catalogosApp/widgets/area_apoyo_usuario_option.html'

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        option['username'] = self.usernames.get(str(value), str(label))
        return option


class CargoForm(SgrModelForm):
    class Meta:
        model = Cargo
        fields = ['nombre', 'unidad', 'descripcion', 'estado']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'unidad': forms.Select(attrs={'class': 'form-select'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'estado': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['unidad'].queryset = Unidad.objects.filter(estado=True).order_by('nombre')


class UnidadForm(SgrModelForm):
    class Meta:
        model = Unidad
        fields = ['nombre', 'descripcion', 'estado']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'estado': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class AreaApoyoForm(SgrModelForm):
    nombre = forms.CharField(
        max_length=20,
        widget=forms.TextInput(attrs={'class': 'form-control', 'maxlength': 20}),
    )
    descripcion = forms.CharField(
        max_length=200,
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'maxlength': 200}),
    )

    class Meta:
        model = AreaApoyo
        fields = ['nombre', 'descripcion', 'usuarios', 'estado']
        widgets = {
            'usuarios': UsuariosAreaApoyoWidget(),
            'estado': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        usuarios = User.objects.order_by('username')
        self.fields['usuarios'].queryset = usuarios
        self.fields['usuarios'].widget.usernames = dict(usuarios.values_list('pk', 'username'))


class TipoAtencionForm(SgrModelForm):
    class Meta:
        model = TipoAtencion
        fields = ['nombre', 'unidad', 'descripcion', 'estado']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'unidad': forms.Select(attrs={'class': 'form-select'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'estado': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class SubAtencionForm(SgrModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['tipo_atencion'].queryset = TipoAtencion.objects.filter(retirado=False)

    class Meta:
        model = SubAtencion
        fields = ['nombre', 'tipo_atencion', 'descripcion', 'estado']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'tipo_atencion': forms.Select(attrs={'class': 'form-select'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'estado': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class ActividadServicioForm(SgrModelForm):
    class Meta:
        model = ActividadServicio
        fields = ['nombre', 'descripcion', 'estado']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'estado': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
