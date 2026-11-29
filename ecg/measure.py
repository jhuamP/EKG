"""Pixel evidence in original coordinates. All callers use compute for physical units."""
import math
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.signal import find_peaks, peak_widths

FIELDS={'P_s':'P (s)','P_mV':'P (mV)','PR_ms':'PR (ms)','QRS_ms':'QRS (ms)','ST_mm':'ST (mm)','T_mm':'T (mm)','QT_ms':'QT (ms)','QTc_ms':'QTc Bazett (ms)','RR_ms':'RR (ms)','FC':'FC (lpm)','QTcF_ms':'QTc Fridericia (ms)'}
MARKS=['P_inicio','P_pico','P_fin','QRS_inicio','R','QRS_fin','T_inicio','T_pico','T_fin','base_P','base_ST','base_T','ST','R_siguiente','P_segundo','T_segundo']
MEASURES={
    'P_s':('P_inicio','P_fin','x','Δx / (kx × velocidad)'),
    'P_mV':('base_P','P_pico','y','Δy / (ky × ganancia)'),
    'PR_ms':('P_inicio','QRS_inicio','x','1000 × Δx / (kx × velocidad)'),
    'QRS_ms':('QRS_inicio','QRS_fin','x','1000 × Δx / (kx × velocidad)'),
    'ST_mm':('base_ST','ST','y','(y referencia PR − y ST) / ky'),
    'T_mm':('base_T','T_pico','y','(y final T − y pico T) / ky'),
    'QT_ms':('QRS_inicio','T_fin','x','1000 × Δx / (kx × velocidad)'),
    'RR_ms':('R','R_siguiente','x','1000 × (x ventricular siguiente − x ventricular actual) / (kx × velocidad)')}


def compute(m,cal,speed,gain):
    out=dict.fromkeys(FIELDS)
    evidence={}
    for key,(a,b,axis,formula) in MEASURES.items():
        p,q=m.get(a),m.get(b)
        scale=cal.get(axis)
        ev=evidence[key]={'points':[a,b],'axis':axis,'formula':formula,'pixels':None,'mm':None}
        missing=[k for k in (a,b) if m.get(k) is None]
        reasons=[]
        if missing:
            reasons.append(('Falta segundo complejo ventricular' if key=='RR_ms' and b in missing else 'Punto sin identificar')+' ('+', '.join(missing)+')')
        if not scale:reasons.append('Falta escala '+axis.upper()+' (px/mm)')
        if axis=='x' and not speed:reasons.append('Falta velocidad del papel (mm/s)')
        if key=='P_mV' and not gain:reasons.append('Falta ganancia (mm/mV)')
        if p is not None and q is not None:
            d=q[0]-p[0] if axis=='x' else p[1]-q[1]
            ev['coords']=[p,q];ev['pixels']=round(d,4)
            if scale:ev['mm']=d/scale
            if axis=='x' and d<=0:reasons.append('Orden temporal inválido')
        if reasons:
            ev['reason']=' · '.join(reasons)
            continue
        factor=1/scale
        if axis=='x':factor*= (1 if key=='P_s' else 1000)/speed
        if key=='P_mV':factor/=gain
        ev['factor']=factor
        out[key]=round(d*factor,8)
    for key,formula,sources in [
            ('FC','60 / RR(s)',['RR_ms']),
            ('QTc_ms','QT(ms) / √RR(s)',['QT_ms','RR_ms']),
            ('QTcF_ms','QT(ms) / ∛RR(s)',['QT_ms','RR_ms'])]:
        ev=evidence[key]={'formula':formula,'sources':sources}
        missing=[k for k in sources if out[k] is None]
        if missing:
            ev['reason']=' · '.join(k+' — '+evidence[k]['reason'] for k in missing)
            continue
        rr=out['RR_ms']/1000
        if key=='FC':out[key]=60/rr
        elif out['QT_ms']>=out['RR_ms']:ev['reason']='QT mayor o igual que RR'
        else:out[key]=out['QT_ms']/rr**(.5 if key=='QTc_ms' else 1/3)
    return out,evidence


