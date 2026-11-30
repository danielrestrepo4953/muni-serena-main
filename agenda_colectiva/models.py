from django.conf import settings
from django.db import models
from django.utils import timezone

from sgr_project.fields import EncryptedCharField, EncryptedTextField
from sgr_project.softdelete import SoftDeleteModel
from sgr_project.validators import validar_nombre
from sgr_project.versioning import VersionedModel


class Compromiso(VersionedModel, SoftDeleteModel):
    ESTADO_INGRESADO = 'Ingresado'
    ESTADO_PENDIENTE = 'Pendiente'
    ESTADO_EN_PROCESO = 'En Proceso'
    ESTADO_REALIZADO = 'Realizado'

    ESTADOS = [
        (ESTADO_INGRESADO, 'Ingresado'),
        (ESTADO_PENDIENTE, 'Pendiente'),
        (ESTADO_EN_PROCESO, 'En Proceso'),
        (ESTADO_REALIZADO, 'Realizado'),
    ]
    ORDEN_ESTADOS = [clave for clave, _ in ESTADOS]
    REVISION_PENDIENTE = 'Pendiente'
    REVISION_ACEPTADA = 'Aceptada'
    REVISION_RECHAZADA = 'Rechazada'
    REVISION_CORRECCION = 'Corrección solicitada'
    DECISIONES_REVISION = [(estado, estado) for estado in (
        REVISION_ACEPTADA, REVISION_RECHAZADA, REVISION_CORRECCION,
    )]

    vecino = models.CharField('Vecino solicitante', max_length=120, validators=[validar_nombre])
    vecino_padron = models.ForeignKey(
        'vecinosApp.Vecino', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='compromisos_agenda',
    )
    telefono = EncryptedCharField('Teléfono de contacto', max_length=255)
    fecha_solicitud = models.DateField('Fecha de solicitud', null=True, blank=True)
    tipo_tubo = models.CharField(
        'Tipo de tubo',
        max_length=20,
        choices=[
            ('Territorio', 'Territorio'),
            ('Companias', 'Compañías'),
            ('Antena', 'Antena'),
            ('Cartas', 'Cartas'),
        ],
        default='Territorio',
        blank=True,
    )
    ambito = models.CharField(
        'Ámbito',
        max_length=3,
        choices=[('INT', 'Interno'), ('EXT', 'Externo')],
        blank=True,
    )
    mes_com = models.CharField('Mes de compromiso', max_length=20, blank=True)
    unidad = models.ForeignKey(
        'catalogosApp.Unidad',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='compromisos',
        verbose_name='Unidad',
    )
    codigo_verificacion_foto = models.CharField('Código de verificación fotográfica', max_length=60, blank=True)
    territorio = models.ForeignKey(
        'gestion_institucional.Delegacion',
        on_delete=models.PROTECT,
        related_name='compromisos',
        verbose_name='Territorio / Delegación',
    )
    descripcion = models.TextField('Descripción del requerimiento')
    estado = models.CharField(
        'Estado',
        max_length=20,
        choices=ESTADOS,
        default=ESTADO_INGRESADO,
    )
    fecha_compromiso = models.DateField('Fecha límite de compromiso')
    responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='compromisos_responsable',
        verbose_name='Usuario responsable',
        null=True,
        blank=True,
    )
    area_apoyo = models.ForeignKey(
        'catalogosApp.AreaApoyo',
        on_delete=models.SET_NULL,
        related_name='compromisos',
        verbose_name='Área de apoyo',
        null=True,
        blank=True,
    )
    caso_social = models.ForeignKey(
        'atencion_social.CasoSocial',
        on_delete=models.SET_NULL,
        related_name='compromisos',
        verbose_name='Caso social de origen',
        null=True,
        blank=True,
    )
    etapa_social = models.ForeignKey(
        'atencion_social.AtencionCaso', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='compromisos',
    )
    actividad_origen = models.ForeignKey(
        'ActividadesApp.Actividad',
        on_delete=models.SET_NULL,
        related_name='compromisos_origen',
        verbose_name='Actividad de origen',
        null=True,
        blank=True,
    )
    trimestre = models.ForeignKey(
        'calendarioApp.Trimestre',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='compromisos',
        verbose_name='Trimestre',
    )
    programacion = models.ForeignKey(
        'gestorPeriodosApp.ProgramacionPeriodo', on_delete=models.PROTECT,
        null=True, blank=True, related_name='compromisos',
    )
    item = models.ForeignKey(
        'ficha_desempeno.ItemDesempeno', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='compromisos', verbose_name='Ítem de medición',
    )
    revision = models.CharField(max_length=24, default=REVISION_PENDIENTE,
                                choices=[(REVISION_PENDIENTE, REVISION_PENDIENTE), *DECISIONES_REVISION])
    comentario_revision = EncryptedTextField(blank=True)
    verificador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, blank=True, related_name='compromisos_verificados')
    verificado_en = models.DateTimeField(null=True, blank=True)
    revision_por_actividad = models.BooleanField(default=False)
    avance_revision_convertida = models.BooleanField(default=False, editable=False)
    actividad_revision_anterior = models.OneToOneField(
        'ActividadesApp.Actividad', on_delete=models.PROTECT, null=True, blank=True,
        editable=False, related_name='compromiso_revision_directa',
    )
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='compromisos_creados',
        verbose_name='Creado por',
    )
    creado_en = models.DateTimeField('Creado en', auto_now_add=True)

    class Meta:
        verbose_name = 'Compromiso vecinal'
        verbose_name_plural = 'Compromisos vecinales'
        ordering = ['fecha_compromiso', 'id']
        base_manager_name = 'objects'

    def save(self, *args, **kwargs):
        if self._state.adding and self.programacion_id is None and self.territorio_id is not None:
            from .services import programaciones_vigentes_compromisos

            self.programacion_id = programaciones_vigentes_compromisos().filter(
                delegacion_id=self.territorio_id,
            ).values_list('pk', flat=True).first()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'COMP-{self.pk} {self.vecino}'

    @property
    def telefono_visible(self):
        try:
            return self.telefono
        except Exception:
            return 'Dato no disponible'

    @property
    def nombre_responsable(self):
        if not self.responsable_id:
            return 'No asignado'
        return self.responsable.get_full_name() or self.responsable.get_username()

    @property
    def indice_estado(self):
        try:
            return self.ORDEN_ESTADOS.index(self.estado)
        except ValueError:
            return -1

    @property
    def es_historico(self):
        return bool(self.programacion_id and (
            self.programacion.estado in ('Cerrado', 'Cancelado')
            or self.programacion.fecha_fin < timezone.localdate()
        ))

    @property
    def editable(self):
        return not self.es_historico and (
            self.revision in (self.REVISION_PENDIENTE, self.REVISION_CORRECCION)
        )

    @property
    def requiere_item_traspasado(self):
        return self.estado == self.ESTADO_REALIZADO and self.revision == self.REVISION_PENDIENTE and (
            self.item_id is None and not self.es_historico and not self.revision_por_actividad
        )

    @property
    def avance_por_revision_directa(self):
        if self.actividad_revision_anterior_id:
            return self.avance_revision_convertida
        return self.revision == self.REVISION_ACEPTADA

    @property
    def estados_disponibles(self):
        """Estados a los que se puede mover el compromiso desde su estado actual."""
        return [estado for estado in self.ORDEN_ESTADOS if estado != self.estado] if (
            self.editable and self.estado != self.ESTADO_REALIZADO
        ) else []

    @property
    def esta_vencido(self):
        """True si la fecha límite ya pasó y el compromiso no está realizado."""
        return bool(
            self.fecha_compromiso
            and self.estado != self.ESTADO_REALIZADO
            and self.fecha_compromiso < timezone.localdate()
        )


class ComentarioCompromiso(SoftDeleteModel):
    compromiso = models.ForeignKey(Compromiso, on_delete=models.CASCADE, related_name='comentarios')
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    contenido = EncryptedTextField()
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('creado_en', 'pk')


class CompromisoAvance(models.Model):
    """Bitácora de cambios de estado con su observación de avance."""

    compromiso = models.ForeignKey(
        Compromiso,
        on_delete=models.CASCADE,
        related_name='avances',
        verbose_name='Compromiso',
    )
    estado = models.CharField('Estado', max_length=20, choices=Compromiso.ESTADOS)
    observacion = EncryptedTextField('Observación de avance', blank=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='avances_compromiso',
        verbose_name='Registrado por',
    )
    creado_en = models.DateTimeField('Registrado el', auto_now_add=True)

    class Meta:
        verbose_name = 'Observación de avance'
        verbose_name_plural = 'Observaciones de avance'
        ordering = ['-creado_en']

    def __str__(self):
        return f'{self.compromiso} → {self.estado}'
