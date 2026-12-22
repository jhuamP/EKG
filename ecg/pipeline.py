from .geometry import decode, grid, regions, LEADS, settings_ocr
from .trace import extract
from .measure import delineate,compute,st_position,audit_points,verify,units
from .prepare import prepare
import hashlib, json, os, math, uuid
from pathlib import Path

def analyze(data,name,options=None):
    options=options or {}; im=decode(data); cal=grid(im)
    rulers=options.get('rulers',{})
    if not isinstance(rulers,dict) or set(rulers)-{'x','y'}:raise ValueError('Eje de regla inválido')
    cal['rulers']={}
    for axis in ('x','y'):
        v=options.get(axis)
        if axis in rulers:
            rule=rulers[axis];pts=rule.get('points');mm=rule.get('mm')
            if mm not in (1,5,10) or not isinstance(pts,list) or len(pts)!=2:
                raise ValueError('Seleccione dos puntos separados por 1, 5 o 10 mm')
            for p in pts:
                if len(p)!=2 or not all(isinstance(z,(int,float)) and math.isfinite(z) for z in p) or not (0<=p[0]<im.shape[1] and 0<=p[1]<im.shape[0]):
                    raise ValueError('Punto de calibración fuera de la imagen')
            coord=0 if axis=='x' else 1
            displacement=abs(pts[1][coord]-pts[0][coord])
            if abs(pts[1][1-coord]-pts[0][1-coord])>max(2,displacement*.20):
                raise ValueError('Alinee la regla con el eje seleccionado')
            v=displacement/mm
            cal['rulers'][axis]=rule
        if v is not None:
            if not isinstance(v,(int,float)) or not math.isfinite(v) or not .5<=v<=200:raise ValueError('Escala inválida')
            cal[axis]=float(v);cal['sources'][axis]='Regla gráfica en original' if axis in rulers else 'Escala indicada por usuario'
    speed=options.get('speed');gain=options.get('gain'); st=int(options.get('st',60))
    prepared,quality=prepare(im,cal);rr,layout=regions(im,cal,speed,prepared=prepared,read_labels=options.get('ocr',True))
    quality['extractor']='Continuidad y centro de tinta'
    scientific=os.getenv('ECG_SCIENTIFIC_DIR')
    if not rr and scientific and os.getenv('ECG_AHUS')=='1':
        try:
            from .scientific import ahus_model,signal_map,constrain
            import torch
            torch.set_num_threads(3)
            trial={'mask':prepared['mask'].copy()}
            constrain(trial,signal_map(im,ahus_model(scientific)))
            alternative,note=regions(im,cal,speed,prepared=trial,read_labels=options.get('ocr',True))
            if alternative:
                prepared,rr,layout=trial,alternative,note
                quality['extractor']='Rescate Ahus U-Net + tinta observada'
            else:quality['warnings'].append('Ahus sin filas verificables')
        except Exception as err:
            quality['warnings'].append('Ahus no disponible · '+type(err).__name__)
    detected,ocr_note=settings_ocr(im,cal['paper'],prepared.get('footer')) if options.get('ocr',True) else ({},'OCR desactivado por usuario')
    origins={}
    for key,val in [('speed',speed),('gain',gain)]:
        if key in detected and val is not None and detected[key]!=val:origins[key]='Conflicto OCR / valor indicado; se conserva el valor indicado, revisar'
        elif key in detected and val is None:origins[key]='OCR local, provisional'
        elif val is not None:origins[key]='Indicado por usuario, verificar'
        else:origins[key]='Desconocido'
    speed=speed if speed is not None else detected.get('speed');gain=gain if gain is not None else detected.get('gain')
    if speed not in (None,12.5,25,50,100) or gain not in (None,2.5,5,10,20) or st not in (0,60,80):raise ValueError('Configuración inválida')
    leads={}
    for region in rr:
        try:leads[region['lead']]=analyze_region(im,region,cal,speed,gain,st,prepared)
        except Exception as e:leads[region['lead']]={'region':region,'beats':[],'warnings':[str(e)]}
    study={'engine':5,'units':units(speed,gain),'quality':quality,'id':hashlib.sha256(data).hexdigest(),'name':Path(name).stem[:120],'width':im.shape[1],'height':im.shape[0],'cal':cal,'speed':speed,'gain':gain,'st':st,'settings_source':origins,'ocr_note':ocr_note,'layout':layout,'leads':leads,'warnings':['Resultados de investigación no validados. Etiquetas automáticas son propuestas.','Verificar velocidad y ganancia: '+str(origins),'QTc principal de Fridericia. ST provisional.',*quality['warnings']]}

    return summarize(study)


