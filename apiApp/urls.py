from django.urls import path

from . import tubo_gestion, views


urlpatterns = [
    path('login/', views.api_login, name='api_login'),
    path('me/', views.api_me, name='api_me'),
    path('csrf/', views.api_csrf, name='api_csrf'),
    path('social/casos/', views.api_social_cases, name='api_social_cases'),
    path('social/casos/<int:caso_id>/', views.api_social_case_detail, name='api_social_case_detail'),
    path('password-reset/request/', views.api_password_reset_request, name='api_password_reset_request'),
    path('password-reset/verify/', views.api_password_reset_verify, name='api_password_reset_verify'),
    path('password-reset/confirm/', views.api_password_reset_confirm, name='api_password_reset_confirm'),
    path('password-reset/open/', views.api_password_reset_open, name='api_password_reset_open'),
    path('tubo/', views.api_tubo, name='api_tubo'),
    path('tubo/cumplimiento/', views.api_tubo_cumplimiento, name='api_tubo_cumplimiento'),
    path('tubo/delegaciones/', tubo_gestion.delegaciones, name='api_tubo_delegaciones'),
    path('tubo/delegaciones/<int:delegacion_id>/cumplimiento/', views.api_tubo_cumplimiento, name='api_tubo_cumplimiento_delegacion'),
    path('tubo/periodo-vigente/', tubo_gestion.periodo_vigente, name='api_tubo_periodo_vigente'),
    path('tubo/delegaciones/<int:delegacion_id>/periodo-vigente/', tubo_gestion.periodo_vigente, name='api_tubo_periodo_delegacion'),
    path('tubo/formulario/', tubo_gestion.formulario, name='api_tubo_formulario'),
    path('tubo/vecinos/', tubo_gestion.vecinos, name='api_tubo_vecinos'),
    path('tubo/origenes/casos/', tubo_gestion.casos, name='api_tubo_casos'),
    path('tubo/origenes/casos/<int:caso_id>/gestiones/', tubo_gestion.gestiones, name='api_tubo_gestiones'),
    path('tubo/origenes/actividades/', tubo_gestion.actividades, name='api_tubo_actividades'),
    path('tubo/compromisos/', tubo_gestion.crear, name='api_tubo_crear'),
    path('tubo/compromisos/<int:pk>/', tubo_gestion.registro, name='api_tubo_registro'),
    path('tubo/compromisos/<int:pk>/formulario/', tubo_gestion.formulario, name='api_tubo_registro_formulario'),
    path('tubo/compromisos/<int:pk>/estado/', tubo_gestion.mover, name='api_tubo_mover'),
    path('tubo/compromisos/<int:pk>/reasignacion/', tubo_gestion.reasignar, name='api_tubo_reasignar'),
    path('tubo/compromisos/<int:pk>/reenvio/', tubo_gestion.reenviar, name='api_tubo_reenviar'),
    path('tubo/compromisos/<int:pk>/comentarios/', tubo_gestion.comentarios, name='api_tubo_comentarios'),
    path('tubo/compromisos/<int:pk>/comentarios/<int:comentario_id>/', tubo_gestion.retirar_comentario, name='api_tubo_retirar_comentario'),
    path('tubo/compromisos/<int:pk>/evidencias/', tubo_gestion.evidencias, name='api_tubo_evidencias'),
    path('tubo/compromisos/<int:pk>/evidencias/<int:evidencia_id>/', tubo_gestion.retirar_evidencia, name='api_tubo_retirar_evidencia'),
    path('evidencias/', views.api_subir_evidencia, name='api_subir_evidencia'),
    path('evidencias/<int:evidencia_id>/validar/', views.api_validar_evidencia, name='api_validar_evidencia'),
]
