"""Run from root: python -m tests.validate_qt QT.zip output_dir [dev|test] [neurokit]."""
import sys, json, zipfile, struct, collections, csv
from pathlib import Path
import numpy as np
import cv2
from ecg.measure import delineate, MEASURES

DEV={'sel100','sel102','sel103','sel104','sel114'}
NAMES=['P_inicio','P_pico','P_fin','QRS_inicio','V','QRS_fin','T_inicio','T_pico','T_fin']
DUR=['P_s','PR_ms','QRS_ms','T_ms','QT_ms']


def annotation(buf):
    # WFDB MIT annotations. SKIP is a signed PDP-11 long.
    j=t=0
    while j+2<=len(buf):
        w=struct.unpack_from('<H',buf,j)[0];j+=2
        if w==0:break
        code,dt=w>>10,w&1023
        if code==59:
            hi,lo=struct.unpack_from('<hH',buf,j);j+=4;t+=hi*65536+lo
        elif code==63:j+=dt+(dt%2)
        elif code<59:
            t+=dt
            yield t,code


def references(buf,fs):
    events=list(annotation(buf))
    rows=[];p={}
    for i,(t,k) in enumerate(events):
        if k in (39,40):continue
        name='P' if k==24 else 'T' if k==27 else 'QRS' if k in {*range(1,14),25,30,34,35,38,41} else None
        if not name:continue
        wave={name+'_pico' if name!='QRS' else 'V':t}
        if i and events[i-1][1]==39:wave[name+'_inicio']=events[i-1][0]
        if i+1<len(events) and events[i+1][1]==40:wave[name+'_fin']=events[i+1][0]
        if name=='P':p=wave
        elif name=='T':
            if rows and t-rows[-1]['V']<fs and 'T_pico' not in rows[-1]:rows[-1].update(wave)
        else:
            if p and t-p['P_pico']<fs*.6:wave.update(p)
            p={};rows.append(wave)
    return rows


def signal(z,key):
    head=z.read(key+'.hea').decode('latin1').splitlines()
    fs=int(head[0].split()[2].split('/')[0])
    assert head[0].split()[1]=='2' and head[1].split()[1]=='212'
    gain=float(head[1].split()[2].split('(')[0])
    a=np.frombuffer(z.read(key+'.dat'),dtype=np.uint8).reshape(-1,3).astype(np.int32)
    x=(a[:,0]+((a[:,1]&15)<<8)+2048)%4096-2048
    assert x[0]==int(head[1].split()[5]) and x.sum()%65536==int(head[1].split()[6])%65536
    return x,fs,gain


def graph(filename,y,ref,test,fs):
    im=np.full((360,1000,3),250,np.uint8)
    a=max(0,ref['V']-int(.4*fs));b=min(len(y),ref['V']+int(.65*fs))
    low,high=min(y[a:b]),max(y[a:b])
    def coord(i):return (round(20+960*(i-a)/(b-a)),int(286-205*(y[i]-low)/max(1,high-low)))
    cv2.polylines(im,[np.array([coord(i) for i in range(a,b)])],False,(80,60,40),2,cv2.LINE_AA)
    for row,color,label,h in [(ref,(139,117,0),'QTDB q1c',30),(test,(35,95,205),'Motor',332)]:
        cv2.putText(im,label,(12,h),0,.52,color,1,cv2.LINE_AA)
        for key in NAMES:
            if key in row and a<=row[key]<b:
                pt=coord(row[key])
                cv2.line(im,pt,(pt[0],h+5),color,1,cv2.LINE_AA)
                cv2.circle(im,pt,4,color,1,cv2.LINE_AA)
                cv2.putText(im,key.replace('_inicio','i').replace('_fin','f').replace('_pico','p'),(pt[0]-8,h),0,.38,color,1,cv2.LINE_AA)
    filename.write_bytes(cv2.imencode('.png',im)[1].tobytes())


