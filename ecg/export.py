"""XLSX compatible with the primary historical tabs; no private rows are bundled."""
from io import BytesIO
from pathlib import Path
import json
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter
from .geometry import LEADS
from .pipeline import summarize
from .measure import FIELDS
EXTRA=['T_ms','T_mV','QTcF_ms','ST_x_mm','RR_ms','FC']
KEYS=['P_s','P_mV','PR_ms','QRS_ms','ST_mm','T_mm','T_high','QT_ms','QTc_ms']
HEADERS=json.loads(Path(__file__).with_name('headers.json').read_text(encoding='utf8'))

def safe(s):
    return "'"+s if isinstance(s,str) and s.startswith(('=','+','-','@')) else s

def export(studies):
    w=Workbook();g=w.active;g.title='Datos generale';g.append(HEADERS[g.title]); sheets={}
    for lead in LEADS:
        name={'I':'D1','II':'D2','III':'D3'}.get(lead,lead);s=w.create_sheet(name);s.append(HEADERS[name]+['Derivación T alta','Observaciones']+
            [FIELDS[key]+' · '+col for key in EXTRA for col in ('1','2','3','media')]+['Mejor ciclo','QTc histórico · método']);sheets[lead]=s
    audit=w.create_sheet('Control');audit.append(['Código','Derivación','Ciclo','Origen','Parámetro','Valor','Estado / advertencias','X px/mm','Y px/mm','Velocidad','Ganancia','Puntos y fórmula','Unidad','Mejor ciclo','Evidencia y calidad','Automático inicial'])
    for st in studies:
        name=safe(st['name']); items=st['leads']
        rb=items.get('II ritmo',{}).get('beats',[])
        if not any(b.get('values',{}).get('FC') is not None for b in rb):
            rb=items.get('II',{}).get('beats',[])
        vals=[b.get('values',{}).get('FC') for b in rb][:3];vals+=(3-len(vals))*[None]; r=g.max_row+1
        g.append([name,None,None,*vals,f'=IF(COUNT(D{r}:F{r})=0,"",AVERAGE(D{r}:F{r}))',None,None,None,None])
        # Pick highest mean positive T in evaluable leads; never imply a cross-lead time match.
        candidates=[]
        for lead in LEADS:
            item=items.get(lead,{});vv=[b.get('values',{}).get('T_mm') for b in item.get('beats',[])]; pos=[v for v in vv if v is not None and v>0]
            if pos and not item.get('warnings'):candidates.append((sum(pos)/len(pos),lead))
        best=max(candidates)[1] if candidates else None
        for lead,s in sheets.items():
            item=items.get(lead,{});bs=item.get('beats',[]);r=s.max_row+1;row=[name,None]
            for key in KEYS+EXTRA:
                if key==EXTRA[0]:
                    row += [best if lead=='II' else None,' · '.join(item.get('warnings',[])) or ('Provisional' if bs else 'No medible')]
                # Th is study-level, appears once in D2; preserve columns in all sheets.
                source=items.get(best,{}).get('beats',[]) if key=='T_high' and lead=='II' and best else ([] if key=='T_high' else bs)
                column='QTcF_ms' if key=='QTc_ms' and (st.get('engine') or 0)>=2 else key
                v=[b.get('values',{}).get('T_mm' if column=='T_high' else column) for b in source][:3];v+=(3-len(v))*[None]
                start=len(row)+1; a=get_column_letter(start); z=get_column_letter(start+2);row+=v+[f'=IF(COUNT({a}{r}:{z}{r})=0,"",AVERAGE({a}{r}:{z}{r}))']
            idx=item.get('best_index')
            method='Fridericia' if (st.get('engine') or 0)>=2 else 'Bazett (archivo anterior)'
            row.extend([idx+1 if idx is not None else None,method])
            s.append(row)
            s.cell(r,38).comment=Comment(method,'ECG Medición Pro')
        summary=st if 'highest_t' in st else summarize(dict(st))
        high=summary.get('highest_t')
        audit.append([name,high['lead'] if high else None,high['index']+1 if high else None,'Máximo observado','T máxima positiva (mm)',high['value'] if high else None,'Máximo de las alturas positivas disponibles' if high else 'Sin T positiva medible'])
        for lead in (*LEADS,'II ritmo'):
            item=items.get(lead,{})
            bs=item.get('beats',[])
            for idx,b in enumerate(bs):
                for k in FIELDS:
                    v=b.get('values',{}).get(k)
                    audit.append([name,lead,idx+1,b.get('origin'),k,v,'; '.join([v for v in [b.get('evidence',{}).get(k,{}).get('reason') or ('Sin datos de esta versión' if v is None else None),*item.get('warnings',[]),*b.get('warnings',[])] if v]),st['cal']['x'],st['cal']['y'],st['speed'],st['gain'],json.dumps({'marks':b.get('marks',{}),'measurement':b.get('evidence',{}).get(k)},ensure_ascii=False),FIELDS[k],idx==item.get('best_index'),
                                  json.dumps(b.get('points',{}),ensure_ascii=False),
                                  b.get('automatic',{}).get('values',{}).get(k)])
            if not bs:audit.append([name,lead,None,None,None,None,'Sin medición; '+ '; '.join(item.get('warnings',['Región no localizada'])+item.get('missing_calibration',[])),st['cal']['x'],st['cal']['y'],st['speed'],st['gain'],None])
    notes=w.create_sheet('Protocolo');
    for row in [('Campo','Regla'),('Estado','Investigación; resultados automáticos provisionales. No diagnóstico.'),('ST','ST histórico vertical firmado. J → muestra ST es desplazamiento horizontal en mm, no duración de ST. Regla provisional según estudio.'),('T','Altura firmada en mm respecto a base local; interpretación histórica provisional.'),('Th','Mayor promedio positivo entre derivaciones sin alertas; solo D2. No confirmado históricamente.'),('QTc','Principal Fridericia en columnas QTc Fridericia. AI–AL usa Fridericia en motor 2 y preserva Bazett en versiones previas. Consulte la columna de método. Bazett adicional en Control. RR local entre referencias ventriculares.'),('FC','Hasta tres RR de II ritmo o II.'),('Eje y ritmo','No calculados automáticamente: protocolo no verificado.'),('Promedios','Promedio solo de valores existentes. Vacío si no hay medición.'),('Plantilla','Se preservan las 13 hojas principales y las columnas A–AL; no se copian duplicados auxiliares ni datos históricos.')]:notes.append(row)
    for s in w:
        s.freeze_panes='C2';s.auto_filter.ref=s.dimensions
        for c in s[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='123047');c.alignment=Alignment(wrap_text=True,vertical='center')
        s.row_dimensions[1].height=34
        for i in range(1,s.max_column+1):s.column_dimensions[get_column_letter(i)].width=18 if i>2 else 20
        if s.title=='Control':s.column_dimensions['G'].width=54;s.column_dimensions['L'].width=72
        if s.title=='Protocolo':s.column_dimensions['B'].width=100
        for row in s.iter_rows(min_row=2):
            for c in row:
                if isinstance(c.value,(int,float)) or c.data_type=='f':c.number_format='0.000'
    bio=BytesIO();w.save(bio);return bio.getvalue()
