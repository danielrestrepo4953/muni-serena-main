import http from 'k6/http';
import exec from 'k6/execution';
import { sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const ref = JSON.parse(open(__ENV.REFERENCIA));
const cuentas = JSON.parse(open(__ENV.CUENTAS));
const base = 'https://34.193.95.202.sslip.io';
const login = base + '/login/';
const listado = base + '/social/casos/?q=' + encodeURIComponent(ref.consulta);
const demora = new Trend('listado_ms', true);
const errores = new Rate('listado_fallido');
const altas = new Rate('alta_fallida');
const controles = new Rate('verificacion_fallida');

export const options = {
    scenarios: { mixto: { executor: 'per-vu-iterations', vus: 10, iterations: 1, maxDuration: '3m', gracefulStop: '5s' } },
    thresholds: { listado_ms: ['p(95)<=4000'], listado_fallido: ['rate<0.01'],
        alta_fallida: ['rate==0'], verificacion_fallida: ['rate==0'] },
};

function esperar(segundos) {
    sleep(Math.max(0, exec.scenario.startTime + segundos * 1000 - Date.now()) / 1000);
}
function registrar(escritor, ronda, token) {
    const caso = ref.casos[escritor][Math.floor(ronda / 3)];
    const ruta = '/social/casos/' + caso + '/';
    const marca = ref.lote + '-' + escritor + '-' + ronda;
    const inicio = Date.now();
    const res = http.post(base + ruta + 'atencion/', {
        csrfmiddlewaretoken: token, servicio: 'Orientación municipal', tipo_atencion: ref.tipo,
        observacion: marca, resultado: 'Pendiente',
    }, { headers: { Referer: base + ruta, 'X-Requested-With': 'XMLHttpRequest' }, redirects: 0, timeout: '8s' });
    const ok = res.status === 200 && res.headers['Content-Type']?.includes('application/json') && res.json('redirect') === ruta;
    altas.add(!ok);
    console.log(JSON.stringify({tipo:'alta', caso, marca, ok, inicio, fin:Date.now()}));
}

function consultar(lector, ronda) {
    const inicio = Date.now();
    const res = http.get(listado, { redirects: 0, timeout:'8s' });
    const fin = Date.now();
    demora.add(fin - inicio);
    const doc = res.status === 200 ? res.html() : null;
    const filas = {};
    for (const [escritor, casos] of ref.casos.entries()) {
        for (const caso of casos) {
            const ruta = '/social/casos/' + caso + '/';
            const fila = doc?.find('tr[data-row]').has('a[href="' + ruta + '"]');
            const valor = fila?.find('.badge').text().match(/(\d+)\s*\/\s*3/);
            const nombre = ref.consulta + (escritor ? ' Beta' : ' Alfa');
            if (valor && fila.find('td').eq(2).text().trim() === nombre) filas[caso] = Number(valor[1]);
        }
    }
    const ok = Object.keys(filas).length === 6;
    errores.add(!ok);
    console.log(JSON.stringify({tipo:'lista', lector, ronda, inicio, fin, ok, filas}));
    // Un lector abre cada historial desde su fila después de la última escritura.
    if (ronda === 19 && lector < 6) {
        const escritor = Math.floor(lector / 3);
        const indice = lector % 3;
        const caso = ref.casos[escritor][indice];
        const ruta = '/social/casos/' + caso + '/';
        const detalle = filas[caso] === 3 && http.get(base + ruta, {redirects:0, timeout:'8s'});
        const marcas = [0, 1, 2].map(i => ref.lote + '-' + escritor + '-' + (indice * 3 + i));
        const visible = detalle && detalle.status === 200 && marcas.every(m => detalle.html().find('p').text().includes(m));
        controles.add(!visible);
        console.log(JSON.stringify({tipo:'historial', caso, marcas, ok:Boolean(visible)}));
    }
}
export default function () {
    const id = exec.vu.idInTest - 1;
    const cuenta = cuentas[id];
    const form = http.get(login);
    const csrf = form.html().find('input[name=csrfmiddlewaretoken]').first().attr('value');
    const perfil = http.post(login, { username:cuenta.usuario, password:cuenta.clave, csrfmiddlewaretoken:csrf },
        { headers:{ Referer:login } });
    if (perfil.status !== 200 || perfil.html().find('dl dd').first().text().trim() !== cuenta.usuario)
        exec.test.abort('Sesión de prueba no verificada');
    const token = perfil.html().find('input[name=csrfmiddlewaretoken]').first().attr('value');
    if (id >= 8) {
        for (let i=0; i<9; i++) { esperar(20 + 10*i); registrar(id-8, i, token); }
    } else {
        for (let i=0; i<20; i++) { esperar(15 + 5*i); consultar(id, i); }
    }
}
