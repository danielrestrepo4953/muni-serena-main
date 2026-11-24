---
title: Puntos Clave
tags:
  - sgr
  - resumen
  - aprobacion
type: documento
---

# Puntos Clave

Aprobación de cada punto del sistema contra los **RF** (38 funcionales) y **RNF**
(18 no funcionales) de la guía SGR, más los puntos de las auditorías
([[../docs/Auditoria-RF-RNF|Auditoría RF/RNF]], [[../docs/Auditoria-Inicial|Auditoría inicial]],
[[../docs/Auditoria-Seguridad|Auditoría de seguridad]] y [[../docs/auditoria-eval3|Pauta Sumativa 3]]).

## Cómo leer la aprobación

| Aprobación | Significado |
|---|---|
| ✅ **Aprobado** | El criterio principal está en código y tiene prueba o evidencia. |
| 🟡 **Parcial** | Existe una parte, pero falta un criterio de aceptación o una ruta de uso. |
| ❌ **Brecha** | No está implementado o contradice el requisito. |
| ⚪ **No verificable** | Hay código, pero no evidencia de prueba u operación. |

**Resumen:** RF 24/38 aprobados (63 %), 14 parciales, 0 brechas.
RNF 2/18 aprobados (11 %), 13 parciales, 2 brechas, 1 no verificable.
La aprobación global del sistema es **🟡 Parcial** hasta cerrar las brechas P1 de la auditoría.

> Matriz revisada contra `main` (13df6ca + integración 2026-11-16). La auditoría detallada
> de `docs/Auditoria-RF-RNF.md` corresponde al commit `d20b63e` y se conserva como histórico.

## Backend y arquitectura

- Django 5.2, Bootstrap 5 local, MySQL en producción — ✅ Aprobado (RNF-011, RNF-016).
- Relación central [[usuariosCRUDApp]] → [[rolCRUDApp]] y → [[gestion_institucional]] — 🟡 Parcial (RF-002, RF-003: UI de un solo rol y cargo como texto libre).
- [[agenda_colectiva]] ligado a [[gestion_institucional]] y [[ficha_desempeno]] — 🟡 Parcial (RF-020: relación solo unidireccional).
- [[atencion_social]] con máximo 3 etapas por caso — ✅ Aprobado (RF-015).
- Seguridad y OTP en [[loginApp]] — 🟡 Parcial (RNF-004, RNF-005: sin MFA y autorización por nombre de rol en `ActividadesApp`).
- Reglas de negocio en [[Modelo de Datos]] — 🟡 Parcial (ver reglas operativas).

## Puntos de la auditoría de funcionamiento

| Punto | Aprobación | RF/RNF | Brecha o riesgo |
|---|---|---|---|
| Username = nombre + apellido paterno, incremental y único | ✅ Aprobado | RF-002 | — |
| Cuenta congelada durante recuperación de contraseña | ✅ Aprobado | Pauta 2.x | Recuperación con OTP de 6 dígitos + enlace de un solo uso. |
| OTP de recuperación (código al correo) | ✅ Aprobado | Pauta 2.x | Reincorporado en web, API y app Android. |
| Compromiso inmutable tras creación; fecha mínima +3 días | 🟡 Parcial | RF-017, RF-018 | `responsable` opcional; `area_apoyo` opcional. |
| Cambios de etapa con historial (arrastre libre en el kanban) | ✅ Aprobado | RF-018 | — |
| Actividad de desempeño se refleja en el tubo como "Realizado" | ✅ Aprobado | RF-020 | El cierre crea/reutiliza la actividad; el avance se aplica al aprobarla. |
| Evidencias: solo fotografías, máximo 1.5 MB | 🟡 Parcial | RNF-017 | Sin antivirus, retención ni control de acceso a MEDIA. |
| Delegado hacia arriba puede reasignar compromisos | 🟡 Parcial | RNF-005 | Autorización por nombre de rol en `ActividadesApp`. |
| Tubo de cartas con plazo de 15 días | ✅ Aprobado | RF-033, RNF-016 | — |
| Calendario trimestral: arrastre de compromisos | 🟡 Parcial | RF-019 | Sin métrica de "realizado fuera de plazo". |

## Requisitos funcionales (RF-001 a RF-038)

