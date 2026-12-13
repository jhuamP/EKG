'use strict';
const $=id=>document.getElementById(id), LEADS=['I','II','III','aVR','aVL','aVF','V1','V2','V3','V4','V5','V6','II ritmo'];
const fields={P_s:'Duración P · s',P_mV:'Amplitud P · mV',PR_ms:'Intervalo PR · ms',QRS_ms:'Complejo QRS · ms',ST_mm:'Desnivel ST · mm',T_mm:'Altura T · mm',QT_ms:'Intervalo QT · ms',QTc_ms:'QTc Bazett · ms',QTcF_ms:'QTc Fridericia · ms',RR_ms:'RR · ms',FC:'Frecuencia · lpm'};
const marks=['P_inicio','P_pico','P_fin','QRS_inicio','R','QRS_fin','T_inicio','T_pico','T_fin','base_P','base_ST','base_T','ST','R_siguiente','P_segundo','T_segundo'];
let files=[],study=null,img=null,draft={},whole=false,regionMode=false,corner=null,view=null,ruler=null;
for(const [key,label] of Object.entries(fields))option($('dimension'),key,label);
$('dimension').value='QRS_ms';$('dimension').onchange=draw;
const fmt=(v,n=3)=>v==null?'—':Number(v).toLocaleString('es-PE',{maximumFractionDigits:n});
async function api(path,body){
if(body?.id && study?.id===body.id)body.revision=study.revision??null;
const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const j=await r.json();if(!r.ok)throw Error(j.error||'Error de solicitud');return j}
function msg(s){$('hint').textContent=s}function selected(){return study?.leads[$('lead').value]}function beat(){return selected()?.beats[Number($('cycle').value)]}
function setFiles(f){files=Array.from(f).filter(x=>/\.(jpg|jpeg|png)$/i.test(x.name));$('filetext').textContent=files.length?`${files.length} imagen(es) seleccionada(s)`:'Arrastra imágenes aquí';$('progress').textContent=files.length?'Listo para analizar':'Selecciona imágenes para empezar.'}
$('files').onchange=e=>setFiles(e.target.files);$('folder').onchange=e=>setFiles(e.target.files);$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('drag')};$('drop').ondragleave=()=>$('drop').classList.remove('drag');$('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('drag');setFiles(e.dataTransfer.files)};
function read(f){return new Promise((res,rej)=>{let r=new FileReader;r.onload=()=>res(r.result.split(',')[1]);r.onerror=rej;r.readAsDataURL(f)})}
async function list(){let a=await api('/api/list');$('studies').replaceChildren();for(const s of a){let b=document.createElement('button');b.className='study'+(study?.id===s.id?' selected':'');b.textContent=s.name;let sm=document.createElement('small');sm.textContent=`${s.id.slice(0,8)} · ${s.leads} regiones · ${s.beats} ciclos`;b.append(sm);b.onclick=()=>open(s.id);$('studies').append(b)}if(!a.length)$('studies').textContent='Sin estudios';return a}
async function open(id){try{study=await api('/api/study/'+id);await loadImage();refresh();await list()}catch(e){msg(e.message)}}
async function loadImage(){const im=new Image;await new Promise((resolve,reject)=>{im.onload=resolve;im.onerror=reject;im.src='/api/image/'+study.id+'?v='+Date.now()});img=im}
$('run').onclick=async()=>{if(!files.length)return;const options={speed:Number($('speed').value)||null,gain:Number($('gain').value)||null,st:Number($('st').value),x:Number($('sx').value)||null,y:Number($('sy').value)||null};$('run').disabled=true;$('bar').hidden=false;$('bar').max=files.length;$('bar').value=0;const errors=[];let last=null;for(let i=0;i<files.length;i++){const f=files[i];$('progress').textContent=`${i+1}/${files.length} · ${f.name}`;try{last=await api('/api/analyze',{name:f.name,data:await read(f),options})}catch(e){errors.push(`${f.name}: ${e.message}`)}$('bar').value=i+1}if(last){study=last;await loadImage();refresh()}await list();$('errors').hidden=!errors.length;$('errors').textContent=errors.join('\n');$('progress').textContent=`Finalizado: ${files.length-errors.length} procesadas · ${errors.length} errores`;$('run').disabled=false};
function option(el,v,label){let o=document.createElement('option');o.value=v;o.textContent=label;el.append(o)}
for(const l of LEADS)option($('lead'),l,l);for(const m of marks)option($('mark'),m,m.replaceAll('_',' '));
async function showHistory(){
 const id=study?.id;
 $('versions').replaceChildren();
 if(!id){$('historyStatus').textContent='Selecciona un estudio.';return}
 try {
   const versions=await api('/api/history/'+id);
   if(study?.id!==id)return;
   $('historyStatus').textContent=versions.length?'Descarga las mediciones guardadas antes de una corrección.':'Este estudio tiene una sola versión.';
   for(const stamp of versions){
     const a=document.createElement('a');
     a.href='/api/history/'+id+'/'+stamp;
     a.className='btn secondary';
     a.textContent='Excel · '+new Date(Number(stamp.slice(0,-6))).toLocaleString('es-CO');
     $('versions').append(a);
   }
 } catch(e){if(study?.id===id)$('historyStatus').textContent=e.message}
}
$('history').ontoggle=()=>{if($('history').open)showHistory()};
function refresh(){if(!study)return;
if($('history').open)showHistory();
for(const [id,value] of Object.entries({speed:study.speed,gain:study.gain,st:study.st,sx:study.cal.x,sy:study.cal.y}))$('edit-'+id).value=value??'';
$('studytitle').textContent=study.name;$('layout').textContent=study.id.slice(0,8)+' · '+study.layout+' · '+(study.speed??'Velocidad desconocida')+' mm/s · '+(study.gain??'Ganancia desconocida')+' mm/mV · '+(study.ocr_note||'');$('mleads').textContent=LEADS.slice(0,12).filter(l=>study.leads[l]).length;$('mbeats').textContent=Object.values(study.leads).reduce((a,b)=>a+b.beats.filter(beat=>Object.keys(beat.marks||{}).length).length,0);$('mgrid').textContent=`${fmt(study.cal.x,2)} / ${fmt(study.cal.y,2)}`;$('mwarn').textContent=Object.values(study.leads).filter(v=>v.warnings.length).length;const old=$('lead').value;$('lead').replaceChildren();for(const l of LEADS)option($('lead'),l,l+(study.leads[l]?'':' · sin región'));$('lead').value=study.leads[old]?old:study.leads.II?'II':Object.keys(study.leads)[0]||'II';whole=false;selectBest();resetDraft()}
function selectBest(){$('cycle').value=String(selected()?.best_index??0)}
function resetDraft(){
ruler=null;
const best=selected()?.best_index;
Array.from($('cycle').options).forEach((o,i)=>o.textContent='Ciclo '+(i+1)+(i===best?(selected().beats[i]?.score!=null?' · mejor calidad':' · revisado'):''));
const highest=study?.highest_t;
$('highest').textContent=highest?'T positiva más alta medida: '+fmt(highest.value)+' mm en '+highest.lead+', ciclo '+(highest.index+1)+'.':'Sin altura T positiva verificable entre las derivaciones evaluadas.';
$('calsource').textContent=['x','y'].map(a=>a.toUpperCase()+' '+fmt(study.cal[a])+' px/mm · '+(study.cal.sources?.[a]||study.cal.source)).join(' | ')+' | Velocidad: '+(study.settings_source?.speed||'desconocida')+' | Ganancia: '+(study.settings_source?.gain||'desconocida');
draft=structuredClone(beat()?.marks||{});regionMode=false;corner=null;$('cancelregion').hidden=true;draw();table();const warnings=[...(selected()?.warnings||['No hay región; puedes delimitarla en imagen completa.']),...(beat()?.warnings||[])];$('alerts').textContent=warnings.join(' · ');$('alerts').hidden=!warnings.length;$('markstatus').textContent=beat()?.origin||'Sin medición automática; puedes marcar puntos manualmente.'}
$('lead').onchange=()=>{whole=false;selectBest();resetDraft()};$('cycle').onchange=resetDraft;$('zoom').oninput=draw;$('overlay').onchange=draw;$('full').onclick=()=>{whole=!whole;draw()};
function line(ctx,x,y,X,Y,color,width=1.5){ctx.beginPath();ctx.strokeStyle=color;ctx.lineWidth=width;ctx.moveTo(x,y);ctx.lineTo(X,Y);ctx.stroke()}
function draw(){if(!img||!study)return;let item=selected(),roi=item?.region.roi;let c=$('imagecanvas'),ctx=c.getContext('2d');let r=whole||regionMode||ruler||!roi?[0,0,img.width,img.height]:roi;let w=r[2]-r[0],h=r[3]-r[1],scale=Math.min(3,Math.max(.15,($('canvaswrap').clientWidth-2)/w))*Number($('zoom').value);c.width=Math.round(w*scale);c.height=Math.round(h*scale);view={r,scale};ctx.drawImage(img,r[0],r[1],w,h,0,0,c.width,c.height);const X=x=>(x-r[0])*scale,Y=y=>(y-r[1])*scale;
if(whole||regionMode){for(const [k,v] of Object.entries(study.leads)){const q=v.region.roi;ctx.strokeStyle=k===$('lead').value?'#e58b11':'#008b8b';ctx.lineWidth=1.5;ctx.strokeRect(X(q[0]),Y(q[1]),(q[2]-q[0])*scale,(q[3]-q[1])*scale);ctx.fillStyle='#00596b';ctx.font='bold 12px Segoe UI';ctx.fillText(k,X(q[0])+4,Y(q[1])+13)}}
if($('overlay').checked&&item?.trace){let t=item.trace;for(let i=0;i<t.y.length;i++){if(t.y[i]==null)continue;if(i&&t.y[i-1]!=null)line(ctx,X(t.x0+i-1),Y(t.y[i-1]),X(t.x0+i),Y(t.y[i]),'#008c69',1.7);if(t.low[i]!=null&&t.high[i]-t.low[i]>3)line(ctx,X(t.x0+i),Y(t.low[i]),X(t.x0+i),Y(t.high[i]),'#008c6988',1)}for(const [k,p] of Object.entries(draft)){if(!p)continue;let x=X(p[0]),y=Y(p[1]);ctx.beginPath();ctx.fillStyle='#1456b8';ctx.arc(x,y,4,0,Math.PI*2);ctx.fill();ctx.font='11px Segoe UI';ctx.fillStyle='#0c4289';ctx.fillText(k,x+4,y-5)}const metric=$('dimension').value, ev=beat()?.evidence||{};for(const key of (ev[metric]?.sources||[metric])){const e=ev[key];if(!e?.points)continue;let a=draft[e.points[0]],b=draft[e.points[1]];if(!a||!b)continue;let x=X(a[0]),y=Y(a[1]),xx=X(b[0]),yy=Y(b[1]);if(e.axis==='x'){let off=Math.max(8,Math.min(y,yy)-12);line(ctx,x,off,xx,off,'#d97706');line(ctx,x,y,x,off,'#d9770677');line(ctx,xx,yy,xx,off,'#d9770677')}else{line(ctx,x,y,xx,y,'#d9770677');line(ctx,xx,y,xx,yy,'#d97706')}
for(const [px,py] of [[x,y],[xx,yy]]){ctx.beginPath();ctx.strokeStyle='#d97706';ctx.arc(px,py,5,0,Math.PI*2);ctx.stroke()}
if(JSON.stringify(draft)===JSON.stringify(beat()?.marks)){const label=fields[key]+'  '+fmt(e.pixels)+' px · '+fmt(e.mm)+' mm · '+fmt(beat()?.values?.[key]);ctx.font='bold 12px Segoe UI';const width=ctx.measureText(label).width+8;const lx=Math.max(2,Math.min(c.width-width-2,x)),ly=Math.max(16,Math.min(c.height-3,Math.min(y,yy)-16));ctx.fillStyle='#fff9ec';ctx.fillRect(lx,ly-14,width,18);ctx.fillStyle='#713d09';ctx.fillText(label,lx+4,ly)}
}}
if(whole||ruler){for(const [axis,rule] of Object.entries(study.cal.rulers||{})){const [a,b]=rule.points;line(ctx,X(a[0]),Y(a[1]),X(b[0]),Y(b[1]),'#8d3f9c',2);ctx.fillStyle='#8d3f9c';for(const p of [a,b])ctx.fillRect(X(p[0])-2,Y(p[1])-2,5,5);ctx.fillText(rule.mm+' mm '+axis.toUpperCase(),X(a[0])+4,Y(a[1])-5)}}
const key=$('dimension').value,ev=beat()?.evidence?.[key];
$('activeevidence').textContent=JSON.stringify(draft)!==JSON.stringify(beat()?.marks||{})?'Puntos editados. Guarde la corrección para recalcular la cota.':fields[key]+' · '+fmt(beat()?.values?.[key])+' · '+describe(key,ev,selected()?.beats||[]);
if(corner){ctx.fillStyle='#ef8600';ctx.fillRect(X(corner[0])-3,Y(corner[1])-3,6,6)}$('regionlabel').textContent=whole||regionMode?'IMAGEN ORIGINAL COMPLETA':`RECORTE · ${$('lead').value}`;plot()}
function plot(){const c=$('plot'),ctx=c.getContext('2d'),t=selected()?.trace;c.width=Math.max(400,$('canvaswrap').clientWidth-2);c.height=240;ctx.fillStyle='#fff8f8';ctx.fillRect(0,0,c.width,c.height);if(!t||!t.y.some(v=>v!==null))return;const arr=t.y.filter(v=>v!==null),min=Math.min(...arr)-5,max=Math.max(...arr)+5,s=Math.min((c.width-50)/Math.max(1,t.y.length-1),200/(max-min)),x0=35,y0=15;let X=i=>x0+i*s,Y=v=>y0+(v-min)*s;const gx=study.cal.x,gy=study.cal.y;if(gx&&gy){for(let i=0;i*gx*s<c.width-x0;i++)line(ctx,x0+i*gx*s,0,x0+i*gx*s,c.height,i%5?'#f0d5d8':'#d78c95',.7);for(let i=0;i*gy*s<c.height;i++)line(ctx,0,y0+i*gy*s,c.width,y0+i*gy*s,i%5?'#f0d5d8':'#d78c95',.7)}for(let i=1;i<t.y.length;i++)if(t.y[i]!=null&&t.y[i-1]!=null)line(ctx,X(i-1),Y(t.y[i-1]),X(i),Y(t.y[i]),'#123f59',1.5);for(const [k,p] of Object.entries(draft)){if(!p)continue;ctx.fillStyle='#1456b8';ctx.beginPath();ctx.arc(X(p[0]-t.x0),Y(p[1]),3,0,Math.PI*2);ctx.fill()}ctx.fillStyle='#53677a';ctx.font='11px Segoe UI';ctx.fillText(gx&&study.speed?'1 mm horizontal = '+fmt(1000/study.speed,1)+' ms':['Sin escala X','Sin velocidad'].filter((_,i)=>i===0?!gx:!study.speed).join(' · '),10,c.height-8);if(gy&&study.gain)ctx.fillText('1 mm vertical = '+fmt(1/study.gain,3)+' mV',c.width-180,c.height-8)}
function table(){let bs=selected()?.beats||[],tb=$('table');tb.replaceChildren();
const active=beat()?.values||{};
const measured=Object.keys(fields).filter(k=>active[k]!=null).length;
$('coverage').textContent=$('lead').value+' · Ciclo '+(Number($('cycle').value)+1)+' · '+measured+' de '+Object.keys(fields).length+' parámetros medidos';
for(const [k,label] of Object.entries(fields)){let tr=document.createElement('tr'),v=[0,1,2].map(i=>bs[i]?.values?.[k]??null),valid=v.filter(x=>x!==null),avg=valid.length?valid.reduce((a,b)=>a+b,0)/valid.length:null,e=beat()?.evidence?.[k];for(const t of [label,...v.map(x=>fmt(x)),fmt(avg),describe(k,e,bs)]){let td=document.createElement('td');td.textContent=t;tr.append(td)}tb.append(tr)}}
function describe(k,e,bs){
if(!selected())return 'Derivación sin región identificada';
if(!bs.length)return [...selected().warnings,...(selected().missing_calibration||[]).map(x=>'Falta '+x)].join(' · ')||'Sin complejo identificable';
if(!beat()||beat().origin==='sin medición')return 'Sin ciclo en esta posición';
if(!e)return 'Versión anterior sin evidencia detallada; reanalice el estudio';
if(e.sources){
const deps=e.sources.map(src=>{const d=beat()?.evidence?.[src];return d?.coords?src+' '+d.coords.map(p=>'('+p.map(n=>fmt(n,1)).join(', ')+')').join(' → ')+' · '+fmt(d.pixels)+' px · '+fmt(d.mm)+' mm':''});
return [...deps,e.formula,e.reason].filter(Boolean).join(' · ');
}
const details=e.points&&e.coords?e.points.map((p,i)=>p+' ('+e.coords[i].map(n=>fmt(n,1)).join(', ')+')').join(' → '):'';
return [details,e.pixels!=null?fmt(e.pixels)+' px':'',e.mm!=null?fmt(e.mm)+' mm':'',e.formula,e.reason||''].filter(Boolean).join(' · ');
}
$('ruler').onclick=()=>{if(!study)return;ruler={axis:$('ruleraxis').value,mm:Number($('rulermm').value)};regionMode=false;whole=true;corner=null;$('cancelregion').hidden=false;msg('Seleccione el primer cruce de cuadrícula sobre el eje '+ruler.axis.toUpperCase()+'.');draw()};
$('imagecanvas').onclick=async e=>{if(!study||!view)return;let q=e.currentTarget.getBoundingClientRect(),p=[Math.round((e.clientX-q.left)/view.scale+view.r[0]),Math.round((e.clientY-q.top)/view.scale+view.r[1])];if(ruler){
if(!corner){corner=p;msg('Seleccione el segundo cruce a '+ruler.mm+' mm del primero.');draw();return}
const rule=ruler;const points=[corner,p];ruler=null;corner=null;
try{study=await api('/api/recalibrate',{id:study.id,ruler:{[rule.axis]:{mm:rule.mm,points}}});refresh();msg('Escala '+rule.axis.toUpperCase()+' guardada. Mediciones recalculadas.')}catch(err){resetDraft();msg(err.message)}return}
if(regionMode){if(!corner){corner=p;msg('Ahora selecciona la esquina opuesta.');draw();return}let roi=[Math.min(p[0],corner[0]),Math.min(p[1],corner[1]),Math.max(p[0],corner[0]),Math.max(p[1],corner[1])];try{study=await api('/api/region',{id:study.id,lead:$('lead').value,roi});refresh();await list();msg('Región recalculada; versión anterior conservada.')}catch(e){msg(e.message);corner=null;draw()}return}if(!selected()){msg('Primero delimita una región.');return}draft[$('mark').value]=p;$('markstatus').textContent='Cambios pendientes · '+$('mark').value+' = '+p.join(', ')+' px';draw()};
$('region').onclick=()=>{if(!study)return;ruler=null;regionMode=true;whole=true;corner=null;$('cancelregion').hidden=false;msg('Selecciona dos esquinas de la derivación completa.');draw()};$('cancelregion').onclick=()=>{ruler=null;regionMode=false;corner=null;whole=false;$('cancelregion').hidden=true;draw();msg('Redefinición cancelada.')};$('remove').onclick=()=>{delete draft[$('mark').value];$('markstatus').textContent='Punto retirado · cambios pendientes';draw()};$('save').onclick=async()=>{if(!study||!selected())return;const savedIndex=Number($('cycle').value);try{study=await api('/api/revise',{id:study.id,lead:$('lead').value,index:Number($('cycle').value),marks:draft});refresh();$('cycle').value=String(savedIndex);resetDraft();await list();msg('Corrección guardada y mediciones recalculadas.')}catch(e){msg(e.message)}};
$('recal').onclick=async()=>{if(!study)return;if(!confirm('Se recalculará el estudio usando los ajustes de este estudio. Se conservarán los puntos corregidos y se archivará la versión anterior.'))return;try{study=await api('/api/recalibrate',{id:study.id,options:{speed:Number($('edit-speed').value)||null,gain:Number($('edit-gain').value)||null,st:Number($('edit-st').value),x:Number($('edit-sx').value)||null,y:Number($('edit-sy').value)||null}});refresh();msg('Reanálisis guardado. La versión anterior permanece archivada.')}catch(e){msg(e.message)}};
window.addEventListener('resize',draw);list().then(a=>{if(a.length)open(a[0].id)}).catch(e=>msg(e.message));
