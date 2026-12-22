import io,math,json
import numpy as np,cv2,pytest
from openpyxl import load_workbook
from ecg.geometry import grid,regions
from ecg.trace import extract
from ecg.measure import compute,delineate
from ecg.pipeline import analyze,save,revise
from ecg.export import export

from ecg.demo import sample_image as fixture

def marks():return {'P_inicio':[10,40],'P_pico':[17,32],'P_fin':[24,40],'base_P':[10,40],'QRS_inicio':[30,40],'R':[36,12],'QRS_fin':[43,40],'T_inicio':[49,40],'T_pico':[60,25],'T_fin':[80,40],'base_T':[80,40],'base_ST':[28,40],'ST':[46,38],'R_siguiente':[136,12]}
def test_units():
    v,e=compute(marks(),{'x':5,'y':5},25,10);assert v['P_s']==pytest.approx(.112);assert v['P_mV']==pytest.approx(.16);assert v['PR_ms']==160;assert v['QRS_ms']==104;assert v['ST_mm']==.4;assert v['T_mm']==3;assert v['QT_ms']==400;assert v['RR_ms']==800;assert v['FC']==75;assert v['QTc_ms']==pytest.approx(400/math.sqrt(.8));assert e['P_s']['pixels']==14

def test_missing_calibration():
    v,_=compute(marks(),{'x':None,'y':5},None,None);assert v['P_s'] is None and v['P_mV'] is None and v['ST_mm']==.4

def test_negative_p():
    m=marks();m['P_pico']=[17,46];assert compute(m,{'x':5,'y':5},25,10)[0]['P_mV']==-.12

def test_grid():
    c=grid(fixture());assert c['x']==pytest.approx(5,rel=.04);assert c['y']==pytest.approx(5,rel=.04)

def test_trace_gaps_and_extrema():
    im=np.full((120,160,3),255,np.uint8);cv2.line(im,(5,60),(65,60),(0,0,0),1);cv2.line(im,(65,60),(66,5),(0,0,0),1);cv2.line(im,(66,5),(67,108),(0,0,0),1);cv2.line(im,(67,108),(68,60),(0,0,0),1);cv2.line(im,(68,60),(90,60),(0,0,0),1);cv2.line(im,(110,60),(150,60),(0,0,0),1)
    t=extract(im,[0,0,160,120],60);assert min(x for x in t['low'] if x is not None)<=5;assert max(x for x in t['high'] if x is not None)>=108;assert t['y'][100] is None

def test_end_to_end(tmp_path):
    im=fixture();_,buf=cv2.imencode('.png',im);s=analyze(buf.tobytes(),'SINTETICO',{'speed':25,'gain':10,'ocr':False});assert len(s['leads'])==13;assert sum(len(l['beats']) for l in s['leads'].values())>0
    save(tmp_path,s,buf.tobytes()); assert (tmp_path/s['id']/'original').exists();json.loads((tmp_path/s['id']/'result.json').read_text());
    w=load_workbook(io.BytesIO(export([s])));assert 'D2' in w.sheetnames and 'Control' in w.sheetnames;assert w['D2']['F2'].value.startswith('=IF(COUNT');assert w['D2']['A2'].value=='SINTETICO'

def test_revision_preserves_previous():
    s={'width':200,'height':100,'cal':{'x':5,'y':5},'speed':25,'gain':10,'leads':{'II':{'beats':[{'marks':{},'values':{'P_s':.1}}]}}};revise(s,'II',0,marks());assert s['leads']['II']['history'][0]['previous']['values']['P_s']==.1;assert s['leads']['II']['beats'][0]['origin']=='corregido por usuario'
    m=marks();m['P_fin']=[5,40]
    with pytest.raises(ValueError):revise(s,'II',0,m)

def test_independent_axes_and_failed_evidence():
    v,e=compute(marks(),{'x':5,'y':5},None,10)
    assert v['P_mV']==.16 and v['T_mm']==3 and v['ST_mm']==.4
    assert v['RR_ms'] is None and e['RR_ms']['pixels']==100 and e['RR_ms']['mm']==20
    assert 'velocidad' in e['RR_ms']['reason'] and 'velocidad' in e['QTcF_ms']['reason']
    v,e=compute(marks(),{'x':5,'y':None},25,None)
    assert v['RR_ms']==800 and v['QTcF_ms']==pytest.approx(400/.8**(1/3))
    assert 'escala Y' in e['P_mV']['reason'] and 'ganancia' in e['P_mV']['reason']