| ID | Requisito | Aprobación | Brecha o riesgo |
|---|---|---|---|
| RF-001 | Administrar delegaciones (crear, modificar, activar, desactivar) | ✅ Aprobado | — |
| RF-002 | Usuarios con estado, cargo, delegación y **uno o más roles** | 🟡 Parcial | La UI asigna un solo rol y borra los demás; el modelo soporta varios. |
| RF-003 | Cargos y funciones/ítems medidos | ✅ Aprobado | Catálogo `Cargo` en `catalogosApp` y `Funcionario.cargo_ref`. |
| RF-004 | Catálogo de actividades, servicios, tipos/subtipos por área | ✅ Aprobado | — |
| RF-005 | Períodos con inicio, término, estado y días computables | ✅ Aprobado | — |
| RF-006 | Ponderaciones por ítem, suma válida (100 %) | ✅ Aprobado | — |
| RF-007 | Metas, umbral mínimo, máximo computable y reglas del semáforo, **versionadas** | 🟡 Parcial | Sin versión histórica de parámetros. |
| RF-008 | Ficha personal y consulta de **períodos anteriores** | ✅ Aprobado | Historial de períodos en la ficha (`historial_periodos`). |
| RF-009 | Registrar actividades (fecha, actividad, acción, contacto, teléfono, ítem, agenda) | ✅ Aprobado | Dos flujos paralelos (`/actividades/` y `/actividades-app/`). |
| RF-010 | Validar campos de actividad | ✅ Aprobado | — |
| RF-011 | Código único e inmutable de actividad | ✅ Aprobado | Dos prefijos (`ACT-` y `EVD-`) no unificados. |
| RF-012 | Asociar evidencia a actividad por código | 🟡 Parcial | `Evidencia` general se vincula a `Compromiso`, no a la actividad. |
| RF-013 | Verificador aprueba/rechaza/solicita corrección con observación | ✅ Aprobado | `ActividadesApp.verificar_actividad` + `VerificacionActividad`. |
| RF-014 | Solo la evidencia aprobada aporta al avance | ✅ Aprobado | `avance_aplicado`; aprobar exige evidencia y rechazar revierte. |
| RF-015 | Atención social, máximo 3 gestiones | ✅ Aprobado | — |
| RF-016 | Crear compromisos futuros | ✅ Aprobado | — |
| RF-017 | Asignar compromiso con solicitante, territorio, responsable, área y fecha | 🟡 Parcial | `responsable` y `area_apoyo` son opcionales. |
| RF-018 | Transiciones controladas con historial | ✅ Aprobado | — |
| RF-019 | Próximos a vencer, vencidos y realizados fuera de plazo | 🟡 Parcial | Sin métrica de "realizado fuera de plazo". |
| RF-020 | Cerrar compromiso validado actualiza el ítem una sola vez | ✅ Aprobado | Cierre crea/reutiliza la actividad; el ítem se actualiza al aprobarla una sola vez. |
| RF-021 | Resumen colectivo por funcionario/estado | ✅ Aprobado | — |
| RF-022 | Calcular avance y recalcular al validar/anular | 🟡 Parcial | Incrementa al registrar; sin anulación/decremento ni filtro por período. |
| RF-023 | Porcentaje de cumplimiento | ✅ Aprobado | — |
| RF-024 | Cumplimiento ponderado con máximo configurable | ✅ Aprobado | — |
| RF-025 | Incentivos/penalizaciones parametizables con motivo, valor, responsable y efecto | 🟡 Parcial | Sin `valor` ni efecto en el cálculo. |
| RF-026 | Meta esperada al día desde días transcurridos/totales | ✅ Aprobado | — |
| RF-027 | Semáforo verde ≥ esperado; ámbar ≥ 60 % del esperado; rojo < 60 % | 🟡 Parcial | Compara contra umbrales absolutos 80/60, no contra `esperado_hoy`. |
| RF-028 | Tablero personal con metas, avance, cumplimiento y compromisos; filtrar por período | ✅ Aprobado | Selector de períodos pasados en el tablero personal. |
| RF-029 | Tablero de delegación consolidado | ✅ Aprobado | Indicadores globales y filtros por delegación. |
| RF-030 | Último ingreso, días sin ingreso, cantidad y promedio diario | ✅ Aprobado | Indicadores en la ficha personal. |
| RF-031 | Vista global por **cargos**, funcionarios, metas y cifras | 🟡 Parcial | Agrupa por rol, no por cargo. |
| RF-032 | Buscar/filtrar por delegación, área, funcionario, cargo, período, ítem, estado y fechas | 🟡 Parcial | Búsqueda global inteligente por nombre, RUT y código; faltan filtros combinados y rango de fechas. |
| RF-033 | Informes exportables con filtros y encabezados | ✅ Aprobado | — |
| RF-034 | Trabajo simultáneo sin sobrescritura | 🟡 Parcial | Solo `Compromiso` tiene bloqueo optimista. |
| RF-035 | Comentarios/observaciones asociados a registros | 🟡 Parcial | UI solo en ficha de desempeño; no transversal. |
| RF-036 | Trazabilidad de altas, modificaciones, validaciones, estados y parámetros | 🟡 Parcial | `AUDITED_APPS` incompleto; `ActividadesApp` no audita. |
| RF-037 | Alertas por vencimiento, evidencia pendiente, ausencia y avance bajo umbral | 🟡 Parcial | `generar_alertas` sin cron/scheduler. |
| RF-038 | Versionar parámetros y conservar vigencia histórica | 🟡 Parcial | `permite_edicion` no se usa; no hay versión histórica. |

