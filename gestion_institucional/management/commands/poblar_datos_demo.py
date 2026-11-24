"""Rellena el sistema con datos de demostración para poblar las vistas.

Es idempotente: usa claves naturales con el prefijo "Demo" y no duplica ni
sobrescribe datos reales, así que se puede ejecutar varias veces.

    python manage.py poblar_datos_demo
    python manage.py poblar_datos_demo --cantidad 3
"""

import random
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from atencion_social.models import AtencionCaso, CasoSocial
from atencionCiudadanaApp.models import AtencionCiudadana
from agenda_colectiva.models import Compromiso
from catalogosApp.models import SubAtencion, TipoAtencion
from configurarMetasApp.models import ItemMeta, Periodo
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import Funcionario, ItemDesempeno
from gestion_institucional.models import Delegacion
from rolCRUDApp.models import rol
from sgr_project.codigos import generar_codigo
from sgr_project.crypto import indice_ciego
from usuariosCRUDApp.models import usuario
from vecinosApp.models import Vecino

User = get_user_model()

NOMBRES = [
    'José', 'María', 'Juan', 'Camila', 'Luis', 'Francisca', 'Carlos', 'Valentina',
    'Pedro', 'Antonia', 'Diego', 'Javiera', 'Sebastián', 'Constanza', 'Matías',
    'Catalina', 'Felipe', 'Fernanda', 'Ignacio', 'Isidora', 'Rodrigo', 'Amanda',
    'Cristián', 'Daniela', 'Andrés', 'Paulina', 'Mauricio', 'Carolina',
]
APELLIDOS = [
    'González', 'Muñoz', 'Rojas', 'Díaz', 'Pérez', 'Soto', 'Contreras', 'Silva',
    'Martínez', 'Sepúlveda', 'Morales', 'Rodríguez', 'López', 'Fuentes',
    'Hernández', 'Torres', 'Araya', 'Flores', 'Espinoza', 'Valenzuela',
    'Castillo', 'Reyes', 'Vergara', 'Cortés',
]
CARGOS = [
    'Administrativo', 'Profesional', 'Técnico', 'Auxiliar', 'Jefatura',
    'Coordinador territorial', 'Asistente social', 'Encargado de bodega',
]
TIPOS_ATENCION = [
    'Trámites municipales', 'Licencias de conducir', 'Atención social',
    'Patentes comerciales', 'Registro civil', 'Obras menores', 'Medio ambiente',
    'Cultura y patrimonio', 'Deportes', 'Turismo',
]
SUBATENCIONES = [
    'Solicitud inicial', 'Revisión de antecedentes', 'Entrega de resolución',
    'Derivación interna', 'Certificado', 'Reclamo',
]
SERVICIOS = [
    'Ayuda social', 'Becas municipales', 'Operativo médico', 'Vivienda',
    'Discapacidad', 'Adulto mayor', 'Subsidio de agua', 'Asesoría jurídica',
]
DESCRIPCIONES = [
    'Reparación de luminaria en espacio público',
    'Solicitud de poda de árboles en la vía pública',
    'Retiro de escombros en sitio eriazo',
    'Mejoramiento de vereda y paso peatonal',
    'Instalación de señalética de tránsito',
    'Habilitación de sede vecinal',
    'Campaña de limpieza de microbasural',
]
IMAGENES = [
    'img/evidenciasApp/Mallplaza.jpg',
    'img/evidenciasApp/companias.jpg',
    'img/evidenciasApp/parque1.jpg',
]


def digito_verificador(cuerpo):
    suma, multiplicador = 0, 2
    for digito in reversed(str(cuerpo)):
        suma += int(digito) * multiplicador
        multiplicador = 2 if multiplicador == 7 else multiplicador + 1
    resto = 11 - (suma % 11)
    return 'K' if resto == 10 else ('0' if resto == 11 else str(resto))


def rut(base, n):
    cuerpo = base + n
    return f'{cuerpo}-{digito_verificador(cuerpo)}'


