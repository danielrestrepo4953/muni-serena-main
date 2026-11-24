from django.contrib import admin

from .models import Carta


@admin.register(Carta)
class CartaAdmin(admin.ModelAdmin):
    list_display = ('id', 'codigo', 'fecha_recepcion', 'remitente', 'dirigida_a', 'territorio', 'estado', 'fecha_respuesta', 'responsable')
    list_filter = ('estado', 'territorio', 'fecha_recepcion')
    search_fields = ('codigo', 'remitente', 'asunto', 'dirigida_a')
    date_hierarchy = 'fecha_recepcion'
    list_select_related = ('territorio', 'responsable')
    autocomplete_fields = ('territorio', 'responsable')
