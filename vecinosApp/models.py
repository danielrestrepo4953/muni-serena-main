from django.core.exceptions import ValidationError
from django.db import models, transaction

from gestion_institucional.models import Delegacion
from sgr_project.crypto import huella_rut, huellas_prefijos_rut, indice_ciego
from sgr_project.fields import EncryptedCharField
from sgr_project.softdelete import SoftDeleteModel
from sgr_project.validators import validar_nombre, validar_rut


class JuntaVecinal(SoftDeleteModel):
    nombre = models.CharField('Nombre', max_length=150)
    numero_personalidad_juridica = models.CharField(
        'N° de personalidad jurídica', max_length=60, blank=True,
    )
    direccion = EncryptedCharField('Dirección de la sede', max_length=512, blank=True)
    territorio = models.ForeignKey(
        Delegacion,
        on_delete=models.PROTECT,
        related_name='juntas_vecinales',
        verbose_name='Territorio',
    )
    presidente = models.CharField(
        'Presidente/a', max_length=120, blank=True, validators=[validar_nombre],
    )
    presidente_vecino = models.ForeignKey(
        'vecinosApp.Vecino', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='juntas_presididas', verbose_name='Presidente/a',
    )
    secretario = models.ForeignKey(
        'vecinosApp.Vecino', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='juntas_secretariadas', verbose_name='Secretario/a',
    )
    tesorero = models.ForeignKey(
        'vecinosApp.Vecino', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='juntas_tesoreadas', verbose_name='Tesorero/a',
    )
    telefono = EncryptedCharField('Teléfono de contacto', max_length=255, blank=True)
    socios_activos = models.PositiveIntegerField('Socios activos', null=True, blank=True)
    fecha_constitucion = models.DateField('Fecha de constitución', null=True, blank=True)
    fecha_inscripcion = models.DateField('Fecha de inscripción en registro', null=True, blank=True)
    numero_registro_directorio = models.CharField('N° registro directorio', max_length=60, blank=True)
    activa = models.BooleanField('Activa', default=True)
    creada_en = models.DateTimeField('Creada el', auto_now_add=True)

    class Meta:
        verbose_name = 'Junta vecinal'
        verbose_name_plural = 'Juntas vecinales'
        ordering = ['territorio__nombre', 'nombre']
        base_manager_name = 'objects'

    def delete(self, using=None, keep_parents=False, user=None):
        Vecino.objects.filter(junta_vecinal_id=self.pk).update(junta_vecinal=None)
        return super().delete(using=using, keep_parents=keep_parents, user=user)

    def __str__(self):
        return f'{self.nombre} ({self.territorio.nombre})'


class Vecino(SoftDeleteModel):
    TIPO_SOLICITUD = 'Solicitud'
    TIPO_RECLAMO = 'Reclamo'
    TIPO_CONSULTA = 'Consulta'
    TIPO_ORIENTACION = 'Orientación'

    TIPOS_GESTION = [
        (TIPO_SOLICITUD, 'Solicitud'),
        (TIPO_RECLAMO, 'Reclamo'),
        (TIPO_CONSULTA, 'Consulta'),
        (TIPO_ORIENTACION, 'Orientación'),
    ]

    nombre = models.CharField('Nombre completo', max_length=150, validators=[validar_nombre])
    rut = EncryptedCharField('RUT', max_length=255, validators=[validar_rut])
    rut_hash = models.CharField(
        'Huella RUT', max_length=64, unique=True, null=True, blank=True, editable=False,
    )
    direccion = EncryptedCharField('Dirección', max_length=512)
    telefono = EncryptedCharField('Teléfono', max_length=255)
    territorio = models.ForeignKey(
        Delegacion,
        on_delete=models.PROTECT,
        related_name='vecinos',
        verbose_name='Territorio',
    )
    junta_vecinal = models.ForeignKey(
        JuntaVecinal,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='vecinos',
        verbose_name='Junta vecinal',
    )
    tipo_gestion = models.CharField(
        'Tipo de gestión',
        max_length=20,
        choices=TIPOS_GESTION,
        default=TIPO_SOLICITUD,
    )
    estado = models.BooleanField('Activo', default=True)

    class Meta:
        verbose_name = 'Vecino'
        verbose_name_plural = 'Vecinos'
        ordering = ['nombre']
        base_manager_name = 'objects'

    def delete(self, using=None, keep_parents=False, user=None):
        VecinoRutPrefijo.objects.filter(vecino_id=self.pk).delete()
        return super().delete(using=using, keep_parents=keep_parents, user=user)

    def restaurar(self):
        super().restaurar()
        self.save()

    def save(self, *args, **kwargs):
        update_fields = kwargs.get('update_fields')
        campos = None if update_fields is None else set(update_fields)
        nuevo = self.pk is None
        actualizar_indices = nuevo or campos is None or 'rut' in campos
        sincronizar_casos = nuevo or campos is None or bool(
            campos.intersection({'rut', 'nombre', 'direccion', 'telefono'}),
        )
        if actualizar_indices:
            self.rut_hash = indice_ciego(self.rut)
            if campos is not None:
                kwargs['update_fields'] = campos | {'rut_hash'}

        with transaction.atomic():
            super().save(*args, **kwargs)
            if actualizar_indices:
                VecinoRutPrefijo.objects.filter(vecino_id=self.pk).delete()
                VecinoRutPrefijo.objects.bulk_create([
                    VecinoRutPrefijo(vecino_id=self.pk, longitud=longitud, huella=huella)
                    for longitud, huella in huellas_prefijos_rut(self.rut)
                ])
            if sincronizar_casos and not nuevo:
                from atencion_social.models import CasoSocial

                CasoSocial.objects.filter(vecino_id=self.pk).update(
                    rut_vecino=self.rut,
                    rut_vecino_hash=huella_rut(self.rut),
                    nombre_vecino=self.nombre,
                    direccion=self.direccion,
                    telefono=self.telefono,
                )

    def __str__(self):
        return self.nombre


