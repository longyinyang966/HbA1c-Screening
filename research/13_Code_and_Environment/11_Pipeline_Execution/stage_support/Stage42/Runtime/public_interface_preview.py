#!/usr/bin/env python3
"""Candidate HTTP adapter. Local testing ONLY. Production TLS/reverse proxy not configured."""
import argparse, hashlib, http.client, json, math, os, resource, sys, threading, time
from pathlib import Path
from http.server import HTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit
sys.dont_write_bytecode=True
BASE=Path(__file__).resolve().parent

def need(v,m):
    if not v:raise RuntimeError(m)
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def create(engine,page,thresholds,expected_origin,port):
    from kr_web import context_check
    from kr_engine import METHODS,band
    origin=urlsplit(expected_origin);need(origin.scheme in ('http','https') and origin.netloc and not origin.path and not origin.query and not origin.fragment and not origin.username,'Invalid origin')
    class H(BaseHTTPRequestHandler):
        def setup(self):
            super().setup();self.connection.settimeout(10)
        def log_message(self,*args):pass
        def reply(self,code,data,ctype='application/json; charset=utf-8'):
            self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'");self.end_headers();self.wfile.write(data)
        def js(self,code,obj):self.reply(code,json.dumps(obj,allow_nan=False).encode())
        def exact(self,k,v):return self.headers.get_all(k)==[v]
        def do_GET(self):
            if not self.exact('Host',origin.netloc):return self.js(403,{'error':'Invalid host'})
            if self.path=='/':return self.reply(200,page,'text/html; charset=utf-8')
            if self.path=='/api/health':return self.js(200,{'status':'ready','models':list(METHODS)})
            return self.js(404,{'error':'Not found'})
        def do_OPTIONS(self):return self.js(403,{'error':'Cross-origin requests are not allowed'})
        def do_POST(self):
            if not self.exact('Host',origin.netloc) or not self.exact('Origin',expected_origin) or not self.exact('X-Stage41-Research','1'):return self.js(403,{'error':'Same-origin research requests only'})
            if self.path!='/api/kr/predict':return self.js(404,{'error':'Not found'})
            try:
                sizes=self.headers.get_all('Content-Length') or [];need(len(sizes)==1 and sizes[0].isdigit() and not self.headers.get_all('Transfer-Encoding'),'Invalid framing')
                size=int(sizes[0]);need(0<size<=8192 and self.headers.get_content_type()=='application/json' and len(self.headers.get_all('Content-Type') or [])==1,'Invalid size or content type')
                raw=self.rfile.read(size);need(len(raw)==size,'Incomplete request');mid,x=context_check(json.loads(raw))
            except (ValueError,TypeError,KeyError,OverflowError,RuntimeError,OSError):return self.js(400,{'error':'Invalid or ineligible hypothetical profile'})
            try:
                p=float(engine.predict(mid,x));need(math.isfinite(p) and 0<=p<=1,'Invalid prediction');return self.js(200,{'model':mid,'probability':p,'band':band(mid,p,thresholds),'probability_scale':'native_M0','clinical_use':False})
            except Exception:return self.js(503,{'error':'Frozen inference unavailable; no substitute prediction.'})
    return HTTPServer(('127.0.0.1',port),H)

