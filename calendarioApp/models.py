from django.db import models
from django.utils import timezone

from sgr_project.softdelete import SoftDeleteModel
from sgr_project.validators import validar_texto_coherente


def trimestre_vigente(hoy=None):
    """Trimestre activo que cubre la fecha indicada (por defecto, hoy)."""
    hoy = hoy or timezone.localdate()
    return (
        Trimestre.objects.filter(
            activo=True,
            fecha_inicio__lte=hoy,
            fecha_fin__gte=hoy,
        )
        .order_by('-fecha_inicio')
        .first()
    )


class Trimestre(SoftDeleteModel):
    nombre = models.CharField('Nombre', max_length=100, validators=[validar_texto_coherente])
    fecha_inicio = models.DateField('Fecha de inicio')
    fecha_fin = models.DateField('Fecha de fin')
    activo = models.BooleanField('Activo', default=True)

    class Meta:
        verbose_name = 'Trimestre'
        verbose_name_plural = 'Trimestres'
        ordering = ['fecha_inicio']
        base_manager_name = 'objects'

    def __str__(self):
        return self.nombre
