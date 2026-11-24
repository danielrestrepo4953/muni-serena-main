from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone

from sgr_project.codigos import generar_codigo
from sgr_project.fields import EncryptedCharField, EncryptedTextField
from sgr_project.softdelete import SoftDeleteModel
from sgr_project.validators import validar_texto_coherente

EXTENSIONES_ADJUNTO = [
    'pdf', 'jpg', 'jpeg', 'png', 'webp',
    'doc', 'docx', 'xls', 'xlsx', 'txt',
]


class Carta(SoftDeleteModel):
    ESTADO_RECIBIDA = 'Recibida'
    ESTADO_EN_TRAMITE = 'En trámite'
    ESTADO_RESPONDIDA = 'Respondida'

    ESTADOS = [
        (ESTADO_RECIBIDA, 'Recibida'),
        (ESTADO_EN_TRAMITE, 'En trámite'),
        (ESTADO_RESPONDIDA, 'Respondida'),
    ]

    codigo = models.CharField('Código', max_length=40, blank=True, editable=False, default='')
    fecha_recepcion = models.DateField('Fecha de recepción', default=timezone.localdate)
    remitente = models.CharField('Remitente', max_length=150, validators=[validar_texto_coherente])
    fono_contacto = EncryptedCharField('Fono de contacto', max_length=255, blank=True)
    asunto = models.TextField('Asunto')
    fecha_actividad = models.DateField('Fecha de la actividad', null=True, blank=True)
    encargado_seguimiento = models.CharField('Encargado de seguimiento', max_length=150, blank=True)
    dirigida_a = models.CharField('Dirigida a', max_length=150, default='Alcaldesa')
    pronunciamiento = models.CharField('Pronunciamiento', max_length=150, blank=True)
    derivada_a = models.CharField('Derivada a', max_length=150, blank=True)
    unidad = models.ForeignKey(
        'catalogosApp.Unidad',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cartas',
        verbose_name='Unidad',
    )
    observacion = EncryptedTextField('Observación', blank=True)
    compromiso = models.OneToOneField(
        'agenda_colectiva.Compromiso',
        on_delete=models.PROTECT,
        related_name='carta',
        verbose_name='Compromiso asociado',
    )
    compromiso_creado_automaticamente = models.BooleanField(
        'Compromiso creado automáticamente',
        default=False,
        editable=False,
    )
    estatus = models.CharField('Estatus', max_length=30, blank=True)
    territorio = models.ForeignKey(
        'gestion_institucional.Delegacion',
        on_delete=models.PROTECT,
        related_name='cartas',
        verbose_name='Territorio / Delegación',
    )
    estado = models.CharField(
        'Estado',
        max_length=20,
        choices=ESTADOS,
        default=ESTADO_RECIBIDA,
    )
    fecha_respuesta = models.DateField('Fecha de respuesta', null=True, blank=True)
    responsable = models.ForeignKey(
        'ficha_desempeno.Funcionario',
        on_delete=models.PROTECT,
        related_name='cartas',
        verbose_name='Responsable',
    )
    archivo = models.FileField(
        'Adjunto',
        upload_to='cartas/',
        blank=True,
        null=True,
        validators=[FileExtensionValidator(allowed_extensions=EXTENSIONES_ADJUNTO)],
        help_text='PDF, imagen, Word, Excel o texto. Máximo 10 MB.',
    )
    dias_plazo = models.PositiveSmallIntegerField('Plazo de respuesta (días)', default=15)

    class Meta:
        verbose_name = 'Carta'
        verbose_name_plural = 'Cartas'
        ordering = ['-fecha_recepcion', 'id']
        base_manager_name = 'objects'

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = generar_codigo('CTA')
        super().save(*args, **kwargs)

    @property
    def dias_restantes(self):
        return self.dias_plazo - (timezone.localdate() - self.fecha_recepcion).days

    @property
    def vencida(self):
        return self.estado != self.ESTADO_RESPONDIDA and self.dias_restantes < 0

    def __str__(self):
        return f'{self.codigo} — {self.remitente}'
