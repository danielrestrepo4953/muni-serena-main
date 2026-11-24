"""Borrado lógico reutilizable para los registros críticos del SGR.

Los modelos que heredan ``SoftDeleteModel`` conservan la fila y se marcan con
``eliminado=True``. ``objects`` oculta los eliminados; ``all_objects`` permite
listarlos y restaurarlos desde la papelera.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone


class SoftDeleteQuerySet(models.QuerySet):
    """Queryset que convierte ``delete()`` en un borrado lógico."""

    def delete(self):
        return self.update(eliminado=True, eliminado_en=timezone.now())

    def hard_delete(self):
        return super().delete()

    def alive(self):
        return self.filter(eliminado=False)

    def dead(self):
        return self.filter(eliminado=True)


class SoftDeleteManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    """Manager por defecto: solo registros vigentes."""

    def get_queryset(self):
        return super().get_queryset().filter(eliminado=False)


class AllObjectsManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    """Manager sin filtro, para la papelera y la restauración."""


class SoftDeleteModel(models.Model):
    eliminado = models.BooleanField('Eliminado', default=False, db_index=True)
    eliminado_en = models.DateTimeField('Eliminado el', null=True, blank=True)
    eliminado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+',
        verbose_name='Eliminado por',
    )

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False, user=None):
        self.eliminado = True
        self.eliminado_en = timezone.now()
        if user is not None and getattr(user, 'is_authenticated', False):
            self.eliminado_por = user
        self.save(update_fields=['eliminado', 'eliminado_en', 'eliminado_por'])

    def hard_delete(self, using=None, keep_parents=False):
        return super().delete(using=using, keep_parents=keep_parents)

    def restaurar(self):
        # ``save()`` no sirve aquí: el manager base filtra ``eliminado=False``
        # y el UPDATE no encontraría la fila. Se actualiza por el manager total.
        self.__class__.all_objects.filter(pk=self.pk).update(
            eliminado=False, eliminado_en=None, eliminado_por=None,
        )
        self.eliminado = False
        self.eliminado_en = None
        self.eliminado_por = None
