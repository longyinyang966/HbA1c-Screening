#!/usr/bin/env python3
"""Private browser replay on author Mac. Reuse frozen assets; no installs/uploads."""
import argparse, datetime as dt, hashlib, importlib.metadata as md, json, os, socket, subprocess, sys, time, urllib.request
from pathlib import Path

HOME=Path.home(); WORK=HOME/'Downloads/Stage42_Work'
CAND=WORK/'Stage42_Private_Deployment_20261212T154853_436342Z'
LINUX=WORK/'Stage42B3_4_Skorch_Recovery_arm64_20261212T173949_374469Z'
ROOT=HOME/'Desktop/科研/HbA1c_Information_Algorithm_Study'
TESTS=Path('13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/tests')
HTML='7fdd738bf4bcc9f97da58f0ec1ac7eb050ec2a7b04788b31280bcd96e2af1886'
PINS={'us_regression.py':'af668cefd514171117488479e5b01ba7a15d3eee1d9fa6baf0b0aa4fa287393a','research_regression.py':'31789ca13b7e6830b2fdfa9f05725bda2dc312f74ad01e341da4bb2ee7acdf22','layout_regression.py':'71f77ba56b7b79e6738e760e0900184103ba5cc43810d8b4c0a1c9c57f1f84e4','korean_regression.py':'05d26d3c7b93971b8d03d80c9e91d5da989eade45182c2cbcb4ad01adfadb11d'}

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,r):p.write_text(json.dumps(r,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def verify(c):
    m=read(c/'Manifest.json');r=read(c/'Runtime_Verification.json');pins=m['files_sha256']
    need(m['status']=='PRIVATE_DEPLOYMENT_CANDIDATE' and m['public_release'] is False and m['final_html_sha256']==HTML,'Wrong candidate')
    need(len(pins)==59 and sum(x.startswith('Models/') for x in pins)==42,'Unexpected inventory')
    need(not any(p.is_symlink() for p in c.rglob('*')),'Symlink refused')
    need({p.relative_to(c).as_posix() for p in c.rglob('*') if p.is_file()}==set(pins)|{'Manifest.json','Runtime_Verification.json'},'Unexpected candidate contents')
    for n,h in pins.items():
        p=c/n;need(p.resolve().is_relative_to(c) and p.is_file() and sha(p)==h,'Asset mismatch: '+n)
    need(sha(c/'web/index.html')==HTML,'HTML mismatch')
    need(r['status']=='PASS_PRIVATE_RUNTIME' and r['passed']==r['total']==len(r['checks'])==44 and all(x['pass'] for x in r['checks']),'Local runtime not passed')
    for k,v in m['runtime_pins'].items():need(md.version(k)==v,'Original interpreter pin mismatch: '+k)
    return m,r

def main():
    p=argparse.ArgumentParser();p.add_argument('--project-root',type=Path,default=ROOT);p.add_argument('--candidate',type=Path,default=CAND);p.add_argument('--linux-evidence',type=Path,default=LINUX);p.add_argument('--browser-python',type=Path);p.add_argument('--browser-executable',type=Path);p.add_argument('--port',type=int,default=8772);a=p.parse_args()
    need(sys.platform=='darwin' and sys.version_info[:2]==(3,12),'Use original Mac model Python 3.12')
    c=a.candidate.resolve();root=a.project_root.resolve();le=a.linux_evidence.resolve();need(c.parent==WORK.resolve(),'Use private Stage42_Work candidate');need(1024<=a.port<=65535,'Invalid port')
    out=WORK/('Stage42B3_5_Private_Browser_'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'));out.mkdir(mode=0o700)
    summary={'status':'FAIL_OR_BLOCKED','scope':'Private independent macOS browser regression; Linux 44-check replay is a separate gate','public_release':False,'clinical_validation':False,'suites':[],'historical_final_live_checks_not_replayed':49,'target_total':360};child=None
    env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','NO_PROXY':'127.0.0.1,localhost','no_proxy':'127.0.0.1,localhost'}
    try:
        m,local=verify(c);manifest_sha=sha(c/'Manifest.json');local_sha=sha(c/'Runtime_Verification.json');summary['candidate_manifest_sha256']=manifest_sha
        s=read(le/'Linux_Verification_Summary.json');lr=le/'Reports/Linux_Runtime_Verification.json';r=read(lr)
        need(s['status']=='PASS_STAGE42B3_4_LINUX_RUNTIME' and s['target_platform']=='linux/arm64' and s['candidate_manifest_sha256']==manifest_sha and s['report_sha256']==sha(lr),'Linux acceptance chain mismatch')
        need(r['platform']=='linux' and r['status']=='PASS_PRIVATE_RUNTIME' and r['passed']==r['total']==len(r['checks'])==44 and all(x['pass'] for x in r['checks']) and [x['name'] for x in r['checks']]==[x['name'] for x in local['checks']],'Linux replay mismatch')
        summary['linux_report_sha256']=sha(lr);print('PASS_PRIVATE_AND_LINUX_EVIDENCE',flush=True)
        # Read only pinned historical tests; copy to evidence to prevent bytecode or changes in source.
        tests=out/'Test_Code';tests.mkdir()
        for n,h in PINS.items():
            src=root/TESTS/n;need(src.is_file() and sha(src)==h,'Historical test changed: '+n);(tests/n).write_bytes(src.read_bytes());need(sha(tests/n)==h,'Test copy mismatch')
        bpy=a.browser_python or Path(os.environ.get('BROWSER_PY',str(HOME/'.venvs/HbA1c_Figure7_Browser/bin/python')))
        need(bpy.is_file(),'Existing browser Python missing; use --browser-python (do not install into model environment)')
        raw=subprocess.check_output([str(bpy),'-B','-c','from playwright.sync_api import sync_playwright\nimport importlib.metadata as m\nwith sync_playwright() as p: print(m.version("playwright")); print(p.chromium.executable_path)'],env=env,text=True).splitlines();need(len(raw)==2,'Browser environment query failed')
        exe=a.browser_executable or next((x for x in (Path(raw[1]),Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),Path('/Applications/Chromium.app/Contents/MacOS/Chromium')) if x.is_file()),None)
        need(exe is not None and exe.is_file(),'Existing Chromium missing; use --browser-executable')
        summary['playwright_version']=raw[0];summary['browser_executable']=str(exe);print('BROWSER_ENV',raw[0],exe,flush=True)
        with socket.socket() as sock:sock.bind(('127.0.0.1',a.port))
        url=f'http://127.0.0.1:{a.port}';web=c/'web';expected=c/'evidence/Synthetic_Model_Comparison.json'
        # No external requests from launcher; historical tests intercept browser page requests.
        def suite(label,n,args,report,count):
            cmd=[str(bpy),'-B',str(tests/n),*map(str,args),'--browser-executable',str(exe)]
            print('RUN',label,flush=True)
            with (out/(label+'.log')).open('w',encoding='utf-8') as log:
                proc=subprocess.Popen(cmd,cwd=out,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
                for line in proc.stdout:print(line,end='',flush=True);log.write(line);log.flush()
                rc=proc.wait()
            rr=read(report) if report.is_file() else {};checks=rr.get('checks') or [x for g in rr.get('groups',{}).values() for x in g];passed=sum(x.get('pass') is True for x in checks)
            ok=rc==0 and rr.get('status')=='PASS_PENDING_REVIEW' and len(checks)==passed==count
            summary['suites'].append({'name':label,'status':'PASS' if ok else 'FAIL','passed':passed,'total':len(checks),'expected':count,'report':str(report.relative_to(out))});dump(out/'Browser_Verification_Summary.json',summary)
            need(ok,'Suite failed: '+label);print('PASS_SUITE',label,passed,'/',count,flush=True)
        # Start only after offline suites; original web and models are not modified.
        suite('US_Regression','us_regression.py',['--web',web,'--lock',web/'Approved_Reference_Thresholds.json','--report',out/'US_Regression.json'],out/'US_Regression.json',78)
        suite('Research_Offline_Regression','research_regression.py',['--web',web,'--report',out/'Research_Offline_Regression.json'],out/'Research_Offline_Regression.json',166)
        suite('Layout_Regression','layout_regression.py',['--web',web,'--out',out/'Layout_Regression'],out/'Layout_Regression/Visual_Regression.json',26)
        with (out/'Private_Service.log').open('w',encoding='utf-8') as log:
            child=subprocess.Popen([sys.executable,'-B',str(c/'run_private.py'),'--serve','--port',str(a.port)],cwd=c,env=env,stdout=log,stderr=subprocess.STDOUT)
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));deadline=time.monotonic()+240
            while True:
                need(child.poll() is None,'Independent server exited; see Private_Service.log')
                try:
                    with opener.open(url+'/api/health',timeout=3) as f:health=json.load(f)
                    if health.get('status')=='ready' and set(health.get('models',[]))=={'S5_KR','S7_KR','S10_KR'}:break
                except (OSError,ValueError):pass
                need(time.monotonic()<deadline,'Independent server readiness timeout');time.sleep(1)
            with opener.open(url+'/',timeout=10) as f:need(hashlib.sha256(f.read()).hexdigest()==HTML,'Served HTML mismatch')
            suite('Korean_Browser_Regression','korean_regression.py',['--url',url,'--expected',expected,'--report',out/'Korean_Browser_Regression.json'],out/'Korean_Browser_Regression.json',77)
            suite('Research_Live_Regression','research_regression.py',['--web',web,'--url',url,'--expected',expected,'--report',out/'Research_Live_Regression.json'],out/'Research_Live_Regression.json',13)
        verify(c);need(sha(c/'Manifest.json')==manifest_sha and sha(c/'Runtime_Verification.json')==local_sha,'Candidate evidence changed')
        summary.update(status='PASS_STAGE42B3_5_PRIVATE_BROWSER_REPLAY',passed=sum(x['passed'] for x in summary['suites']),total=sum(x['total'] for x in summary['suites']))
        print(summary['status'],summary['passed'],'/',summary['total'],flush=True)
    except Exception as e:summary['error']=str(e);raise
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=15)
            except subprocess.TimeoutExpired:child.kill();child.wait()
        dump(out/'Browser_Verification_Summary.json',summary);print('EVIDENCE_DIR:',out,flush=True);print('Private only. No installs, model uploads, public release or Git changes.',flush=True)

if __name__=='__main__':
    try:main()
    except Exception as e:print('STAGE42B3_5_BLOCKED:',e,file=sys.stderr);sys.exit(1)
