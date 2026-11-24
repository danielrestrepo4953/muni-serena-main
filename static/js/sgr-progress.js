(function () {
    'use strict';

    function animar(bars) {
        bars.forEach(function (bar) {
            if (bar.dataset.sgrProgreso === '1') return;
            bar.dataset.sgrProgreso = '1';
            var objetivo = parseFloat(bar.getAttribute('data-progreso')) || 0;
            bar.style.width = '0%';
            requestAnimationFrame(function () {
                requestAnimationFrame(function () {
                    bar.style.width = objetivo + '%';
                });
            });
        });
    }

    function init() {
        animar(document.querySelectorAll('.progress-bar[data-progreso]'));
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    document.addEventListener('sgr:contenido-cargado', init);
})();
