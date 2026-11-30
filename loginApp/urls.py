from django.urls import path

from . import views


urlpatterns = [
    path('alcance-listados/', views.cambiar_alcance_listados, name='cambiar_alcance_listados'),
    path('', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('registro/', views.registro_view, name='registro'),
    path('verificar-correo/', views.verificar_correo, name='verificar_correo'),
    path('reenviar-verificacion/', views.reenviar_verificacion, name='reenviar_verificacion'),
    path('recuperar/', views.solicitar_recuperacion, name='solicitar_recuperacion'),
    path('recuperar/codigo/', views.verificar_codigo_recuperacion, name='verificar_codigo_recuperacion'),
    path('recuperar/reenviar-codigo/', views.reenviar_codigo_recuperacion, name='reenviar_codigo_recuperacion'),
    path('cambio-obligatorio/', views.cambio_obligatorio, name='cambio_obligatorio'),
    path('recuperar/<uidb64>/<token>/', views.restablecer_contrasena, name='restablecer_contrasena'),
    path('sesion/activa/', views.mantener_sesion, name='mantener_sesion'),
    path('tour/completado/', views.completar_tour, name='completar_tour'),
    path('tour/reiniciar/', views.reiniciar_tour, name='reiniciar_tour'),
    path('2fa/', views.two_factor_verificar, name='2fa_verificar'),
    path('2fa/reenviar/', views.two_factor_reenviar, name='2fa_reenviar'),
    path('2fa/configurar/', views.two_factor_configurar, name='2fa_configurar'),
    path('2fa/desactivar/', views.two_factor_desactivar, name='2fa_desactivar'),
    path('passkey/registrar/opciones/', views.passkey_registrar_opciones, name='passkey_registrar_opciones'),
    path('passkey/registrar/', views.passkey_registrar, name='passkey_registrar'),
    path('passkey/login/opciones/', views.passkey_login_opciones, name='passkey_login_opciones'),
    path('passkey/login/', views.passkey_login, name='passkey_login'),
    path('passkey/<int:passkey_id>/eliminar/', views.passkey_eliminar, name='passkey_eliminar'),
    path('perfil/', views.perfil, name='perfil'),
    path('perfil/contrasena/', views.iniciar_cambio_contrasena, name='iniciar_cambio_contrasena'),
    path('perfil/contrasena/confirmar/', views.confirmar_cambio_contrasena, name='confirmar_cambio_contrasena'),
    path('cambiar-delegacion/', views.cambiar_delegacion, name='cambiar_delegacion'),
]