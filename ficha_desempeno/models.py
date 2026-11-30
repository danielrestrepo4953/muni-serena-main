from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from sgr_project.codigos import generar_codigo
from sgr_project.softdelete import SoftDeleteModel
from sgr_project.validators import es_cargo_alcalde, validar_nombre, validar_texto_coherente


class Funcionario(models.Model):
    nombre = models.CharField('Nombre completo', max_length=120, validators=[validar_nombre])
    cargo = models.CharField('Cargo', max_length=120, validators=[validar_texto_coherente])
    cargo_ref = models.ForeignKey(
        'catalogosApp.Cargo',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='funcionarios',
        verbose_name='Cargo del catálogo',
    )
    cuenta = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='funcionarios_desempeno',
        verbose_name='Cuenta de acceso',
        help_text='Cuenta de login vinculada al funcionario (permite mostrar su rol).',
    )
    delegacion = models.ForeignKey(
        'gestion_institucional.Delegacion',
        on_delete=models.PROTECT,
        related_name='funcionarios',
        verbose_name='Delegación',
        null=True,
        blank=True,
        help_text='Obligatoria para todos los funcionarios. Solo el Alcalde puede quedar sin delegación.',
    )
    meta_trimestre = models.PositiveIntegerField('Meta del trimestre', default=8)
    avance_actual = models.PositiveIntegerField('Avance actual', default=0)

    class Meta:
        verbose_name = 'Funcionario'
        verbose_name_plural = 'Funcionarios'
        ordering = ['nombre']

    @property
    def es_alcalde(self):
        return es_cargo_alcalde(self.cargo)

    def clean(self):
        super().clean()
        if self.cargo_ref_id and not self.cargo:
            self.cargo = self.cargo_ref.nombre
        if self.delegacion_id is None and not self.es_alcalde:
            raise ValidationError({
                'delegacion': 'Cada funcionario debe estar ligado a una delegación (solo el Alcalde puede no tener).',
            })

    def __str__(self):
        cargo = self.cargo_ref.nombre if self.cargo_ref_id else self.cargo
        return f'{self.nombre} ({cargo})'


class ItemDesempeno(SoftDeleteModel):
    funcionario = models.ForeignKey(
        Funcionario,
        on_delete=models.CASCADE,
        related_name='items',
        verbose_name='Funcionario',
    )
    item_meta = models.ForeignKey(
        'configurarMetasApp.ItemMeta',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='items_desempeno',
        verbose_name='Ítem de meta asociado',
    )
    programacion = models.ForeignKey(
        'gestorPeriodosApp.ProgramacionPeriodo',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='items_desempeno',
        verbose_name='Programación de período',
    )
    heredado_de = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='heredados',
        verbose_name='Ítem de desempeño de origen',
    )
    nombre = models.CharField('Nombre del ítem', max_length=150, validators=[validar_texto_coherente])
    meta = models.DecimalField('Meta', max_digits=12, decimal_places=2, default=0)
    avance = models.PositiveIntegerField('Avance', default=0)
    estado = models.BooleanField('Activo en el período', default=True)
    ponderador = models.DecimalField(
        'Ponderador (%)',
        max_digits=5,
        decimal_places=2,
        default=100,
    )

    class Meta:
        verbose_name = 'Ítem de desempeño'
        verbose_name_plural = 'Ítems de desempeño'
        ordering = ['funcionario', 'nombre']
        base_manager_name = 'objects'

    def __str__(self):
        return f'{self.nombre} — {self.funcionario.nombre}'


