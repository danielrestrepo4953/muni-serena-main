# Plan de pruebas: programación global de períodos

## Objetivo

Probar la programación oficial común a todas las delegaciones, la línea cronológica y las
transiciones automáticas. Ejecutar primero en staging o en una copia restaurada de la base
productiva.

## Cambios incluidos

- La programación general crea una fila técnica equivalente por cada delegación; la
  aplicación las necesita para vincular fichas y datos históricos. Cada envío crea una
  instancia nueva de la plantilla; la interfaz agrupa solo las filas asociadas a esa
  instancia cuando estado y fechas coinciden.
- Una misma plantilla puede programarse varias veces si sus rangos no se superponen con
  ningún período global. Las instancias canceladas y sus números se conservan; una nueva
  programación nunca las reactiva ni altera sus fechas.
- El número de instancia es secuencial por plantilla y sigue el orden de creación, incluidas
  las instancias canceladas.
- Los cambios a la plantilla se sincronizan con instancias activas; las programadas toman la
  configuración vigente al iniciarse. Los snapshots cerrados no se modifican.
- Los conflictos generales se muestran con SweetAlert2 sin enumerar delegaciones; los
  errores específicos de campos permanecen junto a sus controles.
- La línea cronológica muestra los estados cerrado, cancelado, activo y programado en orden
  de fecha de inicio. No inicia automáticamente un período cuando no hay uno activo.
- El inicio y el cierre automáticos se ejecutan con
  `procesar_periodos_programados`, en una transacción global para todas las delegaciones.
- Si el procesador detecta conflictos, el comando termina con error para que el scheduler
  registre la ejecución fallida en vez de reportar un éxito aparente.
- `reparar_programacion_periodo` es una operación excepcional: requiere una vista previa,
  valida cobertura y conflictos, y solo escribe con `--apply`.
- Al avanzar, las metas pendientes se traspasan. Las coincidentes por nombre normalizado y
  conjunto exacto de roles conservan avance, usando la configuración del período nuevo;
  las metas completadas no se traspasan.
- Los ponderadores activos se guardan normalizados por funcionario y programación (o por
  período legacy), con suma exacta de `100,00%`. Las ponderaciones de `ItemMeta` no cambian.
- El comando `normalizar_ponderadores_periodos` actualiza registros existentes: por defecto
   solo muestra una vista previa; requiere `--apply` para escribir y se detiene si encuentra
   grupos cuya suma no sea positiva.
- Fichas, tableros, registro de actividades, bloqueos por fecha cerrada, cabecera, resumen
   global, sincronización por roles y auditoría dependen de la programación activa.

## Precauciones

- No ejecutar pruebas destructivas sobre períodos, actividades o evidencias productivas.
- Tomar y verificar un respaldo antes de migrar. Guardar la copia fuera de la instancia.
- `procesar_periodos_programados` procesa todas las delegaciones y cambia estados. Si
  encuentra una superposición en cualquier delegación, revierte todo el ciclo. No usar
  `--fecha` en producción: la fecha simulada también puede activar o cerrar períodos reales.
- Antes de reparar una instancia vencida, diagnosticar primero la causa y corregir cualquier
  conflicto. Ejecutar el comando de reparación sin `--apply`, verificar el ID de período,
  número de instancia, fechas, cobertura total y estados; aplicar solo con aprobación y un
  respaldo comprobado. El comando no cierra períodos base sin programación ni modifica otras
  instancias.
- Ejecutar `normalizar_ponderadores_periodos --apply` solo después de revisar su vista
   previa y confirmar el respaldo. En staging, usar un grupo controlado con suma positiva.
- Usar dos delegaciones de prueba, una definición con metas, usuarios de prueba y roles
  separados. Asegurar que ambas delegaciones tengan permiso explícito para usar la
  definición.
- Guardar capturas, salidas de comandos y los IDs de los registros creados. No borrar
  datos históricos para limpiar las pruebas; en staging, restaurar el respaldo al final.

## 1. Preparación y migración

1. Confirmar que la aplicación apunta a la base prevista y que hay una ventana de
   mantenimiento. Registrar la versión desplegada y la hora local del servidor.
2. Crear un respaldo MySQL/MariaDB y comprobar que el archivo no esté vacío y se pueda
   listar/restaurar en una base aislada.
3. Revisar el plan antes de ejecutar cambios:

   ```bash
   python manage.py showmigrations gestorPeriodosApp ficha_desempeno
   python manage.py migrate --plan
   python manage.py check
   ```