class Command(BaseCommand):
    help = 'Crea datos de demostración idempotentes para poblar las vistas.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--cantidad', type=int, default=1,
            help='Multiplicador de los volúmenes de lista (por defecto 1).',
        )

    def handle(self, *args, **options):
        factor = max(1, options['cantidad'])
        # Datos demo deterministas; no se usa para criptografía.
        azar = random.Random(2026)  # nosec B311

        delegaciones = list(Delegacion.objects.filter(activo=True)) or list(Delegacion.objects.all())
        if not delegaciones:
            raise CommandError('No hay delegaciones. Corre cargar_datos_legacy primero.')

        cargos = list(rol.objects.filter(estado=True))
        cuentas = list(User.objects.filter(is_superuser=False))
        responsable = cuentas[0] if cuentas else User.objects.first()
        if not cargos:
            raise CommandError('No hay roles/cargos. Corre crear_roles_base primero.')

        resumen = []
        with transaction.atomic():
            resumen.append(('tipos de atención', self._tipos(factor)))
            resumen.append(('sub atenciones', self._subatenciones(factor)))
            resumen.append(('períodos', self._periodos(factor)))
            resumen.append(('perfiles municipales', self._perfiles(factor, delegaciones, cargos)))
            resumen.append(('funcionarios', self._funcionarios(factor, delegaciones)))
            resumen.append(('vecinos', self._vecinos(factor, delegaciones)))
            resumen.append(('casos sociales', self._casos(factor)))
            resumen.append(('compromisos', self._compromisos(factor, delegaciones, azar)))
            resumen.append(('evidencias', self._evidencias(factor, responsable)))
            resumen.append(('atenciones ciudadanas', self._atenciones_ciudadanas(factor, delegaciones, responsable)))
            resumen.append(('nombres de cuentas', self._nombres_de_cuentas()))

        self.stdout.write(self.style.SUCCESS('Datos de demostración:'))
        for etiqueta, creados in resumen:
            self.stdout.write(f'  {etiqueta}: {creados} nuevos')

    # ------------------------------------------------------------------ catálogos

    def _tipos(self, factor):
        objetivo = 24 * factor
        existentes = TipoAtencion.objects.filter(nombre__startswith='Demo ').count()
        nuevos = 0
        for i in range(existentes, objetivo):
            TipoAtencion.objects.create(
                codigo=generar_codigo('TAT'),
                nombre=f'Demo {TIPOS_ATENCION[i % len(TIPOS_ATENCION)]} {i + 1:03d}',
                descripcion='Catálogo de demostración',
                estado=(i % 10 != 0),
            )
            nuevos += 1
        return nuevos

    def _subatenciones(self, factor):
        objetivo = 72 * factor
        existentes = SubAtencion.objects.filter(nombre__startswith='Demo ').count()
        tipos = list(TipoAtencion.objects.filter(nombre__startswith='Demo ').order_by('id'))
        if not tipos:
            return 0
        nuevos = 0
        for i in range(existentes, objetivo):
            SubAtencion.objects.create(
                codigo=generar_codigo('SAT'),
                nombre=f'Demo {SUBATENCIONES[i % len(SUBATENCIONES)]} {i + 1:03d}',
                tipo_atencion=tipos[i % len(tipos)],
                descripcion='Sub atención de demostración',
                estado=(i % 7 != 0),
            )
            nuevos += 1
        return nuevos

    def _periodos(self, factor):
        nuevos = 0
        for i in range(3 * factor):
            periodo, creado = Periodo.objects.get_or_create(nombre=f'Demo Período {i + 1:02d}')
            if creado:
                nuevos += 1
            if periodo.items.count():
                continue
            for j in range(6):
                ItemMeta.objects.create(
                    codigo=generar_codigo('ITM'),
                    periodo=periodo,
                    nombre=f'Demo Meta {i + 1:02d}-{j + 1}',
                    descripcion='Ítem de demostración',
                    meta=100 + (j * 10),
                    ponderacion=round(100 / 6, 2),
                    estado=True,
                )
        return nuevos

    # --------------------------------------------------------------- personas

    def _perfiles(self, factor, delegaciones, cargos):
        objetivo = 60 * factor
        nuevos = 0
        for i in range(objetivo):
            correo = f'demo.perfil{i + 1:03d}@example.org'
            if usuario.objects.filter(correo_hash=indice_ciego(correo)).exists():
                continue
            usuario.objects.create(
                nombres=NOMBRES[i % len(NOMBRES)],
                apellido_paterno=APELLIDOS[i % len(APELLIDOS)],
                apellido_materno=APELLIDOS[(i + 5) % len(APELLIDOS)],
                correo=correo,
                telefono=f'+569{(i * 37) % 100000000:08d}',
                delegacion=delegaciones[i % len(delegaciones)],
                roles=cargos[i % len(cargos)],
                estado_cuenta=(i % 11 != 0),
            )
            nuevos += 1
        return nuevos

    def _funcionarios(self, factor, delegaciones):
        objetivo = 40 * factor
        nuevos = 0
        existentes = Funcionario.objects.filter(nombre__startswith='Demo ').count()
        for i in range(existentes, objetivo):
            funcionario = Funcionario.objects.create(
                nombre=f'Demo {NOMBRES[i % len(NOMBRES)]} {APELLIDOS[i % len(APELLIDOS)]} {i + 1:03d}',
                cargo=CARGOS[i % len(CARGOS)],
                delegacion=delegaciones[i % len(delegaciones)],
                meta_trimestre=100,
                avance_actual=(i * 7) % 100,
            )
            for j in range(3):
                ItemDesempeno.objects.create(
                    funcionario=funcionario,
                    nombre=f'Demo Actividad {j + 1}',
                    meta=40,
                    avance=(i + j * 5) % 40,
                    ponderador=round(100 / 3, 2),
                )
            nuevos += 1
        return nuevos

    def _vecinos(self, factor, delegaciones):
        objetivo = 400 * factor
        nuevos = 0
        existentes = Vecino.objects.filter(nombre__startswith='Demo ').count()
        for i in range(existentes, objetivo):
            rut_vecino = rut(18000000, i)
            Vecino.objects.create(
                nombre=f'Demo {NOMBRES[i % len(NOMBRES)]} {APELLIDOS[i % len(APELLIDOS)]} {i + 1:04d}',
                rut=rut_vecino,
                direccion=f'Demo Pasaje Los Aromos {100 + i}, La Serena',
                telefono=f'+569{(i * 53) % 100000000:08d}',
                territorio=delegaciones[i % len(delegaciones)],
                tipo_gestion=Vecino.TIPOS_GESTION[i % len(Vecino.TIPOS_GESTION)][0],
                estado=(i % 12 != 0),
            )
            nuevos += 1
        return nuevos

    def _nombres_de_cuentas(self):
        """Completa nombre y apellido de las cuentas que están vacías."""
        completadas = 0
        for i, cuenta in enumerate(User.objects.filter(first_name='', last_name='').order_by('username')):
            cuenta.first_name = NOMBRES[i % len(NOMBRES)]
            cuenta.last_name = APELLIDOS[i % len(APELLIDOS)]
            cuenta.save(update_fields=['first_name', 'last_name'])
            completadas += 1
        return completadas

    # ------------------------------------------------------------- operación

    def _casos(self, factor):
        objetivo = 150 * factor
        nuevos = 0
        existentes = CasoSocial.objects.filter(nombre_vecino__startswith='Demo ').count()
        for i in range(existentes, objetivo):
            rut_caso = rut(17000000, i)
            caso = CasoSocial.objects.create(
                rut_vecino=rut_caso,
                nombre_vecino=f'Demo {NOMBRES[i % len(NOMBRES)]} {APELLIDOS[i % len(APELLIDOS)]} {i + 1:04d}',
                direccion=f'Demo Calle Balmaceda {200 + i}, La Serena',
                telefono=f'+569{(i * 71) % 100000000:08d}',
            )
            AtencionCaso.objects.create(
                caso=caso,
                etapa=1,
                fecha=timezone.localdate() - timedelta(days=i % 90),
                servicio=SERVICIOS[i % len(SERVICIOS)],
                observacion='Seguimiento de demostración',
                resultado=AtencionCaso.RESULTADO_PENDIENTE,
            )
            nuevos += 1
        return nuevos

    def _compromisos(self, factor, delegaciones, azar):
        objetivo = 150 * factor
        existentes = Compromiso.objects.filter(vecino__startswith='Demo ').count()
        cuentas = list(User.objects.filter(is_superuser=False))
        nuevos = 0
        for i in range(existentes, objetivo):
            Compromiso.objects.create(
                vecino=f'Demo {NOMBRES[i % len(NOMBRES)]} {APELLIDOS[i % len(APELLIDOS)]}',
                telefono=f'+569{(i * 29) % 100000000:08d}',
                territorio=delegaciones[i % len(delegaciones)],
                descripcion=azar.choice(DESCRIPCIONES),
                estado=Compromiso.ESTADOS[i % len(Compromiso.ESTADOS)][0],
                fecha_compromiso=timezone.localdate() + timedelta(days=(i % 60) + 3),
                responsable=cuentas[i % len(cuentas)] if cuentas else None,
            )
            nuevos += 1
        return nuevos

    def _evidencias(self, factor, responsable):
        objetivo = 30 * factor
        existentes = Evidencia.objects.filter(titulo__startswith='Demo ').count()
        nuevos = 0
        for i in range(existentes, objetivo):
            Evidencia.objects.create(
                titulo=f'Demo Evidencia {i + 1:03d} — {DESCRIPCIONES[i % len(DESCRIPCIONES)][:60]}',
                responsable=f'{NOMBRES[i % len(NOMBRES)]} {APELLIDOS[i % len(APELLIDOS)]}',
                subido_por=responsable,
                imagen=IMAGENES[i % len(IMAGENES)],
                estado=Evidencia.ESTADOS[i % len(Evidencia.ESTADOS)][0],
            )
            nuevos += 1
        return nuevos

    def _atenciones_ciudadanas(self, factor, delegaciones, responsable):
        if responsable is None:
            return 0
        objetivo = 400 * factor
        existentes = AtencionCiudadana.objects.filter(solicitante__startswith='Demo ').count()
        tipos = list(TipoAtencion.objects.filter(nombre__startswith='Demo '))
        if not tipos:
            return 0
        nuevos = 0
        for i in range(existentes, objetivo):
            tipo = tipos[i % len(tipos)]
            subatenciones = list(tipo.subatenciones.all())
            if not subatenciones:
                continue
            AtencionCiudadana.objects.create(
                solicitante=f'Demo {NOMBRES[i % len(NOMBRES)]} {APELLIDOS[i % len(APELLIDOS)]} {i + 1:04d}',
                tipo=tipo,
                subatencion=subatenciones[i % len(subatenciones)],
                descripcion=DESCRIPCIONES[i % len(DESCRIPCIONES)],
                delegacion=delegaciones[i % len(delegaciones)],
                usuario_responsable=responsable,
            )
            nuevos += 1
        return nuevos