def st_position(qrs_end,rate,offset):
    if offset==0:return int(round(qrs_end))
    return int(round(qrs_end+rate*offset/1000)) if rate else None


def spans(mask):
    edges=np.diff(np.r_[False,mask,False].astype(int))
    return zip(np.flatnonzero(edges==1), np.flatnonzero(edges==-1))


def delineate(trace,cal,speed,gain,st_offset=60):
    y=np.asarray(trace['y'],dtype=float)
    ok=np.isfinite(y)
    unsafe=np.asarray(trace.get('unsafe',[]),dtype=int)
    ok[unsafe]=False
    supported=ok.copy()
    for a,b in spans(~ok):
        if a>0 and b<len(y) and b-a<=2:supported[a:b]=True
    supported[unsafe]=False
    rate=cal['x']*speed if cal.get('x') and speed else None
    beats=[]
    differences=np.abs(np.diff(y))
    finite=differences[np.isfinite(differences)]
    slew_floor=max(.65,float(np.percentile(finite,97))*.35) if len(finite) else .65
    for a,b in spans(supported):
        if b-a<max(24,(rate or 0)*.20):continue
        coords=np.arange(b-a)
        signal=-np.interp(coords,coords[ok[a:b]],y[a:b][ok[a:b]])
        beats.extend(_segment(signal,ok[a:b],a+trace['x0'],rate,cal,speed,gain,st_offset,slew_floor))
    chosen=sorted(beats,key=lambda beat:beat['score'],reverse=True)[:3]
    return sorted(chosen,key=lambda beat:beat['marks']['R'][0])


