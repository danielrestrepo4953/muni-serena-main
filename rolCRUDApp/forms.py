from collections import OrderedDict
from decimal import Decimal

from django import forms
from django.forms.models import ModelChoiceIterator
from configurarMetasApp.models import ItemMeta
from rolCRUDApp.decorators import user_has_capability
from rolCRUDApp.models import TipoRol, permiso, rol
from rolCRUDApp.permisos import CAPACIDADES_WEB, permisos_asignables
from sgr_project.forms import SgrModelForm


class ItemsPorPeriodoIterator(ModelChoiceIterator):
    def __iter__(self):
        grupos = OrderedDict()
        items = self.queryset.select_related('periodo').order_by(
            'periodo__creado_en', 'periodo__nombre', 'nombre',
        )
        for item in items:
            nombre_periodo, opciones = grupos.setdefault(item.periodo_id, (item.periodo.nombre, []))
            opciones.append((item.pk, item.nombre))
        yield from ((nombre, opciones) for nombre, opciones in grupos.values())


class ItemsPorPeriodoField(forms.ModelMultipleChoiceField):
    """Ítems de meta agrupados por período de medición (RF-003)."""

    iterator = ItemsPorPeriodoIterator


class RolForm(SgrModelForm):
    permisos = forms.ModelMultipleChoiceField(
        queryset=permiso.objects.filter(activo=True),
        widget=forms.CheckboxSelectMultiple,
        required=False

    )
    items = ItemsPorPeriodoField(
        label='Ítems de meta asignados',
        queryset=ItemMeta.objects.filter(estado=True),
        widget=forms.SelectMultiple(attrs={'class': 'form-select', 'size': '10'}),
        required=False,
        help_text='Ítems de meta (indicadores y elementos) que este rol tendrá asignados. '
                  'Aparecen agrupados por período de medición.',
    )
    tipo_rol = forms.ChoiceField(
        label='Tipo de rol',
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['permisos'].queryset = permisos_asignables(user)
        self.fields['items'].queryset = ItemMeta.objects.filter(estado=True).select_related('periodo')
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

    def clean_items(self):
        items = self.cleaned_data.get('items')
        if items is None:
            return items

        actuales = set(self.instance.items.values_list('pk', flat=True)) if self.instance.pk else set()
        seleccionados = {item.pk for item in items}
        if actuales == seleccionados:
            return items

        periodos_ids = ItemMeta.objects.filter(
            pk__in=actuales | seleccionados,
        ).values_list('periodo_id', flat=True).distinct()
        for periodo_id in periodos_ids:
            total = sum(
                (item.ponderacion for item in items if item.periodo_id == periodo_id),
                Decimal('0'),
            )
            if total not in (Decimal('0'), Decimal('100')):
                raise forms.ValidationError(
                    f'Los ítems del período deben sumar 100% para este rol (actual: {total}%).'
                )
        return items

    class Meta:
        model = rol
        fields = ['nombre', 'descripcion', 'tipo_rol', 'ambito_acceso', 'funcion_institucional', 'permisos', 'items', 'valida_evidencias', 'abrir_periodos', 'consultar_auditoria', 'reasigna_compromisos', 'estado']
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