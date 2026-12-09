from hashlib import sha256
import json
import os
import re
import secrets
import uuid
from urllib.parse import urlencode

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Q
from django.contrib.auth import get_user_model, login as auth_login
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.forms import AuthenticationForm, SetPasswordForm
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import render
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from agenda_colectiva.models import Compromiso
from atencion_social.models import CasoSocial
from auditoriaApp.services import registrar_evento
from correspondenciaApp.models import Carta
from evidenciasApp.forms import EvidenciaUploadForm
from evidenciasApp.models import Evidencia
from loginApp.models import SecurityProfile
from loginApp.security import (
    aplicar_filtro_delegacion,
    construir_enlaces_recuperacion_android,
    delegacion_de,
    delegacion_filtro,
    emitir_codigo,
    finalizar_recuperacion,
    limpiar_intentos_login,
    login_bloqueado,
    obtener_perfil,
    permitir_solicitud_recuperacion,
    registrar_login_fallido,
    resolver_usuario,
    usuario_desde_uidb64,
    validar_codigo,
)
from loginApp.tokens import token_generator
from rolCRUDApp.models import UserRole
from sgr_project.utils import nombre_de_usuario
from rolCRUDApp.decorators import user_has_role_permission
from rolCRUDApp.permisos import permisos_de_usuario

from .decorators import (
    PERMISOS_MOVILES,
    api_json_required,
    api_login_required,
    api_permission_required,
)

from .permisos_tubo import acciones_compromiso, permiso_compromiso
from .tubo import (
    alcance_visible_tubo, compromisos_tubo_moviles, delegacion_principal_activa,
    delegaciones_visibles_tubo, filtrar_busqueda_compromisos, id_tubo,
)

User = get_user_model()


def _json_body(request):
    try:
        body = json.loads(request.body or '{}')
    except (TypeError, ValueError):
        return None
    return body if isinstance(body, dict) else None


def _rate_limit_por_ip(request, prefijo, limite=20, ventana=3600):
    """Límite simple por IP para endpoints sensibles (OTP/reset)."""
    ip = request.META.get('REMOTE_ADDR') or 'unknown'
    digest = sha256(f'{settings.SECRET_KEY}:{ip}'.encode()).hexdigest()
    key = f'{prefijo}:{digest}'
    usados = cache.get(key, 0)
    if usados >= limite:
        return False
    cache.set(key, usados + 1, ventana)
    return True


@login_not_required
@csrf_exempt
@require_POST
@api_json_required
def api_login(request):
    body = _json_body(request)
    if body is None:
        return JsonResponse({'ok': False, 'error': 'invalid_json'}, status=400)
    data = {
        'username': str(body.get('username') or ''),
        'password': str(body.get('password') or ''),
    }

    username = (data.get('username') or '').strip()
    password = data.get('password') or ''
    ip_address = request.META.get('REMOTE_ADDR')
    canonical = resolver_usuario(username)

    if login_bloqueado(canonical, ip_address):
        return JsonResponse({'ok': False, 'error': 'account_locked'}, status=429)

    pending_user = User.objects.filter(username__iexact=canonical).first()
    if (
        pending_user is not None
        and pending_user.is_active
        and password
        and pending_user.check_password(password)
    ):
        if not obtener_perfil(pending_user).correo_verificado:
            return JsonResponse({'ok': False, 'error': 'email_not_verified'}, status=403)

    form = AuthenticationForm(request, data=data)
    if form.is_valid():
        user = form.get_user()
        profile = obtener_perfil(user)
        if not profile.correo_verificado:
            return JsonResponse({'ok': False, 'error': 'email_not_verified'}, status=403)
        auth_login(request, user)
        request.session['session_token'] = secrets.token_urlsafe(32)
        limpiar_intentos_login(canonical, ip_address)
        if profile.recuperacion_en_curso:
            profile.recuperacion_en_curso = False
            profile.save(update_fields=['recuperacion_en_curso'])
        return JsonResponse({
            'ok': True,
            'session_token': request.session['session_token'],
            'csrf_token': get_token(request),
            'user': nombre_de_usuario(user),
        })

    # El signal user_login_failed ya incrementa el intento para /api/login.
    return JsonResponse({'ok': False, 'error': 'invalid_credentials'}, status=401)


