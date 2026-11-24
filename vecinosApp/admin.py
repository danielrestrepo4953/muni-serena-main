from django.contrib import admin

from .models import JuntaVecinal, Vecino


@admin.register(Vecino)
class VecinoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'rut', 'telefono', 'territorio', 'junta_vecinal', 'tipo_gestion', 'estado')
    list_filter = ('territorio', 'junta_vecinal', 'tipo_gestion', 'estado')
    search_fields = ('nombre', 'rut', 'telefono', 'direccion')
    list_select_related = ('territorio', 'junta_vecinal')


@admin.register(JuntaVecinal)
class JuntaVecinalAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'territorio', 'presidente', 'numero_personalidad_juridica', 'activa')
    list_filter = ('territorio', 'activa')
    search_fields = ('nombre', 'presidente', 'numero_personalidad_juridica')
    list_select_related = ('territorio',)
