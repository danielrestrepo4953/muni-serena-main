from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import F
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


class ControlCalendario(models.Model):
    """Fila compartida para serializar cambios del calendario."""


def bloquear_calendario():
    # El UPDATE adquiere el bloqueo antes de leer los intervalos, incluso en SQLite.
    # get_or_create también repone la fila después de un flush de la base de pruebas.
    control = ControlCalendario.objects.filter(pk=1)
    if not control.update(id=F('id')):
        ControlCalendario.objects.get_or_create(pk=1)
        control.update(id=F('id'))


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

    def clean(self):
        super().clean()
        if not self.fecha_inicio or not self.fecha_fin:
            return
        if self.fecha_fin < self.fecha_inicio:
            raise ValidationError({'fecha_fin': 'La fecha de fin no puede ser anterior a la de inicio.'})
        if self.activo and Trimestre.objects.filter(
            activo=True, fecha_inicio__lte=self.fecha_fin, fecha_fin__gte=self.fecha_inicio,
        ).exclude(pk=self.pk).exists():
            raise ValidationError('Las fechas se superponen con otro trimestre activo.')

    @transaction.atomic
    def restaurar(self):
        bloquear_calendario()
        self.refresh_from_db(from_queryset=Trimestre.all_objects.all())
        self.clean()
        super().restaurar()

    def __str__(self):
        return self.nombre
