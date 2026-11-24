from django.urls import path

from . import views

urlpatterns = [
    path('tipos/', views.tipos_lista, name='tipos_lista'),
    path('tipos/exportar/', views.exportar_tipos, name='exportar_tipos'),
    path('tipos/crear/', views.crear_tipo, name='crear_tipo'),
    path('tipos/<int:tipo_id>/editar/', views.editar_tipo, name='editar_tipo'),
    path('tipos/<int:tipo_id>/eliminar/', views.eliminar_tipo, name='eliminar_tipo'),
    path('tipos/<int:tipo_id>/subatenciones/crear/', views.crear_subatencion, name='crear_subatencion'),
    path('subatenciones/<int:subatencion_id>/editar/', views.editar_subatencion, name='editar_subatencion'),
    path('subatenciones/<int:subatencion_id>/eliminar/', views.eliminar_subatencion, name='eliminar_subatencion'),
    path('actividades-servicios/', views.actividades_servicios_lista, name='actividades_servicios_lista'),
    path('actividades-servicios/exportar/', views.exportar_actividades_servicios, name='exportar_actividades_servicios'),
    path('actividades-servicios/crear/', views.crear_actividad_servicio, name='crear_actividad_servicio'),
    path('actividades-servicios/<int:actividad_id>/editar/', views.editar_actividad_servicio, name='editar_actividad_servicio'),
    path('actividades-servicios/<int:actividad_id>/eliminar/', views.eliminar_actividad_servicio, name='eliminar_actividad_servicio'),
    path('unidades/', views.unidades_lista, name='unidades_lista'),
    path('unidades/crear/', views.crear_unidad, name='crear_unidad'),
    path('unidades/<int:unidad_id>/editar/', views.editar_unidad, name='editar_unidad'),
    path('unidades/<int:unidad_id>/eliminar/', views.eliminar_unidad, name='eliminar_unidad'),
    path('areas-apoyo/', views.areas_apoyo_lista, name='areas_apoyo_lista'),
    path('areas-apoyo/crear/', views.crear_area_apoyo, name='crear_area_apoyo'),
    path('areas-apoyo/<int:area_id>/editar/', views.editar_area_apoyo, name='editar_area_apoyo'),
    path('areas-apoyo/<int:area_id>/eliminar/', views.eliminar_area_apoyo, name='eliminar_area_apoyo'),
    path('cargos/', views.cargos_lista, name='cargos_lista'),
    path('cargos/exportar/', views.exportar_cargos, name='exportar_cargos'),
    path('cargos/crear/', views.crear_cargo, name='crear_cargo'),
    path('cargos/<int:cargo_id>/editar/', views.editar_cargo, name='editar_cargo'),
    path('cargos/<int:cargo_id>/eliminar/', views.eliminar_cargo, name='eliminar_cargo'),
]
