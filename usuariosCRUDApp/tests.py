import re

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from ficha_desempeno.models import Funcionario
from gestion_institucional.models import Delegacion
from loginApp.models import SecurityProfile
from loginApp.security import generar_password_temporal
from rolCRUDApp.models import UserRole, permiso, rol
from sgr_project.validators import validar_nombre
from .forms import CuentaForm, generar_username_unico

User = get_user_model()


class UsernameGenerationTests(TestCase):
    def test_genera_username_normalizado(self):
        self.assertEqual(generar_username_unico('José', 'Pérez'), 'joseperez')
        self.assertEqual(generar_username_unico('María', 'Muñoz'), 'mariamunoz')

    def test_genera_username_incremental_y_unico(self):
        User.objects.create_user(username='juanperez', email='juan@example.org')
        self.assertEqual(generar_username_unico('Juan', 'Pérez'), 'juanperez2')
        User.objects.create_user(username='juanperez2', email='juan2@example.org')
        self.assertEqual(generar_username_unico('Juan', 'Pérez'), 'juanperez3')

    def test_cuenta_form_crea_username_desde_nombre_y_apellido(self):
        cargo = rol.objects.create(nombre='Cargo prueba', descripcion='Para test')
        delegacion = Delegacion.objects.create(
            nombre='Delegación Username', encargado='Juan Pérez',
            direccion='Av. Username 1', tipo=Delegacion.TIPO_URBANA,
        )
        form = CuentaForm(data={
            'email': 'nueva@example.org',
            'first_name': 'Luis',
            'last_name': 'Fuentes',
            'roles': cargo.pk,
            'delegacion': delegacion.pk,
            'is_active': 'on',
        })
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertEqual(user.username, 'luisfuentes')
        self.assertTrue(User.objects.filter(username='luisfuentes').exists())


