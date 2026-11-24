# Auditoría de seguridad — SGR web (Django)

> **Actualización 23-11-2026:** la alineación con OWASP Top 10:2025, NIST CSF 2.0,
> ISO/IEC 27001:2022 y leyes chilenas (21.663, 21.719, 19.628, 21.459) está en
> `docs/Cumplimiento-OWASP2025-NIST-CSF2-ISO27001-Leyes-CL.md`. Las remediaciones
> de código y los controles de hardening están en ese documento y en `deploy/`.

> **Orden:** esta es la **segunda auditoría**, realizada después de
> `docs/Auditoria-Inicial.md`. Aquí solo se audita la **web Django**. La seguridad de la app
> Android se audita en `ProyectoIntegradoMuni/docs/SEGURIDAD.md`.
>
> **Alcance:** código `d20b63e` + documentación `eb79a10`; instancia EC2
> `<host_produccion>` (`/var/www/muni-serena`). Revisión de código, configuración, secretos,
> permisos, uploads, sesión/TLS, auditoría e infraestructura.
>
> **Identidad visual:** cualquier remediación de UI debe mantener el rojo institucional
> `--sgr-red: #b80003`, Bootstrap local (sin CDN), Bootstrap Icons y SweetAlert2. No se
> cambiaron estilos en esta auditoría.

## 1. Método y evidencia

- Revisión estática de `models.py`, `views.py`, `forms.py`, `urls.py`, `settings.py`,
  decoradores, API, plantillas y comandos.
- Revisión de configuración real de EC2 (settings, `.env`, Apache, servicios) sin imprimir
  valores secretos.
- Verificación de `.env` en working tree, índice y **todo el historial** de Git.
- 182 tests OK (`sgr_project.test_settings`).
- No se ejecutó `pip-audit`/`bandit` localmente (no instalados); el workflow de CI los ejecuta.

## 2. Verificación de secretos y `.env`

| Control | Resultado | Evidencia |
|---|---|---|
| `.env` real trackeado | **No** | `git ls-files` solo muestra `.env.example` |
| `.env` real en historial | **No** | `git rev-list --all --objects` sin objeto `.env`; `git log -- .env` vacío |
| `.env` en working tree | Existe, ignorado por `.gitignore` (`*.env`) | `git check-ignore -v .env` |
| Permisos `.env` local | `600` | `stat -c %a .env` |
| Permisos `.env` EC2 | `600 <usuario_ssh>:apache` | `stat` por SSH |
| Placeholders en repo | Solo `.env.example` y README | sin credenciales reales |
| Clave de cifrado dev vs prod | **Misma clave** (verificado por hash, sin imprimirla) | comparación local/EC2 |
| `DJANGO_SECRET_KEY` dev vs prod | Distinta | comparación por hash |
| `DEBUG` producción | `False` | `manage.py shell` |
| `ALLOWED_HOSTS` | `127.0.0.1`, `localhost`, IP EC2 | `manage.py shell` |

**Conclusión:** no se subió el `.env` ni en este cambio ni en el historial. El riesgo abierto es
la **reutilización de `FIELD_ENCRYPTION_KEY`** entre dev y producción: si se compromete una,
se pueden descifrar datos de la otra.

## 3. Hallazgos de seguridad

Escala: probabilidad/impacto 1–5; riesgo = probabilidad × impacto.
Crítico ≥ 20; Alto 12–19; Medio 6–11; Bajo ≤ 5.

