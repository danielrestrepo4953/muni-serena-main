from django.conf import settings
from django.db import models

from catalogosApp.models import SubAtencion, TipoAtencion
from gestion_institucional.models import Delegacion
from sgr_project.softdelete import SoftDeleteModel
from sgr_project.validators import validar_nombre


class AtencionCiudadana(SoftDeleteModel):
    solicitante = models.CharField('Solicitante', max_length=150, validators=[validar_nombre])
    tipo = models.ForeignKey(
        TipoAtencion,
        on_delete=models.PROTECT,
        related_name='atenciones',
        verbose_name='Tipo de atención',
    )
    subatencion = models.ForeignKey(
        SubAtencion,
        on_delete=models.PROTECT,
        related_name='atenciones',
        verbose_name='Sub atención',
    )
    descripcion = models.TextField('Descripción de la atención')
    delegacion = models.ForeignKey(
        Delegacion,
        on_delete=models.PROTECT,
        related_name='atenciones_ciudadanas',
        verbose_name='Delegación',
    )
    usuario_responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='atenciones_registradas',
        verbose_name='Usuario responsable',
    )
    fecha_registro = models.DateTimeField('Fecha de registro', auto_now_add=True)

    class Meta:
        verbose_name = 'Atención ciudadana'
        verbose_name_plural = 'Atenciones ciudadanas'
        ordering = ['-fecha_registro']
        base_manager_name = 'objects'

    def __str__(self):
        return f'{self.solicitante} — {self.subatencion}'
