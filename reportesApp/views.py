import openpyxl
from urllib.parse import quote

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from ActividadesApp.models import Actividad
from agenda_colectiva.models import Compromiso
from atencionCiudadanaApp.models import AtencionCiudadana
from atencion_social.models import CasoSocial
from catalogosApp.models import SubAtencion, TipoAtencion
from configurarMetasApp.models import Periodo
from correspondenciaApp.models import Carta
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import Funcionario
from gestion_institucional.models import Delegacion
from loginApp.security import aplicar_filtro_delegacion, delegacion_filtro
from resumenAlcaldeApp.models import ResumenDelegacion
from rolCRUDApp.decorators import role_permission_required, user_has_role_permission
from rolCRUDApp.models import rol
from sgr_project.busqueda import filtro_codigo, filtro_pk, filtro_rut, filtro_texto
from sgr_project.exportar import sanear_celda
from usuariosCRUDApp.models import usuario
from vecinosApp.models import JuntaVecinal, Vecino

User = get_user_model()


def _enmascarar_rut(rut):
    if not rut:
        return ''
    limpio = ''.join(ch for ch in rut if ch.isalnum())
    if len(limpio) <= 2:
        return '****'
    return f'{limpio[:2]}{"*" * (len(limpio) - 3)}{limpio[-1]}'


def _enmascarar_telefono(telefono):
    if not telefono:
        return ''
    digitos = ''.join(ch for ch in telefono if ch.isdigit())
    if len(digitos) <= 4:
        return '****'
    return f'****{digitos[-3:]}'


@role_permission_required('reportes.view')
def reportes(request):
    delegacion = delegacion_filtro(request)
    delegaciones = Delegacion.objects.all()
    if delegacion is not None:
        delegaciones = delegaciones.filter(pk=delegacion.pk)

    vecinos = aplicar_filtro_delegacion(request, Vecino.objects.all(), 'territorio')
    vecinos_por_territorio = list(
        delegaciones.annotate(total_vecinos=Count('vecinos')).values(
            'nombre', 'color', 'total_vecinos'
        )
    )
    context = {
        'total_delegaciones': delegaciones.count(),
        'delegaciones_activas': delegaciones.filter(activo=True).count(),
        'total_usuarios': usuario.objects.count(),
        'total_roles': rol.objects.count(),
        'total_vecinos': vecinos.count(),
        'vecinos_activos': vecinos.filter(estado=True).count(),
        'total_tipos': TipoAtencion.objects.count(),
        'total_subatenciones': SubAtencion.objects.count(),
        'total_evidencias': aplicar_filtro_delegacion(request, Evidencia.objects.all(), 'delegacion').count(),
        'total_compromisos': aplicar_filtro_delegacion(request, Compromiso.objects.all(), 'territorio').count(),
        'total_casos': aplicar_filtro_delegacion(request, CasoSocial.objects.all(), 'delegacion').count(),
        'vecinos_por_territorio': vecinos_por_territorio,
        'periodos': Periodo.objects.prefetch_related('items').all(),
        'secciones_disponibles': SECCIONES,
        'secciones_elegidas': _secciones(request),
    }
    return render(request, 'reportesApp/reportes.html', context)


@role_permission_required('reportes.view')
def exportar_reporte_excel(request):
    wb = openpyxl.Workbook()

    # Hoja 1: Resumen por delegación (trimestre)
    ws = wb.active
    ws.title = 'Resumen Delegaciones'
    ws.append([
        'Delegación', 'Tipo de territorio', 'Atenciones diarias',
        'Actividades cumplidas', 'Cumplimiento diario (%)',
        'Avance meta (%)', 'Días restantes',
    ])
    for resumen in aplicar_filtro_delegacion(
        request, ResumenDelegacion.objects.all(), 'delegacion'
    ).select_related('delegacion').order_by('delegacion__nombre'):
        ws.append([
            sanear_celda(resumen.delegacion.nombre),
            sanear_celda(resumen.delegacion.tipo),
            resumen.atenciones_diarias,
            resumen.actividades_cumplidas,
            float(resumen.cumplimiento_diario),
            float(resumen.avance_meta),
            resumen.dias_restantes,
        ])

    # Hoja 2: Metas del trimestre
    ws2 = wb.create_sheet('Metas del Trimestre')
    ws2.append(['Período', 'Ítem', 'Meta', 'Ponderación (%)'])
    for periodo in Periodo.objects.prefetch_related('items').order_by('-creado_en'):
        for item in periodo.items.all():
            ws2.append([sanear_celda(periodo.nombre), sanear_celda(item.nombre), float(item.meta), float(item.ponderacion)])

    # Hoja 3: Vecinos por territorio
    ws3 = wb.create_sheet('Vecinos por Territorio')
    ws3.append(['Territorio', 'Vecino', 'RUT', 'Teléfono', 'Tipo de gestión', 'Estado'])
    for vecino in aplicar_filtro_delegacion(
        request, Vecino.objects.all(), 'territorio'
    ).select_related('territorio').order_by('territorio__nombre', 'nombre'):
        ws3.append([
            sanear_celda(vecino.territorio.nombre),
            sanear_celda(vecino.nombre),
            _enmascarar_rut(vecino.rut),
            _enmascarar_telefono(vecino.telefono),
            sanear_celda(vecino.tipo_gestion),
            'Activo' if vecino.estado else 'Inactivo',
        ])

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = (
        f'attachment; filename="reporte_sgr_{timezone.localdate().isoformat()}.xlsx"'
    )
    wb.save(response)
    return response


