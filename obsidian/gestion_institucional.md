---
title: gestion_institucional
tags:
  - modulo
  - delegaciones
type: modulo
---

# gestion_institucional

Delegaciones municipales (territorios).

## Modelos
- `Delegacion`: nombre, comuna, encargado, delegado (cuenta), dirección, tipo (Urbana/Costera/Rural/Patrimonial), color identificador, activo, **latitud/longitud**.

## Fondo satelital
- `imagen_satelital_url` y `miniatura_satelital_url` generan una imagen de **Esri World Imagery** centrada en las coordenadas de la delegación.
- Si faltan coordenadas, usa las de la comuna (`gestion_institucional/ubicacion.py`).
- Se muestra como **fondo cristalino difuminado del área de contenido** de la aplicación, usando la delegación activa; la columna Delegación del listado queda en blanco sólido. El tablero de delegación mantiene un encabezado con la imagen. Crédito: Esri, Maxar, Earthstar Geographics.

## Relaciones
- Referenciada por [[usuariosCRUDApp]], [[ficha_desempeno]], [[agenda_colectiva]], [[vecinosApp]].

## Notas
- Solo desactivar/activar (soft-delete), no eliminar.
- Color identificador por delegación (rojo, tonos claros a oscuros).
