from django.contrib import admin

from .models import Compromiso


@admin.register(Compromiso)
class CompromisoAdmin(admin.ModelAdmin):
    list_display = ('id', 'vecino', 'territorio', 'estado', 'fecha_compromiso', 'responsable')
    list_filter = ('estado', 'revision', 'territorio')
    search_fields = ('vecino', 'telefono', 'descripcion')
    date_hierarchy = 'fecha_compromiso'
    list_select_related = ('territorio', 'responsable')
    autocomplete_fields = ('territorio', 'responsable')
    readonly_fields = (
        'estado', 'programacion', 'item', 'revision', 'revision_por_actividad',
        'comentario_revision', 'verificador', 'verificado_en',
    )

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (obj is None or obj.editable)

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and (obj is None or bool(obj.estados_disponibles))

    def get_actions(self, request):
        acciones = super().get_actions(request)
        acciones.pop('delete_selected', None)
        return acciones
