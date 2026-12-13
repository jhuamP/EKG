from .geometry import decode, grid, regions, LEADS, settings_ocr
from .trace import extract
from .measure import delineate,compute,st_position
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
    prepared={};rr,layout=regions(im,cal,speed,prepared=prepared,read_labels=options.get('ocr',True))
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
    study={'id':hashlib.sha256(data).hexdigest(),'name':Path(name).stem[:120],'width':im.shape[1],'height':im.shape[0],'cal':cal,'speed':speed,'gain':gain,'st':st,'settings_source':origins,'ocr_note':ocr_note,'layout':layout,'leads':leads,'warnings':['Resultados de investigación no validados. Etiquetas automáticas son propuestas.','Verificar velocidad y ganancia: '+str(origins),'Bazett predeterminado provisional; T y ST según reglas documentadas.']}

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
                    and not any(ys[k:k+3]==[None,None,None] for k in range(start,j-1))
                    and ('T_inicio' not in marks or x<marks['T_inicio'][0])):
                marks['ST']=[x,trace['y'][j]]
    values,evidence=compute(marks,study['cal'],study['speed'],study['gain']); beat={'marks':marks,'values':values,'evidence':evidence,'origin':'corregido por usuario','score':None,'warnings':['Revisión humana registrada; no equivale a validación clínica']}
    beat['st_source']=st_source
    item.setdefault('history',[]).append({'index':index,'previous':old});
    while len(item['beats'])<=index:item['beats'].append({'marks':{},'values':{},'origin':'sin medición','warnings':[]})
    item['beats'][index]=beat
    previous_r=(old or {}).get('marks',{}).get('R')
    if previous_r is not None and marks.get('R')!=previous_r:
        for other in item['beats']:
            if other is beat or other.get('marks',{}).get('R_siguiente')!=previous_r:continue
            if marks.get('R') and marks['R'][0]<=other['marks']['R'][0]:
                raise ValueError('La referencia ventricular debe seguir al complejo anterior')
            if marks.get('R'):other['marks']['R_siguiente']=marks['R']
            else:other['marks'].pop('R_siguiente',None)
            other['values'],other['evidence']=compute(other['marks'],study['cal'],study['speed'],study['gain'])
    return summarize(study)

def save(root,study,data=None):
    folder=Path(root)/study['id'];folder.mkdir(parents=True,exist_ok=True)
    if data is not None and not (folder/'original').exists():(folder/'original').write_bytes(data)
    study['revision']=uuid.uuid4().hex
    tmp=folder/'result.tmp';tmp.write_text(json.dumps(study,ensure_ascii=False,allow_nan=False),encoding='utf8');os.replace(tmp,folder/'result.json')
