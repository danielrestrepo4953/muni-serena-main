# Informe de Pruebas Funcionales — SGR La Serena (2ª evaluación)

Ejecutadas con `python manage.py test --settings=sgr_project.test_settings` (76 tests, OK).

## Matriz funcional

| Requisito | Módulo | Precondiciones | Pasos | Resultado esperado | Resultado obtenido | Estado |
|---|---|---|---|---|---|---|
| Login usuario/correo | loginApp | Cuenta activa con correo verificado | POST `/login/` con username o email + clave | Redirige a `/login/perfil/` | 302 → `/login/perfil/` | Aprobado |
| Login incorrecto | loginApp | Cuenta existente | 5 intentos con clave errónea | Bloqueo 15 min | Bloqueo tras 5 intentos | Aprobado |
| Recuperación (3 pasos) | loginApp | Cuenta con correo | Solicitar → validar OTP → nueva clave | Cambia clave y reactiva cuenta | Cambio verificado | Aprobado |
| OTP incorrecto no descuenta login | loginApp | OTP emitido | 5 códigos erróneos | No bloquea el login | `LoginAttempt` = 0, login OK | Aprobado |
| Ingreso de atención | atencionCiudadanaApp | Tipo y sub atención activos | Crear con tipo/sub | Registra delegación/responsable/fecha | Registro automático | Aprobado |
| Dependencia tipo/sub atención | atencionCiudadanaApp | Sub de otro tipo | Enviar sub que no corresponde al tipo | Rechazo con error | 200 + error "no corresponde al tipo" | Aprobado |
| Validación de nombre/correo/fecha | varios | Formularios | Enviar caracteres inválidos | Rechazo con mensaje por campo | Rechazo verificado | Aprobado |
| Exportar a Excel | reportesApp + CRUDs | Registros filtrados | GET exportar | `.xlsx` sin contraseñas/tokens | Respuesta `application/vnd...sheet` | Aprobado |
| Paginación + total | listados | > 10 registros | GET listado | Paginador y total | `Total de resultados` + `page=2` | Aprobado |
| Cambio de delegación | loginApp | Multi-delegación | POST cambiar-delegacion | Actualiza contexto | Sesión actualizada | Aprobado |
