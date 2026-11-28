/* Escala BasseHummer 2.0 — sincronização offline serializada e idempotente. */
(function(){
'use strict';
const $=s=>document.querySelector(s);
const base=()=>{try{if(window.NativeBridge&&NativeBridge.serverUrl)return String(NativeBridge.serverUrl()).replace(/\/$/,'');}catch(e){}return location.origin==='null'?'':location.origin.replace(/\/$/,'');};
window.serverBase=base;
function openQueueDB(){return new Promise((resolve,reject)=>{const req=indexedDB.open('bassehummer_offline_v1',2);req.onerror=()=>reject(req.error);req.onsuccess=()=>resolve(req.result);});}
async function updateQueue(item){const db=await openQueueDB();return new Promise((resolve,reject)=>{if(!db.objectStoreNames.contains('queue')){db.close();reject(Error('Fila offline não encontrada'));return;}const tx=db.transaction('queue','readwrite');tx.objectStore('queue').put(item);tx.oncomplete=()=>{db.close();resolve();};tx.onerror=()=>{db.close();reject(tx.error);};tx.onabort=()=>{db.close();reject(tx.error||Error('Falha ao atualizar fila offline'));};});}
async function status(){try{const q=await dbAll('queue'),pending=q.filter(x=>x.state!=='conflict').length,conflicts=q.filter(x=>x.state==='conflict').length,last=localStorage.getItem('escala-last-sync'),el=$('#offlinebadge');if(el){el.textContent=(navigator.onLine?'Rede disponível':'Sem conexão')+' • '+pending+' pendente(s) • '+conflicts+' conflito(s)'+(last?' • Última sync: '+new Date(last).toLocaleString():'');el.style.background=pending||conflicts?'#fff1d6':'#e8f7ef';}}catch(e){}}
window.offlineStatus=status;
function remapValue(value,map){if(!value||typeof value!=='object')return value;const out=Array.isArray(value)?value.map(v=>remapValue(v,map)):{...value};for(const k of ['post_id','employee_id','id'])if(out[k]!=null&&map[String(out[k])]!=null)out[k]=map[String(out[k])];return out;}
function normalized(o,collection){const derived=['_offline','_local','id','total_funcionarios','nome_funcionario'];if(['vacations','occurrences','shift-swaps'].includes(collection))derived.push('posto','nome','re');if(collection==='employees')derived.push('posto','setor');const x={};Object.keys(o||{}).filter(k=>!derived.includes(k)).sort().forEach(k=>x[k]=o[k]);return x;}
function sameFields(a,b,collection){if(!a||!b)return false;const x=normalized(a,collection),y=normalized(b,collection),keys=new Set([...Object.keys(x),...Object.keys(y)]);return [...keys].every(k=>JSON.stringify(x[k]??'')===JSON.stringify(y[k]??''));}
async function fetchJson(url,options={}){if(typeof AbortController==='undefined')return fetch(url,options);const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),20000);try{return await fetch(url,{...options,signal:controller.signal});}finally{clearTimeout(timer);}}
async function checkConflict(item,url,baseUrl,map){
 if(!item.baseSnapshot)return false;
 const snap=remapValue(item.baseSnapshot,map);
 if(snap.__kind==='schedule'){
  const r=await fetchJson(baseUrl+'/api/schedule/grid?mes='+encodeURIComponent(snap.data.slice(0,7)));
  if(!r.ok)throw Error('Não foi possível conferir a escala no servidor.');
  const g=await r.json(),row=g.rows.find(x=>Number(x.id)===Number(snap.employee_id)),idx=g.dias.indexOf(snap.data),cell=row&&idx>=0?row.cells[idx]:null;
  const current={status:cell?.status||'',observacao:cell?.observacao||''};
  return current.status!==(snap.status||'')||current.observacao!==(snap.observacao||'');
 }
 const m=url.match(/^\/(posts|employees|vacations|holidays|occurrences|shift-swaps)\/(-?\d+)(?:$|\?)/);
 if(!m||!['PUT','DELETE'].includes(item.method))return false;
 const r=await fetchJson(baseUrl+'/api/'+m[1]);if(!r.ok)throw Error('Não foi possível conferir o cadastro antes de sincronizar.');
 const rows=await r.json(),current=rows.find(x=>String(x.id)===String(m[2]));
 if(!current)return item.method==='DELETE'?false:true;
 return !sameFields(current,snap,m[1]);
}
async function syncNow(){
 const all=(await dbAll('queue')).sort((a,b)=>a.qid-b.qid);
 if(!all.length){await status();return;}
 const baseUrl=base();
 if(!baseUrl){msg('Endereço do computador indisponível. Configure o IP para sincronizar.');await status();return;}
 if(!navigator.onLine){msg('Sem conexão. As alterações continuam salvas neste celular.');await status();return;}
 try{const health=await fetchJson(baseUrl+'/api/health');if(!health.ok)throw Error('servidor indisponível');}
 catch(e){msg('Computador indisponível. Os dados locais foram preservados.');await status();return;}
 let map=await dbGet('idmap','map')||JSON.parse(localStorage.getItem('escala-id-map')||'{}');
 for(const item of all){
  if(item.state==='conflict'){msg('Sincronização pausada: há conflito que precisa ser conferido. Os dados locais foram preservados.');await status();return;}
  try{
   let url=item.url.replace(/\/(\-?\d+)(?=\/|\?|$)/g,(m,n)=>'/'+(map[String(n)]||n));
   const body=remapValue(item.body||{},map);
   if(!item.force&&await checkConflict(item,url,baseUrl,map)){
    await updateQueue({...item,state:'conflict',conflictAt:new Date().toISOString(),conflict:'O registro foi alterado no computador desde a última sincronização.'});
    msg('Conflito detectado. A alteração local foi preservada e não foi enviada.');await status();return;
   }
   const r=await fetchJson(baseUrl+'/api'+url,{method:item.method,headers:{'Content-Type':'application/json'},body:item.method==='DELETE'?undefined:JSON.stringify(body)});
   if(!r.ok){
    if(item.method==='DELETE'&&r.status===404){await dbDelete('queue',item.qid);continue;}
    const detail=await r.json().catch(()=>({}));
    if(r.status===409||r.status===412){await updateQueue({...item,state:'conflict',conflict:detail.detail||'Conflito informado pelo servidor.'});msg('Conflito detectado. Os dados locais foram preservados.');await status();return;}
    throw Error(detail.detail||('Falha HTTP '+r.status));
   }
   const result=await r.json().catch(()=>({}));
   if(item.tempId&&result.id){map[String(item.tempId)]=result.id;await dbPut('idmap','map',map);localStorage.setItem('escala-id-map',JSON.stringify(map));}
   await dbDelete('queue',item.qid);
  }catch(e){msg('Sincronização pausada: '+(e.name==='AbortError'?'tempo de resposta do computador esgotado':e.message)+'. As operações restantes continuam salvas.');await status();return;}
 }
 const remaining=await dbAll('queue');
 localStorage.setItem('escala-last-sync',new Date().toISOString());
 await status();
 if(remaining.some(x=>x.state==='conflict')){msg('Sincronização parcial. Há conflitos; nenhuma alteração local foi apagada.');return;}
 window.__offlineRefreshPending=true;
 msg('Sincronização concluída. Os dados foram enviados ao computador; mantive esta tela aberta para não interromper seu uso. Abra novamente a aba ou toque em Atualizar para recarregar os dados.');
}
let syncPromise=null;
window.syncOffline=function(){if(syncPromise)return syncPromise;window.__offlineSyncRunning=true;syncPromise=syncNow().finally(()=>{window.__offlineSyncRunning=false;syncPromise=null;});return syncPromise;};
window.addEventListener('online',()=>setTimeout(()=>window.syncOffline().catch(()=>{}),1200));
window.addEventListener('offline',status);
setInterval(()=>{if(navigator.onLine)window.syncOffline().catch(()=>{});else status();},30000);
document.addEventListener('DOMContentLoaded',status);
window.resolveOfflineConflicts=async function(){
 const conflicts=(await dbAll('queue')).filter(x=>x.state==='conflict');
 if(!conflicts.length){alert('Não há conflitos pendentes.');return;}
 const choice=prompt('Há '+conflicts.length+' conflito(s).\nDigite ENVIAR para substituir os dados do computador pelos dados locais, ou DESCARTAR para cancelar as alterações locais.\nNenhuma opção será aplicada sem sua confirmação.');
 if(choice===null)return;
 if(choice.trim().toUpperCase()==='ENVIAR'){
  for(const item of conflicts)await updateQueue({...item,state:'pending',force:true});
  await window.syncOffline();
 }else if(choice.trim().toUpperCase()==='DESCARTAR'){
  for(const item of conflicts)await dbDelete('queue',item.qid);
  await status();try{await render();}catch(e){}
  msg('Conflitos descartados. Dados atualizados a partir do computador.');
 }else alert('Digite exatamente ENVIAR ou DESCARTAR.');
};
setTimeout(()=>{const badge=$('#offlinebadge');if(badge){badge.style.cursor='pointer';badge.title='Toque para resolver conflitos pendentes';badge.addEventListener('click',()=>window.resolveOfflineConflicts().catch(e=>alert(e.message)));}},500);
setTimeout(status,300);
})();