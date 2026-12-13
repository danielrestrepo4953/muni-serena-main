import http from 'k6/http';
import exec from 'k6/execution';
import { sleep } from 'k6';
import { Rate, Trend, Counter } from 'k6/metrics';

const base = 'https://34.193.95.202.sslip.io';
const login = base + '/login/';
const perfil = login + 'perfil/';
const prueba = __ENV.MODO || 'humo';
const cuentas = JSON.parse(open(__ENV.CUENTAS));
if (!['humo', 'carga'].includes(prueba)) throw Error('MODO debe ser humo o carga');
const cantidad = prueba === 'humo' ? 1 : 15;
if (!Array.isArray(cuentas) || cantidad < 1 || cuentas.length < cantidad ||
    cuentas.slice(0, cantidad).some(c => !c.usuario || !c.clave || !c.rol) ||
    new Set(cuentas.slice(0, cantidad).map(c => c.usuario)).size !== cantidad) {
    throw Error('Se requieren cuentas distintas con usuario, clave y rol');
}

const tiempos = new Trend('ingreso_ms', true);
const fallos = new Rate('ciclos_fallidos');
const identidades = new Counter('identidades_incorrectas');
const etapas = [
    { nombre: 'usuarios_1', target: 1, segundos: 120 },
    { nombre: 'usuarios_5', target: 5, segundos: 120 },
    { nombre: 'usuarios_10', target: 10, segundos: 120 },
    { nombre: 'pico_15', target: 15, segundos: 60 },
    { nombre: 'recuperacion', target: 1, segundos: 120 },
];
const thresholds = { identidades_incorrectas: ['count==0'] };
for (const etapa of prueba === 'humo' ? ['humo'] : etapas.map(e => e.nombre)) {
    const observacion = etapa === 'pico_15';
    thresholds['ingreso_ms{etapa:' + etapa + '}'] = observacion ? [] : ['p(95)<=4000'];
    thresholds['ciclos_fallidos{etapa:' + etapa + '}'] = observacion ? [] : ['rate<0.01'];
}
export const options = {
    scenarios: { acceso: prueba === 'humo'
        ? { executor: 'shared-iterations', vus: 1, iterations: 1 }
        : { executor: 'ramping-vus', startVUs: 1, gracefulRampDown: '30s',
            stages: etapas.map(({ target, segundos }) => [
                { duration: '1s', target }, { duration: segundos + 's', target }
            ]).flat() } },
    thresholds,
};

function ciclo(cuenta, tags) {
    const pagina = http.get(login);
    if (pagina.status !== 200 || !pagina.body) return 'formulario';
    const csrf = pagina.html().find('input[name=csrfmiddlewaretoken]').first().attr('value');
    if (!csrf) return 'formulario';
    const inicio = Date.now();
    const respuesta = http.post(login, {
        username: cuenta.usuario, password: cuenta.clave, csrfmiddlewaretoken: csrf,
    }, { headers: { Referer: login } });
    if (respuesta.status !== 200 || respuesta.url !== perfil) return 'acceso al perfil';
    const doc = respuesta.html();
    const usuario = doc.find('dl dd').first().text().trim();
    if (!usuario) return 'perfil sin identificador';
    if (usuario !== cuenta.usuario) {
        identidades.add(1);
        exec.test.abort('La sesión pertenece a otro usuario');
        return 'identidad';
    }
    const rol = doc.find('i.bi-person-badge').parent().text().trim();
    if (rol !== 'Rol: ' + cuenta.rol) return 'rol del perfil';
    tiempos.add(Date.now() - inicio, tags);
    const token = doc.find('form[action="/login/logout/"] input[name=csrfmiddlewaretoken]').attr('value');
    if (!token) return 'formulario de salida';
    const salida = http.post(login + 'logout/', { csrfmiddlewaretoken: token },
        { redirects: 0, headers: { Referer: perfil } });
    if (salida.status !== 302) return 'cierre de sesión';
    const control = http.get(perfil);
    if (control.status !== 200 || !control.html().find('input[name=password]').size()) return 'sesión aún abierta';
    return '';
}

export default function () {
    const indice = exec.vu.idInTest - 1;
    const transcurrido = Date.now() - exec.scenario.startTime;
    let fin = 0;
    const etapa = etapas.find(e => {
        fin += (e.segundos + 1) * 1000;
        return transcurrido < fin;
    }) || etapas[etapas.length - 1];
    const tags = { etapa: prueba === 'humo' ? 'humo' : etapa.nombre };
    identidades.add(0);
    const error = ciclo(cuentas[indice], tags);
    fallos.add(Boolean(error), tags);
    if (error && exec.vu.iterationInScenario === 0) {
        exec.test.abort('Falló la primera comprobación de la cuenta ' + (indice + 1) + ': ' + error);
    }
    if (prueba === 'carga') sleep(5);
}
