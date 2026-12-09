#!/usr/bin/env python3
"""Single local entry point for the selected Visual UI Plus research application.
Preserves Stage 41H and all historical approvals; creates new evidence only.
"""
from __future__ import annotations
import argparse, datetime, hashlib, importlib.util, json, os, signal, socket, subprocess, sys, tempfile, time, traceback, zipfile
from pathlib import Path
sys.dont_write_bytecode = True
import serve_visual as visual
HERE=Path(__file__).resolve().parent
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution')
QC=Path('14_Quality_Control_and_Audit/Stage41/Final_Web_Acceptance')
H_ENTRY=PIPE/'stages/Stage 41H_Final_Local_Release.py'
H_MANIFEST_SHA='442783a51feddbc5b424cd79189d7830540c47181a07060f180c4035f250fadc'

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def dump(p,obj):
    p.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def stamp(): return datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def file_pins():
    pins=read(HERE/'Package_Hashes.json')['files_sha256']
    for n,h in pins.items():
        p=HERE/n;need(p.is_file() and not p.is_symlink() and sha(p)==h,'Final package asset missing/changed: '+n)
    return pins

def preflight(root):
    pins=file_pins();arc=root/visual.ARCHIVE
    need(sha(arc/'Stage41H_Manifest.json')==H_MANIFEST_SHA,'Unexpected Stage41H manifest; preserve archive and inspect')
    m=read(arc/'Stage41H_Manifest.json')
    need(sha(root/H_ENTRY)==sha(arc/'Delivery_Code/Stage 41H_Final_Local_Release.py'),'Original Stage41H launch code differs from archived source')
    spec=importlib.util.spec_from_file_location('original_stage41h',root/H_ENTRY)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    oldpins=mod.load_pins(root)
    mod.exact(arc,{**m['outputs_sha256'],'Stage41H_Manifest.json':H_MANIFEST_SHA})
    mod.validate(root,oldpins)
    web=arc/'Approved_Web';original=(web/'index.html').read_bytes();page=visual.compose(original)
    for n,h in m['approved_web_sha256'].items():need(sha(web/n)==h,'Approved asset changed: '+n)
    print('Final application assets, historical archive, and original model-environment validation: PASS',flush=True)
    return arc,original,page,pins

def listening(port):
    with socket.socket() as s:
        s.settimeout(.5);return s.connect_ex(('127.0.0.1',port))==0

def assert_upstream(port,original):
    st,body,h=visual.upstream(port,'GET','/');need(st==200 and body==original and h.get('cache-control')=='no-store' and "connect-src 'self'" in h.get('content-security-policy',''),'Port does not serve the approved original HTML/security policy')
    st,body,_=visual.upstream(port,'GET','/api/health');r=json.loads(body);need(st==200 and r.get('status')=='ready' and set(r.get('models',[]))==visual.MODELS,'Original Korean service not ready')

def assert_final(port,page):
    st,body,h=visual.upstream(port,'GET','/');need(st==200 and body==page and h.get('cache-control')=='no-store' and h.get('content-security-policy')==visual.CSP,'Final served HTML or security headers differ')
    st,body,_=visual.upstream(port,'GET','/api/health');r=json.loads(body);need(st==200 and r.get('status')=='ready' and set(r.get('models',[]))==visual.MODELS,'Final Korean service not ready')

