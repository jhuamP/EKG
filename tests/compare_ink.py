"""Offline paired pixel error. CSV requires ECG,x_original,y_visual,derivacion.
Run with paths: CSV image_folder output_directory [scientific_root].
Each image is named <ECG>.png. No network access, no patient IDs in the CSV.
"""
import sys,csv
from pathlib import Path
import cv2
import numpy as np
from ecg.geometry import decode,grid,regions
from ecg.prepare import prepare
from ecg.scientific import ahus_model,signal_map,constrain
from ecg.trace import extract


def compare(table,images,out,root=None):
    rows=list(csv.DictReader(Path(table).open(encoding='utf-8-sig')))
    model=ahus_model(root) if root else None
    out.mkdir(exist_ok=True,parents=True)
    for name in sorted({row['ECG'] for row in rows}):
        im=decode((images/(name+'.png')).read_bytes())
        cal=grid(im)
        prep,_=prepare(im,cal)
        if model is not None:
            prob=signal_map(im,model)
            constrain(prep,prob)
            cv2.imencode('.png',prob)[1].tofile(out/(name+'_score.png'))
        rr,_=regions(im,cal,None,prepared=prep)
        traces={r['lead']:extract(im,r['roi'],r['baseline'],prep,r['lead']) for r in rr}
        for row in rows:
            if row['ECG']!=name:continue
            tr=traces.get(row.get('derivacion','II'))
            value=None
            if tr:
                x=int(row['x_original'])-tr['x0']
                if 0<=x<len(tr['y']) and x not in tr['unsafe']:value=tr['y'][x]
            row.update(y_motor=value,error_y_px=None if value is None else abs(value-float(row['y_visual'])),
                       kx=cal['x'],ky=cal['y'])
    with (out/'pixel.csv').open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,rows[0].keys());writer.writeheader();writer.writerows(rows)


if __name__=='__main__':compare(*map(Path,sys.argv[1:]))
