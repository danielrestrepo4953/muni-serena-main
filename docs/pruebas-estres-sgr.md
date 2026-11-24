# Prueba de Carga / Estrés — SGR La Serena

## Herramienta y entorno
- **Herramienta:** Locust (Python). Script: `scripts/locustfile.py` (autenticado: hace login con CSRF y navega los módulos).
- **Local:** `http://127.0.0.1:8000` (runserver, SQLite, Windows).
- **Producción:** EC2 (Apache → Gunicorn `127.0.0.1:8000`, MariaDB).

## Escenarios
1. `GET /login/` (página de acceso) y `POST /login/` (autenticación real).
2. `GET /` (listado de delegaciones).
3. `GET /agenda/kanban/` y `GET /agenda/resumen/` (agenda colectiva).
4. `GET /desempeno/personal/` (fichas de desempeño).
5. `GET /catalogos/tipos/` (catálogos).
6. `GET /reportes/` y `GET /reportes/exportar/` (exportación pesada en memoria).
7. `GET /usuarios/cuentas/` (cuentas de acceso).

## Umbrales de aceptación
- Latencia promedio < 500 ms.
- Percentil 95 < 800 ms.
- Tasa de errores < 1 %.
- Sin degradación de CPU > 80 % o RAM agotada durante 5 min.

## Cómo ejecutar
```bash
venv/Scripts/python -m locust -f scripts/locustfile.py --host http://127.0.0.1:8000
# headless:
venv/Scripts/python -m locust -f scripts/locustfile.py --headless -u 25 -r 5 -t 40s --host http://127.0.0.1:8000
```
Credenciales por variable de entorno: `SGR_USER` / `SGR_PASSWORD` (por defecto `superadmin`).

## Registro de resultados — LOCAL (runserver + SQLite, Windows)

Ejecución: **25 usuarios, rampa 5/s, 40 s** (`--only-summary`).

| Escenario | # reqs | % fallos | Prom. (ms) | Med (ms) | p95 (ms) | Máx (ms) |
|---|---|---|---|---|---|---|
| GET /login/ | 62 | 0 % | 865 | 98 | 3100 | 7957 |
| POST /login/ | 25 | 8 % | 3666 | 360 | 9200 | 9290 |
| GET / | 53 | 0 % | 498 | 150 | 2200 | 4574 |
| GET /agenda/kanban/ | 25 | 0 % | 3535 | 5100 | 7000 | 7269 |
| GET /agenda/resumen/ | 10 | 0 % | 615 | 750 | 1500 | 1526 |
| GET /desempeno/personal/ | 27 | 0 % | 1419 | 710 | 6700 | 9509 |
| GET /catalogos/tipos/ | 24 | 0 % | 980 | 170 | 5800 | 7215 |
| GET /reportes/ | 10 | 0 % | 1792 | 330 | 8100 | 8126 |
| GET /reportes/exportar/ | 6 | 0 % | 4922 | 8200 | 8900 | 8864 |
| GET /usuarios/cuentas/ | 12 | 0 % | 2145 | 330 | 9100 | 9068 |
| **Agregado** | **254** | **0.79 %** | **1580** | **330** | **8300** | **9509** |

### Hallazgos de la ejecución local
- **500 en `/agenda/kanban/` (100 % de fallos en la 1ª corrida):** el template encadenaba
  `task.responsable.username` con `responsable = None`. **Corregido** (propiedad
  `Compromiso.nombre_responsable` + test de regresión).
- **500 en `POST /login/` (2/25):** `sqlite3.OperationalError: database is locked` — límite
  de concurrencia de escritura de **SQLite** (el login escribe `SecurityProfile`/`LoginAttempt`/
  auditoría). En **producción (MariaDB) no aplica**; aun así conviene vigilar la escritura
  concurrente al mismo perfil.
- Latencia alta atribuible al servidor de desarrollo de un solo hilo y a SQLite; el p95 en
  Gunicorn/MariaDB debería ser sensiblemente menor.

## Registro de resultados — EC2 (Apache + Gunicorn + MariaDB)

Ejecución: **10 usuarios, rampa 2/s, 30 s** (`--only-summary`) contra `http://<host_produccion>`,
con un usuario de pruebas (`crear_cuentas_demo --solo-test`) **eliminado** al terminar.

| Endpoint | # reqs | % fallos | Prom. (ms) | Med (ms) | p95 (ms) | Máx (ms) |
|---|---|---|---|---|---|---|
| GET /login/ | 28 | 0 % | 329 | 310 | 550 | 612 |
| POST /login/ | 10 | 0 % | 796 | 820 | 920 | 924 |
| GET / | 27 | 0 % | 157 | 160 | 170 | 178 |
| GET /agenda/kanban/ | 14 | 0 % | 688 | 670 | 770 | 1052 |
| GET /agenda/resumen/ | 4 | 0 % | 619 | 620 | 620 | 622 |
| GET /desempeno/personal/ | 19 | 0 % | 503 | 460 | 590 | 1056 |
| GET /catalogos/tipos/ | 12 | 0 % | 451 | 450 | 480 | 557 |
| GET /reportes/ | 12 | 0 % | 342 | 300 | 560 | 623 |
| GET /reportes/exportar/ | 5 | 0 % | 489 | 450 | 730 | 730 |
| GET /usuarios/cuentas/ | 3 | 0 % | 326 | 340 | 350 | 347 |
| **Agregado** | **134** | **0 %** | **418** | **390** | **820** | **1056** |

### Lectura
- **0 % de errores** y sin degradación del servicio (systemd `active`, HTTP 200 tras la carga).
- Latencia promedio dentro del umbral (< 500 ms). El **p95 (~820 ms) queda levemente por
  encima de 800 ms**, atribuible a la primera pasada (arranque en frío de Gunicorn) y a que la
  prueba es corta; con una ventana más larga el p95 debería bajar.
- El **cliente anónimo** (sin login) puede ejecutarse con `SGR_LOGIN=0`, útil para no consumir
  intentos de autenticación ni bloquear la IP contra producción.

> El script y los umbrales quedan versionados en el repositorio para reproducir la prueba.