def _enmascarar_valor(valor, visibles=4):
    texto = str(valor or '')
    if not texto:
        return texto
    if len(texto) <= visibles:
        return '*' * len(texto)
    return '*' * (len(texto) - visibles) + texto[-visibles:]


def _enmascarar_correo(correo):
    texto = str(correo or '')
    if '@' not in texto:
        return _enmascarar_valor(texto)
    local, dominio = texto.split('@', 1)
    return f'{local[:1]}***@{dominio}' if local else f'***@{dominio}'


@api_login_required
def api_me(request):
    user = request.user
    permisos = permisos_de_usuario(user)
    permisos_moviles = PERMISOS_MOVILES if permisos is None else permisos & PERMISOS_MOVILES
    grupos = list(user.groups.order_by('name').values('id', 'name'))
    roles_aplicacion = list(
        UserRole.objects.filter(user=user, rol__estado=True)
        .select_related('rol')
        .order_by('rol__nombre')
    )
    email = _enmascarar_correo(user.email) if getattr(settings, 'API_MASK_PII', False) else user.email
    delegacion = delegacion_de(user)
    return JsonResponse({
        'ok': True,
        'mobile_permissions': sorted(permisos_moviles),
        'user': {
            'id': user.pk,
            'username': user.get_username(),
            'email': email,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'full_name': user.get_full_name(),
            'is_staff': user.is_staff,
            'is_superuser': user.is_superuser,
            'is_active': user.is_active,
            'email_verified': obtener_perfil(user).correo_verificado,
            'roles': grupos,
            'delegacion_principal': {
                'id': delegacion.pk, 'nombre': delegacion.nombre, 'activa': delegacion.activo,
            } if delegacion else None,
            'application_roles': [
                {
                    'id': assignment.rol_id,
                    'name': assignment.rol.nombre,
                    'type': assignment.rol.tipo_rol,
                    'scope': assignment.rol.ambito_acceso,
                }
                for assignment in roles_aplicacion
            ],
        },
    })


def _serializar_atencion_social(atencion):
    from atencion_social.services import evidencias_de_etapa

    vinculada = atencion.compromisos.exists()
    evidencias = list(evidencias_de_etapa(atencion))
    evidencia = next(iter(evidencias), None)
    return {
        'id': atencion.pk,
        'stage': atencion.etapa,
        'date': atencion.fecha.isoformat() if atencion.fecha else None,
        'service': atencion.servicio,
        'type': atencion.tipo_atencion.nombre if atencion.tipo_atencion else None,
        'subtype': atencion.subtipo_atencion.nombre if atencion.subtipo_atencion else None,
        'requires_visit': atencion.requiere_visita,
        'enters_agenda': vinculada,
        'observation': atencion.observacion,
        'result': atencion.resultado,
        'evidence_id': evidencia.pk if evidencia else None,
        'evidence_url': evidencia.imagen_url if evidencia else None,
        'evidences': [{'id': adjunto.pk, 'url': adjunto.imagen_url} for adjunto in evidencias],
    }


def _serializar_caso_social(caso, incluir_atenciones=False):
    data = {
        'id': caso.pk,
        'rut': caso.rut_vecino,
        'name': caso.nombre_vecino,
        'address': caso.direccion,
        'phone': caso.telefono,
        'delegation': {
            'id': caso.delegacion_id,
            'name': caso.delegacion.nombre if caso.delegacion else None,
        },
        'created_by': {
            'id': caso.creado_por_id,
            'username': caso.creado_por.get_username() if caso.creado_por else None,
        },
        'created_at': caso.creado_en.isoformat() if caso.creado_en else None,
        'attention_count': caso.total_atenciones,
        'attention_limit': 3,
        'can_add_attention': not caso.limite_alcanzado,
    }
    if getattr(settings, 'API_MASK_PII', False):
        data['rut'] = _enmascarar_valor(data['rut'])
        data['phone'] = _enmascarar_valor(data['phone'])
        data['address'] = '***' if data['address'] else ''
    if incluir_atenciones:
        data['attentions'] = [
            _serializar_atencion_social(atencion)
            for atencion in caso.atenciones.all()
        ]
    return data


