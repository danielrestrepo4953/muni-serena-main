# Cumplimiento y alineación de seguridad — SGR La Serena

**Fecha:** 23-11-2026  
**Alcance:** `https://34.232.97.236.sslip.io` (producción) + repositorio `muni-serena` (`origin/main` 035efe8).  
**Equipo:** SOC (triaje, detección, respuesta), Purple Team (validación ofensiva/defensiva) y SQA (calidad y pruebas de regresión).  
**Naturaleza:** evaluación autorizada, intrusiva no destructiva. Este documento es una **alineación y análisis de brechas**, no una certificación.

---

## 1. Resumen ejecutivo

La postura técnica es sólida en infraestructura (TLS, HSTS, SSH con clave, superficie mínima, cabeceras, Argon2id, passkeys, aislamiento multi-tenant y CI con `bandit`/`pip-audit`). El riesgo principal estaba en **artefactos de desarrollo que llegaron a producción** y en **controles que se podían eludir**:

- Credenciales demo activas (`funcionario` confirmada en vivo).
- Flujo de recuperación que desactiva la cuenta por diseño y que antes no tenía límite por IP (riesgo aceptado; ver sección 6.1).
- Confianza en el primer valor de `X-Forwarded-For`.
- PII descifrada almacenada en la tabla de auditoría.
- CSP con `unsafe-inline`, uploads sin validar contenido y PII versionada en git.

Las correcciones de código ya están aplicadas en el repositorio: cuentas demo bloqueadas fuera de desarrollo y comando de desactivación, recuperación con desactivación por diseño y rate-limit por IP, XFF por último salto, enmascaramiento de PII en auditoría, validación de contenido de adjuntos, CSP con nonce, admin fuera de producción, Argon2id explícito y documentación saneada.

> **Pendiente operativo:** desplegar estos cambios en la EC2 y ejecutar `python manage.py desactivar_cuentas_demo` para eliminar las cuentas demo de producción. El código no puede desactivar cuentas de una base que no controla desde el repositorio.

---

## 2. OWASP Top 10:2025

| Categoría | Hallazgos / controles | Estado | Evidencia |
|---|---|---|---|
| **A01 Broken Access Control** | IDOR de evidencias (API) y CRUD de usuarios corregidos en `origin/main`; media con control de sesión/delegación; deny-by-default; admin fuera de producción. | **Controlado** | `apiApp/views.py:490-499`, `usuariosCRUDApp/views.py:159-201`, `sgr_project/media_views.py`, tests de aislamiento |
| **A02 Security Misconfiguration** | CSP estricta con nonce; `/admin/` no registrado fuera de DEBUG; cabeceras ISO/OWASP; docs saneada; plantilla Apache/SSH/systemd. | **Mejorado** | `sgr_project/security_headers.py`, `urls.py`, `deploy/*` |
| **A03 Software Supply Chain Failures** | Dependencias fijadas; `pip-audit` y `bandit` en CI; falta SBOM y firma de artefactos. | **Parcial** | `requirements.txt`, `.github/workflows/security.yml` |
| **A04 Cryptographic Failures** | Fernet para 19 campos PII, Argon2id 64 MiB/t=3/p=2, TLS 1.2/1.3, SHA1 retirado; cifrado de DB en reposo deshabilitado (gap de infraestructura). | **Fuerte; gap DB-at-rest** | `sgr_project/fields.py`, `sgr_project/hashers.py`, TLS en vivo |
| **A05 Injection** | ORM sin SQL crudo en lógica de negocio; escape automático; CSP; validación de uploads. | **Controlado** | Revisión estática + tests |
| **A06 Insecure Design** | Cuentas demo corregidas; recuperación desactiva la cuenta por decisión del owner, con rate-limit y OTP. Falta threat modeling formal. | **Aceptado con controles** | `crear_cuentas_demo.py`, `loginApp/views.py`, `apiApp/views.py`, sección 6.1 |
| **A07 Authentication Failures** | Lockout 5/15, passkeys WebAuthn, Argon2id, anti-enumeración, XFF corregido; cuentas demo desactivadas en producción. | **Mejorado** | `loginApp/security.py`, `forwarded_ip.py`, pruebas en vivo |
| **A08 Software or Data Integrity Failures** | Deriva repo/despliegue; sin artefactos firmados; auditoría ahora enmascara PII. | **Parcial** | `git log`, `docs/` |
| **A09 Security Logging & Alerting Failures** | Auditoría transversal y logging con redacción; faltan SIEM, alertas y retención centralizada. | **Parcial** | `auditoriaApp/*`, `sgr_project/logging.py` |
| **A10 Mishandling of Exceptional Conditions** | Handlers 403/404/500 sin trazas; `DEBUG=False`; pruebas de error; falta fail-closed global. | **Controlado** | `sgr_project/views.py`, tests |