4. Confirmar en `migrate --plan` las migraciones de `gestorPeriodosApp` y
   `ficha_desempeno` (incluida `gestorPeriodosApp.0004_instancia_programacion` y las
   migraciones 0017–0019 de `ficha_desempeno`). No
   continuar si aparecen migraciones inesperadas o una aplicación con migraciones
   pendientes ajenas a este despliegue.
5. Ejecutar la migración:

   ```bash
   python manage.py migrate
   python manage.py showmigrations gestorPeriodosApp ficha_desempeno
   ```

   Esperado: todas las migraciones aparecen aplicadas; las programaciones anteriores se
   conservan y se vinculan a una instancia histórica por plantilla.

6. Previsualizar la normalización de ponderadores existentes:

   ```bash
   python manage.py normalizar_ponderadores_periodos
   ```

   Esperado: informa cuántos ponderadores cambiarían, sin escribir en la base. Si informa
   grupos inválidos (suma cero o negativa), no aplicar; identificar esos datos antes de
   continuar. Tras revisar la salida y el respaldo, aplicar una sola vez:

   ```bash
   python manage.py normalizar_ponderadores_periodos --apply
   python manage.py normalizar_ponderadores_periodos
   ```

   Esperado: el comando de aplicación actualiza los registros activos; la segunda vista
   previa informa cero cambios. No modifica `ItemMeta.ponderacion` ni ponderadores de filas
   inactivas/históricas.

7. Comprobar las cantidades con consultas de solo lectura en phpMyAdmin o MySQL:

   ```sql
   SELECT COUNT(*) AS definiciones_con_fechas
   FROM configurarMetasApp_periodo
   WHERE fecha_inicio IS NOT NULL AND fecha_fin IS NOT NULL;

   SELECT COUNT(*) AS programaciones
   FROM gestorPeriodosApp_programacionperiodo;

   SELECT i.id, i.periodo_id, i.numero,
          COUNT(p.id) AS delegaciones_programadas,
          (SELECT COUNT(*) FROM gestion_institucional_delegacion) AS total_delegaciones
   FROM gestorPeriodosApp_instanciaprogramacion i
   LEFT JOIN gestorPeriodosApp_programacionperiodo p ON p.instancia_id = i.id
   GROUP BY i.id, i.periodo_id, i.numero
   HAVING COUNT(p.id) <> (SELECT COUNT(*) FROM gestion_institucional_delegacion);

   SELECT delegacion_id, COUNT(*) AS activas
   FROM gestorPeriodosApp_programacionperiodo
   WHERE estado = 'Activo'
   GROUP BY delegacion_id
   HAVING COUNT(*) > 1;

   SELECT a.delegacion_id, a.id AS programacion_a, b.id AS programacion_b
   FROM gestorPeriodosApp_programacionperiodo a
   JOIN gestorPeriodosApp_programacionperiodo b
     ON a.delegacion_id = b.delegacion_id AND a.id < b.id
   WHERE a.estado <> 'Cerrado' AND b.estado <> 'Cerrado'
     AND a.fecha_inicio <= b.fecha_fin AND b.fecha_inicio <= a.fecha_fin;

   SELECT COUNT(*) AS items_sin_programacion
   FROM ficha_desempeno_itemdesempeno
   WHERE item_meta_id IS NOT NULL AND programacion_id IS NULL;

   SELECT programacion_id, funcionario_id, ROUND(SUM(ponderador), 2) AS total
   FROM ficha_desempeno_itemdesempeno
   WHERE estado = 1 AND programacion_id IS NOT NULL
   GROUP BY programacion_id, funcionario_id
   HAVING ROUND(SUM(ponderador), 2) <> 100.00;

   SELECT im.periodo_id, i.funcionario_id, ROUND(SUM(i.ponderador), 2) AS total
   FROM ficha_desempeno_itemdesempeno i
   JOIN configurarMetasApp_itemmeta im ON im.id = i.item_meta_id
   WHERE i.estado = 1 AND i.programacion_id IS NULL
   GROUP BY im.periodo_id, i.funcionario_id
   HAVING ROUND(SUM(i.ponderador), 2) <> 100.00;
   ```

   Esperado: cero filas en las dos consultas de conflicto. En la consulta de cobertura,
   investigar cualquier instancia incompleta y verificar que corresponda a un registro
   histórico conocido; las instancias nuevas deben cubrir todas las delegaciones. Confirmar
   que una misma plantilla pueda tener varios números de instancia. Las dos consultas de
   suma de ponderadores también deben devolver cero filas. Investigar cada ítem sin
   programación: puede corresponder a un período antiguo sin fechas completas; no corregirlo
   manualmente en producción.

## 2. Acceso y definición de metas

