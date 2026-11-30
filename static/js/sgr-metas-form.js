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
        var plantilla = formulario.querySelector('#item-vacio');
        var territorios = plantilla.content.querySelector('[name$="-delegacion"]').options;
        var roles = plantilla.content.querySelectorAll('[name$="-roles"]');
        var grupos = new Map(Array.from(territorios, function (opcion) {
            return [opcion.value, { nombre: opcion.textContent.trim(), roles: new Map() }];
        }));
        container.querySelectorAll('.item-row').forEach(function (fila) {
            if (!fila.querySelector('[name$="-estado"]').checked || fila.querySelector('[name$="-DELETE"]').value === 'on') return;
            var territorio = fila.querySelector('[name$="-delegacion"]').value;
            var valor = fila.querySelector('[name$="-ponderacion"]').value;
            var partes = /^(?:(\d+)(?:\.(\d{0,2}))?|\.(\d{1,2}))$/.exec(valor);
            var centesimas = partes ? Number(partes[1] || 0) * 100 + Number((partes[2] || partes[3] || '').padEnd(2, '0')) : null;
            fila.querySelectorAll('[name$="-roles"]:checked').forEach(function (rol) {
                var totales = grupos.get(territorio).roles;
                var total = totales.get(rol.value) || { peso: 0, valido: true };
                total.valido = total.valido && centesimas !== null && centesimas <= 10000;
                total.peso += centesimas || 0;
                totales.set(rol.value, total);
            });
        });
        var destino = indicador.querySelector('[data-grupos-ponderaciones]');
        destino.replaceChildren();
        var comunes = grupos.get('').roles;
        grupos.forEach(function (grupo, territorio) {
            if (!territorio && !comunes.size) return;
            var seccion = document.createElement('section');
            seccion.className = 'border rounded p-2';
            var titulo = document.createElement('h3');
            titulo.className = 'h6 mb-1';
            titulo.textContent = grupo.nombre;
            seccion.append(titulo);
            var lista = document.createElement('ul');
            lista.className = 'list-unstyled mb-0 d-flex flex-wrap gap-1';
            roles.forEach(function (rol) {
                var propio = grupo.roles.get(rol.value);
                var total = propio || comunes.get(rol.value);
                var item = document.createElement('li');
                item.className = 'badge text-wrap text-start ' + (total && total.valido && total.peso === 10000
                    ? 'text-bg-success' : 'text-bg-light border');
                item.textContent = rol.closest('.form-check').querySelector('label').textContent.trim() + ' · ' + (total
                    ? (total.valido ? (total.peso / 100).toLocaleString('es-CL', { maximumFractionDigits: 2 }) + ' %' : 'Incompleta')
                    : 'Sin medición') + (territorio && total && !propio ? ' (común)' : '');
                lista.append(item);
            });
            seccion.append(lista);
            destino.append(seccion);
        });
        indicador.hidden = !destino.children.length;
    }

    function confirmarBorrador(root) {
        var aviso = root.querySelector('[data-confirmacion-borrador]');
        var listado = root.querySelector('[data-alerta-periodo]');
        var errores = listado ? Array.from(listado.querySelectorAll('[data-kind]'), function (error) {
            return error.textContent.trim();
        }) : [];
        if (!window.Swal) return;
        if (aviso) errores.push(aviso.querySelector('[data-error-borrador]').textContent.trim());
        var marcador = aviso || listado;
        if (!marcador || marcador.dataset.sgrMostrado || !errores.length) return;
        marcador.dataset.sgrMostrado = '1';
        var boton = aviso && aviso.querySelector('button');
        var mostrar = window.sgrEncolarAlerta || function (opciones) { return window.Swal.fire(opciones); };
        var contenido = document.createElement('ul');
        contenido.className = 'text-start mb-0';
        Array.from(new Set(errores)).forEach(function (error) {
            var fila = document.createElement('li');
            fila.textContent = error;
            contenido.append(fila);
        });
        mostrar({
            title: aviso ? 'La configuración está incompleta' : 'Revisa la programación',
            html: contenido,
            icon: aviso ? 'warning' : 'error',
            target: marcador.closest('.modal') || document.body,
            showCancelButton: Boolean(aviso),
            confirmButtonText: aviso ? 'Guardar como borrador' : 'Aceptar',
            cancelButtonText: 'Seguir editando',
            focusCancel: Boolean(aviso)
        }).then(function (resultado) {
            if (!boton) return;
            if (resultado.isConfirmed) {
                boton.form.requestSubmit(boton);
            } else {
                var campo = boton.form.querySelector('.item-row:not(.d-none) input[name$="-ponderacion"]')
                    || boton.form.querySelector('#agregar-item');
                if (campo) campo.focus();
            }
        });
    }

    function init(root) {
        var container = root.querySelector('#items-container');
        var totalForms = root.querySelector('[name="form-TOTAL_FORMS"]');
        var templateEl = root.querySelector('#item-vacio');
        var agregar = root.querySelector('#agregar-item');
        if (!container || !totalForms || !templateEl || !agregar || container.dataset.sgrReady === '1') {
            return;
        }
        container.dataset.sgrReady = '1';
        var template = templateEl.innerHTML;
        var opciones = templateEl.content.querySelector('[name$="-delegacion"]').options;
        var carriles = new Map();
        var tarjetas = container.querySelector('[data-tarjetas-periodo]');
        Array.from(opciones).forEach(function (opcion) {
            var carril = document.createElement('section');
            carril.className = 'sgr-carril-periodo border rounded p-2';
            var titulo = document.createElement('h3');
            titulo.className = 'h6';
            titulo.textContent = opcion.textContent.trim();
            carril.append(titulo);
            carril.dataset.territorio = opcion.value;
            carriles.set(opcion.value, carril);
            container.append(carril);
        });
        function ubicar(tarjeta) {
            var selector = tarjeta.querySelector('[name$="-delegacion"]');
            var carril = carriles.get(selector.value);
            if (carril) carril.append(tarjeta);
        }
        var avisoMovimiento = container.closest('section').querySelector('[data-error-mover-item]');
        function mover(tarjeta, destino) {
            var selector = tarjeta.querySelector('[name$="-delegacion"]');
            var anterior = tarjeta.closest('[data-territorio]').dataset.territorio;
            var nombre = function (fila) {
                return fila.querySelector('[name$="-nombre"]').value.normalize('NFKC').toLocaleLowerCase().trim().replace(/\s+/g, ' ');
            };
            var roles = Array.from(tarjeta.querySelectorAll('[name$="-roles"]:checked'), function (rol) { return rol.value; });
            var duplicado = nombre(tarjeta) && tarjeta.querySelector('[name$="-estado"]').checked
                && Array.from(carriles.get(destino).querySelectorAll('.item-row:not(.d-none)')).some(function (fila) {
                    return fila !== tarjeta && fila.querySelector('[name$="-estado"]').checked
                        && nombre(fila) === nombre(tarjeta)
                        && Array.from(fila.querySelectorAll('[name$="-roles"]:checked')).some(function (rol) {
                            return roles.includes(rol.value);
                        });
                });
            avisoMovimiento.textContent = duplicado ? 'Ya existe un ítem con ese nombre para el mismo rol en esa delegación.' : '';
            selector.value = duplicado ? anterior : destino;
            if (!duplicado) ubicar(tarjeta);
        }
        Array.from(tarjetas.children).forEach(ubicar);
        var arrastrada = null;
        container.addEventListener('dragstart', function (evento) {
            var asa = evento.target.closest('[data-arrastrar-item]');
            if (!asa) return;
            arrastrada = asa.closest('.item-row');
            evento.dataTransfer.setData('text/plain', 'item-periodo');
            evento.dataTransfer.effectAllowed = 'move';
        });
        container.addEventListener('dragend', function () { arrastrada = null; });
        container.addEventListener('dragover', function (evento) {
            if (arrastrada && evento.target.closest('[data-territorio]')) evento.preventDefault();
        });
        container.addEventListener('drop', function (evento) {
            var carril = evento.target.closest('[data-territorio]');
            if (!arrastrada || !carril) return;
            evento.preventDefault();
            mover(arrastrada, carril.dataset.territorio);
            actualizarPonderaciones(container);
        });
        container.addEventListener('change', function (evento) {
            if (evento.target.matches('[name$="-delegacion"]')) mover(evento.target.closest('.item-row'), evento.target.value);
        });

        agregar.addEventListener('click', function () {
            tarjetas.insertAdjacentHTML('beforeend', template.replaceAll('__prefix__', totalForms.value));
            ubicar(tarjetas.lastElementChild);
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
        var inicio = form.querySelector('[name="fecha_inicio"]');
        var fin = form.querySelector('[name="fecha_fin"]');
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

    var cabecera = document.querySelector('.sgr-topbar');
    if (cabecera && window.ResizeObserver) {
        new ResizeObserver(function () {
            document.documentElement.style.setProperty('--sgr-altura-cabecera', cabecera.offsetHeight + 'px');
        }).observe(cabecera);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () { init(document); confirmarBorrador(document); });
    } else {
        init(document);
        confirmarBorrador(document);
    }
    document.addEventListener('sgr:modal-cargado', function (event) {
        init(event.detail.container);
        confirmarBorrador(event.detail.container);
    });
})();
