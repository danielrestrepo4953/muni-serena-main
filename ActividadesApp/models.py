from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone

from ficha_desempeno.models import Funcionario, ItemDesempeno
from sgr_project.codigos import generar_codigo
from sgr_project.fields import EncryptedCharField, EncryptedTextField
from sgr_project.softdelete import SoftDeleteModel
from sgr_project.validators import validar_nombre, validar_texto_coherente


def ruta_evidencia(instance, nombre_archivo):
	return f'evidencias/actividades/{instance.actividad.codigo_evidencia}/{nombre_archivo}'


def actividad_en_periodo_cerrado(actividad):
	from configurarMetasApp.models import Periodo, periodo_cerrado_en
	from gestorPeriodosApp.models import ProgramacionPeriodo

	item = actividad.item
	if item is not None:
		if item.programacion_id:
			return item.programacion.estado == ProgramacionPeriodo.ESTADO_CERRADO
		if item.item_meta_id:
			return item.item_meta.periodo.estado == Periodo.ESTADO_CERRADO

	return periodo_cerrado_en(
		actividad.fecha,
		delegacion=actividad.delegacion or actividad.funcionario.delegacion,
	)


def periodo_de_actividad(actividad):
	from configurarMetasApp.models import periodo_en

	item = actividad.item
	if item is not None:
		if item.programacion_id:
			return item.programacion.periodo
		if item.item_meta_id:
			return item.item_meta.periodo
	return periodo_en(actividad.fecha, delegacion=actividad.delegacion or actividad.funcionario.delegacion)


def programacion_de_actividad(actividad):
	item = actividad.item
	if item is not None and item.programacion_id:
		return item.programacion
	return None


class Actividad(SoftDeleteModel):
	ESTADO_PENDIENTE = 'Pendiente'
	ESTADO_APROBADA = 'Aprobada'
	ESTADO_RECHAZADA = 'Rechazada'
	ESTADO_CORRECCION = 'Correccion solicitada'
	ESTADO_CERRADA = 'Cerrada'

	ESTADOS = [
		(ESTADO_PENDIENTE, 'Pendiente de verificacion'),
		(ESTADO_APROBADA, 'Aprobada'),
		(ESTADO_RECHAZADA, 'Rechazada'),
		(ESTADO_CORRECCION, 'Correccion solicitada'),
		(ESTADO_CERRADA, 'Cerrada'),
	]

	cuenta = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		on_delete=models.PROTECT,
		related_name='actividades_app_registradas',
		verbose_name='Cuenta del funcionario',
	)
	funcionario = models.ForeignKey(
		Funcionario,
		on_delete=models.PROTECT,
		related_name='actividades_app',
		verbose_name='Funcionario',
	)
	delegacion = models.ForeignKey(
		'gestion_institucional.Delegacion', on_delete=models.PROTECT, null=True, blank=True,
		related_name='actividades_registradas',
	)
	vecino = models.ForeignKey('vecinosApp.Vecino', on_delete=models.SET_NULL, null=True, blank=True)
	registrado_por = models.ForeignKey(
		settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
		related_name='actividades_creadas',
	)
	fecha = models.DateField('Fecha', default=timezone.localdate)
	descripcion = models.TextField('Actividad', validators=[validar_texto_coherente])
	contacto = models.CharField('Contacto solicitante', max_length=120, validators=[validar_nombre])
	telefono = EncryptedCharField('Telefono solicitante', max_length=255)
	item = models.ForeignKey(
		ItemDesempeno,
		on_delete=models.PROTECT,
		related_name='actividades_app',
		verbose_name='Item de desempeno',
		null=True,
		blank=True,
	)
	cantidad = models.PositiveIntegerField('Cantidad', default=1)
	legacy_id = models.PositiveIntegerField(
		'ID actividad legacy', null=True, blank=True, unique=True, editable=False,
	)
	compromiso = models.ForeignKey(
		'agenda_colectiva.Compromiso',
		on_delete=models.SET_NULL,
		null=True,
		blank=True,
		related_name='actividades_app',
		verbose_name='Compromiso de agenda',
	)
	codigo_evidencia = models.CharField(
		'Codigo de evidencias',
		max_length=20,
		unique=True,
		editable=False,
		default='',
	)
	estado = models.CharField('Estado', max_length=30, choices=ESTADOS, default=ESTADO_PENDIENTE)
	avance_aplicado = models.BooleanField('Avance aplicado', default=False, editable=False)
	aplicado_en = models.DateTimeField('Avance aplicado el', null=True, blank=True, editable=False)
	verificador = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		on_delete=models.SET_NULL,
		null=True,
		blank=True,
		related_name='actividades_app_verificadas',
		verbose_name='Verificador',
	)
	verificado_en = models.DateTimeField('Verificada el', null=True, blank=True, editable=False)
	observacion_verificacion = models.TextField('Observacion de verificacion', blank=True)
	creado_en = models.DateTimeField('Creada el', auto_now_add=True, editable=False)

	class Meta:
		verbose_name = 'Actividad registrada'
		verbose_name_plural = 'Actividades registradas'
		ordering = ['-fecha', '-id']
		base_manager_name = 'objects'

	def hard_delete(self, using=None, keep_parents=False):
		return super().hard_delete(using=using, keep_parents=keep_parents)

	def clean(self):
		super().clean()
		if self.fecha and self.fecha > timezone.localdate():
			raise ValidationError({'fecha': 'La fecha no puede ser futura.'})
		if self.item_id and self.funcionario_id and self.item.funcionario_id != self.funcionario_id:
			raise ValidationError({'item': 'El item debe pertenecer al funcionario que registra la actividad.'})
		if self.cuenta_id and self.funcionario_id and self.funcionario.cuenta_id != self.cuenta_id:
			raise ValidationError({'cuenta': 'La cuenta debe corresponder al funcionario seleccionado.'})
		if self.compromiso_id:
			if self.compromiso.responsable_id != self.cuenta_id:
				raise ValidationError({'compromiso': 'El compromiso debe pertenecer al funcionario que registra la actividad.'})
			if self.compromiso.territorio_id != (self.delegacion_id or self.funcionario.delegacion_id):
				raise ValidationError({'compromiso': 'El compromiso debe pertenecer a la delegacion del funcionario.'})

	def save(self, *args, **kwargs):
		if self._state.adding and self.delegacion_id is None and self.funcionario_id:
			self.delegacion_id = self.funcionario.delegacion_id
		if self._state.adding and self.registrado_por_id is None:
			self.registrado_por_id = self.cuenta_id
		if not self.codigo_evidencia:
			self.codigo_evidencia = generar_codigo('EVD')
		super().save(*args, **kwargs)

	def __str__(self):
		return f'ACT-{self.pk} {self.descripcion[:40]}'


