import http from 'k6/http';
import exec from 'k6/execution';
import {sleep} from 'k6';
import {Rate, Trend, Counter} from 'k6/metrics';

const base = __ENV.BASE_URL || 'https://34.193.95.202.sslip.io';
const cuentas = JSON.parse(open(__ENV.CUENTAS));
const ref = JSON.parse(open(__ENV.REFERENCIA));
const tiempo = new Trend('consulta_ms',true);
const fallos = new Rate('consulta_fallida');
const correctas = new Counter('totales_correctos');
export const options = {
    scenarios:{resumen:{executor:'per-vu-iterations',vus:3,iterations:10,maxDuration:'2m',gracefulStop:'10s'}},
    noCookiesReset:true, thresholds:{consulta_ms:['p(95)<=6000'],consulta_fallida:['rate==0'],totales_correctos:['count==30']},
};
export default function () {
    const cuenta=cuentas.find(c=>c.usuario==='est01_00'+exec.vu.idInTest);
    const ronda=exec.vu.iterationInScenario;
    if (ronda===0) {
        const login=base+'/login/';
        const form=http.get(login);
        const token=form.html().find('input[name=csrfmiddlewaretoken]').first().attr('value');
        const perfil=http.post(login,{username:cuenta.usuario,password:cuenta.clave,csrfmiddlewaretoken:token},{headers:{Referer:login}});
        if(perfil.status!==200 || perfil.html().find('dl dd').first().text().trim()!==cuenta.usuario)
            exec.test.abort('No se confirmó la sesión de laboratorio');
    }
    sleep(Math.max(0,exec.scenario.startTime+15000+5000*ronda-Date.now())/1000);
    const inicio=Date.now();
    const res=http.get(base+'/resumen-alcalde/?periodo='+ref.periodo,{redirects:0,timeout:'10s'});
    const fin=Date.now();
    tiempo.add(fin-inicio);
    let ok=false;
    if(res.status===200){
        const doc=res.html();
        const opcion=doc.find('#filtro-periodo option[selected]');
        const tarjetas=doc.find('.indicador-card');
        const valores={};
        for (let i=0; i<tarjetas.size(); i++) { const t=tarjetas.eq(i); valores[t.find('p').first().text().trim()]=t.find('p').last().text().trim(); }
        const filas=doc.find('.tabla-resumen tbody tr');
        const celdas=filas.first().find('td');
        const esperadas=ref.fila.map(String);
        if(ref.pendientes) esperadas[3]+=' '+ref.pendientes+' pendientes';
        if(ref.realizados) esperadas[4]+=' '+ref.realizados+' realizados';
        ok=opcion.attr('value')===String(ref.periodo) && opcion.text().trim()===ref.nombre &&
            tarjetas.size()===Object.keys(ref.kpis).length && Object.entries(ref.kpis).every(([k,v])=>valores[k]===String(v)) &&
            filas.size()===1 && celdas.size()===10 && celdas.first().text().trim()===ref.delegacion &&
            esperadas.every((v,i)=>{
                const texto=celdas.eq(i+1).text().trim().replace(/\s+/g,' ');
                return i===8 ? texto.endsWith('%') && Number(texto.slice(0,-1).replace(',','.'))===ref.fila[i] : texto===v;
            });
    }
    fallos.add(!ok); correctas.add(ok?1:0);
    console.log(JSON.stringify({usuario:cuenta.usuario,ronda,inicio,fin,http:res.status,ok}));
}