def _segment(raw,ok,x0,rate,cal,speed,gain,st_offset,slew_floor):
    n=len(raw)
    # Without timing calibration, use only spacing between repeated sharp deflections.
    if rate is None:
        fast=abs(raw-gaussian_filter1d(raw,4))
        pk,_=find_peaks(fast,distance=max(6,min(35,n//8)),prominence=max(2,np.percentile(fast,96)*.48))
        if len(pk)<2:return []
        scale=float(np.median(np.diff(pk)))
    else:scale=rate
    window=max(5,min(n//2,int(scale*.57))//2*2+1)
    s=gaussian_filter1d(raw-median_filter(raw,size=window,mode='nearest'),max(.55,min(2,scale*.006)))
    amp=abs(s)
    noise=max(.35,np.median(abs(np.diff(s)))*1.6)
    peaks,props=find_peaks(amp,prominence=max(2.2,noise*4,np.percentile(amp,97)*.25))
    if not len(peaks):return []
    widths=peak_widths(amp,peaks,rel_height=.5)[0]
    strengths=props['prominences']/np.sqrt(np.maximum(widths,1))
    ordered=sorted(range(len(peaks)),key=lambda j:-strengths[j])
    refs=[]
    for j in ordered:
        p=int(peaks[j])
        if strengths[j]<max(1.4,np.percentile(strengths,90)*.32) or widths[j]>scale*.125:continue
        half=max(2,int(scale*.035))
        slopes=np.abs(np.diff(s[max(0,p-half):min(n,p+half+1)]))
        if slopes.max(initial=0)<slew_floor:continue
        if all(abs(q-p)>scale*.31 for q in refs):refs.append(p)
    refs.sort()
    def point(j):
        return [int(x0+j),float(-raw[j])]
    def bounds(j,a,b,level):
        l=r=j
        while l>a and amp[l]>level:l-=1
        while r<b-1 and amp[r]>level:r+=1
        return l,r
    def wave(a,b):
        a=max(0,int(a));b=min(n,int(b))
        if b-a<max(5,scale*.047):return None
        # A local chord accommodates baseline drift and either wave polarity.
        z=s[a:b]-np.linspace(np.median(s[a:min(b,a+3)]),np.median(s[max(a,b-3):b]),b-a)
        candidates,pr=find_peaks(abs(z),prominence=max(.85,noise*2))
        if not len(candidates):return None
        j=int(candidates[np.argmax(pr['prominences'])])
        if abs(z[j])<max(1.05,noise*2.2):return None
        l=r=j;level=max(noise*.8,abs(z[j])*.14)
        other=[int(q) for q in candidates if z[q]*z[j]<0 and abs(z[q])>max(level*2,abs(z[j])*.28) and abs(q-j)<scale*.12]
        second=max(other,key=lambda q:abs(z[q]),default=None)
        if second is not None:l=min(l,second);r=max(r,second)
        while l>0 and abs(z[l])>level:l-=1
        while r<len(z)-1 and abs(z[r])>level:r+=1
        if r-l<max(3,scale*.025) or not all(ok[a+i] for i in [l,j,r]+([] if second is None else [second])):return None
        if (a==0 and l<=1) or (b==n and r>=len(z)-2):return None
        return a+l,a+j,a+r,None if second is None else a+second
    qrs={}
    for p in refs:
        a=max(0,int(p-scale*.125));b=min(n,int(p+scale*.14)+1)
        level=max(noise,amp[p]*.11)
        l,r=bounds(p,a,b,level)
        for direction in (-1,1):
            end=l if direction==-1 else r
            for q in range(end+direction,a if direction==-1 else b-1,direction):
                if abs(q-end)>max(2,scale*.037):break
                if amp[q]>max(level*1.6,amp[p]*.18):
                    u,v=bounds(q,a,b,level)
                    if direction==-1:l=min(l,u);end=l
                    else:r=max(r,v);end=r
        if l<=a or r>=b-1 or not all(ok[[l,p,r]]) or ok[l:r+1].mean()<.88:continue
        if not max(2,scale*.023)<=r-l<=scale*.22:continue
        qrs[p]=(l,r)
    beats=[]
    for i,p in enumerate(refs):
        if p not in qrs:continue
        l,r=qrs[p]
        prev=refs[i-1] if i else None
        nex=refs[i+1] if i+1<len(refs) else None
        m={'QRS_inicio':point(l),'R':point(p),'QRS_fin':point(r)}
        if nex in qrs and s[nex]*s[p]>0:m['R_siguiente']=point(nex)
        pw=wave(max(0 if prev is None else prev+scale*.26,l-scale*.27),l-scale*.018)
        tw=wave(r+scale*.032,min(n if nex is None else nex-scale*.13,r+scale*.52))
        for prefix,w in [('P',pw),('T',tw)]:
            if not w:continue
            for tag,j in zip(('inicio','pico','fin','segundo'),w):
                if j is not None:m[prefix+'_'+tag]=point(j)
            m['base_'+prefix]=point(w[0] if prefix=='P' else w[2])
        start=max(0,int(l-scale*.055),pw[2] if pw else 0)
        ids=np.flatnonzero(ok[start:l])+start
        if len(ids)>=2:
            j=ids[int(np.argmin(abs(raw[ids]-np.median(raw[ids]))))]
            m['base_ST']=point(j)
            st=st_position(r,rate,st_offset)
            if st is not None and st<n and ok[st] and (not tw or st<tw[0]):m['ST']=point(st)
        values,evidence=compute(m,cal,speed,gain)
        if 'ST' not in m and st_offset:
            why=('J + %d ms requiere calibración temporal' % st_offset if not rate else 'J + %d ms sin tinta verificable antes de T' % st_offset)
            evidence['ST_mm']['reason']=why+' · '+evidence['ST_mm']['reason']
        score=.53+.13*bool(pw)+.13*bool(tw)+.09*('R_siguiente' in m)+.12*ok[max(0,l-int(scale*.2)):min(n,r+int(scale*.4))].mean()
        beats.append({'marks':m,'values':values,'evidence':evidence,'score':round(float(score),3),
                      'origin':'automático provisional','warnings':['Referencias locales provisionales: P al inicio, T al final, ST sobre PR.']})
    return beats

