#!/usr/bin/env python3
"""Prepare private public-interface candidate and replay on the accepted Linux image.
No public service, uploads, package installation, or original project modification.
"""
import datetime as dt, hashlib, json, os, re, shutil, subprocess, sys
from pathlib import Path
H=Path.home(); W=H/'Downloads/Stage42_Work'
C=W/'Stage42_Private_Deployment_20261212T154853_436342Z'
L=W/'Stage42B3_4_Skorch_Recovery_arm64_20261212T173949_374469Z'
B=W/'Stage42B3_5_Private_Browser_20261212T180223_714641Z'
HTML='7fdd738bf4bcc9f97da58f0ec1ac7eb050ec2a7b04788b31280bcd96e2af1886'
IMAGE='hba1c-stage42-private-linux:arm64-374469z'
KNOWN_IMAGE_IDS={'sha256:ca0c56788331818c06cf471c1468ebf69eab07f5b25557cde49a45fb726a04a3','sha256:d9ddd222bc7de282680f6fb2d235c98a7c65e7dc4be8fb7bec52deb5ac85644d','sha256:6742489300b8d5d5b1fe9c1d02927394fa055bdfd4e10fbd4b054f1fca528013'}

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,obj):p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def integrity():
    m=read(C/'Manifest.json'); pins=m['files_sha256']
    need(m['status']=='PRIVATE_DEPLOYMENT_CANDIDATE' and m['public_release'] is False and len(pins)==59 and sum(n.startswith('Models/') for n in pins)==42,'Wrong private candidate')
    need(not any(p.is_symlink() for p in C.rglob('*')),'Symlink refused')
    need({p.relative_to(C).as_posix() for p in C.rglob('*') if p.is_file()}==set(pins)|{'Manifest.json','Runtime_Verification.json'},'Unexpected candidate inventory')
    for n,h in pins.items():
        p=C/n;need(p.resolve().is_relative_to(C.resolve()) and p.is_file() and sha(p)==h,'Asset mismatch: '+n)
    need(sha(C/'web/index.html')==HTML,'Original HTML mismatch')
    s=read(L/'Linux_Verification_Summary.json'); r=L/'Reports/Linux_Runtime_Verification.json'
    need(s['status']=='PASS_STAGE42B3_4_LINUX_RUNTIME' and s['candidate_manifest_sha256']==sha(C/'Manifest.json') and s['report_sha256']==sha(r) and s['image_tag']==IMAGE and s['image_id'] in KNOWN_IMAGE_IDS,'Linux acceptance chain mismatch')
    b=read(B/'Browser_Verification_Summary.json')
    need(b['status']=='PASS_STAGE42B3_5_PRIVATE_BROWSER_REPLAY' and b['candidate_manifest_sha256']==sha(C/'Manifest.json') and b['linux_report_sha256']==sha(r) and b['passed']==b['total']==360 and len(b['suites'])==5 and all(x['status']=='PASS' for x in b['suites']),'Browser acceptance chain mismatch')
    return m

# Only the transport guard and deployment-specific prose may change. No numerical JS is modified.
PATCHES=[
("location.protocol!=='http:'||location.hostname!=='127.0.0.1'", "location.protocol!=='https:'&&(location.protocol!=='http:'||location.hostname!=='127.0.0.1')"),
('Start the registered local Python service; Korean inference unavailable from a standalone file.','Use the research service over HTTPS; standalone files cannot run Korean inference.'),
('RESEARCH ONLY · No clinical or public release','RESEARCH ONLY · Not for clinical use'),
('RESEARCH ONLY · 未批准临床使用或公开发布','RESEARCH ONLY · 未批准临床使用'),
('local Python process, not approximate JavaScript. No public or clinical release. 输入仅用于本机内存推理，不保存、不发送至外部。','server-side Python process, not approximate JavaScript. Not for clinical use. Use hypothetical profiles only; Korean inputs are sent to the research server for inference.'),
('US inputs stay in browser; Korean hypothetical inputs go only to the local loopback inference process and are not saved. 不对外传输；不可用于替代临床判断。','US inputs stay in browser; Korean hypothetical inputs are sent to the research server for inference. Do not enter personal or identifiable information; not for clinical decisions.'),
('through the local Python service','through the research Python service'),
('uses the existing local service and frozen hypothetical examples','uses the research service and frozen hypothetical examples'),
('via the local service','via the research service'),
('No clinical validation or public release.','No clinical validation; research demonstration only.'),
]

