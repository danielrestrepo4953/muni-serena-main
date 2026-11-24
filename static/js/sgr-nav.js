/*
 * Secciones del menú lateral: cerradas por defecto y con estado persistente.
 * La sección de la página activa se abre solo en la primera visita; luego manda
 * lo que el usuario haya guardado en localStorage.
 */
(function () {
    'use strict';

    var CLAVE = 'sgr-nav-secciones-v1';
    var botones = document.querySelectorAll('[data-sgr-nav-toggle]');
    if (!botones.length || typeof bootstrap === 'undefined') return;

    var estado = {};
    try {
        estado = JSON.parse(window.localStorage.getItem(CLAVE) || '{}') || {};
    } catch (error) {
        estado = {};
    }

    function guardar() {
        try {
            window.localStorage.setItem(CLAVE, JSON.stringify(estado));
        } catch (error) {
            // Si el navegador bloquea localStorage, el menú sigue funcionando.
        }
    }

    botones.forEach(function (boton) {
        var selector = boton.getAttribute('data-bs-target');
        var seccion = selector ? document.querySelector(selector) : null;
        if (!seccion) return;

        var id = seccion.id;
        var tieneActiva = Boolean(seccion.querySelector('[aria-current="page"]'));
        var enlaces = seccion.querySelectorAll('a.sgr-side-link');
        var contador = boton.querySelector('[data-sgr-nav-count]');
        var etiqueta = boton.querySelector('.sgr-side-toggle-label');
        if (contador) {
            contador.textContent = enlaces.length + (enlaces.length === 1 ? ' app' : ' apps');
        }
        if (etiqueta) {
            boton.setAttribute(
                'aria-label',
                etiqueta.textContent.trim() + ': ' + enlaces.length + ' aplicaciones. Mostrar u ocultar.',
            );
        }
        if (tieneActiva) boton.classList.add('has-active');

        var guardado = Object.prototype.hasOwnProperty.call(estado, id);
        var abrir = guardado ? Boolean(estado[id]) : tieneActiva;

        var colapso = bootstrap.Collapse.getOrCreateInstance(seccion, { toggle: false });
        if (abrir) {
            colapso.show();
        } else {
            colapso.hide();
        }

        seccion.addEventListener('shown.bs.collapse', function () {
            estado[id] = true;
            guardar();
            boton.setAttribute('aria-expanded', 'true');
        });

        seccion.addEventListener('hidden.bs.collapse', function () {
            estado[id] = false;
            guardar();
            boton.setAttribute('aria-expanded', 'false');
        });
    });
})();
