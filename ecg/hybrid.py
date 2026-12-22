"""Candidates on continuous native segments. No inference across gaps."""
from functools import lru_cache
import os
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter1d

TAGS={'P_inicio':'P_Onsets','P_pico':'P_Peaks','P_fin':'P_Offsets',
      'QRS_inicio':'R_Onsets','QRS_fin':'R_Offsets',
      'T_inicio':'T_Onsets','T_pico':'T_Peaks','T_fin':'T_Offsets'}


def wavelets(raw,refs,rate,method):
    from importlib import import_module
    if len(refs)<4:raise ValueError('menos de cuatro referencias continuas')
    nk=import_module('neurokit2.ecg.ecg_delineate')
    fn={'dwt':nk._dwt_ecg_delineator,'cwt':nk._ecg_delineator_cwt,
        'prominence':nk._prominence_ecg_delineator}[method]
    data=fn(np.asarray(raw,float),np.asarray(refs,int),sampling_rate=rate)
    rows=[]
    for i,v in enumerate(refs):
        left=refs[i-1] if i else 0
        right=refs[i+1] if i+1<len(refs) else len(raw)
        row={'V':int(v)}
        for key,tag in TAGS.items():
            values=data.get('ECG_'+tag,[])
            j=i-int(method=='cwt' and tag.startswith('P_') and len(values)==len(refs)-1)
            if not 0<=j<len(values) or not np.isfinite(values[j]):continue
            x=int(round(values[j]))
            if not left<x<right:continue
            if (key.startswith('P_') or key=='QRS_inicio')!=(x<v) or x==v:continue
            row[key]=x
        rows.append(row)
    return rows


@lru_cache(maxsize=1)
def pilot(root):
    import torch
    from .scientific import joung_net
    torch.set_num_threads(2)
    model=joung_net(root)
    model.load_state_dict(torch.load(Path(root)/'pilot.pt',map_location='cpu',weights_only=True))
    return model.eval()


def segmentation(raw,rate):
    """Classify on a 500 Hz time axis. Project class IDs back to observed samples."""
    import torch
    from .scientific import standardize_500
    from scipy.signal import resample_poly
    from fractions import Fraction
    model=pilot(os.environ['ECG_SCIENTIFIC_DIR'])
    ratio=Fraction(500/float(rate)).limit_denominator(512)
    sig=resample_poly(raw,ratio.numerator,ratio.denominator,padtype='line')
    if len(sig)<32:return []
    with torch.inference_mode():
        labels=model(torch.from_numpy(standardize_500(sig))[None,None])[0].argmax(0).numpy()
    ids=np.minimum(len(labels)-1,np.rint(np.arange(len(raw))*float(ratio)).astype(int))
    cls=labels[ids]
    edges=np.r_[0,np.flatnonzero(np.diff(cls))+1,len(cls)]
    regions=[]
    for l,b in zip(edges,edges[1:]):
        if cls[l]==3 or b-l<3 or l==0 or b==len(cls):continue
        r=b-1
        contour=raw[l:b]-np.linspace(raw[l],raw[r],b-l)
        k=l+int(np.argmax(abs(contour)))
        if l<k<r:regions.append((int(cls[l]),int(l),int(k),int(r)))
    result=[]
    for i,(label,l,k,r) in enumerate(regions):
        if label!=1:continue
        row={'V':k,'QRS_inicio':l,'QRS_fin':r}
        for j,c,name in ((i-1,0,'P'),(i+1,2,'T')):
            if not 0<=j<len(regions) or regions[j][0]!=c:continue
            _,a,p,b=regions[j]
            if min(abs(b-l),abs(a-r))>.42*rate:continue
            row.update({name+'_inicio':a,name+'_pico':p,name+'_fin':b})
        result.append(row)
    return result


def candidates(raw,refs,rate,mode):
    methods=('seg','dwt','cwt') if mode=='hybrid' else (mode,)
    predictions={};notes={}
    if not rate:return {},{'cal':'Sin tiempo calibrado'}
    for method in methods:
        if method not in ('dwt','cwt','seg','prominence'):continue
        try:
            rows=segmentation(raw,rate) if method=='seg' else wavelets(raw,refs,rate,method)
            predictions[method]=rows
            if not rows:notes[method]='sin regiones verificables'
        except Exception as err:
            notes[method]=type(err).__name__+' '+str(err)[:110]
    return predictions,notes


