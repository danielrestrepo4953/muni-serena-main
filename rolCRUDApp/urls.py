from django.urls import path

from rolCRUDApp import views


urlpatterns = [
	path('', views.inicio_rolCRUD, name='inicio_rolCRUD'),
    path('jerarquia/', views.editar_jerarquia, name='editar_jerarquia'),
    path('exportar/', views.exportar_roles, name='exportar_roles'),
    path('crearrol/', views.crearrol, name='crearrol'),
    path('editarrol/<int:rol_id>/', views.editarrol, name='editarrol'),
    path('cambiar-estado/<int:rol_id>/', views.cambiar_estado_rol, name='cambiar_estado_rol'),
    path('eliminar/<int:rol_id>/', views.eliminarrol, name='eliminarrol'),
    path('permisos/', views.permisos_lista, name='permisos_lista'),
    path('permisos/<int:permiso_id>/toggle/', views.toggle_permiso, name='toggle_permiso'),
    path('tipos-de-rol/', views.tipos_rol_lista, name='tipos_rol_lista'),
    path('tipos-de-rol/crear/', views.crear_tipo_rol, name='crear_tipo_rol'),
    path('tipos-de-rol/<int:tipo_id>/editar/', views.editar_tipo_rol, name='editar_tipo_rol'),
    path('tipos-de-rol/<int:tipo_id>/estado/', views.cambiar_estado_tipo_rol, name='cambiar_estado_tipo_rol'),
    path('tipos-de-rol/<int:tipo_id>/eliminar/', views.eliminar_tipo_rol, name='eliminar_tipo_rol'),
]
