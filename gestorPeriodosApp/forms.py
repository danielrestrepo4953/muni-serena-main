from django import forms

from configurarMetasApp.models import Periodo


class ProgramacionGlobalForm(forms.Form):
	periodo = forms.ModelChoiceField(
		label='Usar un período existente',
		queryset=Periodo.objects.none(),
		required=False,
		empty_label='— Crear un período nuevo —',
		widget=forms.Select(attrs={'class': 'form-select'}),
	)
	nuevo_periodo_nombre = forms.CharField(
		label='Nombre del nuevo período',
		required=False,
		max_length=100,
		widget=forms.TextInput(attrs={
			'class': 'form-control',
			'placeholder': 'Ej: Gestión 2026',
			'data-nuevo-periodo': True,
		}),
	)
	clonar_items_de = forms.ModelChoiceField(
		label='Copiar ítems y ponderaciones de',
		queryset=Periodo.objects.none(),
		required=False,
		empty_label='— Sin copiar ítems —',
		widget=forms.Select(attrs={'class': 'form-select'}),
	)
	umbral_minimo_cumplimiento = forms.DecimalField(
		label='Umbral mínimo (%)',
		required=False,
		initial=80,
		min_value=0,
		max_value=100, max_digits=5, decimal_places=2,
		widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
	)
	maximo_computable = forms.DecimalField(
		label='Máximo computable (%)',
		required=False,
		initial=150,
		min_value=0, max_digits=5, decimal_places=2,
		widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
	)
	semaforo_verde = forms.DecimalField(
		label='Semáforo verde (%)',
		required=False,
		initial=80,
		min_value=0,
		max_value=100, max_digits=5, decimal_places=2,
		widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
	)
	semaforo_ambar = forms.DecimalField(
		label='Semáforo ámbar (%)',
		required=False,
		initial=60,
		min_value=0,
		max_value=100, max_digits=5, decimal_places=2,
		widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
	)
	fecha_inicio = forms.DateField(
		label='Inicio programado',
		widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
	)
	fecha_fin = forms.DateField(
		label='Término programado',
		widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
	)

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		periodos = Periodo.objects.order_by('-creado_en')
		self.fields['periodo'].queryset = periodos.filter(items__estado=True).distinct()
		self.fields['clonar_items_de'].queryset = periodos

	def clean(self):
		datos = super().clean()
		inicio = datos.get('fecha_inicio')
		fin = datos.get('fecha_fin')
		if inicio and fin and fin <= inicio:
			self.add_error('fecha_fin', 'El término debe ser posterior al inicio.')
		if not datos.get('periodo') and not (datos.get('nuevo_periodo_nombre') or '').strip():
			self.add_error(
				'nuevo_periodo_nombre',
				'Escribe el nombre del período nuevo o elige uno existente.',
			)
		for campo in ('umbral_minimo_cumplimiento', 'maximo_computable', 'semaforo_verde', 'semaforo_ambar'):
			if datos.get(campo) is None and campo not in self.errors:
				datos[campo] = self.fields[campo].initial
		verde = datos.get('semaforo_verde')
		ambar = datos.get('semaforo_ambar')
		if verde is not None and ambar is not None and ambar >= verde:
			self.add_error('semaforo_ambar', 'El semáforo ámbar no puede superar al verde.')
		umbral = datos.get('umbral_minimo_cumplimiento')
		maximo = datos.get('maximo_computable')
		if umbral is not None and maximo is not None and umbral > maximo:
			self.add_error('maximo_computable', 'El máximo computable debe ser mayor o igual al umbral.')
		return datos
