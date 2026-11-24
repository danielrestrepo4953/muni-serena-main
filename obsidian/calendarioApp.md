---
title: calendarioApp
tags:
  - modulo
  - trimestre
  - calendario
type: modulo
---

# calendarioApp

Calendario de clasificación trimestral de compromisos.

## Modelos
- `Trimestre`: `nombre`, `fecha_inicio`, `fecha_fin`, `activo`.

## Reglas
- `Compromiso.trimestre` (FK) ubica cada compromiso en un trimestre (ver [[agenda_colectiva]]).
- **Cerrar trimestre** arrastra los compromisos **no realizados** al trimestre siguiente (o al destino elegido).
- Capacidad `gestiona_trimestres` (Alcalde, Administrador, Coordinador) habilita crear/editar/cerrar/eliminar.

## URLs
- `/calendario/` (vista), `crear/`, `<id>/editar/`, `<id>/cerrar/`, `<id>/eliminar/`.
