import http from 'k6/http';
import exec from 'k6/execution';
import { sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

// Cada ejecución necesita un manifiesto nuevo de casos vacíos: tres atenciones por caso.
const ref = JSON.parse(open(__ENV.REFERENCIA));
const cuentas = JSON.parse(open(__ENV.CUENTAS));
const base = 'https://34.193.95.202.sslip.io';
const login = base + '/login/';
const demora = new Trend('registro_ms', true);
const fallos = new Rate('registro_fallido');
const scenarios = {};
const thresholds = {};
Object.entries(ref.bloques).forEach(([nombre, casos], i) => {
    scenarios[nombre] = { executor: 'per-vu-iterations', vus: casos.length, iterations: 3,
        startTime: (i * 50) + 's', maxDuration: '45s', gracefulStop: '4s' };
    thresholds['registro_ms{etapa:' + nombre + '}'] = nombre === 'pico' ? [] : ['p(95)<=5000'];
    thresholds['registro_fallido{etapa:' + nombre + '}'] = nombre === 'pico' ? [] : ['rate<0.01'];
});
export const options = { scenarios, thresholds, noCookiesReset: true };
let token, puesto;
export default function () {
    const fase = exec.scenario.name;
    const casos = ref.bloques[fase];
    const vuelta = exec.vu.iterationInScenario;
    if (vuelta === 0) {
        // El primer envío de cada usuario espera a los demás antes de registrar.
        puesto = exec.scenario.iterationInTest;
        if (puesto >= casos.length) exec.test.abort('Asignación de usuario fuera del lote');
        const cuenta = cuentas[puesto];
        const form = http.get(login);
        const csrf = form.html().find('input[name=csrfmiddlewaretoken]').first().attr('value');
        const perfil = http.post(login, {username: cuenta.usuario, password: cuenta.clave,
            csrfmiddlewaretoken: csrf}, {headers: {Referer: login}});
        if (perfil.status !== 200 || perfil.html().find('dl dd').first().text().trim() !== cuenta.usuario)
            exec.test.abort('Sesión de laboratorio no confirmada');
        token = perfil.html().find('input[name=csrfmiddlewaretoken]').first().attr('value');
    }
    const objetivo = exec.scenario.startTime + (15 + vuelta * 8) * 1000;
    sleep(Math.max(0, objetivo - Date.now()) / 1000);
    const caso = casos[puesto].caso;
    const ruta = '/social/casos/' + caso + '/';
    const marca = [ref.lote, fase, puesto, vuelta].join('-');
    const inicio = Date.now();
    const res = http.post(base + ruta + 'atencion/', {
        csrfmiddlewaretoken: token, servicio: 'Orientación municipal', tipo_atencion: ref.tipo,
        observacion: marca, resultado: 'Pendiente',
    }, {headers: {Referer: base + ruta, 'X-Requested-With': 'XMLHttpRequest'}, redirects: 0, timeout: '10s'});
    const ms = Date.now() - inicio;
    const ok = res.status === 200 && res.headers['Content-Type']?.includes('application/json') &&
        res.json('redirect') === ruta;
    const tags = {etapa: fase};
    demora.add(ms, tags);
    fallos.add(!ok, tags);
    console.log('EST03 ' + JSON.stringify({marca, caso, vecino: casos[puesto].vecino, ok}));
}