class Reconocimiento(models.Model):
    """Felicitación o penalización aplicada a un funcionario (RF-025)."""

    TIPO_FELICITACION = 'Felicitación'
    TIPO_PENALIZACION = 'Penalización'

    TIPOS = [
        (TIPO_FELICITACION, 'Felicitación'),
        (TIPO_PENALIZACION, 'Penalización'),
    ]

    funcionario = models.ForeignKey(
        Funcionario,
        on_delete=models.CASCADE,
        related_name='reconocimientos',
        verbose_name='Funcionario',
    )
    periodo = models.ForeignKey(
        'configurarMetasApp.Periodo', on_delete=models.PROTECT,
        null=True, blank=True, related_name='reconocimientos', verbose_name='Período de medición',
    )
    programacion = models.ForeignKey(
        'gestorPeriodosApp.ProgramacionPeriodo', on_delete=models.PROTECT,
        null=True, blank=True, related_name='reconocimientos', verbose_name='Programación de período',
    )
    tipo = models.CharField('Tipo', max_length=20, choices=TIPOS)
    valor = models.DecimalField(
        'Valor (puntos porcentuales)', max_digits=5, decimal_places=2, default=0,
        help_text='Ej. -20 para reclamo o +10 para felicitación.',
    )
    motivo = models.TextField('Motivo', validators=[validar_texto_coherente])
    efecto = models.TextField('Descripción del efecto', blank=True, validators=[validar_texto_coherente])
    fecha = models.DateField('Fecha', default=timezone.localdate)
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reconocimientos_registrados',
        verbose_name='Registrado por',
    )
    revertido_en = models.DateTimeField('Revertido el', null=True, blank=True)
    revertido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name='reconocimientos_revertidos', verbose_name='Revertido por',
    )
    motivo_reversion = models.TextField('Motivo de reversión', blank=True)
    creado_en = models.DateTimeField('Creado el', auto_now_add=True)

    class Meta:
        verbose_name = 'Reconocimiento'
        verbose_name_plural = 'Reconocimientos'
        ordering = ['-fecha', '-id']

    def __str__(self):
        return f'{self.tipo}: {self.funcionario.nombre}'


class SemaforoAjuste(models.Model):
    """Ausencias que ajustan los días computables del semáforo por funcionario/período."""

    funcionario = models.ForeignKey(
        Funcionario,
        on_delete=models.CASCADE,
        related_name='ajustes_semaforo',
        verbose_name='Funcionario',
    )
    periodo = models.ForeignKey(
        'configurarMetasApp.Periodo',
        on_delete=models.CASCADE,
        related_name='ajustes_semaforo',
        verbose_name='Período',
    )
    licencias = models.PositiveIntegerField('Licencias', default=0)
    vacaciones = models.PositiveIntegerField('Vacaciones', default=0)
    emergencias = models.PositiveIntegerField('Emergencias', default=0)
    compensatorios = models.PositiveIntegerField('Compensatorios administrativos', default=0)
    actualizado_en = models.DateTimeField('Actualizado el', auto_now=True)

    class Meta:
        verbose_name = 'Ajuste de semáforo'
        verbose_name_plural = 'Ajustes de semáforo'
        constraints = [
            models.UniqueConstraint(
                fields=['funcionario', 'periodo'], name='semaforo_ajuste_unico',
            ),
        ]

    @property
    def total_ausencias(self):
        return self.licencias + self.vacaciones + self.emergencias + self.compensatorios

    def __str__(self):
        return f'Ajuste de {self.funcionario.nombre} ({self.periodo.nombre})'


class RendimientoPeriodoSnapshot(models.Model):
    """Resultado congelado de un funcionario al cerrar una programación."""

    programacion = models.ForeignKey(
        'gestorPeriodosApp.ProgramacionPeriodo',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='rendimientos_historicos',
        verbose_name='Programación de origen',
    )
    funcionario = models.ForeignKey(
        Funcionario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='rendimientos_historicos',
        verbose_name='Funcionario de origen',
    )
    funcionario_nombre = models.CharField('Nombre del funcionario', max_length=120)
    funcionario_cargo = models.CharField('Cargo del funcionario', max_length=120)
    delegacion_nombre = models.CharField('Delegación', max_length=150)
    periodo_nombre = models.CharField('Período', max_length=100)
    fecha_inicio = models.DateField('Inicio efectivo')
    fecha_cierre = models.DateField('Cierre efectivo')
    maximo_computable = models.DecimalField('Máximo computable (%)', max_digits=5, decimal_places=2)
    cumplimiento_items = models.DecimalField('Aporte ponderado de ítems (%)', max_digits=12, decimal_places=2)
    ajustes_total = models.DecimalField('Reconocimientos y penalizaciones (%)', max_digits=12, decimal_places=2)
    cumplimiento_total = models.DecimalField('Cumplimiento final (%)', max_digits=12, decimal_places=2)
    semaforo_esperado = models.DecimalField(
        'Cumplimiento esperado al cierre (%)', max_digits=7, decimal_places=2, null=True, blank=True,
    )
    semaforo_estado = models.CharField('Semáforo al cierre', max_length=16, blank=True)
    semaforo_color = models.CharField('Color del semáforo al cierre', max_length=10, blank=True)
    detalle_operativo_congelado = models.BooleanField('Detalle operativo congelado', default=False)
    creado_en = models.DateTimeField('Instantánea creada el', auto_now_add=True)

    class Meta:
        verbose_name = 'Instantánea de desempeño'
        verbose_name_plural = 'Instantáneas de desempeño'
        ordering = ['-fecha_cierre', '-pk']
        constraints = [
            models.UniqueConstraint(
                fields=['programacion', 'funcionario'],
                name='rend_snapshot_prog_func_unq',
            ),
        ]

    def __str__(self):
        return f'{self.funcionario_nombre} · {self.periodo_nombre} ({self.fecha_cierre})'


