from .prepare import ink
import itertools
import os
import re
import shutil
import subprocess

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks

LEADS = ('I','II','III','aVR','aVL','aVF','V1','V2','V3','V4','V5','V6')
LAYOUT = [('I','aVR','V1','V4'),('II','aVL','V2','V5'),('III','aVF','V3','V6')]


def decode(data):
    im = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if im is None or min(im.shape[:2]) < 80 or im.shape[0]*im.shape[1] > 40_000_000:
        raise ValueError('Imagen inválida o demasiado grande (máx. 40 MP)')
    return im


def paper(im):
    b, g, r = cv2.split(im)
    warm = (cv2.subtract(r,b)>8) & (r>145) & (g>95)
    yy = np.flatnonzero(warm.mean(1)>.10)
    xx = np.flatnonzero(warm.mean(0)>.10)
    h,w = im.shape[:2]
    if len(yy)>h*.2 and len(xx)>w*.3:
        return [int(xx[0]), int(yy[0]), int(xx[-1])+1, int(yy[-1])+1]
    return [0,0,w,h]


def period(profile):
    p = np.asarray(profile, float)
    p = p - gaussian_filter1d(p, 28)
    if len(p)<60 or p.std()<.15:
        return None
    n = max(4096, 4*len(p))
    amp = abs(np.fft.rfft(p*np.hanning(len(p)), n))
    pk = find_peaks(amp)[0]
    candidates = []
    for i in pk[(pk>=n/25) & (pk<=n/2.5)]:
        j = round(i/5)
        major = max(amp[max(1,j-2):j+3])
        minor = amp[i]
        noise = max(.01, np.median(amp))
        if major > max(2.8*noise, minor*.065) and minor > 8*noise:
            spacing=n/i
            # A harmonic halfway between physical grid lines fails the one-cell lag check.
            lag=int(round(spacing))
            if np.corrcoef(p[:-lag],p[lag:])[0,1]>.24:
                candidates.append((min(minor,major*2)/noise, spacing))
    if not candidates:return None
    peak=max(score for score,_ in candidates)
    return max((c for c in candidates if c[0]>=peak*.90),key=lambda c:c[1])


def line_lattice(profile):
    """Verify consecutive small divisions plus periodic reinforcement every fifth line."""
    p=np.asarray(profile,float)
    d=p-gaussian_filter1d(p,12)
    peaks,_=find_peaks(d,distance=3,prominence=max(3,np.percentile(d,90)*.4))
    if len(peaks)<30:return None
    step=np.median(np.diff(peaks))
    if not 3<=step<=25:return None
    intervals=np.diff(peaks)
    if np.mean(abs(intervals-step)<=1)<.90:return None
    major=peaks[d[peaks]>1.55*np.median(d[peaks])]
    if len(major)<6:return None
    if np.mean(abs(np.diff(major)/5-step)<=1)<.84:return None
    scale=float(np.median(np.diff(major))/5)
    if abs(scale-(peaks[-1]-peaks[0])/(len(peaks)-1))>.25:return None
    # Fit to lattice indices so a missing line does not shorten the scale.
    idx=np.r_[0,np.cumsum(np.rint(np.diff(major)/(5*scale)))]
    fit=np.polyfit(idx,major,1)
    if np.percentile(np.abs(major-np.polyval(fit,idx)),90)>1.5:return None
    return float(fit[0]/5)


