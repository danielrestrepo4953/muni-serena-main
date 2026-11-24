from django.contrib import admin

from .models import Delegacion


@admin.register(Delegacion)
class DelegacionAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'tipo', 'encargado', 'direccion', 'activo')
    list_filter = ('tipo', 'activo')
    search_fields = ('nombre', 'encargado', 'direccion')
    ordering = ('nombre',)