ADAPTER=r'''#!/usr/bin/env python3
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
'''

def main():
    need(sys.platform=='darwin','Run on original Mac');integrity();before=sha(C/'Manifest.json');print('PASS_PRIVATE_LINUX_BROWSER_CHAIN',flush=True)
    d=[shutil.which('docker') or '/usr/local/bin/docker','--context','desktop-linux'];im=json.loads(subprocess.check_output(d+['image','inspect',IMAGE]))[0];need(im['Id']==read(L/'Linux_Verification_Summary.json')['image_id'] and im['Id'] in KNOWN_IMAGE_IDS and im['Os']=='linux' and im['Architecture']=='arm64','Accepted image mismatch')
    out=W/('Stage42B3_5_Public_Candidate_'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'));out.mkdir(mode=0o700);pub=out/'Interface';pub.mkdir();reports=out/'Reports';reports.mkdir()
    status={'status':'FAIL_OR_BLOCKED','public_release':False,'candidate_manifest_sha256':before,'image_id':im['Id'],'model_distribution_authorization':'PENDING','production_tls_and_browser_replay':'PENDING'}
    try:
        text=(C/'web/index.html').read_text(encoding='utf-8');changes=[]
        for old,new in PATCHES:
            n=text.count(old)
            if old==PATCHES[0][0]:need(n==1,'Unexpected transport guard count')
            if n:text=text.replace(old,new)
            changes.append({'old':old,'new':new,'count':n})
        (pub/'index.html').write_text(text,encoding='utf-8');(pub/'public_interface_preview.py').write_text(ADAPTER,encoding='utf-8');compile(ADAPTER,'public_interface_preview.py','exec')
        # Flag residual deployment-specific language; do not silently claim all text has been reviewed.
        pattern=re.compile(r'loopback|local Python|local service|local-only|local inference|public release|public deployment|not (?:saved|stored|transmitted|sent)|不对外传输|本机|本地服务|公开发布|不保存',re.I)
        residual=[]
        for m in pattern.finditer(text):
            residual.append(text[max(0,m.start()-70):min(len(text),m.end()+70)].replace('\n',' '))
        dump(reports/'Deployment_Wording_Review.json',{'changes':changes,'residual_matches':residual,'review_required':True})
        dump(pub/'Preparation_Manifest.json',{'public_release':False,'candidate_html_sha256':sha(pub/'index.html'),'original_html_sha256':HTML,'adapter_sha256':sha(pub/'public_interface_preview.py')})
        cmd=d+['run','--rm','--platform','linux/arm64','--network','none','--mount',f'type=bind,source={C},target=/candidate,readonly','--mount',f'type=bind,source={pub},target=/interface,readonly','--mount',f'type=bind,source={reports},target=/reports',IMAGE,'sh','-c','set -eu; mkdir /work; cp -a /candidate/. /work/; python -B /interface/public_interface_preview.py --candidate /work --report /reports/Interface_Replay.json']
        print('RUN_ACCEPTED_LINUX_IMAGE_NO_NETWORK',flush=True)
        with (out/'Linux_Interface_Replay.log').open('w',encoding='utf-8') as log:
            proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
            for line in proc.stdout:print(line,end='',flush=True);log.write(line);log.flush()
            need(proc.wait()==0,'Linux interface replay failed')
        r=read(reports/'Interface_Replay.json');need(r['status']=='PASS_PRIVATE_PUBLIC_INTERFACE_REPLAY' and r['passed']==r['total']==35 and r['platform']=='linux','Unexpected interface result')
        integrity();need(sha(C/'Manifest.json')==before,'Original manifest changed');status.update(status='PASS_STAGE42B3_5_INTERFACE_PREPARATION',passed=r['passed'],total=r['total'],peak_process_rss_mib=r['peak_process_rss_mib'],model_load_seconds=r['model_load_seconds'],residual_wording_matches=len(residual),candidate_html_sha256=sha(pub/'index.html'),interface_replay_sha256=sha(reports/'Interface_Replay.json'))
        print(status['status'],flush=True);print('RESIDUAL_WORDING_MATCHES',len(residual),flush=True)
    except Exception as e:status['error']=str(e);raise
    finally:
        dump(out/'Preparation_Summary.json',status);print('EVIDENCE_DIR:',out,flush=True);print('Private only. No installs, uploads, Git changes or public release.',flush=True)
if __name__=='__main__':main()