## Requisitos no funcionales (RNF-001 a RNF-018)

| ID | Atributo | Aprobación | Brecha o riesgo |
|---|---|---|---|
| RNF-001 | Disponibilidad 99,5 % | 🟡 Parcial | Sin monitor de uptime ni registro de indisponibilidades. |
| RNF-002 | Respuesta ≤ 2 s (tableros ≤ 5 s) | 🟡 Parcial | Sin medición continua ni SLA en producción. |
| RNF-003 | Concurrencia sin pérdida/duplicación | 🟡 Parcial | Bloqueo optimista solo en `Compromiso`. |
| RNF-004 | Autenticación individual; MFA recomendado | 🟡 Parcial | MFA no implementado. |
| RNF-005 | Autorización por rol/delegación/función; mínimo privilegio | 🟡 Parcial | `ActividadesApp` autoriza por nombre de rol; API sin todos los permisos. |
| RNF-006 | Confidencialidad; comunicaciones cifradas | ❌ **Brecha** | HTTP sin TLS; sesión y datos viajan en claro. |
| RNF-007 | Integridad de formatos, relaciones, duplicados y concurrencia | 🟡 Parcial | Constraint condicional de período activo no se crea en MariaDB. |
| RNF-008 | Auditoría con usuario, fecha, origen, acción y valores antiguo/nuevo | 🟡 Parcial | Cobertura incompleta por app; `ActividadesApp` no audita. |
| RNF-009 | Privacidad, minimización y retención/eliminación | 🟡 Parcial | `exportar_cuentas` sin enmascarar RUT/correo; sin política de retención. |
| RNF-010 | Respaldo automatizado (RPO 24 h / RTO 4 h) | ❌ **Brecha** | Solo `mysqldump` manual; sin restore probado. |
| RNF-011 | Usabilidad: etiquetas, validación contextual, filtros | ✅ Aprobado | Falta prueba formal de usabilidad. |
| RNF-012 | Accesibilidad: teclado, contraste, alt | ⚪ No verificable | Sin pruebas ni auditoría de accesibilidad. |
| RNF-013 | Compatibilidad Chrome/Edge, escritorio/móvil | 🟡 Parcial | Sin matriz de compatibilidad ejecutada. |
| RNF-014 | Escalabilidad sin rediseño | 🟡 Parcial | Sin pruebas de carga más allá de Locust básico. |
| RNF-015 | Mantenibilidad: parámetros sin cambiar código | 🟡 Parcial | Algunas reglas siguen en código (semáforo, topes). |
| RNF-016 | Interoperabilidad; exportación estructurada | ✅ Aprobado | — |
| RNF-017 | Gestión de evidencias: formatos, tamaño, antivirus, metadatos, retención | 🟡 Parcial | Sin antivirus, retención ni acceso autenticado a MEDIA. |
| RNF-018 | Monitoreo: métricas y alertas de errores/capacidad | 🟡 Parcial | Sin métricas de infraestructura ni CloudWatch. |

## Reglas operativas (Nuevo Requerimiento)

| Regla | Aprobación | Brecha |
|---|---|---|
| Máximo 7 actividades por día | ❌ Brecha | No hay conteo ni bloqueo diario. |
| Cierre semanal (no cargar la semana anterior después del martes) | ❌ Brecha | Se pueden registrar fechas pasadas dentro del período. |
| Nombre y teléfono obligatorios para puntuar | 🟡 Parcial | `ficha_desempeno.Actividad` no captura contacto/teléfono. |
| No acumular gestiones de la semana | ❌ Brecha | Sin control de lote/semana. |
| Coordinaciones/invitaciones no puntúan | ❌ Brecha | No hay clasificación coordinación vs acción. |
| Tope 120 % por ítem | 🟡 Parcial | Solo tope global `maximo_computable` (150 %). |
| Felicitaciones con respaldo formal y reportadas por el delegado | ❌ Brecha | `Reconocimiento` sin flujo de respaldo, aprobación ni valor. |
| Días libres/vacaciones para ajustar metas | ❌ Brecha | Sin modelo de ausencias/ajustes. |
| Puntaje de equipo equilibrado | ❌ Brecha | Cálculo individual, sin consolidación de equipo. |