def run(z,d,split,mode='motor'):
    d.mkdir(exist_ok=True,parents=True)
    rows=[];errors=collections.Counter();counts=collections.Counter();plotted=0
    files=sorted(k[:-4] for k in z.namelist() if k.endswith('.q1c'))
    if split in ('tdev','ttest'):
        # Reserve four of each five records for regression of the new T algorithm.
        cohort=[f for f in files if f.split('/')[-1] not in DEV]
        files=[f for i,f in enumerate(cohort) if (i%5==0)==(split=='tdev')]
    for key in files:
        name=key.split('/')[-1]
        if (name in DEV)!=(split=='dev'):continue
        raw,fs,gain=signal(z,key)
        refs=references(z.read(key+'.q1c'),fs)
        counts['records']+=1
        if not gain:counts['unknown_gain']+=1
        for group in np.split(np.arange(len(refs)),np.flatnonzero(np.diff([r['V'] for r in refs])>fs*6)+1):
            if not len(group):continue
            start=max(0,refs[group[0]]['V']-fs*3);stop=refs[group[-1]]['V']+fs*3
            x=raw[start:stop].astype(float)
            # For unknown gain, retain ADC units and do not evaluate mV.
            factor=100/gain if gain else 1
            beats=delineate({'x0':start,'y':-x*factor},{'x':fs/25,'y':10 if gain else None},25,10 if gain else None,limit=None)
            predictions=[]
            for b in beats:
                m={k:v[0] for k,v in b['marks'].items()}
                m['V']=b['ventricular_x']
                predictions.append(m)
            if mode!='motor':
                from ecg.hybrid import wavelets
                try:
                    refs_local=[m['V']-start for m in predictions]
                    rows_nk=wavelets(x,refs_local,fs,mode)
                    predictions=[{k:v+start for k,v in m.items()} for m in rows_nk]
                except Exception as e:
                    errors[str(e)[:80]]+=1;predictions=[]
            used=set()
            for idx in group:
                ref=refs[idx];counts['cycles']+=1
                diff,j=min(((abs(m['V']-ref['V']),j) for j,m in enumerate(predictions) if j not in used),default=(1e9,-1))
                m={}
                if diff<=fs*.1:
                    m=predictions[j];used.add(j);counts['matched']+=1
                if plotted<3 and m and 'P_pico' in ref and 'T_fin' in ref and idx==group[0]:
                    graph(d/(name+'-'+str(idx)+'.png'),raw,ref,m,fs);plotted+=1
                for k in NAMES+DUR+['P_mV','T_mV']:
                    def value(row,reference):
                        if k in NAMES:return row[k]*1000/fs
                        a,b,axis,_=MEASURES[k]
                        if axis=='x':return (row[b]-row[a])*1000/fs
                        if mode!='motor' and not reference:raise KeyError('no evalúa la base')
                        if not gain:raise KeyError('sin ganancia')
                        if reference:a='P_inicio' if k=='P_mV' else 'T_fin'
                        return (raw[row[b]]-raw[row[a]])/gain
                    if mode!='motor' and k.endswith('_mV'):continue
                    try:target=value(ref,True)
                    except KeyError:continue
                    try:estimate=value(m,False);reason=''
                    except KeyError as e:estimate=None;reason='sin QRS pareado' if not m else 'falta '+str(e.args[0])
                    rows.append((name,ref['V'],k,round(target,5),None if estimate is None else round(estimate,5),
                                 None if estimate is None else round(estimate-target,5),reason))
    stats={}
    for k in NAMES+DUR+['P_mV','T_mV']:
        r=[v for v in rows if v[2]==k]
        err=np.array([v[5] for v in r if v[5] is not None])
        stats[k]=[len(r),len(err),round(float(abs(err).mean()),3) if len(err) else None,
                  int((abs(err)<=40).sum()) if k in NAMES else None,round(float(err.mean()),3) if len(err) else None]
    with (d/'pares.csv').open('w',encoding='utf8',newline='') as f:
        writer=csv.writer(f);writer.writerow(['registro','muestra','campo','referencia_ms_o_mV','estimacion_ms_o_mV','error','causa']);writer.writerows(rows)
    summary=dict(counts=counts,errors=errors,stats=stats,missing=collections.Counter(r[-1] for r in rows if r[-1]))
    (d/'metricas.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    print(summary)


if __name__=='__main__':
    run(zipfile.ZipFile(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],sys.argv[4] if len(sys.argv)>4 else 'motor')
