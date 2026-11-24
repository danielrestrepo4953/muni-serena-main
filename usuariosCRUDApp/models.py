from django.core.exceptions import ValidationError
from django.db import models

from sgr_project.crypto import indice_ciego
from sgr_project.fields import EncryptedCharField
from sgr_project.validators import es_cargo_alcalde, validar_correo, validar_nombre


class usuario(models.Model):
    nombres = models.CharField(max_length=100, validators=[validar_nombre])
    apellido_paterno = models.CharField(max_length=100, validators=[validar_nombre])
    apellido_materno = models.CharField(max_length=100, validators=[validar_nombre])
    correo = EncryptedCharField(max_length=255, validators=[validar_correo])
    correo_hash = models.CharField(
        'Huella correo', max_length=64, unique=True, null=True, blank=True, editable=False,
    )
    telefono = EncryptedCharField(max_length=255)
    delegacion = models.ForeignKey(
        'gestion_institucional.Delegacion',
        on_delete=models.PROTECT,
        verbose_name='Delegación',
        null=True,
        blank=True,
        help_text='Obligatoria para toda la escala de trabajadores. Solo el Alcalde puede no tener.',
    )
    roles = models.ForeignKey(
        'rolCRUDApp.rol',
        on_delete=models.RESTRICT,
        verbose_name='Cargo',
    )
    items = models.ManyToManyField('configurarMetasApp.ItemMeta', through='UsuarioItem', blank=True)
    estado_cuenta = models.BooleanField(default=True)
    password = models.CharField(max_length=128, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    fecha_modificacion = models.DateTimeField(auto_now=True, null=True, blank=True)
    ultimo_acceso = models.DateTimeField(blank=True, null=True)

    def save(self, *args, **kwargs):
        self.correo_hash = indice_ciego(self.correo)
        super().save(*args, **kwargs)

    @property
    def es_alcalde(self):
        """True si su cargo (rol) corresponde al Alcalde."""
        return self.roles_id is not None and es_cargo_alcalde(self.roles.nombre)

    def clean(self):
        super().clean()
        if self.delegacion_id is None and not self.es_alcalde:
            raise ValidationError({
                'delegacion': 'Cada trabajador debe estar ligado a una delegación (solo el Alcalde puede no tener).',
            })

    def __str__(self):
        return f'{self.nombres} {self.apellido_paterno} {self.apellido_materno}'

    class Meta:
        db_table = "usuarios"
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"
        ordering = ['apellido_paterno', 'apellido_materno', 'nombres']


class UsuarioItem(models.Model):
    usuario = models.ForeignKey(
        usuario,
        on_delete=models.CASCADE,
        related_name='asignaciones_items',
    )
    item = models.ForeignKey(
        'configurarMetasApp.ItemMeta',
        on_delete=models.CASCADE,
        related_name='asignaciones_usuarios',
    )
    fecha_asignacion = models.DateTimeField(auto_now_add=True)
    activo = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['usuario', 'item'], name='usuario_item_unico'),
        ]
