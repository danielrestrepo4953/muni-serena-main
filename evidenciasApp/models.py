from django.conf import settings
from django.db import models
from django.templatetags.static import static as _static
from django.utils import timezone

from gestion_institucional.models import Delegacion
from sgr_project.fields import EncryptedTextField
from sgr_project.softdelete import SoftDeleteModel
from sgr_project.validators import validar_nombre, validar_texto_coherente


class Evidencia(SoftDeleteModel):
    ESTADO_PENDIENTE = 'Pendiente'
    ESTADO_ACEPTADA = 'Aceptada'
    ESTADO_RECHAZADA = 'Rechazada'
    ESTADO_CORRECCION = 'Corrección solicitada'

    ESTADOS = [
        (ESTADO_PENDIENTE, 'Pendiente'),
        (ESTADO_ACEPTADA, 'Aceptada'),
        (ESTADO_RECHAZADA, 'Rechazada'),
        (ESTADO_CORRECCION, 'Corrección solicitada'),
    ]

    # Cada estado guarda sus archivos en su propia carpeta dentro de MEDIA_ROOT/evidencias/.
    CARPETA_POR_ESTADO = {
        ESTADO_PENDIENTE: 'pendientes',
        ESTADO_ACEPTADA: 'aprobadas',
        ESTADO_RECHAZADA: 'rechazadas',
        ESTADO_CORRECCION: 'correccion',
    }

    ORIGEN_MOVIL = 'movil'
    ORIGEN_ESCRITORIO = 'escritorio'

    ORIGENES = [
        (ORIGEN_MOVIL, 'Móvil'),
        (ORIGEN_ESCRITORIO, 'Escritorio'),
    ]

    titulo = models.CharField('Título', max_length=150, validators=[validar_texto_coherente])
    responsable = models.CharField('Responsable', max_length=150, validators=[validar_nombre])
    codigo = models.CharField('Código de evidencia', max_length=40, unique=True, blank=True, editable=False)
    item_meta = models.ForeignKey(
        'configurarMetasApp.ItemMeta',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='evidencias',
        verbose_name='Ítem de meta al que aporta',
    )
    subido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='evidencias_subidas',
        verbose_name='Subida por',
    )
    delegacion = models.ForeignKey(
        Delegacion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='evidencias',
        verbose_name='Delegación',
    )
    fecha = models.DateField('Fecha de registro', default=timezone.localdate, editable=False)
    subido_en = models.DateTimeField('Subida el', default=timezone.now, editable=False)
    origen = models.CharField(
        'Origen',
        max_length=20,
        choices=ORIGENES,
        default=ORIGEN_ESCRITORIO,
    )
    compromiso = models.ForeignKey(
        'agenda_colectiva.Compromiso',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='evidencias',
        verbose_name='Compromiso vinculado',
    )
    imagen = models.CharField(
        'Archivo',
        max_length=200,
        help_text='Ruta relativa del archivo (static/ para datos legacy o evidencias/ para cargas nuevas).',
    )
    estado = models.CharField(
        'Estado de validación',
        max_length=30,
        choices=ESTADOS,
        default=ESTADO_PENDIENTE,
    )
    observacion = EncryptedTextField(
        'Observación de la revisión',
        blank=True,
        help_text='Motivo o comentario del verificador sobre el resultado.',
    )
    validado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='evidencias_validadas',
        verbose_name='Validada por',
    )
    validado_en = models.DateTimeField('Validada el', null=True, blank=True)

    class Meta:
        verbose_name = 'Evidencia'
        verbose_name_plural = 'Evidencias'
        ordering = ['-fecha']
        base_manager_name = 'objects'

    def hard_delete(self, using=None, keep_parents=False):
        imagen = self.imagen
        resultado = super().hard_delete(using=using, keep_parents=keep_parents)
        if imagen:
            try:
                imagen.delete(save=False)
            except Exception:
                pass
        return resultado

    def save(self, *args, **kwargs):
        if not self.codigo:
            from sgr_project.codigos import generar_codigo

            self.codigo = generar_codigo('EVI')
        super().save(*args, **kwargs)

    def __str__(self):
        return self.titulo

    @property
    def imagen_url(self):
        if not self.imagen:
            return ''
        if self.imagen.startswith('img/') or self.imagen.startswith('/static/'):
            return _static(self.imagen.lstrip('/'))
        if self.imagen.startswith(('http://', 'https://')):
            return self.imagen
        return f'{settings.MEDIA_URL}{self.imagen}'

    @property
    def es_imagen(self):
        nombre = self.imagen or ''
        return nombre.rsplit('.', 1)[-1].lower() in {'jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tiff'}
