import http from 'k6/http';
import exec from 'k6/execution';
import encoding from 'k6/encoding';
import {sleep} from 'k6';
import {Trend, Rate, Counter} from 'k6/metrics';

const base = __ENV.BASE_URL || 'https://34.193.95.202.sslip.io';
const cuentas = JSON.parse(open(__ENV.CUENTAS));
const ref = JSON.parse(open(__ENV.REFERENCIA));
const demora = new Trend('operacion_ms',true);
const errores = new Rate('fallos');
const completas = new Counter('operaciones');
export const options = {noCookiesReset:true, scenarios:{mixta:{executor:'per-vu-iterations',vus:6,iterations:40,maxDuration:'6m',gracefulStop:'15s'}},
    thresholds:{fallos:['rate==0'],'operacion_ms{tipo:xlsx}':['p(95)<=15000'],'operacion_ms{tipo:pdf}':['p(95)<=15000'],
        'operacion_ms{tipo:buscar}':['p(95)<=4000'],'operaciones{tipo:xlsx}':['count==20'],
        'operaciones{tipo:pdf}':['count==20'],'operaciones{tipo:buscar}':['count==200']}};
export default function () {
    const ronda=exec.vu.iterationInScenario;
    const id=exec.vu.idInTest-1;
    if (!ronda) {
        const login=base+'/login/', cuenta=cuentas.find(c=>c.usuario==='est01_00'+(id+1));
        const form=http.get(login);
        const csrf=form.html().find('input[name=csrfmiddlewaretoken]').first().attr('value');
        const perfil=http.post(login,{username:cuenta.usuario,password:cuenta.clave,csrfmiddlewaretoken:csrf},{headers:{Referer:login}});
        if(perfil.status!==200 || perfil.html().find('dl dd').first().text().trim()!==cuenta.usuario) exec.test.abort('Identidad no confirmada');
    }
    const tipo=id ? 'buscar' : (ronda%2 ? 'pdf' : 'xlsx');
    const casos=[['Ensayo Busqueda Alfa',ref.ids.slice(0,1)],['Ensayo Busqueda',ref.ids],['Sin coincidencias EST Ocho',[]]];
    const [q,ids]=casos[(ronda+id)%3];
    const ruta=id ? '/vecinos/buscar/?q='+encodeURIComponent(q) : '/reportes/exportar/'+(tipo==='pdf'?'pdf/':'');
    sleep(Math.max(0,exec.scenario.startTime+12000+3000*ronda-Date.now())/1000);
    const inicio=Date.now();
    const res=http.get(base+ruta,{redirects:0,responseType:id?'text':'binary',timeout:'20s'});
    const fin=Date.now();
    demora.add(fin-inicio,{tipo});
    let ok=res.status===200;
    if(id && ok) {
        const filas=res.json('results');
        ok=Array.isArray(filas) && filas.length===ids.length && filas.every((f,i)=>f.id===ids[i]);
    }
    if(!id && ok) ok=res.body.byteLength>0 && res.headers['Content-Type'].includes(tipo==='pdf'?'application/pdf':'spreadsheetml');
    errores.add(!ok); completas.add(ok?1:0,{tipo});
    console.log(JSON.stringify({id,ronda,tipo,inicio,fin,ok,archivo:!id&&ok?encoding.b64encode(res.body):undefined}));
}
