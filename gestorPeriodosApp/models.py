from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class InstanciaProgramacion(models.Model):
	periodo = models.ForeignKey(
		'configurarMetasApp.Periodo',
		on_delete=models.PROTECT,
		related_name='instancias_programacion',
		verbose_name='Plantilla de período',
	)
	numero = models.PositiveIntegerField('Número de instancia')
	creado_por = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		on_delete=models.SET_NULL,
		null=True,
		blank=True,
		related_name='instancias_programacion_creadas',
		verbose_name='Programado por',
	)
	creado_en = models.DateTimeField('Creado el', auto_now_add=True)

	class Meta:
		verbose_name = 'Instancia de programación global'
		verbose_name_plural = 'Instancias de programación global'
		ordering = ['periodo_id', 'numero', 'pk']
		constraints = [
			models.UniqueConstraint(
				fields=['periodo', 'numero'],
				name='instancia_programacion_periodo_numero_unq',
			),
		]

	def __str__(self):
		return f'{self.periodo.nombre} · instancia {self.numero}'


class ProgramacionPeriodo(models.Model):
	ESTADO_PROGRAMADO = 'Programado'
	ESTADO_ACTIVO = 'Activo'
	ESTADO_CERRADO = 'Cerrado'
	ESTADO_CANCELADO = 'Cancelado'
	ESTADOS = [
		(ESTADO_PROGRAMADO, 'Programado'),
		(ESTADO_ACTIVO, 'Activo'),
		(ESTADO_CERRADO, 'Cerrado'),
		(ESTADO_CANCELADO, 'Cancelado'),
	]

	periodo = models.ForeignKey(
		'configurarMetasApp.Periodo',
		on_delete=models.PROTECT,
		related_name='programaciones',
		verbose_name='Período configurado',
	)
	instancia = models.ForeignKey(
		InstanciaProgramacion,
		on_delete=models.PROTECT,
		related_name='programaciones',
		verbose_name='Instancia de programación',
	)
	delegacion = models.ForeignKey(
		'gestion_institucional.Delegacion',
		on_delete=models.PROTECT,
		related_name='programaciones_periodos',
		verbose_name='Delegación',
	)
	fecha_inicio = models.DateField('Inicio programado')
	fecha_fin = models.DateField('Término programado')
	orden = models.PositiveIntegerField('Posición en la línea cronológica', default=0)
	estado = models.CharField('Estado', max_length=20, choices=ESTADOS, default=ESTADO_PROGRAMADO)
	inicio_real = models.DateField('Inicio efectivo', null=True, blank=True)
	cierre_real = models.DateField('Cierre efectivo', null=True, blank=True)
	iniciado_antes = models.BooleanField('Inicio anticipado', default=False)
	motivo_inicio_anticipado = models.TextField('Motivo de inicio anticipado', blank=True)
	creado_por = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		on_delete=models.SET_NULL,
		null=True,
		blank=True,
		related_name='programaciones_creadas',
		verbose_name='Programado por',
	)
	iniciado_por = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		on_delete=models.SET_NULL,
		null=True,
		blank=True,
		related_name='programaciones_iniciadas',
		verbose_name='Iniciado por',
	)
	creado_en = models.DateTimeField('Creado el', auto_now_add=True)
	actualizado_en = models.DateTimeField('Actualizado el', auto_now=True)

	class Meta:
		verbose_name = 'Programación de período'
		verbose_name_plural = 'Programaciones de períodos'
		ordering = ['delegacion__nombre', 'orden', 'fecha_inicio', 'pk']
		constraints = [
			models.UniqueConstraint(
				fields=['instancia', 'delegacion'],
				name='programacion_instancia_delegacion_unica',
			),
		]

	def __str__(self):
		return (
			f'{self.periodo.nombre} · instancia {self.instancia.numero} · '
			f'{self.delegacion.nombre}'
		)

	def clean(self):
		super().clean()
		if self.fecha_inicio and self.fecha_fin and self.fecha_fin < self.fecha_inicio:
			raise ValidationError({'fecha_fin': 'El término debe ser igual o posterior al inicio.'})
		if self.periodo_id and self.delegacion_id and not self.periodo.delegaciones.filter(
			pk=self.delegacion_id,
		).exists():
			raise ValidationError({
				'delegacion': 'La delegación debe estar incluida en la definición del período.',
			})
		if self.instancia_id and self.instancia.periodo_id != self.periodo_id:
			raise ValidationError({
				'instancia': 'La instancia debe corresponder a la plantilla del período.',
			})
		if self.delegacion_id and self.fecha_inicio and self.fecha_fin:
			conflictos = type(self).objects.filter(
				delegacion_id=self.delegacion_id,
				fecha_inicio__lte=self.fecha_fin,
				fecha_fin__gte=self.fecha_inicio,
			).exclude(estado__in=(self.ESTADO_CERRADO, self.ESTADO_CANCELADO))
			if self.pk:
				conflictos = conflictos.exclude(pk=self.pk)
			if conflictos.exists():
				raise ValidationError('Las fechas se superponen con otra programación de esta delegación.')
		if self.estado == self.ESTADO_ACTIVO and self.delegacion_id:
			activas = type(self).objects.filter(
				delegacion_id=self.delegacion_id,
				estado=self.ESTADO_ACTIVO,
			)
			if self.pk:
				activas = activas.exclude(pk=self.pk)
			if activas.exists():
				raise ValidationError({'estado': 'La delegación ya tiene un período activo.'})