class MiembroDirectiva(models.Model):
    """Cargo de una persona dentro de una organización comunitaria (junta)."""

    PRESIDENTE = 'Presidente'
    SECRETARIO = 'Secretario'
    TESORERO = 'Tesorero'
    DIRECTOR = 'Director'

    CARGOS = [
        (PRESIDENTE, 'Presidente/a'),
        (SECRETARIO, 'Secretario/a'),
        (TESORERO, 'Tesorero/a'),
        (DIRECTOR, 'Director/a'),
    ]

    junta = models.ForeignKey(
        JuntaVecinal,
        on_delete=models.CASCADE,
        related_name='directiva',
        verbose_name='Organización comunitaria',
    )
    vecino = models.ForeignKey(
        Vecino,
        on_delete=models.CASCADE,
        related_name='cargos_directiva',
        verbose_name='Persona',
    )
    cargo = models.CharField('Cargo', max_length=20, choices=CARGOS)
    desde = models.DateField('Desde', null=True, blank=True)
    activo = models.BooleanField('Activo', default=True)

    class Meta:
        verbose_name = 'Cargo de directiva'
        verbose_name_plural = 'Cargos de directiva'
        ordering = ['junta__nombre', 'cargo', 'vecino__nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['junta', 'cargo'],
                condition=models.Q(activo=True),
                name='directiva_cargo_unico_por_junta',
            ),
        ]

    def clean(self):
        super().clean()
        if not self.activo:
            return
        repetido_cargo = MiembroDirectiva.objects.filter(
            vecino_id=self.vecino_id,
            cargo=self.cargo,
            activo=True,
        ).exclude(pk=self.pk)
        if repetido_cargo.exists():
            raise ValidationError({
                'cargo': 'Esta persona ya tiene ese cargo en otra organización.',
            })
        otra_persona = MiembroDirectiva.objects.filter(
            junta_id=self.junta_id,
            cargo=self.cargo,
            activo=True,
        ).exclude(pk=self.pk)
        if otra_persona.exists():
            raise ValidationError({
                'cargo': 'Ese cargo ya está ocupado en esta organización.',
            })

    def __str__(self):
        return f'{self.cargo}: {self.vecino.nombre} ({self.junta.nombre})'
class VecinoRutPrefijo(models.Model):
    vecino = models.ForeignKey(
        Vecino,
        on_delete=models.CASCADE,
        related_name='prefijos_rut',
    )
    longitud = models.PositiveSmallIntegerField()
    huella = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['vecino', 'longitud'], name='vecino_rut_prefijo_unico'),
        ]
        indexes = [
            models.Index(fields=['longitud', 'huella'], name='vecino_prefijo_busqueda_idx'),
        ]

    def __str__(self):
        return f'Vecino {self.vecino_id}: prefijo de {self.longitud}'


def vecino_tiene_cargo_directiva(vecino_id):
    if not vecino_id:
        return False
    cargo_en_junta = JuntaVecinal.objects.filter(activa=True).filter(
        models.Q(presidente_vecino_id=vecino_id)
        | models.Q(secretario_id=vecino_id)
        | models.Q(tesorero_id=vecino_id)
    ).exists()
    return cargo_en_junta or MiembroDirectiva.objects.filter(
        vecino_id=vecino_id,
        activo=True,
    ).exists()
