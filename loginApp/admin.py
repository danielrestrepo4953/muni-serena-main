from django.contrib import admin

from .models import LoginAttempt, SecurityProfile


@admin.register(SecurityProfile)
class SecurityProfileAdmin(admin.ModelAdmin):
	list_display = ('user', 'correo_verificado', 'intentos_verificacion', 'bloqueado_hasta')
	list_filter = ('correo_verificado',)
	search_fields = ('user__username', 'user__email')
	readonly_fields = (
		'codigo_verificacion', 'tipo_codigo', 'fecha_codigo',
		'intentos_verificacion', 'bloqueado_hasta', 'ultimo_envio_codigo',
	)


@admin.register(LoginAttempt)
class LoginAttemptAdmin(admin.ModelAdmin):
	list_display = ('identificador', 'intentos', 'bloqueado_hasta', 'actualizado_en')
	readonly_fields = ('identificador', 'intentos', 'bloqueado_hasta', 'actualizado_en')

	def has_add_permission(self, request):
		return False

	def has_change_permission(self, request, obj=None):
		return False

	def has_delete_permission(self, request, obj=None):
		return False
