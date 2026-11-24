# Auditoría inicial — Primera entrega (análisis y diseño)

> **Orden de auditoría:** este documento es la **primera auditoría** (rúbrica, trazabilidad,
> Excel y vistas). La **auditoría de seguridad** se realiza después y está en
> `docs/Auditoria-Seguridad.md`.
>
> **Alcance:** artefactos de la primera entrega: `Guia_Proyecto_Software_SGR_Alumnos.pdf`,
> `Entrega_Proxima_Semana_Analisis_Diseno_Rubrica.pdf`, la matriz
> `Copia INACAP 3ER COMPAÑIAS MATRIZ SGR TRIMESTRE 2026 REV.xlsx`, el informe de diseño,
> los diagramas, `DB_sgr_serena.sql`, `mockups.pdf` y el repositorio.
> La implementación actual (`d20b63e`) se usa solo como referencia de remediación; no se usa
> para inflar el puntaje de los artefactos de diseño.

## 1. Matriz de cumplimiento de la rúbrica

| Criterio | Evidencia (archivo/línea/sección) | Estado | Gravedad | Riesgo | Justificación técnica | Puntaje estimado |
|---|---|---|---|---|---|---:|
| Planner / Jira (15) | `informe-diseno-sgr-laserena-2026.md` §2.1–2.2 (líneas 38–62): epicas y 11 HU P1 | Rojo | Alta | 11 pts | Hay backlog textual, pero **no** hay captura/enlace de Planner/Jira, responsables, estados, fechas, prioridad ni dependencias; la rúbrica exige evidencia del tablero | 4/15 |
| Diagramas de requerimientos (10) | `DIAGRAMA REQUERIMIENTOS.png`; `informe...md` §3 (66–102) | Amarillo | Media | 5 pts | El diagrama es legible y agrupa por épicas, pero solo cubre **10 RF y 4 RNF** de 38/18; no relaciona actores ni traza todos los requisitos | 5/10 |
| Caso de uso general (10) | `informe...md` §4.1 (106–155); `diagramas casos de uso/Diagrama_general_actual.drawio` | Amarillo | Baja | 3 pts | 5 actores, frontera y 10 CU; faltan `include`/`extend`/generalización y no se enlaza explícitamente cada CU con su RF | 7/10 |
| Casos de uso específicos + especificaciones (20) | `informe...md` §4.2 (159–289); 10 `.drawio` en `diagramas casos de uso/`; `Cuadros de descripción...docx` | Amarillo | Media | 5 pts | Hay 10 CU y fichas con flujo/precondiciones/excepciones, pero **falta “Actores secundarios”** en todas las fichas y el docx de cuadros no contiene las 10 fichas completas | 15/20 |
| Diagrama de clases (15) | `informe...md` §5.1 (293–452); `Prueba Proyecto Integrado/Diagrama_Clases_SGR.puml` y `.png` | Amarillo | Media | 4 pts | El Mermaid del informe tiene 20 clases, pero el artefacto editable `.puml`/PNG tiene **11** y omite `PeriodoEvaluacion`, `IndicadorDesempeno`, `Validacion`, `HistorialEstadosCompromiso`; hay inconsistencia entre entregables | 11/15 |
| DER MySQL (10) | `informe...md` §6.1 (456–634): 16 tablas | Amarillo | Baja | 3 pts | El DER es claro y tiene PK/FK/cardinalidades, pero no coincide con el `.sql` entregado (12 tablas) y faltan tablas de catálogos/semáforo/reclamos/cartas | 7/10 |
| Script SQL (10) | `DB_sgr_serena.sql` (12 tablas); `informe...md` §6.2 (652–823): 16 `CREATE TABLE` | Rojo | Alta | 7 pts | El archivo `.sql` **no** coincide con el DER: faltan `PERIODOS_EVALUACION`, `INDICADORES_DESEMPENO`, `VALIDACIONES_EVIDENCIA`, `HISTORIAL_ESTADOS_COMPROMISO` y columnas del Excel; además usa `sgr_laserena_db` | 3/10 |
| Mockup funcional + Git (10) | `mockups.pdf` (6 páginas), repositorio Django, `README.md` | Amarillo | Baja | 3 pts | Hay mockup y repositorio funcional, pero el informe **no incorpora el enlace del repositorio** y el PDF es estático, sin evidencia de navegación/validación | 7/10 |

**Puntaje estimado de la primera entrega: 59/100** (estimación conservadora).
El mayor riesgo está en Planner/Jira, Script SQL y requisitos incompletos.

