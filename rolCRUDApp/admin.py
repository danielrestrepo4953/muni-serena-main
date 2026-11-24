from django.contrib import admin

from .models import RolPermiso, TipoRol, UserRole, permiso, rol


class RolPermisoInline(admin.TabularInline):
	model = RolPermiso
	extra = 0


@admin.register(rol)
class RolAdmin(admin.ModelAdmin):
	list_display = ('nombre', 'tipo_rol', 'ambito_acceso', 'estado')
	list_filter = ('estado', 'tipo_rol', 'ambito_acceso')
	search_fields = ('nombre', 'descripcion')
	inlines = (RolPermisoInline,)


@admin.register(TipoRol)
class TipoRolAdmin(admin.ModelAdmin):
	list_display = ('nombre', 'codigo', 'activo')
	list_filter = ('activo',)
	search_fields = ('nombre', 'codigo')


@admin.register(permiso)
class PermisoAdmin(admin.ModelAdmin):
	list_display = ('nombre', 'codigo', 'activo')
	list_filter = ('activo',)
	search_fields = ('nombre', 'codigo')


@admin.register(UserRole)
class UserRoleAdmin(admin.ModelAdmin):
	list_display = ('user', 'rol', 'asignado_en', 'asignado_por')
	list_filter = ('rol',)
	search_fields = ('user__username', 'user__email', 'rol__nombre')
	autocomplete_fields = ('user', 'rol', 'asignado_por')
	readonly_fields = ('asignado_en',)

	def save_model(self, request, obj, form, change):
		if not obj.pk and obj.asignado_por_id is None:
			obj.asignado_por = request.user
		super().save_model(request, obj, form, change)
