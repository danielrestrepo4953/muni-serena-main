from django.contrib import admin

from .models import RegistroAuditoria


@admin.register(RegistroAuditoria)
class RegistroAuditoriaAdmin(admin.ModelAdmin):
    list_display = ('identificador', 'fecha', 'hora', 'usuario', 'evento', 'ip')
    list_filter = ('usuario', 'fecha')
    search_fields = ('identificador', 'usuario', 'evento', 'valor_antiguo', 'valor_nuevo', 'ip')
    date_hierarchy = 'fecha'
    readonly_fields = ('fecha', 'hora', 'usuario', 'evento', 'identificador', 'ip', 'valor_antiguo', 'valor_nuevo')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