def grid(im):
    box = paper(im)
    x,y,right,bottom = box
    b,g,r = cv2.split(im[y:bottom,x:right])
    z = cv2.subtract(r,b)
    if np.percentile(z,90)<5:
        z = 255-cv2.cvtColor(im[y:bottom,x:right],cv2.COLOR_BGR2GRAY)
    h,w = z.shape
    estimates = [[],[]]
    # Local projections retain periodicity on sloping paper. Each tile votes once.
    for top in np.linspace(0,max(0,h-160),4,dtype=int):
        for left in np.linspace(0,max(0,w-192),5,dtype=int):
            tile = z[top:top+160,left:left+192]
            for axis in (0,1):
                candidate = period(tile.mean(axis))
                if candidate:
                    estimates[axis].append(candidate[1])
    cal = {'paper':box,'scores':[],'sources':{},'source':'Consenso local de cuadrícula menor y mayor'}
    for axis,values in zip(('x','y'),estimates):
        groups = [[q for q in values if abs(q/p-1)<.045] for p in values]
        votes = max(groups,key=len,default=[])
        cal[axis] = round(float(np.median(votes)),4) if len(votes)>=max(5,len(values)*.60) else None
        cal['scores'].append(len(votes))
        cal['sources'][axis] = 'Cuadrícula en %d ventanas de 20' % len(votes) if cal[axis] else 'Cuadrícula sin consenso'
    for axis,idx in [('x',0),('y',1)]:
        if cal[axis] is not None:continue
        # Narrow strips keep slanted grid lines in phase over the projection.
        votes=[]
        for top in np.linspace(0,max(0,h-256),4,dtype=int):
            for left in np.linspace(0,max(0,w-256),5,dtype=int):
                tile=z[top:top+(20 if idx==0 else 256),left:left+(256 if idx==0 else 20)]
                cand=period(tile.mean(idx))
                if cand:votes.append(cand[1])
        groups=[[v for v in votes if abs(v/q-1)<.035] for q in votes]
        agree=max(groups,key=len,default=[])
        if len(agree)>=max(9,len(votes)*.75):
            cal[axis]=round(float(np.median(agree)),4)
            cal['scores'][idx]=len(agree)
            cal['sources'][axis]='Cuadrícula en %d franjas estrechas de 20' % len(agree)
    # Strong major rules can dominate the correlation at the minor lag.
    for idx,axis in enumerate('xy'):
        if cal[axis] is not None:continue
        for plane in (cv2.absdiff(r,b),255-g):
            candidates=[line_lattice(a.mean(idx)) for a in np.array_split(plane,6,axis=idx)]
            values=[v for v in candidates if v is not None]
            if len(values)>=4 and np.ptp(values)<.025*np.median(values):
                cal[axis]=round(float(np.median(values)),4)
                cal['scores'][idx]=len(values)
                cal['sources'][axis]=f'Intervalos 1:5 en {len(values)} franjas de 6'
                break
    cal["grid_px"]={a:{"1mm":cal[a],"5mm":5*cal[a] if cal[a] else None} for a in "xy"}
    return cal


def components(mask, min_width):
    joined = mask
    n,labels,stats,_ = cv2.connectedComponentsWithStats(joined)
    strokes = []
    for i in range(1,n):
        x,y,w,h,_ = map(int,stats[i])
        if w<min_width or h>max(3*w,50):
            continue
        cut = (labels[y:y+h,x:x+w]==i) & (mask[y:y+h,x:x+w]!=0)
        # A trace crosses most columns once. Dense glyph groups have multiple runs.
        runs = cut[0].astype(int)+((~cut[:-1]) & cut[1:]).sum(0)
        if np.mean(runs>1)>.32 or np.mean(runs>0)<.58:
            continue
        yy,xx=np.nonzero(cut)
        if len(xx)==0:
            continue
        hist=np.bincount(yy,minlength=h)
        center = y+int(np.argmax(gaussian_filter1d(hist.astype(float),2)))
        strokes.append((i,int(x+xx.min()),int(x+xx.max()+1),center,int(y+yy.min()),int(y+yy.max()+1)))
    return labels,strokes


def label_starts(mask, baseline, start, end, spacing):
    # Look for small printed glyph groups aligned with column transitions beneath/above the baseline.
    length = (end-start)/4
    anchors = []
    for j in (1,2,3):
        expected = start+j*length
        radius = max(7,int(length*.095))
        x0=max(0,int(expected)-radius)
        x1=min(mask.shape[1],int(expected)+radius)
        candidates=[]
        for side in (-1,1):
            a,b=sorted((baseline+side*spacing*.16,baseline+side*spacing*.47))
            top=max(0,int(a)); bottom=min(mask.shape[0],int(b))
            if bottom<=top or x1<=x0:
                continue
            _,_,stats,_=cv2.connectedComponentsWithStats(mask[top:bottom,x0:x1])
            for x,y,w,h,area in stats[1:]:
                if 2<=w<=spacing*.18 and spacing*.047<h<spacing*.17 and area>=6:
                    candidates.append(int(x+x0))
        anchors.append(candidates)
    return anchors


def tesseract_path():
    exe=shutil.which('tesseract') or os.path.join(os.environ.get('ProgramFiles',r'C:\Program Files'),'Tesseract-OCR','tesseract.exe')
    return exe if os.path.isfile(exe) else None


