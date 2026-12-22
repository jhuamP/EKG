"""Optional research adapters. Load only reviewed sources and weights, never uploaded code."""
from pathlib import Path
import hashlib
import numpy as np

AHUS='345f44e3f94769be6c7eef43d30ec71a887d5fca'
JOUNG='b70ccdbdf92d745fed5f1565effb404ebd690da0'


def checked(path,digest):
    buf=Path(path).read_bytes()
    if hashlib.sha256(buf).hexdigest()!=digest:
        raise ValueError('Hash incorrecto para '+Path(path).name)
    return buf


def architecture(path,digest,name):
    scope={'__name__':'research_adapter'}
    exec(compile(checked(path,digest),str(path),'exec'),scope)
    return scope[name]


def ahus_model(root,device='cpu'):
    import io,torch
    net=architecture(Path(root)/('Open-ECG-Digitizer-'+AHUS)/'src/model/unet.py',
        '549a06ed70eb1bc04a833c3fc0ec71f3cb46ba3e9fe6ad08262fd9dcd87b55a2','UNet')
    model=net(3,4,2,[32,64,128,256,320,320,320,320])
    buf=checked(Path(root)/'weights/unet_weights_07072025.pt',
        '17fe7071ef270102631306127262fc08c250d79d4e3aeb572ab1719dd34d320b')
    state=torch.load(io.BytesIO(buf),map_location='cpu',weights_only=True)
    if isinstance(state,tuple):state=state[0]
    model.load_state_dict({k.replace('_orig_mod.',''):v for k,v in state.items()})
    return model.eval().to(device)


def signal_map(im,model):
    """Ahus segmentation only. Native pixel tiles with context. No spatial warp."""
    import torch
    h,w=im.shape[:2]
    if min(h,w)<256:raise ValueError('Imagen pequeña para U-Net')
    lo=float(im.min());span=float(im.max())-lo
    if not span:raise ValueError('Imagen uniforme')
    result=np.zeros((h,w),np.uint8)
    with torch.inference_mode():
        for y in range(0,h,640):
            for x in range(0,w,640):
                a=max(0,min(y-96,h-512));b=max(0,min(x-96,w-512))
                patch=im[a:y+736,b:x+736,::-1].copy()
                t=torch.from_numpy(patch).permute(2,0,1).float()[None]
                pred=model(((t-lo)/span).to(next(model.parameters()).device))
                prob=pred.softmax(1)[0,2].cpu().numpy()
                result[y:y+640,x:x+640]=np.rint(255*prob[y-a:y-a+640,x-b:x-b+640]).astype(np.uint8)
    return result


def constrain(prepared,prob):
    if prob.shape!=prepared['mask'].shape:raise ValueError('Dimensiones de máscara incompatibles')
    prepared['mask']&=(prob>64).astype(np.uint8)
    prepared['ink_score']=prob

def joung_net(root):
    cls=architecture(Path(root)/('ecg-segmentation-'+JOUNG)/'model.py',
        '62bd16d7be025df78a6688eaa4a70ae6003b5f610f09460f7570d5c52c376c28','ECGUNet')
    return cls(n_channels=8)


def standardize_500(x):
    from scipy.ndimage import gaussian_filter1d
    band=x-gaussian_filter1d(x,90,mode='nearest')
    return np.clip(band/max(1e-8,np.std(band)), -8,8).astype(np.float32)
