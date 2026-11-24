# Auditoría RF/RNF y Matriz de Riesgos — SGR La Serena

Auditoría contra el **código fuente real** (`sgr-muni-serena`, `main` en `d20b63e`) y la
instancia EC2 (mismo commit). No se valida por lo que digan los documentos: cada fila se
corroboró en modelos, vistas, formularios, URLs, plantillas y pruebas.

## 1. Fuentes y método

- **RF/RNF oficiales:** `Guia_Proyecto_Software_SGR_Alumnos.pdf` (RF-001 a RF-038,
  RNF-001 a RNF-018, RN-001 a RN-013).
- **Reglas operativas:** `Nuevo Requerimiento.pdf` (máx. 7 actividades/día, cierre semanal,
  nombre/teléfono obligatorios, tope 120% por ítem, felicitaciones con respaldo, semáforo de
  ausencias).
- **Requisitos de 2ª evaluación:** `Requisitos_Segunda_Evaluacion_SGR.pdf`.
- **Código:** `sgr-muni-serena` en `d20b63e`; 182 tests OK.
- **Infraestructura:** EC2 `<host_produccion>`, `/var/www/muni-serena`, `sgr.service` activo.
- **Criterio de estado:**
  - **Implementado:** el criterio principal está en código y tiene prueba/evidencia.
  - **Parcial:** existe una parte, pero falta un criterio de aceptación o una ruta de uso.
  - **Brecha:** no está implementado o contradice el requisito.
  - **No verificable:** hay código, pero no evidencia de prueba/operación.

## 2. Resumen ejecutivo

| Grupo | Total | Implementado | Parcial | Brecha | No verificable |
|---|---:|---:|---:|---:|---:|
| RF (funcionales) | 38 | 16 | 20 | 2 | 0 |
| RNF (no funcionales) | 18 | 2 | 13 | 2 | 1 |

**Brechas críticas:** RF-014 (la validación no controla el avance), RF-020 (agenda ↔ medición
solo unidireccional), RNF-006 (sin TLS/HTTPS), RNF-010 (sin respaldo automatizado).
**Brechas altas:** RF-013 (verificación de evidencias de `ActividadesApp` sin interfaz),
RF-027 (semáforo con umbrales absolutos, no contra la meta esperada), RF-036/RNF-008 (auditoría
incompleta por app), RF-038/RN-013 (períodos cerrados editables), RF-002/RF-003 (roles múltiples
y cargos), RF-008/RF-028 (sin filtro por período histórico), RF-017 (responsable opcional).

## 3. Matriz de trazabilidad RF

