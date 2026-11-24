---
title: agenda_colectiva
tags:
  - modulo
  - agenda
  - kanban
type: modulo
---

# agenda_colectiva

Compromisos vecinales (tubo de trabajo / kanban + vista tabla).

## Modelos
- `Compromiso`: vecino, teléfono, territorio, descripción, estado, fecha de compromiso, responsable (cuenta de usuario), `area_apoyo` (ItemMeta), `caso_social`, `actividad`, `trimestre`.
- `CompromisoAvance`: bitácora de cambios de estado con observación.

## Estados (con historial)
`Ingresado → Pendiente → En Proceso → Realizado`, con arrastre libre entre columnas del kanban (permite avanzar, saltar y retroceder). Cada cambio queda en `CompromisoAvance` con observación y usuario. `Compromiso.estados_disponibles` expone los estados distintos al actual.

## Relaciones
- `Compromiso` → [[gestion_institucional]] (`Delegacion`/territorio).
- `Compromiso` → `User` (responsable) y → [[calendarioApp]] (`Trimestre`).
- `Compromiso` → `ItemMeta` (área de apoyo), `CasoSocial` y `Actividad` (orígenes).
- `Evidencia` → `Compromiso` (vinculada); el verificador valida desde el tubo.

## Alcance por delegación (visión independiente)
- **Delegado** (cuenta con delegación): solo su municipio.
- **Alcalde / Administrador** (`tipo_rol=admin`) o **superusuario**: visión global.
- Delegado **sin delegación**: ninguno (fail-closed).
- Helpers: `aplicar_filtro_delegacion` / `delegacion_filtro` en [[loginApp]].

## Reasignación de compromisos
- Capacidad `reasigna_compromisos` (Alcalde, Administrador, Coordinador, Delegado).
- Permite cambiar el `responsable` (cuenta de usuario) sin retroceder etapas.
- Se valida que el nuevo responsable pertenezca a la misma delegación cuando no hay visión global.

## Notas
- Inmutable tras creación (salvo reasignación y cambio de estado).
- Fecha mínima +3 días; teléfono móvil chileno.
- Vista **tabla** alternable con `?vista=tabla`; el kanban pagina cada columna por separado.
- Al cerrar un trimestre, los compromisos no realizados se arrastran al siguiente (ver [[calendarioApp]]).
