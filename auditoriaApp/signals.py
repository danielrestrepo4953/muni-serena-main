from django.db.models.signals import m2m_changed, post_delete, post_save, pre_save
from django.dispatch import receiver

from sgr_project.fields import EncryptedCharField, EncryptedTextField

from .context import current_request
from .services import registrar_evento

AUDITED_APPS = {
    'ActividadesApp', 'agenda_colectiva', 'atencion_social', 'configurarMetasApp',
    'evidenciasApp', 'ficha_desempeno', 'gestion_institucional',
    'resumenAlcaldeApp', 'rolCRUDApp', 'usuariosCRUDApp',
}

_CAMPOS_IGNORADOS = {'id', 'password'}
_CAMPOS_SENSIBLES = {
    'rut', 'rut_hash', 'direccion', 'telefono', 'fono_contacto', 'email',
    'observacion', 'observaciones', 'contacto', 'first_name', 'last_name',
    'nombre_vecino',
}
_OLD_VALUES = {}


def _audit_model(sender):
    return sender._meta.app_label in AUDITED_APPS


def _clave(sender):
    return f'{sender._meta.app_label}.{sender._meta.model_name}'


def _valor_auditable(campo, valor):
    if valor is None:
        return 'None'
    if campo.name in _CAMPOS_SENSIBLES or isinstance(
        campo, (EncryptedCharField, EncryptedTextField),
    ):
        return '***'
    texto = str(valor)
    return texto if len(texto) <= 120 else f'{texto[:117]}...'


@receiver(pre_save)
def capture_old_values(sender, instance, raw=False, **kwargs):
    if raw or not _audit_model(sender) or instance.pk is None:
        return
    anterior = sender.objects.filter(pk=instance.pk).first()
    if anterior is not None:
        _OLD_VALUES[(_clave(sender), instance.pk)] = anterior


def _resumen_cambios(instance, anterior):
    antiguos, nuevos = [], []
    for campo in instance._meta.concrete_fields:
        nombre = campo.name
        if nombre in _CAMPOS_IGNORADOS:
            continue
        try:
            valor_anterior = getattr(anterior, nombre)
            valor_nuevo = getattr(instance, nombre)
        # Campos diferidos o relaciones no cargadas: se omite el campo.
        except Exception:  # nosec B112
            continue
        if valor_anterior != valor_nuevo:
            antiguos.append(f'{nombre}={_valor_auditable(campo, valor_anterior)}')
            nuevos.append(f'{nombre}={_valor_auditable(campo, valor_nuevo)}')
    return '; '.join(antiguos)[:800], '; '.join(nuevos)[:800]


@receiver(post_save)
def audit_saved_model(sender, instance, created, raw=False, **kwargs):
    if raw or not _audit_model(sender):
        return
    request = current_request.get()
    if sender.__name__ == 'UserRole':
        action = 'Cambio de rol'
    else:
        action = 'Creación' if created else 'Modificación'
    valor_antiguo = valor_nuevo = None
    anterior = _OLD_VALUES.pop((_clave(sender), instance.pk), None)
    if request is None:
        return
    if not created and anterior is not None:
        valor_antiguo, valor_nuevo = _resumen_cambios(instance, anterior)
    registrar_evento(
        f'{action} {sender._meta.verbose_name}' if sender.__name__ != 'UserRole' else action,
        request=request,
        identificador_objetivo=str(instance.pk),
        valor_antiguo=valor_antiguo,
        valor_nuevo=valor_nuevo,
    )


@receiver(post_delete)
def audit_deleted_model(sender, instance, **kwargs):
    if not _audit_model(sender):
        return
    request = current_request.get()
    if request is None:
        return
    action = 'Eliminación de asignación de rol' if sender.__name__ == 'UserRole' else f'Eliminación {sender._meta.verbose_name}'
    registrar_evento(
        action,
        request=request,
        identificador_objetivo=str(instance.pk),
    )


@receiver(m2m_changed)
def audit_role_permission_change(sender, instance, action, reverse, pk_set, **kwargs):
    if sender._meta.app_label != 'rolCRUDApp' or sender.__name__ != 'RolPermiso':
        return
    if action not in ('post_add', 'post_remove', 'post_clear'):
        return
    request = current_request.get()
    if request is None:
        return
    role_ids = pk_set if reverse else [instance.pk]
    if not role_ids:
        role_ids = [instance.pk]
    for role_id in role_ids:
        registrar_evento(
            'Cambio de permisos de rol',
            request=request,
            identificador_objetivo=str(role_id),
        )