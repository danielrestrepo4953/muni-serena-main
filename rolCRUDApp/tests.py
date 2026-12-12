import importlib

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from configurarMetasApp.models import ItemMeta, Periodo

from .decorators import user_has_capability, user_has_role_permission
from .models import UserRole, permiso, rol
from .permisos import MODULO_CLAVES, permisos_de_rol, permisos_de_usuario, roles_asignables

User = get_user_model()


def _permisos(codigos):
    return list(permiso.objects.filter(codigo__in=codigos))


class FormularioRolSinItemsTests(TestCase):
    def test_creacion_y_edicion_omiten_el_campo_y_preservan_items_existentes(self):
        administrador = User.objects.create_superuser(username='super-roles')
        perfil = administrador.security_profile
        perfil.correo_verificado = True
        perfil.save(update_fields=['correo_verificado'])
        self.client.force_login(administrador)

        rol_existente = rol.objects.create(nombre='Rol existente', descripcion='Rol con ítems')
        periodo = Periodo.objects.create(nombre='Período de prueba')
        item = ItemMeta.objects.create(periodo=periodo, nombre='Ítem de prueba', meta=10, ponderacion=100)
        rol_existente.items.add(item)
        crear = reverse('crearrol')
        editar = reverse('editarrol', args=[rol_existente.pk])
        for url in (crear, editar):
            respuesta = self.client.get(url)
            self.assertNotContains(respuesta, 'Ítems de meta asignados')
            self.assertNotIn('items', respuesta.context['form'].fields)

        datos = {
            'nombre': 'Rol actualizado', 'descripcion': 'Descripción de prueba',
            'tipo_rol': 'user', 'ambito_acceso': 'local', 'estado': 'on',
        }
        self.assertEqual(self.client.post(editar, datos).status_code, 302)
        rol_existente.refresh_from_db()
        self.assertEqual(rol_existente.nombre, datos['nombre'])
        self.assertEqual(list(rol_existente.items.all()), [item])

        datos['nombre'] = 'Rol nuevo'
        datos['items'] = [item.pk]
        self.assertEqual(self.client.post(crear, datos).status_code, 302)
        self.assertFalse(rol.objects.get(nombre='Rol nuevo').items.exists())


class PermisoTests(TestCase):
    def setUp(self):
        self.rol = rol.objects.create(nombre='Rol base', descripcion='Pruebas')
        self.rol.permisos.add(*_permisos(['agenda.view', 'agenda.create']))
        self.user = User.objects.create_user(
            username='roluser', email='rol@example.org', password='Municipal@2026Segura',
        )
        UserRole.objects.create(user=self.user, rol=self.rol)

    def test_permiso_concedido(self):
        self.assertTrue(user_has_role_permission(self.user, 'agenda.view'))
        self.assertTrue(user_has_role_permission(self.user, 'agenda.create'))

    def test_permiso_no_concedido(self):
        self.assertFalse(user_has_role_permission(self.user, 'agenda.delete'))
        self.assertFalse(user_has_role_permission(self.user, 'usuarios.view'))

    def test_manage_implica_todas_las_acciones(self):
        self.rol.permisos.add(*_permisos(['agenda.manage']))
        for accion in ('view', 'create', 'edit', 'delete'):
            self.assertTrue(user_has_role_permission(self.user, f'agenda.{accion}'))

    def test_permiso_desactivado_no_se_hereda_desde_manage(self):
        self.rol.permisos.add(*_permisos(['agenda.manage']))
        permiso.objects.filter(codigo='agenda.delete').update(activo=False)
        self.assertFalse(user_has_role_permission(self.user, 'agenda.delete'))
        self.assertNotIn('agenda.delete', permisos_de_usuario(self.user))

    def test_superusuario_pasa_siempre(self):
        root = User.objects.create_superuser(
            username='root', email='root@example.org', password='Municipal@2026Segura',
        )
        self.assertTrue(user_has_role_permission(root, 'cualquier.cosa'))
        self.assertTrue(user_has_capability(root, 'valida_evidencias'))

    def test_rol_inactivo_no_otorga_permisos(self):
        self.rol.estado = False
        self.rol.save(update_fields=['estado'])
        self.assertFalse(user_has_role_permission(self.user, 'agenda.view'))

    def test_capacidad_requerida(self):
        self.assertFalse(user_has_capability(self.user, 'valida_evidencias'))
        self.rol.valida_evidencias = True
        self.rol.save(update_fields=['valida_evidencias'])
        self.assertTrue(user_has_capability(self.user, 'valida_evidencias'))

    def test_permisos_de_usuario_expande_manage(self):
        self.rol.permisos.add(*_permisos(['metas.manage']))
        codigos = permisos_de_usuario(self.user)
        self.assertIn('metas.view', codigos)
        self.assertIn('metas.delete', codigos)
        self.assertIn('agenda.view', codigos)


