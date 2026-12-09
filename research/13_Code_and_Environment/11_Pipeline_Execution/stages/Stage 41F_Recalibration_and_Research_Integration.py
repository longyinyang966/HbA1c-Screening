#!/usr/bin/env python3
"""Formal Stage41F-3 approval + Stage41F-4 existing research results integration."""
import argparse,hashlib,importlib.util,json,os,subprocess,sys,traceback,zipfile
from datetime import datetime,timezone
from pathlib import Path
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution');STAGE=PIPE/'stage_support/Stage41';SUP=STAGE/'Korean_Integration';REC=SUP/'Reset_Manifest_Recovery';F4=STAGE/'Recalibration_Integration';QC=Path('14_Quality_Control_and_Audit/Stage41');SOURCE=STAGE/'HbA1c_Web_US_KR_Reset_Manifest';WEB=STAGE/'HbA1c_Web_Research_Results'
ENV={'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','VECLIB_MAXIMUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1','TOKENIZERS_PARALLELISM':'false','PYTHONDONTWRITEBYTECODE':'1'}
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def blob(x):return (json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
def write(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():need(p.is_file() and not p.is_symlink() and p.read_bytes()==b,'Existing file differs; no overwrite: '+str(p));return
    with p.open('xb') as f:f.write(b)
def dump(p,x):write(p,blob(x))
def tree(p):return {x.relative_to(p).as_posix():sha(x) for x in sorted(p.rglob('*')) if x.is_file()}
def verify(root,paths):
    for n,h in paths.items():
        p=root/n;need(p.resolve().is_relative_to(root.resolve()) and p.is_file() and sha(p)==h,'Missing or changed signed source: '+str(p))
def archive(d,out):
    out.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for n in tree(d):z.write(d/n,n)
    with zipfile.ZipFile(out) as z:need(z.testzip() is None,'ZIP verification failed')
    return out

def previous(root,pins):
    prev=root/QC/'Independent_Audits'/pins['previous_run'];m=read(prev/'Recovery_Manifest.json');need(sha(prev/'Recovery_Manifest.json')==pins['previous_manifest_sha256'],'Stage41F3 reviewed manifest changed')
    need(m['run_id']==pins['previous_run'] and m['status']=='PASS_PENDING_REVIEW' and m['error'] is None and m['historical_model_fingerprints']==3 and m['historical_model_failed']==0 and m['synthetic_predictions']==18 and m['synthetic_failed']==0 and m['us_browser_checks']==92 and m['korean_browser_checks']==77 and m['korean_browser_failed']==0,'Prior run not eligible')
    verify(prev,m['outputs_sha256']);need(tree(prev)=={**m['outputs_sha256'],'Recovery_Manifest.json':pins['previous_manifest_sha256']},'Prior evidence tree differs')
    verify(root/SOURCE,m['web_files_sha256']);need(tree(root/SOURCE)==m['web_files_sha256'],'Previous web inventory changed')
    verify(root/REC,m['recovery_code_sha256']);need(tree(root/REC)==m['recovery_code_sha256'],'Recovery code inventory changed')
    for n,h in m['outputs_sha256'].items():
        if n.startswith('Original_Code/'):
            verify(root/SUP,{n.split('/',1)[1]:h})
    assets=read(prev/'Frozen_Model_Assets.json');verify(root,assets['files_sha256'])
    hist=read(prev/'Historical_Model_Replay.json');need(len(hist)==3 and all(r['passed'] and r['actual']==r['expected'] for r in hist),'Historical fingerprint failed')
    syn=read(prev/'Synthetic_Model_Comparison.json');need(len(syn['rows'])==18 and all(r['passed'] and abs(r['singleton']-r['batch'])<=1e-6 for r in syn['rows']),'Synthetic prediction evidence failed')
    us=read(prev/'US_Regression.json');kr=read(prev/'Korean_Browser_Regression.json');check_us(us);check_browser(kr,77)
    need(sum(r.get('event')=='response' and r.get('status')==200 and r.get('path')=='/api/kr/predict' for r in kr['network'])==18,'Korean actual network response evidence missing')
    origpins=read(root/SUP/'Reviewed_Pins.json');verify(root,origpins['korean_lineage']);verify(root,origpins['registration']);verify(root/origpins['fixed_approval_dir'],origpins['fixed_approval_files']);verify(root/origpins['web_regression_dir'],origpins['web_regression_files']);verify(root/origpins['previous_web'],origpins['previous_web_files'])
    cap=root/QC/'Approvals'/Path(origpins['capacity_run']).name;verify(cap,read(cap/'Approval_File_Hashes.json'));need(sha(cap/'Stage41F2b_Human_Approval.json')==m['approval_sha256'] and sha(cap/'Approved_Capacity_Web_Data.json')==sha(root/SOURCE/'Approved_Capacity_Web_Data.json'),'Capacity approval changed')
    need(sha(root/origpins['web_regression_dir']/'regression.py')==pins['us_regression_sha256'],'US regression script changed');return prev,m,origpins,assets

def check_us(us):
    need(us['status']=='PASS_PENDING_REVIEW' and {k:len(v) for k,v in us['groups'].items()}=={'historical_C':24,'historical_D':24,'fixed_reference':44} and all(r['pass'] for v in us['groups'].values() for r in v) and not us['page_errors'] and not us['remote_requests'] and us['prediction_count']==396 and us['max_prediction_error']<=1e-12,'US regression not passed')
def check_browser(rep,n):
    need(rep['status']=='PASS_PENDING_REVIEW' and len(rep['checks'])==n and len({r['name'] for r in rep['checks']})==n and all(r['pass'] for r in rep['checks']) and not rep['page_errors'] and not rep['external_requests'],'Browser regression not passed: '+str(rep.get('error','check failure')))

def approve(root,prev,m,authorized):
    d=root/QC/'Approvals'/prev.name;ap=d/'Stage41F3_Human_Approval.json';sourcehash=sha(prev/'Recovery_Manifest.json')
    if ap.exists():
        a=read(ap);need(a['status']=='APPROVED_FROZEN_MODEL_WEB_INTEGRATION_ONLY' and a['source_manifest_sha256']==sourcehash and a['source_run']==prev.name,'Existing approval differs');verify(d,read(d/'Approval_File_Hashes.json'));print('Stage41F-3: existing approval verified',flush=True);return d
    need(authorized,'Explicit --approve-f3 required');need(not d.exists(),'Incomplete approval directory exists; no overwrite')
    for n in tree(prev):write(d/'Source'/n,(prev/n).read_bytes())
    dump(ap,{'status':'APPROVED_FROZEN_MODEL_WEB_INTEGRATION_ONLY','created_utc':stamp(),'source_run':prev.name,'source_manifest_sha256':sourcehash,'source_web_sha256':m['web_files_sha256'],'human_authorization':'Researcher approved all Stage41F-3 results and invoked --approve-f3','scope':'Six frozen models, original 169 software checks, local research demo only','US_browser_checks':92,'KR_browser_checks':77,'no_training':True,'no_new_statistical_inference':True,'clinical_validation':False,'public_release':False,'stage41_freeze':False})
    dump(d/'Approval_File_Hashes.json',tree(d));out=archive(d,Path.home()/'Downloads'/('Stage41F3_Approval_Evidence_'+stamp()+'.zip'));print('Stage41F-3: APPROVED_FROZEN_MODEL_WEB_INTEGRATION_ONLY\nApproval evidence:',out,flush=True);return d

def build(root,pins,approval):
    from build_web import build as render
    web=root/WEB;files=render(root,root/SOURCE,web,pins['sources'],sha(approval/'Stage41F3_Human_Approval.json'))
    if web.exists():need(tree(web)=={n:digest(b) for n,b in files.items()},'Candidate differs; no overwrite')
    else:
        web.mkdir(parents=True,exist_ok=False)
        for n,b in files.items():write(web/n,b)
    bm=read(web/'Web_Build_Manifest.json');verify(web,bm['files_sha256']);need(tree(web)=={n:digest(b) for n,b in files.items()},'Build inventory mismatch');return web

def main():
    p=argparse.ArgumentParser();p.add_argument('--project-root',type=Path,required=True);p.add_argument('--approve-f3',action='store_true');p.add_argument('--browser-python');p.add_argument('--browser-executable');p.add_argument('--serve',action='store_true');p.add_argument('--verified-run');p.add_argument('--port',type=int,default=8765);a=p.parse_args();root=a.project_root.resolve();sys.dont_write_bytecode=True
    if any(os.environ.get(k)!=v for k,v in ENV.items()) or 'KMP_DUPLICATE_LIB_OK' in os.environ:
        env={**os.environ,**ENV};env.pop('KMP_DUPLICATE_LIB_OK',None);return subprocess.call([sys.executable,str(Path(__file__).resolve()),*sys.argv[1:]],env=env)
    sys.path[:0]=[str(root/F4),str(root/REC),str(root/SUP)]
    from kr_engine import Engine
    from recover import with_server
    pins=read(root/F4/'Reviewed_Pins.json');verify(root,read(root/F4/'Installation_Hashes.json')['files_sha256']);prev,m,origpins,assets=previous(root,pins)
    # Approval is independent of F4; do not withdraw a valid approval if F4 fails.
    approval=approve(root,prev,m,a.approve_f3);appsha=sha(approval/'Stage41F3_Human_Approval.json')
    verify(root,pins['sources']);web=build(root,pins,approval);lock=read(web/'Approved_Reference_Thresholds.json')
    if a.serve:
        need(a.verified_run and Path(a.verified_run).name==a.verified_run and a.verified_run.startswith('Stage41F4_Research_Integration_'),'Specify successful F4 run ID');run=root/QC/'Independent_Audits'/a.verified_run;rr=read(run/'Stage41F4_Manifest.json');need(rr['status']=='PASS_PENDING_REVIEW' and rr['stage41f3_approval_sha256']==appsha and rr['web_files_sha256']==tree(web),'F4 run not verified');verify(run,rr['outputs_sha256']);eng=Engine(root,origpins)
        try:with_server(eng,web,lock,a.port,None,None)
        finally:eng.close();verify(root,assets['files_sha256'])
        return 0
    run=root/QC/'Independent_Audits'/('Stage41F4_Research_Integration_'+stamp());run.mkdir(parents=True,exist_ok=False);status='FAIL_OR_BLOCKED';error=None;eng=None;us={};kr={};off={};live={}
    try:
        need(a.browser_python and Path(a.browser_python).is_file() and a.browser_executable and Path(a.browser_executable).is_file(),'Missing browser runtime')
        oldreg=root/origpins['web_regression_dir']/'regression.py';cmd=[a.browser_python,str(oldreg),'--web',str(web),'--lock',str(web/'Approved_Reference_Thresholds.json'),'--browser-executable',a.browser_executable,'--report',str(run/'US_Regression.json')];ret=subprocess.run(cmd,check=False);us=read(run/'US_Regression.json');need(ret.returncode==0,'US regression exit');check_us(us)
        base=[a.browser_python,str(root/F4/'browser_test.py'),'--web',str(web),'--browser-executable',a.browser_executable];ret=subprocess.run(base+['--report',str(run/'Research_Offline_Regression.json')],check=False);off=read(run/'Research_Offline_Regression.json');need(ret.returncode==0,'Research offline regression exit');check_browser(off,166)
        eng=Engine(root,origpins);need(eng.signed==assets['files_sha256'],'Frozen Korean asset set changed')
        # Reuse the signed 18 hypothetical examples, without re-running survey data or refitting.
        exp=prev/'Synthetic_Model_Comparison.json';cmd=[a.browser_python,str(root/REC/'kr_browser_recovery_test.py'),'--expected',str(exp),'--report',str(run/'Korean_Browser_Regression.json'),'--browser-executable',a.browser_executable]
        ret=with_server(eng,web,lock,0,cmd,run);kr=read(run/'Korean_Browser_Regression.json');need(ret==0,'Korean regression exit');check_browser(kr,77)
        (run/'Live').mkdir();ret=with_server(eng,web,lock,0,base+['--report',str(run/'Research_Live_Regression.json'),'--expected',str(exp)],run/'Live');live=read(run/'Research_Live_Regression.json');need(ret==0,'Research live regression exit');check_browser(live,13)
        verify(root,assets['files_sha256']);verify(root,pins['sources']);verify(root/SOURCE,m['web_files_sha256']);verify(prev,m['outputs_sha256']);need(build(root,pins,approval)==web,'Candidate drift');status='PASS_PENDING_REVIEW'
    except Exception as e:
        error=type(e).__name__+': '+str(e);print('STOP:',error,flush=True);write(run/'Failure_Trace.txt',traceback.format_exc().encode())
    finally:
        if eng:eng.close()
    for n in tree(root/F4):write(run/'Code'/n,(root/F4/n).read_bytes())
    write(run/'Code'/Path(__file__).name,Path(__file__).read_bytes());write(run/'Source'/'Stage41F3_Human_Approval.json',(approval/'Stage41F3_Human_Approval.json').read_bytes());write(run/'Source'/'Recovery_Manifest.json',(prev/'Recovery_Manifest.json').read_bytes());write(run/'Source'/'Synthetic_Model_Comparison.json',(prev/'Synthetic_Model_Comparison.json').read_bytes())
    for n in pins['sources']:write(run/'Source'/Path(n).name,(root/n).read_bytes())
    for n in tree(web):write(run/'Web'/n,(web/n).read_bytes())
    dump(run/'Stage41F4_Manifest.json',{'status':status,'run_id':run.name,'stage41f3_approval_sha256':appsha,'prior_manifest_sha256':pins['previous_manifest_sha256'],'sources_sha256':pins['sources'],'web_files_sha256':tree(web),'us_browser_checks':sum(len(x) for x in us.get('groups',{}).values()),'korean_browser_checks':len(kr.get('checks',[])),'research_offline_checks':len(off.get('checks',[])),'research_live_checks':len(live.get('checks',[])),'parameters':12,'validation_rows':18,'capacity_rows':120,'outputs_sha256':tree(run),'error':error,'no_training':True,'no_new_statistical_inference':True,'individual_records_exported':False,'clinical_validation':False,'public_release':False,'stage41_freeze':False})
    out=archive(run,Path.home()/'Downloads'/(run.name+'_Evidence.zip'));print('Stage41F-4:',status,'\nEvidence:',out,'\nRun ID:',run.name,flush=True);return 0 if status=='PASS_PENDING_REVIEW' else 1
if __name__=='__main__':raise SystemExit(main())
