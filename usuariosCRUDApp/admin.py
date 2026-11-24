from django.contrib import admin

from .models import UsuarioItem, usuario


class UsuarioItemInline(admin.TabularInline):
	model = UsuarioItem
	extra = 0
	autocomplete_fields = ('item',)


@admin.register(usuario)
class UsuarioAdmin(admin.ModelAdmin):
	list_display = ('nombres', 'apellido_paterno', 'apellido_materno')
	search_fields = ('nombres', 'apellido_paterno', 'apellido_materno')
	inlines = (UsuarioItemInline,)