SECCIONES = {
    'resumen': 'Resumen por delegación',
    'metas': 'Metas del trimestre',
    'vecinos': 'Vecinos por territorio',
}


def _secciones(request):
    elegidas = request.GET.getlist('secciones') or list(SECCIONES)
    return [s for s in elegidas if s in SECCIONES]


@role_permission_required('reportes.view')
def buscar_global(request):
    """Búsqueda transversal (RF-032): nombre, RUT, código y texto libre."""
    consulta = request.GET.get('q', '').strip()
    grupos = []

    def agregar(titulo, items):
        items = list(items)
        if items:
            grupos.append((titulo, items))

    def url_lista(nombre):
        return f'{reverse(nombre)}?q={quote(consulta)}'

    if consulta:
        agregar('Delegaciones', [
            {
                'texto': f'{d.codigo} · {d.nombre}' if d.codigo else d.nombre,
                'url': url_lista('delegaciones_lista'),
            }
            for d in Delegacion.objects.filter(filtro_texto(
                consulta, 'codigo', 'nombre', 'comuna', 'encargado',
                'delegado__first_name', 'delegado__last_name',
            )).distinct()[:10]
        ])

        funcionarios = aplicar_filtro_delegacion(request, Funcionario.objects.all(), 'delegacion')
        agregar('Funcionarios', [
            {
                'texto': f'{f.nombre} — {f.cargo}',
                'url': reverse('ficha_personal_detalle', args=[f.pk]),
            }
            for f in funcionarios.filter(
                filtro_texto(
                    consulta, 'nombre', 'cargo', 'cuenta__username',
                    'cuenta__first_name', 'cuenta__last_name',
                    'cuenta__security_profile__codigo_funcionario',
                ) | filtro_rut(consulta, 'cuenta__security_profile__rut_hash')
            ).distinct()[:10]
        ])

        casos = aplicar_filtro_delegacion(request, CasoSocial.objects.all(), 'delegacion')
        agregar('Casos sociales', [
            {'texto': c.nombre_vecino, 'url': url_lista('lista_casos')}
            for c in casos.filter(
                filtro_texto(consulta, 'nombre_vecino') | filtro_rut(consulta, 'rut_vecino_hash')
            ).distinct()[:10]
        ])

        compromisos = aplicar_filtro_delegacion(request, Compromiso.objects.all(), 'territorio')
        agregar('Compromisos', [
            {'texto': f'COMP-{c.pk} {c.vecino}', 'url': url_lista('tubo_tablero')}
            for c in compromisos.filter(
                filtro_texto(consulta, 'vecino', 'descripcion', 'codigo_verificacion_foto')
                | filtro_pk(consulta)
            ).distinct()[:10]
        ])

        vecinos = aplicar_filtro_delegacion(request, Vecino.objects.all(), 'territorio')
        agregar('Vecinos', [
            {'texto': v.nombre, 'url': url_lista('vecinos_lista')}
            for v in vecinos.filter(
                filtro_texto(consulta, 'nombre', 'junta_vecinal__nombre')
                | filtro_rut(consulta, 'rut_hash')
            ).distinct()[:10]
        ])

        evidencias = aplicar_filtro_delegacion(request, Evidencia.objects.all(), 'delegacion')
        agregar('Evidencias', [
            {
                'texto': f'{e.codigo} · {e.titulo}' if e.codigo else e.titulo,
                'url': url_lista('dashboard_evidencias'),
            }
            for e in evidencias.filter(
                filtro_texto(consulta, 'titulo', 'observacion', 'responsable')
                | filtro_codigo(consulta, 'codigo')
            ).distinct()[:10]
        ])

        if user_has_role_permission(request.user, 'actividades.view'):
            actividades = aplicar_filtro_delegacion(
                request, Actividad.objects.all(), 'funcionario__delegacion',
            )
            agregar('Actividades', [
                {
                    'texto': (
                        f'{a.codigo_evidencia} · {a.descripcion[:70]}'
                        if a.codigo_evidencia else a.descripcion[:70]
                    ),
                    'url': url_lista('actividades_app_lista'),
                }
                for a in actividades.filter(
                    filtro_texto(
                        consulta, 'codigo_evidencia', 'descripcion', 'contacto',
                        'funcionario__nombre',
                    ) | filtro_codigo(consulta, 'codigo_evidencia')
                ).distinct()[:10]
            ])

        if user_has_role_permission(request.user, 'cartas.view'):
            cartas = aplicar_filtro_delegacion(request, Carta.objects.all(), 'territorio')
            agregar('Cartas', [
                {'texto': f'{c.codigo} · {c.remitente}', 'url': url_lista('lista_cartas')}
                for c in cartas.filter(
                    filtro_texto(consulta, 'codigo', 'remitente', 'asunto', 'dirigida_a')
                    | filtro_codigo(consulta, 'codigo')
                    | filtro_pk(consulta)
                ).distinct()[:10]
            ])

        if user_has_role_permission(request.user, 'usuarios.view'):
            cuentas = aplicar_filtro_delegacion(
                request,
                User.objects.filter(is_superuser=False),
                'security_profile__delegacion',
            )
            agregar('Usuarios', [
                {
                    'texto': f'{u.get_full_name() or u.username} ({u.username})',
                    'url': url_lista('usuarios_lista'),
                }
                for u in cuentas.filter(
                    filtro_texto(
                        consulta, 'username', 'email', 'first_name', 'last_name',
                        'security_profile__codigo_funcionario',
                    ) | filtro_rut(consulta, 'security_profile__rut_hash')
                ).distinct()[:10]
            ])

        if user_has_role_permission(request.user, 'juntas.view'):
            juntas = aplicar_filtro_delegacion(request, JuntaVecinal.objects.all(), 'territorio')
            agregar('Juntas vecinales', [
                {'texto': j.nombre, 'url': url_lista('juntas_lista')}
                for j in juntas.filter(filtro_texto(
                    consulta, 'nombre', 'numero_personalidad_juridica',
                    'numero_registro_directorio', 'presidente',
                    'presidente_vecino__nombre', 'secretario__nombre', 'tesorero__nombre',
                )).distinct()[:10]
            ])

        if user_has_role_permission(request.user, 'atenciones.view'):
            atenciones = aplicar_filtro_delegacion(
                request, AtencionCiudadana.objects.all(), 'delegacion',
            )
            agregar('Atenciones ciudadanas', [
                {'texto': f'{a.solicitante} — {a.descripcion[:60]}', 'url': url_lista('lista_atenciones')}
                for a in atenciones.filter(
                    filtro_texto(consulta, 'solicitante', 'descripcion')
                ).distinct()[:10]
            ])

    return render(request, 'reportesApp/buscar_global.html', {
        'q': consulta,
        'grupos': grupos,
        'total': sum(len(items) for _, items in grupos),
    })


