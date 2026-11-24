(function () {
    'use strict';

    // Aplica estilos dinámicos sin atributos style inline (compatible con CSP).
    function aplicarColores() {
        document.querySelectorAll('[data-color]').forEach(function (elemento) {
            var color = elemento.getAttribute('data-color');
            if (color) {
                elemento.style.backgroundColor = color;
            }
        });
    }

    function aplicarFondos() {
        document.querySelectorAll('[data-bg-image]').forEach(function (elemento) {
            var url = elemento.getAttribute('data-bg-image');
            if (!url) return;
            var variable = elemento.getAttribute('data-css-bg-var');
            if (variable) {
                elemento.style.setProperty(variable, "url('" + url + "')");
            } else {
                elemento.style.backgroundImage = "url('" + url + "')";
            }
        });
    }

    function init() {
        aplicarColores();
        aplicarFondos();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    document.addEventListener('sgr:contenido-cargado', init);
})();
