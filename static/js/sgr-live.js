/*
 * Refresco en vivo de fragmentos (tubo de compromisos y evidencias).
 * Cada contenedor con data-live-url se vuelve a pedir sin recargar la página.
 * Se pausa mientras hay un modal abierto, se arrastra una tarjeta o se escribe.
 */
(function () {
    'use strict';

    var regiones = [];
    var temporizadores = [];

    function pausado(region) {
        if (document.hidden) { return true; }
        if (document.querySelector('.modal.show')) { return true; }
        if (document.querySelector('.sortable-drag, .sortable-ghost')) { return true; }
        var activo = document.activeElement;
        if (activo && region.contains(activo)) {
            var etiqueta = (activo.tagName || '').toLowerCase();
            if (etiqueta === 'input' || etiqueta === 'select' || etiqueta === 'textarea') {
                return true;
            }
        }
        return false;
    }

    function estadoAcordeones(region) {
        var abiertos = {};
        region.querySelectorAll('.collapse').forEach(function (bloque) {
            if (bloque.id) { abiertos[bloque.id] = bloque.classList.contains('show'); }
        });
        return abiertos;
    }

    function restaurarAcordeones(region, abiertos) {
        Object.keys(abiertos).forEach(function (id) {
            var bloque = region.querySelector('#' + id);
            if (!bloque) { return; }
            bloque.classList.toggle('show', abiertos[id]);
            var boton = region.querySelector('[data-bs-target="#' + id + '"]');
            if (boton) { boton.setAttribute('aria-expanded', abiertos[id] ? 'true' : 'false'); }
        });
    }

    function actualizar(region, forzar) {
        if (!region || region.dataset.liveLoading === '1') { return; }
        if (!forzar && pausado(region)) { return; }
        var url = region.getAttribute('data-live-url');
        if (!url) { return; }

        region.dataset.liveLoading = '1';
        var abiertos = estadoAcordeones(region);

        fetch(url, {
            method: 'GET',
            credentials: 'same-origin',
            cache: 'no-store',
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'Accept': 'text/html',
            },
        })
            .then(function (respuesta) {
                if (!respuesta.ok) { throw new Error('No se pudo actualizar'); }
                return respuesta.text();
            })
            .then(function (html) {
                if (!html || region.innerHTML === html) { return; }
                if (document.querySelector('.modal.show')) { return; }
                region.innerHTML = html;
                restaurarAcordeones(region, abiertos);
                document.dispatchEvent(new CustomEvent('sgr:contenido-cargado', {
                    detail: { container: region },
                }));
            })
            .catch(function () {
                /* Sin conexión: se reintenta en el siguiente ciclo. */
            })
            .finally(function () {
                region.dataset.liveLoading = '0';
            });
    }

    function actualizarTodas(forzar) {
        regiones.forEach(function (region) { actualizar(region, forzar); });
    }

    function iniciar() {
        regiones = Array.prototype.slice.call(document.querySelectorAll('[data-live-url]'));
        temporizadores.forEach(function (id) { window.clearInterval(id); });
        temporizadores = [];
        regiones.forEach(function (region) {
            var intervalo = parseInt(region.getAttribute('data-live-interval'), 10) || 15000;
            temporizadores.push(window.setInterval(function () { actualizar(region, false); }, intervalo));
        });
    }

    window.sgrLiveRefrescar = function () { actualizarTodas(true); };

    document.addEventListener('sgr:live-refrescar', function () { actualizarTodas(true); });
    document.addEventListener('visibilitychange', function () {
        if (!document.hidden) { actualizarTodas(true); }
    });
    document.addEventListener('sgr:contenido-cargado', iniciar);


    function cerrarModalDe(formulario) {
        var modal = formulario.closest('.modal');
        if (modal && window.bootstrap) {
            window.bootstrap.Modal.getOrCreateInstance(modal).hide();
        }
    }

    document.addEventListener('submit', function (evento) {
        var formulario = evento.target.closest('form[data-live-form]');
        if (!formulario) { return; }
        evento.preventDefault();
        var boton = formulario.querySelector('[type=submit]');
        if (boton) { boton.disabled = true; }
        fetch(formulario.getAttribute('action') || window.location.href, {
            method: 'POST',
            body: new FormData(formulario),
            credentials: 'same-origin',
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
        })
            .then(function (respuesta) {
                var tipo = respuesta.headers.get('Content-Type') || '';
                if (tipo.indexOf('application/json') !== -1) {
                    return respuesta.json();
                }
                return null;
            })
            .then(function (datos) {
                if (datos === null) {
                    formulario.removeAttribute('data-live-form');
                    formulario.submit();
                    return;
                }
                if (!datos || datos.error) {
                    if (boton) { boton.disabled = false; }
                    if (window.sgrNotificar) {
                        window.sgrNotificar('No se pudo guardar', (datos && datos.error) || 'Revisa los datos.', 'error');
                    }
                    return;
                }
                cerrarModalDe(formulario);
                var destino = datos.redirect || '';
                var mismaPagina = false;
                try {
                    mismaPagina = new URL(destino, window.location.origin).pathname === window.location.pathname;
                } catch (error) {
                    mismaPagina = false;
                }
                if (destino && !mismaPagina) {
                    window.location = destino;
                    return;
                }
                if (window.sgrLiveRefrescar && document.querySelector('[data-live-url]')) {
                    window.sgrLiveRefrescar();
                } else if (destino) {
                    window.location = destino;
                }
                if (window.sgrNotificar) {
                    window.sgrNotificar('Guardado', datos.mensaje || 'Los cambios se actualizaron.', 'success');
                }
            })
            .catch(function () {
                if (boton) { boton.disabled = false; }
                if (window.sgrNotificar) {
                    window.sgrNotificar('Error', 'No se pudo guardar el cambio.', 'error');
                }
            });
    });

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciar);
    } else {
        iniciar();
    }
})();
