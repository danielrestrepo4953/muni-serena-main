import http from 'k6/http';
import exec from 'k6/execution';
import {sleep} from 'k6';
import {Rate, Trend, Counter} from 'k6/metrics';

// REFERENCIA: cinco filas de laboratorio {usuario, actividad, evidencia, accion, motivo}.
const base = __ENV.BASE_URL || 'https://34.193.95.202.sslip.io';
const cuentas = JSON.parse(open(__ENV.CUENTAS));
const filas = JSON.parse(open(__ENV.REFERENCIA));
const estados = {aprobar:'Aprobada', rechazar:'Rechazada', solicitar_correccion:'Correccion solicitada'};
if (filas.length !== 5 || ['usuario','actividad','evidencia'].some(k => new Set(filas.map(f=>f[k])).size !== 5) ||
    filas.some(f => !cuentas.some(c => c.usuario === f.usuario) || !estados[f.accion] || !f.motivo))
    throw Error('Se requieren cinco revisores y evidencias distintas con decisiones previstas.');
const demora = new Trend('decision_ms',true);
const errores = new Rate('decision_fallida');
const verificadas = new Counter('decisiones_verificadas');
export const options = {scenarios:{revision:{executor:'per-vu-iterations',vus:5,iterations:1,maxDuration:'2m',gracefulStop:'10s'}},
    thresholds:{decision_ms:['p(95)<=5000'],decision_fallida:['rate==0'],decisiones_verificadas:['count==5']}};
function detalle(url) {
    const res = http.get(url,{headers:{'Cache-Control':'no-cache'},timeout:'10s'});
    return res.status === 200 ? res.json('registro') : null;
}
export default function () {
    const f = filas[exec.vu.idInTest-1];
    const cuenta = cuentas.find(c=>c.usuario===f.usuario);
    const login = base+'/login/';
    const form = http.get(login,{timeout:'8s'});
    if (form.status !== 200) exec.test.abort('Formulario de ingreso inaccesible');
    const perfil = http.post(login,{username:cuenta.usuario,password:cuenta.clave,
        csrfmiddlewaretoken:form.html().find('input[name=csrfmiddlewaretoken]').first().attr('value')},
        {headers:{Referer:login},timeout:'10s'});
    if (perfil.status !== 200 || perfil.html().find('dl dd').first().text().trim() !== cuenta.usuario)
        exec.test.abort('Sesión de revisor no confirmada');
    const url = base+'/api/verificacion-evidencias/actividades/'+f.actividad+'/';
    const antes = detalle(url);
    if (!antes || antes.estado !== 'Pendiente' || !antes.decisiones.includes(f.accion) ||
        !antes.evidencias.some(e => e.id===f.evidencia)) exec.test.abort('Registro de ensayo no preparado');
    const csrf = perfil.html().find('input[name=csrfmiddlewaretoken]').first().attr('value');
    const objetivo = exec.scenario.startTime + 20000;
    if (Date.now() > objetivo) exec.test.abort('Preparación fuera de la ventana de simultaneidad');
    sleep(Math.max(0,objetivo-Date.now())/1000);
    const inicio=Date.now();
    const res=http.post(url+'decision/',JSON.stringify({version:antes.version,decision:f.accion,comentario:f.motivo}),
        {headers:{'Content-Type':'application/json','X-CSRFToken':csrf,Referer:base+'/'},timeout:'15s'});
    const fin=Date.now();
    demora.add(fin-inicio);
    const despues=detalle(url);
    const ok=Boolean(res.status===200 && despues && despues.id===f.actividad &&
        despues.estado===estados[f.accion] && despues.comentario===f.motivo &&
        despues.verificador===(f.nombreRevisor || f.usuario) && despues.evidencias.some(e=>e.id===f.evidencia));
    errores.add(!ok);
    verificadas.add(ok ? 1 : 0);
    console.log(JSON.stringify({actividad:f.actividad,evidencia:f.evidencia,accion:f.accion,inicio,fin,ok}));
}
