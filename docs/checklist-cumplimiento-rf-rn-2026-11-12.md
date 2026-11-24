# Checklist de cumplimiento funcional — SGR

**Corte de revisión:** 12 de noviembre de 2026  
**Alcance:** RF-001 a RF-038 y RN-001 a RN-013 del documento de especificaciones entregado. Los RNF se excluyen, según lo solicitado.

## Criterio de evaluación

- **Cumplido en código:** el flujo principal y sus reglas están implementados en el código actual. No equivale a certificar la instancia AWS.
- **Parcial:** existe parte del flujo, pero falta al menos un criterio formal o hay una limitación explícita.
- **Pendiente:** el criterio principal no tiene un flujo implementado.

Esta es una revisión estática de modelos, vistas, formularios, rutas, plantillas y pruebas del repositorio. La instancia AWS y sus datos no se inspeccionaron. La suite completa se intentó en SQLite temporal: 226 pruebas se ejecutaron y una prueba de medios terminó con `PermissionError [WinError 32]` durante la limpieza de un archivo temporal en Windows; no se atribuye a un fallo funcional del requisito, pero la suite completa no queda certificada por esa ejecución.

## Requisitos funcionales

| ID | Requisito resumido | Estado | Evidencia y brecha pendiente |
|---|---|---|---|
| RF-001 | Administrar delegaciones | Cumplido en código | CRUD con activación/desactivación en `gestion_institucional`; pruebas de formularios y vistas. |
| RF-002 | Usuarios, estado, cargo, delegación y uno o más roles | Parcial | Cuentas, estado, cargo y delegación se administran. `CuentaForm` permite elegir un solo rol y elimina los demás al guardar. |
| RF-003 | Configurar cargos y funciones/ítems | Parcial | Existe catálogo `Cargo` y asociación de funcionario; los ítems se asignan por rol y no por cargo/función. |
| RF-004 | Mantener catálogos de actividades, servicios y tipos | Cumplido en código | `catalogosApp` contiene unidades, tipos/subatenciones, actividades/servicios y áreas de apoyo. |
| RF-005 | Configurar períodos, fechas, estado y días | Cumplido en código | `ProgramacionPeriodo` mantiene fechas/estado por delegación; el período expone días computables. |
| RF-006 | Configurar ponderaciones y validar suma | Cumplido en código | Los ítems de meta validan 100% por rol; los ponderadores efectivos de cada funcionario/programación se normalizan y guardan con suma 100%. |
| RF-007 | Metas, umbrales y parámetros versionados | Parcial | Metas, máximo y umbrales son configurables; los snapshots conservan resultados al cierre futuro, pero no existe historial completo de versiones de parámetros antes del cierre ni reconstrucción para cierres anteriores. |
| RF-008 | Ficha personal y consulta histórica | Parcial | Hay una vista histórica seleccionable basada en snapshots, pero solo para períodos cerrados después del despliegue; períodos anteriores y legacy se excluyen deliberadamente. |
| RF-009 | Registrar actividades con datos operativos e ítem | Cumplido en código | `ActividadesApp` permite registrar fecha, descripción, contacto, teléfono, ítem, compromiso y varias evidencias. |
| RF-010 | Validar campos de actividad | Cumplido en código | Formularios validan obligatoriedad, formato, longitud, fecha, teléfono, delegación e ítem asignado. |
| RF-011 | Código único e inmutable para actividad/evidencia | Cumplido en código | Se genera un código único al crear la actividad; los archivos adjuntos heredan el código de su actividad. |
| RF-012 | Asociar evidencias a una actividad | Cumplido en código | `EvidenciaActividad` tiene FK a `Actividad`; el código se deriva de la actividad. |
| RF-013 | Aprobar, rechazar o solicitar corrección | Cumplido en código | La actividad se revisa desde el tablero de Evidencias y conserva verificador, fecha, estado, observación e historial. |
| RF-014 | Solo actividad aprobada aporta al avance | Cumplido en código | La aprobación suma `cantidad` una vez; rechazo/corrección revierten el avance aplicado. Los adjuntos no se cuentan como unidades separadas. |
| RF-015 | Registrar hasta tres gestiones sociales | Cumplido en código | `CasoSocial.limite_alcanzado` y los formularios/vistas controlan el máximo de atenciones relacionadas. |
| RF-016 | Crear compromisos futuros | Cumplido en código | La agenda registra compromisos y valida que su fecha sea futura con la anticipación mínima configurada en el formulario. |
| RF-017 | Asignar solicitante, territorio, responsable, área y fecha | Parcial | El formulario exige responsable y guarda solicitante, territorio y fecha; `area_apoyo` sigue siendo opcional y el modelo permite responsables nulos para registros existentes. |
| RF-018 | Controlar transiciones e historial | Cumplido en código | Los estados no retroceden; cada avance genera `CompromisoAvance` con estado, autor, fecha y observación. |
| RF-019 | Mostrar próximos, vencidos y realizados fuera de plazo | Parcial | Kanban y tabla separan próximos (hoy a 7 días) y vencidos, excluyendo realizados. No existe indicador específico para “realizado fuera de plazo”. |
| RF-020 | Cerrar compromiso y actualizar su ítem una sola vez | Pendiente | Cerrar un compromiso no está conectado de forma general con el avance de `ItemDesempeno`; no existe vínculo/cómputo idempotente completo para este criterio. |
| RF-021 | Resumen colectivo por funcionario y estado | Cumplido en código | `resumen_colectivo` consolida estados y totales dentro del ámbito autorizado. |
| RF-022 | Calcular avance por ítem y recalcular al validar/anular | Cumplido en código | La aprobación/reversión actualiza `ItemDesempeno.avance` y `Funcionario.avance_actual`; la programación determina los ítems activos. |
| RF-023 | Calcular porcentaje de cumplimiento | Cumplido en código | El avance del ítem se divide por su meta y se expresa como porcentaje; meta cero produce cero. |
| RF-024 | Aplicar ponderación y máximo configurable | Cumplido en código | El cálculo pondera cada cumplimiento y aplica `Periodo.maximo_computable`; el cierre guarda el resultado histórico. |
| RF-025 | Registrar incentivos/penalizaciones con efecto | Cumplido en código | `Reconocimiento` registra tipo, valor, motivo, responsable y fecha; el valor se incluye en el cálculo dentro del período. |
| RF-026 | Calcular meta esperada al día | Cumplido en código | Se calcula desde días transcurridos/totales y se ajusta por ausencias registradas. |
| RF-027 | Semáforo según meta esperada | Cumplido en código | Con `esperado_hoy`, verde es ≥ esperado, ámbar ≥ 60% del esperado y rojo < 60%. |
| RF-028 | Tablero personal, filtro de período y detalle origen | Parcial | El tablero muestra metas, avances, evidencias y compromisos; la nueva vista permite elegir snapshots históricos, pero el tablero personal principal no ofrece un filtro general de período. |
| RF-029 | Tablero consolidado de delegación | Cumplido en código | Calcula indicadores por funcionarios visibles y usa el período activo de cada delegación. |
| RF-030 | Último ingreso y actividad reciente | Cumplido en código | La ficha muestra último login, días sin ingresar, cantidad de actividades y promedio diario. |
| RF-031 | Vista global por cargos | Parcial | Existe vista global y desglose por roles; no agrupa formalmente por el catálogo de cargos. |
| RF-032 | Buscar y filtrar por todos los criterios requeridos | Parcial | Hay búsqueda global y filtros en módulos, pero no un filtro transversal completo por área, período, estado e intervalos de fecha. |
| RF-033 | Informes exportables con filtros aplicados | Parcial | Existen exportaciones Excel/PDF; no todos los reportes conservan de forma uniforme los filtros activos en pantalla. |
| RF-034 | Concurrencia sin pérdida/sobrescritura | Parcial | `Compromiso` usa versionado optimista y transacciones en operaciones críticas; el control no se extiende a todos los modelos editables. |
| RF-035 | Comentarios asociados a registros | Parcial | Comentarios genéricos están disponibles en la ficha de funcionario, no como herramienta transversal en todos los registros. |
| RF-036 | Auditar altas, cambios, validaciones y estados | Parcial | Hay señales y eventos explícitos en varias apps. La cobertura de cambios de API y de algunas apps/modelos no es uniforme. |
| RF-037 | Alertas por vencimiento, pendientes, ausencia y bajo avance | Parcial | Hay modelo y comando de generación de alertas; no consta una tarea programada operativa que lo ejecute periódicamente en AWS. |
| RF-038 | Versionar parámetros y conservar vigencia histórica | Parcial | Los snapshots futuros congelan resultados y parámetros aplicados al cierre; no hay versionado integral de cada cambio de configuración ni snapshots para períodos cerrados antes de implementar esta función. |