def resolve_scales(raw,waves,seg,stop,rate):
    """A model may corroborate one observed contour, never supply missing points."""
    if not all(k in seg for k in ('T_inicio','T_pico','T_fin')):return None
    candidates=[]
    width=max(3,round(rate*.025))
    for tw in waves:
        a,p,b,_=tw
        if abs(seg['T_pico']-p)>max(2,.032*rate) or abs(seg['T_fin']-b)>.045*rate:continue
        if not a<seg['T_pico']<b or not seg['T_inicio']<p<seg['T_fin']:continue
        if b+width>min(len(raw),stop):continue
        y=raw[a:b+width]
        if not np.isfinite(y).all():continue
        z=gaussian_filter1d(y,max(.7,.009*rate),mode='nearest')
        noise=max(.35,float(np.median(abs(np.diff(y-z))))*1.5)
        fall=z[p-a]-np.median(z[-width:])
        if (z[p-a]-z[0])*np.sign(fall)<3*noise or abs(fall)<4*noise:continue
        if np.ptp(y[-width:])>max(2*noise,abs(fall)*.25):continue
        if abs(z[b-a]-np.median(z[-width:]))>max(2*noise,abs(fall)*.25):continue
        candidates.append(tw)
    return candidates[0] if len(candidates)==1 else None


def tail_knee(raw,tw,stop,rate,post):
    """Last-lobe bend supported by a sustained quiet tail, in native samples."""
    _,p,end,other=tw
    peak=max(p,other or p)
    width=max(3,round(.024*rate))
    right=min(int(stop),len(raw),end+round(.110*rate))
    if post is not None:right=min(right,post+width)
    if right-peak<2*width+1:return None
    y=raw[peak:right]
    if not np.isfinite(y).all():return None
    z=gaussian_filter1d(y,max(.7,.010*rate),mode='nearest')
    noise=max(.3,float(np.median(abs(np.diff(y-z))))*1.5)
    level=np.median(y[-width:])
    z=(z-level)*np.sign(z[0]-level)
    if z[0]<4*noise:return None
    slope=np.gradient(z)
    j=int(np.argmin(slope[:len(z)-width]))
    if slope[j]>=-noise/width or z[j]<.15*z[0]:return None
    # The steep flank and the quiet tail must belong to the same excursion.
    if np.min(z[:j+1])<-.15*z[0]:return None
    bend=z[j]+np.linspace(0,z[-1]-z[j],len(z)-j)-z[j:]
    k=j+int(np.argmax(bend))
    if k<=j or k+width>len(z) or bend[k-j]<noise:return None
    if abs(z[k])>max(2*noise,.2*z[0]):return None
    if np.ptp(z[k:k+width])>max(2*noise,.12*z[0]):return None
    if post is not None and peak+k>=post:return None
    return peak+k


def terminal(raw,tw,stop,rate,base):
    """Tangent on last lobe versus first sustained return to a stable TP reference."""
    l,peak,end,extra=tw
    last=max(peak,extra if extra is not None else peak)
    b=min(len(raw),int(stop),end+max(3,round(rate*.075)))
    if b-last<5 or base is None:return {}
    width=max(2,round(.014*rate))
    z=gaussian_filter1d(raw[last:b],max(.7,.009*rate),mode='nearest')-raw[base]
    noise=max(.30,float(np.median(abs(np.diff(raw[last:b]-z)))))
    if abs(z[0])<3*noise:return {}
    z*=np.sign(z[0])
    slope=np.gradient(z)
    near=np.abs(z)<=max(noise*1.4,z[0]*.085)
    windows=np.lib.stride_tricks.sliding_window_view(near,width) if len(z)>=width else []
    if not len(windows):return {}
    ids=np.flatnonzero(windows.all(1))
    until=int(ids[0]) if len(ids) else min(len(z)-1,end-last)
    if until<2:return {}
    j=int(np.argmin(slope[:until+1]))
    out={}
    if len(ids):out['retorno']=last+until
    if slope[j]<-noise/width and z[j]>0:
        cross=int(round(j-z[j]/slope[j]))
        if j<cross<len(z)-1:out['tangente']=last+cross
    return out


def onset_knee(raw,start,peak,edge,rate):
    """Use the maximum bend before the steep rising limb, independent of polarity."""
    a=max(int(start)+1,edge-round(.065*rate))
    if peak-a<6:return None
    z=gaussian_filter1d(raw[a:peak+1],max(.7,.012*rate),mode='nearest')
    z=(z-z[0])*np.sign(z[-1]-z[0])
    d=np.gradient(z)
    flank=int(np.argmax(d))
    if flank<4:return None
    deviation=np.linspace(z[0],z[flank],flank+1)-z[:flank+1]
    j=int(np.argmax(deviation))
    if j<2 or deviation[j]<max(.4,z[-1]*.055) or d[j]<-d[flank]*.25:return None
    return a+j