@pytest.mark.parametrize('axis,mm', [('x',1),('x',5),('y',10)])
def test_graphical_scale(axis,mm):
    pts=[[100,100],[100+(6*mm if axis=='x' else 0),100+(6*mm if axis=='y' else 0)]]
    data=cv2.imencode('.png',fixture())[1].tobytes()
    s=analyze(data,'regla',{'speed':25,'gain':10,'ocr':False,'rulers':{axis:{'points':pts,'mm':mm}}})
    assert s['cal'][axis]==6 and s['cal']['rulers'][axis]['points']==pts


def test_trace_excludes_text_and_gap():
    im=np.full((120,320,3),255,np.uint8)
    cv2.putText(im,'NOTA 123',(8,30),cv2.FONT_HERSHEY_SIMPLEX,.72,(10,10,10),1)
    cv2.line(im,(20,75),(145,75),(0,0,0),1)
    cv2.line(im,(174,75),(297,75),(0,0,0),1)
    t=extract(im,[0,0,320,120],75)
    assert all(z is None or z==75 for z in t['y']) and not any(z is not None for z in t['y'][148:170])


def test_biphasic_and_missing_speed():
    x=np.arange(750);raw=np.zeros(750)
    for p in range(75,700,105):
        for delay,height,width in [(-24,-7,3),(-15,5,2),(0,42,2),(5,-18,2),(31,14,5),(44,-8,3)]:
            raw+=height*np.exp(-.5*((x-p-delay)/width)**2)
    t={'x0':0,'y':(80-raw).tolist()}
    bs=delineate(t,{'x':5,'y':5},None,10,0)
    assert 0<len(bs)<=3
    assert any(b['values']['P_mV'] is not None and b['values']['T_mm'] is not None for b in bs)
    assert all(b['values']['RR_ms'] is None for b in bs)
    assert any('T_segundo' in b['marks'] or 'P_segundo' in b['marks'] for b in bs)
    t['y'][280:400]=[None]*120
    for b in delineate(t,{'x':5,'y':5},25,10):
        xs=[p[0] for p in b['marks'].values()]
        assert max(xs)<280 or min(xs)>=400


def test_revising_r_updates_preceding_rr_and_rate():
    m=marks()
    n={key:[x+100,y] for key,(x,y) in m.items()}
    bs=[{'marks':v,'values':compute(v,{'x':5,'y':5},25,10)[0]} for v in (m,n)]
    study={'width':350,'height':100,'cal':{'x':5,'y':5},'speed':25,'gain':10,'leads':{'II':{'beats':bs}}}
    revise(study,'II',1,{**n,'R':[139,12]})
    assert bs[0]['marks']['R_siguiente']==[139,12]
    assert bs[0]['values']['RR_ms']==824
    assert bs[0]['values']['FC']==pytest.approx(60/.824)


def test_recalibration_moves_rule_based_st():
    m=marks();m['T_inicio']=[62,40]
    item={'beats':[{'marks':m,'values':{},'origin':'corregido por usuario','st_source':'regla'}],
          'trace':{'x0':0,'y':[38.0]*200}}
    study={'width':200,'height':100,'cal':{'x':10,'y':5},'st':60,'speed':25,'gain':10,'leads':{'II':item}}
    m['T_pico']=[70,25]
    revise(study,'II',0,m,recalibrating=True)
    assert item['beats'][0]['marks']['ST']==[58,38]