| ID | Requisito (resumen) | Implementación en código | Evidencia / prueba | Estado | Brecha o riesgo |
|---|---|---|---|---|---|
| RF-001 | Administrar delegaciones (crear, modificar, activar, desactivar) | `gestion_institucional/models.py`, `views.py`; soft-delete | `gestion_institucional/tests.py` | Implementado | — |
| RF-002 | Usuarios, estado, cargo, delegación y **uno o más roles** | `usuariosCRUDApp/forms.py` (`CuentaForm`), `rolCRUDApp.models.UserRole` | tests de cuentas/roles | Parcial | La UI asigna **un solo rol** y borra los demás (`UserRole.objects.filter(...).exclude(rol=...).delete()`); el modelo soporta varios |
| RF-003 | Cargos y funciones/ítems medidos | `Funcionario.cargo` (texto), `rol.items` (M2M), `ItemDesempeno.item_meta` | tests de desempeño | Parcial | No existe catálogo `Cargo` ni entidad `Funcion`; el cargo es texto libre y los ítems se asignan por rol, no por cargo |
| RF-004 | Catálogo de actividades, servicios, tipos/subtipos por área | `catalogosApp` (`Unidad`, `TipoAtencion`, `SubAtencion`, `ActividadServicio`, `AreaApoyo`) | tests de catálogos | Implementado | — |
| RF-005 | Períodos con inicio, término, estado y días computables | `configurarMetasApp/models.py` (`Periodo`, `dias_*`) | tests de metas | Implementado | — |
| RF-006 | Ponderaciones por ítem, suma válida | `ItemMeta.ponderacion`; `views._guardar_periodo` exige 100% | tests de metas | Implementado | — |
| RF-007 | Metas, umbral mínimo, máximo computable y reglas del semáforo, **versionadas** | `Periodo` (`umbral_minimo_cumplimiento`, `maximo_computable`, `semaforo_*`), `ItemMeta.meta` | tests de metas/desempeño | Parcial | No hay tabla/versión histórica de parámetros; solo auditoría de cambios y `fecha_cierre`/`permite_edicion` declarados |
| RF-008 | Ficha personal y consulta de **períodos anteriores** | `ficha_desempeno/views.py` (`vista_ficha_personal`) | tests de desempeño | Parcial | Usa `periodo_vigente()`; no hay selector ni consulta de períodos históricos |
| RF-009 | Registrar actividades (fecha, actividad, acción, contacto, teléfono, ítem, agenda) | `ficha_desempeno.Actividad` + CRUD; `ActividadesApp.Actividad` + evidencias | tests de actividades | Implementado | Dos flujos paralelos (`/actividades/` y `/actividades-app/`) |
| RF-010 | Validar campos de actividad | `ficha_desempeno/forms.py`; `ActividadesApp/forms.py` | tests | Implementado | — |
| RF-011 | Código único e inmutable de actividad | `Actividad.codigo` (`ACT-`), `ActividadesApp.Actividad.codigo_evidencia` (`EVD-`) | tests | Implementado | Dos prefijos para actividades; no unificados |
| RF-012 | Asociar evidencia a actividad por código | `ActividadesApp.EvidenciaActividad` (ruta por `codigo_evidencia`); `Evidencia` general | tests de evidencias | Parcial | `Evidencia` general se vincula a `Compromiso`, no a la actividad de `ficha_desempeno` |
| RF-013 | Verificador aprueba/rechaza/solicita corrección con observación | `evidenciasApp.validar_evidencia`; `ActividadesApp.VerificacionActividad` (modelo) | tests de evidencias | Parcial | `ActividadesApp` **no tiene vista/URL de verificación**; el modelo `VerificacionActividad` queda sin uso |
| RF-014 | Solo la evidencia aprobada aporta al avance | `ficha_desempeno.views.vista_registrar_actividad` incrementa al registrar; `ActividadesApp` no actualiza avance al aprobar | tests de desempeño | **Brecha** | El avance se suma sin validación; una evidencia rechazada no se descuenta. `ActividadesApp` no conecta aprobación → avance |
| RF-015 | Atención social, máximo 3 gestiones | `atencion_social/models.py` (`limite_alcanzado`), `views.py` | tests de atención social | Implementado | — |
| RF-016 | Crear compromisos futuros | `agenda_colectiva` | tests de agenda | Implementado | — |
| RF-017 | Asignar compromiso con solicitante, territorio, responsable, área y fecha; impedir sin responsable/fecha | `Compromiso` + `CompromisoForm` | tests de agenda | Parcial | `responsable` es `null=True, blank=True` y el formulario no lo exige; `area_apoyo` también es opcional |
| RF-018 | Transiciones controladas con historial | `agenda_colectiva/views.vista_cambiar_estado`; `CompromisoAvance`; auditoría old/new | tests de agenda | Implementado | — |
| RF-019 | Próximos a vencer, vencidos y realizados fuera de plazo | `_contexto_tubo`, `Compromiso.esta_vencido` | tests de agenda | Parcial | No hay métrica de “realizado fuera de plazo” |
| RF-020 | Cerrar compromiso validado actualiza el ítem una sola vez | `ficha_desempeno` crea `Compromiso` al registrar actividad | tests de desempeño | **Brecha** | Relación solo unidireccional desempeño → agenda; cerrar el compromiso no actualiza el ítem y no hay control de doble conteo |
| RF-021 | Resumen colectivo por funcionario/estado | `agenda_colectiva/views.vista_resumen_colectivo` | tests de agenda | Implementado | — |
| RF-022 | Calcular avance por ítem/funcionario/delegación/período; recalcular al validar/anular | `Funcionario.avance_actual`, `ItemDesempeno.avance`; `F('avance') + cantidad` | tests de desempeño | Parcial | Se incrementa al registrar, no al validar; no hay anulación/decremento ni filtro por período |
| RF-023 | Porcentaje de cumplimiento | `ficha_desempeno/views._cumplimiento_ponderado` | tests de desempeño | Implementado | — |
| RF-024 | Cumplimiento ponderado con máximo configurable | `_cumplimiento_ponderado` + `Periodo.maximo_computable` | tests de desempeño | Implementado | — |
| RF-025 | Incentivos/penalizaciones parametrizables con motivo, valor, responsable y efecto | `ficha_desempeno.Reconocimiento` (tipo, motivo, registrado_por) | tests de desempeño | Parcial | No tiene `valor` ni efecto en el cálculo; no hay parametrización |
| RF-026 | Meta esperada al día desde días transcurridos/totales | `_calcular_desempeno_comun`; fechas de `Periodo` | tests de desempeño | Implementado | — |
| RF-027 | Semáforo verde ≥ esperado; ámbar ≥ 60% del esperado; rojo < 60% | `configurarMetasApp/services.color_semaforo` | tests de desempeño | Parcial | Compara contra umbrales **absolutos** `semaforo_verde`/`semaforo_ambar` (80/60), **no** contra `esperado_hoy`; el criterio del PDF no se cumple |
| RF-028 | Tablero personal con metas, avance, cumplimiento, ponderación, evidencias y compromisos; filtrar por período | `ficha_desempeno/views.vista_mi_tablero` | tests de desempeño | Parcial | Usa el período vigente; no hay filtro por período |
| RF-029 | Tablero de delegación consolidado | `ficha_desempeno/views.vista_tablero_delegacion` | tests de desempeño | Implementado | — |
| RF-030 | Último ingreso, días sin ingreso, cantidad y promedio diario | `vista_ficha_personal` (`ultimo_ingreso`, `dias_sin_ingresar`, `total_registros`, `promedio_diario`) | tests de desempeño | Parcial | Solo cuenta actividades de `ficha_desempeno`; no incluye `ActividadesApp` ni atención ciudadana |
| RF-031 | Vista global por **cargos**, funcionarios, metas y cifras | `ficha_desempeno/views.vista_global` | tests de desempeño | Parcial | Agrupa por **rol**, no por cargo; no hay catálogo de cargos |
| RF-032 | Buscar/filtrar por delegación, área, funcionario, cargo, período, ítem, estado y fechas | `reportesApp.views.buscar_global` (texto) + `?q=` por listado | tests de reportes | Parcial | La búsqueda global es textual; no cubre todos los filtros ni rangos de fechas de forma transversal |
| RF-033 | Informes exportables con filtros y encabezados | `reportesApp.views.exportar_reporte_excel`, `exportar_reporte_pdf` | tests de reportes | Implementado | — |
| RF-034 | Trabajo simultáneo sin sobrescritura | `sgr_project/versioning.VersionedModel` | tests de agenda | Parcial | Solo `Compromiso` tiene bloqueo optimista; el resto de modelos no |
| RF-035 | Comentarios/observaciones asociados a registros | `auditoriaApp.Comentario` (GenericFK), `agregar_comentario` | tests de auditoría | Parcial | La UI de comentarios está en ficha de desempeño; no es transversal a todos los registros |
| RF-036 | Trazabilidad de altas, modificaciones, validaciones, estados y parámetros | `auditoriaApp.signals` + `registrar_evento` | tests de auditoría | Parcial | `AUDITED_APPS` no incluye `ActividadesApp`, `catalogosApp`, `correspondenciaApp`, `calendarioApp` ni `calificacionesApp`; `ActividadesApp` no llama `registrar_evento` |
| RF-037 | Alertas por vencimiento, evidencia pendiente, ausencia y avance bajo umbral | `auditoriaApp.Alerta`, `generar_alertas`, `/auditoria/alertas/` | tests de auditoría | Parcial | El comando existe, pero no hay scheduler/cron que lo ejecute; las alertas no se generan solas |
| RF-038 | Versionar parámetros y conservar vigencia histórica | `Periodo.fecha_cierre/cerrado_por/permite_edicion` (declarados), auditoría | tests de metas | Parcial | `permite_edicion` no se usa; `editar_periodo` no bloquea períodos cerrados; no hay versión histórica de metas/ponderadores |

