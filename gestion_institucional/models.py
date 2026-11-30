from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from sgr_project.codigos import generar_codigo
from sgr_project.validators import validar_direccion, validar_nombre, validar_texto_coherente

from .ubicacion import coordenadas_de_comuna, url_satelital


class Delegacion(models.Model):
    TIPO_URBANA = 'Urbana'
    TIPO_COSTERA = 'Costera'
    TIPO_RURAL = 'Rural Dispersa'
    TIPO_PATRIMONIAL = 'Urbana/Patrimonial'

    TIPOS = [
        (TIPO_URBANA, 'Urbana'),
        (TIPO_COSTERA, 'Costera'),
        (TIPO_RURAL, 'Rural Dispersa'),
        (TIPO_PATRIMONIAL, 'Urbana/Patrimonial'),
    ]

    codigo = models.CharField('Código', max_length=40, blank=True, editable=False, default='')
    nombre = models.CharField(
        'Nombre',
        max_length=100,
        unique=True,
        validators=[validar_texto_coherente],
    )
    comuna = models.CharField('Comuna', max_length=100, default='La Serena')
    encargado = models.CharField(
        'Delegado/a a cargo',
        max_length=120,
        blank=True,
        validators=[validar_nombre],
        help_text='Nombre del delegado; se completa desde la cuenta seleccionada.',
    )
    delegado = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='delegaciones_a_cargo',
        verbose_name='Delegado/a a cargo (cuenta)',
        help_text='Cuenta de acceso con rol Delegado que está a cargo de la delegación.',
    )
    direccion = models.CharField('Dirección oficial', max_length=150, validators=[validar_direccion])
    tipo = models.CharField(
        'Tipo de territorio',
        max_length=30,
        choices=TIPOS,
        default=TIPO_URBANA,
    )
    color = models.CharField(
        'Color identificador',
        max_length=7,
        default='#c62828',
        help_text='Color en formato hexadecimal (ej. #c62828) para identificar la delegación.',
    )
    modulos = models.JSONField(
        'Módulos habilitados',
        default=list,
        blank=True,
        help_text=(
            'Módulos del sistema visibles para los usuarios de esta delegación. '
            'Si se deja vacío, se muestran según los permisos del rol.'
        ),
    )
    activo = models.BooleanField('Activa', default=True)
    latitud = models.DecimalField(
        'Latitud',
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
        help_text='Coordenada para la imagen satelital; si se deja vacía se usa la comuna.',
    )
    longitud = models.DecimalField(
        'Longitud',
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
        help_text='Coordenada para la imagen satelital; si se deja vacía se usa la comuna.',
    )

    class Meta:
        verbose_name = 'Delegación'
        verbose_name_plural = 'Delegaciones'
        ordering = ['nombre']
        constraints = [
            models.UniqueConstraint(fields=['delegado'], name='delegacion_delegado_unico'),
        ]

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = generar_codigo('DEL')
        super().save(*args, **kwargs)

    @property
    def nombre_delegado(self):
        """Nombre a mostrar del delegado a cargo: la cuenta vinculada o el texto heredado."""
        if self.delegado_id:
            return self.delegado.get_full_name() or self.delegado.get_username()
        return self.encargado

    @property
    def coordenadas(self):
        if self.latitud is not None and self.longitud is not None:
            return float(self.latitud), float(self.longitud)
        return coordenadas_de_comuna(self.comuna)

    @property
    def imagen_satelital_url(self):
        """Imagen satelital amplia para el encabezado de la delegación."""
        return url_satelital(*self.coordenadas)

    @property
    def miniatura_satelital_url(self):
        """Imagen satelital liviana para el fondo difuminado de listados."""
        return url_satelital(*self.coordenadas, ancho=480, alto=240)

    @property
    def fondo_satelital_url(self):
        """Imagen satelital amplia para el fondo cristalino de la aplicación."""
        return url_satelital(*self.coordenadas, ancho=1920, alto=1080, metros_por_pixel=3)

    def __str__(self):
        return self.nombre
