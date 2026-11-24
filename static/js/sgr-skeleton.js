/*
 * Esqueleto de carga ("schema fantasma") para navegación y búsquedas AJAX.
 * Muestra la silueta de los módulos mientras llega el contenido real.
 */
(function () {
    'use strict';

    var overlay = null;
    var temporizador = null;

    function crear() {
        var contenedor = document.getElementById('sgr-contenido');
        if (!contenedor || document.getElementById('sgr-esqueleto')) {
            return;
        }
        var bloque = document.createElement('div');
        bloque.id = 'sgr-esqueleto';
        bloque.className = 'sgr-esqueleto';
        bloque.setAttribute('aria-hidden', 'true');
        bloque.innerHTML =
            '<div class="sgr-skeleton sgr-skeleton-line sgr-skeleton-w-38"></div>' +
            '<div class="sgr-skeleton sgr-skeleton-line sgr-skeleton-w-22"></div>' +
            '<div class="row g-3 mt-3">' +
            '<div class="col-12 col-lg-8"><div class="sgr-skeleton sgr-skeleton-card"></div></div>' +
            '<div class="col-12 col-lg-4"><div class="sgr-skeleton sgr-skeleton-card"></div></div>' +
            '<div class="col-12 col-md-4"><div class="sgr-skeleton sgr-skeleton-card sgr-skeleton-card-sm"></div></div>' +
            '<div class="col-12 col-md-4"><div class="sgr-skeleton sgr-skeleton-card sgr-skeleton-card-sm"></div></div>' +
            '<div class="col-12 col-md-4"><div class="sgr-skeleton sgr-skeleton-card sgr-skeleton-card-sm"></div></div>' +
            '</div>';
        contenedor.appendChild(bloque);
        overlay = bloque;
    }

    function mostrar() {
        crear();
        window.clearTimeout(temporizador);
        temporizador = window.setTimeout(ocultar, 12000);
    }

    function ocultar() {
        window.clearTimeout(temporizador);
        if (overlay && overlay.parentNode) {
            overlay.parentNode.removeChild(overlay);
        }
        overlay = null;
    }

    document.addEventListener('click', function (evento) {
        var enlace = evento.target.closest('a');
        if (!enlace) {
            return;
        }
        if (
            enlace.target
            || enlace.hasAttribute('download')
            || enlace.hasAttribute('data-bs-toggle')
            || enlace.hasAttribute('data-modal-url')
            || evento.ctrlKey || evento.metaKey || evento.shiftKey || evento.altKey
        ) {
            return;
        }
        var href = enlace.getAttribute('href');
        if (!href || href.charAt(0) === '#' || href.indexOf('javascript:') === 0) {
            return;
        }
        var url;
        try {
            url = new URL(href, window.location.href);
        } catch (error) {
            return;
        }
        if (url.origin !== window.location.origin) {
            return;
        }
        if (url.pathname === window.location.pathname && url.search === window.location.search) {
            return;
        }
        mostrar();
    });

    document.addEventListener('sgr:contenido-cargado', ocultar);
    document.addEventListener('DOMContentLoaded', ocultar);
    window.addEventListener('pageshow', ocultar);
    window.addEventListener('beforeunload', ocultar);

    window.sgrEsqueleto = { mostrar: mostrar, ocultar: ocultar };
})();