def summarize(study):
    candidates=[]
    for lead,item in study['leads'].items():
        scored=[(b['score'],-i) for i,b in enumerate(item['beats']) if b.get('score') is not None]
        item['best_index']=-max(scored)[1] if scored else next((i for i,b in enumerate(item['beats']) if b.get('marks')),None)
        for i,b in enumerate(item['beats']):
            v=b.get('values',{}).get('T_mm')
            if lead in LEADS and v is not None:
                candidates.append((v,lead,i))
    positive=[c for c in candidates if c[0]>0]
    study['highest_t']=None
    if positive:
        v,lead,i=max(positive)
        study['highest_t']={'value':v,'lead':lead,'index':i}
    return study


def analyze_region(im,region,cal,speed,gain,st,prepared=None):
    trace=extract(im,region['roi'],region.get('baseline'),prepared,region['lead'])
    beats=delineate(trace,cal,speed,gain,st)
    warnings=list(trace['warnings'])
    if region.get('label_warning'):
        beats=[]
        warnings.append(region['label_warning'])
    if not beats and not region.get('label_warning'):
        warnings.append('Sin complejo ventricular delimitable en tinta continua' if trace['coverage'] else 'Región sin trazado medible')
    missing=[name for value,name in [(cal.get('x'),'escala X (px/mm)'),(cal.get('y'),'escala Y (px/mm)'),(speed,'velocidad (mm/s)'),(gain,'ganancia (mm/mV)')] if not value]
    return {'region':region,'trace':trace,'beats':beats,'warnings':warnings,'missing_calibration':missing}

