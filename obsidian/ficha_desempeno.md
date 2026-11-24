---
title: ficha_desempeno
tags:
  - modulo
  - desempeno
type: modulo
---

# ficha_desempeno

Funcionarios y sus ítems de desempeño (semáforo de cumplimiento).

## Modelos
- `Funcionario`: nombre, cargo, delegación, meta del trimestre, avance actual.
- `ItemDesempeno`: nombre, meta, avance, ponderador.

## Relaciones
- `Funcionario` → [[gestion_institucional]] (`Delegacion`).
- `Funcionario` ↔ `ItemDesempeno`.

## Notas
- Al registrar una actividad de desempeño se crea un registro "Realizado" en [[agenda_colectiva]].
- En el Registro de Actividades, los funcionarios ven únicamente el período vigente de su delegación; los roles de revisión conservan el historial dentro de su ámbito territorial autorizado.
- Al iniciar un período, las actividades pendientes o con corrección solicitada siguen al ítem heredado. La revisión en un período cerrado se limita a coordinadores y administradores y no modifica la puntuación cerrada.
- El listado y el tablero de revisión muestran el período del ítem asociado; para actividades sin ítem se resuelve con su fecha y delegación.
- Barra de cumplimiento animada.
- **Delegación obligatoria** para toda la escala de trabajadores: solo el **Alcalde/Alcaldesa** (según el campo `cargo`) puede quedar sin delegación. Se valida en `Funcionario.clean()`; el campo es `null=True, blank=True` en BD (migración `0003`). Ver [[usuariosCRUDApp]].