class ItemDesempenoSnapshot(models.Model):
    snapshot = models.ForeignKey(
        RendimientoPeriodoSnapshot,
        on_delete=models.CASCADE,
        related_name='items',
        verbose_name='Instantánea',
    )
    item_origen = models.ForeignKey(
        ItemDesempeno,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='instantaneas_historicas',
        verbose_name='Ítem de origen',
    )
    nombre = models.CharField('Ítem', max_length=150)
    meta = models.DecimalField('Meta', max_digits=12, decimal_places=2)
    avance = models.DecimalField('Avance', max_digits=14, decimal_places=2)
    ponderador = models.DecimalField('Ponderador (%)', max_digits=5, decimal_places=2)
    activo = models.BooleanField('Activo al cierre')
    porcentaje_cumplimiento = models.DecimalField('Cumplimiento (%)', max_digits=12, decimal_places=2)
    resultado_ponderado = models.DecimalField('Aporte ponderado (%)', max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = 'Ítem de desempeño histórico'
        verbose_name_plural = 'Ítems de desempeño históricos'
        ordering = ['nombre', 'pk']


class AjusteDesempenoSnapshot(models.Model):
    snapshot = models.ForeignKey(
        RendimientoPeriodoSnapshot,
        on_delete=models.CASCADE,
        related_name='ajustes',
        verbose_name='Instantánea',
    )
    reconocimiento_origen = models.ForeignKey(
        Reconocimiento,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='instantaneas_historicas',
        verbose_name='Ajuste de origen',
    )
    tipo = models.CharField('Tipo', max_length=20, choices=Reconocimiento.TIPOS)
    valor = models.DecimalField('Valor aplicado (%)', max_digits=5, decimal_places=2)
    afecta_puntaje = models.BooleanField(default=True)
    motivo = models.TextField('Motivo')
    efecto = models.TextField('Descripción del efecto', blank=True)
    fecha = models.DateField('Fecha del ajuste')

    class Meta:
        verbose_name = 'Ajuste histórico de desempeño'
        verbose_name_plural = 'Ajustes históricos de desempeño'
        ordering = ['fecha', 'pk']


class CompromisoDesempenoSnapshot(models.Model):
    snapshot = models.ForeignKey(
        RendimientoPeriodoSnapshot,
        on_delete=models.CASCADE,
        related_name='compromisos',
        verbose_name='Instantánea de desempeño',
    )
    compromiso_id_origen = models.PositiveIntegerField('ID de compromiso de origen', null=True, blank=True)
    vecino = models.CharField('Solicitante', max_length=120)
    descripcion = models.TextField('Compromiso')
    estado = models.CharField('Estado al cierre', max_length=20)
    fecha_compromiso = models.DateField('Fecha comprometida')

    class Meta:
        verbose_name = 'Compromiso histórico de desempeño'
        verbose_name_plural = 'Compromisos históricos de desempeño'
        ordering = ['fecha_compromiso', 'compromiso_id_origen']


class EvidenciaDesempenoSnapshot(models.Model):
    snapshot = models.ForeignKey(
        RendimientoPeriodoSnapshot,
        on_delete=models.CASCADE,
        related_name='evidencias',
        verbose_name='Instantánea de desempeño',
    )
    evidencia_id_origen = models.PositiveIntegerField('ID de evidencia de origen', null=True, blank=True)
    codigo = models.CharField('Código de evidencia', max_length=40, blank=True)
    titulo = models.CharField('Título', max_length=150)
    estado = models.CharField('Estado al cierre', max_length=30)
    fecha = models.DateField('Fecha de registro')
    item_nombre = models.CharField('Meta asociada', max_length=120, blank=True)

    class Meta:
        verbose_name = 'Evidencia histórica de desempeño'
        verbose_name_plural = 'Evidencias históricas de desempeño'
        ordering = ['-fecha', 'evidencia_id_origen']
