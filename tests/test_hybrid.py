import cv2
import numpy as np
import pytest
from ecg.prepare import prepare,layer
from ecg.geometry import regions,line_lattice
from ecg.scientific import constrain
from ecg.trace import extract


def test_uneven_lighting_no_warp():
    im=np.repeat(np.tile(np.linspace(146,255,600,dtype=np.uint8),(200,1))[:,:,None],3,2)
    cv2.line(im,(5,104),(589,95),(45,45,45),2)
    saved=im.copy()
    prep,q=prepare(im,{})
    assert q['corrected'] and q['transform']==[[1,0,0],[0,1,0]]
    assert np.array_equal(im,saved) and prep['ink_score'].shape==saved.shape[:2]
    assert layer(im,{},'enhanced').shape==saved.shape
    assert prep['mask'][104,5] and prep['mask'][95,589]
    constrain(prep,np.zeros(im.shape[:2],np.uint8))
    assert not prep['mask'].any()
    with pytest.raises(ValueError):constrain(prep,np.zeros((50,60)))


def test_both_grid_scales_required():
    z=np.zeros(700);z[4::8]=24
    assert line_lattice(z) is None
    z[4::40]=190
    assert line_lattice(z)==pytest.approx(8)


@pytest.mark.parametrize('n',[6,12])
def test_layout(n):
    h,w=n*90+60,1200
    im=np.full((h,w,3),255,np.uint8)
    for j in range(n):
        y=60+j*90
        pts=np.array([(x,int(y+12*np.sin(x/15))) for x in range(50,w-50)])
        cv2.polylines(im,[pts],False,(5,5,5),2)
    rr,_=regions(im,{'paper':[0,0,w,h]},None)
    assert len({r['lead'] for r in rr})==12
    assert len({r['baseline'] for r in rr})==n


def test_no_bridge_to_isolated_ink():
    im=np.full((100,360,3),255,np.uint8)
    im[51,10:350]=0
    im[47,110:145]=0
    tr=extract(im,(0,0,360,100),51)
    assert tr['y'][128]==51 and tr['low'][128]==51


def test_saved_correction_after_restart(tmp_path):
    import sys, os, subprocess, json
    from pathlib import Path
    from ecg.pipeline import analyze,save,revise
    from test_core import fixture
    data=cv2.imencode('.png',fixture())[1].tobytes()
    study=analyze(data,'Prueba',dict(speed=25,gain=10,ocr=False))
    lead=study['leads']['II']
    i=next(i for i,b in enumerate(lead['beats']) if b['values']['QTcF_ms'] is not None)
    beat=lead['beats'][i]
    trace=lead['trace']
    x=beat['marks']['T_fin'][0]-1
    marks={**beat['marks'],'T_fin':[x,trace['y'][x-trace['x0']]]}
    revise(study,'II',i,marks)
    save(tmp_path,study,data)
    code="""import json,sys
from pathlib import Path
import server
server.DATA=Path(sys.argv[1])
saved=server.load(sys.argv[2])
b=saved['leads']['II']['beats'][int(sys.argv[3])]
print(json.dumps([b['marks']['T_fin'],b['automatic']['marks']['T_fin'],b['values']['QTcF_ms'],b['automatic']['values']['QTcF_ms']]))"""
    env=dict(os.environ,PYTHONPATH=os.pathsep.join(sys.path))
    vals=json.loads(subprocess.check_output([sys.executable,'-B','-c',code,str(tmp_path),study['id'],str(i)],env=env))
    assert vals[0]==marks['T_fin'] and vals[1]==beat['marks']['T_fin']
    assert vals[2]<vals[3] and vals[3]==beat['values']['QTcF_ms']


def test_last_lobe_and_stable_return():
    from ecg.hybrid import terminal
    t=np.arange(210)
    for sign in (1,-1):
        y=sign*(12*np.exp(-.5*((t-64)/9)**2)-8*np.exp(-.5*((t-93)/7)**2))
        out=terminal(y,(39,64,114,93),155,250,140)
        assert 93<out['tangente']<=out['retorno']<140
        assert terminal(y,(39,64,114,93),155,250,None)=={}


def test_ink_crossing_needs_dark_support_and_no_foreign_lead():
    from ecg.trace import recover_steep
    image=np.full((50,60,3),255,np.uint8)
    mask=np.zeros((50,60),bool)
    image[6:41,32]=[124,150,170]
    mask[6:12,32]=True
    mask[35:41,32]=True
    blocked=np.zeros_like(mask)
    blocked[34,32]=True
    image[16,32]=255
    image[4:44,45]=[190,190,255]
    weak=recover_steep(image,mask,blocked)
    assert weak[14,32] and not weak[16,32] and not weak[34,32]
    assert not weak[:,45].any() and not weak[20:30,32].any()