@api_login_required
@api_permission_required('movil.social')
def api_social_cases(request):
    casos = aplicar_filtro_delegacion(
        request,
        CasoSocial.objects.select_related('delegacion', 'creado_por').prefetch_related('atenciones'),
        'delegacion',
    )
    consulta = request.GET.get('q', '').strip()
    if consulta:
        from sgr_project.busqueda import prefijo_rut
        from sgr_project.crypto import huella_rut
        from atencion_social.models import CasoSocialRutPrefijo

        filtro = Q(nombre_vecino__icontains=consulta) | Q(rut_vecino_hash=huella_rut(consulta))
        parcial = prefijo_rut(consulta)
        if parcial:
            longitud, huella = parcial
            filtro |= Q(pk__in=CasoSocialRutPrefijo.objects.filter(
                longitud=longitud, huella=huella,
            ).values('caso_id'))
        casos = casos.filter(filtro)

    return JsonResponse({
        'ok': True,
        'cases': [_serializar_caso_social(caso) for caso in casos],
    })


@api_login_required
@api_permission_required('movil.social')
def api_social_case_detail(request, caso_id):
    caso = aplicar_filtro_delegacion(
        request,
        CasoSocial.objects.select_related('delegacion', 'creado_por').prefetch_related(
            'atenciones__tipo_atencion',
            'atenciones__subtipo_atencion',
        ),
        'delegacion',
    ).filter(pk=caso_id).first()
    if caso is None:
        return JsonResponse({'ok': False, 'error': 'not_found'}, status=404)

    return JsonResponse({'ok': True, 'case': _serializar_caso_social(caso, incluir_atenciones=True)})


@login_not_required
@csrf_exempt
@require_POST
@api_json_required
def api_password_reset_request(request):
    if not permitir_solicitud_recuperacion(request):
        return JsonResponse({'ok': False, 'error': 'rate_limited'}, status=429)
    body = _json_body(request)
    email = ((body or {}).get('email') or '').strip().lower() if body else ''
    user = User.objects.filter(email__iexact=email).first() if email else None
    if user:
        profile = obtener_perfil(user)
        if profile.correo_verificado:
            if user.is_active:
                user.is_active = False
                user.save(update_fields=['is_active'])
                registrar_evento('Cuenta desactivada para recuperación', request=request, user=user)
            if not profile.recuperacion_en_curso:
                profile.recuperacion_en_curso = True
                profile.save(update_fields=['recuperacion_en_curso'])
            enlace_android, enlace_web, enlace_apertura = construir_enlaces_recuperacion_android(
                user, request=request,
            )
            emitir_codigo(
                user, SecurityProfile.PURPOSE_RESET, request=request,
                enlaces={
                    'android': enlace_android,
                    'web': enlace_web,
                    'apertura': enlace_apertura,
                },
            )
    registrar_evento('Solicitud recuperación contraseña Android', request=request)
    return JsonResponse({
        'ok': True,
        'message': 'Si existe una cuenta verificada para ese correo, recibirás instrucciones.',
    })


@login_not_required
@csrf_exempt
@require_POST
@api_json_required
def api_password_reset_verify(request):
    if not _rate_limit_por_ip(request, 'password-reset-verify', limite=30, ventana=3600):
        return JsonResponse({'ok': False, 'error': 'rate_limited'}, status=429)
    body = _json_body(request)
    if not body:
        return JsonResponse({'ok': False, 'error': 'invalid_json'}, status=400)

    email = str(body.get('email') or '').strip().lower()
    code = str(body.get('code') or '').strip()
    if not email or not re.fullmatch(r'\d{6}', code):
        return JsonResponse({'ok': False, 'error': 'invalid_code'}, status=400)

    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        return JsonResponse({'ok': False, 'error': 'invalid_code'}, status=400)

    result, remaining = validar_codigo(
        obtener_perfil(user), code, SecurityProfile.PURPOSE_RESET, request=request,
    )
    if result != 'valid':
        return JsonResponse(
            {'ok': False, 'error': result, 'remaining': remaining}, status=400,
        )

    uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
    token = token_generator.make_token(user)
    return JsonResponse({'ok': True, 'uid': uidb64, 'token': token})