class EscaladaPrivilegiosTests(TestCase):
    def setUp(self):
        self.rol_limitado = rol.objects.create(nombre='Limitado', descripcion='Pocos permisos')
        self.rol_limitado.permisos.add(*_permisos(['agenda.view']))
        self.rol_poderoso = rol.objects.create(nombre='Poderoso', descripcion='Muchos permisos')
        self.rol_poderoso.permisos.add(*_permisos(['agenda.view', 'usuarios.delete']))

        self.actor = User.objects.create_user(
            username='actor', email='actor@example.org', password='Municipal@2026Segura',
        )
        UserRole.objects.create(user=self.actor, rol=self.rol_limitado)

    def test_no_puede_asignar_rol_con_mas_permisos(self):
        asignables = set(roles_asignables(self.actor).values_list('nombre', flat=True))
        self.assertIn('Limitado', asignables)
        self.assertNotIn('Poderoso', asignables)

    def test_alcance_global_del_tubo_cubre_solo_alcances_inferiores_al_asignar_roles(self):
        funcionario = rol.objects.create(nombre='Funcionario')
        delegado = rol.objects.create(nombre='Delegado')
        funcionario.permisos.add(*_permisos(['agenda.view', 'agenda.manage_own']))
        delegado.permisos.add(*_permisos(['agenda.view', 'agenda.manage_delegation']))
        self.assertFalse(roles_asignables(self.actor).filter(pk__in=[funcionario.pk, delegado.pk]).exists())

        self.rol_limitado.permisos.add(*_permisos(['agenda.manage_all']))
        asignables = roles_asignables(self.actor)
        self.assertEqual(asignables.filter(pk__in=[funcionario.pk, delegado.pk]).count(), 2)
        self.assertFalse(asignables.filter(pk=self.rol_poderoso.pk).exists())
        self.assertNotIn('agenda.manage_delegation', permisos_de_usuario(self.actor))
        self.assertNotIn('agenda.manage_own', permisos_de_usuario(self.actor))

    def test_superusuario_puede_asignar_cualquier_rol(self):
        root = User.objects.create_superuser(
            username='root2', email='root2@example.org', password='Municipal@2026Segura',
        )
        asignables = set(roles_asignables(root).values_list('nombre', flat=True))
        self.assertIn('Poderoso', asignables)


class JerarquiaRolesTests(TestCase):
    def setUp(self):
        self.actor = User.objects.create_user(username='admin-jerarquia')
        perfil = self.actor.security_profile
        perfil.correo_verificado = True
        perfil.save(update_fields=['correo_verificado'])
        self.administrador = rol.objects.create(nombre='Administrador de prueba', nivel_jerarquia=50)
        self.administrador.permisos.add(*_permisos(['usuarios.manage']))
        UserRole.objects.create(user=self.actor, rol=self.administrador)
        self.funcionario = rol.objects.create(nombre='Funcionario de prueba', nivel_jerarquia=80)
        self.funcionario.permisos.add(*_permisos(['agenda.view']))
        self.url = reverse('editar_jerarquia')
        self.client.force_login(self.actor)

    def test_asignacion_respeta_rango_permisos_reservados_y_roles_sin_nivel(self):
        par = rol.objects.create(nombre='Par jerárquico', nivel_jerarquia=50)
        superior = rol.objects.create(nombre='Superior', nivel_jerarquia=20)
        legado = rol.objects.create(nombre='Rol sin nivel')
        reservado = rol.objects.create(nombre='Rol protegido', nivel_jerarquia=90)
        reservado.permisos.add(*_permisos(['acceso.vision_global']))
        self.assertEqual(set(roles_asignables(self.actor)), {self.funcionario, legado})
        self.funcionario.estado = False
        self.funcionario.save(update_fields=['estado'])
        self.assertEqual(set(roles_asignables(self.actor)), {legado})
        self.assertNotIn(par, roles_asignables(self.actor))
        self.assertNotIn(superior, roles_asignables(self.actor))

    def test_administrar_usuarios_puede_cambiar_solo_rangos_inferiores(self):
        legado = rol.objects.create(nombre='Rol sin nivel')
        self.assertEqual(self.client.get(self.url).status_code, 200)
        for objetivo, nivel in [(self.funcionario, 50), (self.funcionario, 251),
                                 (self.administrador, 90), (legado, 90)]:
            with self.subTest(rol=objetivo.nombre, nivel=nivel):
                respuesta = self.client.post(self.url, {
                    'rol_objetivo': objetivo.pk, 'nivel_jerarquia': nivel,
                })
                self.assertTrue(respuesta.context['form'].errors)
        self.funcionario.refresh_from_db()
        self.assertEqual(self.funcionario.nivel_jerarquia, 80)
        self.assertRedirects(self.client.post(self.url, {
            'rol_objetivo': self.funcionario.pk, 'nivel_jerarquia': 51,
        }), self.url)
        self.funcionario.refresh_from_db()
        self.assertEqual(self.funcionario.nivel_jerarquia, 51)
        self.assertEqual(permisos_de_rol(self.funcionario), {'agenda.view'})

    def test_solo_superadministracion_puede_dar_nivel_inicial(self):
        legado = rol.objects.create(nombre='Rol sin nivel')
        datos = {'rol_objetivo': legado.pk, 'nivel_jerarquia': 1}
        self.administrador.permisos.clear()
        self.assertEqual(self.client.post(self.url, datos).status_code, 403)
        root = User.objects.create_superuser(username='super-jerarquia')
        perfil = root.security_profile
        perfil.correo_verificado = True
        perfil.save(update_fields=['correo_verificado'])
        self.client.force_login(root)
        self.assertRedirects(self.client.post(self.url, datos), self.url)
        legado.refresh_from_db()
        self.assertEqual(legado.nivel_jerarquia, 1)