@role_permission_required('reportes.view')
def exportar_reporte_pdf(request):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    def tabla(datos):
        t = Table(datos, repeatRows=1)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#b80003')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('GRID', (0, 0), (-1, -1), 0.25, colors.grey),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
        ]))
        return t

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = (
        f'attachment; filename="informe_sgr_{timezone.localdate().isoformat()}.pdf"'
    )
    doc = SimpleDocTemplate(response, pagesize=letter, title='Informe SGR La Serena')
    estilos = getSampleStyleSheet()
    elementos = [
        Paragraph('Informe SGR La Serena', estilos['Title']),
        Paragraph(f'Generado el {timezone.localdate().isoformat()}', estilos['Normal']),
        Spacer(1, 12),
    ]
    secciones = _secciones(request)

    if 'resumen' in secciones:
        elementos.append(Paragraph('Resumen por delegación', estilos['Heading2']))
        datos = [['Delegación', 'Tipo', 'Atenciones', 'Cumpl. diario %', 'Avance meta %']]
        for resumen in aplicar_filtro_delegacion(
            request, ResumenDelegacion.objects.all(), 'delegacion'
        ).select_related('delegacion').order_by('delegacion__nombre'):
            datos.append([
                sanear_celda(resumen.delegacion.nombre), sanear_celda(resumen.delegacion.tipo),
                str(resumen.atenciones_diarias), str(resumen.cumplimiento_diario), str(resumen.avance_meta),
            ])
        elementos.append(tabla(datos))
        elementos.append(Spacer(1, 12))

    if 'metas' in secciones:
        elementos.append(Paragraph('Metas del trimestre', estilos['Heading2']))
        datos = [['Período', 'Ítem', 'Meta', 'Ponderación %']]
        for periodo in Periodo.objects.prefetch_related('items').order_by('-creado_en'):
            for item in periodo.items.all():
                datos.append([sanear_celda(periodo.nombre), sanear_celda(item.nombre), str(item.meta), str(item.ponderacion)])
        elementos.append(tabla(datos))
        elementos.append(Spacer(1, 12))

    if 'vecinos' in secciones:
        elementos.append(Paragraph('Vecinos por territorio', estilos['Heading2']))
        datos = [['Territorio', 'Vecino', 'RUT', 'Teléfono']]
        for vecino in aplicar_filtro_delegacion(
            request, Vecino.objects.all(), 'territorio'
        ).select_related('territorio').order_by('territorio__nombre', 'nombre')[:500]:
            datos.append([
                sanear_celda(vecino.territorio.nombre), sanear_celda(vecino.nombre),
                _enmascarar_rut(vecino.rut), _enmascarar_telefono(vecino.telefono),
            ])
        elementos.append(tabla(datos))

    doc.build(elementos)
    return response