1. Iniciar sesión como Administrador o Coordinador con `metas.edit` y la capacidad
   `abrir_periodos`. Abrir **Metas → Programar períodos**.
   Esperado: aparece el formulario de programación general, sin selector de delegación.
2. Iniciar sesión como Delegado o Funcionario sin esos permisos. Verificar que el enlace
   no aparezca y que abrir directamente `/metas/programacion/` devuelva acceso denegado.
3. Crear una definición de período con dos ítems para un rol de prueba; asignar
   ponderaciones que sumen 100% para ese rol. Guardar y volver a editarla.
   Esperado: se conservan IDs, metas, roles y ponderaciones. La definición no activa fichas
   por sí sola.

## 3. Línea cronológica y fechas

1. Programar un período desde mañana para todas las delegaciones. Usar **Calcular trimestre**
   y revisar el término (por ejemplo, inicio 31 de enero: término 30 de abril).
   Esperado: la lista cronológica lo muestra como **Programado** y las delegaciones están
   cubiertas por filas con las mismas fechas.
2. Programar el siguiente período para comenzar después del término anterior.
   Esperado: la lista desplazable presenta ambos en orden cronológico.
3. Confirmar que también aparecen períodos cerrados y cancelados, ordenados por las fechas
   efectivas/programadas. Si no hay período activo, el más próximo sigue marcado
   **Programado** y no se activa por cargar la página.
4. Confirmar que botones «Iniciar anticipadamente» y «Editar programación» se muestran
   deshabilitados para períodos programados.
5. Intentar guardar un término anterior al inicio, o fechas superpuestas con otra
   programación.
   Esperado: el servidor no crea ninguna fila y SweetAlert2 muestra solamente:
   «No es posible programar el período porque sus fechas se superponen con otro período.
   No se aplicaron cambios.», sin enumerar delegaciones.
6. Volver a programar la misma plantilla con fechas posteriores que no se superpongan.
   Esperado: se crea otra instancia con nuevo número y filas propias; la primera conserva
   sus fechas y estado. Cancelar una instancia y repetir la operación también debe dejar la
   cancelada intacta y crear una nueva.
7. En staging, cambiar las fechas de una sola fila técnica para provocar una variante.
   Esperado: la lista separa las variantes y advierte que la programación general no tiene
   fechas/estados uniformes. Restaurar los datos al terminar.

## 4. Activación, cierre y auditoría

Realizar estas pruebas solo en staging. Preparar fechas de prueba y ejecutar:

```bash
python manage.py procesar_periodos_programados --fecha AAAA-MM-DD
```

1. Ejecutar con fecha anterior al inicio. Esperado: no se activa la programación.
2. Ejecutar con fecha igual al inicio. Esperado: todas las delegaciones cambian a **Activo**
   en la misma transacción, registran el inicio efectivo y sincronizan ítems para los
   funcionarios con roles coincidentes.
3. Ejecutar el mismo comando otra vez con la misma fecha. Esperado: no duplica filas,
   avances ni eventos de inicio.
4. Ejecutar con fecha igual al término y, luego, con el día posterior. Esperado: el período
   queda cerrado al vencer; el siguiente se activa cuando corresponde. La salida informa
   cantidades activadas/cerradas.
5. Preparar una superposición en una delegación y otra programación vencida en una segunda.
   Ejecutar el comando. Esperado: informa el conflicto y ninguna delegación cambia estado.

## 5. Traspaso de metas y ponderaciones

Preparar un período activo y uno siguiente para la misma delegación, con un funcionario
de prueba asignado a un rol que tenga metas en ambos.

1. Dejar un ítem pendiente (`avance < meta`) y avanzar. Esperado: una sola transferencia;
   se conserva el avance absoluto, pero la meta y ponderación corresponden a la definición
   del período nuevo.
2. Repetir la meta con el mismo conjunto exacto de roles y nombre con diferencias de
   mayúsculas/espacios. Esperado: se reutiliza el ítem nuevo y se hereda solo el avance.
3. Usar el mismo nombre pero un conjunto distinto de roles. Esperado: son ítems distintos;
   el anterior pendiente se mantiene como ítem heredado.
4. Dejar un ítem completo (`avance >= meta`). Esperado: no se copia avance al período nuevo
   y los ítems/configuración del período nuevo permanecen intactos.
5. Probar ponderaciones configuradas que, junto al ítem heredado, sumen más de 100%.
   Esperado: se normalizan proporcionalmente por funcionario a 100,00%, sin modificar las
   ponderaciones de `ItemMeta`. Funcionarios sin transferencias conservan la configuración
   nueva tal como está.
