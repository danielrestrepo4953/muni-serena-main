(function () {
    'use strict';

    var abiertos = new Map();
    var selector = '#evidencias-live details[id], #bandeja-actividades .collapse[id]';

    document.addEventListener('toggle', function (event) {
        if (event.target.matches && event.target.matches('#evidencias-live details[id]')) {
            abiertos.set(event.target.id, event.target.open);
        }
    }, true);
    ['shown.bs.collapse', 'hidden.bs.collapse'].forEach(function (tipo) {
        document.addEventListener(tipo, function (event) {
            if (event.target.matches('#bandeja-actividades .collapse[id]')) {
                abiertos.set(event.target.id, tipo === 'shown.bs.collapse');
            }
        });
    });
    document.addEventListener('sgr:contenido-cargado', function () {
        document.querySelectorAll(selector).forEach(function (grupo) {
            if (!abiertos.has(grupo.id)) return;
            var abierto = abiertos.get(grupo.id);
            if (grupo.matches('details')) {
                grupo.open = abierto;
            } else {
                grupo.classList.toggle('show', abierto);
                var boton = document.querySelector('[aria-controls="' + grupo.id + '"]');
                if (boton) boton.setAttribute('aria-expanded', String(abierto));
            }
        });
    });
})();