def serve(root,a,original,page):
    need(not listening(a.port),f'Final port {a.port} is occupied. Stop the old Visual UI Plus in its own terminal (Ctrl+C), then retry. No processes were terminated.')
    child=None
    try:
        if listening(a.upstream_port):
            assert_upstream(a.upstream_port,original);print('Existing approved loopback service reused; it will not be stopped by this launcher.',flush=True)
        else:
            print('Starting original Stage 41H service...',flush=True)
            child=subprocess.Popen([sys.executable,str(root/H_ENTRY),'--project-root',str(root),'--serve','--port',str(a.upstream_port)],cwd=root,start_new_session=True)
            deadline=time.monotonic()+600
            while not listening(a.upstream_port):
                need(child.poll() is None,'Original service exited; inspect its terminal output');need(time.monotonic()<deadline,'Original service startup timeout');time.sleep(.5)
            assert_upstream(a.upstream_port,original)
        with visual.server_for(original,a.upstream_port,a.port) as server:
            print(f'FINAL VISUAL APPLICATION: http://127.0.0.1:{a.port}/',flush=True)
            print('Local research use only. Ctrl+C stops the final application; only an upstream started by this launcher will also stop.',flush=True)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
    finally:
        if child is not None and child.poll() is None:
            os.killpg(child.pid,signal.SIGTERM)
            try:child.wait(timeout=15)
            except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()