## 2. Trazabilidad: RF/RNF vs Excel vs diseño

### 2.1 Cobertura RF (38 requisitos)

| ID | Requisito | Evidencia en diseño | Excel | Estado |
|---|---|---|---|---|
| RF-001 | Administrar delegaciones | `DELEGACIONES`; CU-01/CU-10 | Hojas de delegación | Cubierto |
| RF-002 | Usuarios y roles (uno o más) | `FUNCIONARIOS`, `ROLES`, `FUNCIONARIO_ROLES`; CU-01/CU-05 | `RESUMEN` | Cubierto |
| RF-003 | Cargos y funciones/ítems | `CARGOS`, `ITEMS_MEDICION`; CU-02/CU-10 | `SALON`, `AP ADM.`, `T OC1-4` | Parcial |
| RF-004 | Catálogo de actividades/servicios/tipos/subtipos | CU-03 textual; no hay tablas `TIPOS_ATENCION`/`SUB_ATENCION` | `LISTA`, `DATO MENU` | No cubierto |
| RF-005 | Períodos con fechas/días | `PERIODOS_EVALUACION`; CU-04 | `SALON` J3:N5 | Cubierto |
| RF-006 | Ponderaciones | `ITEMS_MEDICION.ponderador_pct`; CU-02 | `SALON` D | Cubierto |
| RF-007 | Metas/umbral/máximo/semáforo | `ITEMS_MEDICION`, `INDICADORES_DESEMPENO`; sin campos de umbrales | `SALON`, `SEMAFORO` | Parcial |
| RF-008 | Ficha personal y períodos anteriores | `IndicadorDesempeno`; mockup ficha | `SALON` | Parcial |
| RF-009 | Registrar actividades | `ACTIVIDADES_REGISTRADAS`; CU-07 | `TUBO` | Cubierto |
| RF-010 | Validar campos de actividad | CU-07; validaciones textuales | `TUBO` | Parcial |
| RF-011 | Código único inmutable | `codigo_verificador`; CU-07 | `TUBO` N | Cubierto |
| RF-012 | Asociar evidencia a actividad | `EVIDENCIAS_FOTOGRAFICAS`; CU-07 | `TUBO` N | Cubierto |
| RF-013 | Validar evidencia | `VALIDACIONES_EVIDENCIA`; CU-09 | — | Cubierto |
| RF-014 | Solo aprobada aporta avance | CU-09 dice recalcular; no hay flag/estado en el DER | — | Parcial |
| RF-015 | Atención social máx. 3 | `ATENCIONES_SOCIALES`; CU-08 | `G SOC1-5` | Cubierto |
| RF-016 | Crear compromisos | `COMPROMISOS_AGENDA`; CU-06 | `TUBO` | Cubierto |
| RF-017 | Asignar compromiso | `id_responsable`, `id_delegacion`; sin `area_apoyo` | `TUBO` F/G/J | Parcial |
| RF-018 | Estados controlados | `estado_actual` + `HISTORIAL_ESTADOS_COMPROMISO`; CU-06 | `TUBO` L | Cubierto |
| RF-019 | Plazos/vencidos/fuera de plazo | `fecha_compromiso`; sin tabla/flag de vencimiento | `TUBO` H/L | Parcial |
| RF-020 | Agenda ↔ medición (una vez) | No hay FK entre compromiso e ítem/indicador | `TUBO` vs `SALON` | No cubierto |
| RF-021 | Resumen colectivo | Sin tabla de resumen | `RESUMEN`, `TUBO` Q-T | Parcial |
| RF-022 | Calcular avance | `ITEMS_MEDICION.avance_unidades` | `SALON` F | Cubierto |
| RF-023 | % cumplimiento | `ItemMedicion.calcularCumplimiento`; fórmula Excel | `SALON` G | Cubierto |
| RF-024 | Cumplimiento ponderado con tope | `ISemaforoStrategy`; fórmula Excel | `SALON` H | Cubierto |
| RF-025 | Incentivos/penalizaciones | No hay tabla/clase; Excel sí lo define | `RECLAMOS` | No cubierto |
| RF-026 | Meta esperada al día | `PERIODOS_EVALUACION`; `PeriodoEvaluacion.obtenerMetaEsperadaHoy` | `SEMAFORO` K | Cubierto |
| RF-027 | Semáforo verde/ámbar/rojo | `ISemaforoStrategy`; no hay campos de umbrales en DER | `SEMAFORO` N | Parcial |
| RF-028 | Tablero personal | Mockup ficha/dashboard | `SEMAFORO`, `RESUMEN` | Parcial |
| RF-029 | Tablero de delegación | Mockup dashboard alcalde | `RESUMEN` | Parcial |
| RF-030 | Actividad reciente | Sin campos en DER | `RESUMEN` J-M | Parcial |
| RF-031 | Vista global por cargos | `Cargo`/`Funcionario`; sin vista específica | `SALON` A | Parcial |
| RF-032 | Buscar/filtrar | Mockup; sin diseño de filtros | `TUBO`/`RESUMEN` | Parcial |
| RF-033 | Informes/exportación | Sección 8.2; sin diseño de export | `RESUMEN` | Parcial |
| RF-034 | Concurrencia sin sobrescritura | No hay diseño de bloqueo/versión | — | No cubierto |
| RF-035 | Comentarios/observaciones | No hay tabla/clase | — | No cubierto |
| RF-036 | Trazabilidad | `LOG_AUDITORIA`; CU-09/CU-01 | — | Cubierto |
| RF-037 | Alertas | No hay tabla `ALERTAS` | `RECLAMOS`/`SEMAFORO` | No cubierto |
| RF-038 | Versionar parámetros | Sin campos de versión/vigencia | — | No cubierto |