class CuentaFormDelegacionTests(TestCase):
    def test_cuenta_form_asigna_delegacion_al_perfil(self):
        cargo = rol.objects.create(nombre='Delegado prueba', descripcion='Para test')
        delegacion = Delegacion.objects.create(
            nombre='Delegación Norte',
            encargado='Juan Pérez',
            direccion='Av. Norte 123',
            tipo=Delegacion.TIPO_URBANA,
        )
        form = CuentaForm(data={
            'email': 'delegado@example.org',
            'first_name': 'Ana',
            'last_name': 'Rojas',
            'roles': cargo.pk,
            'delegacion': delegacion.pk,
            'is_active': 'on',
        })
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        profile = SecurityProfile.objects.get(user=user)
        self.assertEqual(profile.delegacion, delegacion)
        self.assertIn(delegacion, profile.delegaciones_autorizadas.all())

    def test_registra_titular_y_rechaza_un_segundo_delegado(self):
        cargo = rol.objects.create(nombre='Delegado', funcion_institucional='delegado', descripcion='Delegado territorial')
        delegacion = Delegacion.objects.create(nombre='Delegación titular', direccion='Calle Norte 7')
        datos = {
            'email': 'titular@example.org', 'first_name': 'Ana', 'last_name': 'Rojas',
            'roles': cargo.pk, 'delegacion': delegacion.pk, 'is_active': 'on',
        }
        titular = CuentaForm(data=datos)
        self.assertTrue(titular.is_valid(), titular.errors)
        cuenta = titular.save()
        delegacion.refresh_from_db()
        self.assertEqual(delegacion.delegado_id, cuenta.pk)
        duplicado = CuentaForm(data={**datos, 'email': 'duplicado@example.org'})
        self.assertFalse(duplicado.is_valid())
        self.assertIn('delegacion', duplicado.errors)

    def test_cuenta_form_exige_delegacion_salvo_alcalde(self):
        cargo = rol.objects.create(nombre='Funcionario sin delegación', descripcion='Para test')
        form = CuentaForm(data={
            'email': 'sindel@example.org',
            'first_name': 'Ana',
            'last_name': 'Rojas',
            'roles': cargo.pk,
            'is_active': 'on',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('delegacion', form.errors)

    def test_cuenta_form_permite_alcalde_sin_delegacion(self):
        alcalde = rol.objects.create(nombre='Alcalde', descripcion='Autoridad máxima')
        form = CuentaForm(data={
            'email': 'alcalde@example.org',
            'first_name': 'Ana',
            'last_name': 'Rojas',
            'roles': alcalde.pk,
            'is_active': 'on',
        })
        self.assertTrue(form.is_valid(), form.errors)


class CuentaFormPasswordTemporalTests(TestCase):
    def _form(self, **extra):
        cargo = rol.objects.create(
            nombre=f'Cargo {extra.get("first_name", "X")}', descripcion='Para test',
        )
        delegacion = Delegacion.objects.get_or_create(
            nombre='Delegación Temporal',
            defaults={'encargado': 'Juan Pérez', 'direccion': 'Av. Temporal 1', 'tipo': Delegacion.TIPO_URBANA},
        )[0]
        data = {
            'email': extra.get('email', 'temporal@example.org'),
            'first_name': extra.get('first_name', 'Luis'),
            'last_name': extra.get('last_name', 'Fuentes'),
            'roles': cargo.pk,
            'delegacion': delegacion.pk,
            'is_active': 'on',
        }
        return CuentaForm(data=data, user=extra.get('user'))

    def test_crear_cuenta_genera_password_y_queda_operativa(self):
        form = self._form()
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertTrue(form.password_generada)
        self.assertTrue(user.check_password(form.password_generada))
        perfil = SecurityProfile.objects.get(user=user)
        self.assertTrue(perfil.correo_verificado)
        self.assertTrue(perfil.debe_cambiar_contrasena)

    def test_editar_cuenta_no_cambia_password_ni_marca_cambio(self):
        user = User.objects.create_user(
            username='editado', email='editado@example.org', password='Original@2026Segura',
        )
        form = self._form(user=user, email='editado@example.org', first_name='Editado')
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        user.refresh_from_db()
        self.assertIsNone(form.password_generada)
        self.assertTrue(user.check_password('Original@2026Segura'))
        self.assertFalse(SecurityProfile.objects.get(user=user).debe_cambiar_contrasena)

    def test_password_temporal_cumple_la_politica(self):
        for _ in range(25):
            clave = generar_password_temporal()
            self.assertGreaterEqual(len(clave), 12)
            self.assertTrue(re.search(r'[A-Z]', clave))
            self.assertTrue(re.search(r'[a-z]', clave))
            self.assertTrue(re.search(r'[0-9]', clave))
            self.assertTrue(re.search(r'[!@#$%&*?]', clave))


class ValidadorNombreTests(TestCase):
    def test_rechaza_nombre_inventado(self):
        with self.assertRaises(ValidationError):
            validar_nombre('dahgbdwhagbhdahdgwayjhgdahj')

    def test_rechaza_machaque_de_teclado(self):
        for basura in ('asdfgh', 'qwerty', 'zxcvbnm', 'hjkl'):
            with self.assertRaises(ValidationError, msg=basura):
                validar_nombre(basura)

    def test_rechaza_numeros_o_simbolos(self):
        for basura in ('Ana123', 'Luis_2', 'Juan@Perez'):
            with self.assertRaises(ValidationError, msg=basura):
                validar_nombre(basura)

    def test_acepta_nombres_reales(self):
        for nombre in ('José', 'María', 'Constanza', 'Guillermo', 'Christopher', 'Ana de la Fuente'):
            validar_nombre(nombre)


class CuentasAislamientoDelegacionTests(TestCase):
    def setUp(self):
        self.delegacion_a = Delegacion.objects.create(
            nombre='Delegación Usuarios A', encargado='Ana A', direccion='Calle A 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.delegacion_b = Delegacion.objects.create(
            nombre='Delegación Usuarios B', encargado='Beto B', direccion='Calle B 1', tipo=Delegacion.TIPO_URBANA,
        )
        self.admin = User.objects.create_user(
            username='admina', email='admina@example.org', password='Municipal@2026Segura',
        )
        perfil_admin = self.admin.security_profile
        perfil_admin.correo_verificado = True
        perfil_admin.delegacion = self.delegacion_a
        perfil_admin.save(update_fields=['correo_verificado', 'delegacion'])
        cargo = rol.objects.create(nombre='Admin usuarios', descripcion='Gestiona cuentas')
        cargo.permisos.add(*permiso.objects.filter(codigo='usuarios.view'))
        UserRole.objects.create(user=self.admin, rol=cargo)
        self.client.force_login(self.admin)

        self.cuenta_a = User.objects.create_user(
            username='cuentaa', email='cuentaa@example.org', password='Municipal@2026Segura',
        )
        self.cuenta_a.security_profile.delegacion = self.delegacion_a
        self.cuenta_a.security_profile.save(update_fields=['delegacion'])

        self.cuenta_b = User.objects.create_user(
            username='cuentab', email='cuentab@example.org', password='Municipal@2026Segura',
        )
        self.cuenta_b.security_profile.delegacion = self.delegacion_b
        self.cuenta_b.security_profile.save(update_fields=['delegacion'])

    def test_lista_solo_cuentas_de_la_propia_delegacion(self):
        respuesta = self.client.get(reverse('cuentas_lista'))
        usernames = {u.username for u in respuesta.context['cuentas']}
        self.assertIn('cuentaa', usernames)
        self.assertNotIn('cuentab', usernames)

    def test_busqueda_ajax_devuelve_solo_el_fragmento(self):
        respuesta = self.client.get(
            reverse('cuentas_lista'), {'q': 'cuentaa'}, HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, 'usuariosCRUDApp/_cuentas_tabla.html')
        self.assertContains(respuesta, 'cuentaa')
        self.assertNotContains(respuesta, '<html')

    def test_administrador_crea_y_edita_cuenta_con_rol_operativo_inferior(self):
        cargo = self.admin.asignaciones_roles.get().rol
        cargo.nivel_jerarquia = 40
        cargo.save(update_fields=['nivel_jerarquia'])
        cargo.permisos.add(*permiso.objects.filter(codigo='usuarios.manage'))
        funcionario = rol.objects.create(nombre='Funcionario de prueba', nivel_jerarquia=100)
        funcionario.permisos.add(*permiso.objects.filter(codigo='agenda.view'))
        datos = {
            'email': 'integracion-jerarquia@example.org',
            'first_name': 'Camila', 'last_name': 'Valdés', 'is_active': 'on',
            'roles': funcionario.pk, 'delegacion': self.delegacion_a.pk,
        }
        alta = reverse('crear_cuenta')
        self.assertContains(self.client.get(alta), funcionario.nombre)
        self.assertRedirects(self.client.post(alta, datos), reverse('cuentas_lista'))
        cuenta = User.objects.get(email=datos['email'])
        self.assertEqual(cuenta.asignaciones_roles.get().rol, funcionario)
        self.assertEqual(cuenta.security_profile.delegacion, self.delegacion_a)

        editar = reverse('editar_cuenta', args=[cuenta.pk])
        datos['last_name'] = 'Mendoza'
        self.assertRedirects(self.client.post(editar, datos), reverse('cuentas_lista'))
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.last_name, 'Mendoza')


class CuentaFormFichaEIdentificadorTests(TestCase):
    """Puntos 33 y 42: la cuenta genera su ficha de desempeño y su identificador institucional."""

    def setUp(self):
        self.cargo = rol.objects.create(nombre='Funcionario planta', descripcion='Para test')
        self.delegacion = Delegacion.objects.create(
            nombre='Delegación Identificador', encargado='Ana Identificador',
            direccion='Av. Identificador 1', tipo=Delegacion.TIPO_URBANA,
        )

    def _form(self, **extra):
        datos = {
            'email': 'identificador@example.org',
            'first_name': 'Ana',
            'last_name': 'Rojas',
            'roles': self.cargo.pk,
            'delegacion': self.delegacion.pk,
            'is_active': 'on',
        }
        datos.update(extra)
        return CuentaForm(data=datos)

    def test_crea_ficha_vinculada_con_cargo_y_delegacion(self):
        form = self._form()
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()

        funcionario = Funcionario.objects.get(cuenta=user)
        self.assertEqual(funcionario.nombre, 'Ana Rojas')
        self.assertEqual(funcionario.cargo, self.cargo.nombre)
        self.assertEqual(funcionario.delegacion, self.delegacion)

    def test_guarda_rut_cifrado_con_huella_y_codigo_institucional(self):
        form = self._form(rut='12.345.678-5')
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()

        perfil = SecurityProfile.objects.get(user=user)
        self.assertEqual(perfil.rut, '12.345.678-5')
        self.assertIsNotNone(perfil.rut_hash)
        self.assertTrue(perfil.codigo_funcionario.startswith('FUN-'))

    def test_rut_invalido_no_guarda_la_cuenta(self):
        form = self._form(rut='12.345.678-9')
        self.assertFalse(form.is_valid())
        self.assertIn('rut', form.errors)

    def test_rut_repetido_se_rechaza(self):
        primero = self._form(rut='12.345.678-5')
        self.assertTrue(primero.is_valid(), primero.errors)
        primero.save()

        segundo = self._form(email='otra@example.org', rut='12345678-5')
        self.assertFalse(segundo.is_valid())
        self.assertIn('rut', segundo.errors)

