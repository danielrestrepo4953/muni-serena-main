from django.urls import path
from . import views

urlpatterns = [
    path('casos/', views.vista_lista_casos, name='lista_casos'),
    path('casos/sugerencias/vecinos/', views.sugerencias_vecinos_beneficiario, name='sugerencias_vecinos_beneficiario'),
    path('casos/sugerencias/vecino/<int:vecino_id>/', views.detalle_vecino_sugerido, name='detalle_vecino_sugerido'),
    path('casos/sugerencias/vecino/<int:vecino_id>/organizaciones/', views.organizaciones_presididas, name='organizaciones_presididas'),
    path('casos/crear/', views.vista_crear_caso, name='crear_caso'),
    path('casos/crear/vecino/', views.crear_vecino_beneficiario, name='crear_vecino_para_nuevo_caso'),
    path('casos/<int:caso_id>/', views.vista_detalle_caso, name='detalle_caso'),
    path('casos/<int:caso_id>/editar/', views.vista_editar_caso, name='editar_caso'),
    path('casos/<int:caso_id>/editar/vecino/', views.crear_vecino_beneficiario, name='crear_vecino_para_caso'),
    path('casos/<int:caso_id>/atencion/', views.vista_agregar_atencion, name='agregar_atencion'),
    path('casos/<int:caso_id>/etapas/<int:etapa_id>/evidencias/', views.vista_evidencias_etapa, name='evidencias_etapa_social'),
    path('casos/<int:caso_id>/etapas/<int:etapa_id>/editar/', views.vista_editar_etapa, name='editar_etapa_social'),
    path('casos/<int:caso_id>/eliminar/', views.vista_eliminar_caso, name='eliminar_caso'),
]
