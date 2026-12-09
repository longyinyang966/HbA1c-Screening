#!/usr/bin/env python3
"""Stage41F-2b approval + Stage41F-3 local frozen Korean inference; append-only."""
import argparse,csv,hashlib,json,os,shutil,subprocess,sys,threading,zipfile,math
from datetime import datetime,timezone
from pathlib import Path
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution');SUP=PIPE/'stage_support/Stage41/Korean_Integration';QC=Path('14_Quality_Control_and_Audit/Stage41');WEB=PIPE/'stage_support/Stage41/HbA1c_Web_US_KR';ENTRY=PIPE/'stages/Stage 41F_Korean_Frozen_Model_Integration.py'

def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def blob(v):return (json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
def write(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():need(p.is_file() and p.read_bytes()==b,'Existing file differs; no overwrite: '+str(p));return
    with p.open('xb') as f:f.write(b)
def dump(p,v):write(p,blob(v))
def tree(p):return {x.relative_to(p).as_posix():sha(x) for x in sorted(p.rglob('*')) if x.is_file()}
def archive(d,out):
    out.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(d.rglob('*')):
            if p.is_file():z.write(p,p.relative_to(d).as_posix())
    return out

def validate_capacity(root,pins,authorized):
    from kr_engine import verify
    verify(root,pins['capacity_inputs']);verify(root,pins['capacity_install']);src=root/pins['capacity_run'];verify(src,pins['capacity_files']);m=load(src/'Stage41F2b_Manifest.json')
    need(m['status']=='PASS_PENDING_REVIEW' and m['inputs_all_verified'] is True and m['comparisons']==320 and m['failed']==0 and m['cohorts']==4 and m['n_f4']==18821,'Capacity manifest not eligible')
    rows=list(csv.DictReader((src/'Historical_Comparison.csv').open()));keys={(r['target'],r['capacity'],r['source'],r['metric']) for r in rows};need(len(rows)==len(keys)==320,'Capacity check count mismatch')
    for r in rows:
        d=abs(float(r['recomputed'])-float(r['historical']));need(math.isfinite(d) and d<=1e-10 and abs(d-float(r['abs_error']))<=1e-12 and r['status']=='PASS','Capacity comparison mismatch')
    cand=load(src/'Capacity_Web_Data_CANDIDATE.json');need(len(cand['rows'])==16 and len({(r['target'],r['capacity']) for r in cand['rows']})==16 and all(r['strategy']=='S5_LOCAL' for r in cand['rows']),'Web data mismatch')
    dst=root/QC/'Approvals'/src.name;ap=dst/'Stage41F2b_Human_Approval.json';approved=dst/'Approved_Capacity_Web_Data.json'
    if ap.exists():
        a=load(ap);need(a['status']=='APPROVED_CAPACITY_REPLAY_ONLY' and a['source_manifest_sha256']==sha(src/'Stage41F2b_Manifest.json') and a['approved_web_data_sha256']==sha(approved),'Existing approval differs');verify(dst,load(dst/'Approval_File_Hashes.json'));print('Stage41F-2b: existing approval verified',flush=True);return dst
    need(authorized,'Explicit --approve-capacity required');need(not dst.exists(),'Incomplete approval directory exists; no overwrite')
    for n in pins['capacity_files']:write(dst/'Source'/n,(src/n).read_bytes())
    cand['status']='APPROVED_CAPACITY_REPLAY_ONLY';cand['source_candidate_sha256']=sha(src/'Capacity_Web_Data_CANDIDATE.json');dump(approved,cand)
    dump(ap,{'status':'APPROVED_CAPACITY_REPLAY_ONLY','created_utc':stamp(),'source_run':src.name,'source_manifest_sha256':sha(src/'Stage41F2b_Manifest.json'),'approved_web_data_sha256':sha(approved),'approval_scope':'Existing S5_LOCAL capacity descriptive replay, 16 combinations, 320 checks; web display only','human_authorization':'Researcher approved Stage41F-2b and explicitly invoked --approve-capacity','input_hashes_verified':len(pins['capacity_inputs']),'comparison_count':320,'new_statistical_inference':False,'clinical_validation':False,'public_release':False,'stage41_freeze':False})
    for n in ['Reviewed_Pins.json','kr_engine.py','kr_web.py','kr_browser_test.py','Historical_Stage17_Replay_Summary.csv','Installation_Hashes.json']:
        write(dst/'Code'/n,(root/SUP/n).read_bytes())
    write(dst/'Code'/ENTRY.name,(root/ENTRY).read_bytes());dump(dst/'Approval_File_Hashes.json',tree(dst));out=archive(dst,Path.home()/'Downloads'/('Stage41F2b_Approval_Evidence_'+stamp()+'.zip'));print('Stage41F-2b: APPROVED_CAPACITY_REPLAY_ONLY\nApproval evidence:',out,flush=True);return dst

def previous(root,pins):
    from kr_engine import verify
    verify(root,pins['registration']);verify(root/pins['fixed_approval_dir'],pins['fixed_approval_files']);verify(root/pins['web_regression_dir'],pins['web_regression_files']);verify(root/pins['previous_web'],pins['previous_web_files']);old=root/pins['previous_web'];lock=load(old/'Approved_Reference_Thresholds.json');need(lock['status']=='APPROVED_FIXED_REFERENCE_ONLY','Fixed reference not approved');return old,lock

def build(root,old,lock,approval):
    from kr_web import build as build_html
    # The original US code and statistical assets remain byte-identical.
    web=root/WEB;files={n:(old/n).read_bytes() for n in ['model_specs.json','synthetic_fixtures.json','Approved_Reference_Thresholds.json','Approved_Fixed_Threshold_Results.csv']};files['index.html']=build_html((old/'index.html').read_text(),lock['thresholds']['KR']).encode();files['Approved_Capacity_Web_Data.json']=(approval/'Approved_Capacity_Web_Data.json').read_bytes();files['README_中文.txt']='本地研究原型；美国模型在浏览器计算；韩国模型需正式 --serve 命令启动已核验的冻结推理服务。仅使用假设案例，未批准公开或临床使用。容量数据已归档，后续41F-4统一接入。\n'.encode();manifest={'status':'LOCAL_RESEARCH_CANDIDATE','source_html_sha256':sha(old/'index.html'),'approval_sha256':sha(approval/'Stage41F2b_Human_Approval.json'),'locked_thresholds_sha256':sha(old/'Approved_Reference_Thresholds.json'),'models':['S5_US','S7_US','S10_US','S5_KR','S7_KR','S10_KR'],'fixed_reference_models':['S5_US','S5_KR'],'files_sha256':{n:hashlib.sha256(b).hexdigest() for n,b in sorted(files.items())},'public_release':False,'clinical_validation':False};files['Web_Build_Manifest.json']=blob(manifest)
    if web.exists():need(set(tree(web))==set(files),'Existing candidate incomplete or extra files; no overwrite')
    for n,b in files.items():write(web/n,b)
    return web

def main():
    p=argparse.ArgumentParser();p.add_argument('--project-root',type=Path,required=True);p.add_argument('--approve-capacity',action='store_true');p.add_argument('--browser-python');p.add_argument('--browser-executable');p.add_argument('--serve',action='store_true');p.add_argument('--verified-run');p.add_argument('--port',type=int,default=8765);a=p.parse_args();root=a.project_root.resolve();sys.dont_write_bytecode=True;sys.path.insert(0,str(root/SUP));from kr_engine import Engine,ENV,verify;from kr_web import create_server
    # For numerical libraries, launch the registered process with the original isolated environment.
    if any(os.environ.get(k)!=v for k,v in ENV.items()) or 'KMP_DUPLICATE_LIB_OK' in os.environ:
        env={**os.environ,**ENV};env.pop('KMP_DUPLICATE_LIB_OK',None);env['PYTHONDONTWRITEBYTECODE']='1';return subprocess.call([sys.executable,str(Path(__file__).resolve()),*sys.argv[1:]],env=env)
    pins=load(root/SUP/'Reviewed_Pins.json');verify(root,load(root/SUP/'Installation_Hashes.json')['files_sha256']);old,lock=previous(root,pins);approval=validate_capacity(root,pins,a.approve_capacity)
    if a.serve:
        need(a.verified_run and Path(a.verified_run).name==a.verified_run and a.verified_run.startswith('Stage41F3_Korean_Integration_'),'Specify a verified run from the terminal output');run=root/QC/'Independent_Audits'/a.verified_run;m=load(run/'Stage41F3_Manifest.json');need(m['status']=='PASS_PENDING_REVIEW' and m['approval_sha256']==sha(approval/'Stage41F2b_Human_Approval.json'),'No passed integration run');verify(run,m['outputs_sha256']);verify(root/WEB,m['web_files_sha256']);need(tree(root/WEB)==m['web_files_sha256'],'Candidate tree changed');need(all(r['passed'] for r in load(run/'Historical_Model_Replay.json')),'Historical replay not passed');eng=Engine(root,pins)
        try:
            with create_server(eng,(root/WEB/'index.html').read_bytes(),lock['thresholds']['KR'],a.port) as server:
                print(f'Research-only local website: http://127.0.0.1:{server.server_port}/\nPress Ctrl+C to stop. No external listener.',flush=True)
                try:server.serve_forever()
                except KeyboardInterrupt:pass
        finally:eng.close();verify(root,eng.signed)
        return 0
    run=root/QC/'Independent_Audits'/('Stage41F3_Korean_Integration_'+stamp());run.mkdir(parents=True,exist_ok=False);status='FAIL_OR_BLOCKED';error=None;eng=None;web=None;hist=[];synthetic=[];browser=None
    try:
        eng=Engine(root,pins);dump(run/'Frozen_Model_Assets.json',{'files_sha256':eng.signed,'backend_versions':eng.versions,'models':['S5_KR','S7_KR','S10_KR']});hist=eng.history();dump(run/'Historical_Model_Replay.json',hist);need(len(hist)==3 and all(r['passed'] for r in hist),'Historical Stage17 probability fingerprint mismatch; no replacement model')
        synthetic=eng.synthetic();dump(run/'Synthetic_Model_Comparison.json',{'rows':synthetic,'thresholds':{k:lock['thresholds']['KR'][k] for k in ['P60','P80']}});need(len(synthetic)==18 and all(r['passed'] for r in synthetic),'Singleton versus batch synthetic mismatch')
        web=build(root,old,lock,approval);need(a.browser_python and Path(a.browser_python).is_file(),'Missing independent browser interpreter');need(a.browser_executable and Path(a.browser_executable).is_file(),'Missing browser executable')
        # Keep original US 92-scenario regression on the integrated HTML; Korea is a separate tab, not a US model option.
        oldreg=root/pins['web_regression_dir']/'regression.py';cmd=[a.browser_python,str(oldreg),'--web',str(web),'--lock',str(web/'Approved_Reference_Thresholds.json'),'--browser-executable',a.browser_executable,'--report',str(run/'US_Regression.json')];ret=subprocess.run(cmd,check=False);need(ret.returncode==0,'US regression failure');us=load(run/'US_Regression.json');need(us['status']=='PASS_PENDING_REVIEW' and sum(len(v) for v in us['groups'].values())==92,'Incomplete US regression')
        # Live HTTP adapter test in a local background thread, stopped before archive.
        with create_server(eng,(web/'index.html').read_bytes(),lock['thresholds']['KR']) as srv:
            th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
            try:
                cmd=[a.browser_python,str(root/SUP/'kr_browser_test.py'),'--url',f'http://127.0.0.1:{srv.server_port}','--expected',str(run/'Synthetic_Model_Comparison.json'),'--report',str(run/'Korean_Browser_Regression.json'),'--browser-executable',a.browser_executable];ret=subprocess.run(cmd,check=False);browser=load(run/'Korean_Browser_Regression.json');need(ret.returncode==0 and browser['status']=='PASS_PENDING_REVIEW' and len(browser['checks'])>=50,'Korean browser regression failure')
            finally:srv.shutdown();th.join()
        verify(root,eng.signed);verify(root,pins['korean_lineage']);verify(old,pins['previous_web_files']);status='PASS_PENDING_REVIEW'
    except Exception as e:
        error=str(e) if isinstance(e,(RuntimeError,FileNotFoundError)) else type(e).__name__+' (inspect local environment)';print('STOP:',error,flush=True)
    finally:
        if eng:eng.close()
    for n in ['Reviewed_Pins.json','kr_engine.py','kr_web.py','kr_browser_test.py','Historical_Stage17_Replay_Summary.csv','Installation_Hashes.json']:
        write(run/'Code'/n,(root/SUP/n).read_bytes())
    write(run/'Code'/ENTRY.name,(root/ENTRY).read_bytes());
    if web:
        for n in ['index.html','Web_Build_Manifest.json','Approved_Reference_Thresholds.json','Approved_Capacity_Web_Data.json']:
            write(run/'Web'/n,(web/n).read_bytes())
    dump(run/'Stage41F3_Manifest.json',{'status':status,'run_id':run.name,'created_utc':stamp(),'approval_sha256':sha(approval/'Stage41F2b_Human_Approval.json'),'historical_model_fingerprints':len(hist),'historical_model_failed':sum(not r['passed'] for r in hist),'synthetic_predictions':len(synthetic),'synthetic_failed':sum(not r['passed'] for r in synthetic),'korean_browser_checks':len(browser['checks']) if browser else 0,'korean_browser_failed':sum(not r['pass'] for r in browser['checks']) if browser else None,'web_files_sha256':tree(web) if web else {},'outputs_sha256':tree(run),'error':error,'no_training':True,'no_new_statistical_inference':True,'individual_records_exported':False,'clinical_validation':False,'public_release':False,'stage41_freeze':False});out=archive(run,Path.home()/'Downloads'/(run.name+'_Evidence.zip'));print('Stage41F-3:',status,'\nEvidence:',out,'\nRun ID:',run.name,flush=True);return 0 if status=='PASS_PENDING_REVIEW' else 1
if __name__=='__main__':raise SystemExit(main())
