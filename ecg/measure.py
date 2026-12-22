"""Pixel evidence in original coordinates. All callers use compute for physical units."""
import math
import os
from .hybrid import candidates,refine,ventricular_match,resolve_scales
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.signal import find_peaks, peak_widths

FIELDS={'P_s':'P (s)','P_mV':'P (mV)','PR_ms':'PR (ms)','QRS_ms':'QRS (ms)',
        'ST_mm':'ST vertical (mm)','ST_x_mm':'J → muestra ST (mm)','T_mm':'T (mm)',
        'T_ms':'Duración T (ms)','T_mV':'T (mV)','QT_ms':'QT (ms)','RR_ms':'RR (ms)',
        'FC':'FC (lpm)','QTcF_ms':'QTc Fridericia (ms)','QTc_ms':'QTc Bazett adicional (ms)'}
MARKS=['P_inicio','P_pico','P_fin','QRS_inicio','Q','R','S','V','QRS_fin','Punto_J',
       'T_inicio','T_pico','T_fin','base_P','base_ST','base_T','ST','R_siguiente','P_segundo','T_segundo']
MEASURES={
    'P_s':('P_inicio','P_fin','x','Δx / (kx × velocidad)'),
    'P_mV':('base_P','P_pico','y','Δy / (ky × ganancia)'),
    'PR_ms':('P_inicio','QRS_inicio','x','1000 × Δx / (kx × velocidad)'),
    'QRS_ms':('QRS_inicio','QRS_fin','x','1000 × Δx / (kx × velocidad)'),
    'ST_mm':('base_ST','ST','y','(y referencia PR − y ST) / ky'),
    'ST_x_mm':('Punto_J','ST','x','Δx / kx · separación de muestreo provisional'),
    'T_mm':('base_T','T_pico','y','(y base local − y pico T) / ky'),
    'T_ms':('T_inicio','T_fin','x','1000 × Δx / (kx × velocidad)'),
    'T_mV':('base_T','T_pico','y','Δy / (ky × ganancia)'),
    'QT_ms':('QRS_inicio','T_fin','x','1000 × Δx / (kx × velocidad)'),
    'RR_ms':('R','R_siguiente','x','1000 × (x ventricular siguiente − x ventricular actual) / (kx × velocidad)')}


def units(speed,gain):
    return {'ms_per_mm':1000/speed if speed else None,'mv_per_mm':1/gain if gain else None}


def verify(trace,p,q):
    if not trace or 'low' not in trace:return None
    a,b=sorted(round(v[0])-trace['x0'] for v in (p,q))
    if a<0 or b>=len(trace['y']):return 'Región truncada'
    if any(a<=j<=b for j in trace.get('unsafe',[])):return 'Salto o truncamiento'
    if None in trace['y'][a:b+1]:return 'Discontinuidad de tinta'
    for x,y in (p,q):
        i=round(x)-trace['x0']
        if abs(y-trace['y'][i])>.51 and y not in (trace['low'][i],trace['high'][i]):
            return 'Punto fuera del trazado'
    return None


def audit_points(m,trace,speed,cal,source=None):
    result={}
    for k,p in m.items():
        i=round(p[0])-trace.get('x0',0)
        reason=verify(trace,p,p)
        method=(source or {}).get(k)
        if not method:
            method=('muestra desde J' if k=='ST' else 'extremo local' if k in ('Q','R','S','V','R_siguiente') or k.endswith(('pico','segundo')) else 'pendiente y curvatura')
        detail={'xy':p,'method':method,'quality':reason or ('provisional' if 'low' in trace else 'sin máscara'),
                'resolution_ms':1000/(speed*cal['x']) if speed and cal.get('x') else None}
        if not reason and 'low' in trace:
            detail['ink_y']=[trace['low'][i],trace['high'][i]]
            detail['y_span_px']=trace['high'][i]-trace['low'][i]+1
        result[k]=detail
    return result


