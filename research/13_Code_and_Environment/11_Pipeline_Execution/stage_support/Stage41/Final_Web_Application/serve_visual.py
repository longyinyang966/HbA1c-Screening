#!/usr/bin/env python3
"""Local-only visual presentation adapter for the frozen Stage 41H service.
No model loading, training, new inference algorithm, source modification, or input logging.
"""
from __future__ import annotations
import argparse, hashlib, http.client, json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE=Path(__file__).resolve().parent
ORIGINAL_SHA='be20ce7b15905c42cd9440654cfce3f3ce1480e4672a50302050dc92d8271221'
ARCHIVE=Path('14_Quality_Control_and_Audit/Stage41/Final_Delivery/Stage41H_Local_Release')
CSP="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
MODELS={'S5_KR','S7_KR','S10_KR'}

def sha(b):return hashlib.sha256(b).hexdigest()
def need(test,msg):
    if not test:raise RuntimeError(msg)
def upstream(port,method,path,body=None):
    # The target is fixed to loopback. No arbitrary URLs or redirects are accepted.
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=150)
    try:
        headers={}
        if method=='POST':headers={'Origin':f'http://127.0.0.1:{port}','X-Stage41-Research':'1','Content-Type':'application/json'}
        c.request(method,path,body,headers);r=c.getresponse();data=r.read(2_000_001)
        need(len(data)<=2_000_000,'Unexpected response size')
        return r.status,data,{k.lower():v for k,v in r.getheaders()}
    finally:c.close()

def compose(original):
    need(sha(original)==ORIGINAL_SHA,'Original HTML hash differs from approved Stage 41H')
    need(original.count(b'</body>')==1 and original.count(b'<script>')==1,'Unexpected original HTML layout')
    css=b'\n'.join((HERE/n).read_bytes() for n in ('paper.css','visual.css'))
    js=b'\n'.join((HERE/n).read_bytes() for n in ('english_presentation.js','visual.js'))
    need(b'</script>' not in js.lower() and b'</style>' not in css.lower(),'Unexpected embedded markup')
    out=original.replace(b'</body>',b'<style>'+css+b'</style><script>'+js+b'</script></body>')
    need(out.startswith(original.split(b'</body>')[0]),'Original source bytes changed')
    return out

def server_for(original,upstream_port,port):
    page=compose(original)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def setup(self):super().setup();self.connection.settimeout(15)
        def reply(self,code,data,ctype='application/json; charset=utf-8'):
            self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',CSP);self.end_headers()
            try:self.wfile.write(data)
            except (BrokenPipeError,ConnectionResetError):pass
        def js(self,code,msg):self.reply(code,json.dumps({'error':msg},allow_nan=False).encode())
        def host_ok(self):return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
        def forward(self,method,path,body=None):
            try:
                code,data,h=upstream(upstream_port,method,path,body);need(h.get('content-type','').startswith('application/json'),'Unexpected upstream response type');need(code in (200,400,403,404,503),'Unexpected upstream status');self.reply(code,data)
            except Exception:self.js(503,'Original local inference service unavailable; no substitute prediction.')
        def do_GET(self):
            if not self.host_ok():return self.js(403,'Loopback host only')
            if self.path=='/':
                try:
                    code,data,_=upstream(upstream_port,'GET','/');need(code==200 and sha(data)==ORIGINAL_SHA,'Original service changed')
                except Exception:return self.js(503,'Verified original service unavailable or changed. Restart Stage 41H.')
                return self.reply(200,page,'text/html; charset=utf-8')
            if self.path=='/api/health':return self.forward('GET',self.path)
            return self.js(404,'Not found')
        def do_POST(self):
            if not self.host_ok() or self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}' or self.headers.get('X-Stage41-Research')!='1':return self.js(403,'Same-origin local requests only')
            if self.path!='/api/kr/predict':return self.js(404,'Not found')
            try:
                size=int(self.headers.get('Content-Length','0'));need(0<size<=8192 and self.headers.get_content_type()=='application/json' and not self.headers.get('Transfer-Encoding'),'Invalid request type or size');body=self.rfile.read(size);need(len(body)==size,'Incomplete request')
            except Exception:return self.js(400,'Invalid request type or size')
            # Forward exact input bytes to the original validated endpoint. It enforces eligibility and safety.
            return self.forward('POST',self.path,body)
        def do_OPTIONS(self):return self.js(403,'Cross-origin requests are not allowed')
    class Server(ThreadingHTTPServer):daemon_threads=True;block_on_close=False
    return Server(('127.0.0.1',port),Handler)

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--project-root',type=Path,required=True);a.add_argument('--upstream-port',type=int,default=8765);a.add_argument('--port',type=int,default=8767);args=a.parse_args();need(1<=args.port<=65535 and 1<=args.upstream_port<=65535 and args.port!=args.upstream_port,'Use two distinct valid ports')
    root=args.project_root.resolve();arc=root/ARCHIVE;original=(arc/'Approved_Web/index.html').read_bytes();need(sha(original)==ORIGINAL_SHA,'Approved archive HTML hash mismatch');m=json.loads((arc/'Stage41H_Manifest.json').read_bytes());need(m['approved_web_sha256']['index.html']==ORIGINAL_SHA and m['public_release'] is False,'Archive is not the expected local-only release')
    status,body,heads=upstream(args.upstream_port,'GET','/');need(status==200 and sha(body)==ORIGINAL_SHA,'Original Stage 41H service does not match archive');need("connect-src 'self'" in heads.get('content-security-policy','') and heads.get('cache-control')=='no-store','Unexpected original security headers')
    status,body,_=upstream(args.upstream_port,'GET','/api/health');health=json.loads(body);need(status==200 and health.get('status')=='ready' and set(health.get('models',[]))==MODELS,'Original Korean inference service is not ready')
    print('Original Stage 41H HTML hash and Korean readiness: PASS',flush=True);print('Visual layer SHA256:',sha(compose(original)),flush=True)
    with server_for(original,args.upstream_port,args.port) as srv:
        print(f'Open manually: http://127.0.0.1:{args.port}/',flush=True);print('Local research only. Original service is unchanged. Ctrl+C stops this visual layer.',flush=True)
        try:srv.serve_forever()
        except KeyboardInterrupt:print('\nVisual layer stopped.')
if __name__=='__main__':main()