def browser_env(a,root):
    candidates=[a.browser_python,os.environ.get('BROWSER_PY'),str(Path.home()/'.venvs/HbA1c_Figure7_Browser/bin/python')]
    py=None
    for c in candidates:
        if c and Path(c).is_file() and subprocess.run([str(c),'-c','from playwright.sync_api import sync_playwright'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0:
            py=str(Path(c).absolute());break
    need(py is not None,'No independent Playwright Python found. Set BROWSER_PY to the existing browser environment. Do not install into the model .venv.')
    # Do not resolve the executable symlink: preserve the venv identity.
    env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1'
    custom=Path(py).parent.parent/'browsers'
    if custom.is_dir() and 'PLAYWRIGHT_BROWSERS_PATH' not in env:env['PLAYWRIGHT_BROWSERS_PATH']=str(custom)
    if a.browser_executable:exe=str(a.browser_executable)
    else:
        raw=subprocess.check_output([py,'-c','from playwright.sync_api import sync_playwright\nwith sync_playwright() as p: print(p.chromium.executable_path)'],env=env,text=True).strip()
        exe=next((str(x) for x in [Path(raw),Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),Path('/Applications/Chromium.app/Contents/MacOS/Chromium')] if x.is_file()),None)
    need(exe and Path(exe).is_file(),'Chromium executable not found. Install it in the independent browser environment or provide --browser-executable.')
    return py,exe,env

def verify(root,a,arc,original,page,pins):
    run='Stage41_Final_Visual_'+stamp();out=root/QC/run;out.mkdir(parents=True,exist_ok=False)
    report={'run_id':run,'status':'FAIL_OR_BLOCKED','scope':'New final visual release software acceptance; historical tests are separate; no statistical experiments or clinical validation','historical_software_checks':374,'historical_local_smoke_checks':8,'original_archive_manifest_sha256':H_MANIFEST_SHA,'served_final_html_sha256':visual.sha(page),'package_sha256':pins,'suites':[],'public_release':False,'figure7_frozen':False,'stage41_freeze':False,'clinical_validation':False}
    error=None
    try:
        assert_upstream(a.upstream_port,original);assert_final(a.port,page)
        py,exe,env=browser_env(a,root);report['browser_python']=py;report['browser_executable']=exe
        (out/'Browser_Environment.txt').write_bytes(subprocess.check_output([py,'-m','pip','freeze'],env=env))
        with tempfile.TemporaryDirectory(prefix='hba1c_final_') as tmp:
            web=Path(tmp);(web/'index.html').write_bytes(page)
            for n in ('Research_Data.json','synthetic_fixtures.json','Approved_Reference_Thresholds.json'):(web/n).write_bytes((arc/'Approved_Web'/n).read_bytes())
            kr=arc/'Reviewer_Supplement/Evidence/Synthetic_Model_Comparison.json';need(sha(kr)=='1ab4832739443732e27994f1cb9f55a835b164514b37110bc2797b1980dd2554','Korean reference evidence hash changed')
            base=f'http://127.0.0.1:{a.port}'
            def suite(name,script,args,reportpath,count=None):
                print('\n========== '+name+' ==========',flush=True)
                cmd=[py,str(HERE/'tests'/script),*map(str,args),'--browser-executable',exe]
                rc=subprocess.run(cmd,env=env,cwd=root).returncode
                rr=read(reportpath) if reportpath.is_file() else {};checks=rr.get('checks') or [r for g in rr.get('groups',{}).values() for r in g]
                n=len(checks);passed=sum(x.get('pass') is True for x in checks);ok=rc==0 and rr.get('status')==('PASS_PENDING_AUTHOR_REVIEW' if name=='Final live presentation' else 'PASS_PENDING_REVIEW')
                ok=bool(ok and n>0 and passed==n and (count is None or n==count))
                report['suites'].append({'name':name,'checks':n,'passed':passed,'pass':ok,'report':str(reportpath.relative_to(out))});need(ok,'Suite failed: '+name)
            p=out/'US_Regression.json';suite('US regression (updated reference scope)','us_regression.py',['--web',web,'--lock',web/'Approved_Reference_Thresholds.json','--report',p],p,78)
            p=out/'Research_Offline_Regression.json';suite('Research aggregate regression','research_regression.py',['--web',web,'--report',p],p,166)
            layout=out/'Layout_Regression';suite('Desktop and mobile offline layout','layout_regression.py',['--web',web,'--out',layout],layout/'Visual_Regression.json',26)
            p=out/'Korean_Browser_Regression.json';suite('Korean real model and API regression','korean_regression.py',['--url',base,'--expected',kr,'--report',p],p,77)
            p=out/'Research_Live_Regression.json';suite('Real Korean source transfer and recalibration','research_regression.py',['--web',web,'--url',base,'--expected',kr,'--report',p],p,13)
            live=out/'Live_Presentation';suite('Final live presentation','final_live.py',['--project-root',root,'--port',a.port,'--upstream-port',a.upstream_port,'--out',live,'--no-export'],live/'Figure_07_Presentation_QC.json')
        # Reconfirm original archive and exact served composition after all tests.
        preflight(root);assert_upstream(a.upstream_port,original);assert_final(a.port,page)
        report['status']='PASS_PENDING_AUTHOR_REVIEW';report['screenshot_sha256']=sha(out/'Live_Presentation/Figure_07_Live_Presentation.png')
    except BaseException as e:
        error=e;report['error']=type(e).__name__+': '+str(e);(out/'Failure_Trace.txt').write_text(traceback.format_exc(),encoding='utf-8')
    report['new_checks_total']=sum(x['checks'] for x in report['suites']);report['new_checks_passed']=sum(x['passed'] for x in report['suites']);report['outputs_sha256']={p.relative_to(out).as_posix():sha(p) for p in sorted(out.rglob('*')) if p.is_file()}
    dump(out/'Final_Web_Acceptance.json',report)
    dest=Path.home()/'Downloads'/(run+('_PASS_PENDING_REVIEW' if error is None else '_FAILED')+'_PRIVATE_Evidence.zip');dest.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(out.rglob('*')):
            if p.is_file():z.write(p,p.relative_to(out).as_posix())
    with zipfile.ZipFile(dest) as z:need(z.testzip() is None,'Evidence ZIP integrity failure')
    print('Acceptance:',report['status'],'\nEvidence ZIP:',dest,'\nFigure 7 and final release not frozen; author review required.',flush=True)
    if error is not None:raise SystemExit(1)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project-root',required=True,type=Path);mode=p.add_mutually_exclusive_group(required=True);mode.add_argument('--serve',action='store_true');mode.add_argument('--verify',action='store_true');p.add_argument('--upstream-port',type=int,default=8765);p.add_argument('--port',type=int,default=8767);p.add_argument('--browser-python');p.add_argument('--browser-executable',type=Path);a=p.parse_args();need(1<=a.port<=65535 and 1<=a.upstream_port<=65535 and a.port!=a.upstream_port,'Use two distinct valid ports');root=a.project_root.resolve();arc,original,page,pins=preflight(root)
    if a.serve:serve(root,a,original,page)
    else:verify(root,a,arc,original,page,pins)
if __name__=='__main__':main()