def test_real_strip_if_available():
    from pathlib import Path
    from ecg.geometry import decode
    import os
    root=Path(os.environ.get('ECG_TEST_WORKSPACE') or Path(__file__).resolve().parents[1]/'workspace')
    ref=root/'referencia-prueba.txt'
    if not ref.exists():pytest.skip('Referencia de regresión local no configurada')
    image=root/ref.read_text(encoding='ascii').strip()/'original' 
    if not image.exists():pytest.skip('Original local de la verificación visual no disponible')
    s=analyze(image.read_bytes(),'control',{'speed':25,'gain':10,'ocr':False})
    t=s['leads']['II ritmo']
    assert t['region']['roi'][0]>290 and t['region']['roi'][2]<1810
    assert s['cal']['x']==pytest.approx(5.93,abs=.1)
    assert any(abs(b['values']['RR_ms']-709)<20 for b in t['beats'] if b['values']['RR_ms'])
    assert any(b['marks'].get('V',[0,0])[1]>595 for b in t['beats'])
    assert all('R' not in b['marks'] or b['marks']['R'][1]<595 for b in t['beats'])
    assert all('trace' in item for item in s['leads'].values())


def test_no_qtc_without_rr():
    m=marks();del m['R_siguiente'];assert compute(m,{'x':5,'y':5},25,10)[0]['QTc_ms'] is None


def test_export_uses_ii_when_rhythm_has_no_rate():
    from io import BytesIO
    from openpyxl import load_workbook
    from ecg.export import export
    cal={'x':5,'y':5}
    beat={'values':{'FC':75},'marks':{},'warnings':[]}
    study={'name':'control','cal':cal,'speed':25,'gain':10,'highest_t':None,
           'leads':{'II':{'beats':[beat]},'II ritmo':{'beats':[{'values':{'FC':None}}]}}}
    assert load_workbook(BytesIO(export([study])))['Datos generale']['D2'].value==75

def test_st_does_not_cross_a_gap_after_recalibration():
    m=marks()
    m['T_inicio']=[62,40]
    m['T_pico']=[70,25]
    ys=[38.0]*200
    ys[49:54]=[None]*5
    item={'beats':[{'marks':m,'origin':'corregido por usuario','st_source':'regla'}],
          'trace':{'x0':0,'y':ys}}
    study={'width':200,'height':100,'cal':{'x':10,'y':5},'st':60,'speed':25,'gain':10,'leads':{'II':item}}
    revise(study,'II',0,m,recalibrating=True)
    beat=item['beats'][0]
    assert beat['values']['ST_mm'] is None and beat['evidence']['ST_mm']['reason']
    assert beat['values']['QRS_ms'] is not None


def test_t_st_and_fridericia_independent():
    m=marks()
    v,e=compute(m,{'x':5,'y':10},50,5)
    assert v['T_ms']==124 and v['T_mV']==.3 and v['T_mm']==1.5
    assert v['ST_x_mm']==.6 and v['ST_mm']==.2
    assert v['QTcF_ms']==pytest.approx(200/.4**(1/3))
    assert e['T_ms']['one_pixel']==4
    v,_=compute(m,{'x':5,'y':10},None,10)
    assert v['T_ms'] is None and v['T_mV']==.15 and v['ST_x_mm']==.6
    m['ST']=m['QRS_fin']
    assert compute(m,{'x':5,'y':5},25,10)[0]['ST_x_mm']==0


def test_no_measurement_across_missing_pixel():
    m=marks()
    y=[40]*180
    for x,h in m.values():y[x]=h
    y[72]=None
    trace={'x0':0,'y':y,'low':y,'high':y}
    v,e=compute(m,{'x':5,'y':5},25,10,trace)
    assert v['PR_ms']==160 and v['QRS_ms']==104
    assert v['T_ms'] is v['QT_ms'] is v['RR_ms'] is v['QTcF_ms'] is None
    assert 'Discontinuidad' in e['T_ms']['reason']
    m['base_P']=[17,32]
    assert compute(m,{'x':5,'y':5},25,10,trace)[0]['P_mV'] is None


