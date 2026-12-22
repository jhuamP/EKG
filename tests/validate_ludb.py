"""Offline benchmark. python -m tests.validate_ludb LUDB.zip output dev|test [native|dwt|cwt|hybrid]"""
import csv, json, sys, zipfile, re, collections
from pathlib import Path
import numpy as np
from .validate_qt import references, NAMES
from ecg.measure import delineate

PAIRS={'P':('P_inicio','P_fin'),'PR':('P_inicio','QRS_inicio'),'QRS':('QRS_inicio','QRS_fin'),
       'T':('T_inicio','T_fin'),'QT':('QRS_inicio','T_fin')}


def evaluate(out,rec,lead,rhythm,raw,fs,refs,mode):
    sig={'x0':0,'y':-100*raw}
    standalone=mode in ('seg','dwt','cwt')
    beats=[] if standalone and (rec,lead,mode) in CACHE else delineate(sig,{'x':fs/25,'y':10},25,10,limit=None,method=mode if mode in ('hybrid','contour') else 'native')
    pred=[]
    for beat in beats:
        pts={k:v[0] for k,v in beat['marks'].items()}
        pts['V']=beat['ventricular_x']
        if refs[0]['V']-.1*fs<=pts['V']<=refs[-1]['V']+.1*fs:pred.append(pts)
    if standalone:
        if (rec,lead,mode) in CACHE:
            rows=CACHE[rec,lead,mode]
        else:
            from ecg.hybrid import candidates
            predictions,notes=candidates(raw*100,[b['ventricular_x'] for b in beats],fs,mode)
            if notes:print(rec,lead,notes)
            rows=predictions.get(mode,[])
        pred=[m for m in rows if refs[0]['V']-.1*fs<=m['V']<=refs[-1]['V']+.1*fs]
    pairs=sorted((abs(a['V']-b['V']),i,j) for i,a in enumerate(refs) for j,b in enumerate(pred)
                 if abs(a['V']-b['V'])<=.10*fs)
    seen=set();matched={}
    for _,i,j in pairs:
        if i not in matched and j not in seen:
            matched[i]=pred[j];seen.add(j)
    if not standalone:
        # Compare the actual output against the next annotated ventricular event.
        # Retain mismatched second peaks in the error, without a second tolerance gate.
        for i,(a,nxt) in enumerate(zip(refs,refs[1:])):
            ref=nxt['V']-a['V']
            b=matched.get(i,{})
            end=b.get('R_siguiente')
            rr=end-b['V'] if end is not None else None
            out.writerow([rec,lead,rhythm,a['V'],b.get('V'),'RR',ref,rr,
                          (rr-ref)*1000/fs if rr is not None else None,None])
    for a,b in ([(a,matched.get(i,{})) for i,a in enumerate(refs)]+[({},b) for j,b in enumerate(pred) if j not in seen]):
        for k in NAMES+list(PAIRS):
            diff=amplitude=None
            if k in PAIRS:
                l,r=PAIRS[k]
                x=a[r]-a[l] if l in a and r in a else None
                y=b[r]-b[l] if l in b and r in b else None
            else:
                x=a.get(k);y=b.get(k)
                if x is not None and y is not None:
                    amplitude=round(abs(raw[x]-raw[y]),6)
            if x is not None and y is not None:diff=round((y-x)*1000/fs,4)
            out.writerow([rec,lead,rhythm,a.get('V'),b.get('V'),k,x,y,diff,amplitude])


CACHE={}


