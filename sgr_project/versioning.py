from django.db import models


class ConflictoDeVersion(Exception):
    """El registro fue modificado por otro usuario mientras se editaba (RNF-003)."""


class VersionedModel(models.Model):
    """Bloqueo optimista simple: cada guardado incrementa `version` (RNF-003).

    La vista de edición envía la `version` que el usuario vio; si no coincide con la
    de la base, se avisa del conflicto en lugar de sobrescribir silenciosamente.
    """

    version = models.PositiveIntegerField('Versión', default=1, editable=False)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.pk:
            self.version = (self.version or 1) + 1
        super().save(*args, **kwargs)


def version_coincide(instance, version_enviada):
    """True si la versión enviada por el usuario coincide con la almacenada."""
    if version_enviada in (None, ''):
        return True
    try:
        return int(version_enviada) == int(instance.version or 1)
    except (TypeError, ValueError):
        return False
