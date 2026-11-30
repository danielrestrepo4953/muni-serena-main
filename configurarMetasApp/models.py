from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from sgr_project.codigos import generar_codigo
from sgr_project.validators import validar_texto_coherente


class Periodo(models.Model):
    limite_felicitaciones = models.PositiveIntegerField(null=True, blank=True)
    limite_penalizaciones = models.PositiveIntegerField(null=True, blank=True)
    ESTADO_ACTIVO = 'Activo'
    ESTADO_INACTIVO = 'Inactivo'
    ESTADO_CERRADO = 'Cerrado'

    ESTADOS = [
        (ESTADO_ACTIVO, 'Activo'),
        (ESTADO_INACTIVO, 'Inactivo'),
        (ESTADO_CERRADO, 'Cerrado'),
    ]

    nombre = models.CharField('Nombre del período', max_length=100, validators=[validar_texto_coherente])
    delegaciones = models.ManyToManyField(
        'gestion_institucional.Delegacion',
        blank=False,
        related_name='periodos',
        verbose_name='Delegaciones',
        help_text='Relación técnica mantenida con todas las delegaciones; la aplicación del período es general.',
    )
    fecha_inicio = models.DateField('Fecha de inicio', null=True, blank=True)
    fecha_fin = models.DateField('Fecha de término', null=True, blank=True)
    estado = models.CharField('Estado', max_length=20, choices=ESTADOS, default=ESTADO_ACTIVO)
    umbral_minimo_cumplimiento = models.DecimalField(
        'Umbral mínimo de cumplimiento (%)', max_digits=5, decimal_places=2, default=80,
    )
    maximo_computable = models.DecimalField(
        'Máximo computable (%)',
        max_digits=5,
        decimal_places=2,
        default=150,
        help_text='Tope de cumplimiento ponderado (la línea base académica es 150%).',
    )
    semaforo_verde = models.DecimalField('Umbral verde (%)', max_digits=5, decimal_places=2, default=80)
    semaforo_ambar = models.DecimalField('Umbral ámbar (%)', max_digits=5, decimal_places=2, default=60)
    fecha_cierre = models.DateField('Fecha de cierre', null=True, blank=True)
    cerrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='periodos_cerrados',
        verbose_name='Cerrado por',
    )
    permite_edicion = models.BooleanField(
        'Permitir edición tras cierre',
        default=False,
        help_text='Solo un delegado puede habilitarla; los cambios sobre un período cerrado quedan auditados.',
    )
    creado_en = models.DateTimeField('Creado en', auto_now_add=True)

    class Meta:
        verbose_name = 'Período de medición'
        verbose_name_plural = 'Períodos de medición'
        ordering = ['-creado_en']
        constraints = []

    def __str__(self):
        return self.nombre

    def clean(self):
        super().clean()
        if self.fecha_inicio and self.fecha_fin and self.fecha_fin <= self.fecha_inicio:
            raise ValidationError({'fecha_fin': 'La fecha de término debe ser posterior a la de inicio.'})
        if self.semaforo_ambar >= self.semaforo_verde:
            raise ValidationError({'semaforo_ambar': 'El umbral ámbar debe ser menor que el umbral verde.'})
        if self.umbral_minimo_cumplimiento > self.maximo_computable:
            raise ValidationError({
                'umbral_minimo_cumplimiento': 'El umbral mínimo de cumplimiento no puede superar el máximo computable.',
            })

    @property
    def total_ponderacion(self):
        return sum(item.ponderacion for item in self.items.all())

    @property
    def dias_totales(self):
        if self.fecha_inicio and self.fecha_fin:
            return (self.fecha_fin - self.fecha_inicio).days + 1
        return None

    @property
    def dias_transcurridos(self):
        if self.fecha_inicio:
            return max(0, (timezone.localdate() - self.fecha_inicio).days + 1)
        return None

    @property
    def dias_restantes(self):
        if self.fecha_fin:
            return max(0, (self.fecha_fin - timezone.localdate()).days)
        return None

    @property
    def esta_vigente(self):
        hoy = timezone.localdate()
        if self.estado != self.ESTADO_ACTIVO:
            return False
        if self.fecha_inicio and hoy < self.fecha_inicio:
            return False
        if self.fecha_fin and hoy > self.fecha_fin:
            return False
        return True


