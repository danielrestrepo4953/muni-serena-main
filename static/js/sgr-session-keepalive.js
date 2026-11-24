(function () {
    'use strict';

    var url = document.body.dataset.sessionPingUrl;
    if (!url) { return; }

    // El servidor cierra la sesión tras N minutos sin peticiones. Mientras la
    // persona interactúa enviamos un latido cada dos minutos; un minuto antes
    // del cierre mostramos un aviso SweetAlert con cuenta regresiva.
    var MINUTOS = parseInt(document.body.dataset.sessionIdleMinutes || '10', 10);
    var LIMITE = MINUTOS * 60 * 1000;
    var AVISO = 60000;
    var INTERVALO = 120000;
    var REVISION = 15000;
    var ultimoLatido = Date.now();
    var ultimaActividad = Date.now();
    var huboActividad = false;
    var avisoAbierto = false;

    function marcarActividad() {
        huboActividad = true;
        if (!avisoAbierto) {
            ultimaActividad = Date.now();
        }
    }

    function enviarLatido(forzar) {
        if (!forzar && (!huboActividad || document.visibilityState === 'hidden')) { return; }
        if (!forzar && Date.now() - ultimoLatido < INTERVALO) { return; }

        huboActividad = false;
        ultimoLatido = Date.now();
        window.fetch(url, {
            method: 'GET',
            credentials: 'same-origin',
            cache: 'no-store',
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'Accept': 'application/json'
            }
        }).then(function (respuesta) {
            if (respuesta.status === 401 || respuesta.redirected) {
                var destino = window.location.pathname + window.location.search;
                window.location.href = '/login/?next=' + encodeURIComponent(destino)
                    + '&inactividad=1&minutos=' + encodeURIComponent(String(MINUTOS));
                return;
            }
            ultimaActividad = Date.now();
        }).catch(function () {
            huboActividad = true;
        });
    }

    function cerrarSesion() {
        var formulario = document.querySelector('form[action*="/login/logout/"]');
        if (formulario) {
            HTMLFormElement.prototype.submit.call(formulario);
            return;
        }
        window.location.href = '/login/?inactividad=1&minutos=' + encodeURIComponent(String(MINUTOS));
    }

    function mostrarAviso() {
        if (avisoAbierto || !window.Swal) { return; }
        avisoAbierto = true;
        var segundos = Math.max(0, Math.ceil((LIMITE - (Date.now() - ultimaActividad)) / 1000));
        var intervaloCuenta = null;

        window.Swal.fire({
            title: '¿Sigues ahí?',
            html: 'Por seguridad, tu sesión se cerrará en ' +
                '<strong id="sgr-cuenta-inactividad">' + segundos + '</strong> segundos por inactividad.',
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: 'Seguir conectado',
            cancelButtonText: 'Cerrar sesión',
            confirmButtonColor: '#990000',
            cancelButtonColor: '#6c757d',
            allowOutsideClick: false,
            allowEscapeKey: false,
            timer: Math.max(1000, segundos * 1000),
            timerProgressBar: true,
            didOpen: function () {
                intervaloCuenta = window.setInterval(function () {
                    var restante = Math.max(0, Math.ceil((LIMITE - (Date.now() - ultimaActividad)) / 1000));
                    var etiqueta = document.getElementById('sgr-cuenta-inactividad');
                    if (etiqueta) { etiqueta.textContent = String(restante); }
                    if (restante <= 0) { window.clearInterval(intervaloCuenta); }
                }, 1000);
            },
            willClose: function () {
                if (intervaloCuenta) { window.clearInterval(intervaloCuenta); }
            }
        }).then(function (resultado) {
            avisoAbierto = false;
            if (resultado.isConfirmed) {
                marcarActividad();
                enviarLatido(true);
                return;
            }
            cerrarSesion();
        });
    }

    function revisarInactividad() {
        if (avisoAbierto) { return; }
        var restante = LIMITE - (Date.now() - ultimaActividad);
        if (restante <= AVISO) {
            mostrarAviso();
        }
    }

    ['keydown', 'mousemove', 'mousedown', 'scroll', 'touchstart', 'input', 'change'].forEach(function (evento) {
        document.addEventListener(evento, marcarActividad, { passive: true });
    });

    document.addEventListener('visibilitychange', function () {
        marcarActividad();
        if (document.visibilityState === 'visible') {
            enviarLatido();
            revisarInactividad();
        }
    });

    window.setInterval(enviarLatido, REVISION);
    window.setInterval(revisarInactividad, 5000);
})();
