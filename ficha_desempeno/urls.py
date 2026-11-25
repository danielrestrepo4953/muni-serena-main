from django.urls import path

from . import views

urlpatterns = [
    path('personal/', views.vista_ficha_personal_lista, name='ficha_personal_lista'),
    path('personal/<int:funcionario_id>/', views.vista_ficha_personal, name='ficha_personal_detalle'),
    path('personal/<int:funcionario_id>/periodos-anteriores/', views.vista_historial_periodos, name='ficha_personal_historial'),
    path('personal/<int:funcionario_id>/registrar/', views.vista_registrar_actividad, name='registrar_actividad'),
    path('personal/<int:funcionario_id>/semaforo/', views.editar_semaforo, name='editar_semaforo'),
    path('personal/<int:funcionario_id>/items/crear/', views.crear_item_desempeno, name='crear_item_desempeno'),
    path('personal/<int:funcionario_id>/items/<int:item_id>/editar/', views.editar_item_desempeno, name='editar_item_desempeno'),
    path('personal/<int:funcionario_id>/items/<int:item_id>/eliminar/', views.eliminar_item_desempeno, name='eliminar_item_desempeno'),
    path('personal/<int:funcionario_id>/reconocimientos/crear/', views.crear_reconocimiento, name='crear_reconocimiento'),
    path('personal/<int:funcionario_id>/reconocimientos/<int:reconocimiento_id>/revertir/', views.revertir_reconocimiento, name='revertir_reconocimiento'),
    path('periodo-actual/', views.modal_periodo_actual, name='modal_periodo_actual'),
    path('mi-tablero/', views.vista_mi_tablero, name='mi_tablero'),
    path('mi-tablero/periodos-anteriores/', views.vista_mi_historial_periodos, name='mi_historial_periodos'),
    path('tablero-delegacion/', views.vista_tablero_delegacion, name='tablero_delegacion'),
    path('vista-global/', views.vista_global, name='vista_global'),
]