| ID | Hallazgo | Evidencia | Prob. | Impacto | Riesgo | Remediación |
|---|---|---|---:|---:|---:|---|
| SEC-01 | `/media/` público sin autenticación: Apache sirve todas las evidencias y adjuntos por URL | `/etc/httpd/conf.d/sgr.conf`: `Alias /media/`, `Require all granted`, `ProxyPass /media/ !`; 14 archivos en `media/` | 5 | 5 | **25 Crítico** | Servir MEDIA por vista autenticada o `X-Accel-Redirect`; sacar de docroot; `Options -Indexes`; filtrar por delegación; retención |
| SEC-02 | Sin TLS: sesión, credenciales y datos viajan en HTTP; cookies sin `Secure` | `SESSION_COOKIE_SECURE=False`, `CSRF_COOKIE_SECURE=False`, `SECURE_SSL_REDIRECT=False`, `SECURE_HSTS_SECONDS=0`; `http://<host_produccion>` responde 200 | 4 | 4 | **16 Alto** | Dominio + TLS (Nginx/Certbot) o túnel/VPN; activar flags; HSTS gradual; no exponer HTTP público |
| SEC-03 | `FIELD_ENCRYPTION_KEY` compartida entre dev y producción | Hash de la clave local = hash EC2 (sin imprimir valor) | 3 | 5 | **15 Alto** | Rotar clave de producción con `rotar_clave_cifrado --new-key`; separar entornos; backup previo |
| SEC-04 | IDOR en `api_validar_evidencia`: valida evidencia de otra delegación por ID y no exige `evidencias.edit` | `apiApp/views.py`: `Evidencia.objects.filter(pk=...)` sin `aplicar_filtro_delegacion`; solo `api_capability_required('valida_evidencias')` | 4 | 4 | **16 Alto** | Filtrar por delegación y agregar `api_permission_required('evidencias.edit')` |
| SEC-05 | Sin respaldo automatizado ni prueba de restauración | Solo `mysqldump` manual en el flujo; sin cron/backup verificado | 3 | 5 | **15 Alto** | Cron diario, retención, backup fuera de la instancia y restore probado (RPO/RTO) |
| SEC-06 | `buscar_global` sin permiso `reportes.view` | `reportesApp/views.py::buscar_global` sin decorador; solo `LoginRequiredMiddleware` | 4 | 3 | **12 Alto** | Agregar `@role_permission_required('reportes.view')` |
| SEC-07 | `agregar_comentario` sin permiso, validación de objeto ni aislamiento por delegación | `auditoriaApp/views.py`: solo `@require_POST`; acepta `content_type`/`object_id` arbitrarios | 3 | 4 | **12 Alto** | Validar modelo permitido, objeto existente, permiso y delegación; rate limit |
| SEC-08 | Uploads de `ActividadesApp` sin tamaño máximo ni antivirus | `ActividadesApp/forms.py`: solo `FileExtensionValidator`; no `size`/contenido | 3 | 4 | **12 Alto** | Límite de tamaño, validación real, cuarentena/antivirus, nombres seguros |
| SEC-09 | `ActividadesApp` no audita altas/cambios | No llama `registrar_evento`; no está en `AUDITED_APPS` | 4 | 4 | **16 Alto** | Añadir a `AUDITED_APPS` o registrar eventos en las vistas |
| SEC-10 | `api_tubo` y `api_subir_evidencia` sin permisos de módulo | `apiApp/views.py`: solo `@api_login_required`; no `agenda.view`/`evidencias.create` | 3 | 4 | **12 Alto** | `@api_permission_required('agenda.view')` y `('evidencias.create')` |
| SEC-11 | `exportar_cuentas` exporta RUT y correo sin enmascarar | `usuariosCRUDApp/views.py`: incluye `perfil.rut`, `cuenta.email`; reportes sí enmascaran | 3 | 4 | **12 Alto** | Reutilizar `_enmascarar_rut`/`_enmascarar_telefono`; omitir/enmascarar correo |
| SEC-12 | `api_social_cases` devuelve RUT, dirección y teléfono completos | `apiApp/views.py::_serializar_caso_social` | 3 | 4 | **12 Alto** | Minimizar campos, enmascarar y auditar acceso; exigir HTTPS |
| SEC-13 | `api_login` cuenta doble los fallos y su 403 `email_not_verified` es inalcanzable | `user_login_failed` incrementa y `api_login` vuelve a llamar `registrar_login_fallido`; `VerifiedModelBackend` rechaza antes del chequeo | 3 | 3 | **9 Medio** | Un solo contador; verificar contraseña antes del backend o usar un backend/forma específica |
| SEC-14 | `/admin/` sigue expuesto | `sgr_project/urls.py`: `path('admin/', admin.site.urls)`; test espera `/admin/login/` 200 | 3 | 3 | **9 Medio** | Restringir por IP/VPN, renombrar, 2FA; mantener auditoría |
| SEC-15 | `rotar_clave_cifrado` imprime la nueva clave en stdout | `loginApp/management/commands/rotar_clave_cifrado.py:78` | 2 | 4 | **8 Medio** | No imprimir la clave; escribir en archivo seguro con permisos y rotación |
| SEC-16 | `ActividadesApp` autoriza por **nombre de rol** | `_tiene_vision_delegacion` usa `rol__nombre__in={Delegado, Alcalde, Coordinador, Administrador}` | 3 | 3 | **9 Medio** | Usar permisos/capacidades y `aplicar_filtro_delegacion` |
| SEC-17 | SELinux en `Permissive` | Config actual de EC2; `Enforcing` rompería gunicorn sin relabel | 3 | 3 | **9 Medio** | Relabel/política y probar en ventana con rollback |
| SEC-18 | Dependencias sin pin exacto y sin `pip-audit` local | `requirements.txt` con rangos (`Django>=5.1,<6.0`, etc.); herramientas no instaladas localmente | 3 | 3 | **9 Medio** | Pinear versiones, lockfile, `pip-audit`/`bandit` en CI y local |
| SEC-19 | Sin MFA para cuentas críticas | Login usuario/correo + contraseña/OTP; sin segundo factor | 2 | 4 | **8 Medio** | MFA/TOTP para Alcalde/Administrador y acceso a `/admin/` |
| SEC-20 | `api_password_reset_request` sin límite por IP | Solo cooldown por perfil (60 s); sin throttle por IP | 3 | 3 | **9 Medio** | Rate limit por IP/email y captcha/umbral |
| SEC-21 | `api_me` devuelve correo y roles | `apiApp/views.py`: autenticado; sin minimización | 2 | 2 | **4 Bajo** | Devolver solo lo necesario para la app |

