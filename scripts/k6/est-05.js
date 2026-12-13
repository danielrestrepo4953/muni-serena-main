import http from 'k6/http';
import crypto from 'k6/crypto';
import exec from 'k6/execution';
import { sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const base = 'https://34.193.95.202.sslip.io';
const login = base + '/login/';
const ref = JSON.parse(open(__ENV.REFERENCIA));
const cuentas = JSON.parse(open(__ENV.CUENTAS));
const error = new Rate('evidencia_fallida');
const tiempo = new Trend('subida_ms', true);
export const options = {
    scenarios: { cargas: {executor:'per-vu-iterations', vus:3, iterations:1, maxDuration:'2m'} },
    thresholds: { evidencia_fallida:['rate==0'], subida_ms:['p(95)<=8000'] },
};
export default function () {
    const i = exec.vu.idInTest - 1;
    const cuenta = cuentas[i];
    const actividad = ref.actividades[i];
    const nombre = 'est05-' + ref.lote + '-' + actividad + '.txt';
    const linea = 'Archivo de laboratorio ' + nombre + '\n';
    const datos = linea.repeat(Math.ceil(1000000 / linea.length)).slice(0, 1000000);
    const origen = crypto.sha256(datos, 'hex');
    const ruta = base + '/actividades-app/' + actividad + '/editar/';
    const formulario = http.get(login);
    const csrf = formulario.html().find('input[name=csrfmiddlewaretoken]').first().attr('value');
    const perfil = http.post(login,{username:cuenta.usuario,password:cuenta.clave,csrfmiddlewaretoken:csrf},{headers:{Referer:login}});
    if (perfil.status !== 200 || perfil.html().find('dl dd').first().text().trim() !== cuenta.usuario)
        exec.test.abort('No se pudo autenticar la cuenta de laboratorio');
    const token = perfil.html().find('input[name=csrfmiddlewaretoken]').first().attr('value');
    sleep(Math.max(0, exec.scenario.startTime + 10000 - Date.now()) / 1000);
    const inicio = Date.now();
    const res = http.post(ruta, {csrfmiddlewaretoken:token,fecha:ref.fecha,
        descripcion:'Registro de evidencias para prueba de concurrencia',
        evidencias:http.file(datos,nombre,'text/plain')},
        {headers:{Referer:ruta,'X-Requested-With':'XMLHttpRequest'},redirects:0,timeout:'30s'});
    const fin = Date.now();
    tiempo.add(fin-inicio);
    const confirmado = res.status === 200 && res.headers['Content-Type']?.includes('application/json') &&
        res.json('redirect') === '/actividades-app/';
    const galeria = http.get(base + '/evidencias/actividad/' + actividad + '/evidencias/');
    const doc = galeria.html();
    const enlaces = doc.find('article a[href$="/' + nombre + '"]');
    const asociada = galeria.status === 200 && doc.find('h1').text().trim() === 'Evidencias de ACT-' + actividad && enlaces.size() === 1;
    const href = asociada && enlaces.attr('href');
    const descarga = href && href.startsWith('/') && !href.startsWith('//') &&
        http.get(base + href,{responseType:'binary',timeout:'30s'});
    const bytes = descarga && descarga.body ? descarga.body.byteLength : 0;
    const destino = bytes ? crypto.sha256(descarga.body,'hex') : '';
    const ok = Boolean(confirmado && asociada && descarga.status===200 && bytes===1000000 && destino===origen);
    error.add(!ok);
    console.log(JSON.stringify({actividad,nombre,inicio,fin,confirmado,asociada,bytes,origen,destino,ok,http:res.status}));
}
