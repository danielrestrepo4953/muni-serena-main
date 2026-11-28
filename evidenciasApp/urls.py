from django.urls import path

from . import views


urlpatterns = [
    path('', views.dashboard_evidencias, name='dashboard_evidencias'),
    path('actividad/<int:actividad_id>/evidencias/', views.ver_evidencias_actividad, name='ver_evidencias_actividad'),
    path('<int:evidencia_id>/validar/', views.validar_evidencia, name='validar_evidencia'),
    path('<int:evidencia_id>/editar/', views.editar_evidencia, name='editar_evidencia'),
    path('<int:evidencia_id>/eliminar/', views.eliminar_evidencia, name='eliminar_evidencia'),
    path('compromiso/<int:compromiso_id>/', views.evidencias_compromiso, name='evidencias_compromiso'),
    path('compromiso/<int:compromiso_id>/verificar/', views.verificar_compromiso, name='verificar_compromiso'),
    path('subir/', views.subir_evidencia, name='subir_evidencia'),
]