### Controles que sí están bien

- `.env` fuera de Git y con permisos `600`.
- `DEBUG=False` y `ALLOWED_HOSTS` acotado en producción.
- `X_FRAME_OPTIONS=DENY`, CSP, `nosniff`, `Referrer-Policy`, `Permissions-Policy`.
- Contraseñas Argon2id, mínimo 12, complejidad y bloqueo de comunes.
- OTP hasheado, un solo uso, 15 min, máx. 5 intentos.
- Recuperación por token firmado de 30 min y un solo uso; cuenta desactivada durante el proceso.
- Bloqueo de login por cuenta/IP (5 intentos/15 min) y auditoría de login/fallo.
- Cifrado Fernet de campos sensibles e índice ciego HMAC.
- `RegistroAuditoria` inmutable desde la UI y admin read-only.
- `fail2ban`, SSH endurecido, MariaDB en `127.0.0.1`, phpMyAdmin con Basic Auth.
- Exportación de reportes con máscara de RUT/teléfono y saneo de fórmulas.

## 4. Matriz de riesgo consolidada

| Nivel | Hallazgos | Acción |
|---|---|---|
| Crítico | SEC-01 | P0 inmediato: cerrar `/media/` público |
| Alto | SEC-02, SEC-03, SEC-04, SEC-05, SEC-06, SEC-07, SEC-08, SEC-09, SEC-10, SEC-11, SEC-12 | P1 antes de exponer la app a usuarios reales |
| Medio | SEC-13, SEC-14, SEC-15, SEC-16, SEC-17, SEC-18, SEC-19, SEC-20 | P2 en el siguiente sprint |
| Bajo | SEC-21 | P3 |

## 5. Plan de remediación

### P0 — inmediato
1. **MEDIA:** mover `media/` fuera del docroot o servir por vista autenticada con
   `X-Accel-Redirect`; retirar `Alias /media/` público y `Require all granted`.
2. **TLS:** dominio + certificado o túnel/VPN; activar `SESSION_COOKIE_SECURE`,
   `CSRF_COOKIE_SECURE`, `SECURE_SSL_REDIRECT` y HSTS cuando exista HTTPS.

### P1 — antes de usuarios reales
3. Filtrar `api_validar_evidencia` por delegación y exigir `evidencias.edit`.
4. Agregar permisos a `api_tubo` y `api_subir_evidencia`.
5. `buscar_global` con `reportes.view`; `agregar_comentario` con permiso/objeto/delegación.
6. Límite de tamaño y antivirus en `ActividadesApp`; auditoría de la app.
7. Enmascarar `exportar_cuentas` y minimizar `api_social_cases`.
8. Rotar `FIELD_ENCRYPTION_KEY` de producción y separar entornos.
9. Backup automático + restore probado.

### P2 — siguiente sprint
10. Corregir doble conteo de `api_login` y el 403 inalcanzable.
11. Restringir `/admin/` por IP/VPN/2FA.
12. No imprimir claves en `rotar_clave_cifrado`.
13. Reemplazar autorización por nombre de rol en `ActividadesApp`.
14. SELinux: relabel/política con rollback.
15. Pinear dependencias y ejecutar `pip-audit`/`bandit` en CI/local.
16. MFA para Alcalde/Administrador.

## 6. Verificación recomendada

```bash
# Secretos
git ls-files | grep -E '(^|/)\.env($|\.)'          # solo .env.example
git rev-list --all --objects | grep -E ' \.env$'   # vacío
stat -c '%a %U %G %n' .env                         # 600

# Configuración de producción
python manage.py shell -c "from django.conf import settings; print(settings.DEBUG, settings.SESSION_COOKIE_SECURE, settings.CSRF_COOKIE_SECURE, settings.SECURE_SSL_REDIRECT, settings.SECURE_HSTS_SECONDS)"

# Permisos de API
grep -n "def api_tubo\|def api_subir_evidencia\|def api_validar_evidencia" -B 4 apiApp/views.py

# Apache MEDIA
grep -nE "Alias /media|Require all granted|ProxyPass /media" /etc/httpd/conf.d/sgr.conf

# Tests
python manage.py test --settings=sgr_project.test_settings   # 182 OK
```

## 7. Conclusión

La web tiene controles sólidos de autenticación, contraseñas, cifrado en reposo, auditoría y
endurecimiento del servidor. Los riesgos que impiden un estado “Verde” son: **MEDIA público**,
**ausencia de TLS**, **clave Fernet compartida**, **IDOR en la API de evidencias** y **backup
no automatizado**. Corregidos esos cinco puntos, el nivel de seguridad pasa de **Rojo/Amarillo**
a **Verde** para el alcance académico, manteniendo la identidad visual institucional
(`#b80003`, Bootstrap local, sin CDN).
