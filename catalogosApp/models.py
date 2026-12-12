from django.conf import settings
from django.db import models

from sgr_project.codigos import generar_codigo
from sgr_project.validators import validar_texto_coherente


class Unidad(models.Model):
    """Catálogo/unidad municipal que agrupa tipos de atención (RF-004)."""

    codigo = models.CharField('Código', max_length=40, blank=True, editable=False, default='')
    nombre = models.CharField('Nombre', max_length=100, unique=True, validators=[validar_texto_coherente])
    descripcion = models.TextField('Descripción', blank=True)
    estado = models.BooleanField('Activo', default=True)

    class Meta:
        verbose_name = 'Unidad / catálogo'
        verbose_name_plural = 'Unidades / catálogos'
        ordering = ['nombre']

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = generar_codigo('UND')
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class TipoAtencion(models.Model):
    retirado = models.BooleanField(default=False, editable=False)
    codigo = models.CharField('Código', max_length=40, blank=True, editable=False, default='')
    nombre = models.CharField('Nombre', max_length=100, unique=True, validators=[validar_texto_coherente])
    unidad = models.ForeignKey(
        Unidad,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tipos_atencion',
        verbose_name='Unidad / catálogo',
    )
    descripcion = models.TextField('Descripción', blank=True)
    estado = models.BooleanField('Activo', default=True)

    class Meta:
        verbose_name = 'Tipo de atención'
        verbose_name_plural = 'Tipos de atención'
        ordering = ['nombre']

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = generar_codigo('TAT')
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class SubAtencion(models.Model):
    codigo = models.CharField('Código', max_length=40, blank=True, editable=False, default='')
    nombre = models.CharField('Nombre', max_length=100, validators=[validar_texto_coherente])
    tipo_atencion = models.ForeignKey(
        TipoAtencion,
        on_delete=models.CASCADE,
        related_name='subatenciones',
        verbose_name='Tipo de atención',
    )
    descripcion = models.TextField('Descripción', blank=True)
    estado = models.BooleanField('Activo', default=True)

    class Meta:
        verbose_name = 'Sub atención'
        verbose_name_plural = 'Sub atenciones'
        ordering = ['tipo_atencion', 'nombre']
        unique_together = ('nombre', 'tipo_atencion')

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = generar_codigo('SAT')
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.nombre} ({self.tipo_atencion})'


class ActividadServicio(models.Model):
    """Catálogo de actividades y servicios municipales (RF-004)."""

    codigo = models.CharField('Código', max_length=40, blank=True, editable=False, default='')
    nombre = models.CharField('Nombre', max_length=120, unique=True, validators=[validar_texto_coherente])
    descripcion = models.TextField('Descripción', blank=True)
    estado = models.BooleanField('Activo', default=True)

    class Meta:
        verbose_name = 'Actividad o servicio'
        verbose_name_plural = 'Actividades y servicios'
        ordering = ['nombre']

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = generar_codigo('ACS')
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class Cargo(models.Model):
    """Catálogo de cargos municipales para fichas de desempeño (RF-004/RF-008)."""

    codigo = models.CharField('Código', max_length=40, blank=True, editable=False, default='')
    nombre = models.CharField('Nombre', max_length=120, unique=True, validators=[validar_texto_coherente])
    unidad = models.ForeignKey(
        Unidad,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cargos',
        verbose_name='Unidad / catálogo',
    )
    descripcion = models.TextField('Descripción', blank=True)
    estado = models.BooleanField('Activo', default=True)

    class Meta:
        verbose_name = 'Cargo'
        verbose_name_plural = 'Cargos'
        ordering = ['nombre']

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = generar_codigo('CAR')
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class AreaApoyo(models.Model):
    """Área de apoyo para los compromisos de la agenda colectiva (RF-004/RF-016)."""

    codigo = models.CharField('Código', max_length=40, blank=True, editable=False, default='')
    nombre = models.CharField('Nombre', max_length=120, unique=True, validators=[validar_texto_coherente])
    descripcion = models.CharField('Descripción', max_length=200, blank=True)
    usuarios = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='areas_apoyo',
        verbose_name='Usuarios del área de apoyo',
    )
    estado = models.BooleanField('Activo', default=True)

    class Meta:
        verbose_name = 'Área de apoyo'
        verbose_name_plural = 'Áreas de apoyo'
        ordering = ['nombre']

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = generar_codigo('AAP')
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre
