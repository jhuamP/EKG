import base64,io,json,threading,urllib.request
import cv2
from openpyxl import load_workbook
from test_core import fixture
import server

def test_http_roundtrip(tmp_path,monkeypatch):
    monkeypatch.setattr(server,'DATA',tmp_path)
    srv=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    url='http://127.0.0.1:'+str(srv.server_port)
    def get(p):return urllib.request.urlopen(url+p,timeout=20).read()
    def post(p,body):return json.load(urllib.request.urlopen(urllib.request.Request(url+p,json.dumps(body).encode(),{'Content-Type':'application/json'}),timeout=20))
    try:
        assert b'Medici' in get('/');assert json.loads(get('/api/list'))==[]
        _,im=cv2.imencode('.png',fixture());s=post('/api/analyze',{'data':base64.b64encode(im).decode(),'name':'DEMO.png','options':{'speed':25,'gain':10,'ocr':False}})
        assert len(s['leads'])==13;id=s['id'];assert json.loads(get('/api/study/'+id))['id']==id;assert get('/api/image/'+id).startswith(b'\x89PNG')
        b=s['leads']['II']['beats'][0];r=post('/api/revise',{'id':id,'lead':'II','index':0,'marks':b['marks']});assert r['leads']['II']['beats'][0]['origin']=='corregido por usuario';assert list((tmp_path/id).glob('previous_*.json'))
        assert load_workbook(io.BytesIO(get('/api/export')))['D2']['A2'].value=='DEMO'
        # Failed reanalysis leaves the previous result intact.
        try:post('/api/recalibrate',{'id':id,'options':{'speed':3,'gain':10,'ocr':False}})
        except urllib.error.HTTPError as e:assert e.code==400
        assert json.loads(get('/api/study/'+id))['leads']['II']['beats'][0]['origin']=='corregido por usuario'
    finally:srv.shutdown();srv.server_close()
