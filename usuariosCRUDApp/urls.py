from django.urls import path

from usuariosCRUDApp import views


urlpatterns = [
    path('', views.cuentas_lista, name='usuarios_lista'),
    path('cuentas/', views.cuentas_lista, name='cuentas_lista'),
    path('cuentas/exportar/', views.exportar_cuentas, name='exportar_cuentas'),
    path('cuentas/crear/', views.crear_cuenta, name='crear_cuenta'),
    path('cuentas/<int:user_id>/editar/', views.editar_cuenta, name='editar_cuenta'),
    path('cuentas/<int:user_id>/eliminar/', views.eliminar_cuenta, name='eliminar_cuenta'),
]
