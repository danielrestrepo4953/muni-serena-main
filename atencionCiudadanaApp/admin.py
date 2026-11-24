from django.contrib import admin

from .models import AtencionCiudadana


@admin.register(AtencionCiudadana)
class AtencionCiudadanaAdmin(admin.ModelAdmin):
    list_display = ('id', 'solicitante', 'tipo', 'subatencion', 'delegacion', 'usuario_responsable', 'fecha_registro')
    list_filter = ('tipo', 'subatencion', 'delegacion', 'fecha_registro')
    search_fields = ('solicitante', 'descripcion', 'tipo__nombre', 'subatencion__nombre')
    list_select_related = ('tipo', 'subatencion', 'delegacion', 'usuario_responsable')
