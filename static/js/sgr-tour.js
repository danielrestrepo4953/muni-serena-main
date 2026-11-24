(function () {
    'use strict';

    var urlCompletar = document.body.dataset.tourUrl;
    if (!urlCompletar || window.__sgrTourActivo) { return; }
    window.__sgrTourActivo = true;

    var PASOS = [
        {
            selector: '.sgr-topbar',
            titulo: 'Bienvenido/a al SGR',
            texto: 'Este es el Sistema de Gestión de Requerimientos de la Municipalidad de La Serena. Te mostraré los accesos principales en unos pasos.',
            posicion: 'abajo',
        },
        {
            selector: '.sgr-topbar-context',
            titulo: 'Tu delegación y tu rol',
            texto: 'Aquí ves la delegación activa, tu nombre y tu rol. El botón de trimestre te lleva al calendario y el perfil está al final del menú lateral.',
            posicion: 'abajo',
        },
        {
            selector: '#sgrSidebar a[href="/"]',
            titulo: 'Inicio',
            texto: 'En Inicio encuentras tus tareas pendientes, indicadores y accesos rápidos según tu perfil.',
            posicion: 'derecha',
        },
        {
            selector: '#sgrSidebar a[href="/reportes/buscar/"]',
            titulo: 'Buscar',
            texto: 'La búsqueda global encuentra registros por nombre, RUT (con o sin puntos) y códigos como COMP-12, ACT-… o EVI-….',
            posicion: 'derecha',
        },
        {
            selector: '#sgrSidebar [data-bs-target="#sgr-nav-mantenedores"]',
            titulo: 'Mantenedores',
            texto: 'Agrupa delegaciones, fichas de desempeño, actividades, agenda colectiva, atención social, evidencias, metas y catálogos. Pulsa para desplegar el grupo.',
            posicion: 'derecha',
        },
        {
            selector: '#sgrSidebar [data-bs-target="#sgr-nav-transacciones"]',
            titulo: 'Transacciones',
            texto: 'Reúne el ingreso de atenciones, el tubo de cartas y el calendario trimestral.',
            posicion: 'derecha',
        },
        {
            selector: '#sgrSidebar [data-bs-target="#sgr-nav-administracion"]',
            titulo: 'Administración y control',
            texto: 'Usuarios, roles, auditoría, alertas, reportes y el resumen del alcalde. Solo aparece si tu rol tiene permisos.',
            posicion: 'derecha',
        },
        {
            selector: '#sgrSidebar a[href="/login/perfil/"]',
            titulo: 'Mi perfil',
            texto: 'Desde aquí puedes cambiar tu contraseña, revisar tus roles y repetir este tour cuando quieras.',
            posicion: 'derecha',
        },
        {
            selector: '#sgrSidebar .sgr-side-logout',
            titulo: 'Cerrar sesión',
            texto: 'La sesión se cierra sola tras 10 minutos de inactividad real. Mientras escribes o navegas, la mantenemos activa.',
            posicion: 'derecha',
        },
        {
            selector: '#sgr-contenido',
            titulo: 'Área de trabajo',
            texto: 'Aquí se abre cada módulo con sus listados, formularios y accesos rápidos.',
            posicion: 'centro',
        },
    ];

    var indice = 0;
    var pasos = [];
    var pasoActual = null;
    var objetivoActual = null;
    var ultimoFoco = document.activeElement;
    var reducido = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var bloqueo = null;
    var foco = null;
    var popup = null;
    var live = null;
    var regionesInertes = [];
    var tituloEl = null;
    var textoEl = null;
    var contadorEl = null;
    var btnAnterior = null;
    var btnSiguiente = null;
    var btnOmitir = null;

    function csrfToken() {
        var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return match ? decodeURIComponent(match[1]) : '';
    }

    function visible(elemento) {
        if (!elemento) { return false; }
        var estilo = window.getComputedStyle(elemento);
        if (estilo.display === 'none' || estilo.visibility === 'hidden') { return false; }
        var rect = elemento.getBoundingClientRect();
        if (rect.width === 0 || rect.height === 0) { return false; }
        return rect.right > 0 && rect.bottom > 0;
    }

    function crearInterfaz() {
        bloqueo = document.createElement('div');
        bloqueo.className = 'sgr-tour-bloqueo';
        bloqueo.setAttribute('aria-hidden', 'true');

        foco = document.createElement('div');
        foco.className = 'sgr-tour-foco';
        foco.setAttribute('aria-hidden', 'true');

        popup = document.createElement('div');
        popup.className = 'sgr-tour-popup';
        popup.setAttribute('role', 'dialog');
        popup.setAttribute('aria-modal', 'true');
        popup.setAttribute('aria-labelledby', 'sgr-tour-title');
        popup.setAttribute('aria-describedby', 'sgr-tour-text sgr-tour-paso');
        popup.setAttribute('tabindex', '-1');
        popup.innerHTML = [
            '<p class="sgr-tour-step" id="sgr-tour-paso"></p>',
            '<h2 class="sgr-tour-title" id="sgr-tour-title"></h2>',
            '<p class="sgr-tour-text" id="sgr-tour-text"></p>',
            '<div class="sgr-tour-actions">',
            '  <button type="button" class="sgr-tour-skip" id="sgr-tour-skip">Omitir tour</button>',
            '  <button type="button" class="btn btn-outline-secondary btn-sm" id="sgr-tour-prev">Anterior</button>',
            '  <button type="button" class="btn btn-primary btn-sm" id="sgr-tour-next">Siguiente</button>',
            '</div>',
        ].join('');

        live = document.createElement('div');
        live.className = 'visually-hidden';
        live.setAttribute('aria-live', 'polite');
        live.setAttribute('aria-atomic', 'true');
        live.id = 'sgr-tour-live';

        document.body.appendChild(bloqueo);
        document.body.appendChild(foco);
        document.body.appendChild(popup);
        document.body.appendChild(live);

        regionesInertes = ['.sgr-topbar', '.sgr-app-shell', '.sgr-main-column']
            .map(function (selector) { return document.querySelector(selector); })
            .filter(function (elemento) { return elemento && !elemento.hasAttribute('inert'); });
        regionesInertes.forEach(function (elemento) { elemento.setAttribute('inert', ''); });

        tituloEl = popup.querySelector('#sgr-tour-title');
        textoEl = popup.querySelector('#sgr-tour-text');
        contadorEl = popup.querySelector('#sgr-tour-paso');
        btnAnterior = popup.querySelector('#sgr-tour-prev');
        btnSiguiente = popup.querySelector('#sgr-tour-next');
        btnOmitir = popup.querySelector('#sgr-tour-skip');

        btnAnterior.addEventListener('click', function () { irA(indice - 1); });
        btnSiguiente.addEventListener('click', function () {
            if (indice >= pasos.length - 1) { finalizar(); } else { irA(indice + 1); }
        });
        btnOmitir.addEventListener('click', finalizar);
    }

    function manejarTeclas(evento) {
        if (evento.key === 'Escape') {
            evento.preventDefault();
            finalizar();
            return;
        }
        if (evento.key === 'ArrowRight') {
            evento.preventDefault();
            if (indice >= pasos.length - 1) { finalizar(); } else { irA(indice + 1); }
            return;
        }
        if (evento.key === 'ArrowLeft') {
            evento.preventDefault();
            irA(indice - 1);
            return;
        }
        if (evento.key === 'Tab') {
            var botones = Array.prototype.slice.call(
                popup.querySelectorAll('button:not([disabled])'),
            );
            if (!botones.length) { return; }
            var primero = botones[0];
            var ultimo = botones[botones.length - 1];
            if (evento.shiftKey && document.activeElement === primero) {
                evento.preventDefault();
                ultimo.focus();
            } else if (!evento.shiftKey && document.activeElement === ultimo) {
                evento.preventDefault();
                primero.focus();
            }
        }
    }

    function posicionar(elemento, paso) {
        if (!foco || !popup) { return; }
        var margen = 8;
        var rect = elemento ? elemento.getBoundingClientRect() : null;

        if (rect) {
            foco.style.left = (rect.left - margen) + 'px';
            foco.style.top = (rect.top - margen) + 'px';
            foco.style.width = (rect.width + margen * 2) + 'px';
            foco.style.height = (rect.height + margen * 2) + 'px';
            foco.style.opacity = '1';
        } else {
            foco.style.opacity = '0';
        }

        var anchoPopup = popup.offsetWidth || 360;
        var altoPopup = popup.offsetHeight || 220;
        var separacion = 14;
        var ancho = window.innerWidth;
        var alto = window.innerHeight;
        var izquierda;
        var arriba;

        if (ancho < 768 || paso.posicion === 'centro' || !rect) {
            izquierda = (ancho - anchoPopup) / 2;
            arriba = alto - altoPopup - 16;
        } else if (
            paso.posicion === 'derecha'
            || (rect.right + separacion + anchoPopup <= ancho - 16 && rect.right < ancho * 0.55)
        ) {
            izquierda = rect.right + separacion;
            arriba = rect.top + rect.height / 2 - altoPopup / 2;
        } else {
            izquierda = rect.left + rect.width / 2 - anchoPopup / 2;
            arriba = rect.bottom + separacion;
            if (arriba + altoPopup > alto - 16) {
                arriba = rect.top - altoPopup - separacion;
            }
        }

        izquierda = Math.min(Math.max(16, izquierda), ancho - anchoPopup - 16);
        arriba = Math.min(Math.max(16, arriba), alto - altoPopup - 16);
        popup.style.left = izquierda + 'px';
        popup.style.top = arriba + 'px';
    }

    function irA(nuevoIndice) {
        if (nuevoIndice < 0 || nuevoIndice >= pasos.length) { return; }
        indice = nuevoIndice;
        pasoActual = pasos[indice];
        if (objetivoActual) {
            objetivoActual.classList.remove('sgr-tour-activo');
        }
        objetivoActual = document.querySelector(pasoActual.selector);

        contadorEl.textContent = 'Paso ' + (indice + 1) + ' de ' + pasos.length;
        tituloEl.textContent = pasoActual.titulo;
        textoEl.textContent = pasoActual.texto;
        btnAnterior.disabled = indice === 0;
        btnSiguiente.textContent = indice === pasos.length - 1 ? 'Finalizar' : 'Siguiente';
        live.textContent = 'Paso ' + (indice + 1) + ' de ' + pasos.length + ': '
            + pasoActual.titulo + '. ' + pasoActual.texto;

        if (objetivoActual) {
            objetivoActual.classList.add('sgr-tour-activo');
            objetivoActual.scrollIntoView({
                block: 'center',
                inline: 'nearest',
                behavior: reducido ? 'auto' : 'smooth',
            });
        }

        var demora = reducido ? 0 : 320;
        window.setTimeout(function () {
            posicionar(objetivoActual, pasoActual);
            if (popup) { popup.focus({ preventScroll: true }); }
        }, demora);
    }

    function reposicionar() {
        if (!pasoActual || !popup) { return; }
        window.requestAnimationFrame(function () {
            posicionar(objetivoActual, pasoActual);
        });
    }

    function limpiar() {
        document.querySelectorAll('.sgr-tour-activo').forEach(function (elemento) {
            elemento.classList.remove('sgr-tour-activo');
        });
        [bloqueo, foco, popup, live].forEach(function (elemento) {
            if (elemento && elemento.parentNode) { elemento.parentNode.removeChild(elemento); }
        });
        regionesInertes.forEach(function (elemento) { elemento.removeAttribute('inert'); });
        regionesInertes = [];
        bloqueo = foco = popup = live = null;
        document.removeEventListener('keydown', manejarTeclas, true);
        window.removeEventListener('resize', reposicionar);
        window.removeEventListener('scroll', reposicionar);
    }

    function marcarCompletado() {
        document.body.dataset.tourUrl = '';
        window.__sgrTourActivo = false;
        try {
            window.fetch(urlCompletar, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'X-CSRFToken': csrfToken(),
                    'X-Requested-With': 'XMLHttpRequest',
                    'Accept': 'application/json',
                },
            }).catch(function () {});
        } catch (error) {
            /* Sin red: el tour volverá a mostrarse en la próxima página. */
        }
    }

    function finalizar() {
        marcarCompletado();
        limpiar();
        var destino = ultimoFoco && document.contains(ultimoFoco)
            ? ultimoFoco
            : document.getElementById('sgr-contenido');
        if (destino && destino.focus) { destino.focus({ preventScroll: true }); }
    }

    function iniciar() {
        pasos = PASOS.filter(function (paso) {
            return visible(document.querySelector(paso.selector));
        });
        if (!pasos.length) {
            marcarCompletado();
            return;
        }
        crearInterfaz();
        document.addEventListener('keydown', manejarTeclas, true);
        window.addEventListener('resize', reposicionar);
        window.addEventListener('scroll', reposicionar, { passive: true });
        irA(0);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () {
            window.setTimeout(iniciar, 350);
        });
    } else {
        window.setTimeout(iniciar, 350);
    }
})();
