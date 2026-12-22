import numpy as np
import cv2
from .geometry import components
from .prepare import ink, observed as ink_pixels, steep_pixels


def recover_steep(crop,mask,blocked):
    # No morphological closing. Every recovery is a continuous component of
    # dark samples with observed supports and a vertical extent of at least 6 px.
    weak=steep_pixels(crop)&~blocked
    local=cv2.boxFilter(mask.astype(np.uint8),cv2.CV_16U,(3,11),normalize=False)
    steep=cv2.morphologyEx(weak.astype(np.uint8),cv2.MORPH_OPEN,np.ones((5,1),np.uint8))
    near=cv2.dilate(steep,np.ones((9,3),np.uint8))>0
    candidate=near & (mask | (weak & (local>=1)))
    n,labels,stats,_=cv2.connectedComponentsWithStats(candidate.astype(np.uint8))
    support=np.bincount(labels[mask],minlength=n)
    good=(stats[:,cv2.CC_STAT_HEIGHT]>=6)&(support>=3)
    good[0]=False
    return good[labels]&~mask


def extract(im,roi,baseline=None,prepared=None,lead=None):
    x1,y1,x2,y2=map(int,roi)
    h,w=im.shape[:2]
    if not 0<=x1<x2<=w or not 0<=y1<y2<=h or x2-x1<15 or y2-y1<10:
        raise ValueError('Región fuera de imagen o demasiado pequeña')
    crop=im[y1:y2,x1:x2]
    if prepared is not None and lead in prepared:
        labels=prepared['labels'][y1:y2,x1:x2]
        support=np.isin(labels,prepared[lead])
        core=prepared['mask'][y1:y2,x1:x2]
    else:
        core=ink(crop)
        labels,strokes=components(core,max(12,min(40,core.shape[1]//12)))
        if baseline is None:
            baseline=y1+(max(strokes,key=lambda s:s[2]-s[1])[3] if strokes else core.shape[0]//2)
        strokes=[s for s in strokes if abs(s[3]-(baseline-y1))<core.shape[0]*.38]
        support=np.isin(labels,[s[0] for s in strokes])
    # Recover faint pixels only in the immediate neighbourhood of a supported stroke.
    observed=ink_pixels(crop,core)
    joined=cv2.dilate(core,np.ones((5,3),np.uint8))
    count,groups,stats,_=cv2.connectedComponentsWithStats(joined)
    accepted=np.zeros(count,dtype=bool)
    for i in np.unique(groups[support]):
        if not i:continue
        x,y,width,height,area=stats[i]
        sl=np.s_[y:y+height,x:x+width]
        pixels=groups[sl]==i
        pixels &= core[sl].astype(bool)
        runs=pixels[0].astype(int)+((~pixels[:-1])&pixels[1:]).sum(0)
        # Ambiguous connected branches keep only their original supported pixels.
        if np.mean(runs>1)<.31 and np.sum(support[sl]&pixels)>pixels.sum()*.19:
            accepted[i]=True
    # Do not follow a different component through a neighbouring row.
    connected=cv2.dilate(support.astype(np.uint8),np.ones((5,3),np.uint8))!=0
    mask=observed & (support | (accepted[groups] & (connected | (core!=0))))
    blocked=np.zeros_like(mask)
    if prepared is not None and lead in prepared:
        foreign=(labels>0)&~support
        for other,ids in prepared.items():
            if other!=lead and isinstance(ids,list) and ids:
                blocked |= foreign & np.isin(labels,ids)
    mask[blocked]=False
    recovered=recover_steep(crop,mask,blocked)
    mask |= recovered
    confidence=prepared.get('ink_score') if prepared is not None else None
    confidence=confidence[y1:y2,x1:x2] if confidence is not None else 255-crop.max(2)
    H,W=mask.shape
    base=float(np.clip(baseline-y1,0,H-1))
    runs=[]; cols=[]; costs=[]; backs=[]
    for x in range(W):
        edges=np.diff(np.r_[False,mask[:,x],False].astype(int))
        lo=np.flatnonzero(edges==1); hi=np.flatnonzero(edges==-1)-1
        if not len(lo):continue
        # Printing can break a steep stroke into several runs within a single column.
        # A broken vertical stroke needs support in an adjacent column.
        gaps=lo[1:]-hi[:-1]
        split=gaps>4
        for k in np.flatnonzero(~split):
            neighbours=mask[hi[k]:lo[k+1]+1,max(0,x-1):x+2]
            split[k]=not neighbours.all(0).any()
        breaks=np.flatnonzero(split)+1
        lo=lo[np.r_[0,breaks]];hi=hi[np.r_[breaks-1,len(hi)-1]]
        mid=(lo+hi)/2
        node=abs(mid-base)*.015
        if len(mid)>1:
            node=node+np.array([1-confidence[a:b+1,x].max()/255 for a,b in zip(lo,hi)])
        if not cols or x-cols[-1]>3:
            cost=node
            back=np.full(len(mid),-1)
        else:
            pl,ph,pm=runs[-1]
            distance=np.maximum(0,np.maximum(lo[:,None]-ph,pl-hi[:,None]))
            path=costs[-1]+distance+abs(mid[:,None]-pm)*.025
            back=path.argmin(1)
            cost=node+path[np.arange(len(mid)),back]
            cost-=cost.min()
        cols.append(x);runs.append((lo,hi,mid));backs.append(back);costs.append(cost)
    y=np.full(W,np.nan);low=y.copy();high=y.copy()
    i=len(cols)-1
    while i>=0:
        j=int(np.argmin(costs[i]))
        while i>=0 and j>=0:
            x=cols[i];lo,hi,mid=runs[i];l,u=lo[j],hi[j]
            low[x]=l+y1; high[x]=u+y1
            center=mid[j]
            if 0<u-l<=3 and mask[l:u+1,x].all():
                weights=confidence[l:u+1,x].astype(float)
                if weights.min()>0 and weights.max()>=45:
                    center=float(l+weights.dot(np.arange(len(weights)))/weights.sum())
            if not mask[int(center),x] or not mask[int(np.ceil(center)),x]:
                ys=np.flatnonzero(mask[l:u+1,x])+l
                center=ys[np.argmin(abs(ys-center))]
            y[x]=center+y1
            j=int(backs[i][j]);i-=1
    # Keep the observed envelope at turning points of steep deflections.
    for x in range(1,W-1):
        if not np.isfinite(y[x]) or high[x]-low[x]<=3:continue
        a=max(0,x-2); b=min(W,x+3)
        if low[x]==np.nanmin(low[a:b]) and abs(low[x]-baseline)>=abs(high[x]-baseline):
            y[x]=low[x]
        elif high[x]==np.nanmax(high[a:b]):
            y[x]=high[x]
    ok=np.isfinite(y)
    unsafe=ok & ((low<=y1)|(high>=y2-1))
    # Disjoint neighbouring runs indicate a jump to unrelated ink. Break the path there.
    jumps=np.flatnonzero(np.maximum(low[1:]-high[:-1],low[:-1]-high[1:])>max(4,H*.085))+1
    unsafe[jumps]=True
    y[jumps]=np.nan;low[jumps]=np.nan;high[jumps]=np.nan
    recovered_x=[int(x) for x in np.flatnonzero(recovered.any(0)&np.isfinite(y))
                 if recovered[int(low[x])-y1:int(high[x])-y1+1,x].any()]
    coverage=float(np.isfinite(y).mean())
    warnings=[]
    if coverage<.80:warnings.append('Tinta discontinua')
    if unsafe.any():warnings.append('Región truncada o salto de tinta; se excluyeron puntos dudosos')
    if not ok.any():warnings.append('Sin trayectoria de tinta identificable')
    def arr(a):
        return [round(float(v),3) if np.isfinite(v) else None for v in a]
    return {'x0':x1,'y':arr(y),'low':arr(low),'high':arr(high),'coverage':round(coverage,4),
            'recovered_columns':recovered_x,'missing_columns':int((~np.isfinite(y)).sum()),'unsafe':np.flatnonzero(unsafe).tolist(),'edge_hits':int(unsafe.sum()),
            'warnings':warnings,'baseline':float(baseline)}

