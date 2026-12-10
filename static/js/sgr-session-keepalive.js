(function () {
    'use strict';

    var url = document.body.dataset.sessionPingUrl;
    if (!url) return;

    var minutos = Number(document.body.dataset.sessionIdleMinutes || 10);
    var avisoMs = 60000;
    var intervaloMs = 60000;
    var vence = 0;
    var actividad = 0;
    var actividadConfirmada = 0;
    var proximoLatido = 0;
    var proximoIntento = 0;
    var ocupado = false;
    var aviso = null;
    var mensaje = null;
    var canal = typeof BroadcastChannel === 'function'
        ? new BroadcastChannel('sgr-vigencia-sesion') : null;

    function ocultarAviso() {
        if (aviso) aviso.hidden = true;
    }

    function mostrarAviso(texto) {
        if (!aviso) {
            aviso = document.createElement('div');
            aviso.className = 'alert alert-warning position-fixed bottom-0 end-0 m-3 shadow';
            aviso.style.zIndex = '2000';
            aviso.setAttribute('role', 'status');
            mensaje = document.createElement('span');
            var seguir = document.createElement('button');
            seguir.type = 'button';
            seguir.className = 'btn btn-sm btn-outline-dark ms-2';
            seguir.textContent = 'Seguir conectado';
            seguir.addEventListener('click', function () {
                actividad = Date.now();
                consultar(true);
            });
            aviso.append(mensaje, seguir);
            document.body.append(aviso);
        }
        if (mensaje.textContent !== texto) mensaje.textContent = texto;
        aviso.hidden = false;
    }

    async function consultar(renovar) {
        if (ocupado) return;
        ocupado = true;
        var inicio = Date.now();
        var actividadEnviada = actividad;
        var destino = new URL(url, window.location.href);
        if (!renovar) destino.searchParams.set('estado', '1');

        try {
            var respuesta = await fetch(destino, {
                credentials: 'same-origin',
                cache: 'no-store',
                redirect: 'follow',
                headers: { 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json' },
                signal: AbortSignal.timeout(8000)
            });
            if (respuesta.status === 401 || (respuesta.redirected &&
                new URL(respuesta.url).pathname === '/login/')) {
                var login = new URL('/login/', window.location.href);
                login.searchParams.set('next', location.pathname + location.search);
                login.searchParams.set('inactividad', '1');
                login.searchParams.set('minutos', String(minutos));
                window.location.assign(login);
                return;
            }
            if (!respuesta.ok) throw new Error('No se pudo consultar la sesión');
            var datos = await respuesta.json();
            if (datos.ok !== true || !Number.isFinite(datos.restante_ms)) {
                throw new Error('Respuesta de sesión inesperada');
            }

            vence = inicio + datos.restante_ms;
            if (renovar) {
                actividadConfirmada = actividadEnviada;
                proximoLatido = inicio + intervaloMs;
                if (canal) canal.postMessage(vence);
            }
            if (vence - Date.now() > avisoMs) ocultarAviso();
        } catch (error) {
            proximoIntento = Date.now() + 5000;
            if (vence && vence - Date.now() <= avisoMs) {
                mostrarAviso('No se pudo confirmar la sesión. Tus cambios siguen en el formulario.');
            }
        } finally {
            ocupado = false;
        }
    }

    function revisar() {
        var ahora = Date.now();
        if (document.hidden || ocupado || ahora < proximoIntento) return;
        var restante = vence - ahora;
        var actividadReciente = actividad > actividadConfirmada && ahora - actividad < intervaloMs;

        if (actividadReciente && (ahora >= proximoLatido || restante <= avisoMs)) {
            consultar(true);
        } else if (restante <= 0) {
            consultar(false);
        } else if (restante <= avisoMs) {
            mostrarAviso('La sesión vence en ' + Math.ceil(restante / 1000) + ' s.');
        }
    }

    function marcarActividad(evento) {
        if (!evento.isTrusted || document.hidden || (aviso && aviso.contains(evento.target))) return;
        actividad = Date.now();
        revisar();
    }

    if (canal) {
        canal.onmessage = function (evento) {
            if (typeof evento.data === 'number' && evento.data > vence) {
                vence = evento.data;
                if (vence - Date.now() > avisoMs) ocultarAviso();
            }
        };
    }

    ['pointerdown', 'pointermove', 'touchstart', 'keydown', 'input', 'change', 'scroll'].forEach(function (evento) {
        document.addEventListener(evento, marcarActividad, { capture: true, passive: true });
    });
    document.addEventListener('visibilitychange', function () {
        if (!document.hidden && !ocupado) consultar(false);
    });
    window.addEventListener('online', function () {
        proximoIntento = 0;
        revisar();
    });
    window.setInterval(revisar, 1000);
    revisar();
})();