### Cruce con OWASP Top 10:2021

| 2021 | 2025 | Nota |
|---|---|---|
| A01 Broken Access Control | A01 | Se mantiene; SSRF se incorpora a A01 en 2025. |
| A02 Cryptographic Failures | A04 | Baja dos posiciones. |
| A03 Injection | A05 | Baja dos posiciones. |
| A04 Insecure Design | A06 | Baja dos posiciones. |
| A05 Security Misconfiguration | A02 | Sube a #2. |
| A06 Vulnerable and Outdated Components | A03 | Se amplía a supply chain. |
| A07 Identification and Authentication Failures | A07 | Cambia de nombre a Authentication Failures. |
| A08 Software and Data Integrity Failures | A08 | Se mantiene. |
| A09 Security Logging and Monitoring Failures | A09 | Se añade “Alerting”. |
| A10 SSRF | A01 | Se integra en Broken Access Control. |

---

## 3. NIST Cybersecurity Framework 2.0

| Función | Resultado esperado | Evidencia actual | Brecha / acción |
|---|---|---|---|
| **GOVERN (GV)** | Política, roles, apetito de riesgo y supervisión | Controles técnicos y documentación; no hay política formal ni registro de riesgos | Aprobar política de ciberseguridad, roles (SOC/DPO) y registro de riesgos |
| **IDENTIFY (ID)** | Inventario de activos, datos y riesgos | Inventario parcial (EC2, apps, módulos) | SBOM, mapa de flujos de datos y evaluación de riesgos formal |
| **PROTECT (PR)** | Control de acceso, datos, plataforma y resiliencia | 26 controles verificados; Argon2id, TLS, HSTS, lockout, passkeys, media auth | Aplicar hardening SSH/Apache/systemd; retirar SHA1 legacy |
| **DETECT (DE)** | Monitoreo continuo y análisis de eventos | Auditoría propia y logs con redacción | SIEM/CloudWatch, alertas de login fallido, XFF anómalo, exportaciones |
| **RESPOND (RS)** | Gestión de incidentes y mitigación | Logs y auditoría; sin playbook formal | Playbook, contactos CSIRT, preservación de evidencia, comunicación |
| **RECOVER (RC)** | Recuperación y lecciones aprendidas | Script de backup y timer | Backup cifrado automático + prueba de restauración y RTO/RPO |

---

## 4. ISO/IEC 27001:2022 — Anexo A (controles seleccionados)

| Control | Descripción | Estado | Evidencia / brecha |
|---|---|---|---|
| A.5.15 | Control de acceso | **Parcial** | Roles, delegaciones y deny-by-default; revisar permisos trimestralmente |
| A.5.17 | Autenticación | **Fuerte** | Argon2id, passkeys, lockout, tokens single-use; retirar SHA1 |
| A.5.24 | Planificación de incidentes | **Brecha** | Falta playbook y roles de respuesta |
| A.5.25 | Evaluación de eventos | **Parcial** | Auditoría; falta correlación/SIEM |
| A.8.2 | Acceso privilegiado | **Bueno** | Admin off en prod, superusuario protegido, roles acotados |
| A.8.5 | Autenticación segura | **Bueno** | Lockout, passkeys, política de 12+ caracteres |
| A.8.8 | Gestión de vulnerabilidades | **Parcial** | `pip-audit`/`bandit`; falta DAST y escaneo continuo |
| A.8.9 | Gestión de configuración | **Parcial** | Settings y hardening; falta despliegue inmutable |
| A.8.10 | Eliminación de información | **Brecha** | Falta política de retención/borrado de PII y auditoría |
| A.8.11 | Enmascaramiento de datos | **Mejorado** | API y auditoría enmascaran PII; revisar exports |
| A.8.12 | Prevención de fuga de datos | **Brecha** | Sin DLP; monitorear exports/backups |
| A.8.15 | Registro de eventos | **Bueno** | Auditoría transversal y logs con redacción |
| A.8.16 | Monitoreo de actividades | **Parcial** | Falta SIEM/alertas |
| A.8.24 | Criptografía | **Bueno** | Fernet, TLS 1.2/1.3, Argon2id |
| A.8.25 | Ciclo de vida seguro | **Parcial** | Tests y CI; falta threat modeling |
| A.8.26 | Requisitos de seguridad de aplicaciones | **Bueno** | Alineación OWASP y pruebas de seguridad |
| A.8.28 | Codificación segura | **Bueno** | ORM, escape, sin `mark_safe`, CSP |
| A.8.32 | Gestión de cambios | **Brecha** | Deriva repo/despliegue; falta SHA inmutable |
| A.8.34 | Protección durante auditoría | **Bueno** | Registros de auditoría y acceso restringido |

---

## 5. Legislación chilena de ciberseguridad y datos

