from django.conf import settings
from django.db import models

from sgr_project.codigos import generar_codigo
from sgr_project.crypto import huella_rut
from sgr_project.fields import EncryptedCharField


class SecurityProfile(models.Model):
	PURPOSE_VERIFY = 'verify'
	PURPOSE_RESET = 'reset'
	PURPOSE_CHANGE = 'change'
	PURPOSE_LOGIN = 'login'
	PURPOSES = [
		(PURPOSE_VERIFY, 'Verificación de correo'),
		(PURPOSE_RESET, 'Recuperación de contraseña'),
		(PURPOSE_CHANGE, 'Cambio de contraseña'),
		(PURPOSE_LOGIN, 'Código de inicio de sesión'),
	]

	user = models.OneToOneField(
		settings.AUTH_USER_MODEL,
		on_delete=models.CASCADE,
		related_name='security_profile',
	)
	delegacion = models.ForeignKey(
		'gestion_institucional.Delegacion',
		on_delete=models.SET_NULL,
		null=True,
		blank=True,
		related_name='cuentas_acceso',
		verbose_name='Delegación',
	)
	delegaciones_autorizadas = models.ManyToManyField(
		'gestion_institucional.Delegacion',
		blank=True,
		related_name='cuentas_con_acceso',
		verbose_name='Delegaciones autorizadas',
	)
	correo_verificado = models.BooleanField(default=False)
	activar_al_verificar = models.BooleanField(default=False)
	debe_cambiar_contrasena = models.BooleanField(
		default=False,
		help_text='La cuenta tiene una contraseña temporal y debe cambiarla al ingresar.',
	)
	codigo_verificacion = models.CharField(max_length=128, blank=True)
	tipo_codigo = models.CharField(max_length=10, choices=PURPOSES, blank=True)
	fecha_codigo = models.DateTimeField(null=True, blank=True)
	intentos_verificacion = models.PositiveSmallIntegerField(default=0)
	bloqueado_hasta = models.DateTimeField(null=True, blank=True)
	ultimo_envio_codigo = models.DateTimeField(null=True, blank=True)
	envios_recuperacion = models.PositiveSmallIntegerField(default=0)
	ventana_recuperacion_inicio = models.DateTimeField(null=True, blank=True)
	recuperacion_en_curso = models.BooleanField(default=False)
	tour_completado = models.BooleanField(
		'Tour de bienvenida completado',
		default=False,
		help_text='El tour interactivo se muestra solo en el primer ingreso.',
	)
	two_factor_enabled = models.BooleanField(
		'Autenticación en dos pasos',
		default=False,
		help_text='Solicita un código TOTP o un código por correo al iniciar sesión.',
	)
	totp_secret = EncryptedCharField('Secreto TOTP', max_length=255, blank=True)
	totp_confirmado_en = models.DateTimeField('TOTP confirmado el', null=True, blank=True)
	totp_ultimo_paso = models.PositiveBigIntegerField('Último paso TOTP usado', null=True, blank=True)
	rut = EncryptedCharField('RUT institucional', max_length=255, blank=True)
	rut_hash = models.CharField(
		'Huella RUT', max_length=64, unique=True, null=True, blank=True, editable=False,
	)
	codigo_funcionario = models.CharField(
		'Código de funcionario/a',
		max_length=40,
		unique=True,
		null=True,
		blank=True,
		editable=False,
		help_text='Identificador institucional generado automáticamente.',
	)

	def save(self, *args, **kwargs):
		self.rut_hash = huella_rut(self.rut)
		if not self.codigo_funcionario:
			self.codigo_funcionario = generar_codigo('FUN')
		campos = kwargs.get('update_fields')
		if campos is not None:
			kwargs['update_fields'] = list(
				dict.fromkeys([*campos, 'rut_hash', 'codigo_funcionario'])
			)
		super().save(*args, **kwargs)

	def __str__(self):
		return f'Seguridad de {self.user.get_username()}'


class PasskeyCredential(models.Model):
	"""Credencial WebAuthn registrada por una cuenta."""

	user = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		on_delete=models.CASCADE,
		related_name='passkeys',
		verbose_name='Cuenta',
	)
	credential_id = models.CharField('ID de credencial', max_length=255, unique=True)
	public_key = models.TextField('Clave pública')
	sign_count = models.PositiveBigIntegerField('Contador de firmas', default=0)
	device_type = models.CharField('Tipo de dispositivo', max_length=40, blank=True)
	backed_up = models.BooleanField('Sincronizada', default=False)
	transports = models.CharField('Transportes', max_length=120, blank=True)
	nombre = models.CharField('Nombre', max_length=80, blank=True)
	creado_en = models.DateTimeField('Creada el', auto_now_add=True)
	ultimo_uso = models.DateTimeField('Último uso', null=True, blank=True)

	class Meta:
		verbose_name = 'Passkey'
		verbose_name_plural = 'Passkeys'
		ordering = ['-creado_en']

	def __str__(self):
		return self.nombre or f'Passkey de {self.user.get_username()}'


class LoginAttempt(models.Model):
	identificador = models.CharField(max_length=64, unique=True)
	intentos = models.PositiveSmallIntegerField(default=0)
	bloqueado_hasta = models.DateTimeField(null=True, blank=True)
	actualizado_en = models.DateTimeField(auto_now=True)

	class Meta:
		verbose_name = 'Intento de inicio de sesión'
		verbose_name_plural = 'Intentos de inicio de sesión'

	def __str__(self):
		return self.identificador
