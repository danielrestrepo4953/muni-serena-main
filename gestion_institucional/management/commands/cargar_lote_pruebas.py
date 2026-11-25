"""Carga escenarios ficticios sin enviar correos. Consultar --help antes de aplicar."""

import fcntl
import hashlib
import json
import os
import re
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import connection, transaction
from django.db.models import QuerySet
from django.utils import timezone

from ActividadesApp.models import Actividad, actividad_en_periodo_cerrado
from agenda_colectiva.models import Compromiso, CompromisoAvance
from agenda_colectiva.views import _crear_actividad_desde_compromiso
from atencionCiudadanaApp.models import AtencionCiudadana
from atencion_social.models import AtencionCaso, CasoSocial, CasoSocialRutPrefijo
from auditoriaApp.models import Comentario
from calendarioApp.models import trimestre_vigente
from calificacionesApp.models import CalificacionTributaria
from catalogosApp.models import Cargo, SubAtencion
from configurarMetasApp.models import periodo_cerrado_en
from correspondenciaApp.models import Carta
from evidenciasApp.models import Evidencia
from ficha_desempeno.models import Funcionario, ItemDesempeno
from ficha_desempeno.services import sincronizar_items_de_funcionario
from gestion_institucional.models import Delegacion
from gestion_institucional.management.commands.poblar_datos_demo import APELLIDOS, NOMBRES, rut
from loginApp.models import SecurityProfile
from rolCRUDApp.models import UserRole, rol
from sgr_project.crypto import huella_rut
from vecinosApp.models import JuntaVecinal, MiembroDirectiva, Vecino, VecinoRutPrefijo

User = get_user_model()
MODELOS = (
    User, SecurityProfile, SecurityProfile.delegaciones_autorizadas.through, UserRole,
    Funcionario, ItemDesempeno, JuntaVecinal, Vecino, VecinoRutPrefijo,
    MiembroDirectiva, CasoSocial, CasoSocialRutPrefijo, AtencionCaso, AtencionCiudadana,
    Compromiso, CompromisoAvance, Carta, Actividad, Evidencia, CalificacionTributaria,
)


def filas(modelo):
    return getattr(modelo, 'all_objects', modelo._base_manager)


