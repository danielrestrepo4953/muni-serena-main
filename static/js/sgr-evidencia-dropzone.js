/*
 * Dropzone de evidencias. Se inicializa al cargar la página y cada vez que el
 * modal inyecta el formulario de subida (evento "sgr:modal-cargado").
 * Solo se aceptan fotografías (jpg, jpeg, png, webp, gif, bmp, tiff).
 */
(function () {
    'use strict';

    var FORMATOS_IMAGEN = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tiff'];
    var TAMANO_IMAGEN = 1.5 * 1024 * 1024;

    function formatosSegunOrigen(origen) {
        return {
            formatos: FORMATOS_IMAGEN,
            tamano: TAMANO_IMAGEN,
            etiqueta: 'Solo fotografías (jpg, jpeg, png, webp, gif, bmp, tiff) · máximo 1.5 MB.',
        };
    }

    function init() {
        var dropzone = document.getElementById('dropzone-evidencias');
        if (!dropzone || dropzone.dataset.sgrReady === '1') {
            return;
        }
        var input = document.getElementById('id_imagen');
        var origen = document.getElementById('id_origen');
        if (!input) {
            return;
        }
        dropzone.dataset.sgrReady = '1';
        var label = document.getElementById('archivo-seleccionado');
        var textoFormatos = document.getElementById('texto-formatos');

        function configuracionActual() {
            var valor = origen && origen.value ? origen.value : 'escritorio';
            return formatosSegunOrigen(valor);
        }

        function refrescarAyuda() {
            if (textoFormatos) {
                textoFormatos.textContent = configuracionActual().etiqueta;
            }
            if (input) {
                input.accept = configuracionActual().formatos.map(function (ext) { return '.' + ext; }).join(',');
            }
        }

        function mostrarArchivo(file) {
            var ext = (file.name.split('.').pop() || '').toLowerCase();
            var config = configuracionActual();
            if (config.formatos.indexOf(ext) === -1) {
                label.textContent = 'Formato no permitido para el origen seleccionado.';
                input.value = '';
                return false;
            }
            if (file.size > config.tamano) {
                label.textContent = 'El archivo supera el tamaño máximo permitido.';
                input.value = '';
                return false;
            }
            label.textContent = file.name;
            return true;
        }

        refrescarAyuda();
        if (origen) {
            origen.addEventListener('change', function () {
                refrescarAyuda();
                input.value = '';
                if (label) { label.textContent = ''; }
            });
        }

        dropzone.addEventListener('click', function () { input.click(); });
        dropzone.addEventListener('keydown', function (e) {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); input.click(); }
        });
        input.addEventListener('change', function () { if (input.files.length) { mostrarArchivo(input.files[0]); } });

        ['dragenter', 'dragover'].forEach(function (ev) {
            dropzone.addEventListener(ev, function (e) { e.preventDefault(); dropzone.classList.add('dragover'); });
        });
        ['dragleave', 'drop'].forEach(function (ev) {
            dropzone.addEventListener(ev, function (e) { e.preventDefault(); dropzone.classList.remove('dragover'); });
        });
        dropzone.addEventListener('drop', function (e) {
            var archivos = e.dataTransfer.files;
            if (!archivos.length) { return; }
            if (mostrarArchivo(archivos[0])) {
                var dt = new DataTransfer();
                dt.items.add(archivos[0]);
                input.files = dt.files;
            }
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    document.addEventListener('sgr:modal-cargado', init);
})();