@login_not_required
@csrf_exempt
@require_POST
@api_json_required
def api_password_reset_confirm(request):
    body = _json_body(request)
    if not body:
        return JsonResponse({'ok': False, 'error': 'invalid_json'}, status=400)

    user = usuario_desde_uidb64(body.get('uid', ''))
    token = body.get('token', '')
    if user is None or not token_generator.check_token(user, token):
        return JsonResponse({'ok': False, 'error': 'invalid_or_expired_token'}, status=400)

    form = SetPasswordForm(user, data={
        'new_password1': body.get('new_password1', ''),
        'new_password2': body.get('new_password2', ''),
    })
    if not form.is_valid():
        return JsonResponse({'ok': False, 'error': 'invalid_password', 'errors': form.errors}, status=400)

    finalizar_recuperacion(user, form, request=request)
    return JsonResponse({'ok': True, 'message': 'La contraseña se actualizó correctamente.'})


@login_not_required
@require_GET
def api_password_reset_open(request):
    uidb64 = request.GET.get('uid', '')
    token = request.GET.get('token', '')
    user = usuario_desde_uidb64(uidb64)
    if user is None or not token_generator.check_token(user, token):
        return HttpResponse(
            'El enlace de recuperación no es válido o ya venció.',
            status=400,
            content_type='text/plain; charset=utf-8',
        )

    deep_link = f'{settings.ANDROID_RECOVERY_DEEP_LINK}?{urlencode({"uid": uidb64, "token": token})}'
    intent_link = (
        f'intent://password-reset?{urlencode({"uid": uidb64, "token": token})}'
        f'#Intent;scheme=sgr;package={settings.ANDROID_APPLICATION_ID};end'
    )
    return render(request, 'apiApp/password_reset_open.html', {
        'intent_link': intent_link,
        'deep_link': deep_link,
    })


@api_login_required
def api_csrf(request):
    return JsonResponse({'ok': True, 'csrf_token': get_token(request)})


@api_login_required
@api_permission_required('movil.tubo')
@require_GET
def api_tubo(request):
    alcances = request.GET.getlist('alcance')
    ids = request.GET.getlist('delegacion_id')
    alcance = alcances[0] if alcances else 'local'
    if (len(alcances) > 1 or alcance not in ('local', 'global', 'delegacion')
            or (len(ids) != 1 if alcance == 'delegacion' else bool(ids))):
        return JsonResponse({'ok': False, 'error': 'invalid_scope'}, status=400)
    if alcance == 'global' and alcance_visible_tubo(request.user, lectura=True) != 'global':
        return JsonResponse({'ok': False, 'error': 'permission_denied'}, status=403)
    delegacion = delegacion_principal_activa(request.user) if alcance == 'local' else None
    if alcance == 'delegacion':
        delegacion_id = id_tubo(ids[0])
        if delegacion_id is None:
            return JsonResponse({'ok': False, 'error': 'invalid_scope'}, status=400)
        delegacion = delegaciones_visibles_tubo(request.user, lectura=True).filter(pk=delegacion_id).first()
        if delegacion is None:
            return JsonResponse({'ok': False, 'error': 'not_found'}, status=404)

    queryset = (
        Compromiso.objects
        .annotate(tiene_carta_activa=Exists(Carta.objects.filter(compromiso_id=OuterRef('pk'))))
        .select_related('responsable', 'territorio', 'trimestre', 'programacion', 'unidad')
        .prefetch_related('evidencias', 'actividades_app__evidencias')
    )
    queryset = compromisos_tubo_moviles(request, queryset, alcance='global' if delegacion else alcance)
    if delegacion:
        queryset = queryset.filter(territorio=delegacion)

    estado = request.GET.get('estado', '').strip()
    if estado in dict(Compromiso.ESTADOS):
        queryset = queryset.filter(estado=estado)
    if request.GET.get('mine') in ('1', 'true', 'True'):
        queryset = queryset.filter(responsable=request.user)

    consultas = request.GET.getlist('q')
    consulta = consultas[0].strip() if consultas else ''
    if len(consultas) > 1 or len(consulta) > 150:
        return JsonResponse({'ok': False, 'error': 'invalid_query'}, status=400)
    if consulta:
        queryset = filtrar_busqueda_compromisos(queryset, consulta)

    return JsonResponse({
        'ok': True, 'alcance': alcance, 'delegacion': datos_delegacion(delegacion),
        'busqueda': {'aplicada': bool(consulta), 'consulta': consulta},
        'compromisos': [serializar_tarjeta_tubo(request, compromiso) for compromiso in queryset],
    }, headers={'Cache-Control': 'private, no-store'})


