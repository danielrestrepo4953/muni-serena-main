(function () {
    'use strict';

    function inicializarFormulario(root) {
        var territorio = root.querySelector('[data-junta-territorio]');
        var vecinos = root.querySelectorAll('[data-junta-vecino-select]');
        if (!territorio || !vecinos.length) return;

        function filtrarOpciones(limpiarSeleccion) {
            vecinos.forEach(function (selector) {
                Array.prototype.forEach.call(selector.options, function (opcion) {
                    if (!opcion.value) return;
                    var visible = opcion.dataset.territorio === territorio.value;
                    opcion.hidden = !visible;
                    opcion.disabled = !visible;
                    if (limpiarSeleccion && opcion.selected && !visible) selector.value = '';
                });
            });
        }

        territorio.addEventListener('change', function () { filtrarOpciones(true); });
        filtrarOpciones(false);
    }

    inicializarFormulario(document);
    document.addEventListener('sgr:modal-cargado', function (event) {
        inicializarFormulario(event.detail.container);
    });
})();