def main():
    p=argparse.ArgumentParser();p.add_argument('--candidate',type=Path,required=True);p.add_argument('--report',type=Path);p.add_argument('--preview',action='store_true');p.add_argument('--port',type=int,default=8773);a=p.parse_args()
    c=a.candidate.resolve();sys.path.insert(0,str(c));import run_private as rp
    t=time.monotonic();engine=rp.load();load_s=time.monotonic()-t
    from kr_engine import METHODS,band,TOL
    thresholds=rp.read(c/'web/Approved_Reference_Thresholds.json')['thresholds']['KR'];page=(BASE/'index.html').read_bytes();manifest=read(BASE/'Preparation_Manifest.json');need(hashlib.sha256(page).hexdigest()==manifest['candidate_html_sha256'],'Candidate HTML changed')
    if a.preview:
        need(a.report is None,'Preview does not write reports');origin=f'http://127.0.0.1:{a.port}'
        with create(engine,page,thresholds,origin,a.port) as srv:
            print('PRIVATE_PREVIEW',origin,flush=True);srv.serve_forever()
        return
    need(a.report is not None,'Report path required');expected=rp.read(c/'evidence/Synthetic_Model_Comparison.json')['rows'];need(len(expected)==18,'Wrong reference count')
    # Simulate production Host/Origin without exposing a port or claiming actual TLS validation.
    origin='https://research-preview.invalid';host='research-preview.invalid';checks=[];latencies=[]
    def ck(n,v):checks.append({'name':n,'pass':bool(v)});print(('PASS ' if v else 'FAIL ')+n,flush=True)
    with create(engine,page,thresholds,origin,0) as srv:
        th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
        def req(path='/',body=None,headers=None,method=None,raw=None):
            data=raw if raw is not None else (json.dumps(body).encode() if body is not None else None);h={'Host':host}
            if data is not None:h.update({'Origin':origin,'X-Stage41-Research':'1','Content-Type':'application/json'})
            if headers:h.update(headers)
            conn=http.client.HTTPConnection('127.0.0.1',srv.server_port,timeout=150)
            try:
                conn.request(method or ('POST' if data is not None else 'GET'),path,body=data,headers=h);r=conn.getresponse();return r.status,r.read(),dict(r.getheaders())
            finally:conn.close()
        try:
            st,raw,h=req();ck('Candidate HTML',st==200 and raw==page and h.get('Cache-Control')=='no-store' and "connect-src 'self'" in h.get('Content-Security-Policy',''))
            st,raw,_=req('/api/health');ck('Health',st==200 and set(json.loads(raw)['models'])==set(METHODS))
            for r in expected:
                body=dict(model=r['model'],input=r['input'],eligible=True,context='routine',current_sbp=None,current_dbp=None);t=time.monotonic();st,raw,_=req('/api/kr/predict',body);latencies.append(time.monotonic()-t);v=json.loads(raw);ck(f"{r['model']} case {r['case']}",st==200 and v.get('model')==r['model'] and abs(v.get('probability',-1)-r['singleton'])<=TOL and v.get('band')==band(r['model'],r['singleton'],thresholds) and v.get('clinical_use') is False and v.get('probability_scale')=='native_M0')
            for n,change in [('ineligible',{'eligible':False}),('urgent',{'context':'urgent'}),('high BP',{'current_dbp':121}),('unknown model',{'model':'bad'}),('extra input',{'input':{**body['input'],'extra':0}})]:ck('Reject '+n,req('/api/kr/predict',{**body,**change})[0]==400)
            for n,h in [('foreign origin',{'Origin':'https://invalid.example'}),('foreign host',{'Host':'invalid.example'}),('missing research header',{'X-Stage41-Research':''})]:ck('Reject '+n,req('/api/kr/predict',body,h)[0]==403)
            ck('Reject wrong media type',req('/api/kr/predict',body,{'Content-Type':'text/plain'})[0]==400)
            ck('Reject oversized body',req('/api/kr/predict',raw=b'x'*8193)[0]==400)
            ck('Reject malformed JSON',req('/api/kr/predict',raw=b'{')[0]==400)
            ck('Reject cross-origin preflight',req('/api/kr/predict',method='OPTIONS')[0]==403)
            for path in ('/Models/S5_KR/fitted_preprocessor.joblib','/Manifest.json','/../code/kr_engine.py'):ck('Reject asset '+path,req(path)[0]==404)
        finally:srv.shutdown();th.join()
    peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1024 if sys.platform=='linux' else 1024**2)
    result={'status':'PASS_PRIVATE_PUBLIC_INTERFACE_REPLAY' if all(x['pass'] for x in checks) else 'FAIL','checks':checks,'passed':sum(x['pass'] for x in checks),'total':len(checks),'peak_process_rss_mib':peak,'model_load_seconds':load_s,'single_request_seconds_mean':sum(latencies)/len(latencies),'single_request_seconds_max':max(latencies),'platform':sys.platform,'public_release':False,'actual_https_tested':False,'note':'Single process, sequential synthetic requests, simulated HTTPS Host/Origin. Not concurrent load, TLS, or privacy certification.'}
    a.report.write_text(json.dumps(result,indent=2)+'\n');print(result['status'],result['passed'],'/',result['total'],flush=True);print('PEAK_RSS_MiB',round(peak,2),'MODEL_LOAD_S',round(load_s,2),flush=True);need(all(x['pass'] for x in checks),'Adapter replay failed')
if __name__=='__main__':main()