## Puntos de la pauta Sumativa 3

| # | Punto | Aprobación | Evidencia |
|---|---|---|---|
| 1.1 | Inicio de sesión (usuario + contraseña) | ✅ Aprobado | `loginApp/views.py:login_view` |
| 1.2 | Cierre de sesión | ✅ Aprobado | `logout_view` (POST) |
| 1.3 | Protección de vistas | ✅ Aprobado | `LoginRequiredMiddleware` |
| 1.4 | Restricción por perfil | ✅ Aprobado | `role_permission_required` / `capability_required` |
| 1.5 | 3 perfiles (Administrador/Supervisor/Administrativo) | ✅ Aprobado | `gestion_institucional/inicio.py` |
| 2.1 | Solicitar recuperación por correo | ✅ Aprobado | `/login/recuperar/` |
| 2.2 | Token seguro de recuperación | ✅ Aprobado | `loginApp/tokens.py` (firmado, 30 min) |
| 2.3 | Enviar **código OTP** y enlace al correo | ✅ Aprobado | `emitir_codigo(PURPOSE_RESET)` con código de 6 dígitos y enlace |
| 2.4 | Validar token y código | ✅ Aprobado | `/login/recuperar/codigo/` + `/login/recuperar/<uid>/<token>/` |
| 2.5 | Nueva contraseña | ✅ Aprobado | `restablecer_contrasena` |
| 2.6 | Confirmar cambio exitoso | ✅ Aprobado | Redirección + mensaje |
| 3 | Sin Django Admin (interfaces propias) | 🟡 Parcial | `/admin/` sigue expuesto (SEC-14). |
| 4.1 | Dashboard Administrador | ✅ Aprobado | `/` (panel por rol) |
| 4.2 | Dashboard Supervisor | ✅ Aprobado | `/` (Coordinador/Verificador) |
| 4.3 | Dashboard Administrativo | ✅ Aprobado | `/` (Delegado/Funcionario) |
| 5 | Mantenedores CRUD | ✅ Aprobado | Delegaciones, Vecinos, Juntas, Desempeño, Actividades, Metas, Catálogos, Roles, Usuarios, Cartas, Calendario |
| 6 | Transacciones con 2+ entidades | ✅ Aprobado | Atención, Actividades, Tubo, Cartas, Evidencias, Casos sociales |
| 7 | Base de datos (modelos, relaciones, migraciones) | ✅ Aprobado | 15+ apps con migraciones y FK PROTECT/CASCADE |
| 8 | GitHub actualizado + historial | ✅ Aprobado | `main` con commits incrementales |
| 9 | AWS EC2 operativa | ✅ Aprobado | `sgr.service` activo en `<host_produccion>` |
| 10 | Documento técnico | ✅ Aprobado | `docs/Documento-Tecnico-Sumativa3.md` |

## Puntos de la rúbrica de análisis y diseño (primera entrega)

| Criterio | Aprobación | Puntaje estimado | Brecha |
|---|---|---:|---|
| Planner / Jira | ❌ Brecha | 4/15 | Sin captura/enlace, responsables, estados ni dependencias. |
| Diagramas de requerimientos | 🟡 Parcial | 5/10 | Cubre 10 RF y 4 RNF de 38/18. |
| Caso de uso general | 🟡 Parcial | 7/10 | Sin `include`/`extend` ni traza explícita a RF. |
| Casos de uso específicos y especificaciones | 🟡 Parcial | 15/20 | Falta "Actores secundarios" en todas las fichas. |
| Diagrama de clases | 🟡 Parcial | 11/15 | Mermaid de 20 clases vs `.puml`/PNG de 11. |
| DER MySQL | 🟡 Parcial | 7/10 | No coincide con el `.sql` entregado (12 tablas). |
| Script SQL | ❌ Brecha | 3/10 | Faltan tablas del DER (períodos, validaciones, historial). |
| Mockup funcional + Git | 🟡 Parcial | 7/10 | El informe no incorpora el enlace del repositorio. |

**Puntaje estimado:** 59/100. Cierre de brechas P1 puede llevarlo a 100/100.