## 4. Matriz de trazabilidad RNF

| ID | Atributo | Implementación / evidencia | Estado | Brecha o riesgo |
|---|---|---|---|---|
| RNF-001 | Disponibilidad 99,5% | EC2 + `sgr.service`; sin monitor de uptime ni registro de indisponibilidades | Parcial | No hay métrica ni alerta de disponibilidad |
| RNF-002 | Respuesta ≤ 2 s (tableros ≤ 5 s) | `docs/pruebas-estres-sgr.md`, Locust; 0% errores en EC2 | Parcial | No hay medición continua ni SLA en producción |
| RNF-003 | Concurrencia sin pérdida/duplicación | `VersionedModel` solo en `Compromiso`; transacciones en algunas vistas | Parcial | Sin bloqueo optimista generalizado |
| RNF-004 | Autenticación individual; MFA recomendado | `loginApp` (usuario/correo, OTP, bloqueo); sin MFA/directorio | Parcial | MFA no implementado |
| RNF-005 | Autorización por rol/delegación/función; mínimo privilegio | `role_permission_required`, `capability_required`, `aplicar_filtro_delegacion` | Parcial | `ActividadesApp` autoriza por **nombre de rol**; `api_tubo`/`api_subir_evidencia` no validan todos los permisos |
| RNF-006 | Confidencialidad; comunicaciones cifradas | Fernet en reposo; **HTTP sin TLS** | **Brecha** | La sesión y los datos viajan en claro; no hay HTTPS válido sin dominio |
| RNF-007 | Integridad de formatos, relaciones, duplicados y concurrencia | Validadores, FKs, `unique_together`, Pillow | Parcial | El constraint condicional de período activo **no se crea en MariaDB** (`models.W036`); sin antivirus/checksum |
| RNF-008 | Auditoría con usuario, fecha, origen, acción, valor anterior/nuevo; protegida | `RegistroAuditoria` + señales; admin read-only | Parcial | Cobertura incompleta por app; `ActividadesApp` no audita |
| RNF-009 | Privacidad, minimización, retención/eliminación | Cifrado Fernet; máscaras en reportes | Parcial | `exportar_cuentas` exporta RUT y correo **sin enmascarar**; no hay política de retención/eliminación |
| RNF-010 | Respaldo automatizado (RPO 24h/RTO 4h) | Solo `mysqldump` manual en el flujo de despliegue | **Brecha** | No hay cron/backup automático ni pruebas de restauración |
| RNF-011 | Usabilidad: etiquetas, validación contextual, filtros | Bootstrap 5, modales, mensajes, validadores | Implementado | Falta prueba formal de usabilidad |
| RNF-012 | Accesibilidad: teclado, contraste, alt | Sin evidencia específica | No verificable | No hay pruebas ni auditoría de accesibilidad |
| RNF-013 | Compatibilidad Chrome/Edge, escritorio/móvil | Bootstrap responsivo; sin pruebas de navegador | Parcial | No hay matriz de compatibilidad ejecutada |
| RNF-014 | Escalabilidad sin rediseño | Apps modulares y catálogos configurables | Parcial | Sin pruebas de carga/escala más allá de Locust básico |
| RNF-015 | Mantenibilidad: parámetros sin cambiar código | `Periodo`, `ItemMeta`, catálogos, roles | Parcial | Algunas reglas siguen en código (semáforo, topes, validaciones) |
| RNF-016 | Interoperabilidad; exportación estructurada | API JSON, Excel, PDF | Implementado | — |
| RNF-017 | Gestión de evidencias: formatos, tamaño, antivirus, metadatos, retención | `EvidenciaUploadForm` (Pillow, 1.5 MB), `ActividadesApp` (extensiones) | Parcial | Sin antivirus, retención ni eliminación segura; nombres de archivo generados, pero MEDIA no tiene control de acceso |
| RNF-018 | Monitoreo: métricas y alertas de errores/capacidad | Logging con `RedactFilter`; `Alerta` operativa | Parcial | Sin métricas de infraestructura, uptime, CPU/memoria ni integración CloudWatch |

