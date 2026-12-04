# Permisos y reglas del Tubo para Android

Referencia del backend en el commit `f8b62d6`. Las reglas web de esta guía
describen el comportamiento observado en Django. Los nombres de permisos
móviles propuestos al final se reservan para el diseño posterior.

## Cómo se decide el acceso

El servidor evalúa la cuenta autenticada, el permiso efectivo de roles activos,
el alcance del registro y las condiciones de la acción. Los roles se pueden
personalizar. La app debe usar códigos y decisiones del servidor. En el
catálogo web, `agenda.manage` hereda los permisos activos del módulo, incluidos
los tres alcances de gestión. `agenda.manage_all` es un código distinto y
concede alcance de gestión global. Los permisos `movil.*` se asignan de forma
explícita; no heredan permisos web. El superusuario tiene acceso efectivo a
todos los códigos, sujeto a las reglas de integridad de cada operación.
[Evaluación de permisos](../rolCRUDApp/decorators.py) · [Herencia](../rolCRUDApp/permisos.py)

| Regla web | Alcance efectivo |
| --- | --- |
| `agenda.view` | Abre tablero, tabla, calendario y resumen, y permite consultar comentarios y evidencias de compromisos visibles. |
| `agenda.manage_own` | Gestiona compromisos donde la cuenta es **responsable**, dentro de las delegaciones habilitadas y con revisión Pendiente o Corrección solicitada. Ser el creador no sustituye al responsable. |
| `agenda.manage_delegation` | Gestiona compromisos de las delegaciones habilitadas, incluso de otro responsable. La edición del formulario admite compromisos aceptados o rechazados cuando no son históricos. |
| `agenda.manage_all` | Gestiona compromisos en cualquier delegación, con las mismas reglas de estado. También amplía la visibilidad del Tubo web. |
| `acceso.vision_global` | Concede visión global web y habilita la selección territorial donde la vista lo acepta. Por sí solo no autoriza editar un compromiso. |

