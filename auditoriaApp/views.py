from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.db.models import Q
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from auditoriaApp.services import registrar_evento
from ficha_desempeno.models import Funcionario
from loginApp.security import aplicar_filtro_delegacion
from rolCRUDApp.decorators import capability_required, role_permission_required
from sgr_project.paginacion import paginar
from .models import Alerta, Comentario, RegistroAuditoria


def _filtrar_registros(consulta):
	registros = RegistroAuditoria.objects.all()
	if consulta:
		registros = registros.filter(
			Q(identificador__icontains=consulta)
			| Q(usuario__icontains=consulta)
			| Q(evento__icontains=consulta)
			| Q(valor_antiguo__icontains=consulta)
			| Q(valor_nuevo__icontains=consulta)
		)
	return registros


@capability_required('consultar_auditoria')
@role_permission_required('auditoria.view')
def registros_auditoria(request):
	consulta = request.GET.get('q', '').strip()
	page_obj, total = paginar(request, _filtrar_registros(consulta))
	return render(request, 'auditoriaApp/registros.html', {
		'registros': page_obj.object_list,
		'page_obj': page_obj,
		'total': total,
		'q': consulta,
	})


@role_permission_required('auditoria.view')
def lista_alertas(request):
	consulta = request.GET.get('q', '').strip()
	alertas = aplicar_filtro_delegacion(
		request, Alerta.objects.select_related('delegacion'), 'delegacion',
	).order_by('-creada_en')
	if consulta:
		alertas = alertas.filter(
			Q(mensaje__icontains=consulta)
			| Q(tipo__icontains=consulta)
			| Q(severidad__icontains=consulta)
			| Q(delegacion__nombre__icontains=consulta)
		)
	page_obj, total = paginar(request, alertas)
	return render(request, 'auditoriaApp/alertas.html', {
		'alertas': page_obj.object_list,
		'page_obj': page_obj,
		'total': total,
		'q': consulta,
	})


@role_permission_required('auditoria.view')
@require_POST
def marcar_alerta(request, alerta_id):
	aplicar_filtro_delegacion(
		request, Alerta.objects.all(), 'delegacion',
	).filter(pk=alerta_id).update(leida=True)
	return redirect('lista_alertas')


@role_permission_required('desempeno.view')
@require_POST
def agregar_comentario(request):
	"""Comentario sobre una ficha de desempeño dentro del alcance del usuario."""
	ct = ContentType.objects.filter(app_label='ficha_desempeno', model='funcionario').first()
	obj_id = request.POST.get('object_id')
	texto = (request.POST.get('texto') or '').strip()
	if ct is None or not obj_id or not texto:
		messages.error(request, 'No se pudo agregar el comentario: datos incompletos.')
		return redirect('ficha_personal_lista')

	funcionario = aplicar_filtro_delegacion(
		request, Funcionario.objects.all(), 'delegacion',
	).filter(pk=obj_id).first()
	if funcionario is None:
		messages.error(request, 'La ficha no existe o no tienes acceso a ella.')
		return redirect('ficha_personal_lista')
	if len(texto) > 1000:
		messages.error(request, 'El comentario no puede superar los 1000 caracteres.')
		return redirect('ficha_personal_detalle', funcionario_id=funcionario.pk)

	Comentario.objects.create(
		content_type=ct,
		object_id=funcionario.pk,
		autor=request.user,
		texto=texto,
	)
	registrar_evento(
		'Comentario agregado', request=request,
		identificador_objetivo=f'{ct.pk}:{funcionario.pk}',
	)
	messages.success(request, 'Comentario agregado.')
	return redirect('ficha_personal_detalle', funcionario_id=funcionario.pk)
