/* Acumula selecciones múltiples de evidencias en formularios de actividad. */
(function () {
    'use strict';

    function init(container) {
        if (typeof DataTransfer === 'undefined') return;

        var root = container || document;
        root.querySelectorAll('input#id_evidencias[type="file"][multiple]').forEach(function (input) {
            if (input.dataset.sgrFilesReady === '1') return;
            input.dataset.sgrFilesReady = '1';

            var lista = root.querySelector('#evidencias-seleccionadas');
            if (!lista) {
                lista = document.createElement('ul');
                lista.className = 'list-group list-group-flush mt-3';
                lista.setAttribute('aria-live', 'polite');
                input.insertAdjacentElement('afterend', lista);
            }

            var archivosAcumulados = new DataTransfer();

            function renderizar() {
                input.files = archivosAcumulados.files;
                lista.replaceChildren();
                lista.classList.toggle('d-none', archivosAcumulados.files.length === 0);

                Array.prototype.forEach.call(archivosAcumulados.files, function (archivo, indice) {
                    var elemento = document.createElement('li');
                    elemento.className = 'list-group-item d-flex justify-content-between align-items-center px-0';

                    var nombre = document.createElement('span');
                    nombre.className = 'text-truncate';
                    nombre.textContent = archivo.name;
                    elemento.appendChild(nombre);

                    var controles = document.createElement('span');
                    controles.className = 'd-flex align-items-center gap-2 ms-2';
                    var tamano = document.createElement('span');
                    tamano.className = 'small text-muted';
                    tamano.textContent = Math.ceil(archivo.size / 1024) + ' KB';
                    controles.appendChild(tamano);

                    var quitar = document.createElement('button');
                    quitar.type = 'button';
                    quitar.className = 'btn btn-sm btn-outline-danger';
                    quitar.title = 'Quitar archivo';
                    quitar.setAttribute('aria-label', 'Quitar ' + archivo.name);
                    quitar.innerHTML = '<i class="bi bi-x-lg" aria-hidden="true"></i>';
                    quitar.addEventListener('click', function () {
                        var restantes = new DataTransfer();
                        Array.prototype.forEach.call(archivosAcumulados.files, function (actual, indiceActual) {
                            if (indiceActual !== indice) restantes.items.add(actual);
                        });
                        archivosAcumulados = restantes;
                        renderizar();
                    });
                    controles.appendChild(quitar);
                    elemento.appendChild(controles);
                    lista.appendChild(elemento);
                });
            }

            input.addEventListener('change', function () {
                Array.prototype.forEach.call(input.files, function (archivo) {
                    var repetido = Array.prototype.some.call(
                        archivosAcumulados.files,
                        function (existente) {
                            return existente.name === archivo.name
                                && existente.size === archivo.size
                                && existente.lastModified === archivo.lastModified;
                        }
                    );
                    if (!repetido) archivosAcumulados.items.add(archivo);
                });
                renderizar();
            });
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () { init(document); });
    } else {
        init(document);
    }
    document.addEventListener('sgr:modal-cargado', function (event) {
        init(event.detail && event.detail.container ? event.detail.container : document);
    });
})();