def compute(m,cal,speed,gain,trace=None):
    m=dict(m)
    if 'QRS_fin' in m:m.setdefault('Punto_J',m['QRS_fin'])
    out=dict.fromkeys(FIELDS)
    evidence={}
    for key,(a,b,axis,formula) in MEASURES.items():
        if key=='RR_ms' and 'V' in m:a='V'
        p,q=m.get(a),m.get(b)
        scale=cal.get(axis)
        ev=evidence[key]={'points':[a,b],'axis':axis,'formula':formula,'pixels':None,'mm':None}
        missing=[k for k in (a,b) if m.get(k) is None]
        reasons=[]
        if missing:
            reasons.append(('Falta segundo complejo ventricular' if key=='RR_ms' and b in missing else 'Punto sin identificar')+' ('+', '.join(missing)+')')
        if not scale:reasons.append('Falta escala '+axis.upper()+' (px/mm)')
        temporal=axis=='x' and key!='ST_x_mm'
        voltage=key in ('P_mV','T_mV')
        if temporal and not speed:reasons.append('Falta velocidad del papel (mm/s)')
        if voltage and not gain:reasons.append('Falta ganancia (mm/mV)')
        if p is not None and q is not None:
            d=q[0]-p[0] if axis=='x' else p[1]-q[1]
            ev['coords']=[p,q];ev['pixels']=round(d,4)
            if scale:ev['mm']=d/scale
            if axis=='x' and (d<0 or (d==0 and temporal)):reasons.append('Orden temporal inválido')
            why=verify(trace,p,q)
            if why:reasons.append(why)
            if key.startswith('ST_'):
                if 'Punto_J' not in m or q[0]<m['Punto_J'][0] or ('T_inicio' in m and q[0]>=m['T_inicio'][0]):
                    reasons.append('Muestra ST fuera del tramo J–T')
            if key in ('P_s','QRS_ms','T_ms'):
                peaks={'P_s':['P_pico','P_segundo'],'QRS_ms':['Q','R','S','V'],'T_ms':['T_pico','T_segundo']}[key]
                if any(not p[0]<m[k][0]<q[0] for k in peaks if k in m):reasons.append('Extremo fuera de los límites')
            if key in ('P_mV','T_mV','T_mm','ST_mm'):
                if 'QRS_inicio' in m and key in ('P_mV','ST_mm') and p[0]>=m['QRS_inicio'][0]:
                    reasons.append('Referencia anterior al QRS no válida')
                if any(m[t+'_inicio'][0]<p[0]<m[t+'_fin'][0] for t in 'PT' if t+'_inicio' in m and t+'_fin' in m):
                    reasons.append('Referencia dentro de una onda')
            if key=='RR_ms' and 'T_fin' in m and q[0]<=m['T_fin'][0]:reasons.append('Referencia ventricular solapada')
            if axis=='y' and 'QRS_inicio' in m and 'QRS_fin' in m and m['QRS_inicio'][0]<p[0]<m['QRS_fin'][0]:
                reasons.append('Base dentro del QRS')
        if reasons:
            ev['reason']=' · '.join(reasons)
            continue
        factor=1/scale
        conversion=units(speed,gain)
        if temporal:factor*=conversion['ms_per_mm']*(.001 if key=='P_s' else 1)
        if voltage:factor*=conversion['mv_per_mm']
        ev['factor']=factor
        ev['one_pixel']=factor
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


def delineate(trace,cal,speed,gain,st_offset=60,limit=3,method=None):
    method=method or ('hybrid' if os.getenv('ECG_HYBRID')=='1' else 'contour')
    y=np.asarray(trace['y'],dtype=float)
    ok=np.isfinite(y)
    unsafe=np.asarray(trace.get('unsafe',[]),dtype=int)
    ok[unsafe]=False
    supported=ok
    rate=cal['x']*speed if cal.get('x') and speed else None
    beats=[]
    differences=np.abs(np.diff(y))
    finite=differences[np.isfinite(differences)]
    slew_floor=max(.65,float(np.percentile(finite,97))*.35) if len(finite) else .65
    for a,b in spans(supported):
        if b-a<max(24,(rate or 0)*.20):continue
        signal=-y[a:b]
        beats.extend(_segment(signal,ok[a:b],a+trace['x0'],rate,cal,speed,gain,st_offset,slew_floor,trace,method))
    chosen=sorted(beats,key=lambda beat:beat['score'],reverse=True)[:limit]
    return sorted(chosen,key=lambda beat:beat['ventricular_x'])