En web, el conjunto territorial de gestión usa las delegaciones autorizadas
activas del perfil. Si no hay ninguna, usa su delegación asignada si existe.
La visibilidad primero aplica `manage_all`, luego `manage_delegation` y después
la visión global web o delegación aplicable de sesión. El interruptor web
puede limitar el listado a la delegación seleccionada. La API móvil del Tubo
usa la delegación principal activa o todas las activas según sus propios
permisos. [Alcances del servidor](../agenda_colectiva/services.py#L160) · [Vista web](../agenda_colectiva/views.py#L267) · [Consulta móvil](../apiApp/tubo.py)

## Acciones y validaciones del compromiso

| Acción web | Permiso y validación |
| --- | --- |
| Ver detalle, folio, tablero, tabla, calendario o resumen | `agenda.view` y alcance del compromiso. El tablero, calendario y resumen solo incluyen revisiones legadas por actividad cuando su programación está vigente. |
| Buscar y filtrar | `agenda.view`. La web admite folio, búsqueda textual y RUT parcial, estados y vencimiento. Próximos a vencer incluye desde hoy hasta siete días después. Vencidos corresponde a fechas anteriores a hoy. Ambas categorías excluyen Realizado. |
| Crear compromiso | `agenda.create`. Se registra como Ingresado y el servidor toma al creador de la sesión. Sin alcance global web, la creación normal se restringe a la delegación aplicable. |
| Editar datos | Compromiso visible y alguna de las reglas `agenda.manage_*`. El endpoint actual no consulta `agenda.edit`. Los históricos están bloqueados. Los alcances territorial y global pueden editar datos de aceptados o rechazados vigentes. |
| Mover en Kanban o cambiar estado desde tabla | Compromiso visible, gestión autorizada y estado destino válido y distinto. Desde Ingresado, Pendiente o En Proceso se puede pasar a cualquiera de los otros estados cuando la revisión está Pendiente o en Corrección solicitada. Desde Realizado no se ofrecen transiciones. El servidor guarda observación, autor, historial y avance de versión. |
| Pasar a Realizado | Además de poder moverlo, debe tener un ítem activo y vigente de la ficha del responsable, en la delegación y en el período del compromiso si ya tiene uno. Exige al menos una evidencia directa o una evidencia de la actividad de revisión anterior. Registra la programación del ítem; no crea una actividad automática. |
| Reenviar a revisión | Gestión autorizada, estado Realizado y revisión Corrección solicitada. Revalida ítem y evidencia. Vuelve a Pendiente de revisión y permanece Realizado. |
| Reasignar desde la acción rápida | Capacidad `reasigna_compromisos` más gestión autorizada. Solo si el compromiso es editable y aún no está Realizado. El nuevo responsable debe estar activo. Sin visión global web debe pertenecer a la delegación del compromiso. La operación elimina la asignación del ítem e incrementa la versión. |
| Retirar compromiso | `agenda.delete` más gestión autorizada. Debe ser editable y no estar Realizado. Es un retiro recuperable y auditado. |

**Estados independientes.** El estado de trabajo puede ser Ingresado, Pendiente,
En Proceso o Realizado. La revisión puede ser Pendiente, Aceptada, Rechazada o
Corrección solicitada. En el modelo, `editable` exige que el compromiso no sea
histórico y que su revisión esté Pendiente o en Corrección solicitada.
Un compromiso es histórico si tiene programación cerrada o cancelada, o si su
fecha de término ya pasó. La edición supervisora de datos usa una regla
distinta de `editable`. [Acciones web](../agenda_colectiva/views.py#L574) · [Estados](../agenda_colectiva/models.py#L187) · [Validación antes de revisión](../agenda_colectiva/services.py#L114)

### Formulario, responsables y orígenes

- El responsable, la delegación, el contacto, el teléfono, la descripción y la fecha límite deben quedar informados. Un nombre ingresado manualmente debe pasar el validador de nombres y tener al menos 3 caracteres. El teléfono del compromiso es obligatorio, sin la regla de móvil chileno del padrón de vecinos. La descripción admite entre 10 y 500 caracteres.
- La fecha límite nueva o modificada debe ser al menos tres días posterior a hoy y quedar fuera de un período cerrado de la delegación. Al editar se puede conservar la fecha guardada. Django usa su fecha local.
- El ítem es opcional antes del envío a revisión. Si se elige, debe ser vigente y corresponder a la ficha del responsable y a la delegación. El área de apoyo, si se elige, debe estar habilitada para el territorio según el formulario. La unidad, si se envía, debe estar activa.
- Sin `reasigna_compromisos`, el responsable es la cuenta autenticada al crear y el responsable existente al editar. Con esa capacidad, el formulario permite candidatos activos de la delegación del compromiso y cuentas con visión global web. La acción rápida de reasignación usa la regla más estricta de la tabla anterior.
- El vecino registrado debe estar activo y pertenecer a la delegación del compromiso. Seleccionarlo rellena nombre y teléfono. El autocompletado web requiere `vecinos.view`, busca por nombre o RUT parcial desde dos caracteres y limita los resultados a diez. El alta rápida requiere `vecinos.create` y usa el formulario del padrón, con RUT validado, dirección y teléfono móvil chileno. `acceso.elegir_delegacion_vecinos` o visión global web habilitan la selección de territorio en ese alta.
- Se puede elegir **un caso social o una actividad de origen**. Si se elige una gestión, debe pertenecer al caso social seleccionado. El caso del formulario se limita a su territorio y la actividad a la cuenta responsable y el territorio. Ambos orígenes tienen prioridad sobre los datos del vecino ingresados manualmente. El buscador de casos requiere `social.view` y capacidad de crear o gestionar compromisos; limita resultados al territorio y devuelve hasta quince casos. Crear desde un caso o gestión requiere `social.view` y `agenda.create`; para una gestión concreta también se comprueba `puede_editar_etapa`. El origen fija el caso y el territorio y protege la gestión de origen, si se indicó.
- Cambiar **responsable, ítem o delegación** en un compromiso aceptado o rechazado devuelve la revisión a Pendiente, limpia fecha y verificador y descuenta el avance directo anterior si corresponde. Un compromiso Realizado que cambia atribución necesita un ítem válido. La edición preserva la atribución de los compromisos que aún usan revisión legada por actividad.
- El modal web de actividades vinculadas usa `agenda.view` y alcance del compromiso. La interfaz muestra su botón con `actividades.view`. Crear o editar una actividad desde allí usa respectivamente `actividades.create` o `actividades.edit` y las validaciones del módulo de Actividades. Las actividades aprobadas, cerradas o cuya revisión se trasladó al compromiso tienen restricciones de edición propias. Abrir el caso o gestión desde la tarjeta usa `social.view` y el alcance de Atención social.

[Formulario del compromiso](../agenda_colectiva/forms.py) · [Vecinos](../vecinosApp/views.py#L89) · [Formulario del vecino](../vecinosApp/forms.py#L43) · [Origen social](../agenda_colectiva/views.py#L214) · [Actividades](../ActividadesApp/views.py#L219)

## Comentarios, adjuntos y revisión

| Acción | Regla web |
| --- | --- |
| Leer comentarios | `agenda.view` y compromiso visible en el tablero. |
| Agregar comentario | Además de poder leer, el compromiso debe estar fuera del histórico y pertenecer a un territorio habilitado para la cuenta o estar bajo su `agenda.manage_all`. Se admite de 1 a 2.000 caracteres, descontando espacios en los extremos. El servidor fija el autor. |
| Retirar comentarios | Compromiso visible y no histórico. El autor puede retirar el suyo. Quien tiene `agenda.manage_delegation` puede moderar en su ámbito y quien tiene `agenda.manage_all` puede moderar globalmente. El retiro es recuperable y auditado. |
| Ver adjuntos | `agenda.view` y compromiso visible, aunque el responsable sea otro. Existe un acceso separado desde la bandeja de Evidencias, con su propio permiso y filtro territorial. La descarga revalida el acceso al recurso. |
| Subir o retirar adjuntos directos | Compromiso editable, incluso si ya está Realizado y la revisión sigue Pendiente o con Corrección solicitada. `evidencias.create` permite gestionar los propios; `agenda.manage_delegation` también concede esa capacidad sobre los propios aunque falte `evidencias.create`. Para gestionar adjuntos de otro responsable se exige la combinación `evidencias.create` y `agenda.manage_all`. Con acceso al Tubo también se verifica la visibilidad. No se exige `evidencias.delete` para retirar adjuntos en este modal. |
| Lote de adjuntos web | De 1 a 10 por tanda y hasta 10 MiB cada uno. JPG, JPEG, PNG, WEBP, GIF, BMP, TIFF, PDF, DOC, DOCX, XLS y XLSX. Se comprueba el contenido. El título se deriva de `COMP-<id>` y el archivo queda asociado al compromiso del modal. Puede haber éxito parcial; se guardan los archivos válidos aunque la respuesta indique errores. Al retirar, el archivo debe pertenecer al compromiso. Un Realizado debe conservar al menos una evidencia directa o previa admitida. |
| Aceptar, rechazar o solicitar corrección al compromiso | Capacidad `valida_evidencias` y `evidencias.edit`, con filtro territorial de la bandeja. Debe ser Realizado, no histórico, de revisión directa y pertenecer a una programación activa que cubra hoy. Aceptar revalida el ítem y las evidencias. Rechazo y corrección requieren motivo de al menos 15 caracteres y el comentario admite hasta 2.000. Puede revisarse una decisión previa vigente. |
| Aplicar avance por verificación | Aceptar aplica una unidad al ítem del responsable y actualiza su avance. Cambiar la decisión desde Aceptada revoca esa unidad cuando corresponde. La lógica evita duplicar el avance ya aplicado por una actividad de revisión anterior. El servidor registra verificador, fecha, comentario y auditoría. |
| Cierre y traspaso | Trabajo del servidor. Los compromisos de revisión directa, sin período o candidatos del anterior, pasan a la nueva programación según su delegación. Los Realizados con revisión Aceptada o Rechazada permanecen en el período anterior. El servidor busca un ítem equivalente del responsable por nombre normalizado; si falta, deja el ítem vacío y exige regularizarlo para aceptar. |

[Comentarios](../agenda_colectiva/views.py#L61) · [Alcance de adjuntos](../agenda_colectiva/services.py#L180) · [Modal y revisión](../evidenciasApp/views.py#L270) · [Formatos](../evidenciasApp/forms.py#L106) · [Descargas](../sgr_project/media_views.py) · [Traspaso](../agenda_colectiva/services.py#L129)

## Qué puede llamar Android hoy

| Ruta | Permiso y diferencias |
| --- | --- |
| `GET /api/me/` | Sesión y correo verificado. `mobile_permissions` enumera los códigos efectivos. La cuenta se identifica por `user.id`. |
| `GET /api/tubo/` | `movil.tubo`. Por defecto consulta la delegación principal activa o devuelve una lista vacía. Con `alcance=global` exige además `movil.vision_global` y consulta todas las activas. No admite `delegacion_id` ni selección individual. Incluye actividades y evidencias anidadas, sin permisos efectivos por tarjeta, historial ni versión en el JSON actual. Solo admite filtros de tablero `estado` y `mine=1`; este último comprueba al responsable en el servidor. |
| `GET /api/tubo/cumplimiento/` | `movil.tubo`. Siempre calcula realizados, total y porcentaje de la delegación principal activa. Distingue disponible, sin compromisos y sin delegación. El alcance global y los filtros del tablero no cambian el resultado. |
| `POST /api/evidencias/` | `movil.subir_evidencias`. Formulario multipart con `titulo`, un archivo `imagen` y, opcionalmente, `compromiso` o `compromiso_id` e `item_meta`. La ruta actual usa el validador de fotografías de hasta 1,5 MB y admite un archivo por solicitud. En un compromiso, exige que esté editable; si es ajeno exige además `movil.adjuntar_global`. La carga usa el filtro territorial general, basado en visión global **web** o delegación de sesión; el alcance global de lectura móvil no lo amplía. |
| `POST /api/evidencias/<id>/validar/` | `movil.validar_evidencias`. Valida el estado de una evidencia visible, con motivo mínimo de 15 caracteres para Corrección solicitada. Rechaza las evidencias de compromisos con revisión directa con `403 verificar_compromiso`. La revisión del compromiso sigue en web. |
| `GET /api/social/casos/` y `GET /api/social/casos/<id>/` | `movil.social` y filtro territorial de Atención social. Son consultas de casos; no crean compromisos ni reemplazan el validador de su origen. |

**Pendiente de API móvil.** Crear, editar, mover, reasignar, retirar y
reenviar compromisos; gestionar comentarios; retirar adjuntos directos;
cargar tandas con documentos; verificar compromisos; buscar o crear vecinos
y ofrecer catálogos de formulario del Tubo. Las vistas web de escritura
usan formularios, HTML parcial o redirecciones. Se requiere un contrato JSON
propio para Android. [Rutas móviles](../apiApp/urls.py) · [Tubo y evidencias](../apiApp/views.py#L423) · [Contrato vigente](contrato_tubo_android.md)

## Propuesta para compartir la lógica entre web y Android

1. **Separar lectura, acción y alcance.** Conservar `movil.vision_global`
   como lectura global del Tubo. Si se aprueban escrituras, definir permisos
   móviles por acción (crear, editar, mover, reasignar, retirar, gestionar
   adjuntos y comentarios, reenviar, verificar) y aplicar un alcance explícito
   a cada operación. La lectura global no debe conceder escritura global.
2. **Devolver acciones efectivas por compromiso.** Proponer campos como
   `acciones`, `estados_disponibles` y `version`. La app usa estas decisiones
   para pintar y deshabilitar controles. Django las recalcula al guardar; la
   visibilidad en pantalla no sustituye la autorización.
3. **Usar la misma lógica de negocio.** Las dos interfaces deben operar sobre
   el mismo compromiso, adjuntos, comentarios, revisión y avance. Reutilizar
   los validadores y extraer operaciones compartidas de las vistas existentes.
   Revalidar estado y permiso dentro de la transacción, bloquear filas cuando
   haga falta y registrar la auditoría con la identidad autenticada.
4. **Proteger cambios simultáneos.** Hoy la edición y la verificación web
   comparan la versión cuando se envía; la función de comparación acepta
   una versión ausente. Para las nuevas escrituras móviles, exigir versión
   cuando se modifique un compromiso existente y devolver un conflicto
   explícito, por ejemplo HTTP 409, para que Android recargue el registro.
   Mantener CSRF para las escrituras que usen sesión y permisos de archivo
   también al abrir URLs de descarga.
5. **Probar combinaciones de acceso y estado.** Cubrir responsable, otro
   responsable en el territorio y cuenta externa, con y sin los permisos
   web y móviles. Repetir en histórico, realizado pendiente, aceptado,
   rechazado y corrección. Verificar que cambios web aparezcan en Android
   y viceversa, que los puntajes no se dupliquen y que los adjuntos tengan
   el mismo resultado de autorización por ambas vías.
