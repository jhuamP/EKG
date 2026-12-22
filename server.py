"""Servidor local y demostración privada detrás del proxy HTTPS de Render."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from pathlib import Path
import os,hmac
import base64,json,hashlib,webbrowser,threading,sys,argparse,shutil,time
from ecg.pipeline import analyze,save,revise,analyze_region,summarize
from ecg.geometry import decode,LEADS
from ecg.export import export
ROOT=Path(__file__).resolve().parent
HOSTED=os.environ.get('ECG_HOSTED_DEMO')=='1'
DATA=ROOT/'workspace'
if HOSTED:
    DATA=Path(os.environ['ECG_DEMO_DATA']).resolve()
    if DATA==ROOT/'workspace' or (ROOT/'workspace') in DATA.parents:
        raise ValueError('La demostración necesita un directorio independiente')
DATA.mkdir(parents=True,exist_ok=True)
LOCK=threading.RLock()
def folder(id):
    if not isinstance(id,str) or len(id)!=64 or any(c not in '0123456789abcdef' for c in id):raise ValueError('Identificador inválido')
    return DATA/id

def load(id):return json.loads((folder(id)/'result.json').read_text(encoding='utf8'))
def archive(id):
    f=folder(id);p=f/'result.json'
    if p.exists():shutil.copy2(p,f/f'previous_{time.time_ns()}.json')
def preserve_reviews(study,lead,previous):
    reviewed={i:b for i,b in enumerate(previous['beats']) if b.get('origin')=='corregido por usuario'}
    if not reviewed:
        return
    item=study['leads'][lead]
    x1,y1,x2,y2=item['region']['roi']
    for beat in reviewed.values():
        if any(not (x1<=x<x2 and y1<=y<y2) for x,y in beat['marks'].values()):
            raise ValueError('La región excluye puntos corregidos. Amplíe el recorte para incluirlos.')
    anchors=[b['marks'].get('V',b['marks'].get('R'))[0] for b in reviewed.values() if {'R','V'} & b['marks'].keys()]
    remaining=[b for b in item['beats'] if not any(
        b['marks']['QRS_inicio'][0]<=x<=b['marks']['QRS_fin'][0] for x in anchors)]
    slots=[]
    for i in range(3):
        if i in reviewed:slots.append(reviewed[i])
        elif remaining:slots.append(remaining.pop(0))
        elif i<max(reviewed):slots.append({'marks':{},'values':{},'origin':'sin medición','warnings':[]})
    item['beats']=slots
    for i,beat in reviewed.items():
        revise(study,lead,i,beat['marks'],recalibrating=True)

class Handler(BaseHTTPRequestHandler):
    def reply(self,data,typ='application/json; charset=utf-8',status=200,filename=None):
        self.send_response(status);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        if filename:self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
        self.end_headers();self.wfile.write(data)
    def js(self,x,status=200):self.reply(json.dumps(x,ensure_ascii=False,allow_nan=False).encode(),'application/json; charset=utf-8',status)
    def allow_request(self):
        host=self.headers.get('Host','').split(':')[0].lower()
        allowed=(os.environ.get('RENDER_EXTERNAL_HOSTNAME','').lower(),) if HOSTED else ('127.0.0.1','localhost')
        if not host or host not in allowed:
            self.js({'error':'Servidor desconocido'},403)
            return False
        if not HOSTED:return True
        secret=os.environ.get('ECG_DEMO_PASSWORD')
        if not secret:
            self.js({'error':'Falta configurar acceso a la demostración'},503)
            return False
        expected=b'Basic '+base64.b64encode(('demo:'+secret).encode())
        if not hmac.compare_digest(self.headers.get('Authorization','').encode(),expected):
            self.send_response(401)
            self.send_header('WWW-Authenticate','Basic realm="ECG Demo", charset="UTF-8"')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length','0')
            self.end_headers()
            return False
        return True
    def do_GET(self):
        try:
            if HOSTED and self.path=='/healthz':return self.js({'ok':True})
            if not self.allow_request():return
            path=urlparse(self.path).path; parts=path.split('/')
            if path=='/api/version' and not HOSTED:return self.js({'engine':5})
            if path in ('/','/app.js','/style.css'):
                f={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}[path]
                body=(ROOT/'web'/f).read_bytes()
                if HOSTED and path=='/':
                    body=body.replace(b'Procesamiento local',b'Demostraci&oacute;n compartida').replace(b'Selecciona uno o varios ECG.',b'Usa ECG sint&eacute;ticos o anonimizados. Quienes tienen acceso pueden ver y editar los estudios.').replace('Datos y originales almacenados únicamente en la carpeta workspace del equipo.'.encode(),'Espacio temporal de demostración en el servidor.'.encode())
                return self.reply(body,{'/':'text/html; charset=utf-8','/app.js':'application/javascript','/style.css':'text/css'}[path])
            if path=='/api/list':
                results=[]
                for p in DATA.glob('*/result.json'):
                    s=json.loads(p.read_text(encoding='utf8'));results.append({'id':s['id'],'name':s['name'],'leads':len(s['leads']),'beats':sum(len(v['beats']) for v in s['leads'].values())})
                return self.js(results)
            if len(parts)==4 and parts[2]=='study':return self.js(load(parts[3]))
            if len(parts)==4 and parts[2] in ('image','enhanced','grid','mask','score'):
                import cv2
                from ecg.prepare import layer
                im=decode((folder(parts[3])/'original').read_bytes())
                if parts[2]!='image':im=layer(im,load(parts[3]),parts[2])
                ok,b=cv2.imencode('.png',im)
                return self.reply(b.tobytes(),'image/png')
            if len(parts) in (4,5) and parts[1:3]==['api','history']:
                directory=folder(parts[3])
                if len(parts)==4:
                    stamps=[f.stem[9:] for f in directory.glob('previous_*.json') if f.stem[9:].isascii() and f.stem[9:].isdigit()]
                    return self.js(sorted(stamps,key=int,reverse=True))
                stamp=parts[4]
                if not stamp.isascii() or not stamp.isdigit() or len(stamp)>20:
                    raise ValueError('Versión inválida')
                snapshot=json.loads((directory/f'previous_{stamp}.json').read_text(encoding='utf8'))
                return self.reply(export([snapshot]),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',filename=f'ECG_{parts[3][:8]}_{stamp}.xlsx')
            if path=='/api/export':return self.reply(export([load(p.parent.name) for p in DATA.glob('*/result.json')]),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',filename='ECG_mediciones.xlsx')
            return self.js({'error':'Ruta inexistente'},404)
        except Exception as e:self.js({'error':str(e)},400)
    def do_POST(self):
        try:
            if not self.allow_request():return
            if self.headers.get('Sec-Fetch-Site')=='cross-site' or not self.headers.get('Content-Type','').startswith('application/json'):return self.js({'error':'Solicitud no autorizada'},403)
            size=int(self.headers.get('Content-Length',0));
            if size<1 or size>35_000_000:raise ValueError('Archivo demasiado grande')
            req=json.loads(self.rfile.read(size)); path=urlparse(self.path).path
            with LOCK:
                if path=='/api/analyze':
                    data=base64.b64decode(req['data'],validate=True);id=hashlib.sha256(data).hexdigest()
                    if (folder(id)/'result.json').exists():return self.js(load(id))
                    s=analyze(data,req['name'],req.get('options'));save(DATA,s,data);return self.js(s)
                if path in ('/api/recalibrate','/api/revise','/api/region'):
                    old=load(req['id'])
                    if 'revision' in req and old.get('revision')!=req['revision']:
                        return self.js({'error':'El estudio tiene cambios más recientes. Vuelva a abrirlo antes de guardar.'},409)
                if path=='/api/recalibrate':
                    data=(folder(old['id'])/'original').read_bytes()
                    opts=dict(req.get('options') or {})
                    if 'ruler' in req:
                        opts={k:old.get(k) for k in ('speed','gain','st')}
                        opts.update({k:old['cal'].get(k) for k in ('x','y')})
                        opts['rulers']={**old['cal'].get('rulers',{}),**req['ruler']}
                    elif old['cal'].get('rulers'):
                        opts['rulers']={k:v for k,v in old['cal']['rulers'].items() if opts.get(k)==old['cal'].get(k)}
                    s=analyze(data,old['name'],opts)
                    if 'ruler' not in req:
                        for key in ('speed','gain'):
                            if opts.get(key) is not None and opts[key]==old.get(key):
                                s['settings_source'][key]=old.get('settings_source',{}).get(key,'Previa')
                        for axis in ('x','y'):
                            if opts.get(axis) is not None and opts[axis]==old['cal'].get(axis):
                                s['cal']['sources'][axis]=old['cal'].get('sources',{}).get(axis,'Previa')
                    if 'ruler' in req:
                        for axis in ('x','y'):
                            if axis not in req['ruler'] and old['cal'].get(axis):
                                s['cal']['sources'][axis]=old['cal'].get('sources',{}).get(axis,old['cal'].get('source','Previa'))
                        for key in ('speed','gain'):
                            if old.get(key):s['settings_source'][key]=old.get('settings_source',{}).get(key,'Previa')
                    im=decode(data)
                    for lead,item in old['leads'].items():
                        edits=[(i,b) for i,b in enumerate(item['beats']) if b.get('origin')=='corregido por usuario']
                        if item['region'].get('source')=='región definida por usuario' or edits:
                            s['leads'][lead]=analyze_region(im,item['region'],s['cal'],s['speed'],s['gain'],s['st'])
                        if edits:
                            preserve_reviews(s,lead,item)
                    summarize(s);archive(old['id']);save(DATA,s);return self.js(s)
                if path=='/api/revise':
                    s=old;revise(s,req['lead'],int(req['index']),req['marks']);archive(s['id']);save(DATA,s);return self.js(s)
                if path=='/api/region':
                    s=old;lead=req['lead'];
                    if lead not in (*LEADS,'II ritmo'):raise ValueError('Derivación inválida')
                    im=decode((folder(s['id'])/'original').read_bytes());roi=list(map(int,req['roi']));region={'lead':lead,'roi':roi,'baseline':None,'source':'región definida por usuario'};item=analyze_region(im,region,s['cal'],s['speed'],s['gain'],s['st'])
                    previous=s['leads'].get(lead)
                    s['leads'][lead]=item
                    if previous:preserve_reviews(s,lead,previous)
                    summarize(s);archive(s['id']);save(DATA,s);return self.js(s)
            return self.js({'error':'Ruta inexistente'},404)
        except Exception as e:self.js({'error':str(e)},400)

def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=int(os.environ.get('PORT','10000')) if HOSTED else 8501);p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    if HOSTED:
        if not os.environ.get('ECG_DEMO_PASSWORD') or not os.environ.get('RENDER_EXTERNAL_HOSTNAME'):
            p.error('Configure la contraseña y el nombre del servicio')
        from ecg.demo import seed
        seed(DATA)
    srv=ThreadingHTTPServer(('0.0.0.0' if HOSTED else '127.0.0.1',a.port),Handler);url=f'http://127.0.0.1:{a.port}';print('ECG Medición Pro:',url,flush=True)
    if not HOSTED and not a.no_browser:threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try:srv.serve_forever()
    except KeyboardInterrupt:pass
    finally:srv.server_close()
if __name__=='__main__':main()