def _segment(raw,ok,x0,rate,cal,speed,gain,st_offset,slew_floor,trace,method):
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
    smooth=gaussian_filter1d(raw,max(.6,scale*.006))
    slope=np.gradient(smooth)
    curve=np.gradient(slope)
    def edge(peak,end):
        # Walk outwards from the dominant flank to a low-slope knee.
        sign=1 if end>peak else -1
        ix=np.arange(peak,end+sign,sign)
        if len(ix)<3:return peak
        mag=abs(slope[ix])
        top=int(np.argmax(mag))
        local=np.median(abs(np.diff(raw[ix]-smooth[ix])))
        floor=max(local*.75,mag[top]*.13)
        rest=np.flatnonzero(mag[top:]<=floor)
        if not len(rest):
            # Require a demonstrable decrease in slope following the steepest flank.
            tail=mag[top+1:]
            if len(tail) and np.min(tail)<max(local,mag[top]*.60):
                return int(ix[top+1+int(np.argmin(tail))])
            return peak
        k=top+int(rest[0])
        knees=np.arange(max(top+1,k-1),min(len(ix),k+2))
        if not len(knees):return int(ix[k])
        return int(ix[knees[np.argmax(abs(curve[ix[knees]])-mag[knees]*.5)]])
    def extremum(j,l,r,positive):
        u=max(l+1,j-max(1,round(scale*.012)))
        v=min(r,j+max(1,round(scale*.012))+1)
        if v<=u:return j
        values=raw[u:v]*(1 if positive else -1)
        ids=np.flatnonzero(values==values.max())+u
        return int(ids[np.argmin(abs(ids-j))])
    def bounds(j,a,b,level):
        l=r=j
        while l>a and amp[l]>level:l-=1
        while r<b-1 and amp[r]>level:r+=1
        return l,r
    def wave(a,b,broad_scale=False):
        a=max(0,int(a));b=min(n,int(b))
        if b-a<max(5,scale*.047):return None
        # A local chord accommodates baseline drift and either wave polarity.
        contour=gaussian_filter1d(raw[a:b],max(.7,scale*.013),mode='nearest') if broad_scale else smooth[a:b]
        z=contour-np.linspace(np.median(contour[:3]),np.median(contour[-3:]),b-a)
        local=max(.28,float(np.median(abs(np.diff(raw[a:b]-smooth[a:b]))))*1.5)
        noise=local
        candidates,pr=find_peaks(abs(z),prominence=max(.85,noise*2))
        if not len(candidates):return None
        # A chord alone can create a spurious peak on a monotonic limb.
        local_slope=np.gradient(contour) if broad_scale else slope[a:b]
        turns=np.array([max((np.ptp(smooth[a+i-1:a+i+2]),.01)) if
            local_slope[i-1]*local_slope[i+1]<=0 else 0 for i in candidates])
        if not turns.any():return None
        j=int(candidates[np.argmax(pr['prominences']*(turns>0))])
        if abs(z[j])<max(1.05,noise*2.2):return None
        l=r=j;level=max(noise*.8,abs(z[j])*.14)
        other=[int(q) for q,turn in zip(candidates,turns) if turn and z[q]*z[j]<0 and abs(z[q])>max(level*2,abs(z[j])*.48) and abs(q-j)<scale*.12]
        second=max(other,key=lambda q:abs(z[q]),default=None)
        if second is not None:l=min(l,second);r=max(r,second)
        while l>0 and abs(z[l])>level:l-=1
        while r<len(z)-1 and abs(z[r])>level:r+=1
        if r-l<max(3,scale*.025) or not all(ok[a+i] for i in [l,j,r]+([] if second is None else [second])):return None
        if (a==0 and l<=1) or (b==n and r>=len(z)-2):return None
        if l==0 or r==len(z)-1:return None
        first,last=(j,j) if second is None else sorted((j,second))
        pad=max(1,round(scale*.022))
        left=edge(a+first,max(a,a+l-pad))
        right=edge(a+last,min(b-1,a+r+pad))
        # Without a flat knee use a measured crossing of the local noise contour.
        if left>=a+first:left=a+l
        if right<=a+last:right=a+r
        if left>=a+first or right<=a+last:return None
        if left<=a or right>=b-1 or right-left<max(3,scale*.025):return None
        if min(abs(smooth[a+j]-smooth[left]),abs(smooth[a+j]-smooth[right]))<noise and second is None:return None
        main=extremum(a+j,left,right,z[j]>0)
        extra=None if second is None else extremum(a+second,left,right,z[second]>0)
        return left,main,right,extra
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
        if r-l<3:continue
        # Find individual deflections before refining the outer bounds.
        pad=max(2,round(.030*scale))
        l=max(a,l-pad)
        r=min(b-1,r+pad)
        deflections=[]
        for polarity in (1,-1):
            locs,_=find_peaks(polarity*smooth[l:r+1],prominence=max(.9*noise,amp[p]*.032))
            deflections.extend((int(k+l),polarity) for k in locs if polarity*s[k+l]>max(noise,amp[p]*.025))
        if not deflections:continue
        deflections.sort()
        left=edge(deflections[0][0],max(a,l-pad))
        right=edge(deflections[-1][0],min(b-1,r+pad))
        if left<=a or right>=b-1 or not left<p<right:continue
        if left>=deflections[0][0] or right<=deflections[-1][0]:continue
        pos=[j for j,pol in deflections if pol>0]
        neg=[j for j,pol in deflections if pol<0]
        fid=extremum(p,left,right,s[p]>0)
        tags={}
        if pos:
            R=max(pos,key=lambda j:s[j])
            tags['R']=extremum(R,left,right,True)
            for tag,ids in [('Q',[j for j in neg if j<R]),('S',[j for j in neg if j>R])]:
                if ids:tags[tag]=extremum(min(ids,key=lambda j:s[j]),left,right,False)
        if s[p]>0 and 'R' in tags:fid=tags['R']
        if tags.get('R')!=fid:tags['V']=fid
        ordered_tags=[left]+[tags[k] for k in ('Q','R','S') if k in tags]+[right]
        if any(u>=v for u,v in zip(ordered_tags,ordered_tags[1:])):continue
        if not left<fid<right:continue
        # At a gap in the image a broken ventricular limb may be followed
        # by a larger, slow T. Do not reclassify that T as the first QRS.
        if rate and not qrs and 'low' in trace and x0>trace['x0'] and p<rate*.40:
            stop=min(left,max(4,round(rate*.09)))
            if stop>=4:
                fragment=np.ptp(smooth[:stop])
                rapid=np.max(abs(slope[:stop]))
                candidate=np.ptp(smooth[left:right+1])
                flank=np.max(abs(slope[left:right+1]))
                if fragment>=max(5*noise,candidate*.65) and rapid>max(1.3*flank,slew_floor):
                    reason=f'Posible complejo cortado en x={x0}. Se excluye el pico ambiguo de x={x0+fid}'
                    if reason not in trace.setdefault('warnings',[]):trace['warnings'].append(reason)
                    continue
        qrs[p]=(left,right,fid,tags)
    proposals,issues=candidates(raw,[qrs[p][2] for p in refs if p in qrs],rate,method)
    beats=[]
    for i,p in enumerate(refs):
        if p not in qrs:continue
        l,r,fid,tags=qrs[p]
        prev=refs[i-1] if i else None
        nex=refs[i+1] if i+1<len(refs) else None
        m={'QRS_inicio':point(l),'QRS_fin':point(r),'Punto_J':point(r)}
        m.update({k:point(j) for k,j in tags.items()})
        rr_reason='No hay otro complejo en el tramo observado'
        rr_source='referencias ventriculares consecutivas'
        if nex is not None:
            rr_reason='El siguiente extremo no tiene evidencia ventricular suficiente'
            if s[nex]*s[p]<=0:
                rr_reason='Cambio de polaridad. Revisar referencias equivalentes'
            elif nex in qrs:
                m['R_siguiente']=point(qrs[nex][2])
            elif rate:
                ref=extremum(nex,r,n-1,s[nex]>0)
                if r<ref and ventricular_match(raw,fid,ref,rate,proposals.get('seg',[])):
                    m['R_siguiente']=point(ref)
                    rr_source='pico consecutivo con morfología concordante, sin límites completos'
        elif x0+n<trace['x0']+len(trace['y']):
            rr_reason='Interrupción o salto antes de otra referencia verificable'
        # A ventricular region independently observed between the two references
        # prevents skipping a beat missed by the prominence detector.
        if 'R_siguiente' in m:
            target=m['R_siguiente'][0]-x0
            for row in proposals.get('seg',[]):
                a,v,b=row['QRS_inicio'],row['V'],row['QRS_fin']
                if a<=r or b>=target or (nex in qrs and b>=qrs[nex][0]):continue
                # Do not reuse the global QRS gate that missed this candidate.
                # A separate class mask plus an excursion above local residual
                # noise is enough to veto an interval, never to invent a peak.
                local=raw[a:b+1]-smooth[a:b+1]
                floor=max(.35,float(np.median(abs(np.diff(local))))*1.6)
                if np.ptp(raw[a:b+1])>=max(2.2,4*floor) and np.max(abs(slope[a:b+1]))>=max(.65,floor):
                    del m['R_siguiente']
                    rr_reason='Otra deflexión ventricular posible entre las referencias'
                    break
        pw=wave(max(0 if prev is None else prev+scale*.31,l-scale*.28),l-scale*.008)
        # Try both scales on the same continuous segment. A single reliable
        # extremum can have different shoulders in the two contours.
        stop=min(n if nex is None else nex-scale*.20,r+scale*.51)
        broad=wave(r+max(1,scale*.018),stop,True)
        fine=wave(r+max(1,scale*.028),stop)
        external={}
        for name,rows in proposals.items():
            match=min(rows,key=lambda row:abs(row['V']-fid),default=None)
            if match and l<match['V']<r:external[name]=match
        tw=broad or fine
        t_state='una sola escala' if tw else 'sin extremos y flancos verificables'
        if broad and fine:
            delta=abs(broad[1]-fine[1])
            if delta>max(3,scale*.075) and broad[3] is None and fine[3] is None:
                t_state='picos incompatibles en las dos escalas'
                tw=resolve_scales(raw,(broad,fine),external.get('seg',{}),stop,rate) if rate else None
                if tw:t_state='un contorno respaldado por segmentación y retorno estable'
            elif delta<=max(2,scale*.032):
                t_state='dos escalas'
                if fine[3] is not None:
                    tw=fine
                elif broad[3] is None:
                    onset=broad[0]
                    if onset<fine[1]<fine[2]:
                        tw=(onset,*fine[1:])
            else:
                t_state='revisar lóbulos'
                if fine[3] is not None:tw=fine
        if pw and prev in qrs and pw[0]<=qrs[prev][1]:pw=None
        if tw and nex in qrs and tw[2]>=qrs[nex][0]:
            tw=None
            t_state='se solapa con el QRS siguiente'
        if not tw and stop>=n and not (broad or fine):
            t_state='segmento interrumpido o sin retorno verificable de T'
        offsets={k:abs(broad[ii]-fine[ii]) for ii,k in enumerate(('T_inicio','T_pico','T_fin'))} if broad and fine else {}
        uncertain=bool(tw and (t_state!='dos escalas' or max(offsets.values(),default=0)>max(2,scale*.04)))
        for prefix,w in [('P',pw),('T',tw)]:
            if not w:continue
            for tag,j in zip(('inicio','pico','fin','segundo'),w):
                if j is not None:m[prefix+'_'+tag]=point(j)
        methods={'R_siguiente':rr_source} if 'R_siguiente' in m else {}
        def stable(start,stop,label):
            start=max(0,int(start));stop=min(n,int(stop))
            width=max(3,round(scale*.024))
            if stop-start<width:return None
            ids=np.arange(start,stop-width+1)
            windows=np.lib.stride_tricks.sliding_window_view(raw[start:stop],width)
            spread=np.ptp(windows,axis=1)
            best=int(np.argmin(spread+abs(slope[ids+width//2])*width))
            if spread[best]>max(1.5,noise*3) or spread[best]>amp[p]*.15:return None
            j=int(ids[best]+np.argmin(abs(windows[best]-np.median(windows[best]))))
            return j,f'{label} estable [{int(x0+ids[best])}, {int(x0+ids[best]+width-1)}] · Δy {spread[best]:.2f} px'
        pr=stable(max(l-scale*.065,pw[2] if pw else 0),l,'PR' if pw else 'pre-QRS')
        tp=stable(max(pw[0]-scale*.085,prev+scale*.35 if prev else 0),pw[0],'TP') if pw else None
        post=stable(tw[2]+1,min(tw[2]+scale*.09,nex-scale*.24 if nex else n),'TP') if tw else None
        limits={};reject=[]
        if tw and rate and method!='native':
            contour=tw
            tw,limits,reject=refine(raw,tw,r,stop,rate,post[0] if post else None,external)
            for key,j in [('T_inicio',0),('T_fin',2)]:
                if tw[j]!=contour[j]:
                    methods[key]=f'Contorno x={x0+contour[j]} y evidencia local refinada'
                    if 'seg' in external and key in external['seg']:
                        methods[key]+=f" · propuesta de segmentación x={x0+external['seg'][key]}"
            m['T_inicio']=point(tw[0])
            m['T_fin']=point(tw[2])
            if reject:uncertain=True
        comparisons={}
        for name,row in external.items():
            comparisons[name]={k:{'x':int(x0+x),'delta_px':int(x0+x-m[k][0]) if k in m else None}
                               for k,x in row.items()}
            if any(v['delta_px'] is not None and abs(v['delta_px'])>max(2,.04*rate)
                   for k,v in comparisons[name].items() if k.startswith('T_')):uncertain=True
        for key,ref in [('base_P',(tp or pr) if pw else None),('base_T',(post or pr or tp) if tw else None),('base_ST',pr or tp)]:
            if ref:m[key]=point(ref[0]);methods[key]=ref[1]
        st=st_position(r,rate,st_offset)
        if st is not None and st<n and (not nex or st<(qrs[nex][0] if nex in qrs else nex)) and (not tw or st<tw[0]):
            m['ST']=point(st)
            methods['ST']=f'J + {st_offset} ms · provisional'
        for name,coord in m.items():
            if name not in methods:
                j=coord[0]-x0
                kind='flanco' if name.endswith(('inicio','fin')) or name=='Punto_J' else 'extremo'
                methods[name]=f'{kind} · pendiente {slope[j]:.2f} · curvatura {curve[j]:.2f} · ruido {noise:.2f} px'
        for key in ('T_inicio','T_pico','T_fin','T_segundo'):
            if key not in methods:continue
            methods[key]+=' · '+t_state
            if key in offsets:methods[key]+=f' · diferencia {offsets[key]} px'
        if limits:
            methods['T_fin']+=' · '+', '.join(f'{k} x={x0+v}' for k,v in limits.items())
        values,evidence=compute(m,cal,speed,gain,trace)
        if 'R_siguiente' not in m:
            for key in ('RR_ms','FC','QTcF_ms','QTc_ms'):
                if 'reason' in evidence[key]:evidence[key]['reason']=rr_reason+' · '+evidence[key]['reason']
        if not tw:
            for key in ('T_ms','T_mm','T_mV','QT_ms','QTcF_ms','QTc_ms'):
                if values[key] is None:evidence[key]['reason']='T · '+t_state+' · '+evidence[key]['reason']
        if 'ST' not in m:
            why=('J + %d ms requiere calibración temporal' % st_offset if not rate else 'J + %d ms sin tinta verificable antes de T' % st_offset)
            for key in ('ST_mm','ST_x_mm'):evidence[key]['reason']=why+' · '+evidence[key]['reason']
        score=.25+.14*bool(pw)+.14*bool(tw)-.045*uncertain+.1*('R_siguiente' in m)+.12*bool(pr)+.15*min(1,amp[p]/(15*noise))+.1*min(1,min(l,n-r)/(.35*scale))
        beats.append({'marks':m,'values':values,'evidence':evidence,'score':round(float(score),4),
                      'comparison':comparisons,'model_notes':issues,'algorithm':method,
                      'score_type':'heurístico de selección',
                      't_review':{'terminal_x':{k:int(v+x0) for k,v in limits.items()},'disagreement':reject,'status':t_state,'difference_px':offsets,'review':uncertain},
                      'ventricular_x':int(x0+fid),'sampling_hz':rate,'points':audit_points(m,trace,speed,cal,methods),
                      'segment':[int(x0),int(x0+n-1)],'snr_proxy':round(float(amp[p]/noise),2),
                      'origin':'automático provisional','warnings':['Base local provisional. Verifique cada onda y la muestra ST.']+(['Revisar T · '+t_state] if uncertain or not tw else [])})
    return beats