**Resumen RF:** 16 cubiertos, 15 parciales, 7 no cubiertos.

### 2.2 Cobertura RNF (18 requisitos)

| ID | Atributo | Evidencia en diseño | Estado |
|---|---|---|---|
| RNF-001 | Disponibilidad 99,5% | No hay diseño operativo/monitoreo | Parcial |
| RNF-002 | Respuesta ≤ 2 s | RNF-002 citado en diagrama; sin plan de prueba | Parcial |
| RNF-003 | Concurrencia | Sin bloqueo/versionado | No cubierto |
| RNF-004 | Autenticación individual/MFA | Roles y CU-01/CU-05; sin MFA | Parcial |
| RNF-005 | Autorización por rol/delegación | `ROLES`, `FUNCIONARIO_ROLES`; CU-01/CU-05 | Parcial |
| RNF-006 | Confidencialidad/TLS | No hay diseño TLS ni cifrado de tránsito | No cubierto |
| RNF-007 | Integridad | PK/FK/UNIQUE en DER | Parcial |
| RNF-008 | Auditoría con valores antiguo/nuevo | `LOG_AUDITORIA`; CU-09 | Cubierto |
| RNF-009 | Privacidad/minimización | No hay política de retención | Parcial |
| RNF-010 | Respaldo/recuperación | No hay diseño de backup | No cubierto |
| RNF-011 | Usabilidad | Mockup y fichas CU | Parcial |
| RNF-012 | Accesibilidad | Sin criterios | No cubierto |
| RNF-013 | Compatibilidad Chrome/Edge/móvil | Mockup responsivo, sin matriz | Parcial |
| RNF-014 | Escalabilidad | Modelo relacional; sin pruebas | Parcial |
| RNF-015 | Mantenibilidad/configurabilidad | Catálogos/períodos; parcial | Parcial |
| RNF-016 | Interoperabilidad/exportación | Reporte/exportación mencionados | Parcial |
| RNF-017 | Gestión de evidencias | `EVIDENCIAS_FOTOGRAFICAS`; sin antivirus/retención | Parcial |
| RNF-018 | Monitoreo | Sin métricas/alertas de infraestructura | No cubierto |

**Resumen RNF:** 1 cubierto, 12 parciales, 5 no cubiertos.

### 2.3 Excel vs DER/SQL: columnas que el diseño no cubre

