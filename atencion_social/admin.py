from django.contrib import admin

from .models import AtencionCaso, CasoSocial


class AtencionCasoInline(admin.TabularInline):
    model = AtencionCaso
    extra = 1


@admin.register(CasoSocial)
class CasoSocialAdmin(admin.ModelAdmin):
    list_display = ('rut_vecino', 'nombre_vecino', 'direccion', 'telefono', 'total_atenciones')
    search_fields = ('nombre_vecino',)
    inlines = [AtencionCasoInline]


@admin.register(AtencionCaso)
class AtencionCasoAdmin(admin.ModelAdmin):
    list_display = ('caso', 'etapa', 'fecha', 'servicio', 'resultado')
    list_filter = ('resultado', 'fecha')
    search_fields = ('caso__nombre_vecino', 'servicio')
    list_select_related = ('caso',)