## 4.1 Matriz de reglas operativas (`Nuevo Requerimiento.pdf`)

| Regla | Implementación en código | Estado | Brecha |
|---|---|---|---|
| Máx. **7 actividades por día** | `ActividadesApp` y `ficha_desempeno` no cuentan actividades del día | **Brecha** | Se pueden cargar más de 7; no hay bloqueo ni advertencia |
| Cierre semanal (no cargar la semana anterior después del martes) | No hay validación por semana | **Brecha** | Se pueden registrar fechas pasadas dentro del período |
| Nombre y teléfono del usuario obligatorios para puntuar | `ActividadesApp` los exige; `ficha_desempeno.Actividad` no tiene contacto/teléfono | Parcial | El flujo `/actividades/` no captura contacto/teléfono |
| No acumular gestiones de la semana | No hay control de lote/semana | **Brecha** | Sin bloqueo |
| Coordinaciones/invitaciones no puntúan; solo la acción realizada | No hay clasificación “coordinación vs acción” | **Brecha** | Todo registro puede sumar |
| Tope **120% por ítem** | `Periodo.maximo_computable` global (default 150%) | Parcial | No hay tope por ítem al 120% |
| Felicitaciones con respaldo formal y reportadas por el delegado | `Reconocimiento` (tipo/motivo/registrado_por) | **Brecha** | Sin flujo de respaldo, aprobación ni valor |
| Días libres/vacaciones para ajustar metas | Sin modelo de ausencias/ajustes | **Brecha** | No se ajustan metas por ausencia |
| Puntaje de equipo equilibrado | Cálculo individual | **Brecha** | No hay consolidación de equipo ni equilibrio |

