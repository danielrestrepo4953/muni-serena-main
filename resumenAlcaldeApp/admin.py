from django.contrib import admin

from .models import ResumenDelegacion


@admin.register(ResumenDelegacion)
class ResumenDelegacionAdmin(admin.ModelAdmin):
    list_display = (
        'delegacion',
        'periodo',
        'atenciones_diarias',
        'actividades_cumplidas',
        'cumplimiento_diario',
        'avance_meta',
        'dias_restantes',
    )
    list_filter = ('periodo', 'delegacion')
    search_fields = ('delegacion__nombre', 'periodo')
    list_select_related = ('delegacion',)
    autocomplete_fields = ('delegacion',)
