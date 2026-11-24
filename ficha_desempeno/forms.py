from decimal import Decimal
from itertools import groupby

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.forms.models import ModelChoiceField, ModelChoiceIterator

from configurarMetasApp.models import periodo_cerrado_en
from catalogosApp.models import Cargo
from gestion_institucional.models import Delegacion
from sgr_project.forms import SgrForm, SgrModelForm
from .models import Funcionario, ItemDesempeno, Reconocimiento, SemaforoAjuste

User = get_user_model()


class _FuncionarioIterator(ModelChoiceIterator):
    """Opciones del select de funcionarios agrupadas por delegación (optgroups)."""

    def __iter__(self):
        if self.field.empty_label is not None:
            yield ('', self.field.empty_label)
        for grupo, objetos in groupby(self.queryset, key=self.field.group_by):
            yield (grupo, [self.choice(objeto) for objeto in objetos])


class FuncionarioChoiceField(ModelChoiceField):
    """Select de funcionarios agrupado por delegación con etiqueta institucional."""

    iterator = _FuncionarioIterator

    def __init__(self, *args, group_by=None, **kwargs):
        self.group_by = group_by or (lambda funcionario: 'Sin delegación')
        super().__init__(*args, **kwargs)

    def label_from_instance(self, obj):
        if obj.delegacion_id:
            codigo = (obj.delegacion.codigo or '').strip()
            prefijo = f'[{codigo}] ' if codigo else ''
        else:
            prefijo = '[SIN-DEL] '
        cargo = obj.cargo_ref.nombre if obj.cargo_ref_id else obj.cargo
        return f'{prefijo}{obj.nombre} — {cargo}'


class FuncionarioForm(SgrModelForm):
    """Ficha de desempeño ligada a una cuenta de acceso del sistema (RF-008)."""

    textos_coherentes = ('cargo',)

    class Meta:
        model = Funcionario
        fields = ['cuenta', 'nombre', 'cargo_ref', 'cargo', 'delegacion', 'meta_trimestre']
        labels = {
            'cuenta': 'Cuenta de acceso',
            'nombre': 'Nombre completo',
            'cargo_ref': 'Cargo del catálogo',
            'cargo': 'Cargo (texto de respaldo)',
            'delegacion': 'Delegación',
            'meta_trimestre': 'Meta del trimestre',
        }
        widgets = {
            'cuenta': forms.Select(attrs={'class': 'form-select'}),
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'cargo_ref': forms.Select(attrs={'class': 'form-select'}),
            'cargo': forms.TextInput(attrs={'class': 'form-control'}),
            'delegacion': forms.Select(attrs={'class': 'form-select'}),
            'meta_trimestre': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['cuenta'].required = False
        self.fields['cuenta'].queryset = (
            User.objects.filter(is_superuser=False)
            .order_by('first_name', 'last_name', 'username')
        )
        self.fields['delegacion'].required = False
        self.fields['delegacion'].queryset = Delegacion.objects.filter(activo=True).order_by('nombre')
        self.fields['cargo_ref'].required = False
        self.fields['cargo_ref'].queryset = Cargo.objects.filter(estado=True).order_by('nombre')
        self.fields['cargo'].required = False

    def clean(self):
        datos = super().clean()
        cargo_ref = datos.get('cargo_ref')
        cargo = (datos.get('cargo') or '').strip()
        if not cargo_ref and not cargo:
            self.add_error('cargo_ref', 'Selecciona un cargo del catálogo o escribe un cargo de respaldo.')
        elif cargo_ref and not cargo:
            datos['cargo'] = cargo_ref.nombre
        return datos

    def save(self, commit=True):
        funcionario = super().save(commit=False)
        if funcionario.cargo_ref_id and not funcionario.cargo:
            funcionario.cargo = funcionario.cargo_ref.nombre
        if commit:
            funcionario.save()
            self.save_m2m()
        return funcionario

    def clean_cuenta(self):
        cuenta = self.cleaned_data.get('cuenta')
        if cuenta is None:
            return None
        repetidas = Funcionario.objects.filter(cuenta=cuenta)
        if self.instance.pk is not None:
            repetidas = repetidas.exclude(pk=self.instance.pk)
        if repetidas.exists():
            raise ValidationError('Esa cuenta ya tiene una ficha de desempeño asignada.')
        return cuenta


class ItemDesempenoForm(SgrModelForm):
    """Ítem de medición de una ficha; el funcionario se fija desde la vista."""

    class Meta:
        model = ItemDesempeno
        fields = ['item_meta', 'nombre', 'meta', 'avance', 'ponderador']
        labels = {
            'item_meta': 'Ítem de meta asociado',
            'nombre': 'Nombre del ítem',
            'meta': 'Meta',
            'avance': 'Avance',
            'ponderador': 'Ponderador (%)',
        }
        widgets = {
            'item_meta': forms.Select(attrs={'class': 'form-select'}),
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'meta': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'step': '0.01'}),
            'avance': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'ponderador': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'step': '0.01'}),
        }

    def __init__(self, *args, funcionario=None, **kwargs):
        super().__init__(*args, **kwargs)
        from configurarMetasApp.models import ItemMeta

        self.funcionario = funcionario or getattr(self.instance, 'funcionario', None)
        self.fields['item_meta'].queryset = ItemMeta.objects.filter(
            estado=True,
        ).select_related('periodo').order_by('periodo__nombre', 'nombre')

    def clean(self):
        datos = super().clean()
        item_meta = datos.get('item_meta')
        if item_meta is not None and self.funcionario is not None:
            repetidos = ItemDesempeno.objects.filter(
                funcionario=self.funcionario,
                item_meta=item_meta,
            )
            if self.instance.pk is not None:
                repetidos = repetidos.exclude(pk=self.instance.pk)
            if repetidos.exists():
                self.add_error(
                    'item_meta',
                    'Ese ítem de meta ya está asociado a esta ficha de desempeño.',
                )
        return datos