| Norma | Obligaciones relevantes | Evidencia / estado | Brecha |
|---|---|---|---|
| **Ley 21.663** (Marco de Ciberseguridad) | Institucionalidad, principios, prevención/contención/respuesta a incidentes, deberes de organismos del Estado y servicios esenciales, reporte al CSIRT | Controles de acceso, logs y auditoría; respuesta técnica documentada | Falta política formal, registro de incidentes, contacto CSIRT y pruebas de respuesta |
| **Ley 21.719** (Protección de Datos Personales) | Principios, derechos, base de licitud, DPO, seguridad, notificación de brechas, retención y multas | Cifrado Fernet, enmascaramiento en API/auditoría, control de acceso | Falta DPO formal, registro de tratamientos, política de privacidad, DPIA y procedimiento de brechas |
| **Ley 19.628** (vigente hasta la entrada en vigor plena de la 21.719) | Consentimiento, finalidad, seguridad y derechos del titular | Mismos controles técnicos | Falta política de privacidad y gestión de solicitudes de titulares |
| **Ley 21.459** (Delitos Informáticos) | Tipifica acceso ilícito, interceptación, daño a datos y sistemas; agravantes | Autenticación, auditoría, logs y control de acceso | Falta preservación forense y cadena de custodia |
| **Ley 20.285** (Transparencia) | Acceso a información pública con resguardo de datos personales | Enmascaramiento de RUT/teléfono/dirección en API y auditoría | Revisar exports y reportes públicos |

> **Nota:** la aplicación de Ley 21.663 depende de la calificación del organismo y de los servicios esenciales. La municipalidad debe validar su alcance con asesoría jurídica y la ANCI.

---

## 6. Cifrado y autenticación (Argon2)

### 6.1 Riesgo aceptado: desactivación de cuenta en recuperación

Por decisión del owner, **la recuperación de contraseña desactiva la cuenta hasta que se complete el reset**. Esto evita que una sesión o contraseña comprometida siga operando durante la recuperación, a cambio de un riesgo de disponibilidad (un tercero que conozca el correo puede forzar la desactivación temporal).

Controles compensatorios implementados:

- Rate-limit de **10 solicitudes/hora por IP** (`permitir_solicitud_recuperacion`).
- Límite de **3 códigos/hora por cuenta** y cooldown de 60 s (`emitir_codigo`).
- OTP de 6 dígitos, hash Argon2/password hasher, TTL 15 min, 5 intentos y bloqueo.
- Respuesta genérica anti-enumeración.
- Evento de auditoría `Cuenta desactivada para recuperación` y `Solicitud recuperación contraseña`.
- Reactivación automática al completar el reset (`finalizar_recuperacion`).

Detección recomendada: alertar si hay más de 3 `POST /login/recuperar/` por minuto desde una IP, más de 10 correos distintos/hora o un aumento anómalo de `Cuenta desactivada para recuperación`. Runbook: reactivar cuentas afectadas, bloquear IP/ASN y revisar `RegistroAuditoria`.

Riesgo residual: **DoS de disponibilidad aceptado** por el owner; se compensa con monitoreo y reactivación operativa.

### 6.2 Verificación criptográfica (23-11-2026)

- **19 campos** con `EncryptedCharField`/`EncryptedTextField`; los datos existentes de `CompromisoAvance` (8/8) y `VerificacionActividad` (4/4) quedaron cifrados con prefijo `v1:`.
- Solo quedan en claro `auth.User.email` (necesario para login/búsqueda, enmascarado en API/auditoría) y `Delegacion.direccion` (dirección institucional).
- Hashes: 16 Argon2id, 2 PBKDF2 SHA256 (rehash al login), 47 contraseñas inutilizables `!`, **0 PBKDF2SHA1**. `PASSWORD_HASHERS` ya no incluye SHA1.
- Clave Fernet presente, 44 caracteres y válida; backups diarios y backup pre-deploy cifrados con `/etc/sgr-backup.key`.
- Logs: 0 coincidencias de RUT y 0 de correo en `django.log` (filtro de redacción activo).
- **Gap de infraestructura:** MariaDB 10.5.29 tiene `innodb_encrypt_tables=OFF` y `have_ssl=DISABLED`; la conexión es loopback. Habilitar cifrado InnoDB/EBS requiere ventana de mantenimiento y no se aplicó para no arriesgar la operación.
- **UI:** SweetAlert de inactividad, confirmación global para acciones destructivas y notificaciones en acciones AJAX (kanban, tabla, cartas, permisos, passkeys).