| Hoja Excel | Columnas/fórmulas relevantes | Cobertura en DER/SQL | Brecha |
|---|---|---|---|
| `TUBO`, `TUBO COMPAÑIAS`, `TUBO ANTENA` | FECHA SOLICITUD, ACTIVIDAD, INT/EXT, SOLICITANTE, TERRITORIO, RESPONSABLE, FECHA COMPROMISO, MES COM, AREA/PERSONA APOYO, AVANCE/OBSERVACIONES, ESTATUS, UNIDAD, CODIGO VERIFICACION FOTO | `COMPROMISOS_AGENDA` tiene solicitante, teléfono, descripción, fecha, estado, responsable y delegación | Faltan `int_ext`, `mes_com`, `area_apoyo`, `unidad`, `codigo_verificacion_foto`, `avance_observaciones`, tipo de tubo |
| `SALON` | 15+ ítems, PONDERADOR, META TRIMESTRE, AVANCE, % CUMPLIMIENTO, TOTAL PONDERADO, fechas/días | `ITEMS_MEDICION` + `INDICADORES_DESEMPENO` | No hay plantilla por cargo/área/período; `%`/total son fórmulas, no columnas |
| `AP ADM.`, `T OC1-4`, `G SOC1-5`, `COOR DISERCO`, `PLAN y CON`, `GES SEG` | Ítems por área, ponderadores y metas | `ITEMS_MEDICION` por funcionario | Sin catálogo de ítems por cargo/área ni plantillas por rol |
| `SEMAFORO` | 90 días, LICENCIAS, VACACIONES, EMERGENCIAS, COMPENSATORIOS, días totales, objetivo diario, 0.6, avance, 🚥 | `PERIODOS_EVALUACION` y `INDICADORES_DESEMPENO` | Faltan ausencias, días ajustados, objetivo diario y umbrales en el modelo |
| `RECLAMOS` | Reclamo −0,2; felicitación +0,1; mínimo 1,0; máximo 1,5 | No hay tabla | RF-025 no cubierto |
| `CARTAS` / `TUBO CARTAS` | Fecha, N°, PARA, REMITE, FONO, ACTIVIDAD, FECHA, ENCARGADO, ESTADO, PRONUNCIAMIENTO, DERIVADA A, OBSERVACION, UNIDAD, ESTATUS | No hay tabla `CARTAS` | Módulo de cartas no cubierto en el DER/SQL |
| `LISTA` / `DATO MENU` | TIPO ATENCIÓN, SUB ATENCIÓN, FORMA | No hay tablas de catálogo | RF-004 no cubierto |
| `RESUMEN` | Último ingreso, días pasados, N° ingresos, ingresos diarios, objetivo, avance, semáforo | No hay tabla/campos | RF-030 no cubierto |

### 2.4 Reglas de negocio (RN-001 a RN-013)

| Regla | Evidencia Excel | Evidencia diseño | Estado |
|---|---|---|---|
| RN-001 Suma de ponderadores 100% | `SALON` D; `AP ADM.` E | CU-02 | Cubierto |
| RN-002 Meta > 0 | Fórmulas de división | No explícito | Parcial |
| RN-003 Avance por actividades válidas | `SALON` F; `TUBO` M | `ITEMS_MEDICION` | Cubierto |
| RN-004 % = avance/meta × 100 | `SALON` G | `ItemMedicion.calcularCumplimiento` | Cubierto |
| RN-005 Ponderado = ponderador × %; tope 150% | `SALON` H; `RECLAMOS` L5=1.5 | `ISemaforoStrategy` | Cubierto |
| RN-006 Umbral colectivo 80% | `AP ADM.` G1 | Roles/indicadores | Cubierto |
| RN-007 Meta esperada = días transcurridos/totales | `SEMAFORO` K/Q | `PeriodoEvaluacion` | Cubierto |
| RN-008 Semáforo verde/ámbar/rojo | `SEMAFORO` N: `IF(M>=K,"VERDE",IF(M>=L,"NARANJA","ROJO"))`, L=K×0.6 | `ISemaforoStrategy` | Cubierto |
| RN-009 Solo evidencia aprobada puntúa | No hay columna de estado de validación en `SALON` | CU-09 | Parcial |
| RN-010 Código único/inmutable | `TUBO` N | `codigo_verificador` | Cubierto |
| RN-011 Incentivos/penalizaciones parametrizables | `RECLAMOS` J3=-0.2, J5=0.1, L3=1.0, L5=1.5 | Sin tabla/clase | No cubierto |
| RN-012 Máx. 3 atenciones sociales | `G SOC1-5` | `ATENCIONES_SOCIALES`; CU-08 | Cubierto |
| RN-013 Períodos cerrados no modificables | Fechas de cierre | `estado_abierto`; sin auditoría de reapertura | Parcial |

## 3. Auditoría de vistas y dashboards

