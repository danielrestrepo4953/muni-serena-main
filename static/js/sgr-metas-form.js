/*
 * Ítems dinámicos del formulario de períodos de metas. Se inicializa al cargar
 * la página y cuando el modal inyecta el formulario (evento "sgr:modal-cargado").
 */
(function () {
    'use strict';

    function actualizarPonderaciones(container) {
        var formulario = container.closest('form');
        var indicador = formulario.querySelector('[data-ponderaciones-roles]');
        if (!indicador) return;
        var totales = new Map();
        container.querySelectorAll('.item-row').forEach(function (fila) {
            if (!fila.querySelector('[name$="-estado"]').checked || fila.querySelector('[name$="-DELETE"]').value === 'on') return;
            var valor = fila.querySelector('[name$="-ponderacion"]').value;
            var partes = /^(?:(\d+)(?:\.(\d{0,2}))?|\.(\d{1,2}))$/.exec(valor);
            var centesimas = partes ? Number(partes[1] || 0) * 100 + Number((partes[2] || partes[3] || '').padEnd(2, '0')) : null;
            fila.querySelectorAll('[name$="-roles"]:checked').forEach(function (rol) {
                var total = totales.get(rol.value) || { nombre: rol.labels[0].textContent.trim(), peso: 0, valido: true };
                total.valido = total.valido && centesimas !== null && centesimas <= 10000;
                total.peso += centesimas || 0;
                totales.set(rol.value, total);
            });
        });
        var lista = indicador.querySelector('ul');
        lista.replaceChildren();
        Array.from(totales.values()).sort(function (a, b) {
            return a.nombre.localeCompare(b.nombre, 'es');
        }).forEach(function (total) {
            var item = document.createElement('li');
            item.className = 'badge ' + (total.valido && total.peso === 10000 ? 'text-bg-success' : 'text-bg-light border');
            item.textContent = total.nombre + ' · ' + (total.valido
                ? (total.peso / 100).toLocaleString('es-CL', { maximumFractionDigits: 2 }) + ' %'
                : 'Ponderación incompleta');
            lista.appendChild(item);
        });
        indicador.hidden = !totales.size;
    }

    function confirmarBorrador(root) {
        var aviso = root.querySelector('[data-confirmacion-borrador]');
        if (!aviso || !window.Swal || aviso.dataset.sgrMostrado) return;
        aviso.dataset.sgrMostrado = '1';
        var boton = aviso.querySelector('button');
        window.Swal.fire({
            title: 'La configuración está incompleta',
            text: aviso.querySelector('[data-error-borrador]').textContent.trim(),
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: 'Guardar como borrador',
            cancelButtonText: 'Seguir editando',
            focusCancel: true
        }).then(function (resultado) {
            if (resultado.isConfirmed) {
                boton.form.requestSubmit(boton);
            } else {
                var campo = boton.form.querySelector('.item-row:not(.d-none) input[name$="-ponderacion"]')
                    || boton.form.querySelector('#agregar-item');
                if (campo) campo.focus();
            }
        });
    }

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
            actualizarPonderaciones(container);
        });

        container.addEventListener('click', function (event) {
            if (!event.target.closest('.quitar-item')) return;
            var row = event.target.closest('.item-row');
            if (!row) return;
            var deleteField = row.querySelector('input[name$="-DELETE"]');
            if (deleteField) {
                deleteField.value = 'on';
                row.classList.add('d-none');
                actualizarPonderaciones(container);
            }
        });
        container.addEventListener('input', function () { actualizarPonderaciones(container); });
        container.addEventListener('change', function () { actualizarPonderaciones(container); });
        actualizarPonderaciones(container);
    }

    document.addEventListener('click', function (event) {
        var button = event.target.closest('#periodo-trimestral, [data-periodo-trimestral]');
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
        document.addEventListener('DOMContentLoaded', function () { init(); confirmarBorrador(document); });
    } else {
        init();
        confirmarBorrador(document);
    }
    document.addEventListener('sgr:modal-cargado', function (event) {
        init();
        confirmarBorrador(event.detail.container);
    });
})();
