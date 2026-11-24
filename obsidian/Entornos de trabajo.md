---
title: Entornos de trabajo
tags:
  - sgr
  - entornos
  - ops
type: documento
---

# Entornos de trabajo

El proyecto se trabaja desde **dos máquinas** y se despliega en **EC2**. Es importante no mezclar rutas ni comandos: lo que sirve en Linux no siempre sirve en Windows.

## Resumen

| Entorno | Quién | SO | Rol |
|---|---|---|---|
| **Linux (weedw)** | weedw | Linux | Desarrollo original y despliegue (SSH a EC2) |
| **Windows (Remii)** | Remii | Windows 11 | Desarrollo local, app Android, memoria Obsidian |
| **EC2** | compartido | Amazon Linux 2023 | Producción (Django + PHP IoT + MariaDB) |

## Rutas

| Recurso | Linux (weedw) | Windows (Remii) |
|---|---|---|
| Proyecto Django | — | `C:\Users\Remii\muni-serena` |
| App Android IoT | `/home/weedw/IoT/Ejemplo1/` | `C:\Users\Remii\StudioProjects\IoT_muni_sgr` |
| Venv | `venv/bin/activate` | `venv\Scripts\activate` |
| Dump SQL legacy | `/home/weedw/DB_sgr_serena.sql` | copia en el repo (`DB_sgr_serena.sql`) |
| Llave SSH EC2 | `<ruta_llave_privada>` | `<ruta_llave_privada>` (copiada a `~/.ssh/` para SSH) |
| Memoria Obsidian | (dentro del repo: `obsidian/`) | `obsidian/` en el repo y copia en `Downloads\Archive\muni_sgr` |

## Comandos

**Windows (Remii):**
```bat
cd C:\Users\Remii\muni-serena
venv\Scripts\activate
python manage.py migrate
python manage.py runserver
```

**Linux (weedw):**
```bash
source venv/bin/activate
python manage.py migrate
python manage.py runserver
```

## Dependencias

- `requirements.txt` incluye `mysqlclient` y `gunicorn`, que son **solo para Linux/producción**.
- En **Windows** no se instalan; se usan: `Django`, `python-dotenv`, `cryptography`, `argon2-cffi`, `openpyxl`.

## Base de datos

- **EC2 (producción):** MariaDB `sgr_laserena` (Django) y `pnkcl_iot` (IoT PHP).
- **Windows (local):** SQLite (`DB_ENGINE=sqlite` en el `.env`), sin MySQL.
- `db.sqlite3` y `.env` están en `.gitignore`: no se suben al repo.

## EC2

- Servidor: `<usuario_ssh>@<host_produccion>`.
- Django en `/var/www/muni-serena` (systemd `sgr.service`, gunicorn `127.0.0.1:8000`, Apache).
- Backend IoT PHP en `/var/www/iot` (ver [[iotBackendEc2]] si existe la nota).

Ver también [[Despliegue]] y [[Guía para agentes (Command Code)]].