class EvidenciaActividad(models.Model):
	actividad = models.ForeignKey(
		Actividad,
		on_delete=models.CASCADE,
		related_name='evidencias',
		verbose_name='Actividad',
	)
	archivo = models.FileField(
		'Archivo',
		upload_to=ruta_evidencia,
		validators=[FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp', 'gif', 'pdf', 'xls', 'xlsx', 'doc', 'docx', 'txt'])],
	)
	subido_por = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		on_delete=models.PROTECT,
		related_name='evidencias_actividades_subidas',
		verbose_name='Subida por',
	)
	subido_en = models.DateTimeField('Subida el', auto_now_add=True, editable=False)

	class Meta:
		verbose_name = 'Evidencia de actividad'
		verbose_name_plural = 'Evidencias de actividades'
		ordering = ['-subido_en']

	@property
	def codigo_evidencia(self):
		return self.actividad.codigo_evidencia

	def __str__(self):
		return f'{self.actividad.codigo_evidencia} - {self.archivo.name}'


class VerificacionActividad(models.Model):
	actividad = models.ForeignKey(
		Actividad,
		on_delete=models.CASCADE,
		related_name='historial_verificaciones',
		verbose_name='Actividad',
	)
	estado = models.CharField('Resultado', max_length=30, choices=Actividad.ESTADOS)
	verificador = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		on_delete=models.PROTECT,
		related_name='verificaciones_actividades',
		verbose_name='Verificador',
	)
	observacion = EncryptedTextField('Observacion', blank=True)
	creado_en = models.DateTimeField('Fecha', auto_now_add=True)

	class Meta:
		verbose_name = 'Verificacion de actividad'
		verbose_name_plural = 'Historial de verificaciones'
		ordering = ['-creado_en']

	def __str__(self):
		return f'{self.actividad.codigo_evidencia} - {self.estado}'
