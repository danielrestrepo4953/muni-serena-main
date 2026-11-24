from django.contrib import admin

from .models import ActividadServicio, SubAtencion, TipoAtencion


@admin.register(TipoAtencion)
class TipoAtencionAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'descripcion')
    search_fields = ('nombre', 'descripcion')


@admin.register(SubAtencion)
class SubAtencionAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'tipo_atencion', 'descripcion')
    list_filter = ('tipo_atencion',)
    search_fields = ('nombre', 'tipo_atencion__nombre')
    list_select_related = ('tipo_atencion',)


@admin.register(ActividadServicio)
class ActividadServicioAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'descripcion', 'estado')
    list_filter = ('estado',)
    search_fields = ('nombre', 'descripcion')
