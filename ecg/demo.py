"""Ejemplo sintético para el visor compartido y las pruebas geométricas."""
import hashlib
import cv2
import numpy as np

def sample_image():
    h,w=600,1400;im=np.full((h,w,3),255,np.uint8)
    for x in range(0,w,5):cv2.line(im,(x,0),(x,h-1),(180,190,245) if x%25==0 else (224,229,250),1)
    for y in range(0,h,5):cv2.line(im,(0,y),(w-1,y),(180,190,245) if y%25==0 else (224,229,250),1)
    x=np.arange(1250);t=x/125;v=np.zeros_like(t)
    for ctr in np.arange(.5,10,.78):
        v+=.15*np.exp(-.5*((t-ctr+.19)/.032)**2)+.85*np.exp(-.5*((t-ctr)/.017)**2)-.45*np.exp(-.5*((t-ctr-.035)/.014)**2)+.28*np.exp(-.5*((t-ctr-.25)/.055)**2)
    for base in [105,225,345,465]:cv2.polylines(im,[np.c_[x+75,base-v*50].astype(np.int32)],False,(18,18,18),1)
    return im

def seed(root):
    from .pipeline import analyze, save
    data=cv2.imencode('.png',sample_image())[1].tobytes()
    if (root/hashlib.sha256(data).hexdigest()/'result.json').exists():
        return
    study=analyze(data,'ECG sintético de demostración',{'speed':25,'gain':10,'ocr':False})
    save(root,study,data)
