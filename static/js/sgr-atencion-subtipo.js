(function () {
    'use strict';

    function inicializar(contenedor) {
        var tipo = contenedor.querySelector('select[name="tipo_atencion"]');
        var subtipo = contenedor.querySelector('select[name="subtipo_atencion"]');
        if (!tipo || !subtipo || subtipo.dataset.filtroTipo === '1') { return; }
        subtipo.dataset.filtroTipo = '1';

        function filtrar() {
            var tipoId = tipo.value;
            var subtiposDisponibles = 0;
            Array.prototype.forEach.call(subtipo.options, function (opcion) {
                if (!opcion.value) { return; }
                var coincide = Boolean(tipoId) && opcion.getAttribute('data-tipo') === tipoId;
                opcion.hidden = !coincide;
                opcion.disabled = !coincide;
                if (coincide) { subtiposDisponibles += 1; }
                if (!coincide && opcion.selected) { subtipo.value = ''; }
            });
            subtipo.disabled = !tipoId || subtiposDisponibles === 0;
        }

        tipo.addEventListener('change', filtrar);
        filtrar();
    }

    function iniciar() {
        inicializar(document);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciar);
    } else {
        iniciar();
    }

    document.addEventListener('sgr:modal-cargado', function (evento) {
        inicializar(evento.detail.container);
    });
})();