def test_rr_matching_requires_concordant_apices():
    from ecg.hybrid import ventricular_match
    x=np.arange(350)
    shape=lambda k:24*np.exp(-.5*((x-k)/3)**2)
    sig=shape(60)+shape(190)
    assert ventricular_match(sig,60,190,150,[])
    assert not ventricular_match(sig,60,190,150,[{'QRS_inicio':40,'QRS_fin':72}])
    assert not ventricular_match(shape(60)-shape(190),60,190,150,[])
    assert not ventricular_match(sig,60,348,150,[])
    sig[188]=np.nan
    assert not ventricular_match(sig,60,190,150,[])


def test_intermediate_ventricular_evidence_blocks_rr_only(monkeypatch):
    from ecg import measure
    x=np.arange(500)
    y=40*np.exp(-.5*((x-80)/3)**2)+40*np.exp(-.5*((x-340)/3)**2)
    y+=6*np.exp(-.5*((x-210)/2)**2)
    t={'x0':42,'y':(100-y).tolist()}
    def get():return measure.delineate(t,{'x':6,'y':6},25,10,method='hybrid')[0]
    monkeypatch.setattr(measure,'candidates',lambda *args:({},{}))
    original=get()
    assert original['values']['RR_ms']==pytest.approx(260*1000/150)
    row={'V':210,'QRS_inicio':203,'QRS_fin':217}
    monkeypatch.setattr(measure,'candidates',lambda *args:({'seg':[row]},{}))
    revised=get()
    assert revised['values']['RR_ms'] is None and revised['values']['FC'] is None
    assert revised['values']['QRS_ms']==original['values']['QRS_ms']
    assert 'entre las referencias' in revised['evidence']['RR_ms']['reason']


@pytest.mark.parametrize('sign',[1,-1])
def test_terminal_refinement_preserves_last_lobe_and_tp(sign):
    from ecg.hybrid import refine
    x=np.arange(250)
    raw=sign*(15*np.exp(-.5*((x-92)/10)**2)-9*np.exp(-.5*((x-125)/7)**2))
    tw=(70,92,145,125)
    seg={'T_inicio':60,'T_pico':93,'T_fin':158}
    a,_,_=refine(raw,tw,45,170,250,150,{'seg':seg})
    assert 45<a[0]<a[1]==92 and 125<a[2]<150 and a[3]==125
    seg['T_pico']=137
    b,_,disagree=refine(raw,tw,45,170,250,150,{'seg':seg})
    assert 'lóbulos distintos' in disagree and b[1]==92


def test_fragment_before_broad_peak_is_not_a_second_ventricular_reference():
    from ecg.measure import delineate
    x=np.arange(170)
    signal=20*np.exp(-.5*((x-38)/4.2)**2)
    signal[:7]=-20
    signal[0]=0
    y=[None]+(100-signal).tolist()
    trace={'x0':300,'y':y,'low':y,'high':y}
    assert not delineate(trace,{'x':6,'y':6},25,10)
    assert any('cortado' in w for w in trace['warnings'])
    # A later, clearly distinct sharp complex must remain eligible.
    y[110:125]=(100-50*np.exp(-.5*((np.arange(15)-7)/2)**2)).tolist()
    beats=delineate(trace,{'x':300/50,'y':6},25,10)
    assert len(beats)==1 and beats[0]['ventricular_x']==417

@pytest.mark.parametrize('sign',[1,-1])
@pytest.mark.parametrize('end',[116,150])
def test_tail_recovers_first_quiet_return_without_changing_peak(sign,end):
    from ecg.hybrid import refine
    x=np.arange(230)
    raw=sign*12*np.exp(-.5*((x-105)/10)**2)
    result,limits,review=refine(raw,(82,105,end,None),68,180,250,159,{})
    assert result[1]==105 and 125<=result[2]<=131
    assert abs(result[2]-limits['retorno'])<=2
    assert 'inflexión' in limits and 'contorno' in review


def test_tail_needs_observed_quiet_samples_and_last_lobe():
    from ecg.hybrid import tail_knee
    x=np.arange(230)
    raw=12*np.exp(-.5*((x-105)/10)**2)-10*np.exp(-.5*((x-145)/8)**2)
    tw=(82,105,166,145)
    assert 145<tail_knee(raw,tw,200,250,183)<183
    assert tail_knee(raw,tw,150,250,183) is None
    raw[154]=np.nan
    assert tail_knee(raw,tw,200,250,183) is None


def test_scale_conflict_requires_unique_contour_and_quiet_return():
    from ecg.hybrid import resolve_scales
    x=np.arange(230)
    raw=12*np.exp(-.5*((x-105)/10)**2)
    waves=[(82,105,130,None),(120,143,153,None)]
    seg={'T_inicio':83,'T_pico':106,'T_fin':131}
    assert resolve_scales(raw,waves,seg,180,250)==waves[0]
    assert resolve_scales(-raw,waves,seg,180,250)==waves[0]
    assert resolve_scales(raw,waves,{},180,250) is None
    assert resolve_scales(raw,waves,seg,131,250) is None
    assert resolve_scales(np.zeros_like(raw),waves,seg,180,250) is None
    assert resolve_scales(raw,[waves[0],waves[0]],seg,180,250) is None
    raw[133]=np.nan
    assert resolve_scales(raw,waves,seg,180,250) is None
