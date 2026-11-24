from django.db import models


class ResumenDelegacion(models.Model):
    delegacion = models.ForeignKey(
        'gestion_institucional.Delegacion',
        on_delete=models.PROTECT,
        related_name='resumenes',
        verbose_name='Delegación',
    )
    periodo = models.CharField('Período', max_length=100)
    atenciones_diarias = models.PositiveIntegerField('Atenciones diarias')
    actividades_cumplidas = models.PositiveIntegerField('Actividades cumplidas')
    cumplimiento_diario = models.DecimalField(
        'Cumplimiento diario (%)',
        max_digits=5,
        decimal_places=2,
    )
    avance_meta = models.DecimalField('Avance hacia la meta (%)', max_digits=5, decimal_places=2)
    dias_restantes = models.PositiveIntegerField('Días antes del final')

    class Meta:
        verbose_name = 'Resumen por delegación'
        verbose_name_plural = 'Resúmenes por delegación'
        ordering = ['delegacion__nombre']
        unique_together = ('delegacion', 'periodo')

    def __str__(self):
        return f'{self.delegacion.nombre} — {self.periodo}'

    @property
    def cumple_umbral(self):
        return self.cumplimiento_diario >= 80

    @property
    def color_avance_meta(self):
        if self.avance_meta >= 80:
            return 'success'
        if self.avance_meta >= 60:
            return 'warning'
        return 'danger'