class Command(BaseCommand):
    help = (
        'Previsualiza una carga sintética. --aplicar guarda el lote; --retirar lo elimina. '
        'Conserva el directorio de registro privado en la EC2 para poder retirar el lote.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--lote', required=True, help='Identificador estable del lote.')
        parser.add_argument('--registro', type=Path, required=True,
                            help='Directorio existente, privado (0700) y fuera del repositorio.')
        parser.add_argument('--cantidad', type=int, default=100,
                            help='Registros principales por módulo operativo (mínimo 100).')
        parser.add_argument('--correos', nargs=2, metavar=('CORREO_1', 'CORREO_2'),
                            help='Correos de las dos cuentas que se configurarán manualmente.')
        modo = parser.add_mutually_exclusive_group()
        modo.add_argument('--aplicar', action='store_true')
        modo.add_argument('--retirar', action='store_true')

    def handle(self, *args, **options):
        lote = options['lote']
        cantidad = options['cantidad']
        if not re.fullmatch(r'[a-z][a-z0-9-]{2,23}', lote) or cantidad < 100:
            raise CommandError('Usa un lote de 3 a 24 caracteres en minúsculas y al menos 100 registros.')
        directorio = options['registro'].resolve()
        if (not directorio.is_dir() or directorio.stat().st_uid != os.getuid()
                or directorio.stat().st_mode & 0o077):
            raise CommandError('El directorio de registro debe existir y ser privado del usuario ejecutor.')
        if Path(__file__).resolve().parents[3] in (directorio, *directorio.parents):
            raise CommandError('El registro debe quedar fuera del repositorio.')
        archivo = directorio / f'{lote}.json'
        identidad = hashlib.sha256(json.dumps([
            connection.vendor, str(connection.settings_dict['NAME']),
            connection.settings_dict.get('HOST'), connection.settings_dict.get('PORT'),
        ]).encode()).hexdigest()
        self.prefijo = f'prueba-{lote}-'
        self.registros = defaultdict(list)

        try:
            with (directorio / f'{lote}.lock').open('a') as bloqueo:
                fcntl.flock(bloqueo, fcntl.LOCK_EX)
                with transaction.atomic(durable=True):
                    centro = Delegacion.objects.select_for_update().get(nombre__iexact='Centro', activo=True)
                    if archivo.exists():
                        registro = json.loads(archivo.read_text(encoding='utf-8'))
                        if registro['base'] != identidad:
                            raise CommandError('El registro pertenece a otra base de datos.')
                        existentes = User.objects.filter(username__startswith=self.prefijo)
                        if existentes.exists():
                            if options['retirar']:
                                self.retirar(registro['filas'])
                            else:
                                self.stdout.write('El lote ya existe. No se crearán duplicados.')
                            return
                        if any(filas(apps.get_model(etiqueta)).filter(pk__in=ids).exists()
                               for etiqueta, ids in registro['filas'].items()):
                            raise CommandError('El lote quedó parcial. Revisa el registro antes de continuar.')
                    if options['retirar']:
                        self.stdout.write('No hay registros del lote que retirar.')
                        return
                    if User.objects.filter(username__startswith=self.prefijo).exists():
                        raise CommandError('Ya existen cuentas de este lote y falta su registro privado.')
                    correos = options['correos']
                    if not correos or correos[0].casefold() == correos[1].casefold():
                        raise CommandError('Indica dos correos distintos mediante --correos.')
                    for correo in correos:
                        validate_email(correo)
                    self.cargar(centro, cantidad, lote, correos)
                    for modelo in MODELOS:
                        ids = self.registros.get(modelo._meta.label, [])
                        if ids:
                            self.stdout.write(f'{modelo._meta.label}: {len(ids)}')
                    if options['aplicar']:
                        temporal = archivo.with_suffix('.tmp')
                        with temporal.open('w', encoding='utf-8') as destino:
                            json.dump({'base': identidad, 'filas': self.registros}, destino)
                            destino.flush()
                            os.fsync(destino.fileno())
                        temporal.replace(archivo)
                    else:
                        transaction.set_rollback(True)
                self.stdout.write('Lote aplicado.' if options['aplicar'] else 'Vista previa. No se guardaron filas.')
        except (ValidationError, Delegacion.DoesNotExist, rol.DoesNotExist) as error:
            raise CommandError(str(error)) from error

    def anotar(self, modelo, objetos):
        self.registros[modelo._meta.label].extend(objeto.pk for objeto in objetos)

    def crear(self, modelo, **campos):
        objeto = modelo(**campos)
        # Estos códigos los asigna save(), igual que en el flujo de la aplicación.
        objeto.full_clean(exclude=[
            campo.name for campo in modelo._meta.fields
            if not campo.editable or campo.auto_created
        ])
        objeto.save()
        self.anotar(modelo, [objeto])
        return objeto

    def cuenta(self, centro, funcionario_rol, cargo, indice, nombre, correo):
        cuenta = self.crear(
            User, username=f'{self.prefijo}{indice:04d}', email=correo,
            first_name=nombre.split()[0], last_name=' '.join(nombre.split()[1:]),
            password='!', is_active=False,
        )
        perfil = cuenta.security_profile
        perfil.delegacion = centro
        perfil.debe_cambiar_contrasena = True
        perfil.save()
        perfil.delegaciones_autorizadas.add(centro)
        self.anotar(SecurityProfile, [perfil])
        through = SecurityProfile.delegaciones_autorizadas.through
        self.anotar(through, through.objects.filter(securityprofile=perfil))
        self.crear(UserRole, user=cuenta, rol=funcionario_rol)
        ficha = self.crear(Funcionario, nombre=nombre, cargo=funcionario_rol.nombre,
                           cargo_ref=cargo, cuenta=cuenta, delegacion=centro)
        sincronizar_items_de_funcionario(ficha)
        self.anotar(ItemDesempeno, filas(ItemDesempeno).filter(funcionario=ficha))
        return cuenta, ficha

    def cargar(self, centro, cantidad, lote, correos_especiales):
        funcionario_rol = rol.objects.get(nombre__iexact='Funcionario', estado=True)
        cargo = Cargo.objects.filter(nombre__iexact='Funcionario').first()
        subtipos = list(SubAtencion.objects.filter(estado=True, tipo_atencion__estado=True)
                       .select_related('tipo_atencion__unidad').order_by('pk'))
        if not subtipos:
            raise CommandError('Centro necesita un catálogo activo de tipos y subatenciones ya configurado.')
        correos = [*correos_especiales, *(f'{self.prefijo}{i:04d}@example.invalid'
                                     for i in range(3, cantidad + 1))]
        for correo in correos:
            if User.objects.filter(email__iexact=correo).exists():
                raise CommandError('Ya existe uno de los correos del lote. No se modificó ninguna cuenta.')
        hoy = timezone.localdate()
        fechas = [hoy - timedelta(days=i) for i in range(15)
                  if not periodo_cerrado_en(hoy - timedelta(days=i), delegacion=centro)]
        vencimientos = [hoy + timedelta(days=i) for i in range(7, 37)
                        if not periodo_cerrado_en(hoy + timedelta(days=i), delegacion=centro)]
        if not fechas or not vencimientos:
            raise CommandError('No se encontraron fechas compatibles con los períodos de Centro.')
        trimestre = trimestre_vigente(hoy)
        base_rut = 28_000_000 + int(hashlib.sha256(lote.encode()).hexdigest()[:8], 16) % 500_000

        for indice, correo in enumerate(correos, 1):
            nombre = f'{NOMBRES[(indice - 1) % len(NOMBRES)]} {APELLIDOS[indice % len(APELLIDOS)]}'
            actor, ficha = self.cuenta(centro, funcionario_rol, cargo, indice, nombre, correo)
            subtipo = subtipos[(indice - 1) % len(subtipos)]
            tipo = subtipo.tipo_atencion
            fecha = fechas[(indice - 1) % len(fechas)]
            fecha_limite = vencimientos[(indice - 1) % len(vencimientos)]
            referencia = f'Prueba {lote} {indice:04d}'
            telefono = f'+569000{indice % 100000:05d}'
            identificacion = rut(base_rut, indice)
            if filas(Vecino).filter(rut_hash=huella_rut(identificacion)).exists():
                raise CommandError('Colisión de RUT sintético. Usa otro identificador de lote.')
            junta = self.crear(JuntaVecinal, nombre=f'Junta Vecinal Los Aromos sector {100 + indice}',
                               numero_personalidad_juridica=f'{lote}-{indice:04d}', territorio=centro,
                               socios_activos=25 + indice % 40)
            vecino = self.crear(Vecino, nombre=nombre, rut=identificacion,
                                direccion=f'Pasaje Los Aromos {100 + indice}',
                                telefono=telefono, territorio=centro, junta_vecinal=junta)
            self.anotar(VecinoRutPrefijo, VecinoRutPrefijo.objects.filter(vecino=vecino))
            junta.presidente = vecino.nombre
            junta.presidente_vecino = vecino
            junta.save(update_fields=['presidente', 'presidente_vecino'])
            self.crear(MiembroDirectiva, junta=junta, vecino=vecino, cargo=MiembroDirectiva.PRESIDENTE)
            self.crear(AtencionCiudadana, solicitante=nombre, tipo=tipo, subatencion=subtipo,
                       descripcion=f'Solicita orientación sobre {subtipo.nombre}. {referencia}.',
                       delegacion=centro, usuario_responsable=actor)
            caso = self.crear(CasoSocial, vecino=vecino, rut_vecino=vecino.rut, nombre_vecino=nombre,
                              direccion=vecino.direccion, telefono=telefono, delegacion=centro,
                              creado_por=actor)
            self.anotar(CasoSocialRutPrefijo, CasoSocialRutPrefijo.objects.filter(caso=caso))
            self.crear(AtencionCaso, caso=caso, etapa=1, fecha=fecha, servicio=subtipo.nombre,
                       tipo_atencion=tipo, subtipo_atencion=subtipo, registrado_por=actor,
                       observacion='Se revisaron los antecedentes y se informó el siguiente paso.')
            estados = Compromiso.ORDEN_ESTADOS if hoy in fechas else Compromiso.ORDEN_ESTADOS[:-1]
            estado = estados[(indice - 1) % len(estados)]
            compromiso = self.crear(
                Compromiso, vecino=nombre, telefono=telefono, fecha_solicitud=fecha,
                tipo_tubo='Cartas', ambito='EXT', unidad=tipo.unidad, territorio=centro,
                descripcion=f'Solicitud de revisión de accesibilidad en sede comunitaria. {referencia}.',
                fecha_compromiso=fecha_limite, responsable=actor, creado_por=actor, trimestre=trimestre,
            )
            self.crear(CompromisoAvance, compromiso=compromiso, estado=compromiso.estado,
                       usuario=actor, observacion='Se registró la solicitud comunitaria.')
            actividad = None
            for paso in Compromiso.ORDEN_ESTADOS[1:Compromiso.ORDEN_ESTADOS.index(estado) + 1]:
                if paso == Compromiso.ESTADO_REALIZADO:
                    actividad, _ = _crear_actividad_desde_compromiso(compromiso)
                    self.anotar(Actividad, [actividad])
                compromiso.estado = paso
                compromiso.save(update_fields=['estado', 'version'])
                self.crear(CompromisoAvance, compromiso=compromiso, estado=paso, usuario=actor,
                           observacion={
                               Compromiso.ESTADO_PENDIENTE: 'Se solicitó revisión de la unidad.',
                               Compromiso.ESTADO_EN_PROCESO: 'La unidad inició la inspección en terreno.',
                               Compromiso.ESTADO_REALIZADO: 'Se completó la inspección y se comunicó el resultado.',
                           }[paso])
            estado_carta = Carta.ESTADOS[(indice - 1) % len(Carta.ESTADOS)][0]
            self.crear(
                Carta, remitente=nombre, fono_contacto=telefono, fecha_recepcion=fecha,
                asunto=f'Solicitud de revisión de accesibilidad en sede comunitaria. {referencia}.',
                unidad=tipo.unidad, territorio=centro, responsable=ficha, compromiso=compromiso,
                estado=estado_carta, fecha_respuesta=fecha + timedelta(days=15),
            )
            if actividad is None:
                actividad = self.crear(
                    Actividad, cuenta=actor, funcionario=ficha, fecha=fecha, contacto=nombre,
                    telefono=telefono, compromiso=compromiso,
                    descripcion='Visita de diagnóstico para revisar el acceso a la sede comunitaria.',
                )
            if actividad_en_periodo_cerrado(actividad):
                raise CommandError('La actividad quedaría en un período cerrado.')
            self.crear(
                Evidencia, titulo='Registro fotográfico de visita comunitaria', responsable=nombre,
                imagen='img/evidenciasApp/parque1.jpg', delegacion=centro, compromiso=compromiso,
                subido_por=actor,
            )
            self.crear(
                CalificacionTributaria, ejercicio=hoy.year - 1,
                instrumento=f'Sociedad Los Aromos {lote} {indice}', secuencia_evento=str(indice),
                dividendo='1', fecha_pago=fecha.replace(year=hoy.year - 1, day=1),
                descripcion='Distribución ordinaria de dividendos', valor_historico=1000 + indice,
                creado_por=actor,
            )

    def retirar(self, contenido):
        modelos = {modelo._meta.label: modelo for modelo in MODELOS}
        if set(contenido) - modelos.keys():
            raise CommandError('El registro contiene modelos que este comando no administra.')
        conjuntos = {modelos[etiqueta]: ids for etiqueta, ids in contenido.items()}
        for modelo, ids in conjuntos.items():
            list(filas(modelo).select_for_update().filter(pk__in=ids).values_list('pk', flat=True))
        cuentas = filas(User).filter(pk__in=conjuntos.get(User, []))
        if (cuentas.exclude(username__startswith=self.prefijo).exists()
                or cuentas.filter(is_active=True).exists()):
            raise CommandError('El lote incluye cuentas activadas o renombradas. Revísalas antes de retirarlo.')

        # Proteger también las relaciones SET_NULL y las tablas de unión implícitas.
        for modelo in apps.get_models(include_auto_created=True):
            for campo in modelo._meta.local_concrete_fields:
                destino = campo.related_model
                if destino not in conjuntos or not campo.is_relation:
                    continue
                ids = conjuntos[destino]
                if not campo.target_field.primary_key:
                    ids = filas(destino).filter(pk__in=ids).values(campo.target_field.attname)
                externos = filas(modelo).filter(**{f'{campo.attname}__in': ids})
                if externos.exclude(pk__in=conjuntos.get(modelo, [])).exists():
                    raise CommandError(f'Hay referencias fuera del lote en {modelo._meta.label}.{campo.name}.')
        for modelo, ids in conjuntos.items():
            tipo = ContentType.objects.get_for_model(modelo)
            externos = Comentario.objects.filter(content_type=tipo, object_id__in=ids)
            if externos.exclude(pk__in=conjuntos.get(Comentario, [])).exists():
                raise CommandError('Hay comentarios externos asociados al lote.')

        for modelo in reversed(MODELOS):
            ids = conjuntos.get(modelo, [])
            if ids:
                QuerySet.delete(filas(modelo).filter(pk__in=ids))
        self.stdout.write('Lote retirado. Se conservó el registro privado.')
