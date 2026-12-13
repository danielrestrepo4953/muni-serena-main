import http from 'k6/http';
import exec from 'k6/execution';
import { sleep } from 'k6';
import { Trend, Rate, Counter } from 'k6/metrics';

const base = 'https://34.193.95.202.sslip.io';
const login = base + '/login/';
const cuentas = JSON.parse(open(__ENV.CUENTAS)).slice(0, 15);
const referencia = JSON.parse(open(__ENV.REFERENCIA));
if (cuentas.length !== 15 || new Set(cuentas.map(c => c.usuario)).size !== 15) {
    throw Error('Se requieren 15 cuentas distintas.');
}
const casos = [
    { q: 'Ensayo Busqueda Alfa', ids: referencia.ids.slice(0, 1) },
    { q: 'Ensayo Busqueda', ids: referencia.ids },
    { q: 'Sin coincidencias EST Dos', ids: [] },
];
const fases = [
    ['usuarios_1', 1, 120], ['usuarios_5', 5, 120], ['usuarios_10', 10, 120],
    ['pico_15', 15, 60], ['recuperacion', 1, 120],
];
const tiempo = new Trend('busqueda_ms', true);
const fallos = new Rate('busquedas_fallidas');
const discrepancias = new Counter('resultados_incorrectos');
const thresholds = { resultados_incorrectos: ['count==0'] };
for (const [etapa] of fases) {
    thresholds['busqueda_ms{etapa:' + etapa + '}'] = etapa === 'pico_15' ? [] : ['p(95)<=3000'];
    thresholds['busquedas_fallidas{etapa:' + etapa + '}'] = etapa === 'pico_15' ? [] : ['rate<0.01'];
}
export const options = {
    noCookiesReset: true,
    scenarios: { buscar: { executor: 'ramping-vus', startVUs: 1,
        stages: fases.flatMap(([, target, segundos]) => [
            { duration: '1s', target }, { duration: segundos + 's', target },
        ]), gracefulStop: '15s', gracefulRampDown: '15s' } },
    thresholds,
};
function autenticar(cuenta) {
    const form = http.get(login);
    const token = form.status === 200 && form.html().find('input[name=csrfmiddlewaretoken]').first().attr('value');
    if (!token) exec.test.abort('Formulario de acceso no disponible');
    const perfil = http.post(login, { username: cuenta.usuario, password: cuenta.clave, csrfmiddlewaretoken: token },
        { headers: { Referer: login } });
    if (perfil.status !== 200 || perfil.url !== login + 'perfil/' ||
        perfil.html().find('dl dd').first().text().trim() !== cuenta.usuario) {
        exec.test.abort('No se pudo verificar la sesión de prueba');
    }
}
export default function () {
    const indice = exec.vu.idInTest - 1;
    if (exec.vu.iterationInScenario === 0) autenticar(cuentas[indice]);
    let fin = exec.scenario.startTime;
    const fase = fases.find(([, , segundos]) => {
        fin += (segundos + 1) * 1000;
        return Date.now() < fin;
    }) || fases[fases.length - 1];
    const tags = { etapa: fase[0] };
    const caso = casos[(indice + exec.vu.iterationInScenario) % casos.length];
    const inicio = Date.now();
    const res = http.get(base + '/vecinos/buscar/?q=' + encodeURIComponent(caso.q), { redirects: 0, timeout: '10s' });
    tiempo.add(Date.now() - inicio, tags);
    let coincide = false;
    if (res.status === 200) {
        try {
            const filas = res.json('results');
            coincide = Array.isArray(filas) && filas.length === caso.ids.length &&
                filas.every((v, i) => v.id === caso.ids[i] && v.territorio_id === referencia.delegacion);
        } catch (_) { coincide = false; }
    }
    discrepancias.add(res.status === 200 && !coincide ? 1 : 0);
    fallos.add(!coincide, tags);
    if (!coincide && exec.vu.iterationInScenario === 0) exec.test.abort('Falló la búsqueda inicial, HTTP ' + res.status);
    sleep(5);
}