def test_real_geometry_of_manual_edits_and_excel():
    s=analyze(cv2.imencode('.png',fixture())[1].tobytes(),'PRUEBA',{'speed':25,'gain':10,'ocr':False})
    item=s['leads']['II'];b=item['beats'][0];m=dict(b['marks']);t=item['trace']
    assert b['sampling_hz']==s['cal']['x']*25 and b['points']['QRS_fin']['ink_y']
    assert s['quality']['transform']==[[1,0,0],[0,1,0]]
    x,y=m['QRS_inicio']
    with pytest.raises(ValueError):revise(s,'II',0,{**m,'QRS_inicio':[x,y+9]})
    m['QRS_inicio']=[x+1,t['y'][x+1-t['x0']]]
    revise(s,'II',0,m)
    revised=item['beats'][0]
    assert revised['automatic']['values']==b['values']
    assert revised['values']['QRS_ms']<b['values']['QRS_ms']
    assert revised['points']['QRS_inicio']['method']=='corrección manual'
    wb=load_workbook(io.BytesIO(export([s])))
    sh=wb['D2']
    assert sh['AI2'].value==pytest.approx(revised['values']['QTcF_ms'])
    assert sh['W2'].value==pytest.approx(revised['values']['T_mm'])
    assert sh['AO2'].value==pytest.approx(revised['values']['T_ms'])
    assert sh['AS2'].value==pytest.approx(revised['values']['T_mV'])
    assert sh['AR2'].value.startswith('=IF(COUNT')
    assert sh['BM2'].value==item['best_index']+1
    assert sh['BN2'].value=='Fridericia'


def test_negative_ventricular_reference_is_not_r():
    x=np.arange(500);y=np.full(500,90.)
    for center in [70,210,350]:y+=45*np.exp(-.5*((x-center)/3)**2)
    beats=delineate({'x0':0,'y':y},{'x':5,'y':5},25,10)
    assert len(beats)==3
    assert all('V' in b['marks'] and 'R' not in b['marks'] for b in beats)
    assert beats[0]['values']['RR_ms']==1120
    assert beats[-1]['values']['RR_ms'] is None


@pytest.mark.parametrize("polarity",[-1,1])
@pytest.mark.parametrize("rate",[125,250])
def test_multiscale_t_native_coordinates(rate,polarity):
    x=np.arange(4*rate)/rate
    y=np.zeros_like(x)+100
    for center in [.45,1.35,2.25,3.15]:
        y-=43*np.exp(-.5*((x-center)/.017)**2)
        y-=polarity*15*np.exp(-.5*((x-center-.27)/.047)**2)
    t={'x0':37,'y':y.tolist()}
    beats=delineate(t,{'x':rate/25,'y':5},25,10)
    assert len(beats)==3
    for b in beats:
        m=b['marks'];v=b['values']
        assert m['QRS_fin'][0]<m['T_inicio'][0]<m['T_pico'][0]<m['T_fin'][0]
        assert abs(m['T_pico'][0]-m['R'][0]-.27*rate)<=2
        assert v['T_mV']*polarity>0 and v['T_ms']>0
        assert m['T_pico'][1]==t['y'][m['T_pico'][0]-37]
        assert b['t_review']['status'] and 'escala' in b['points']['T_inicio']['method']


def test_t_correction_updates_qt_not_rr():
    data=cv2.imencode('.png',fixture())[1].tobytes()
    s=analyze(data,'DEMO',{'speed':25,'gain':10,'ocr':False})
    item=s['leads']['II']
    i=next(i for i,b in enumerate(item['beats']) if b['values']['QTcF_ms'] is not None)
    b=item['beats'][i]
    t=item['trace']
    x=b['marks']['T_fin'][0]-1
    revised={**b['marks'],'T_fin':[x,t['y'][x-t['x0']]]}
    revise(s,'II',i,revised)
    now=item['beats'][i]
    assert now['automatic']['marks']==b['marks']
    assert now['values']['RR_ms']==b['values']['RR_ms']
    for key in ('T_ms','QT_ms','QTcF_ms','QTc_ms'):
        assert now['values'][key]<b['values'][key]
    assert now['points']['T_fin']['method']=='corrección manual'


def test_truncated_t_no_artificial_endpoint():
    x=np.arange(240)
    raw=44*np.exp(-.5*((x-70)/2)**2)+14*np.exp(-.5*((x-104)/7)**2)
    y=(90-raw).tolist()
    y[101:130]=[None]*29
    bs=delineate({'x0':0,'y':y},{'x':5,'y':5},25,10)
    assert bs and bs[0]['values']['QRS_ms']
    assert bs[0]['values']['QT_ms'] is None and bs[0]['values']['T_ms'] is None
    assert 'T_fin' not in bs[0]['marks'] and bs[0]['evidence']['T_ms']['reason']