6. Cerrar primero el período de origen y luego iniciar el siguiente. Esperado: el traspaso
   usa el snapshot de cierre para distinguir los ítems que estaban activos.
7. Repetir la transición. Esperado: no duplica filas ni avance.
8. Editar las metas/roles de la plantilla mientras una instancia esté activa y otra
   programada. Esperado: los cambios se reflejan en la instancia activa y la futura toma la
   configuración vigente al iniciarse; los snapshots cerrados no cambian.

## 6. Regresiones operativas

1. **Actividades:** en el período activo, registrar una actividad, aprobarla y comprobar
   que aumenta una sola vez el avance del ítem actual. Rechazar/corregir otra actividad y
   comprobar la reversión. En la lista de creación, no deben aparecer ítems de períodos
   futuros ni cerrados.
2. **Fecha cerrada:** intentar registrar actividad y compromiso en una fecha dentro de un
   período cerrado. Esperado: ambos formularios bloquean el guardado. En la fecha del
   período activo, el guardado debe seguir funcionando.
3. **Cambio de período:** verificar que actividades y verificaciones antiguas siguen
   vinculadas al mismo `ItemDesempeno`; no deben reasignarse al nuevo período ni duplicar
   avances.
4. **Evidencias:** abrir, revisar y consultar evidencias existentes de los períodos
   anteriores. Esperado: archivos, estado, autor, fecha y vínculo a `ItemMeta` se conservan.
   Aceptar/rechazar una evidencia de prueba y confirmar que el flujo de revisión no cambia.
5. **Ficha y semáforo:** revisar ficha personal, tablero personal y tablero de delegación
   antes y después de la activación. Esperado: solo cuentan los ítems de la programación
   activa; el período, días transcurridos/restantes, topes y colores corresponden a sus
   fechas y parámetros.
6. **Cabecera y resumen:** cambiar la delegación activa en la sesión. Esperado: cambia el
   período mostrado en la cabecera; el resumen global calcula cada delegación con su
   programación activa, incluso cuando están en períodos diferentes.
7. **Metas y exportación:** editar una definición ya programada y verificar que no se
   alteran fechas/estados de sus programaciones. Exportar y comparar períodos; códigos,
   roles, metas y ponderaciones deben conservarse.
8. **Auditoría:** comprobar eventos de creación, edición y transiciones automáticas. Los
   eventos deben identificar período y delegación.

## 7. Puesta en marcha de la tarea diaria

1. Antes de habilitar cron/EventBridge, confirmar que no quedan fechas superpuestas ni
   programaciones vencidas sin revisar. Un conflicto impide toda transición global.
2. Ejecutar una vez en la instancia con la fecha real:

   ```bash
   python manage.py procesar_periodos_programados
   ```

   Revisar la salida, los estados y Auditoría antes de agendarlo.
3. Configurar ejecución diaria después del cambio de fecha local, usando la zona horaria
   `America/Santiago`, el usuario, entorno virtual, directorio de trabajo y variables de
   entorno de Django del servicio web. Enviar stdout/stderr a logs y alertar si el comando
   termina con error o informa conflictos.
4. Confirmar en el siguiente ciclo que el comando se ejecutó una vez y que una segunda
   ejecución manual no duplica efectos.

## Criterios de aprobación

- Migraciones aplicadas y recuentos de datos explicados; no hay conflictos activos ni
  superposiciones no resueltas.
- La programación general incluye todas las delegaciones, y cualquier conflicto impide
  transiciones parciales.
- Activación/cierre y traspaso son idempotentes, y los casos cumplidos, pendientes y
  repetidos producen el resultado esperado.
- Actividades, compromisos, evidencias, fichas, semáforos, cabecera, resúmenes y auditoría
  superan las regresiones descritas.
- La tarea diaria queda configurada y sus logs se pueden consultar.

## Observaciones de alcance

- La configuración real de cron/EventBridge en la instancia no se puede validar desde este
  repositorio; debe comprobarse en el entorno de despliegue.
- La selección de `ItemMeta` en el formulario de evidencias no está filtrada por
  programación/delegación. Este plan verifica que la evidencia histórica no se pierda; si
  se requiere impedir que se adjunten evidencias a metas de otro período, ese control debe
  definirse e implementarse aparte.

## Registro de ejecución

| Caso | Resultado (OK/NO OK) | Fecha/hora | Delegación / IDs | Evidencia / observación |
|---|---|---|---|---|
| Migración y recuentos | | | | |
| Accesos | | | | |
| Fechas y conflictos | | | | |
| Activación/cierre | | | | |
| Traspaso de metas | | | | |
| Regresiones operativas | | | | |
| Tarea diaria | | | | |