## 5. Matriz de riesgos

Escala: probabilidad e impacto 1–5; nivel = probabilidad × impacto.
Crítico ≥ 20; Alto 12–19; Medio 6–11; Bajo ≤ 5.

| ID | Riesgo | RF/RNF | Prob. | Impacto | Nivel | Mitigación | Prioridad |
|---|---|---|---:|---:|---:|---|---|
| R-01 | El avance se incrementa sin evidencia aprobada; rechazos no descuentan y `ActividadesApp` no conecta aprobación → avance | RF-014, RF-022 | 5 | 5 | **25 Crítico** | Mover el incremento a la transición “Aprobada”; registrar/actualizar avance de forma idempotente; descontar al rechazar/anular | P1 |
| R-02 | Semáforo compara contra 80/60 absolutos, no contra la meta esperada; colores y decisiones erróneas | RF-027 | 5 | 4 | **20 Crítico** | Calcular `verde = esperado_hoy`, `ambar = 0.6 * esperado_hoy`; dejar los umbrales como override explícito | P1 |
| R-03 | Relación agenda ↔ medición incompleta; doble conteo o indicadores que no reflejan compromisos cerrados | RF-020, RF-022 | 4 | 4 | **16 Alto** | Vincular `Compromiso` con `ItemDesempeno`/`ItemMeta`; actualizar una sola vez al cerrar; idempotencia | P1 |
| R-04 | Evidencias de `ActividadesApp` quedan pendientes para siempre: no hay vista/URL de verificación | RF-013, RF-014 | 4 | 4 | **16 Alto** | Crear vista/acción de verificación (aprobar/rechazar/corrección) y usar `VerificacionActividad` | P1 |
| R-05 | Compromisos sin responsable; no se puede exigir continuidad | RF-017 | 4 | 3 | **12 Alto** | Hacer `responsable` obligatorio en modelo/formulario (salvo borrador explícito) | P2 |
| R-06 | No se pueden consultar períodos históricos en ficha/tablero; se pierde trazabilidad de resultados | RF-008, RF-028 | 4 | 3 | **12 Alto** | Selector de período y consultas por `Periodo`; conservar versión de parámetros | P2 |
| R-07 | Auditoría incompleta: apps fuera de `AUDITED_APPS` y `ActividadesApp` sin eventos | RF-036, RNF-008 | 4 | 4 | **16 Alto** | Incorporar apps al set auditado o llamar `registrar_evento` en cada vista crítica | P1 |
| R-08 | Sin respaldo automático ni prueba de restauración; pérdida de datos | RNF-010 | 3 | 5 | **15 Alto** | Cron diario `mysqldump`, retención, prueba de restore y documentación RPO/RTO | P1 |
| R-09 | HTTP en claro: sesión, credenciales y datos expuestos en tránsito | RNF-006 | 4 | 4 | **16 Alto** | Dominio + TLS (Nginx/Certbot) o túnel/VPN; cookies `Secure`; evitar HTTP público | P1 |
| R-10 | Exportación de cuentas con RUT/correo sin enmascarar | RNF-009, RF-002 | 3 | 4 | **12 Alto** | Reutilizar `_enmascarar_rut`/`_enmascarar_telefono`; excluir correo o enmascararlo | P2 |
| R-11 | Brechas de autorización en API y `ActividadesApp` por nombre de rol | RNF-005 | 3 | 4 | **12 Alto** | `api_permission_required('agenda.view'/'evidencias.create'/'evidencias.edit')`; usar permisos/capacidades en `ActividadesApp` | P1 |
| R-12 | Períodos cerrados editables; `permite_edicion` no se usa; sin versión histórica de parámetros | RF-038, RN-013 | 3 | 4 | **12 Alto** | Bloquear `editar_periodo` si `estado=Cerrado` y `permite_edicion=False`; auditar reapertura; versionar metas/ponderadores | P1 |
| R-13 | Concurrencia solo protegida en `Compromiso`; el resto puede sobrescribir | RF-034, RNF-003 | 3 | 4 | **12 Alto** | Extender `VersionedModel` a entidades editables o usar `select_for_update`/transacciones | P2 |
| R-14 | Evidencias sin antivirus, retención ni control de acceso a MEDIA | RNF-017 | 3 | 4 | **12 Alto** | Validación de contenido, cuarentena/antivirus, servir MEDIA autenticado, retención/eliminación | P2 |
| R-15 | Sin monitoreo de disponibilidad/errores/capacidad | RNF-001, RNF-018 | 3 | 3 | **9 Medio** | Uptime check, healthcheck, logs centralizados, alertas de CPU/memoria | P2 |
| R-16 | Documentación contradice el código: `/admin/` sigue existiendo y la matriz dice que no | RF-036, RNF-008 | 5 | 2 | **10 Medio** | Corregir docs/matriz; decidir si se elimina `/admin/` o se documenta como técnico | P2 |
| R-17 | Dos códigos de actividad (`ACT-` y `EVD-`) y dos flujos de registro | RF-011, RF-012 | 3 | 2 | **6 Medio** | Unificar flujo/código o documentar la separación y su trazabilidad | P3 |
| R-18 | No existe catálogo de cargos; vista global agrupa por rol | RF-003, RF-031 | 4 | 3 | **12 Alto** | Crear `Cargo`/`Funcion` o mapear formalmente rol→cargo y ajustar la vista global | P2 |
| R-19 | Sin tope de 7 actividades/día ni cierre semanal; se pueden inflar o cargar semanas pasadas | Reglas operativas | 4 | 4 | **16 Alto** | Validar fecha dentro de la semana y contar actividades del día por funcionario | P1 |
| R-20 | Sin tope de 120% por ítem; el tope global 150% permite sobrepuntaje | Reglas operativas, RF-024 | 4 | 3 | **12 Alto** | Agregar `maximo_item`/tope 120% por `ItemDesempeno` | P2 |
| R-21 | Sin registro de ausencias/vacaciones para ajustar metas | Reglas operativas, RF-026 | 3 | 3 | **9 Medio** | Modelo de ausencias y ajuste de días/meta del período | P2 |
| R-22 | Felicitaciones sin respaldo/aprobación ni valor; pueden sumar sin control | RF-025, reglas operativas | 3 | 3 | **9 Medio** | Flujo de solicitud → respaldo → aprobación del delegado → valor auditado | P2 |