## Reglas de negocio

| ID | Regla | Estado | Evidencia y brecha pendiente |
|---|---|---|---|
| RN-001 | Ponderadores aplicables suman 100% | Cumplido en código | Validación por rol en definición, normalización por funcionario/programación y comando dry-run/`--apply` para datos existentes. |
| RN-002 | Meta cuantitativa mayor que cero | Cumplido en código | Validación en `ItemMeta` y formulario. |
| RN-003 | Avance desde actividades válidas del período | Cumplido en código | Actividad aprobada incrementa el ítem de la actividad; cambios a rechazo/corrección revierten la suma. |
| RN-004 | Cumplimiento = avance / meta × 100 | Cumplido en código | Fórmula aplicada por ítem y persistida en el snapshot de cierre. |
| RN-005 | Cumplimiento ponderado con máximo | Cumplido en código | Se aplica el ponderador, luego ajustes, y se limita entre cero y el máximo configurado; el snapshot conserva el resultado. |
| RN-006 | Umbral mínimo inicial de 80%, configurable | Cumplido en código | El umbral pertenece a la definición de período y se usa en los indicadores de rezago. |
| RN-007 | Meta esperada proporcional a días computables | Cumplido en código | Usa inicio, término y ajustes por ausencia para calcular días computables. |
| RN-008 | Semáforo relativo al avance esperado | Cumplido en código | La función compara contra `esperado_hoy` y aplica los límites 60%/100%. |
| RN-009 | Solo validación aprobada otorga avance | Cumplido en código | La actividad es la unidad aprobada; sus archivos son adjuntos y no suman individualmente. |
| RN-010 | Códigos de evidencia únicos e inmutables | Cumplido en código | Código único generado al guardar la actividad; cada archivo adjunto mantiene el vínculo/código de su actividad. |
| RN-011 | Ajustes positivos/negativos con motivo y valor | Cumplido en código | `Reconocimiento` guarda tipo, valor, motivo, responsable y fecha; el valor participa en el cálculo del período. |
| RN-012 | Máximo de tres atenciones por caso/persona | Cumplido en código | El modelo y flujo de atención social controlan el límite y conservan la secuencia. |
| RN-013 | Períodos cerrados inmutables salvo reapertura autorizada | Parcial | Se congela el resultado, se bloquea la verificación/cambio de estado de actividades cerradas y el historial no cambia. No existe flujo completo de reapertura autorizada y auditada para editar resultados. |

## Resumen

- **Requisitos funcionales:** 22 cumplidos en código, 15 parciales y 1 pendiente.
- **Reglas de negocio:** 12 cumplidas en código y 1 parcial.
- **Principal brecha funcional:** RN-020, integración del cierre de compromisos con el avance del ítem.
- **Limitaciones históricas conocidas:** no se incluyen períodos legacy ni cierres anteriores a los snapshots; el historial comienza con períodos cerrados tras el despliegue de la instantánea.

## Evidencia y límites de verificación

- Se identificaron pruebas unitarias/de integración por app; la suite completa reciente reportó 226 pruebas y una falla durante la limpieza de un archivo temporal en Windows (`PermissionError [WinError 32]`). Por tanto, no se declara la suite completa aprobada en esta revisión.
- Las pruebas y la revisión de código no verifican configuración AWS, datos productivos, cron, respaldos, rendimiento ni operación real.
- **No incluido:** requisitos no funcionales (RNF), según el alcance solicitado.