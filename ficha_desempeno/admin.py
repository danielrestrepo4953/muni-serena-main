from django.contrib import admin

from .models import Funcionario, ItemDesempeno, Reconocimiento


class ItemDesempenoInline(admin.TabularInline):
    model = ItemDesempeno
    extra = 1


@admin.register(Funcionario)
class FuncionarioAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'cargo', 'delegacion', 'meta_trimestre', 'avance_actual')
    list_filter = ('delegacion',)
    search_fields = ('nombre', 'cargo')
    inlines = [ItemDesempenoInline]


@admin.register(ItemDesempeno)
class ItemDesempenoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'funcionario', 'meta', 'avance', 'ponderador')
    list_filter = ('funcionario__delegacion',)
    search_fields = ('nombre', 'funcionario__nombre')


@admin.register(Reconocimiento)
class ReconocimientoAdmin(admin.ModelAdmin):
    list_display = ('tipo', 'funcionario', 'valor', 'fecha', 'registrado_por')
    list_filter = ('tipo', 'fecha', 'funcionario__delegacion')
    search_fields = ('motivo', 'funcionario__nombre')
