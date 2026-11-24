from django.contrib import admin

from .models import Trimestre


@admin.register(Trimestre)
class TrimestreAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'fecha_inicio', 'fecha_fin', 'activo')
    list_filter = ('activo',)
    search_fields = ('nombre',)
