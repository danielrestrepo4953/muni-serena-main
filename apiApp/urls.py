from django.urls import path

from . import views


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
    path('evidencias/', views.api_subir_evidencia, name='api_subir_evidencia'),
    path('evidencias/<int:evidencia_id>/validar/', views.api_validar_evidencia, name='api_validar_evidencia'),
]
