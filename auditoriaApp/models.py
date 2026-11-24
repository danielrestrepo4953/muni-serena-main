from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models


class RegistroAuditoria(models.Model):
    fecha = models.DateField('Fecha')
    hora = models.TimeField('Hora')
    usuario = models.CharField('Usuario', max_length=80)
    evento = models.CharField('Evento', max_length=150)
    identificador = models.CharField('Identificador único', max_length=50, unique=True)
    ip = models.GenericIPAddressField('Dirección IP', null=True, blank=True)
    valor_antiguo = models.CharField('Valor antiguo', max_length=200, blank=True)
    valor_nuevo = models.CharField('Valor nuevo', max_length=200, blank=True)

    class Meta:
        verbose_name = 'Registro de auditoría'
        verbose_name_plural = 'Registros de auditoría'
        ordering = ['-fecha', '-hora']

    def __str__(self):
        return f'{self.identificador} · {self.evento}'


class Alerta(models.Model):
    """Alerta generada por vencimientos, evidencias pendientes o inactividad (RF-037)."""

    TIPO_VENCIMIENTO = 'Vencimiento'
    TIPO_EVIDENCIA = 'Evidencia pendiente'
    TIPO_INACTIVIDAD = 'Usuario inactivo'
    TIPO_UMBRAL = 'Avance bajo umbral'

    TIPOS = [
        (TIPO_VENCIMIENTO, 'Vencimiento de compromiso'),
        (TIPO_EVIDENCIA, 'Evidencia pendiente'),
        (TIPO_INACTIVIDAD, 'Usuario inactivo'),
        (TIPO_UMBRAL, 'Avance bajo umbral'),
    ]
    SEVERIDADES = [('info', 'Informativa'), ('media', 'Media'), ('alta', 'Alta')]

    tipo = models.CharField('Tipo', max_length=40, choices=TIPOS)
    severidad = models.CharField('Severidad', max_length=10, choices=SEVERIDADES, default='media')
    mensaje = models.CharField('Mensaje', max_length=255)
    referencia = models.CharField('Referencia', max_length=120, blank=True)
    delegacion = models.ForeignKey(
        'gestion_institucional.Delegacion',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='alertas',
    )
    leida = models.BooleanField('Leída', default=False)
    creada_en = models.DateTimeField('Creada el', auto_now_add=True)

    class Meta:
        verbose_name = 'Alerta'
        verbose_name_plural = 'Alertas'
        ordering = ['-creada_en']

    def __str__(self):
        return self.mensaje


class Comentario(models.Model):
    """Comentario o consulta sobre cualquier registro (RF-035)."""

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    registro = GenericForeignKey('content_type', 'object_id')
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='comentarios',
    )
    texto = models.TextField('Comentario')
    creado_en = models.DateTimeField('Creado el', auto_now_add=True)

    class Meta:
        verbose_name = 'Comentario'
        verbose_name_plural = 'Comentarios'
        ordering = ['creado_en']

    def __str__(self):
        return self.texto[:50]