| # | Vista / dashboard | Fuente Excel | Evidencia en mockup/repo | Estado | Brecha |
|---|---|---|---|---|---|
| 1 | Portal institucional | `DATO MENU` | `inicio.html`, mockup | Verde | Debe explicar el contexto de delegación |
| 2 | Listado de fichas | `SALON` | `ficha_personal_lista.html` | Amarillo | Falta filtro por período/cargo |
| 3 | Ficha personal | `SALON`, `SEMAFORO` | `ficha_personal.html` | Verde | Debe mostrar origen del indicador |
| 4 | Registrar actividad | `TUBO`, `ACTIVIDADES` | `registrar_actividad.html` | Verde | Debe validar nombre/teléfono y cupo diario |
| 5 | Kanban del tubo | `TUBO` | `tubo_tablero.html` | Verde | Falta filtro por responsable/estado/rango |
| 6 | Atención social | `G SOC1-5` | `casos_sociales.html` | Amarillo | Debe reflejar secuencia y límite 3 |
| 7 | Dashboard alcalde | `RESUMEN` | `dashboard_alcalde.html` / resumen | Amarillo | Debe consolidar por cargo y delegación |
| 8 | Bandeja de evidencias | `TUBO` N | `verificar_evidencias.html` | Verde | Falta visor y observación obligatoria |
| 9 | Configuración de metas/períodos | `SALON`, `AP ADM.` | `configuracion_metas.html` | Amarillo | Debe editar umbrales, ausencias y versiones |
| 10 | Auditoría | — | `vista_auditoria.html` | Verde | Debe filtrar por usuario/fecha/entidad |

**Faltan vistas específicas** para `TUBO COMPAÑIAS`, `TUBO ANTENA`, `TUBO CARTAS`,
`CARTAS`, `RECLAMOS`, `SEMAFORO` (ausencias) y `RESUMEN` con último ingreso/promedio diario.

## 4. Diagnóstico global y plan de corrección

### Hallazgos críticos
1. **Planner/Jira sin evidencia**: no hay captura/enlace, responsables, estados, fechas ni
   dependencias. Riesgo: perder hasta 11 puntos.
2. **Script SQL inconsistente con el DER**: el informe tiene 16 tablas; el archivo
   `DB_sgr_serena.sql` tiene 12 y no incluye períodos, indicadores, validaciones ni historial
   de estados. Riesgo: perder hasta 7 puntos y afectar integridad referencial.
3. **Requisitos incompletos**: el diagrama solo cubre 10 RF + 4 RNF de 38/18; no hay matriz
   de 38 RF ni 18 RNF. Riesgo: 5–7 puntos y trazabilidad débil.
4. **Excel no reflejado en el diseño**: faltan columnas/tablas para `TUBO` (unidad, código
   foto, área de apoyo), `CARTAS`, `RECLAMOS`, `SEMAFORO` (licencias/vacaciones) y `RESUMEN`.
5. **Clases inconsistentes**: el Mermaid del informe tiene 20 clases; el `.puml`/PNG tiene 11.
   Riesgo: 4–5 puntos y pérdida de coherencia con el DER.
6. **Mockup sin enlace en el informe**: el repositorio existe y es funcional, pero el informe
   no incorpora el enlace exigido.

### Plan para maximizar la nota
| Prioridad | Acción | Puntos que protege |
|---|---|---:|
| P1 | Insertar captura + enlace de Planner/Jira con backlog, responsables, estados, fechas, prioridad y dependencias | 15 |
| P1 | Completar la matriz de 38 RF y 18 RNF con actor/módulo/CU/clase/tabla/vista | 10 |
| P1 | Alinear el `.sql` con el DER de 16 tablas y entregarlo como archivo ejecutable; agregar tablas de catálogos, períodos, validaciones, historial, cartas, reclamos y semáforo | 20 (DER+SQL) |
| P1 | Unificar el diagrama de clases: usar el `.puml` de 20 clases o actualizar el Mermaid; incluir `Periodo`, `Indicador`, `Validacion`, `Historial` y multiplicidades | 15 |
| P1 | Completar las 10 fichas CU con “Actores secundarios”, `include/extend` y trazabilidad a RF/RNF | 20 |
| P2 | Añadir al informe el enlace del repositorio y capturas de navegación/validación del mockup | 10 |
| P2 | Añadir vistas/filtros para `TUBO COMPAÑIAS`, `TUBO ANTENA`, `TUBO CARTAS`, `CARTAS`, `RECLAMOS`, `SEMAFORO` y `RESUMEN` | 10 |
| P2 | Documentar RNF de seguridad (TLS, autorización, auditoría) y RNF de respaldo/monitoreo | 5–10 |

**Conclusión:** con los artefactos actuales, la estimación conservadora es **59/100**.
Corrigiendo Planner/Jira, SQL/DER, requisitos, clases y fichas CU se puede aspirar a
**100/100**. La implementación actual ya aporta evidencia funcional, pero no reemplaza los
artefactos de diseño exigidos por la rúbrica.

> **Siguiente auditoría:** seguridad web en `docs/Auditoria-Seguridad.md` (después de esta).