def benchmark(z,folder,split):
    # Keep *all* independent proposals including unpaired network detections.
    from unittest.mock import patch
    from ecg.hybrid import candidates
    CACHE.clear()
    with (folder/'discrepancias.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f)
        w.writerow(['registro','derivacion','motor','V','punto','delta_muestras','incidencia'])
        import sys
        original=evaluate
        def compare(out,rec,lead,rhythm,raw,fs,refs,mode):
            def capture(x,v,rate,which):
                pred,notes=candidates(x,v,rate,which)
                for k in ('seg','dwt','cwt'):
                    CACHE[rec,lead,k]=pred.get(k,[])
                    if k in notes:w.writerow([rec,lead,k,None,None,None,notes[k]])
                for row in pred.get('seg',[]):
                    for k in ('dwt','cwt'):
                        match=min(pred.get(k,[]),key=lambda a:abs(a['V']-row['V']),default=None)
                        if not match or abs(match['V']-row['V'])>.10*fs:continue
                        for key in row.keys() & match.keys():
                            w.writerow([rec,lead,k,row['V'],key,match[key]-row[key],None])
                return pred,notes
            with patch('ecg.measure.candidates',capture):
                original(out,rec,lead,rhythm,raw,fs,refs,mode)
        with patch.object(sys.modules[__name__],'evaluate',compare):
            run(z,folder/('LUDB_'+split+'_hybrid'),split,'hybrid')
    for mode in ('seg','dwt','cwt'):
        run(z,folder/('LUDB_'+split+'_'+mode),split,mode)
    CACHE.clear()


def run(z,folder,split,mode):
    folder.mkdir(exist_ok=True,parents=True)
    with (folder/'pares.csv').open('w',newline='',encoding='utf8') as f:
        wr=csv.writer(f)
        wr.writerow(['registro','derivacion','ritmo','V_ref','V_motor','punto','ref','motor','error_ms','error_y_mV'])
        for file in sorted(z.namelist()):
            if not re.search(r'/data/\d+\.hea$',file):continue
            rec=int(Path(file).stem)
            if (rec%5==0)!=(split=='dev'):continue
            head=z.read(file).decode('latin1').splitlines()
            name=file[:-4];fs=int(head[0].split()[2])
            raw=np.frombuffer(z.read(name+'.dat'),dtype='<i2').reshape(-1,12)
            rhythm=next((s.split(':',1)[1].strip() for s in head if s.startswith('#Rhythm:')),'?')
            if 'extrasystol' in str(head).lower():rhythm+=' + extrasystole'
            for j,h in enumerate(head[1:13]):
                fields=h.split()
                lead=fields[-1].lower()
                if j%4!=rec%4:continue  # 3 rotating leads per record, all twelve across subjects
                assert fields[1]=='16' and int(fields[5])==raw[0,j]
                gain,base=map(float,fields[2].split('/')[0].strip(')').split('('))
                refs=references(z.read(name+'.'+lead),fs)
                if refs:evaluate(wr,rec,lead,rhythm,(raw[:,j].astype(float)-base)/gain,fs,refs,mode)
            f.flush()
    stats=collections.defaultdict(list)
    with (folder/'pares.csv').open(encoding='utf8') as f:
        for row in csv.DictReader(f):
            for key in ('total',row['ritmo'],'lead '+row['derivacion']):
                stats[key,row['punto']].append(row)
    with (folder/'metricas.csv').open('w',newline='',encoding='utf8') as f:
        wr=csv.writer(f);wr.writerow(['grupo','punto','ref','pred','pares','MAE_ms','sesgo_ms','MAE_y_mV','sens_40','precision_40','cobertura'])
        for (group,k),rows in stats.items():
            n=sum(bool(r['ref']) for r in rows); m=sum(bool(r['motor']) for r in rows)
            e=np.array([float(r['error_ms']) for r in rows if r['error_ms']])
            v=[float(r['error_y_mV']) for r in rows if r['error_y_mV']]
            hits=int((abs(e)<=40).sum())
            wr.writerow([group,k,n,m,len(e),round(abs(e).mean(),3) if len(e) else None,
                         round(e.mean(),3) if len(e) else None,round(np.mean(v),5) if v else None,
                         round(hits/n,4) if n else None,round(hits/m,4) if m else None,round(len(e)/n,4) if n else None])


if __name__=='__main__':
    with zipfile.ZipFile(sys.argv[1]) as z:
        run(z,Path(sys.argv[2]),sys.argv[3],sys.argv[4] if len(sys.argv)>4 else 'native')