## 6. Requisitos faltantes o parciales (priorizados)

| Prioridad | Requisito | Qué falta exactamente | Evidencia en código |
|---|---|---|---|
| P1 | RF-014 | Avance solo con evidencia aprobada; descuento al rechazar; integración `ActividadesApp` | `ficha_desempeno/views.py` incrementa en registro; `ActividadesApp` no actualiza avance |
| P1 | RF-020 | Actualización del ítem al cerrar un compromiso, una sola vez | Solo existe el flujo inverso (actividad → compromiso) |
| P1 | RF-013 | Vista/URL de verificación de `ActividadesApp` | `ActividadesApp/urls.py` solo lista/crear; `VerificacionActividad` sin uso |
| P1 | RF-027 | Semáforo contra `esperado_hoy` | `configurarMetasApp/services.color_semaforo` usa 80/60 |
| P1 | RNF-006 | TLS/HTTPS | `http://<host_produccion>`, `usesCleartextTraffic=true` en la app |
| P1 | RNF-010 | Backup automático + restore probado | Solo `mysqldump` manual documentado |
| P1 | RF-036/RNF-008 | Auditoría en todas las apps críticas | `AUDITED_APPS` incompleto; `ActividadesApp` sin `registrar_evento` |
| P1 | RF-038/RN-013 | Bloqueo real de períodos cerrados y versión de parámetros | `permite_edicion`/`fecha_cierre` declarados pero no usados; `editar_periodo` sin guard |
| P1 | Regla 7/día + cierre semanal | Conteo diario y validación de semana | No existe en `ficha_desempeno` ni `ActividadesApp` |
| P2 | Regla tope 120% por ítem | Tope por `ItemDesempeno` | Solo `Periodo.maximo_computable` global (150%) |
| P2 | Regla ausencias/vacaciones | Modelo de ausencias y ajuste de meta | Sin implementación |
| P2 | Regla felicitaciones con respaldo | Flujo solicitud → respaldo → delegado → valor | `Reconocimiento` sin flujo ni valor |
| P2 | RF-002 | UI multirol | `CuentaForm.save` borra roles distintos |
| P2 | RF-003 | Catálogo de cargos/funciones | `Funcionario.cargo` es texto libre |
| P2 | RF-008/RF-028 | Selector de período histórico | `periodo_vigente()` fijo |
| P2 | RF-017 | Responsable obligatorio | `responsable` nullable y formulario no requerido |
| P2 | RF-025 | Valor/efecto de incentivos y penalizaciones | `Reconocimiento` sin `valor` ni cálculo |
| P2 | RF-030 | Actividad reciente de todos los flujos | Solo cuenta `ficha_desempeno.Actividad` |
| P2 | RF-031 | Agrupación por cargo | `vista_global` agrupa por rol |
| P2 | RF-032 | Filtros multidimensionales y rango de fechas | Búsqueda global textual |
| P2 | RNF-009 | Exportación de cuentas enmascarada | `exportar_cuentas` sin máscara |
| P2 | RNF-017 | Antivirus/retención/acceso a MEDIA | Sin implementación |
| P3 | RF-034 | Bloqueo optimista general | Solo `Compromiso` |
| P3 | RF-035 | Comentarios transversales | UI solo en ficha de desempeño |
| P3 | RF-037 | Alertas programadas | `generar_alertas` sin cron/scheduler |
| P3 | RNF-012/RNF-013 | Accesibilidad/compatibilidad probadas | Sin evidencia |

