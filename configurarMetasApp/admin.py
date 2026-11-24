from django.contrib import admin

from .models import ItemMeta, Periodo


class ItemMetaInline(admin.TabularInline):
    model = ItemMeta
    extra = 1


@admin.register(Periodo)
class PeriodoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'creado_en', 'total_items')
    search_fields = ('nombre',)
    inlines = [ItemMetaInline]

    @admin.display(description='Ítems')
    def total_items(self, obj):
        return obj.items.count()


@admin.register(ItemMeta)
class ItemMetaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'periodo', 'meta', 'ponderacion')
    list_filter = ('periodo',)
    search_fields = ('nombre', 'periodo__nombre')
    list_select_related = ('periodo',)
