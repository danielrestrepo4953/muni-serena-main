from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from ActividadesApp.models import Actividad, EvidenciaActividad
from agenda_colectiva.models import Compromiso
from configurarMetasApp.models import Periodo
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import Funcionario, ItemDesempeno, SemaforoAjuste
from gestion_institucional.models import Delegacion
from gestorPeriodosApp.models import InstanciaProgramacion, ProgramacionPeriodo
from rolCRUDApp.models import UserRole, permiso, rol

from .permisos_desempeno import CONSULTAR


class MiTableroMovilTests(TestCase):
    base = '/api/desempeno/mi-tablero/'

    def setUp(self):
        self.usuario = get_user_model().objects.create_user(username='tablero')
        self.otro = get_user_model().objects.create_user(username='otra_cuenta')
        perfil = self.usuario.security_profile
        perfil.correo_verificado = True
        self.centro = Delegacion.objects.create(nombre='Centro')
        self.norte = Delegacion.objects.create(nombre='Norte')
        perfil.delegacion = self.centro
        perfil.save()
        self.rol = rol.objects.create(nombre='Usuario de tablero')
        UserRole.objects.create(user=self.usuario, rol=self.rol)
        self.client.force_login(self.usuario)
        self.hoy = timezone.localdate()

    def otorgar(self, *codigos):
        self.rol.permisos.add(*permiso.objects.filter(codigo__in=codigos))

    def programaciones(self):
        inicio = self.hoy - timedelta(days=2)
        termino = self.hoy + timedelta(days=5)
        periodo = Periodo.objects.create(nombre='Medición', fecha_inicio=inicio, fecha_fin=termino)
        actual = InstanciaProgramacion.objects.create(periodo=periodo, numero=2)
        anterior = InstanciaProgramacion.objects.create(periodo=periodo, numero=1)
        anterior = ProgramacionPeriodo.objects.create(
            periodo=periodo, instancia=anterior, delegacion=self.centro,
            estado=ProgramacionPeriodo.ESTADO_CERRADO, fecha_inicio=inicio - timedelta(days=5),
            inicio_real=inicio - timedelta(days=5), fecha_fin=inicio - timedelta(days=1),
            cierre_real=inicio - timedelta(days=1),
        )
        actual = ProgramacionPeriodo.objects.create(
            periodo=periodo, instancia=actual, delegacion=self.centro,
            estado=ProgramacionPeriodo.ESTADO_ACTIVO, fecha_inicio=inicio, inicio_real=inicio, fecha_fin=termino,
        )
        return actual, anterior

    def test_permiso_independiente_y_estados_del_resumen(self):
        for sufijo in ('', 'compromisos/', 'evidencias/'):
            self.assertEqual(self.client.get(self.base + sufijo).status_code, 403)
        self.otorgar(CONSULTAR)
        self.assertIn(CONSULTAR, self.client.get('/api/me/').json()['mobile_permissions'])
        self.assertEqual(self.client.get(self.base).json()['estado'], 'sin_funcionario')
        funcionario = Funcionario.objects.create(nombre='Cuenta de prueba', delegacion=self.centro, cuenta=self.usuario)
        self.assertEqual(self.client.get(self.base).json()['estado'], 'sin_periodo_vigente')
        self.assertEqual(self.client.get(self.base + 'evidencias/').json()['resultados'], [])
        actual, _ = self.programaciones()
        self.assertEqual(self.client.get(self.base).json()['estado'], 'sin_items')
        self.assertIsNone(self.client.get(self.base).json()['desempeno']['cumplimiento_pct'])
        ItemDesempeno.objects.create(nombre='Gestiones', funcionario=funcionario, programacion=actual, meta=4)
        datos = self.client.get(self.base).json()
        self.assertEqual(datos['estado'], 'disponible')
        self.assertEqual(datos['desempeno']['cumplimiento_pct'], 0)
        self.assertEqual(datos['periodo']['programacion_id'], actual.pk)

    def test_web_y_android_comparten_ficha_y_registros_del_periodo(self):
        self.otorgar(CONSULTAR, 'desempeno.view', 'acceso.vision_global')
        actual, anterior = self.programaciones()
        funcionario = Funcionario.objects.create(nombre='Cuenta de prueba', delegacion=self.centro, cuenta=self.usuario)
        Funcionario.objects.create(nombre='Ficha secundaria', delegacion=self.norte, cuenta=self.usuario)
        item = ItemDesempeno.objects.create(
            nombre='Gestiones', funcionario=funcionario, programacion=actual, meta=4, avance=2,
        )
        SemaforoAjuste.objects.create(funcionario=funcionario, periodo=actual.periodo, licencias=1)
        sesion = self.client.session
        sesion['delegacion_activa_id'] = self.norte.pk
        sesion.save()
        base = {'territorio': self.centro, 'vecino': 'Persona de prueba', 'fecha_compromiso': self.hoy}
        propio = Compromiso.objects.create(**base, programacion=actual, responsable=self.usuario)
        viejo = Compromiso.objects.create(**base, programacion=anterior, responsable=self.usuario)
        ajeno = Compromiso.objects.create(**base, programacion=actual, responsable=self.otro)
        for compromiso in (ajeno, viejo, None):
            Evidencia.objects.create(
                titulo='Respaldo directo', responsable='Persona de prueba', subido_por=self.usuario,
                delegacion=self.centro, compromiso=compromiso, imagen='archivo.pdf',
            )
        actividad = Actividad.objects.create(
            cuenta=self.otro, delegacion=self.centro, funcionario=funcionario, fecha=self.hoy, item=item,
        )
        adjunto = EvidenciaActividad.objects.create(
            actividad=actividad, subido_por=self.usuario, archivo='evidencias/respaldo.pdf',
        )
        EvidenciaActividad.objects.create(actividad=actividad, subido_por=self.otro, archivo='ajeno.pdf')
        web = self.client.get(reverse('mi_tablero'))
        self.assertEqual(web.status_code, 200)
        movil = self.client.get(self.base).json()
        self.assertEqual(movil['funcionario']['id'], funcionario.pk)
        self.assertEqual(movil['desempeno']['ausencias'], 1)
        self.assertEqual(
            movil['desempeno']['dias_totales_ajustados'], movil['desempeno']['dias_totales_calendario'] - 1,
        )
        self.assertEqual(movil['desempeno']['semaforo']['etiqueta'], web.context['desempeno']['color_label'])
        self.assertEqual(movil['desempeno']['cumplimiento_pct'], web.context['desempeno']['cumplimiento'])
        self.assertEqual([c.pk for c in web.context['compromisos']], [propio.pk])
        datos = self.client.get(self.base + 'compromisos/').json()
        self.assertEqual([c['id'] for c in datos['resultados']], [propio.pk])
        datos = self.client.get(self.base + 'evidencias/').json()
        self.assertEqual([e['titulo'] for e in datos['resultados']], [e['titulo'] for e in web.context['evidencias']])
        self.assertEqual(
            {(e['origen_registro'], e['registro_id']) for e in datos['resultados']},
            {('compromiso', ajeno.pk), ('actividad', actividad.pk)},
        )
        self.assertEqual(datos['resultados'][0]['titulo'], 'respaldo.pdf')
        self.assertEqual(self.client.get(
            f'/api/actividades/{actividad.pk}/evidencias/{adjunto.pk}/archivo/',
        ).status_code, 403)

    def test_evidencias_pagina_adjuntos_y_evidencias_en_una_lista(self):
        self.otorgar(CONSULTAR)
        actual, anterior = self.programaciones()
        funcionario = Funcionario.objects.create(nombre='Cuenta de prueba', delegacion=self.centro, cuenta=self.usuario)
        actividad = Actividad.objects.create(
            cuenta=self.usuario, funcionario=funcionario, fecha=self.hoy, delegacion=self.centro,
        )
        EvidenciaActividad.objects.bulk_create([
            EvidenciaActividad(actividad=actividad, subido_por=self.usuario, archivo=f'archivo-{i}.pdf')
            for i in range(20)
        ])
        trasladado = Compromiso.objects.create(
            territorio=self.centro, programacion=anterior, vecino='Persona de prueba', fecha_compromiso=self.hoy,
        )
        evidencia = Evidencia.objects.create(
            titulo='Respaldo trasladado', responsable='Persona de prueba', subido_por=self.usuario,
            compromiso=trasladado, imagen='archivo.pdf',
        )
        url = self.base + 'evidencias/'
        self.assertEqual(len(self.client.get(url).json()['resultados']), 20)
        trasladado.programacion = actual
        trasladado.save(update_fields=['programacion'])
        primera = self.client.get(url).json()
        segunda = self.client.get(url, {'pagina': 2}).json()
        self.assertEqual(primera['paginacion']['siguiente'], 2)
        self.assertEqual(len(primera['resultados']), 20)
        self.assertEqual(len(segunda['resultados']), 1)
        del_compromiso = [e['id'] for e in primera['resultados'] + segunda['resultados']
                          if e['origen_registro'] == 'compromiso']
        self.assertEqual(del_compromiso, [evidencia.pk])
