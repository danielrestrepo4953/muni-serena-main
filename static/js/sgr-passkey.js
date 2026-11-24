(function () {
    'use strict';

    function b64urlToBytes(value) {
        var texto = String(value || '').replace(/-/g, '+').replace(/_/g, '/');
        while (texto.length % 4) { texto += '='; }
        var binario = window.atob(texto);
        var bytes = new Uint8Array(binario.length);
        for (var i = 0; i < binario.length; i += 1) {
            bytes[i] = binario.charCodeAt(i);
        }
        return bytes;
    }

    function bytesToB64url(buffer) {
        var bytes = new Uint8Array(buffer);
        var binario = '';
        for (var i = 0; i < bytes.length; i += 1) {
            binario += String.fromCharCode(bytes[i]);
        }
        return window.btoa(binario).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    }

    function csrfToken() {
        var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return match ? decodeURIComponent(match[1]) : '';
    }

    function csrfFromForm() {
        var input = document.querySelector('input[name="csrfmiddlewaretoken"]');
        return input ? input.value : '';
    }

    function postJson(url, cuerpo) {
        return window.fetch(url, {
            method: 'POST',
            credentials: 'same-origin',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken() || csrfFromForm(),
                'X-Requested-With': 'XMLHttpRequest',
                'Accept': 'application/json',
            },
            body: JSON.stringify(cuerpo || {}),
        }).then(function (respuesta) {
            return respuesta.json().catch(function () { return {}; }).then(function (datos) {
                return { status: respuesta.status, data: datos };
            });
        });
    }

    function decodificarOpciones(opciones) {
        var copia = Object.assign({}, opciones);
        copia.challenge = b64urlToBytes(opciones.challenge);
        if (opciones.user && opciones.user.id) {
            copia.user = Object.assign({}, opciones.user, { id: b64urlToBytes(opciones.user.id) });
        }
        ['allowCredentials', 'excludeCredentials'].forEach(function (clave) {
            if (opciones[clave]) {
                copia[clave] = opciones[clave].map(function (item) {
                    return Object.assign({}, item, { id: b64urlToBytes(item.id) });
                });
            }
        });
        return copia;
    }

    function credencialAJson(credencial) {
        if (credencial.toJSON) { return credencial.toJSON(); }
        var respuesta = credencial.response || {};
        var salida = {
            id: credencial.id,
            rawId: bytesToB64url(credencial.rawId),
            type: credencial.type,
            response: {},
        };
        ['clientDataJSON', 'attestationObject', 'authenticatorData', 'signature', 'userHandle']
            .forEach(function (clave) {
                if (respuesta[clave]) { salida.response[clave] = bytesToB64url(respuesta[clave]); }
            });
        if (respuesta.getTransports) {
            try { salida.response.transports = respuesta.getTransports(); } catch (error) { /* opcional */ }
        }
        return salida;
    }

    function mostrarMensaje(elemento, texto, esError) {
        if (!elemento) { return; }
        elemento.textContent = texto;
        elemento.classList.toggle('text-danger', Boolean(esError));
        elemento.classList.toggle('text-muted', !esError);
    }

    function mensajeHttps(boton, elemento) {
        elemento.textContent = 'Passkeys requiere una conexión HTTPS. Abre ';
        var enlace = document.createElement('a');
        enlace.href = boton.dataset.passkeyHttpsUrl;
        enlace.textContent = boton.dataset.passkeyHttpsUrl;
        elemento.appendChild(enlace);
        elemento.classList.add('text-danger');
    }

    function iniciarLogin() {
        var boton = document.getElementById('passkey-login');
        if (!boton) { return; }
        var mensaje = document.getElementById('passkey-mensaje');
        if (!window.isSecureContext || !window.PublicKeyCredential) {
            boton.disabled = true;
            mensajeHttps(boton, mensaje);
            return;
        }
        boton.addEventListener('click', function () {
            boton.disabled = true;
            mostrarMensaje(mensaje, 'Esperando tu passkey…', false);
            postJson(boton.dataset.passkeyOptions, {}).then(function (opciones) {
                if (opciones.status !== 200) {
                    throw new Error(opciones.data.error || 'No se pudieron obtener las opciones.');
                }
                return navigator.credentials.get({ publicKey: decodificarOpciones(opciones.data) });
            }).then(function (credencial) {
                return postJson(boton.dataset.passkeyEndpoint, {
                    credential: credencialAJson(credencial),
                });
            }).then(function (resultado) {
                if (resultado.status === 200 && resultado.data.ok) {
                    var destino = resultado.data.redirect || '/login/perfil/';
                    if (window.Swal) {
                        window.Swal.fire({
                            title: 'Passkey validada',
                            text: 'Iniciando sesión…',
                            icon: 'success',
                            timer: 700,
                            showConfirmButton: false,
                        }).then(function () {
                            window.location.href = destino;
                        });
                    } else {
                        window.location.href = destino;
                    }
                    return;
                }
                throw new Error(resultado.data.error || 'Passkey no válida.');
            }).catch(function (error) {
                boton.disabled = false;
                mostrarMensaje(mensaje, 'No se pudo iniciar con passkey: ' + error.message, true);
                if (window.Swal) {
                    window.Swal.fire({
                        title: 'Passkey',
                        text: error.message,
                        icon: 'error',
                        confirmButtonText: 'Aceptar',
                        confirmButtonColor: '#990000',
                    });
                }
            });
        });
    }

    function iniciarRegistro() {
        var boton = document.getElementById('passkey-registrar');
        if (!boton) { return; }
        var mensaje = document.getElementById('passkey-mensaje');
        if (!window.isSecureContext || !window.PublicKeyCredential) {
            boton.disabled = true;
            mensajeHttps(boton, mensaje);
            return;
        }
        boton.addEventListener('click', function () {
            var nombreInput = document.getElementById('passkey-nombre');
            var nombre = nombreInput ? nombreInput.value.trim() : '';
            boton.disabled = true;
            mostrarMensaje(mensaje, 'Creando passkey…', false);
            postJson(boton.dataset.passkeyOptions, {}).then(function (opciones) {
                if (opciones.status !== 200) {
                    throw new Error(opciones.data.error || 'No se pudieron obtener las opciones.');
                }
                return navigator.credentials.create({ publicKey: decodificarOpciones(opciones.data) });
            }).then(function (credencial) {
                return postJson(boton.dataset.passkeyEndpoint, {
                    credential: credencialAJson(credencial),
                    nombre: nombre,
                });
            }).then(function (resultado) {
                if (resultado.status === 200 && resultado.data.ok) {
                    if (window.Swal) {
                        window.Swal.fire({
                            title: 'Passkey registrada',
                            text: 'Ya puedes usarla para iniciar sesión.',
                            icon: 'success',
                            confirmButtonText: 'Aceptar',
                            confirmButtonColor: '#990000',
                        }).then(function () {
                            window.location.reload();
                        });
                    } else {
                        window.location.reload();
                    }
                    return;
                }
                throw new Error(resultado.data.error || 'No se pudo registrar.');
            }).catch(function (error) {
                boton.disabled = false;
                mostrarMensaje(mensaje, 'No se pudo registrar la passkey: ' + error.message, true);
                if (window.Swal) {
                    window.Swal.fire({
                        title: 'Passkey',
                        text: error.message,
                        icon: 'error',
                        confirmButtonText: 'Aceptar',
                        confirmButtonColor: '#990000',
                    });
                }
            });
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () {
            iniciarLogin();
            iniciarRegistro();
        });
    } else {
        iniciarLogin();
        iniciarRegistro();
    }
})();