## 7. Contradicciones documento ↔ código

| Documento | Afirmación | Código real | Riesgo |
|---|---|---|---|
| `docs/Matriz-Trazabilidad.md` | `sgr_project/urls.py` “sin `admin/`”; test `test_django_admin_is_disabled` | `path('admin/', admin.site.urls)`; test existente es `test_django_admin_login_is_public_and_rate_limited` (espera 200) | Documento de evaluación falso; superficie `/admin/` sigue expuesta |
| `docs/Documento-Tecnico-Sumativa3.md` | “Django Admin eliminado; `/admin/` ya no existe” | `/admin/` sigue en `urls.py` y responde | Contradicción directa |
| `docs/Documento-Tecnico-Sumativa3.md` | Evidencias de escritorio aceptan fotos/documentos | `EvidenciaUploadForm` solo imágenes (1.5 MB) | Requisito/documentación desactualizada |
| `docs/Documento-Tecnico-Sumativa3.md` | `Compromiso → ItemMeta` (área de apoyo) | `Compromiso.area_apoyo` → `catalogosApp.AreaApoyo` | Modelo/documentación desactualizados |
| `docs/Matriz-Trazabilidad.md` | RF-013/014 implementados con `validar_evidencia` | Existe validación general, pero no controla el avance ni cubre `ActividadesApp` | Marca como cumplido algo que no cumple el criterio |
| `docs/Matriz-Trazabilidad.md` | RF-027 “semáforo contra meta esperada” | `color_semaforo` usa 80/60 absolutos | Criterio no cumplido |
| `NOTAS.md` | `dashboardApp` existe; `Compromiso → Funcionario`; rebalanceo de ponderaciones | No existe `dashboardApp`; `Compromiso → User`; suma 100 sin rebalanceo | Documentación histórica mezclada con estado actual |
| `NOTAS.md` | “Flujo simplificado sin OTP” | El OTP sigue para verificación legacy y cambio de contraseña; las cuentas nuevas nacen verificadas | Simplificación excesiva |

