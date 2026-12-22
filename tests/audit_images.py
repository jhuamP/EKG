"""Individual local audit. No edits to original studies, no names or image hashes in CSV."""
import csv, json, sys, cv2
from pathlib import Path
from collections import Counter
import numpy as np
from ecg.pipeline import analyze
from ecg.measure import FIELDS,verify


def audit(data,out):
    cv2.setNumThreads(1)
    files=sorted(data.glob('*/result.json'))
    out.mkdir(exist_ok=True,parents=True)
    missing=Counter();warnings=Counter()
    with (out/'despues.csv').open('w',encoding='utf8',newline='') as stream, (out/'mediciones.csv').open('w',encoding='utf8',newline='') as f, (out/'puntos.csv').open('w',encoding='utf8',newline='') as fp:
        writer=csv.writer(stream);wr=csv.writer(f);wp=csv.writer(fp)
        writer.writerow(['ECG','regiones','ciclos','P','QRS','T','QT','RR','T_mV','cobertura','kx','ky','velocidad','ganancia','extraccion','advertencias','revisar_T','sin_ciclo','puntos_no_verificados'])
        wr.writerow(['ECG','derivacion','ciclo','mejor','metodo','parametro','unidad','resultado','px','mm','formula','causa'])
        wp.writerow(['ECG','derivacion','ciclo','punto','X_px','Y_px','metodo','calidad','seg_x','dwt_x','cwt_x','retorno','tangente'])
        for i,file in enumerate(files,1):
            st=json.loads(file.read_text(encoding='utf8'))
            opts={k:st.get(k) for k in ('speed','gain','st') if st.get(k) is not None}
            s=analyze((file.parent/'original').read_bytes(),f'ECG{i}',dict(opts,ocr=False))
            leads=s['leads']
            bs=[b for l in leads.values() for b in l['beats']]
            errors=0
            for lead,item in leads.items():
                if not item.get('trace'):warnings.update(item['warnings'])
                if not item['beats']:
                    wr.writerow([i,lead,None,None,None,None,None,None,None,None,None,' | '.join(item['warnings'])])
                for j,b in enumerate(item['beats']):
                    for k,v in b['values'].items():
                        ev=b['evidence'][k]
                        reason=ev.get('reason') if v is None else ''
                        if v is None:missing[k,reason or 'sin causa']=missing[k,reason or 'sin causa']+1
                        wr.writerow([i,lead,j+1,j==item['best_index'],b['algorithm'],k,FIELDS[k],v,ev.get('pixels'),ev.get('mm'),ev.get('formula'),reason])
                    for k,pt in b['points'].items():
                        p=pt['xy'];issue=verify(item['trace'],p,p)
                        errors+=int(bool(issue))
                        alt=b['comparison']
                        ends=b['t_review']['terminal_x'] if k=='T_fin' else {}
                        wp.writerow([i,lead,j+1,k,*p,pt['method'],issue or pt['quality'],*[alt.get(model,{}).get(k,{}).get('x') for model in ('seg','dwt','cwt')],ends.get('retorno'),ends.get('tangente')])
                    warnings.update(k+' '+v for k,v in b['model_notes'].items())
            writer.writerow([i,len(leads),len(bs),*[sum(b['values'].get(k) is not None for b in bs) for k in ('P_s','QRS_ms','T_ms','QT_ms','RR_ms','T_mV')],round(float(np.mean([item.get('trace',{}).get('coverage',0) for item in leads.values()])),4) if leads else None,s['cal']['x'],s['cal']['y'],s['speed'],s['gain'],s['quality']['extractor'],' | '.join(s['quality']['warnings']),sum(b['t_review']['review'] for b in bs),sum(not item['beats'] for item in leads.values()),errors])
            stream.flush()
    with (out/'rechazos.csv').open('w',encoding='utf8',newline='') as f:
        writer=csv.writer(f);writer.writerow(['parametro','causa','cantidad'])
        for (k,r),n in missing.most_common():writer.writerow([k,r,n])
        for reason,n in warnings.most_common():writer.writerow(['incidencia de método',reason,n])


if __name__=='__main__':audit(Path(sys.argv[1]),Path(sys.argv[2]))