def revise(study,lead,index,marks,check_region=True,recalibrating=False):
    if not 0<=index<3:raise ValueError('Ciclo inválido')
    from .measure import MARKS
    for k,p in marks.items():
        if k not in MARKS or not isinstance(p,list) or len(p)!=2 or not all(isinstance(x,(float,int)) and math.isfinite(x) for x in p) or not (0<=p[0]<study['width'] and 0<=p[1]<study['height']):raise ValueError('Punto fuera de imagen')
    for order in [('P_inicio','P_pico','P_fin','QRS_inicio','R','QRS_fin','T_inicio','T_pico','T_fin','R_siguiente')]:
        xs=[marks[k][0] for k in order if k in marks]
        if any(a>b for a,b in zip(xs,xs[1:])):raise ValueError('Orden temporal incoherente')
    item=study['leads'][lead]; old=item['beats'][index] if index<len(item['beats']) else None
    roi=item.get('region',{}).get('roi')
    if check_region and roi and any(not (roi[0]<=x<roi[2] and roi[1]<=y<roi[3]) for x,y in marks.values()):
        raise ValueError('Punto fuera de la derivación. Amplíe su región antes de marcarlo.')
    previous=(old or {}).get('marks',{})
    marks=dict(marks)
    if 'Punto_J' in marks and 'QRS_fin' not in marks and 'QRS_fin' not in previous:
        marks['QRS_fin']=marks['Punto_J']
    if marks.get('QRS_fin')!=previous.get('QRS_fin') or 'Punto_J' not in marks:
        if 'QRS_fin' in marks:marks['Punto_J']=marks['QRS_fin']
        else:marks.pop('Punto_J',None)
    elif marks.get('Punto_J')!=previous.get('Punto_J'):
        if 'Punto_J' in marks:marks['QRS_fin']=marks['Punto_J']
        else:marks.pop('QRS_fin',None)
    for keys in [('QRS_inicio','Q','R','S','QRS_fin'),('QRS_inicio','V','QRS_fin'),('P_inicio','P_segundo','P_fin'),('T_inicio','T_segundo','T_fin')]:
        xx=[marks[k][0] for k in keys if k in marks]
        if any(a>=b for a,b in zip(xx,xx[1:])):raise ValueError('Revise el orden de los extremos y límites')
    for key in ('V','R'):
        if marks.get(key)==previous.get(key) and previous.get(key):
            for other in ('Q','S'):
                if previous.get(other)==previous[key] and marks.get(other):marks[key]=marks[other]
    for k,pt in marks.items():
        if pt!=previous.get(k) and not recalibrating:
            error=verify(item.get('trace'),pt,pt)
            if error:raise ValueError(error+' · '+k)
    if not recalibrating and old:
        for marker in ('P_inicio','P_fin','P_pico','QRS_inicio','QRS_fin','V','R','S','Q','T_pico','T_inicio','T_fin'):
            if marker not in marks or marks[marker]==previous.get(marker):continue
            x=marks[marker][0]
            for j,neighbor in enumerate(item['beats']):
                if j==index:continue
                other=neighbor.get('marks',{})
                current_x=previous.get('V',previous.get('R'))
                other_x=other.get('V',other.get('R'))
                if not current_x or not other_x:continue
                if other_x[0]<current_x[0] and 'QRS_fin' in other and x<=other['QRS_fin'][0]:
                    raise ValueError('El punto invade el ciclo anterior')
                if other_x[0]>current_x[0] and 'QRS_inicio' in other and x>=other['QRS_inicio'][0]:
                    raise ValueError('El punto invade el ciclo siguiente')
        nxt=previous.get('R_siguiente')
        if nxt and any(k in marks and marks[k][0]>=nxt[0] for k in ('T_fin','T_inicio','QRS_fin')):
            raise ValueError('El punto invade el complejo siguiente')
    if 'R_siguiente' in marks and ('V' in marks or 'R' in marks):
        x=marks.get('V',marks.get('R'))[0]
        if not recalibrating and marks.get('R_siguiente')!=previous.get('R_siguiente') and any(x<other.get('marks',{}).get('V',other.get('marks',{}).get('R',[x]))[0]<marks['R_siguiente'][0] for other in item['beats'] if other is not old):
            raise ValueError('RR omite otro complejo ventricular')
    for ref,landmark in [('base_P','P_inicio'),('base_T','T_fin')]:
        if ref in previous and previous[ref]==previous.get(landmark) and marks.get(ref)==previous[ref]:
            if landmark in marks:marks[ref]=list(marks[landmark])
            else:marks.pop(ref,None)
    trace=item.get('trace',{})
    st_source=(old or {}).get('st_source','manual' if (old or {}).get('origin')=='corregido por usuario' else 'regla')
    if marks.get('ST')!=previous.get('ST'):st_source='manual'
    if st_source=='regla' and (recalibrating or any(marks.get(k)!=previous.get(k) for k in ('QRS_fin','T_inicio'))):
        marks.pop('ST',None)
        end=marks.get('QRS_fin');offset=study.get('st',60)
        rate=(study['cal'].get('x') or 0)*(study.get('speed') or 0)
        if end and (rate or offset==0):
            x=st_position(end[0],rate,offset);j=x-trace.get('x0',0)
            start=int(round(end[0]))-trace.get('x0',0)
            ys=trace.get('y',[])
            if (0<=start<=j<len(ys) and ys[j] is not None
                    and not any(start<=k<=j for k in trace.get('unsafe',[]))
                    and None not in ys[start:j+1]
                    and ('T_inicio' not in marks or x<marks['T_inicio'][0])):
                marks['ST']=[x,trace['y'][j]]
    if marks.get('V') and marks.get('R_siguiente') and marks['V'][0]>=marks['R_siguiente'][0]:
        raise ValueError('Orden de referencias ventriculares inválido')
    values,evidence=compute(marks,study['cal'],study['speed'],study['gain'],trace); beat={'marks':marks,'values':values,'evidence':evidence,'origin':'corregido por usuario','score':None,'warnings':['Revisión humana registrada; no equivale a validación clínica']}
    beat['st_source']=st_source
    methods={k:('corrección manual' if previous.get(k)!=v else (old or {}).get('points',{}).get(k,{}).get('method','anterior')) for k,v in marks.items()}
    if st_source=='regla' and 'ST' in marks:methods['ST']='muestra desde J · provisional'
    beat['points']=audit_points(marks,trace,study['speed'],study['cal'],methods)
    if old and old.get('marks'):
        beat['automatic']=old.get('automatic') or {k:old.get(k,{}) for k in ('marks','values','points','evidence','comparison','model_notes','t_review','algorithm')}
    item.setdefault('history',[]).append({'index':index,'previous':old});
    while len(item['beats'])<=index:item['beats'].append({'marks':{},'values':{},'origin':'sin medición','warnings':[]})
    item['beats'][index]=beat
    previous_r=previous.get('V',previous.get('R'))
    new_r=marks.get('V',marks.get('R'))
    if previous_r is not None and new_r!=previous_r:
        for other in item['beats']:
            if other is beat or other.get('marks',{}).get('R_siguiente')!=previous_r:continue
            if new_r and new_r[0]<=other['marks'].get('V',other['marks'].get('R'))[0]:
                raise ValueError('La referencia ventricular debe seguir al complejo anterior')
            other.setdefault('automatic',{k:other.get(k) for k in ('values','points','evidence','comparison','model_notes','t_review','algorithm')}|{'marks':dict(other['marks'])})
            if new_r:other['marks']['R_siguiente']=new_r
            else:other['marks'].pop('R_siguiente',None)
            other['values'],other['evidence']=compute(other['marks'],study['cal'],study['speed'],study['gain'],trace)
            methods={k:v['method'] for k,v in other.get('points',{}).items()}
            methods['R_siguiente']='vinculada a corrección'
            other['points']=audit_points(other['marks'],trace,study['speed'],study['cal'],methods)
    return summarize(study)

def save(root,study,data=None):
    folder=Path(root)/study['id'];folder.mkdir(parents=True,exist_ok=True)
    if data is not None and not (folder/'original').exists():(folder/'original').write_bytes(data)
    study['revision']=uuid.uuid4().hex
    tmp=folder/'result.tmp';tmp.write_text(json.dumps(study,ensure_ascii=False,allow_nan=False),encoding='utf8');os.replace(tmp,folder/'result.json')