## 8. Plan mínimo para cerrar brechas P1

1. **RF-014/RF-022:** mover el incremento de avance a la aprobación de evidencia; idempotencia
   por actividad; descontar al rechazar/anular.
2. **RF-020:** agregar `ItemDesempeno`/`ItemMeta` al `Compromiso` y actualizar una sola vez al
   pasar a “Realizado” con evidencia aprobada.
3. **RF-013:** crear vista/acción de verificación de `ActividadesApp` y usar
   `VerificacionActividad`.
4. **RF-027:** calcular el semáforo contra `esperado_hoy` (verde ≥ esperado; ámbar ≥ 60% del
   esperado; rojo < 60%), dejando los umbrales como override.
5. **RF-036/RNF-008:** incorporar `ActividadesApp`, `catalogosApp`, `correspondenciaApp`,
   `calendarioApp` y `calificacionesApp` a la auditoría; registrar eventos en `ActividadesApp`.
6. **RF-038/RN-013:** bloquear edición de períodos cerrados salvo `permite_edicion` + auditoría;
   versionar metas/ponderadores.
7. **RNF-006:** TLS/HTTPS o túnel; cookies `Secure`; no exponer HTTP público.
8. **RNF-010:** cron de `mysqldump`, retención y prueba de restauración.

## 9. Referencias

- Lógica del Programa
- Modelo de Datos
- Conexiones
- apiApp
- appMovilSgr
- Confección Completa del Proyecto
- `docs/Matriz-Trazabilidad.md` (del repo; se auditó y se corrigió en esta nota)
- `Guia_Proyecto_Software_SGR_Alumnos.pdf`
- `Requisitos_Segunda_Evaluacion_SGR.pdf`
- `Nuevo Requerimiento.pdf`
