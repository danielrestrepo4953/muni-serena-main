from django.contrib import admin

from .models import Evidencia


@admin.register(Evidencia)
class EvidenciaAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'responsable', 'delegacion', 'origen', 'compromiso', 'fecha', 'estado')
    list_filter = ('estado', 'delegacion', 'origen', 'fecha')
    search_fields = ('titulo', 'responsable')
    date_hierarchy = 'fecha'
    autocomplete_fields = ('compromiso',)
    list_select_related = ('compromiso', 'delegacion')