class CoherenciaModulosRolesTests(TestCase):
    """Todo módulo registrado debe tener permisos y los roles base deben cubrirlos."""

    SOLO_LECTURA = {'reportes'}

    def test_cada_modulo_tiene_sus_permisos(self):
        codigos = set(permiso.objects.values_list('codigo', flat=True))
        for modulo in MODULO_CLAVES:
            with self.subTest(modulo=modulo):
                self.assertIn(f'{modulo}.view', codigos)
                if modulo in self.SOLO_LECTURA:
                    continue
                for accion in ('create', 'edit', 'delete'):
                    self.assertIn(f'{modulo}.{accion}', codigos)

    def test_no_hay_permisos_de_modulos_desconocidos(self):
        modulos = {codigo.split('.', 1)[0] for codigo in permiso.objects.values_list('codigo', flat=True)}
        self.assertEqual(modulos - set(MODULO_CLAVES) - {'movil', 'acceso'}, set())

    def test_roles_base_cubren_todos_los_modulos(self):
        call_command('crear_roles_base')
        requeridos = {
            codigo
            for codigo in permiso.objects.values_list('codigo', flat=True)
            if codigo.split('.', 1)[0] in MODULO_CLAVES
        }
        for nombre in ('Alcalde', 'Administrador'):
            with self.subTest(rol=nombre):
                asignados = permisos_de_rol(rol.objects.get(nombre=nombre))
                self.assertTrue(requeridos <= asignados)

    def test_roles_operativos_no_reciben_administracion_critica(self):
        call_command('crear_roles_base')
        for nombre in ('Funcionario', 'Verificador'):
            with self.subTest(rol=nombre):
                asignados = permisos_de_rol(rol.objects.get(nombre=nombre))
                self.assertNotIn('usuarios.delete', asignados)
                self.assertNotIn('roles.create', asignados)


class CatalogoPorCanalTests(TestCase):
    def test_solo_superusuario_puede_conceder_vision_global(self):
        from .permisos import permisos_asignables

        usuario = User.objects.create_user(username='admin-delegado-permisos')
        rol_admin = rol.objects.create(nombre='Administración configurable')
        UserRole.objects.create(user=usuario, rol=rol_admin)
        permiso_global = permiso.objects.get(codigo='acceso.vision_global')
        rol_admin.permisos.add(permiso_global, *_permisos(['roles.manage', 'agenda.manage']))

        self.assertTrue(user_has_role_permission(usuario, 'acceso.vision_global'))
        concedibles = permisos_asignables(usuario)
        self.assertFalse(concedibles.filter(pk=permiso_global.pk).exists())
        self.assertFalse(concedibles.filter(codigo__in=['roles.edit', 'agenda.manage']).exists())
        self.assertTrue(concedibles.filter(codigo='agenda.view').exists())

    def test_migracion_conserva_validacion_movil_segun_permiso_y_capacidad(self):
        from types import SimpleNamespace

        from django.apps import apps

        migracion = importlib.import_module('rolCRUDApp.migrations.0023_permisos_moviles')
        verificador = rol.objects.create(nombre='Revisor anterior', valida_evidencias=True)
        editor = rol.objects.create(nombre='Editor anterior')
        editar = permiso.objects.get(codigo='evidencias.edit')
        verificador.permisos.add(editar)
        editor.permisos.add(editar)

        migracion.migrar_permisos(apps, SimpleNamespace(connection=connection))

        self.assertTrue(verificador.permisos.filter(codigo='movil.validar_evidencias').exists())
        self.assertFalse(editor.permisos.filter(codigo='movil.validar_evidencias').exists())

    def test_editor_permite_guardar_y_revocar_un_permiso_movil(self):
        from .forms import RolForm

        administrador = User.objects.create_superuser(username='super-editor')
        rol_editable = rol.objects.create(nombre='Terreno', descripcion='Trabajo en terreno')
        movil = permiso.objects.get(codigo='movil.tubo')
        datos = {
            'nombre': rol_editable.nombre,
            'descripcion': rol_editable.descripcion,
            'tipo_rol': 'user',
            'ambito_acceso': 'local',
            'estado': 'on',
            'permisos': [str(movil.pk)],
        }
        form = RolForm(datos, instance=rol_editable, user=administrador)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertTrue(rol_editable.permisos.filter(pk=movil.pk).exists())

        datos['permisos'] = []
        form = RolForm(datos, instance=rol_editable, user=administrador)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertFalse(rol_editable.permisos.filter(pk=movil.pk).exists())
