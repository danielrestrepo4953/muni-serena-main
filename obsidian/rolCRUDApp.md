---
title: rolCRUDApp
tags:
  - modulo
  - roles
  - permisos
type: modulo
---

# rolCRUDApp

Roles, permisos y asignación de roles a usuarios.

## Modelos
- `rol`: nombre, descripción, tipo, ámbito, capacidades (`valida_evidencias`, `abrir_periodos`, `consultar_auditoria`, `reasigna_compromisos`, `gestiona_trimestres`).
- `permiso`: catálogo de permisos (`modulo.accion`).
- `UserRole`: asignación rol → usuario.

## Módulos nuevos
- `cartas` ([[correspondenciaApp]]) y `calendario` ([[calendarioApp]]) se agregan a `rolCRUDApp/permisos.py` (`MODULOS_DISPONIBLES`) y se siembran con la migración `0018_seed_cartas_calendario`.

## Relaciones
- `rol` ↔ `permiso` (M2M).
- `UserRole` → `User` y → `rol`.

## Notas
- Un usuario tiene un único rol (single-role).
- Permisos gestionados con toggle directo (bullet journal).
