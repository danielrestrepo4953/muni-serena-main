---
title: evidenciasApp
tags:
  - modulo
  - evidencias
type: modulo
---

# evidenciasApp

Evidencias fotográficas con validación (aceptar/rechazar/solicitar corrección).

## Modelos
- `Evidencia`: título, responsable, **fecha**, **subido_por**, **subido_en**, imagen, estado, **origen**, **compromiso**, **delegacion**, observación, validado_por, validado_en.

## Origen y tipos de archivo
- `origen` (`movil` / `escritorio`): distingue el canal de subida; en ambos casos **solo se aceptan fotografías** (jpg, jpeg, png, webp, gif, bmp, tiff).
- Límite: fotografías de hasta 1.5 MB. Se validan con Pillow (contenido real), no solo por extensión.
- `compromiso` vincula la evidencia a un compromiso del [[agenda_colectiva]] para validarla desde el tubo.

## Subida automática al perfil (2026-10-16)
- `subido_por = FK(AUTH_USER_MODEL, SET_NULL, null=True, related_name='evidencias_subidas')`: la cuenta con la que se ingresó.
- `subido_en = DateTimeField('Subida el', default=timezone.now, editable=False)`: fecha/hora exacta de la subida.
- `responsable` ya **no** se escribe a mano: la vista lo asigna con `nombre_de_usuario(request.user)` (`sgr_project/utils.py`). El campo se quitó de `EvidenciaUploadForm`.
- Migración: `evidenciasApp/migrations/0005_evidencia_subido_en_evidencia_subido_por_and_more.py`.
- El formulario de subida se abre en **modal** (botón "Subir evidencia" → `data-modal-url`); el dropzone (`static/js/sgr-evidencia-dropzone.js`) se reinicia con el evento `sgr:modal-cargado`.

## Fecha automática (2026-10-14)
- `fecha = models.DateField('Fecha de registro', default=timezone.localdate, editable=False)`.
- Se registra **sola** al subir: usa la fecha del servidor; el usuario ya **no** la ingresa.
- Se quitó el campo de fecha del formulario (`EvidenciaUploadForm`) y del `templates/evidenciasApp/dashboard.html`.
- Migración: `evidenciasApp/migrations/0004_alter_evidencia_fecha.py`.
- `validar_evidencia` (aceptar/rechazar/corrección) no toca la fecha.

## Notas
- Subida por drag & drop, solo imágenes (jpg/png/webp/gif/bmp/tiff), máx. 1.5 MB.
- El título exige mínimo 3 caracteres y texto coherente (`validar_texto_coherente`).
- La imagen se guarda como ruta relativa en `MEDIA_ROOT/evidencias/` (campo `imagen` es texto, no `ImageField`).
- Validación según rol: permiso `evidencias.edit` + capacidad `valida_evidencias` (`@capability_required`).
