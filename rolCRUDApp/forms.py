from django import forms
from rolCRUDApp.decorators import user_has_capability
from rolCRUDApp.models import TipoRol, permiso, rol
from rolCRUDApp.permisos import CAPACIDADES_WEB, permisos_asignables
from sgr_project.forms import SgrModelForm


class RolJerarquiaChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        nivel = obj.nivel_jerarquia if obj.nivel_jerarquia is not None else 'sin nivel'
        return f'{obj.nombre} ({nivel})'


class JerarquiaRolForm(forms.Form):
    rol_objetivo = RolJerarquiaChoiceField(queryset=rol.objects.none(), label='Rol')
    nivel_jerarquia = forms.IntegerField(
        min_value=1, max_value=250, label='Nivel de jerarquía',
    )

    def __init__(self, *args, roles, nivel_actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['rol_objetivo'].queryset = roles
        if nivel_actor is not None:
            self.fields['nivel_jerarquia'] = forms.IntegerField(
                min_value=nivel_actor + 1, max_value=250, label='Nivel de jerarquía',
            )


class RolForm(SgrModelForm):
    permisos = forms.ModelMultipleChoiceField(
        queryset=permiso.objects.filter(activo=True),
        widget=forms.CheckboxSelectMultiple,
        required=False

    )
    tipo_rol = forms.ChoiceField(
        label='Tipo de rol',
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['permisos'].queryset = permisos_asignables(user)
        self.fields['tipo_rol'].choices = [
            (tipo.codigo, tipo.nombre) for tipo in TipoRol.objects.filter(activo=True)
            if tipo.codigo != 'admin' or (user and user.is_superuser)
        ]

        self.fields['funcion_institucional'].disabled = not (user and user.is_superuser)
        for capacidad in CAPACIDADES_WEB:
            self.fields[capacidad].disabled = not (user and user_has_capability(user, capacidad))

    def _save_m2m(self):
        seleccionados = self.cleaned_data['permisos']
        no_editables = self.instance.permisos.exclude(
            pk__in=self.fields['permisos'].queryset.values('pk'),
        )
        self.cleaned_data['permisos'] = seleccionados | no_editables
        try:
            super()._save_m2m()
        finally:
            self.cleaned_data['permisos'] = seleccionados
        self.instance.asignaciones_permisos.filter(
            permiso__in=seleccionados, activo=False,
        ).update(activo=True)

    def clean_funcion_institucional(self):
        funcion = self.cleaned_data['funcion_institucional'] or None
        if self.instance.funcion_institucional == rol.FuncionInstitucional.DELEGADO and funcion != self.instance.funcion_institucional:
            from gestion_institucional.models import Delegacion

            if Delegacion.objects.filter(
                delegado_id__in=self.instance.asignaciones_usuarios.values('user_id'),
            ).exists():
                raise forms.ValidationError('Retira primero a los delegados que utilizan este rol.')
        return funcion

    class Meta:
        model = rol
        fields = ['nombre', 'descripcion', 'tipo_rol', 'ambito_acceso', 'funcion_institucional', 'permisos', 'valida_evidencias', 'abrir_periodos', 'consultar_auditoria', 'reasigna_compromisos', 'estado']
        widgets = {
            'funcion_institucional': forms.Select(attrs={'class': 'form-select'}),
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control'}),
            'ambito_acceso': forms.Select(attrs={'class': 'form-select'}),
            'permisos': forms.SelectMultiple(attrs={'class': 'form-select'}),
            'valida_evidencias': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'abrir_periodos': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'consultar_auditoria': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'estado': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class TipoRolForm(SgrModelForm):
    textos_coherentes = ('nombre',)

    class Meta:
        model = TipoRol
        fields = ['codigo', 'nombre', 'descripcion', 'activo']
        widgets = {
            'codigo': forms.TextInput(attrs={'class': 'form-control'}),
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'activo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
