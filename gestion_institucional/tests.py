from io import StringIO
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from catalogosApp.models import SubAtencion, TipoAtencion
from rolCRUDApp.models import UserRole, rol
from usuariosCRUDApp.models import usuario
from vecinosApp.models import Vecino
from .forms import DelegacionForm
from .inicio import perfil_de
from .models import Delegacion

User = get_user_model()


class PoblarDatosDemoTests(TestCase):
    def setUp(self):
        Delegacion.objects.create(
            nombre='Delegación Demo Test', encargado='Ana Rojas', direccion='Calle 1',
        )
        rol.objects.create(nombre='Cargo demo test', descripcion='Para test')

    def _conteos(self):
        return (
            usuario.objects.count(),
            Vecino.objects.count(),
            TipoAtencion.objects.count(),
            SubAtencion.objects.count(),
        )

    def test_crea_datos_de_relleno(self):
        call_command('poblar_datos_demo', stdout=StringIO())
        perfiles, vecinos, tipos, subatenciones = self._conteos()
        self.assertGreater(perfiles, 0)
        self.assertGreater(vecinos, 0)
        self.assertGreater(tipos, 0)
        self.assertGreater(subatenciones, 0)

    def test_es_idempotente(self):
        call_command('poblar_datos_demo', stdout=StringIO())
        primera = self._conteos()
        call_command('poblar_datos_demo', stdout=StringIO())
        self.assertEqual(primera, self._conteos())


class DelegacionFormDelegadoTests(TestCase):
    """Punto 41: el delegado a cargo se elige desde las cuentas con rol Delegado."""

    def setUp(self):
        self.cargo_delegado = rol.objects.create(nombre='Delegado', funcion_institucional='delegado', descripcion='Delegado territorial')
        self.cargo_otro = rol.objects.create(nombre='Funcionario administrativo', descripcion='Otro rol')
        self.delegado = User.objects.create_user(
            username='delegado_uno', email='delegado_uno@example.org',
            first_name='Dele', last_name='Uno', password='Municipal@2026Segura',
        )
        UserRole.objects.create(user=self.delegado, rol=self.cargo_delegado)
        self.otro = User.objects.create_user(
            username='otro_uno', email='otro_uno@example.org', password='Municipal@2026Segura',
        )
        UserRole.objects.create(user=self.otro, rol=self.cargo_otro)

    def _datos(self, **extra):
        datos = {
            'nombre': 'Delegación Nueva',
            'comuna': 'La Serena',
            'direccion': 'Calle Nueva 1',
            'tipo': Delegacion.TIPO_URBANA,
            'color': '#c62828',
        }
        datos.update(extra)
        return datos

    def test_lista_cuentas_disponibles_para_nombramiento(self):
        opciones = list(DelegacionForm().fields['delegado'].queryset)
        self.assertIn(self.delegado, opciones)
        self.assertIn(self.otro, opciones)

    def test_nombrar_cuenta_con_otro_rol_exige_confirmacion(self):
        admin = User.objects.create_superuser('admin-nombramiento', 'admin-nombramiento@example.org')
        datos = self._datos(delegado=self.otro.pk)
        form = DelegacionForm(data=datos, actor=admin)
        self.assertFalse(form.is_valid())
        self.assertIn('Confirma el cambio', str(form.errors))
        form = DelegacionForm(data={**datos, 'confirmar_delegado': self.otro.pk}, actor=admin)
        self.assertTrue(form.is_valid(), form.errors)
        delegacion = form.save()
        self.assertEqual(delegacion.delegado, self.otro)
        self.assertEqual(list(self.otro.asignaciones_roles.values_list('rol_id', flat=True)), [self.cargo_delegado.pk])
        self.assertNotIn(self.otro, DelegacionForm(actor=admin).fields['delegado'].queryset)
        self.assertIn(self.otro, DelegacionForm(instance=delegacion, actor=admin).fields['delegado'].queryset)

    def test_guarda_la_cuenta_y_sincroniza_el_nombre_del_encargado(self):
        form = DelegacionForm(data=self._datos(delegado=self.delegado.pk))
        self.assertTrue(form.is_valid(), form.errors)
        delegacion = form.save()

        self.assertEqual(delegacion.delegado, self.delegado)
        self.assertEqual(delegacion.encargado, 'Dele Uno')
        self.assertEqual(delegacion.nombre_delegado, 'Dele Uno')

    def test_delegado_unico_y_descenso_a_funcionario(self):
        funcionario = rol.objects.create(nombre='Funcionario', funcion_institucional='salida_delegado', descripcion='Funcionario territorial')
        form = DelegacionForm(data=self._datos(delegado=self.delegado.pk))
        self.assertTrue(form.is_valid(), form.errors)
        delegacion = form.save()
        self.delegado.security_profile.refresh_from_db()
        self.assertEqual(self.delegado.security_profile.delegacion, delegacion)
        duplicado = DelegacionForm(data=self._datos(nombre='Otra delegación', delegado=self.delegado.pk))
        self.assertFalse(duplicado.is_valid())
        self.assertIn('delegado', duplicado.errors)

        retiro = DelegacionForm(instance=delegacion, data=self._datos())
        self.assertTrue(retiro.is_valid(), retiro.errors)
        retiro.save()
        delegacion.refresh_from_db()
        self.assertIsNone(delegacion.delegado)
        self.assertEqual(list(self.delegado.asignaciones_roles.values_list('rol_id', flat=True)), [funcionario.pk])

    def test_reconciliacion_conserva_titular_y_reporta_casos_ambiguos(self):
        funcionario = rol.objects.create(nombre='Funcionario', funcion_institucional='salida_delegado', descripcion='Funcionario territorial')
        oficial = Delegacion.objects.create(
            nombre='Con titular', direccion='Calle Norte 1', delegado=self.delegado,
        )
        ambigua = Delegacion.objects.create(nombre='Sin titular', direccion='Calle Sur 2')
        self.delegado.security_profile.delegacion = oficial
        self.delegado.security_profile.save(update_fields=['delegacion'])

        def duplicado(username, delegacion):
            cuenta = User.objects.create_user(username)
            cuenta.security_profile.delegacion = delegacion
            cuenta.security_profile.save(update_fields=['delegacion'])
            UserRole.objects.create(user=cuenta, rol=self.cargo_delegado)
            return cuenta

        extra = duplicado('extra-oficial', oficial)
        ambiguos = [duplicado('ambiguo-uno', ambigua), duplicado('ambiguo-dos', ambigua)]
        salida = StringIO()
        call_command('reconciliar_delegados', '--apply', stdout=salida)
        self.assertIn(f'Revisión manual: delegación {ambigua.pk}', salida.getvalue())
        self.assertTrue(extra.asignaciones_roles.filter(rol=funcionario).exists())
        for cuenta in (self.delegado, *ambiguos):
            self.assertTrue(cuenta.asignaciones_roles.filter(rol=self.cargo_delegado).exists())
        self.assertFalse(Delegacion.objects.filter(pk=ambigua.pk, delegado__isnull=False).exists())

    def test_el_encargado_de_texto_ya_no_se_envia_desde_el_formulario(self):
        self.assertNotIn('encargado', DelegacionForm().fields)


