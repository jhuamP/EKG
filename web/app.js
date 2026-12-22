'use strict';
const $=id=>document.getElementById(id), LEADS=['I','II','III','aVR','aVL','aVF','V1','V2','V3','V4','V5','V6','II ritmo'];
const fields={P_s:'Duración P · s',P_mV:'Amplitud P · mV',PR_ms:'Intervalo PR · ms',QRS_ms:'Complejo QRS · ms',ST_mm:'Desnivel ST · mm',ST_x_mm:'J → muestra ST · mm',T_ms:'Duración T · ms',T_mV:'Amplitud T · mV',T_mm:'Altura T · mm',QT_ms:'Intervalo QT · ms',QTcF_ms:'QTc Fridericia · ms',QTc_ms:'Bazett adicional · ms',RR_ms:'RR · ms',FC:'Frecuencia · lpm'};
const marks=['P_inicio','P_pico','P_fin','QRS_inicio','Q','R','S','V','QRS_fin','Punto_J','T_inicio','T_pico','T_fin','base_P','base_ST','base_T','ST','R_siguiente','P_segundo','T_segundo'];
const names={V:'Referencia V',R_siguiente:'V siguiente',ST:'ST punto',Punto_J:'J',QRS_fin:'QRS fin / J'};
const titlePoint=k=>names[k]||k.replaceAll('_',' ');
const groups=['P','PR','QRS','ST','T','QT','RR'];
const group=k=>k==='FC'||k==='V'||k==='R_siguiente'?'RR':k==='Punto_J'?'ST':groups.find(g=>k.replace('base_','').startsWith(g)&&!(g==='P'&&k.startsWith('PR')))||'QRS';
function enabled(k){
  if(!$('solo').checked)return $('group'+group(k)).checked;
  const field=$('dimension').value,ev=beat()?.evidence||{};
  const parts=ev[field]?.sources||[field];
  return k===field||parts.some(item=>ev[item]?.points?.includes(k));
}
for(const g of groups){
  const label=document.createElement('label'),input=document.createElement('input');
  input.type='checkbox';input.id='group'+g;input.checked=true;input.onchange=draw;
  label.append(input,g);$('groups').append(label);
}
for(const id of ['iso','points','cotas','zones','boxes','solo'])$(id).onchange=draw;
let originalImage=null,request=0;
async function chooseLayer(){
  const token=++request,mode=$('layer').value;
  if(!study)return;
  if(mode==='image'){img=originalImage;draw();return}
  const im=new Image();
  im.src='/api/'+mode+'/'+study.id+'?v='+study.revision;
  try{await im.decode();if(token===request){img=im;draw()}}
  catch{if(token===request){$('layer').value='image';img=originalImage;draw();msg('No se pudo cargar esta capa.')}}
}
$('layer').onchange=chooseLayer;
function inspectPoints(){
  $('pointinfo').replaceChildren();
  for(const [key,p] of Object.entries(beat()?.marks||{})){
    const item=document.createElement('div'),ev=beat()?.points?.[key],old=beat()?.automatic?.marks?.[key];
    item.textContent=[titlePoint(key),p.join(', ')+' px',ev?.method,ev?.quality,
      ev?.ink_y?'Tinta Y '+ev.ink_y.join('–')+' px':'',ev?.resolution_ms?fmt(ev.resolution_ms,2)+' ms/px':'',
      old?'Inicial ('+old.join(', ')+')':''].filter(Boolean).join(' · ');
    $('pointinfo').append(item);
  }
  const original=beat()?.automatic||beat();
  const check=original?.t_review;
  const panel=$('modelData');
  panel.replaceChildren();
  const add=msg=>{const el=document.createElement('p');el.textContent=msg;panel.append(el)};
  $('modelAudit').hidden=!original?.algorithm;
  if(original?.algorithm){
    add((beat()?.automatic?'Antes de la corrección · ':'')+(original.algorithm==='hybrid'?'Híbrido experimental':'Contorno local')+' · Puntuación heurística para elegir ciclo. Las diferencias se expresan en píxeles de la imagen original.');
    for(const [name,items] of Object.entries(original.comparison||{})){
      const labels={seg:'U-Net de Joung · entrenamiento local',dwt:'NeuroKit DWT',cwt:'NeuroKit CWT'};
      add((labels[name]||name)+' · '+Object.entries(items).map(([k,v])=>titlePoint(k)+' x='+v.x+(v.delta_px==null?'':' (Δ '+v.delta_px+')')).join(' · '));
    }
    for(const [key,reason] of Object.entries(original.model_notes||{}))add(key.toUpperCase()+' sin propuesta · '+reason);
    if(original.algorithm==='hybrid'&&!Object.keys(original.comparison||{}).length)add('Sin propuesta externa emparejada en este ciclo.');
  }
  const diffs=check?.difference_px||{};
  $('treview').hidden=!check;
  $('treview').textContent=check?[beat()?.automatic?'T automática original':'Onda T', check.status,
    ...Object.entries(check.terminal_x||{}).map(([k,v])=>k+' x='+v+' px'),
    check.disagreement?.length?'Discrepancia con '+check.disagreement.join(', '):'',
    ...Object.entries(diffs).map(([k,v])=>titlePoint(k)+' Δ '+v+' px'),
    check.review?'Verifica los límites en el original':''].filter(Boolean).join(' · '):'';
  $('treview').classList.toggle('check',Boolean(check?.review));
  const recovered=selected()?.trace?.recovered_columns?.length||0;
  $('quality').textContent=study.engine>=2?[
    study.engine>=5?'Motor 5 · '+recovered+' columnas con tinta vertical recuperada en esta derivación':'Análisis guardado anterior. En Ajustes de este estudio, pulsa Aplicar y recalcular para usar el motor 5.',
    ...(study.quality?.warnings||[]),
    ...(study.engine>=3?[study.quality.extractor,'Grosor estimado '+fmt(study.quality.stroke_px)+' px','Retícula '+study.quality.grid_colour,'Ruido P90 '+fmt(study.quality.noise_p90),'Contraste '+fmt(study.quality.contrast_sd),'Variación de luz '+fmt(study.quality.lighting_delta)]:[]),
    ...['x','y'].map(a=>a.toUpperCase()+' · 1 y 5 mm en cuadrícula = '+[1,5].map(n=>fmt(study.cal.grid_px?.[a]?.[n+'mm'],2)).join(' / ')+' px'),
    'QTc principal de Fridericia · ST provisional'].join('   |   '):'Versión anterior. En Ajustes de este estudio, pulsa Aplicar y recalcular para actualizarla y conservar el historial.';
}
let files=[],study=null,img=null,draft={},whole=false,regionMode=false,corner=null,view=null,ruler=null;
for(const [key,label] of Object.entries(fields))option($('dimension'),key,label);
$('dimension').value='QRS_ms';$('dimension').onchange=()=>{const k=$('dimension').value;$('group'+group(k)).checked=true;$('cotas').checked=true;draw();table()};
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
async function loadImage(){const im=new Image;await new Promise((resolve,reject)=>{im.onload=resolve;im.onerror=reject;im.src='/api/image/'+study.id+'?v='+Date.now()});request++;originalImage=img=im;$('layer').value='image'}
$('run').onclick=async()=>{if(!files.length)return;const options={speed:Number($('speed').value)||null,gain:Number($('gain').value)||null,st:Number($('st').value),x:Number($('sx').value)||null,y:Number($('sy').value)||null};$('run').disabled=true;$('bar').hidden=false;$('bar').max=files.length;$('bar').value=0;const errors=[];let last=null;for(let i=0;i<files.length;i++){const f=files[i];$('progress').textContent=`${i+1}/${files.length} · ${f.name}`;try{last=await api('/api/analyze',{name:f.name,data:await read(f),options})}catch(e){errors.push(`${f.name}: ${e.message}`)}$('bar').value=i+1}if(last){study=last;await loadImage();refresh()}await list();$('errors').hidden=!errors.length;$('errors').textContent=errors.join('\n');$('progress').textContent=`Finalizado: ${files.length-errors.length} procesadas · ${errors.length} errores`;$('run').disabled=false};
function option(el,v,label){let o=document.createElement('option');o.value=v;o.textContent=label;el.append(o)}
for(const l of LEADS)option($('lead'),l,l);for(const m of marks)option($('mark'),m,titlePoint(m));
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
function refresh(){if(!study)return;if($('layer').value!=='image')chooseLayer();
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
inspectPoints();draft=structuredClone(beat()?.marks||{});regionMode=false;corner=null;$('cancelregion').hidden=true;draw();table();const warnings=[...(selected()?.warnings||['No hay región; puedes delimitarla en imagen completa.']),...(beat()?.warnings||[])];$('alerts').textContent=warnings.join(' · ');$('alerts').hidden=!warnings.length;$('markstatus').textContent=beat()?.origin||'Sin medición automática; puedes marcar puntos manualmente.'}
$('lead').onchange=()=>{whole=false;selectBest();resetDraft()};$('cycle').onchange=resetDraft;$('zoom').oninput=draw;$('overlay').onchange=draw;$('full').onclick=()=>{whole=!whole;draw()};
function line(ctx,x,y,X,Y,color,width=1.5){ctx.beginPath();ctx.strokeStyle=color;ctx.lineWidth=width;ctx.moveTo(x,y);ctx.lineTo(X,Y);ctx.stroke()}
function draw(){if(!img||!study)return;let item=selected(),roi=item?.region.roi;let c=$('imagecanvas'),ctx=c.getContext('2d');let r=whole||regionMode||ruler||!roi?[0,0,img.width,img.height]:roi;let w=r[2]-r[0],h=r[3]-r[1],scale=Math.min(3,Math.max(.15,($('canvaswrap').clientWidth-2)/w))*Number($('zoom').value);c.width=Math.round(w*scale);c.height=Math.round(h*scale);view={r,scale};ctx.drawImage(img,r[0],r[1],w,h,0,0,c.width,c.height);const X=x=>(x-r[0])*scale,Y=y=>(y-r[1])*scale;
if((whole&&$('boxes').checked)||regionMode){for(const [k,v] of Object.entries(study.leads)){const q=v.region.roi;ctx.strokeStyle=k===$('lead').value?'#e58b11':'#008b8b';ctx.lineWidth=1.5;ctx.strokeRect(X(q[0]),Y(q[1]),(q[2]-q[0])*scale,(q[3]-q[1])*scale);ctx.fillStyle='#00596b';ctx.font='bold 12px Segoe UI';ctx.fillText(k,X(q[0])+4,Y(q[1])+13)}}
if(item?.trace){
 const t=item.trace,blocked=new Set(t.unsafe||[]);
 if($('zones').checked&&!regionMode&&!ruler){
   for(const [name,color] of [['P','#2194d128'],['QRS','#eb8b252e'],['T','#00957829']]){
     const a=name+'_inicio',b=name+'_fin';
     if(!draft[a]||!draft[b]||!(enabled(a)||enabled(b)))continue;
     ctx.fillStyle=color;ctx.fillRect(X(draft[a][0]),Y(roi[1]),(draft[b][0]-draft[a][0])*scale,(roi[3]-roi[1])*scale);
   }
 }
 if($('overlay').checked)for(let i=0;i<t.y.length;i++){
   if(t.y[i]==null||blocked.has(i))continue;
   if(i&&t.y[i-1]!=null&&!blocked.has(i-1))line(ctx,X(t.x0+i-1),Y(t.y[i-1]),X(t.x0+i),Y(t.y[i]),'#008c69',1.7);
   if(t.low[i]!=null&&t.high[i]-t.low[i]>3)line(ctx,X(t.x0+i),Y(t.low[i]),X(t.x0+i),Y(t.high[i]),'#008c6988',1)
 }
 const used=[];
 const textAt=(label,x,y,color,bg)=>{
   const w=ctx.measureText(label).width+8;
   if(w>c.width)return;
   const l=Math.min(c.width-w,Math.max(0,x));
   for(const off of [-18,20,-38,40,-58,60,-78,80]){
     const top=y+off-10;
     if(top<0||top+16>c.height||used.some(([a,b,d])=>a<l+w&&a+d>l&&Math.abs(b-top)<17))continue;
     used.push([l,top,w]);ctx.fillStyle=bg;ctx.fillRect(l,top,w,16);
     ctx.fillStyle=color;ctx.fillText(label,l+4,top+12);return;
   }
 };
 const metric=$('dimension').value,ev=beat()?.evidence||{};
 const sources=ev[metric]?.sources||[metric];
 if($('iso').checked){
   ctx.setLineDash([4,4]);
   for(const [k,b] of Object.entries(draft)){
     if(!k.startsWith('base_')||!enabled(k))continue;
     const other=draft[k==='base_ST'?'ST':k.slice(5)+'_pico'];
     if(other)line(ctx,X(b[0]),Y(b[1]),X(other[0]),Y(b[1]),'#7c409d',2);
   }
   ctx.setLineDash([]);
 }
 if($('points').checked)for(const [k,p] of Object.entries(draft)){
   if(!p||!enabled(k)||k==='Punto_J'&&enabled('QRS'))continue;
   let x=X(p[0]),y=Y(p[1]);ctx.beginPath();ctx.fillStyle='#1456b8';ctx.arc(x,y,4,0,Math.PI*2);ctx.fill();
   ctx.font='11px Segoe UI';textAt(titlePoint(k),x+3,y,'#0c4289','#ffffffdb');
 }
 if($('cotas').checked&&enabled(metric))for(const key of sources){const e=ev[key];if(!e?.points)continue;let a=draft[e.points[0]],b=draft[e.points[1]];if(!a||!b)continue;let x=X(a[0]),y=Y(a[1]),xx=X(b[0]),yy=Y(b[1]);if(e.axis==='x'){let off=Math.max(8,Math.min(y,yy)-12);line(ctx,x,off,xx,off,'#d97706');line(ctx,x,y,x,off,'#d9770677');line(ctx,xx,yy,xx,off,'#d9770677')}else{line(ctx,x,y,xx,y,'#d9770677');line(ctx,xx,y,xx,yy,'#d97706')}
for(const [px,py] of [[x,y],[xx,yy]]){ctx.beginPath();ctx.strokeStyle='#d97706';ctx.arc(px,py,5,0,Math.PI*2);ctx.stroke()}
if(JSON.stringify(draft)===JSON.stringify(beat()?.marks)){const label=fields[key]+'  '+fmt(e.pixels)+' px · '+fmt(e.mm)+' mm · '+fmt(beat()?.values?.[key]);ctx.font='bold 12px Segoe UI';textAt(label,x,Math.min(y,yy),'#713d09','#fff9ec')}
}}
if(whole||ruler){for(const [axis,rule] of Object.entries(study.cal.rulers||{})){const [a,b]=rule.points;line(ctx,X(a[0]),Y(a[1]),X(b[0]),Y(b[1]),'#8d3f9c',2);ctx.fillStyle='#8d3f9c';for(const p of [a,b])ctx.fillRect(X(p[0])-2,Y(p[1])-2,5,5);ctx.fillText(rule.mm+' mm '+axis.toUpperCase(),X(a[0])+4,Y(a[1])-5)}}
const key=$('dimension').value,ev=beat()?.evidence?.[key];
$('activeevidence').textContent=JSON.stringify(draft)!==JSON.stringify(beat()?.marks||{})?'Puntos editados. Guarde la corrección para recalcular la cota.':fields[key]+' · '+fmt(beat()?.values?.[key])+' · '+describe(key,ev,selected()?.beats||[]);
if(corner){ctx.fillStyle='#ef8600';ctx.fillRect(X(corner[0])-3,Y(corner[1])-3,6,6)}$('regionlabel').textContent=whole||regionMode?$('layer').selectedOptions[0].textContent+' · completa':`RECORTE · ${$('lead').value}`;plot()}
function plot(){const c=$('plot'),ctx=c.getContext('2d'),t=selected()?.trace;c.width=Math.max(400,$('canvaswrap').clientWidth-2);c.height=240;ctx.fillStyle='#fff8f8';ctx.fillRect(0,0,c.width,c.height);if(!t||!t.y.some(v=>v!==null))return;const arr=t.y.filter(v=>v!==null),min=Math.min(...arr)-5,max=Math.max(...arr)+5,s=Math.min((c.width-50)/Math.max(1,t.y.length-1),200/(max-min)),x0=35,y0=15;let X=i=>x0+i*s,Y=v=>y0+(v-min)*s;const gx=study.cal.x,gy=study.cal.y;if(gx&&gy){for(let i=0;i*gx*s<c.width-x0;i++)line(ctx,x0+i*gx*s,0,x0+i*gx*s,c.height,i%5?'#f0d5d8':'#d78c95',.7);for(let i=0;i*gy*s<c.height;i++)line(ctx,0,y0+i*gy*s,c.width,y0+i*gy*s,i%5?'#f0d5d8':'#d78c95',.7)}for(let i=1;i<t.y.length;i++)if(t.y[i]!=null&&t.y[i-1]!=null&&!t.unsafe?.includes(i)&&!t.unsafe?.includes(i-1))line(ctx,X(i-1),Y(t.y[i-1]),X(i),Y(t.y[i]),'#123f59',1.5);if($('points').checked)for(const [k,p] of Object.entries(draft)){if(!p||!enabled(k))continue;ctx.fillStyle='#1456b8';ctx.beginPath();ctx.arc(X(p[0]-t.x0),Y(p[1]),3,0,Math.PI*2);ctx.fill()}ctx.fillStyle='#53677a';ctx.font='11px Segoe UI';ctx.fillText(gx&&study.units?.ms_per_mm?'1 mm horizontal = '+fmt(study.units?.ms_per_mm,1)+' ms':['Sin escala X','Sin velocidad'].filter((_,i)=>i===0?!gx:!study.speed).join(' · '),10,c.height-8);if(gy&&study.units?.mv_per_mm)ctx.fillText('1 mm vertical = '+fmt(study.units?.mv_per_mm,3)+' mV',c.width-180,c.height-8)}
function table(){let bs=selected()?.beats||[],tb=$('table');tb.replaceChildren();
const active=beat()?.values||{};
const measured=Object.keys(fields).filter(k=>active[k]!=null).length;
$('coverage').textContent=$('lead').value+' · Ciclo '+(Number($('cycle').value)+1)+' · '+measured+' de '+Object.keys(fields).length+' parámetros medidos';
for(const [k,label] of Object.entries(fields)){let tr=document.createElement('tr'),v=[0,1,2].map(i=>bs[i]?.values?.[k]??null),valid=v.filter(x=>x!==null),avg=valid.length?valid.reduce((a,b)=>a+b,0)/valid.length:null,e=beat()?.evidence?.[k];for(const t of [label,...v.map(x=>fmt(x)),fmt(avg),describe(k,e,bs)]){let td=document.createElement('td');td.textContent=t;tr.append(td)}tr.classList.toggle('active',k===$('dimension').value);tr.onclick=()=>{$('dimension').value=k;$('dimension').onchange()};tb.append(tr)}}
function describe(k,e,bs){
if(!selected())return 'Derivación sin región identificada';
if(!bs.length)return [...selected().warnings,...(selected().missing_calibration||[]).map(x=>'Falta '+x)].join(' · ')||'Sin complejo identificable';
if(!beat()||beat().origin==='sin medición')return 'Sin ciclo en esta posición';
if(!e)return 'Versión anterior sin evidencia detallada; reanalice el estudio';
if(e.sources){
const deps=e.sources.map(src=>{const d=beat()?.evidence?.[src];return d?.coords?src+' '+d.coords.map(p=>'('+p.map(n=>fmt(n,1)).join(', ')+')').join(' → ')+' · '+fmt(d.pixels)+' px · '+fmt(d.mm)+' mm':''});
return [...deps,e.formula,e.reason].filter(Boolean).join(' · ');
}
const details=e.points&&e.coords?e.points.map((p,i)=>titlePoint(p)+' ('+e.coords[i].map(n=>fmt(n,1)).join(', ')+')').join(' → '):'';
return [details,e.pixels!=null?fmt(e.pixels)+' px':'',e.mm!=null?fmt(e.mm)+' mm':'',e.formula,e.one_pixel?'1 px ≈ '+fmt(e.one_pixel,5)+' en la unidad mostrada':'',e.reason||''].filter(Boolean).join(' · ');
}
$('ruler').onclick=()=>{if(!study)return;$('layer').value='image';chooseLayer();ruler={axis:$('ruleraxis').value,mm:Number($('rulermm').value)};regionMode=false;whole=true;corner=null;$('cancelregion').hidden=false;msg('Seleccione el primer cruce de cuadrícula sobre el eje '+ruler.axis.toUpperCase()+'.');draw()};
const canvas=$('imagecanvas');
let drag=null,suppressClick=false;
function locationOnTrace(e){
  const q=canvas.getBoundingClientRect();
  return [Math.round((e.clientX-q.left)*canvas.width/q.width/view.scale+view.r[0]),
          Math.round((e.clientY-q.top)*canvas.height/q.height/view.scale+view.r[1])];
}
function snap(p){
  const t=selected()?.trace,j=p[0]-(t?.x0||0);
  if(t?.y[j]==null||t.unsafe?.includes(j))return null;
  const y=t.y[j];
  if(Math.abs(y-p[1])>Math.max(4,18/view.scale))return null;
  return [p[0],y];
}
let panning=null;
$('pan').onchange=()=>canvas.classList.toggle('hand',$('pan').checked);
canvas.onpointerdown=e=>{
  suppressClick=false;
  if($('pan').checked&&!regionMode&&!ruler&&e.button===0){
    const wrap=$('canvaswrap');
    panning=[e.clientX+wrap.scrollLeft,e.clientY+wrap.scrollTop];
    suppressClick=true;canvas.setPointerCapture(e.pointerId);return;
  }
  if(!study||!view||regionMode||ruler||!$('points').checked||e.button!==0)return;
  const [x,y]=locationOnTrace(e);
  const distance=p=>Math.hypot(p[0]-x,p[1]-y)*view.scale;
  const candidates=Object.keys(draft).filter(k=>enabled(k)&&distance(draft[k])<=10);
  candidates.sort((a,b)=>distance(draft[a])-distance(draft[b])||(a===$('mark').value?-1:1));
  if(!candidates.length)return;
  const key=candidates[0];$('mark').value=key;
  drag={key,previous:draft[key],start:[x,y],moved:false};canvas.setPointerCapture(e.pointerId);
};
canvas.onpointermove=e=>{
  if(panning){$('canvaswrap').scrollTo(panning[0]-e.clientX,panning[1]-e.clientY);return}
  if(!drag)return;
  const p=locationOnTrace(e);
  if(p[0]===drag.start[0]&&p[1]===drag.start[1]&&!drag.moved)return;
  drag.moved=true;
  const pos=snap(p);draft[drag.key]=pos||drag.previous;
  msg(pos?titlePoint(drag.key)+' · '+pos.join(', ')+' px · suelta para guardar':'Sin tinta cercana. Se mantiene el punto anterior.');
  draw();
};
canvas.onpointercancel=()=>{panning=null;if(drag){draft[drag.key]=drag.previous;drag=null;draw()}};
canvas.onpointerup=async e=>{
  if(panning){panning=null;return}
  if(!drag)return;
  const {key,previous,moved}=drag;drag=null;suppressClick=true;
  const pos=snap(locationOnTrace(e));
  if(!moved||!pos){draft[key]=previous;draw();return}
  draft[key]=pos;
  if(!await $('save').onclick()){draft[key]=previous;draw()}
};
canvas.onclick=async e=>{if(suppressClick||!study||!view)return;let p=locationOnTrace(e);if(ruler){
if(!corner){corner=p;msg('Seleccione el segundo cruce a '+ruler.mm+' mm del primero.');draw();return}
const rule=ruler;const points=[corner,p];ruler=null;corner=null;
try{study=await api('/api/recalibrate',{id:study.id,ruler:{[rule.axis]:{mm:rule.mm,points}}});refresh();msg('Escala '+rule.axis.toUpperCase()+' guardada. Mediciones recalculadas.')}catch(err){resetDraft();msg(err.message)}return}
if(regionMode){if(!corner){corner=p;msg('Ahora selecciona la esquina opuesta.');draw();return}let roi=[Math.min(p[0],corner[0]),Math.min(p[1],corner[1]),Math.max(p[0],corner[0]),Math.max(p[1],corner[1])];try{study=await api('/api/region',{id:study.id,lead:$('lead').value,roi});refresh();await list();msg('Región recalculada; versión anterior conservada.')}catch(e){msg(e.message);corner=null;draw()}return}if(!selected()){msg('Primero delimita una región.');return}p=snap(p);if(!p){msg('Seleccione tinta observada o corrija primero la región.');return}draft[$('mark').value]=p;$('markstatus').textContent='Cambios pendientes · '+$('mark').value+' = '+p.join(', ')+' px';draw()};
$('region').onclick=()=>{if(!study)return;ruler=null;regionMode=true;whole=true;corner=null;$('cancelregion').hidden=false;msg('Selecciona dos esquinas de la derivación completa.');draw()};$('cancelregion').onclick=()=>{ruler=null;regionMode=false;corner=null;whole=false;$('cancelregion').hidden=true;draw();msg('Redefinición cancelada.')};$('remove').onclick=()=>{delete draft[$('mark').value];$('markstatus').textContent='Punto retirado · cambios pendientes';draw()};$('save').onclick=async()=>{if(!study||!selected())return;const savedIndex=Number($('cycle').value);try{study=await api('/api/revise',{id:study.id,lead:$('lead').value,index:Number($('cycle').value),marks:draft});refresh();$('cycle').value=String(savedIndex);resetDraft();await list();msg('Corrección guardada y mediciones recalculadas.');return true}catch(e){msg(e.message);return false}};
$('recal').onclick=async()=>{if(!study)return;if(!confirm('Se recalculará el estudio usando los ajustes de este estudio. Se conservarán los puntos corregidos y se archivará la versión anterior.'))return;try{study=await api('/api/recalibrate',{id:study.id,options:{speed:Number($('edit-speed').value)||null,gain:Number($('edit-gain').value)||null,st:Number($('edit-st').value),x:Number($('edit-sx').value)||null,y:Number($('edit-sy').value)||null}});refresh();msg('Reanálisis guardado. La versión anterior permanece archivada.')}catch(e){msg(e.message)}};
window.addEventListener('resize',draw);
list().then(async a=>{
  if(!a.length)return;
  const params=new URLSearchParams(location.search);
  const target=a.find(s=>s.id===params.get('estudio'))||a[0];
  await open(target.id);
  if(!study||params.get('vista')!=='T')return;
  const name=Object.keys(study.leads).sort((a,b)=>Number(b==='II')-Number(a==='II')).find(k=>study.leads[k].beats.some(b=>b.values?.T_ms!=null));
  if(name){
    $('lead').value=name;
    const item=selected(),best=item.best_index;
    $('cycle').value=String(item.beats[best]?.values?.T_ms!=null?best:item.beats.findIndex(b=>b.values?.T_ms!=null));
    $('dimension').value='T_ms';
    for(const group of ['P','ST','RR'])$('group'+group).checked=false;
    resetDraft();
  }
  $('visor').scrollIntoView({block:'start'});
}).catch(e=>msg(e.message));