def datos_delegacion(delegacion):
    return {'id': delegacion.pk, 'nombre': delegacion.nombre} if delegacion else None


def serializar_tarjeta_tubo(request, compromiso):
    acciones = acciones_compromiso(request, compromiso)
    tiene_carta = getattr(compromiso, 'tiene_carta_activa', None)
    if tiene_carta is None:
        tiene_carta = Carta.objects.filter(compromiso_id=compromiso.pk).exists()
    return {
        'version': compromiso.version,
        'acciones': acciones,
        'estados_disponibles': compromiso.estados_disponibles if 'mover' in acciones else [],
        'id': compromiso.pk,
        'vecino': compromiso.vecino,
        'descripcion': compromiso.descripcion,
        'estado': compromiso.estado,
        'revision': compromiso.revision,
        'territorio_id': compromiso.territorio_id,
        'territorio': compromiso.territorio.nombre if compromiso.territorio else None,
        'responsable': compromiso.nombre_responsable,
        'fecha_solicitud': compromiso.fecha_solicitud.isoformat() if compromiso.fecha_solicitud else None,
        'fecha_compromiso': compromiso.fecha_compromiso.isoformat() if compromiso.fecha_compromiso else None,
        'tipo_tubo': compromiso.tipo_tubo,
        'tiene_carta': tiene_carta,
        'ambito': compromiso.ambito,
        'mes_com': compromiso.mes_com,
        'unidad': compromiso.unidad.nombre if compromiso.unidad else None,
        'codigo_verificacion_foto': compromiso.codigo_verificacion_foto,
        'trimestre': compromiso.trimestre.nombre if compromiso.trimestre else None,
        'evidencias': [
            {'id': evidencia.pk, 'titulo': evidencia.titulo, 'estado': evidencia.estado, 'imagen_url': evidencia.imagen_url}
            for evidencia in compromiso.evidencias.all()
        ],
        'actividades': [
            {
                'id': actividad.pk,
                'codigo': actividad.codigo_evidencia,
                'descripcion': actividad.descripcion,
                'estado': actividad.estado,
                'fecha': actividad.fecha.isoformat(),
                'evidencias': [
                    {
                        'id': evidencia.pk,
                        'nombre': evidencia.archivo.name,
                        'url': request.build_absolute_uri(evidencia.archivo.url) if evidencia.archivo else None,
                    }
                    for evidencia in actividad.evidencias.all()
                ],
            }
            for actividad in compromiso.actividades_app.all()
        ],
    }

@api_login_required
@api_permission_required('movil.tubo')
@require_GET
def api_tubo_cumplimiento(request, delegacion_id=None):
    if delegacion_id is None:
        delegacion = delegacion_principal_activa(request.user)
    else:
        delegacion = delegaciones_visibles_tubo(request.user, lectura=True).filter(pk=delegacion_id).first()
        if delegacion is None:
            return JsonResponse({'ok': False, 'error': 'not_found'}, status=404)
    if delegacion is None:
        return JsonResponse({
            'ok': True,
            'estado': 'sin_delegacion',
            'delegacion': None,
            'total': 0,
            'realizados': 0,
            'porcentaje': None,
        })

    conteos = compromisos_tubo_moviles(request, Compromiso.objects.filter(territorio=delegacion), alcance='global').aggregate(
        total=Count('pk'),
        realizados=Count('pk', filter=Q(estado=Compromiso.ESTADO_REALIZADO)),
    )
    total, realizados = conteos['total'], conteos['realizados']
    return JsonResponse({
        'ok': True,
        'estado': 'disponible' if total else 'sin_compromisos',
        'delegacion': {'id': delegacion.pk, 'nombre': delegacion.nombre},
        **conteos,
        'porcentaje': round(realizados / total * 100, 2) if total else None,
    })


