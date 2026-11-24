from django.urls import path

from . import views

urlpatterns = [
    path('', views.reportes, name='reportes'),
    path('exportar/', views.exportar_reporte_excel, name='exportar_reporte_excel'),
    path('exportar/pdf/', views.exportar_reporte_pdf, name='exportar_reporte_pdf'),
    path('buscar/', views.buscar_global, name='buscar_global'),
]