def ventricular_match(raw,first,second,rate,seg):
    """A second ventricular apex can be clear even if its offset is not."""
    radius=max(3,round(rate*.038))
    if first<radius or second+radius>=len(raw):return False
    a=raw[first-radius:first+radius+1]
    b=raw[second-radius:second+radius+1]
    if not np.isfinite(a).all() or not np.isfinite(b).all():return False
    u=a-a.mean();v=b-b.mean()
    if np.ptp(a)<2 or not .45*np.ptp(a)<np.ptp(b)<2.2*np.ptp(a):return False
    corr=float(u@v/(np.linalg.norm(u)*np.linalg.norm(v)))
    if corr<.90:return False
    if seg and not any(row['QRS_inicio']<second<row['QRS_fin'] for row in seg):return False
    return True


def refine(raw,tw,start,stop,rate,post,proposals):
    left,p,end,second=tw
    bend=onset_knee(raw,start,min(peak for peak in (p,second) if peak is not None),left,rate)
    if bend is not None and abs(bend-left)<=max(2,.05*rate):
        supports=[left,bend]
        seg=proposals.get('seg',{})
        if abs(seg.get('T_pico',-len(raw))-p)<=max(2,.04*rate) and abs(seg.get('T_inicio',-len(raw))-bend)<=max(2,.04*rate):
            supports.append(seg['T_inicio'])
        choice=int(round(np.median(supports)))
        if start<choice<min(p,second or p):left=choice
    limits=terminal(raw,tw,stop,rate,post)
    # The intersection is evidence only. The selected end must be observed.
    votes=[end];review=[]
    for key,x in limits.items():
        if abs(end-x)<=max(2,.04*rate):votes.append(x)
        else:review.append(key)
    for name,row in proposals.items():
        if 'T_fin' not in row:continue
        if abs(row.get('T_pico',p)-p)>max(2,.04*rate) or abs(row['T_fin']-end)>max(2,.04*rate):
            review.append(name)
        elif 'T_pico' in row:votes.append(row['T_fin'])
    # Keep the contour unless independent evidence agrees on a nearby sample.
    if len(votes)>=3 and post is not None and 'retorno' in limits:
        x=int(round(np.median(votes)))
        if max(p,second or p)<x<min(post,stop) and abs(raw[x]-raw[post])<=max(1.5,abs(raw[p]-raw[post])*.16):
            end=x
    seg=proposals.get('seg',{})
    # Combine two different estimates only on the same observed lobe.
    # No new endpoints outside the native search interval or past the TP anchor.
    if all(k in seg for k in ('T_inicio','T_pico','T_fin')):
        a,k,b=(seg['T_'+key] for key in ('inicio','pico','fin'))
        first,last=sorted((p,second or p))
        if start<a<first<=last<b<stop and abs(k-p)<=max(2,.045*rate):
            smooth=gaussian_filter1d(raw,max(.7,.009*rate))
            if abs(a-left)<=.085*rate:
                candidate=int(round((a+left)/2))
                if abs(smooth[first]-smooth[candidate])>=.55*abs(smooth[first]-smooth[left]):
                    left=candidate
            if abs(b-end)<=.075*rate:
                candidate=int(round((b+end)/2))
                if (post is None or candidate<post) and abs(smooth[last]-smooth[candidate])>=.65*abs(smooth[last]-smooth[end]):
                    end=candidate
        elif abs(k-p)>.07*rate:review.append('lóbulos distintos')
    knee=tail_knee(raw,tw,stop,rate,post)
    if knee is not None:
        limits['inflexión']=knee
        # A late contour can include a flat stretch after the first return.
        # Require agreement between the bend and a sustained return or tangent.
        tol=max(2,.024*rate)
        supported=[x for k,x in limits.items() if k!='inflexión' and abs(knee-x)<=tol]
        if supported and abs(knee-end)>tol:
            candidate=int(round(np.median([knee,*supported])))
            if max(p,second or p)<candidate<min(stop,post if post is not None else stop):
                end=candidate
                if abs(knee-tw[2])>max(2,.040*rate):review.append('contorno')
        elif abs(knee-end)>max(2,.040*rate):review.append('inflexión')
    return (left,p,end,second),limits,review
