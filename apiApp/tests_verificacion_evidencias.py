from datetime import timedelta
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase
from django.utils import timezone

from ActividadesApp.models import Actividad, EvidenciaActividad
from agenda_colectiva.models import Compromiso
from configurarMetasApp.models import Periodo
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import Funcionario, ItemDesempeno
from gestion_institucional.models import Delegacion
from gestorPeriodosApp.models import InstanciaProgramacion, ProgramacionPeriodo
from rolCRUDApp.models import UserRole, permiso, rol

from .permisos_verificacion import CONSULTAR, VERIFICAR, VERIFICAR_GLOBAL, VISION_GLOBAL


class BandejaEvidenciasMovilTests(TestCase):
    base = '/api/verificacion-evidencias/'

    def setUp(self):
        self.hoy = timezone.localdate()
        centro = Delegacion.objects.create(nombre='Centro')
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.usuario = get_user_model().objects.create_user(username='verificador')
        perfil = self.usuario.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = centro
        perfil.save()
        self.rol = rol.objects.create(nombre='Verificador móvil')
        UserRole.objects.create(user=self.usuario, rol=self.rol)
        self.client.force_login(self.usuario)
        periodo = Periodo.objects.create(nombre='Vigente', fecha_inicio=self.hoy, fecha_fin=self.hoy)
        instancia = InstanciaProgramacion.objects.create(periodo=periodo, numero=1)
        self.programacion = ProgramacionPeriodo.objects.create(
            periodo=periodo, instancia=instancia, delegacion=centro, estado=ProgramacionPeriodo.ESTADO_ACTIVO,
            inicio_real=self.hoy, fecha_inicio=self.hoy, fecha_fin=self.hoy,
        )
        ProgramacionPeriodo.objects.create(
            periodo=periodo, instancia=instancia, delegacion=self.norte, estado=ProgramacionPeriodo.ESTADO_ACTIVO,
            inicio_real=self.hoy, fecha_inicio=self.hoy, fecha_fin=self.hoy,
        )
        ayer = self.hoy - timedelta(days=1)
        Periodo.objects.create(nombre='Cerrado', fecha_inicio=ayer, fecha_fin=ayer, estado=Periodo.ESTADO_CERRADO)
        funcionario = Funcionario.objects.create(nombre='Persona de prueba', delegacion=centro, cuenta=self.usuario)
        self.item = ItemDesempeno.objects.create(
            nombre='Gestiones', funcionario=funcionario, programacion=self.programacion,
            avance=0, meta=10,
        )
        self.actual = Actividad.objects.create(
            delegacion=centro, funcionario=funcionario, cuenta=self.usuario, fecha=self.hoy,
            descripcion='Actividad de prueba', item=self.item, cantidad=2,
        )
        self.historica = Actividad.objects.create(
            delegacion=centro, funcionario=funcionario, cuenta=self.usuario, fecha=ayer,
        )
        self.ajena = Actividad.objects.create(
            delegacion=self.norte,
            funcionario=Funcionario.objects.create(nombre='Persona Norte', delegacion=self.norte),
            cuenta=self.usuario, fecha=self.hoy,
        )
        self.compromiso = Compromiso.objects.create(
            territorio=centro, programacion=self.programacion, estado=Compromiso.ESTADO_REALIZADO,
            vecino='Persona de prueba', descripcion='Compromiso de prueba', fecha_compromiso=self.hoy,
        )

    def otorgar(self, *codigos):
        self.rol.permisos.add(*permiso.objects.filter(codigo__in=codigos))

    def decidir(self, tipo, registro, decision='rechazar', sufijo='', version=None):
        ruta = f'{self.base}{tipo}/{registro.pk}/'
        if version is None:
            version = self.client.get(ruta + sufijo).json()['registro']['version']
        return self.client.post(ruta + 'decision/' + sufijo, {
            'decision': decision, 'version': version, 'comentario': 'Motivo de revisión de prueba',
        }, content_type='application/json')

    def test_permiso_de_consulta_y_verificacion_global_son_independientes(self):
        self.assertEqual(self.client.get(self.base).status_code, 403)
        self.otorgar(CONSULTAR, VERIFICAR)
        ruta = f'{self.base}actividades/{self.ajena.pk}/'
        self.assertEqual(self.client.get(ruta).status_code, 404)
        self.assertEqual(self.client.get(ruta + '?alcance=global').status_code, 403)
        self.otorgar(VISION_GLOBAL)
        self.assertEqual(self.client.get(ruta + '?alcance=global').json()['registro']['decisiones'], [])
        self.assertEqual(self.decidir('actividades', self.ajena, sufijo='?alcance=global').status_code, 403)
        self.otorgar(VERIFICAR_GLOBAL)
        self.assertEqual(self.decidir('actividades', self.ajena, sufijo='?alcance=global').status_code, 200)

    def test_busca_compromisos_por_responsable_e_item_dentro_del_alcance(self):
        self.otorgar(CONSULTAR)
        self.usuario.first_name = 'Gabriela'
        self.usuario.last_name = 'Mistral'
        self.usuario.save(update_fields=['first_name', 'last_name'])
        self.compromiso.responsable = self.usuario
        self.compromiso.item = self.item
        self.compromiso.save(update_fields=['responsable', 'item'])
        base = {
            'estado': Compromiso.ESTADO_REALIZADO, 'vecino': 'Registro de prueba',
            'fecha_compromiso': self.hoy,
        }
        Compromiso.objects.create(
            **base, territorio=self.norte, responsable=self.usuario, item=self.item,
        )
        sin_asignacion = Compromiso.objects.create(**base, territorio=self.compromiso.territorio)
        for busqueda in ('IELA MIS', 'mIsTrAl', 'stion', f'COMP-{self.compromiso.pk}'):
            with self.subTest(q=busqueda):
                respuesta = self.client.get(self.base, {'tipo': 'compromisos', 'q': busqueda})
                self.assertEqual(respuesta.status_code, 200)
                datos = respuesta.json()
                self.assertEqual([fila['id'] for fila in datos['resultados']], [self.compromiso.pk])
                self.assertEqual(datos['totales']['pendiente'], 1)
                self.assertEqual(datos['paginacion']['total'], 1)
        datos = self.client.get(self.base, {'tipo': 'compromisos', 'q': 'Registro de pru'}).json()
        self.assertEqual([fila['id'] for fila in datos['resultados']], [sin_asignacion.pk])

        self.usuario.first_name = self.usuario.last_name = ''
        self.usuario.save(update_fields=['first_name', 'last_name'])
        datos = self.client.get(self.base, {'tipo': 'compromisos', 'q': 'IFICADOR'}).json()
        self.assertEqual([fila['id'] for fila in datos['resultados']], [self.compromiso.pk])

    def test_actividad_historica_es_visible_y_de_solo_lectura(self):
        self.otorgar(CONSULTAR, VERIFICAR, 'actividades.verify_closed_period')
        ruta = f'{self.base}actividades/{self.historica.pk}/'
        self.assertEqual(self.client.get(ruta).json()['registro']['decisiones'], [])
        self.assertEqual(self.decidir('actividades', self.historica).json()['error'], 'period_not_active')

    def test_aprobar_y_rechazar_actualiza_avance_y_detecta_version_obsoleta(self):
        self.otorgar(CONSULTAR, VERIFICAR)
        self.assertEqual(self.decidir('actividades', self.actual, 'aprobar').json()['error'], 'evidence_required')
        EvidenciaActividad.objects.create(actividad=self.actual, archivo='evidencias/prueba.pdf', subido_por=self.usuario)
        detalle = self.client.get(f'{self.base}actividades/{self.actual.pk}/').json()['registro']
        self.assertEqual(self.decidir('actividades', self.actual, 'aprobar', version=detalle['version']).status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual(self.item.avance, 2)
        self.assertEqual(self.decidir('actividades', self.actual, version=detalle['version']).status_code, 409)
        self.assertEqual(self.decidir('actividades', self.actual).status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual(self.item.avance, 0)

    def test_compromiso_requiere_item_y_protege_adjuntos(self):
        self.otorgar(CONSULTAR, VERIFICAR)
        self.assertEqual(self.decidir('compromisos', self.compromiso, 'aprobar').json()['error'], 'item_required')
        with TemporaryDirectory() as directorio, self.settings(MEDIA_ROOT=directorio):
            nombre = default_storage.save('evidencias/prueba.pdf', ContentFile(b'prueba'))
            Evidencia.objects.create(compromiso=self.compromiso, imagen=nombre, titulo='Prueba',
                                     delegacion=self.compromiso.territorio, subido_por=self.usuario)
            detalle = self.client.get(f'{self.base}compromisos/{self.compromiso.pk}/').json()['registro']
            ruta = detalle['evidencias'][0]['url']
            respuesta = self.client.get(ruta)
            self.assertEqual(b''.join(respuesta.streaming_content), b'prueba')
            self.rol.permisos.remove(permiso.objects.get(codigo=CONSULTAR))
            self.assertEqual(self.client.get(ruta).status_code, 403)

    def test_compromiso_suma_y_revierte_una_unidad_y_conserva_auditoria(self):
        self.otorgar(CONSULTAR, VERIFICAR)
        self.compromiso.item = self.item
        self.compromiso.responsable = self.usuario
        self.compromiso.save()
        Evidencia.objects.create(
            compromiso=self.compromiso, imagen='evidencias/compromiso.pdf', titulo='Evidencia',
            delegacion=self.compromiso.territorio, subido_por=self.usuario,
        )
        self.assertEqual(self.decidir('compromisos', self.compromiso, 'aprobar').status_code, 200)
        self.assertEqual(self.decidir('compromisos', self.compromiso, 'aprobar').status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual(self.item.avance, 1)
        self.assertEqual(self.decidir('compromisos', self.compromiso, 'solicitar_correccion').status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual(self.item.avance, 0)
        self.compromiso.refresh_from_db()
        self.assertEqual(self.compromiso.revision, Compromiso.REVISION_CORRECCION)
        self.assertEqual(self.compromiso.verificador_id, self.usuario.pk)
