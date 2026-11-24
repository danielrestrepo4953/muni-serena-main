"""Utilidades de formulario comunes al SGR.

Centraliza el **texto sugerido** (placeholder), el tipo de teclado (`inputmode`/`type`)
y los validadores de campos para que todos los formularios se comporten igual.
"""

from django import forms

from .validators import (
    validar_direccion,
    validar_nombre,
    validar_rut,
    validar_telefono,
    validar_texto_coherente,
)

_WIDGETS_SIN_PLACEHOLDER = (
    forms.HiddenInput,
    forms.CheckboxInput,
    forms.CheckboxSelectMultiple,
    forms.RadioSelect,
    forms.MultipleHiddenInput,
    forms.FileInput,
    forms.ClearableFileInput,
    forms.Select,
    forms.SelectMultiple,
)

_VALIDADORES = {
    'nombres_persona': validar_nombre,
    'textos_coherentes': validar_texto_coherente,
    'telefonos': validar_telefono,
    'ruts': validar_rut,
    'direcciones': validar_direccion,
}


def aplicar_texto_sugerido(form):
    """Completa placeholders, teclado y validadores declarados por el formulario."""
    for nombre, campo in form.fields.items():
        _aplicar_placeholder(form, nombre, campo)
        _aplicar_teclado(nombre, campo)
        _aplicar_validadores(form, nombre, campo)


def _aplicar_placeholder(form, nombre, campo):
    widget = campo.widget
    if isinstance(widget, _WIDGETS_SIN_PLACEHOLDER):
        return
    if widget.attrs.get('placeholder'):
        return
    sugerido = getattr(form, 'placeholders', {}).get(nombre) or campo.label
    if sugerido:
        widget.attrs['placeholder'] = sugerido


def _aplicar_teclado(nombre, campo):
    widget = campo.widget
    if isinstance(widget, (
        forms.HiddenInput,
        forms.CheckboxInput,
        forms.MultipleHiddenInput,
        forms.Select,
        forms.SelectMultiple,
    )):
        return
    attrs = widget.attrs
    if isinstance(campo, forms.IntegerField):
        attrs.setdefault('inputmode', 'numeric')
        attrs.setdefault('type', 'number')
    elif isinstance(campo, (forms.DecimalField, forms.FloatField)):
        attrs.setdefault('inputmode', 'decimal')
        attrs.setdefault('type', 'number')
    elif isinstance(campo, forms.EmailField):
        attrs.setdefault('inputmode', 'email')
    elif isinstance(campo, forms.URLField):
        attrs.setdefault('inputmode', 'url')

    clave = nombre.lower()
    if 'telefono' in clave or 'fono' in clave:
        attrs.setdefault('inputmode', 'tel')
        attrs.setdefault('autocomplete', 'tel')
    if clave == 'rut' or clave.endswith('_rut'):
        attrs.setdefault('inputmode', 'text')
        attrs.setdefault('autocapitalize', 'characters')
        attrs.setdefault('pattern', r'[0-9.\-kK]{8,12}')
    if clave == 'code':
        attrs.setdefault('inputmode', 'numeric')


def _aplicar_validadores(form, nombre, campo):
    for atributo, validador in _VALIDADORES.items():
        if nombre not in getattr(form, atributo, ()):
            continue
        if validador not in campo.validators:
            campo.validators.append(validador)


class SgrFormMixin:
    """Agrega texto sugerido y validaciones comunes a cualquier formulario."""

    placeholders = {}
    nombres_persona = ()
    textos_coherentes = ()
    telefonos = ()
    ruts = ()
    direcciones = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_texto_sugerido(self)


class SgrForm(SgrFormMixin, forms.Form):
    pass


class SgrModelForm(SgrFormMixin, forms.ModelForm):
    pass