def periodo_vigente(hoy=None, delegacion=None):
    """Período activo de una programación, con respaldo para datos no migrados."""
    if delegacion is not None and not delegacion.activo:
        return None
    hoy = hoy or timezone.localdate()
    from gestorPeriodosApp.models import ProgramacionPeriodo
    from gestorPeriodosApp.services import periodo_con_programacion

    programaciones = ProgramacionPeriodo.objects.filter(estado=ProgramacionPeriodo.ESTADO_ACTIVO, delegacion__activo=True)
    if delegacion is not None:
        programaciones = programaciones.filter(delegacion=delegacion)
    programacion = programaciones.filter(
        inicio_real__lte=hoy,
        fecha_fin__gte=hoy,
    ).order_by('-inicio_real', '-orden', '-pk').select_related('periodo', 'delegacion').first()
    if programacion is not None:
        return periodo_con_programacion(programacion)
    activos = Periodo.objects.filter(estado=Periodo.ESTADO_ACTIVO)
    activos = activos.exclude(pk__in=ProgramacionPeriodo.objects.values('periodo_id'))
    vigente = activos.filter(fecha_inicio__lte=hoy, fecha_fin__gte=hoy).first()
    if vigente is not None:
        return vigente
    return activos.order_by('-creado_en').first()


def periodo_en(fecha, delegacion=None):
    """Período que cubre la fecha indicada en el ámbito de una delegación."""
    from gestorPeriodosApp.models import ProgramacionPeriodo
    from gestorPeriodosApp.services import periodo_con_programacion

    programaciones = ProgramacionPeriodo.objects.filter(
        estado__in=(ProgramacionPeriodo.ESTADO_ACTIVO, ProgramacionPeriodo.ESTADO_CERRADO),
    )
    if delegacion is not None:
        programaciones = programaciones.filter(delegacion=delegacion)
    for programacion in programaciones.select_related('periodo', 'delegacion').order_by(
        '-inicio_real', '-orden', '-pk',
    ):
        inicio = programacion.inicio_real or programacion.fecha_inicio
        termino = (
            programacion.cierre_real
            if programacion.estado == ProgramacionPeriodo.ESTADO_CERRADO
            else programacion.fecha_fin
        )
        if inicio <= fecha <= termino:
            return periodo_con_programacion(programacion)
    periodos = Periodo.objects.filter(
        fecha_inicio__lte=fecha,
        fecha_fin__gte=fecha,
    ).exclude(pk__in=ProgramacionPeriodo.objects.values('periodo_id'))
    return periodos.order_by('-creado_en').first()


def periodo_cerrado_en(fecha, delegacion=None):
    """True si la fecha cae en un período cerrado (bloquea registros operativos)."""
    periodo = periodo_en(fecha, delegacion=delegacion)
    if periodo is not None:
        return periodo.estado == Periodo.ESTADO_CERRADO
    from gestorPeriodosApp.models import ProgramacionPeriodo

    from django.db.models import Q

    programaciones = ProgramacionPeriodo.objects.filter(
        estado=ProgramacionPeriodo.ESTADO_CERRADO,
    ).filter(
        Q(inicio_real__lte=fecha) | Q(inicio_real__isnull=True, fecha_inicio__lte=fecha),
    ).filter(
        Q(cierre_real__gte=fecha) | Q(cierre_real__isnull=True, fecha_fin__gte=fecha),
    )
    if delegacion is not None:
        programaciones = programaciones.filter(delegacion=delegacion)
    return programaciones.exists()


class ItemMeta(models.Model):
    delegacion = models.ForeignKey(
        'gestion_institucional.Delegacion', null=True, blank=True,
        on_delete=models.PROTECT, related_name='metas_especificas',
    )
    codigo = models.CharField('Código', max_length=40, blank=True, editable=False, default='')
    periodo = models.ForeignKey(
        Periodo,
        on_delete=models.CASCADE,
        related_name='items',
        verbose_name='Período',
    )
    nombre = models.CharField('Nombre del ítem', max_length=120, validators=[validar_texto_coherente])
    descripcion = models.TextField('Descripción', blank=True)
    meta = models.DecimalField('Meta numérica', max_digits=12, decimal_places=2)
    ponderacion = models.DecimalField('Ponderación (%)', max_digits=5, decimal_places=2)
    estado = models.BooleanField('Activo', default=True)

    class Meta:
        verbose_name = 'Ítem de meta'
        verbose_name_plural = 'Ítems de meta'
        ordering = ['periodo', 'id']

    def save(self, *args, **kwargs):
        if not self.codigo:
            self.codigo = generar_codigo('ITM')
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.nombre} ({self.periodo.nombre})'

    def clean(self):
        super().clean()
        if self.meta is not None and self.meta <= 0:
            raise ValidationError({'meta': 'La meta debe ser mayor que cero.'})
        if self.ponderacion is not None and not 0 <= self.ponderacion <= 100:
            raise ValidationError({'ponderacion': 'La ponderación debe estar entre 0% y 100%.'})

    @property
    def avance_actual(self):
        from .services import avance_item_meta

        return avance_item_meta(self)

    @property
    def porcentaje_cumplimiento(self):
        from .services import porcentaje_cumplimiento_item

        return porcentaje_cumplimiento_item(self)

    @property
    def resultado_ponderado(self):
        from .services import resultado_ponderado_item

        return resultado_ponderado_item(self)
