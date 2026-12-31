import argparse
import json
import os
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

from factory import Factory, HOME

ROOT=Path(__file__).resolve().parent
ASSETS={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css'),'/logo.svg':('logo.svg','image/svg+xml')}


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,value,code=200,mime='application/json'):
        payload=value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError,ConnectionResetError):
            pass

    def allowed(self,post=False):
        host=self.headers.get('Host')
        return (host==f'127.0.0.1:{self.server.server_port}' and
                self.headers.get('Sec-Fetch-Site','same-origin') in ('none','same-origin') and
                (not post or (self.headers.get('Origin')=='http://'+host and
                              self.headers.get('X-Factory-Request')=='local' and
                              self.headers.get_content_type()=='application/json')))

    def do_GET(self):
        if not self.allowed():
            return self.send({},403)
        path=self.path.split('?')[0]
        if path=='/api/board':
            self.server.last_seen=time.monotonic()
            return self.send(self.server.factory.snapshot())
        if path in ASSETS:
            file,mime=ASSETS[path]
            return self.send((ROOT/'static'/file).read_bytes(),mime=mime)
        self.send({},404)

    def do_POST(self):
        if not self.allowed(True) or self.path!='/api/action':
            return self.send({},403)
        try:
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<100000:
                return self.send({},413)
            req=json.loads(self.rfile.read(n))
            if not isinstance(req,dict):
                return self.send({},400)
            result=self.server.factory.change(req)
            self.send(result)
        except (ValueError,TypeError,KeyError,IndexError) as e:
            self.send({'error':str(e) if isinstance(e,ValueError) else '操作参数不完整'},400)
        except Exception as e:
            print('action error',type(e).__name__,file=sys.stderr)
            self.send({'error':'本机操作失败，请检查客户端或工作目录'},500)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=43821)
    parser.add_argument('--data',type=Path,default=HOME/'Library/Application Support/AgentFactory')
    args=parser.parse_args()
    os.umask(0o077)
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    app=server.factory=Factory(args.data,organize=args.data==HOME/'Library/Application Support/AgentFactory')
    server.last_seen=time.monotonic()
    app.refresh()
    def loop():
        while True:
            time.sleep(4 if time.monotonic()-server.last_seen<30 or app.process else 20)
            try:
                app.refresh()
            except Exception as e:
                print('scan error',type(e).__name__,file=sys.stderr)
    threading.Thread(target=loop,daemon=True).start()
    def stop(*_):
        for rid in list(app.process):
            app.terminate(rid)
        raise SystemExit()
    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)
    server.serve_forever()

if __name__=='__main__':
    main()
