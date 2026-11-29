from django.conf import settings
from django.db import models, transaction

from sgr_project.crypto import huella_rut, huellas_prefijos_rut
from sgr_project.fields import EncryptedCharField, EncryptedTextField
from sgr_project.softdelete import SoftDeleteModel


class CasoSocial(SoftDeleteModel):
    TIPO_NATURAL = 'Persona natural'
    TIPO_PRESIDENTE = 'Presidente de organización'
    TIPOS_SOLICITANTE = [
        (TIPO_NATURAL, 'Persona natural'),
        (TIPO_PRESIDENTE, 'Presidente/a de organización comunitaria'),
    ]

    rut_vecino = EncryptedCharField('RUT del beneficiario', max_length=255)
    rut_vecino_hash = models.CharField(
        'Huella RUT', max_length=64, db_index=True, null=True, blank=True, editable=False,
    )
    nombre_vecino = models.CharField('Nombre completo', max_length=120)
    direccion = EncryptedCharField('Dirección de contacto', max_length=512)
    telefono = EncryptedCharField('Teléfono de contacto', max_length=255)
    vecino = models.ForeignKey(
        'vecinosApp.Vecino', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='casos_sociales', verbose_name='Vecino asociado',
    )
    tipo_solicitante = models.CharField(
        'Tipo de solicitante',
        max_length=40,
        choices=TIPOS_SOLICITANTE,
        default=TIPO_NATURAL,
    )
    organizacion = models.ForeignKey(
        'vecinosApp.JuntaVecinal',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='casos_sociales_organizacion',
        verbose_name='Organización comunitaria',
    )
    delegacion = models.ForeignKey(
        'gestion_institucional.Delegacion',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='casos_sociales',
        verbose_name='Delegación',
    )
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='casos_sociales_creados',
        verbose_name='Creado por',
    )
    legacy_id = models.PositiveIntegerField(
        'ID de origen legacy', null=True, blank=True, unique=True, editable=False,
    )
    creado_en = models.DateTimeField('Creado en', auto_now_add=True)

    class Meta:
        verbose_name = 'Caso social'
        verbose_name_plural = 'Casos sociales'
        ordering = ['nombre_vecino']
        base_manager_name = 'objects'

    def delete(self, using=None, keep_parents=False, user=None):
        for atencion in self.atenciones.all():
            atencion.delete(user=user)
        return super().delete(using=using, keep_parents=keep_parents, user=user)

    def restaurar(self):
        super().restaurar()
        for atencion in AtencionCaso.all_objects.filter(caso_id=self.pk, eliminado=True):
            atencion.restaurar()

    def hard_delete(self, using=None, keep_parents=False):
        for atencion in AtencionCaso.all_objects.filter(caso_id=self.pk):
            atencion.hard_delete(using=using, keep_parents=keep_parents)
        return super().hard_delete(using=using, keep_parents=keep_parents)

    def save(self, *args, **kwargs):
        if self.vecino_id:
            self.rut_vecino = self.vecino.rut
            self.nombre_vecino = self.vecino.nombre
            self.direccion = self.vecino.direccion
            self.telefono = self.vecino.telefono
            if kwargs.get('update_fields') is not None:
                kwargs['update_fields'] = set(kwargs['update_fields']) | {
                    'rut_vecino', 'rut_vecino_hash', 'nombre_vecino', 'direccion', 'telefono',
                }
        self.rut_vecino_hash = huella_rut(self.rut_vecino)
        super().save(*args, **kwargs)
        self._actualizar_prefijos_rut()

    def _actualizar_prefijos_rut(self):
        if not self.pk:
            return
        prefijos = [
            CasoSocialRutPrefijo(caso_id=self.pk, longitud=longitud, huella=huella)
            for longitud, huella in huellas_prefijos_rut(self.rut_vecino)
            if huella
        ]
        with transaction.atomic():
            CasoSocialRutPrefijo.objects.filter(caso_id=self.pk).delete()
            if prefijos:
                CasoSocialRutPrefijo.objects.bulk_create(prefijos)

    def __str__(self):
        return f'{self.nombre_vecino} ({self.rut_vecino})'

    @property
    def total_atenciones(self):
        return self.atenciones.count()

    @property
    def limite_alcanzado(self):
        return self.total_atenciones >= 3


class CasoSocialRutPrefijo(models.Model):
    """Índice ciego de prefijos del RUT para permitir búsquedas parciales."""

    caso = models.ForeignKey(
        CasoSocial,
        on_delete=models.CASCADE,
        related_name='prefijos_rut',
        verbose_name='Caso social',
    )
    longitud = models.PositiveSmallIntegerField('Largo del prefijo')
    huella = models.CharField('Huella del prefijo', max_length=64)

    class Meta:
        verbose_name = 'Prefijo de RUT de caso social'
        verbose_name_plural = 'Prefijos de RUT de casos sociales'
        constraints = [
            models.UniqueConstraint(
                fields=['caso', 'longitud'], name='caso_rut_prefijo_unico',
            ),
        ]
        indexes = [
            models.Index(fields=['longitud', 'huella'], name='caso_prefijo_busqueda_idx'),
        ]

    def __str__(self):
        return f'{self.caso_id} · {self.longitud}'


class AtencionCaso(SoftDeleteModel):
    RESULTADO_PENDIENTE = 'Pendiente'
    RESULTADO_COMPLETADO = 'Completado'

    RESULTADOS = [
        (RESULTADO_PENDIENTE, 'Pendiente'),
        (RESULTADO_COMPLETADO, 'Completado'),
    ]

    caso = models.ForeignKey(
        CasoSocial,
        on_delete=models.CASCADE,
        related_name='atenciones',
        verbose_name='Caso social',
    )
    etapa = models.PositiveIntegerField('Etapa')
    fecha = models.DateField('Fecha de la gestión')
    servicio = models.CharField('Servicio o ayuda solicitada', max_length=150)
    tipo_atencion = models.ForeignKey(
        'catalogosApp.TipoAtencion',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='atenciones_sociales',
        verbose_name='Tipo de atención',
    )
    subtipo_atencion = models.ForeignKey(
        'catalogosApp.SubAtencion',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='atenciones_sociales',
        verbose_name='Subtipo de atención',
    )
    requiere_visita = models.BooleanField('Requiere visita domiciliaria', default=False)
    ingresa_tubo = models.BooleanField(
        'Ingresa al tubo de trabajo',
        default=False,
        help_text='Al marcarlo, se abre el formulario de compromiso en la agenda colectiva.',
    )
    evidencia = models.ForeignKey(
        'evidenciasApp.Evidencia',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='atenciones_sociales',
        verbose_name='Evidencia adjunta',
    )
    evidencias = models.ManyToManyField(
        'evidenciasApp.Evidencia', blank=True, related_name='etapas_sociales',
    )

    observacion = EncryptedTextField('Observación técnica / seguimiento')
    resultado = models.CharField(
        'Estatus del logro',
        max_length=20,
        choices=RESULTADOS,
        default=RESULTADO_PENDIENTE,
    )
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='gestiones_sociales_registradas',
        verbose_name='Registrado por',
    )
    creado_en = models.DateTimeField('Registrado el', auto_now_add=True)

    class Meta:
        verbose_name = 'Atención de caso social'
        verbose_name_plural = 'Atenciones de casos sociales'
        ordering = ['caso', 'etapa']
        unique_together = ('caso', 'etapa')
        base_manager_name = 'objects'

    def __str__(self):
        return f'{self.caso.nombre_vecino} — etapa {self.etapa}'