class ReconocimientoForm(SgrModelForm):
    textos_coherentes = ('motivo', 'efecto')

    efecto = forms.CharField(
        label='Descripción del efecto en el resultado',
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
    )

    class Meta:
        model = Reconocimiento
        fields = ['tipo', 'valor', 'motivo', 'efecto']
        labels = {
            'tipo': 'Tipo',
            'valor': 'Ajuste (puntos porcentuales)',
            'motivo': 'Motivo',
            'efecto': 'Descripción del efecto en el resultado',
        }
        widgets = {
            'tipo': forms.Select(attrs={'class': 'form-select'}),
            'valor': forms.NumberInput(attrs={
                'class': 'form-control', 'step': '0.01', 'min': '-5', 'max': '5',
            }),
            'motivo': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def clean_valor(self):
        valor = self.cleaned_data['valor']
        if abs(valor) > Decimal('5'):
            raise ValidationError('Cada ajuste debe estar entre -5 y 5 puntos porcentuales.')
        tipo = self.cleaned_data.get('tipo')
        if tipo == Reconocimiento.TIPO_FELICITACION and valor <= 0:
            raise ValidationError('Una felicitación debe aumentar el cumplimiento.')
        if tipo == Reconocimiento.TIPO_PENALIZACION and valor >= 0:
            raise ValidationError('Una penalización debe disminuir el cumplimiento.')
        return valor


class ReversionReconocimientoForm(SgrForm):
    textos_coherentes = ('motivo',)

    motivo = forms.CharField(
        label='Motivo de la reversión',
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
    )


class SemaforoAjusteForm(SgrModelForm):
    class Meta:
        model = SemaforoAjuste
        fields = ['licencias', 'vacaciones', 'emergencias', 'compensatorios']
        labels = {
            'licencias': 'Licencias',
            'vacaciones': 'Vacaciones',
            'emergencias': 'Emergencias',
            'compensatorios': 'Compensatorios administrativos',
        }
        widgets = {
            'licencias': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'vacaciones': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'emergencias': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'compensatorios': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
        }

    def clean(self):
        datos = super().clean()
        total = sum(int(datos.get(campo) or 0) for campo in (
            'licencias', 'vacaciones', 'emergencias', 'compensatorios',
        ))
        if self.instance.periodo_id and self.instance.periodo.dias_totales:
            if total >= self.instance.periodo.dias_totales:
                raise ValidationError('Las ausencias no pueden consumir todos los días del período.')
        return datos