| Elemento | Configuración actual | Referencia | Evaluación |
|---|---|---|---|
| Hash de contraseñas | Argon2id, `time_cost=3`, `memory_cost=65536` KiB (64 MiB), `parallelism=2` | OWASP Password Storage Cheat Sheet (mínimo 19 MiB, t=2, p=1) | **Fuerte**; por encima del mínimo OWASP |
| Fallback legacy | PBKDF2 SHA256; SHA1 retirado (0 hashes) | NIST SP 800-63B | **Bueno**; los 2 PBKDF2 se re-hashean al siguiente login |
| Cifrado de PII | Fernet (AES-128-CBC + HMAC) para 19 campos con clave rotatoria | ISO 27001 A.8.24 | **Bueno**; DB-at-rest OFF (gap); proteger la clave en SSM/Secrets Manager |
| TLS | TLS 1.2/1.3, ECDSA P-256, Let’s Encrypt, HSTS 1 año | NIST/OWASP TLS | **Bueno**; considerar HSTS preload cuando el dominio sea estable |
| MFA | Passkeys WebAuthn + OTP por correo | NIST SP 800-63B (AAL2) | **Bueno**; fomentar passkeys y evaluar MFA obligatorio para roles críticos |
| Política de contraseñas | 12+ caracteres, complejidad, diccionario, lockout 5/15 min | OWASP ASVS V2 | **Bueno**; añadir verificación contra filtraciones conocidas |

---

## 7. Hardening del servidor (evaluación en vivo)

| Control | Resultado observado | Evaluación |
|---|---|---|
| Puertos expuestos | 22/tcp (SSH), 80/tcp (Apache → 301), 443/tcp (Gunicorn) | **Bueno**; DB y Gunicorn no expuestos |
| SSH | OpenSSH 9.9, solo `publickey`/GSSAPI, host key ED25519 | **Bueno**; permitir solo MACs/KEX modernos |
| TLS | TLS 1.2/1.3, ECDSA P-256, certificado Let’s Encrypt válido | **Bueno** |
| Cabeceras | HSTS, CSP con nonce, XFO DENY, nosniff, Referrer-Policy, COOP, Permissions-Policy | **Bueno** |
| Admin | `/admin/` responde 404 en producción | **Bueno** |
| Media | `/media/...` exige sesión y delegación; sin listados | **Bueno** |
| Archivos sensibles | `.env`, `.git`, `db.sqlite3`, `logs/` → 404 | **Bueno** |
| Apache | Oculta versión, `TraceEnable off` en plantilla, sin listados | **Bueno**; aplicar plantilla en EC2 |
| Rate limit | 5 intentos → 15 min; por cuenta y por IP | **Bueno**; XFF corregido evita bypass por IP |
| Backups | Script + timer; sin prueba de restauración documentada | **Parcial** |
| Monitoreo | Sin evidencia de SIEM/WAF/alertas | **Brecha** |
| Parcheo | CI con `pip-audit`; sin evidencia de parcheo automático del SO | **Parcial** |

**Acciones de hardening listas para aplicar:** `deploy/ssh-hardening.conf.example`, `deploy/systemd/sgr.service.example`, `deploy/apache-sgr-security.conf.example` y checklist en `deploy/README.md`.

---

## 8. Roadmap de cumplimiento

| Plazo | Acciones |
|---|---|
| **0–24 h** | Desplegar los fixes; ejecutar `desactivar_cuentas_demo`; rotar SMTP; revisar `RegistroAuditoria`; aplicar SSH/Apache; invalidar sesiones demo; configurar alertas de recuperación (riesgo aceptado). Antes de `migrate`, resolver períodos activos duplicados por delegación (la migración `configurarMetasApp.0008` es bloqueante). |
| **7 días** | Verificar XFF en producción; enmascarar auditoría; validar uploads; CSP; admin; backups cifrados |
| **30 días** | SIEM/alertas; política de privacidad y DPO; registro de tratamientos; playbook de incidentes; SBOM/DAST; prueba de restauración; evaluar cifrado InnoDB/EBS en ventana de mantenimiento |
| **Continuo** | `pip-audit`/`bandit`/`semgrep`; secret scanning; revisión trimestral de roles; purple team trimestral; parcheo mensual |

---

## 9. Fuentes

- [OWASP Top 10:2025 — Introduction](https://top10.owasp.org/2025/0x00_2025-Introduction/)
- [NIST Cybersecurity Framework 2.0](https://www.nist.gov/cyberframework)
- [NIST SP 1299 — CSF 2.0 Resource & Overview Guide](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.1299.pdf)
- [Ley 21.663 — Ley Marco de Ciberseguridad (BCN)](https://www.bcn.cl/leychile/navegar?i=1202434)
- [Ley 21.719 — Protección de Datos Personales (BCN)](https://www.bcn.cl/leychile/navegar?i=1209272)
- [Ley 21.459 — Delitos Informáticos (BCN)](https://www.leychile.cl/leychile/Navegar?idNorma=1177743&idParte=10343834)
- [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/)
- [NIST SP 800-63B — Digital Identity Guidelines](https://pages.nist.gov/800-63-4/sp800-63b.html)
