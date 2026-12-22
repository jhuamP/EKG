"""Full-resolution preparation. No resampling or synthesis of missing ink."""
import cv2
import numpy as np


def ink(im):
    channel = im.max(2)
    bg = cv2.GaussianBlur(channel,(0,0),4)
    return ((channel<196) & ((channel-im.min(2)<32) | (channel<130)) &
            ((cv2.subtract(bg,channel)>16) | (channel<115))).astype(np.uint8)


def steep_pixels(im):
    """Red grid crossings can tint an attenuated stroke. Require a local dark ridge."""
    v=im.max(2)
    background=cv2.dilate(v,np.ones((1,9),np.uint8))
    chroma=v-im.min(2)
    return (v<224)&(cv2.subtract(background,v)>=20)&((chroma<65)|(v<128))


def observed(im,core):
    ch=im.max(2)
    faint=(ch<215)&(cv2.subtract(cv2.GaussianBlur(ch,(0,0),4),ch)>17)&((ch-im.min(2))<38)
    return faint | (core!=0)



def lighting(im):
    # Estimate the white paper envelope on tiles. Only the correction field is resized.
    v=im.max(2)
    h,w=v.shape
    sample=v[::max(1,h//360),::max(1,w//480)]
    field=cv2.GaussianBlur(cv2.dilate(sample,np.ones((11,11),np.uint8)),(0,0),8)
    delta=float(np.ptp(np.percentile(field,[10,90])))
    if delta<22:return None,delta
    correction=np.clip(np.percentile(field,90)-field.astype(float),0,56).astype(np.uint8)
    return cv2.resize(correction,(w,h),interpolation=cv2.INTER_LINEAR),delta


def enhance(im,correction=None):
    if correction is None:correction,_=lighting(im)
    lab=cv2.cvtColor(im,cv2.COLOR_BGR2LAB)
    light=cv2.bilateralFilter(lab[:,:,0],5,18,3)
    if correction is not None:light=cv2.add(light,correction)
    clip=2.3 if np.std(light[::4,::4])<22 else 1.7
    lab[:,:,0]=cv2.createCLAHE(clip,(12,12)).apply(light)
    return cv2.cvtColor(lab,cv2.COLOR_LAB2BGR)


def prepare(im,cal):
    # CLAHE can promote grid noise. Admit weak pixels only beside observed ink.
    core=ink(im)
    correction,delta=lighting(im)
    enhanced=enhance(im,correction)
    hue,sat,value=cv2.split(cv2.cvtColor(im,cv2.COLOR_BGR2HSV))
    # Saturated blue/green notes are suspects only. Never infer handwriting from colour alone.
    colour=(sat>18)&(value>140)
    warm=((hue<26)|(hue>155))&colour
    notes=(sat>90)&(hue>35)&(hue<145)&(value>85)
    gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    residual=cv2.absdiff(gray,cv2.medianBlur(gray,3))
    noise=float(np.percentile(residual[::3,::3],90))
    if correction is not None:
        local=cv2.adaptiveThreshold(value,1,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY_INV,25,max(10,noise*2))
        core &= ((local!=0)|(value<115)).astype(np.uint8)
    contrast=cv2.subtract(cv2.blur(value,(15,15)),value)
    score=cv2.addWeighted(255-value,.55,contrast,.85,0)
    score[notes|warm]//=4
    candidates=(ink(enhanced)!=0)&observed(im,core)
    core[candidates & (cv2.dilate(core,np.ones((3,3),np.uint8))!=0)]=1
    score[~observed(im,core)]=0
    distance=cv2.distanceTransform(core,cv2.DIST_L2,3)
    ridge=distance[(distance>0)&(distance==cv2.dilate(distance,np.ones((3,3),np.uint8)))]
    thickness=round(float(max(1,np.median(ridge)*2-1)),2) if ridge.size else None
    focus=float(cv2.Laplacian(gray,cv2.CV_32F).var())
    warnings=[]
    if focus<35:warnings.append('Posible desenfoque o contraste bajo')
    if min(im.shape[:2])<500 or any(0<(cal.get(a) or 0)<4 for a in 'xy'):
        warnings.append('Resolución limitada para los límites de onda')
    if core.mean()<.001 or core.mean()>.35:warnings.append('Posible pérdida de información o saturación')
    if noise>20:warnings.append('Textura o ruido elevado')
    if notes.mean()>.001:warnings.append('Tinta de color presente. Revise las anotaciones.')
    return {'mask':core,'ink_score':score},dict(resolution=[int(im.shape[1]),int(im.shape[0])],
                              lighting_delta=round(delta,2),corrected=correction is not None,
                              noise_p90=round(noise,2),contrast_sd=round(float(gray.std()),2),
                              stroke_px=thickness,grid_colour='cálida' if warm.mean()>.01 else 'sin confirmar',
                              colour_marks_px=int(notes.sum()),score_type='afinidad de tinta heurística, no probabilidad calibrada',
                              transform=[[1,0,0],[0,1,0]],focus=round(focus,2),
                              ink_fraction=round(float(core.mean()),6),warnings=warnings)


def layer(im,study,mode):
    if mode=='score':return 255-prepare(im,study['cal'])[0]['ink_score']
    if mode=='enhanced':return enhance(im)
    if mode=='grid':
        h,s,v=cv2.split(cv2.cvtColor(im,cv2.COLOR_BGR2HSV))
        warm=((h<26)|(h>155))&(s>12)&(v>135)
        strength=cv2.subtract(cv2.GaussianBlur(v,(0,0),3),v)
        mask=np.where(warm,s,strength)
        result=np.zeros_like(v)
        for axis in 'xy':
            k=study['cal'].get(axis)
            if not k:continue
            size=max(3,round(k*1.6))
            kernel=np.ones((size,1) if axis=='x' else (1,size),np.uint8)
            result=cv2.max(result,cv2.morphologyEx(mask,cv2.MORPH_OPEN,kernel))
        return 255-cv2.multiply(result,5)
    if mode!='mask':raise ValueError('Capa desconocida')
    result=np.full(im.shape[:2],255,np.uint8)
    pixels=observed(im,ink(im))|steep_pixels(im)
    for item in study['leads'].values():
        if item['region'].get('label_warning'):continue
        trace=item.get('trace',{})
        excluded=set(trace.get('unsafe',[]))
        for j,(l,u) in enumerate(zip(trace.get('low',[]),trace.get('high',[]))):
            if l is None or j in excluded:continue
            x=j+trace['x0']
            sl=slice(int(l),int(u)+1)
            result[sl,x][pixels[sl,x]]=0
    return result