def read_lead_labels(im, regions, step, slope):
    exe=tesseract_path()
    if not exe:return {}
    candidates=[r for r in regions if r['lead'] in LEADS]
    if not candidates:return {}
    # Isolate glyphs next to each column origin. OCR receives local patches only.
    tiles=[]
    for reg in candidates:
        a,_,b,_=reg['roi']
        cy=reg['baseline']-slope*(b-a)/2
        patch=np.full((48,128),255,np.uint8)
        x=max(0,int(a-step*.075));y=max(0,int(cy+step*.15))
        crop=im[y:min(im.shape[0],int(cy+step*.46)),x:min(im.shape[1],int(a+step*.32))]
        if crop.size:
            ch=crop.max(2)
            gray=255-cv2.normalize(cv2.subtract(cv2.GaussianBlur(ch,(0,0),4),ch),None,0,255,cv2.NORM_MINMAX)
            patch[4:44,4:124]=cv2.resize(gray,(120,40))
        tiles.append(patch)
    try:
        out=subprocess.run([exe,'stdin','stdout','--psm','6','tsv'],input=cv2.imencode('.png',np.vstack(tiles))[1].tobytes(),capture_output=True,timeout=6)
    except (OSError,subprocess.TimeoutExpired):return {}
    names={v.lower():v for v in LEADS}
    recognized={}
    for line in out.stdout.decode(errors='ignore').splitlines():
        parts=line.split('\t')
        if len(parts)!=12 or parts[0]!='5':continue
        token=parts[11].strip().lower()
        index=(int(parts[7])+int(parts[9])//2)//48
        if index<len(candidates) and token in names and float(parts[10])>=70:
            recognized[candidates[index]['lead']]=names[token]
    return recognized


def regions(im,cal,speed,layout='3x4',prepared=None,read_labels=False):
    mask=prepared["mask"] if prepared is not None and "mask" in prepared else ink(im)
    labels,strokes=components(mask,max(14,round(im.shape[1]/145)))
    if prepared is not None:
        prepared.update(mask=mask,labels=labels)
    x0,y0,x1,y1=cal['paper']
    width,height=x1-x0,y1-y0
    plausible=[s for s in strokes if y0<=s[3]<y1 and s[5]-s[4]>=4 and s[2]-s[1]<width*1.02]
    if len(plausible)<3:
        return [],'Faltan trazos horizontales conectados para localizar las filas.'
    mid=(x0+x1)/2
    X=np.array([(s[1]+s[2])/2-mid for s in plausible])
    Y=np.array([s[3] for s in plausible]); weights=np.array([min(s[2]-s[1],width/3) for s in plausible])
    best=None
    for slope in np.linspace(-.12,.12,49):
        rows=np.clip(np.rint(Y-slope*X).astype(int),0,im.shape[0]-1)
        proj=gaussian_filter1d(np.bincount(rows,weights,minlength=im.shape[0]),max(2,height*.013))
        peaks=find_peaks(proj,distance=max(10,int(height*.095)),prominence=max(.4,proj.max()*.065))[0]
        # Dense sheets require a full set of nearly equidistant, long strokes.
        dense=find_peaks(proj,distance=max(8,int(height*.045)),prominence=max(.5,proj.max()*.12))[0]
        for count in (12,6):
            for i in range(len(dense)-count+1):
                seq=dense[i:i+count]
                d=np.diff(seq);step=float(np.median(d))
                if not .55*height<count*step<1.18*height or max(abs(d/step-1))>.19:continue
                if any(weights[np.abs(rows-y)<step*.3].sum()<width*.28 for y in seq):continue
                score=sum(proj[seq])*(1-.6*np.std(d)/step)/(1+abs(slope)*.9)
                if best is None or score>best[0]:best=score,slope,tuple(seq),step
        for n in (3,4):
            for seq in itertools.combinations(peaks,n):
                d=np.diff(seq); step=float(np.median(d))
                if not .10*height<step<.39*height or max(abs(d/step-1))>.32:
                    continue
                score=sum(proj[list(seq)])*(1-.6*np.std(d)/step)/(1+abs(slope)*.9)
                if best is None or score>best[0]:
                    best=(score,slope,seq,step)
    if best is None:
        return [],'Las filas de señal no forman una distribución verificable. Delimite una región.'
    _,slope,rows,step=best
    if prepared is not None:prepared['footer']=(mid,slope,rows[-1],step)
    rowdata=[]
    for cy in rows:
        selected=[s for s in plausible if abs(s[3]-slope*((s[1]+s[2])/2-mid)-cy)<step*.34]
        if not selected:
            return [],'Fila sin trayectoria continua.'
        # Restrict to the principal horizontal group. Isolated calibration pulses and text lie outside.
        groups=[]
        for s in sorted(selected,key=lambda s:s[1]):
            if not groups or s[1]-max(q[2] for q in groups[-1])>max(20,width*.035):
                groups.append([])
            groups[-1].append(s)
        group=max(groups,key=lambda g:sum(q[2]-q[1] for q in g))
        start=min(q[1] for q in group);end=max(q[2] for q in group)
        rowdata.append((cy,group,start,end))
    spans=np.array([[a,b] for _,_,a,b in rowdata])
    start,end=np.median(spans,axis=0)
    if end-start<width*.34:
        return [],'Extensión horizontal insuficiente para identificar las columnas.'
    anchors=[label_starts(mask,int(cy),start,end,step) for cy,_,_,_ in rowdata[:3]]
    cuts=[]
    for j in range(3):
        expected=start+(end-start)*(j+1)/4
        choices=[x for row in anchors for x in row[j]]
        # A column transition requires aligned glyphs on multiple independent rows.
        support=[(sum(any(abs(x-y)<5 for y in row[j]) for row in anchors),-abs(x-expected),x) for x in choices]
        vote=max(support,default=(0,0,0))
        cuts.append((vote[2] if vote[0]>=2 else round(expected),vote[0]>=2))
    template='12×1' if len(rows)==12 else '6×2' if len(rows)==6 else '3×4'
    rr=[]
    for i,(cy,group,left,right) in enumerate(rowdata):
        names=LAYOUT[i] if i<3 else ('II ritmo',)
        used=cuts if i<3 else []
        if len(rows)==6:
            names=(LEADS[i],LEADS[i+6]);used=[cuts[1]]
        elif len(rows)==12:
            names=(LEADS[i],);used=[]
        edges=[left]+[c[0] for c in used]+[right]
        for j,lead in enumerate(names):
            a,b=edges[j:j+2]
            chosen=[s for s in group if s[1]<b and s[2]>a]
            if not chosen or b-a<16:
                continue
            a=max(a,min(s[1] for s in chosen)); b=min(b,max(s[2] for s in chosen))
            if b-a<16: continue
            top=max(0,int(min(s[4] for s in chosen)-step*.42));bottom=min(im.shape[0],int(max(s[5] for s in chosen)+step*.42))
            if bottom-top<10:continue
            base=int(round(cy+slope*((a+b)/2-mid)))
            region={'lead':lead,'roi':[int(a),top,int(b),bottom],'baseline':base,'source':'Filas de tinta y plantilla '+template+'; identidad propuesta','label_anchor':bool(j and used[j-1][1])}
            if prepared is not None:
                prepared[lead]=[s[0] for s in chosen]
            rr.append(region)
    if read_labels:
        recognized=read_lead_labels(im,rr,step,slope)
        # Keep a coherent one-to-one assignment. A conflicting unpaired label needs review.
        targets=[recognized.get(r['lead'],r['lead']) for r in rr]
        bijection=len(set(targets))==len(targets) and set(targets)=={r['lead'] for r in rr}
        saved={} if prepared is None else dict(prepared)
        for region,target in zip(rr,targets):
            source=region['lead']
            if source not in recognized:continue
            if target==source or bijection:
                region['lead']=target
                region['source']='Etiqueta impresa reconocida por OCR; verificar'
                if prepared is not None:prepared[target]=saved[source]
            else:
                region['label_warning']='Etiqueta OCR '+target+' en conflicto con la plantilla. Confirme la identidad.'
    return rr,'Distribución '+template+' propuesta por continuidad y alineación. Confirme las etiquetas en el original.'


def settings_ocr(im,box=None,footer=None):
    exe=tesseract_path()
    if not exe:
        return {},'Tesseract local no disponible · sin lectura de velocidad (mm/s) ni ganancia (mm/mV)'
    x,y,r,b=box or paper(im); h=b-y
    votes={'speed':set(),'gain':set()}
    pats={'speed':r'(?<![\w.,])(12[.,]5|25|50|100)\s*m[mn]\s*[/|:]?[^a-z0-9\s]{0,2}\s*s(?:ec)?\b',
          'gain':r'(?<![\w.,])(2[.,]5|5|10|20)\s*m[mn]\s*[/|:\-]?\s*mv{1,2}\b'}
    def collect(txt):
        txt=re.sub(r'(?<!\w)[il1][o0](?=\s*m)','10',txt,flags=re.I)
        for key,pat in pats.items():
            votes[key].update(float(v.replace(',','.')) for v in re.findall(pat,txt,re.I))
    crops=[im[max(0,b-int(h*.12)):min(im.shape[0],b+int(h*.008)),x:r]]
    if footer is not None:
        mid,slope,cy,step=footer
        # Rectification is for OCR only. Every landmark stays in original coordinates.
        xx=np.arange(x,r,dtype=np.float32)
        yy=np.arange(int(.42*step),int(1.18*step),dtype=np.float32)
        mx,my=np.meshgrid(xx,yy)
        band=cv2.remap(im,mx,(my+cy+slope*(mx-mid)).astype(np.float32),cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=(255,255,255))
        # Find a line of small characters, removing long strokes from rhythm/paper edges.
        bm=ink(band)
        _,labels,stats,_=cv2.connectedComponentsWithStats(bm)
        eligible=(stats[:,2]<step*.22)&(stats[:,3]>step*.035)&(stats[:,3]<step*.19)
        eligible[0]=False
        profile=gaussian_filter1d(eligible[labels].sum(1).astype(float),max(2,step*.026))
        if profile.max()>4:
            center=int(np.argmax(profile));dy=max(9,int(step*.12))
            line=band[max(0,center-dy):center+dy+1]
            crops.append(line)
            crops.append(line[:,:max(80,int(line.shape[1]*.62))])
            # Regroup printed words separated by whitespace for narrow typefaces.
            boxes=sorted((int(zx),int(zx+zw)) for zx,zy,zw,zh,area in stats[1:]
                         if step*.034<zh<step*.19 and zw<step*.22 and zy<=center+2 and zy+zh>=center-2)
            words=[]
            for a,bx in boxes:
                if not words or a-words[-1][1]>max(4,step*.06):
                    words.append([a,bx])
                else:words[-1][1]=max(words[-1][1],bx)
            patches=[line[:,max(0,a-4):bx+4] for a,bx in words if step*.20<bx-a<step*2.3]
            if patches:
                height=line.shape[0];width=max(p.shape[1] for p in patches)+10
                block=np.full((len(patches)*(height+8),width,3),255,np.uint8)
                for i,piece in enumerate(patches):block[i*(height+8)+4:i*(height+8)+4+height,5:5+piece.shape[1]]=piece
                crops.append(block)
    crops.append(im[max(0,y-int(h*.04)):min(b,y+int(h*.16)),x:r])
    try:
        for crop in crops:
            # The scan can have a wide white margin below the actual paper.
            for mode in (0,1,2):
                chan=crop.max(2)
                if mode in (0,1):
                    src=cv2.normalize(cv2.subtract(cv2.GaussianBlur(chan,(0,0),5),chan),None,0,255,cv2.NORM_MINMAX)
                    src=255-src
                else:
                    src=255-255*ink(crop)
                src=cv2.resize(src,None,fx=3,fy=1.65,interpolation=cv2.INTER_LINEAR if mode==0 else cv2.INTER_CUBIC)
                proc=subprocess.run([exe,'stdin','stdout','--psm','6'],input=cv2.imencode('.png',src)[1].tobytes(),capture_output=True,timeout=10)
                if proc.returncode:
                    continue
                txt=proc.stdout.decode(errors='ignore').lower()
                collect(txt)
                if all(len(v)==1 for v in votes.values()):break
            if all(len(v)==1 for v in votes.values()):break
        if footer is not None and any(not values for values in votes.values()):
            # Retry only short footer lines. Keep the printed character aspect ratio.
            for crop in crops[1:-1]:
                if crop.shape[1] < 4*crop.shape[0]:
                    continue
                gray=crop.max(2)
                for interpolation in (cv2.INTER_CUBIC,cv2.INTER_LANCZOS4):
                    src=cv2.resize(gray,None,fx=3,fy=3,interpolation=interpolation)
                    _,src=cv2.threshold(src,0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)
                    proc=subprocess.run([exe,'stdin','stdout','--psm','7'],input=cv2.imencode('.png',src)[1].tobytes(),capture_output=True,timeout=10)
                    if proc.returncode:continue
                    txt=proc.stdout.decode(errors='ignore').lower()
                    collect(txt)
                if all(len(values)==1 for values in votes.values()):break
    except (OSError,subprocess.TimeoutExpired):
        note='OCR interrumpido'
    else:
        note='OCR local de franjas impresas'
    out={k:next(iter(v)) for k,v in votes.items() if len(v)==1}
    for k,title in [('speed','velocidad (mm/s)'),('gain','ganancia (mm/mV)')]:
        if k not in out:note+=' · '+title+(' ambigua' if votes[k] else ' ilegible')
    return out,note

