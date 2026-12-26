"""Local World Live TV launcher and channel directory."""
from __future__ import annotations
import argparse, json, os, secrets, shutil, socket, subprocess, sys, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
BASE=Path(__file__).resolve().parent
LANGUAGES={'tr':'Turkish','ba':'Bashkort','tt':'Tatar (approximate)','ru':'Russian','tl':'Tagalog'}

def quest_devices(output):
    """Only authorized, USB-connected Quest models. Never select TVs or generic phones."""
    found=[]
    for line in output.splitlines():
        fields=line.split()
        if len(fields)>2 and fields[1]=='device' and ':' not in fields[0] and any(x in fields for x in ('model:Quest_2','model:Quest_3','model:Quest_3S','model:Quest_Pro')):
            found.append(fields[0])
    return found

class Controller:
    def __init__(self,caption_port=8781,adb=None,threads=2):
        self.caption_port=caption_port;self.threads=threads;self.adb=adb or shutil.which('adb');self.lock=threading.RLock();self.process=None;self.language=None;self.message='Select a language and start captions.';self.token=secrets.token_urlsafe(32)
    def info(self):
        with self.lock:
            alive=bool(self.process and self.process.poll() is None)
            return {'running':alive,'language':self.language,'message':self.message,'ready':alive and self.message.startswith('Ready:')}
    def start(self,lang):
        if lang not in LANGUAGES:raise ValueError('Choose a supported language.')
        with self.lock:
            if self.process and self.process.poll() is None:raise ValueError('Stop the current session before switching language.')
            with socket.socket() as probe:
                try:probe.bind(('127.0.0.1',self.caption_port))
                except OSError:raise ValueError('Caption port is already occupied; close the other app or choose a different port.')
            env=os.environ.copy();env.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONUNBUFFERED='1')
            command=[sys.executable,str(BASE/'caption_worker.py'),'--language',lang,'--port',str(self.caption_port),'--threads',str(self.threads)]
            self.language=lang;self.message='Starting local speech model…'
            self.process=subprocess.Popen(command,cwd=BASE,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            p=self.process
            threading.Thread(target=self._read,args=(p,),daemon=True).start()
            return self.info()
    def _read(self,p):
        for line in p.stdout:
            if line.startswith('STATUS: '):
                with self.lock:
                    if self.process is p:self.message=line[8:].strip()
        code=p.wait()
        with self.lock:
            if self.process is p and code and not self.message.startswith('Startup failed'):
                self.message='Caption worker exited. Check Python dependencies and prepare the models.'
    def stop(self):
        with self.lock:
            p=self.process;self.process=None;self.language=None;self.message='Stopped. Live caption history cleared.'
        if p and p.poll() is None:
            p.terminate()
            try:p.wait(5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        return self.info()
    def link(self,port):
        if not self.adb: raise ValueError('Install Android platform-tools and put adb on PATH, or start with --adb PATH.')
        try:
            result=subprocess.run([self.adb,'devices','-l'],capture_output=True,text=True,check=True,timeout=10)
            devices=quest_devices(result.stdout)
            if len(devices)!=1:raise ValueError('Connect exactly one authorized Quest with a data cable and enable USB debugging. No other devices will be changed.')
            for n in (port,self.caption_port):subprocess.run([self.adb,'-s',devices[0],'reverse',f'tcp:{n}',f'tcp:{n}'],capture_output=True,check=True,timeout=10)
            return {'message':f'Quest linked. In Quest Browser: http://localhost:{port}/ for channels and http://localhost:{self.caption_port}/view for read-only captions.'}
        except (OSError,subprocess.SubprocessError):raise ValueError('Quest link failed. Check cable, platform-tools, and USB authorization.')

class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,port,controller):
        self.controller=controller;super().__init__(('127.0.0.1',port),Handler);actual=self.server_address[1];self.hosts={f'localhost:{actual}',f'127.0.0.1:{actual}'};self.origins={f'http://{h}' for h in self.hosts}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send_body(self,code,body,ctype='application/json; charset=utf-8'):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode('utf-8')
        self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.end_headers();self.wfile.write(body)
    def valid_host(self):
        if self.headers.get('Host') not in self.server.hosts:self.send_body(403,{'error':'Wrong host'});return False
        return True
    def do_GET(self):
        if not self.valid_host():return
        c=self.server.controller
        if self.path in ('/','/index.html'):
            body=(BASE/'static'/'index.html').read_text(encoding='utf-8').replace('__TOKEN__',c.token).replace('__CAPTION_PORT__',str(c.caption_port));self.send_body(200,body.encode('utf-8'),'text/html; charset=utf-8')
        elif self.path=='/channels':self.send_body(200,(BASE/'static'/'channels.json').read_bytes())
        elif self.path=='/status':self.send_body(200,c.info())
        else:self.send_body(404,{'error':'Not found'})
    def do_POST(self):
        if not self.valid_host():return
        c=self.server.controller
        if self.headers.get('Origin') not in self.server.origins or self.headers.get('X-World-TV-Token')!=c.token:self.send_body(403,{'error':'Invalid origin or local session token'});return
        try:
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('Expected JSON')
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=4096:raise ValueError('Invalid request size')
            data=json.loads(self.rfile.read(n));
            if not isinstance(data,dict):raise ValueError('Expected JSON object')
            if self.path=='/start':out=c.start(data.get('language'))
            elif self.path=='/stop':out=c.stop()
            elif self.path=='/link-quest':out=c.link(self.server.server_address[1])
            else:self.send_body(404,{'error':'Not found'});return
            self.send_body(200,out)
        except (ValueError,TypeError,KeyError) as e:self.send_body(400,{'error':str(e)})
        except OSError:self.send_body(500,{'error':'Local operation failed; check your setup.'})

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--port',type=int,default=8780);p.add_argument('--caption-port',type=int,default=8781);p.add_argument('--adb',help='Path to official Android platform-tools adb');p.add_argument('--threads',type=int,default=2);p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    if not 1<=a.threads<=8:p.error('threads must be 1–8')
    if not (1024<=a.port<=65535 and 1024<=a.caption_port<=65535 and a.port!=a.caption_port):p.error('Choose different non-privileged ports')
    c=Controller(a.caption_port,a.adb,a.threads);server=Server(a.port,c);url=f'http://127.0.0.1:{a.port}/';print('World Live TV: '+url+' | Ctrl+C to stop. No recording.',flush=True)
    if not a.no_browser:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:c.stop();server.server_close()
if __name__=='__main__':main()
