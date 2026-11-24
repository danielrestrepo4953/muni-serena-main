from django.contrib import admin

from .models import Compromiso


@admin.register(Compromiso)
class CompromisoAdmin(admin.ModelAdmin):
    list_display = ('id', 'vecino', 'territorio', 'estado', 'fecha_compromiso', 'responsable')
    list_filter = ('estado', 'territorio')
    search_fields = ('vecino', 'telefono', 'descripcion')
    date_hierarchy = 'fecha_compromiso'
    list_select_related = ('territorio', 'responsable')
    autocomplete_fields = ('territorio', 'responsable')
