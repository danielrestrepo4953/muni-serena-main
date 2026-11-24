from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from sgr_project.softdelete import SoftDeleteModel

FACTORES = list(range(8, 38))
FACTORES_SUMA_LIMITADA = list(range(8, 17))


def a_decimal(valor, por_defecto='0'):
    try:
        return Decimal(str(valor if valor not in (None, '') else por_defecto))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(por_defecto)


class CalificacionTributaria(SoftDeleteModel):
    """Calificación tributaria local del corredor (montos y factores).

    La información que carga el corredor prevalece y no altera los registros
    provenientes del sistema (Bolsa): cada fila queda marcada con su origen y
    la bandera ``es_local``.
    """

    MERCADO_ACCIONES = 'Acciones'
    MERCADO_CFI = 'CFI'
    MERCADO_FONDOS = 'Fondos mutuos'
    MERCADOS = [
        (MERCADO_ACCIONES, 'Acciones'),
        (MERCADO_CFI, 'CFI'),
        (MERCADO_FONDOS, 'Fondos mutuos'),
    ]

    ORIGEN_CORREDOR = 'Corredor'
    ORIGEN_SISTEMA = 'Sistema (Bolsa)'
    ORIGENES = [
        (ORIGEN_CORREDOR, 'Corredor'),
        (ORIGEN_SISTEMA, 'Sistema (Bolsa)'),
    ]

    FUENTE_MANUAL = 'Manual'
    FUENTE_ARCHIVO = 'Archivo'
    FUENTE_SISTEMA = 'Sistema'
    FUENTES = [
        (FUENTE_MANUAL, 'Ingreso manual'),
        (FUENTE_ARCHIVO, 'Carga de archivo'),
        (FUENTE_SISTEMA, 'Sistema'),
    ]

    mercado = models.CharField('Mercado', max_length=20, choices=MERCADOS, default=MERCADO_ACCIONES)
    origen = models.CharField('Origen de la información', max_length=20, choices=ORIGENES, default=ORIGEN_CORREDOR)
    ejercicio = models.PositiveIntegerField('Período comercial (año)')
    instrumento = models.CharField('Instrumento', max_length=150)
    secuencia_evento = models.CharField('Secuencia del evento', max_length=20)
    dividendo = models.CharField('N° de dividendo', max_length=20, blank=True)
    fecha_pago = models.DateField('Fecha de pago del dividendo', null=True, blank=True)
    descripcion = models.CharField('Descripción del dividendo', max_length=255, blank=True)
    isfut = models.BooleanField('Acogido a ISFUT', default=False)
    tipo_sociedad = models.CharField(
        'Tipo de sociedad',
        max_length=1,
        choices=[('A', 'Abierta'), ('C', 'Cerrada')],
        blank=True,
    )
    valor_historico = models.DecimalField('Valor histórico', max_digits=18, decimal_places=2, default=0)
    factor_actualizacion = models.DecimalField(
        'Factor de actualización', max_digits=18, decimal_places=8, default=0,
    )
    montos = models.JSONField('Montos por columna', default=dict, blank=True)
    factores = models.JSONField('Factores 8 a 37', default=dict, blank=True)
    fuente = models.CharField('Fuente de ingreso', max_length=20, choices=FUENTES, default=FUENTE_MANUAL)
    es_local = models.BooleanField('Dato local del corredor', default=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='calificaciones_creadas',
        verbose_name='Registrada por',
    )
    creado_en = models.DateTimeField('Creada el', auto_now_add=True)
    actualizado_en = models.DateTimeField('Modificada el', auto_now=True)

    class Meta:
        verbose_name = 'Calificación tributaria'
        verbose_name_plural = 'Calificaciones tributarias'
        ordering = ['-ejercicio', 'mercado', 'instrumento']
        base_manager_name = 'objects'
        constraints = [
            models.UniqueConstraint(
                fields=['ejercicio', 'mercado', 'instrumento', 'secuencia_evento', 'dividendo'],
                name='calificacion_llave_unica',
            ),
        ]

    def __str__(self):
        return f'{self.ejercicio} · {self.mercado} · {self.instrumento} · #{self.secuencia_evento}'

    @property
    def suma_factores_8_16(self):
        return sum(a_decimal(self.factores.get(str(i))) for i in FACTORES_SUMA_LIMITADA)

    def calcular_factores(self):
        """Convierte montos a factores: factor_i = monto_i / suma(montos 8..19)."""
        base = sum(a_decimal(self.montos.get(str(i))) for i in range(8, 20))
        if base <= 0:
            return self.factores
        self.factores = {
            str(i): str((a_decimal(self.montos.get(str(i))) / base).quantize(Decimal('0.00000001')))
            for i in FACTORES
        }
        return self.factores

    def validar_factores(self):
        errores = {}
        for i in FACTORES:
            valor = a_decimal(self.factores.get(str(i)))
            if valor < 0 or valor > 1:
                errores[f'factor_{i}'] = f'El factor {i} debe estar entre 0 y 1.'
        if self.suma_factores_8_16 > Decimal('1.00000001'):
            errores['factores'] = 'La suma de los factores 8 al 16 no puede superar 1.'
        if errores:
            raise ValidationError(errores)

    def clean(self):
        super().clean()
        self.validar_factores()