## Hallazgos de seguridad

| ID | Hallazgo | Aprobación | RF/RNF |
|---|---|---|---|
| SEC-01 | `/media/` público sin autenticación | ❌ Brecha | RNF-006, RNF-017 |
| SEC-02 | Sin TLS; cookies sin `Secure` | ❌ Brecha | RNF-006 |
| SEC-03 | `FIELD_ENCRYPTION_KEY` compartida dev/producción | ❌ Brecha | RNF-006, RNF-007 |
| SEC-04 | IDOR en `api_validar_evidencia` | ❌ Brecha | RNF-005 |
| SEC-05 | Sin respaldo automatizado ni restore probado | ❌ Brecha | RNF-010 |
| SEC-06 | `buscar_global` sin `reportes.view` | ❌ Brecha | RNF-005 |
| SEC-07 | `agregar_comentario` sin permiso ni aislamiento | ❌ Brecha | RNF-005, RNF-007 |
| SEC-08 | Uploads de `ActividadesApp` sin tamaño ni antivirus | ❌ Brecha | RNF-017 |
| SEC-09 | `ActividadesApp` no audita altas/cambios | ❌ Brecha | RF-036, RNF-008 |
| SEC-10 | `api_tubo` y `api_subir_evidencia` sin permisos de módulo | ❌ Brecha | RNF-005 |
| SEC-11 | `exportar_cuentas` sin enmascarar RUT/correo | ❌ Brecha | RNF-009 |
| SEC-12 | `api_social_cases` devuelve datos completos | ❌ Brecha | RNF-009 |
| SEC-13 | `api_login` duplica fallos y 403 inalcanzable | 🟡 Parcial | RNF-004, RNF-008 |
| SEC-14 | `/admin/` expuesto | 🟡 Parcial | RF-036, RNF-008 |
| SEC-15 | `rotar_clave_cifrado` imprime la clave | 🟡 Parcial | RNF-006 |
| SEC-16 | `ActividadesApp` autoriza por nombre de rol | 🟡 Parcial | RNF-005 |
| SEC-17 | SELinux en `Permissive` | 🟡 Parcial | RNF-001, RNF-018 |
| SEC-18 | Dependencias sin pin exacto ni `pip-audit` local | 🟡 Parcial | RNF-015, RNF-018 |
| SEC-19 | Sin MFA para cuentas críticas | 🟡 Parcial | RNF-004 |
| SEC-20 | `api_password_reset_request` sin throttle por IP | ✅ Aprobado | RNF-004 (límite por IP y por cuenta). |
| SEC-21 | `api_me` devuelve correo y roles | 🟡 Parcial | RNF-009 |

## Contradicciones documento ↔ código

| Documento | Afirmación | Aprobación | Código real |
|---|---|---|---|
| `docs/Matriz-Trazabilidad.md` | `/admin/` eliminado | ❌ Brecha | `path('admin/', admin.site.urls)` sigue activo. |
| `docs/Documento-Tecnico-Sumativa3.md` | Evidencias aceptan fotos y documentos | ❌ Brecha | `EvidenciaUploadForm` solo imágenes. |
| `docs/Documento-Tecnico-Sumativa3.md` | `Compromiso → ItemMeta` | ❌ Brecha | `Compromiso.area_apoyo → AreaApoyo`. |
| `docs/Matriz-Trazabilidad.md` | RF-013/RF-014 cumplidos | ❌ Brecha | Validación no controla el avance ni cubre `ActividadesApp`. |
| `docs/Matriz-Trazabilidad.md` | RF-027 semáforo contra meta esperada | ❌ Brecha | `color_semaforo` usa 80/60 absolutos. |
| `NOTAS.md` | `dashboardApp`, `Compromiso → Funcionario` | ❌ Brecha | No existe `dashboardApp`; el responsable es `User`. |

## Enlaces y evidencia

- [[../docs/Auditoria-RF-RNF|Auditoría RF/RNF]] — matriz completa de 38 RF, 18 RNF, reglas operativas y riesgos.
- [[../docs/Auditoria-Inicial|Auditoría inicial]] — rúbrica de análisis y diseño.
- [[../docs/Auditoria-Seguridad|Auditoría de seguridad]] — hallazgos SEC-01 a SEC-21.
- [[../docs/auditoria-eval3|Pauta Sumativa 3]] — cumplimiento de la evaluación.
- [[../docs/Matriz-Trazabilidad|Matriz de trazabilidad]] — implementación y pruebas por requisito.
- [[Bitácora de Cambios]] — historial de cambios y retroalimentación.