@api_login_required
@require_POST
@transaction.atomic
def api_subir_evidencia(request):
    data = request.POST.copy()
    if 'compromiso' not in data and data.get('compromiso_id'):
        data['compromiso'] = data['compromiso_id']

    delegacion = delegacion_filtro(request)
    compromiso = None
    if data.get('compromiso'):
        if not user_has_role_permission(request.user, 'movil.tubo'):
            return JsonResponse({'ok': False, 'error': 'permission_denied'}, status=403)
        visibles = compromisos_tubo_moviles(
            request, Compromiso.objects.all(), alcance=alcance_visible_tubo(request.user),
        )
        compromiso = visibles.select_for_update().filter(pk=id_tubo(data['compromiso'])).first()
        if compromiso is None:
            return JsonResponse({'ok': False, 'error': 'not_found'}, status=404)
        if not permiso_compromiso(request, compromiso, 'adjuntar'):
            return JsonResponse({'ok': False, 'error': 'permission_denied'}, status=403)
        if not compromiso.editable:
            return JsonResponse({'ok': False, 'error': 'compromiso_bloqueado'}, status=403)
        delegacion = compromiso.territorio
    elif not user_has_role_permission(request.user, 'movil.subir_evidencias'):
        return JsonResponse({'ok': False, 'error': 'permission_denied'}, status=403)

    form = EvidenciaUploadForm(data, request.FILES, delegacion=delegacion)
    if not form.is_valid():
        return JsonResponse({'ok': False, 'errors': form.errors}, status=400)

    imagen = form.cleaned_data['imagen']
    extension = os.path.splitext(imagen.name)[1].lower()
    nombre_archivo = f'evidencia_{int(timezone.now().timestamp())}_{uuid.uuid4().hex[:8]}{extension}'
    destino = os.path.join(settings.MEDIA_ROOT, 'evidencias', 'pendientes')
    os.makedirs(destino, exist_ok=True)
    ruta_completa = os.path.join(destino, nombre_archivo)
    with open(ruta_completa, 'wb+') as archivo_destino:
        for chunk in imagen.chunks():
            archivo_destino.write(chunk)

    evidencia = Evidencia.objects.create(
        titulo=f'COMP-{compromiso.pk}' if compromiso else form.cleaned_data['titulo'],
        responsable=nombre_de_usuario(request.user),
        subido_por=request.user,
        delegacion=delegacion,
        origen=Evidencia.ORIGEN_MOVIL,
        compromiso=compromiso,
        item_meta=None if compromiso else form.cleaned_data.get('item_meta'),
        imagen=f'evidencias/pendientes/{nombre_archivo}',
        estado=Evidencia.ESTADO_PENDIENTE,
    )
    if compromiso:
        Compromiso.objects.filter(pk=compromiso.pk).update(version=F('version') + 1)
    return JsonResponse({'ok': True, 'id': evidencia.pk, 'imagen_url': evidencia.imagen_url}, status=201)


@api_login_required
@api_permission_required('movil.validar_evidencias')
@require_POST
def api_validar_evidencia(request, evidencia_id):
    evidencia = aplicar_filtro_delegacion(
        request, Evidencia.objects.all(), 'delegacion',
    ).filter(pk=evidencia_id).first()
    if evidencia is None:
        return JsonResponse({'ok': False, 'error': 'not_found'}, status=404)

    if evidencia.compromiso_id and not evidencia.compromiso.revision_por_actividad:
        return JsonResponse({'ok': False, 'error': 'verificar_compromiso'}, status=403)

    nuevo = request.POST.get('estado')
    if nuevo not in dict(Evidencia.ESTADOS):
        return JsonResponse({'ok': False, 'error': 'invalid_state'}, status=400)
    observacion = (request.POST.get('observacion') or '').strip()
    if nuevo == Evidencia.ESTADO_CORRECCION and len(observacion) < 15:
        return JsonResponse({
            'ok': False,
            'error': 'observation_required',
            'message': 'Para corrección debes indicar al menos 15 caracteres.',
        }, status=400)

    evidencia.estado = nuevo
    evidencia.observacion = observacion
    evidencia.validado_por = request.user
    evidencia.validado_en = timezone.now()
    evidencia.save(update_fields=['estado', 'observacion', 'validado_por', 'validado_en'])
    return JsonResponse({'ok': True, 'id': evidencia.pk, 'estado': evidencia.estado})