class InicioPorRolTests(TestCase):
    """El Inicio muestra un panel por rol, con saludo y tareas por completar."""

    def setUp(self):
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Inicio', encargado='Ana Inicio', direccion='Calle Inicio 1',
        )

    def _usuario(self, nombre_rol, username):
        user = User.objects.create_user(
            username=username, email=f'{username}@example.org',
            password='Municipal@2026Segura', first_name='Prueba',
        )
        perfil = user.security_profile
        perfil.correo_verificado = True
        perfil.delegacion = self.delegacion
        perfil.save(update_fields=['correo_verificado', 'delegacion'])
        cargo = rol.objects.create(nombre=nombre_rol, descripcion='test inicio')
        UserRole.objects.create(user=user, rol=cargo)
        return user

    def test_cada_rol_renderiza_su_panel(self):
        casos = [
            ('Administrador', 'administrador'),
            ('Coordinador', 'direccion'),
            ('Delegado', 'delegado'),
            ('Funcionario', 'funcionario'),
            ('Verificador', 'verificador'),
        ]
        for nombre_rol, esperado in casos:
            with self.subTest(rol=nombre_rol):
                user = self._usuario(nombre_rol, f'usr_{nombre_rol.lower()}')
                self.assertEqual(perfil_de(user), esperado)
                self.client.force_login(user)
                respuesta = self.client.get('/')
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, 'Tareas por completar')
                self.assertContains(respuesta, 'Prueba')

    def test_alcalde_y_coordinador_comparten_panel(self):
        self.assertEqual(perfil_de(self._usuario('Alcalde', 'usr_alcalde_x')), 'direccion')
        self.assertEqual(perfil_de(self._usuario('Coordinador', 'usr_coord_x')), 'direccion')

    def test_superusuario_usa_panel_administrador(self):
        user = User.objects.create_superuser(
            username='inicio_super', email='inicio_super@example.org', password='Municipal@2026Segura',
        )
        user.security_profile.correo_verificado = True
        user.security_profile.save(update_fields=['correo_verificado'])
        self.assertEqual(perfil_de(user), 'administrador')


class ClimaTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_descripcion_por_codigo(self):
        from sgr_project.clima import descripcion_clima

        self.assertEqual(descripcion_clima(0), ('Despejado', 'bi-sun'))
        self.assertEqual(descripcion_clima(61)[0], 'Lluvia leve')
        self.assertEqual(descripcion_clima(999)[0], 'Sin información')

    @patch('sgr_project.clima.urlopen', side_effect=OSError('sin red'))
    def test_sin_conexion_devuelve_none(self, _urlopen):
        from sgr_project.clima import obtener_clima

        self.assertIsNone(obtener_clima(-29.9027, -71.2519))


class DelegacionSatelitalTests(TestCase):
    def test_imagen_usa_las_coordenadas_de_la_delegacion(self):
        delegacion = Delegacion(
            nombre='Avenida del Mar', comuna='La Serena',
            direccion='Avenida del Mar 2500',
            latitud='-29.928200', longitud='-71.293700',
        )

        self.assertIn('server.arcgisonline.com', delegacion.imagen_satelital_url)
        self.assertIn('World_Imagery', delegacion.imagen_satelital_url)
        self.assertIn('size=1200,600', delegacion.imagen_satelital_url)
        self.assertIn('size=480,240', delegacion.miniatura_satelital_url)
        self.assertIn('size=1920,1080', delegacion.fondo_satelital_url)

        consulta = parse_qs(urlparse(delegacion.imagen_satelital_url).query)
        lon_min, lat_min, lon_max, lat_max = map(float, consulta['bbox'][0].split(','))
        self.assertAlmostEqual((lon_min + lon_max) / 2, -71.2937, places=3)
        self.assertAlmostEqual((lat_min + lat_max) / 2, -29.9282, places=3)

    def test_imagen_usa_la_comuna_si_falta_la_coordenada(self):
        delegacion = Delegacion(
            nombre='Sin coordenadas', comuna='Coquimbo', direccion='Calle 1',
        )

        latitud, longitud = delegacion.coordenadas
        self.assertAlmostEqual(latitud, -29.9533, places=4)
        self.assertAlmostEqual(longitud, -71.3436, places=4)
        self.assertIn('server.arcgisonline.com', delegacion.imagen_satelital_url)

    def test_formulario_guarda_las_coordenadas(self):
        form = DelegacionForm(data={
            'nombre': 'Delegación Geo', 'comuna': 'La Serena', 'direccion': 'Calle 1',
            'tipo': Delegacion.TIPO_URBANA, 'color': '#c62828',
            'latitud': '-29.902700', 'longitud': '-71.251900',
        })

        self.assertTrue(form.is_valid(), form.errors)
        delegacion = form.save()
        self.assertAlmostEqual(float(delegacion.latitud), -29.9027, places=4)
        self.assertAlmostEqual(float(delegacion.longitud), -71.2519, places=4)

    def test_listado_resumen_y_tablero_usan_fondo_solido_legible(self):
        user = User.objects.create_superuser(
            username='satelite', email='satelite@example.org',
            password='Municipal@2026Segura',
        )
        user.security_profile.correo_verificado = True
        user.security_profile.save(update_fields=['correo_verificado'])
        Delegacion.objects.create(
            nombre='Delegación Satélite', comuna='La Serena', direccion='Calle 1',
        )
        self.client.force_login(user)

        for nombre in ('delegaciones_lista', 'resumen_general', 'tablero_delegacion'):
            with self.subTest(vista=nombre):
                respuesta = self.client.get(reverse(nombre))
                self.assertEqual(respuesta.status_code, 200)
                self.assertNotContains(respuesta, 'sgr-page-content--satelite')
                self.assertNotContains(respuesta, 'data-bg-image')
                if nombre == 'tablero_delegacion':
                    self.assertContains(respuesta, 'sgr-satelite-hero')
                else:
                    self.assertNotContains(respuesta, 'data-bg-image')
                    self.assertContains(respuesta, 'sgr-delegacion-columna')

