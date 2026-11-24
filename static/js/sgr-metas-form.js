/*
 * Ítems dinámicos del formulario de períodos de metas. Se inicializa al cargar
 * la página y cuando el modal inyecta el formulario (evento "sgr:modal-cargado").
 */
(function () {
    'use strict';

    function init() {
        var container = document.getElementById('items-container');
        var totalForms = document.getElementById('id_form-TOTAL_FORMS');
        var templateEl = document.getElementById('item-vacio');
        var agregar = document.getElementById('agregar-item');
        if (!container || !totalForms || !templateEl || !agregar || container.dataset.sgrReady === '1') {
            return;
        }
        container.dataset.sgrReady = '1';
        var template = templateEl.innerHTML;

        agregar.addEventListener('click', function () {
            container.insertAdjacentHTML('beforeend', template.replaceAll('__prefix__', totalForms.value));
            totalForms.value = Number(totalForms.value) + 1;
        });

        container.addEventListener('click', function (event) {
            if (!event.target.classList.contains('quitar-item')) return;
            var row = event.target.closest('.item-row');
            if (!row) return;
            var deleteField = row.querySelector('input[name$="-DELETE"]');
            if (deleteField) {
                deleteField.value = 'on';
                row.classList.add('d-none');
            }
        });

    }

    document.addEventListener('click', function (event) {
        var button = event.target.closest('#periodo-trimestral');
        if (!button) return;

        var form = button.closest('form') || document;
        var inicio = form.querySelector('#id_fecha_inicio');
        var fin = form.querySelector('#id_fecha_fin');
        if (!inicio || !fin || !inicio.value) {
            if (inicio) inicio.focus();
            return;
        }

        var partes = inicio.value.split('-').map(Number);
        if (partes.length !== 3 || partes.some(function (parte) { return !Number.isInteger(parte); })) {
            inicio.focus();
            return;
        }

        var mesAbsoluto = partes[0] * 12 + partes[1] - 1 + 3;
        var anioDestino = Math.floor(mesAbsoluto / 12);
        var mesDestino = mesAbsoluto % 12;
        var ultimoDia = new Date(Date.UTC(anioDestino, mesDestino + 1, 0)).getUTCDate();
        var diaDestino = Math.min(partes[2], ultimoDia);
        var mes = String(mesDestino + 1).padStart(2, '0');
        var dia = String(diaDestino).padStart(2, '0');
        fin.value = anioDestino + '-' + mes + '-' + dia;
        fin.dispatchEvent(new Event('input', { bubbles: true }));
        fin.dispatchEvent(new Event('change', { bubbles: true }));
    });

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    document.addEventListener('sgr:modal-cargado', init);
})();
