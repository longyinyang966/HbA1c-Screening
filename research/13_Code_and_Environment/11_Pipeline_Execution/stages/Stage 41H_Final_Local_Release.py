#!/usr/bin/env python3
"""Stage 41H: private local release and reviewer supplement; no public deployment or scientific re-analysis."""
import argparse, hashlib, http.client, importlib.metadata, json, os, platform, re, shutil, signal, subprocess, sys, tempfile, time, traceback, zipfile
from datetime import datetime, timezone
from pathlib import Path
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution')
SUP=PIPE/'stage_support/Stage41'; H=SUP/'Final_Delivery'; WEB=SUP/'HbA1c_Web_Presentation'
QC=Path('14_Quality_Control_and_Audit/Stage41'); FINAL=QC/'Final_Delivery/Stage41H_Local_Release'; GENTRY=PIPE/'stages/Stage 41G_Research_Presentation.py'
STATUS='LOCAL_RELEASE_ARCHIVED_FIGURE7_PENDING_PUBLIC_RELEASE_PENDING'

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def dump(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def safe(root,n):
    p=root/n;need(not Path(n).is_absolute() and '..' not in Path(n).parts and p.resolve().is_relative_to(root.resolve()),'Unsafe path '+str(n))
    for q in [p,*p.parents]:
        if q==root:break
        need(not q.is_symlink(),'Symlink rejected '+str(q))
    return p
def verify(root,paths):
    for n,h in paths.items():
        p=safe(root,n);need(p.is_file() and sha(p)==h,'Missing/changed asset: '+str(p))
def tree(root):
    need(root.is_dir() and not root.is_symlink(),'Missing directory '+str(root));out={}
    for p in root.rglob('*'):
        need(not p.is_symlink(),'Symlink rejected '+str(p))
        if p.is_file():out[p.relative_to(root).as_posix()]=sha(p)
    return out
def exact(root,paths):need(tree(root)==paths,'Inventory/hash mismatch '+str(root))
def copy(root,n,dest,expected):
    src=safe(root,n);need(src.is_file() and sha(src)==expected,'Copy source differs '+str(src));dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open('xb') as f,src.open('rb') as s:shutil.copyfileobj(s,f)
    need(sha(dest)==expected,'Copy differs '+str(dest))
def copytree_signed(src,dest,pins):
    exact(src,pins)
    for n,h in pins.items():copy(src,n,dest/n,h)
def archive(src,out):
    paths=tree(src);out.parent.mkdir(parents=True,exist_ok=True)
    if not out.exists():
        temp=out.with_name('.'+out.name+'.'+stamp()+'.tmp')
        try:
            with zipfile.ZipFile(temp,'x',compression=zipfile.ZIP_DEFLATED) as z:
                for n in sorted(paths):z.write(src/n,n)
            check_zip(temp,paths);need(not out.exists(),'Concurrent archive exists');os.link(temp,out)
        finally:
            if temp.exists():temp.unlink()
    check_zip(out,paths)
def check_zip(out,paths):
    with zipfile.ZipFile(out) as z:
        need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(paths),'ZIP inventory mismatch '+str(out))
        for n,h in paths.items():need(hashlib.sha256(z.read(n)).hexdigest()==h,'ZIP hash mismatch '+n)

def load_pins(root):
    local=root/H/'Installation_Hashes.json';m=read(local);verify(root,m['files_sha256']);return read(root/H/'Reviewed_Pins.json')

def validate(root,p,check_env=True):
    for n,files in p['approvals'].items():exact(root/n,files)
    g=root/QC/'Independent_Audits'/p['g_run'];gm=read(g/'Stage41G_Manifest.json')
    exact(g,{**p['g_outputs'],'Stage41G_Manifest.json':p['g_manifest_sha256']})
    a=root/QC/'Approvals'/p['g_run'];ap=read(a/'Stage41G_Human_Approval.json')
    need(sha(a/'Stage41G_Human_Approval.json')==p['g_approval_sha256'] and ap['status']=='APPROVED_WEB_TECHNICAL_ONLY' and ap['source_web_sha256']==p['web'] and ap['software_checks']==374 and not any(ap[k] for k in ['figure7_frozen','figure7_final_approved','public_release','stage41_freeze','clinical_validation']),'Approval scope differs')
    need(gm['status']=='PASS_PENDING_REVIEW' and gm['error'] is None and gm['web_files_sha256']==p['web'],'G manifest scope differs')
    exact(root/WEB,p['web']);exact(g/'Web',p['web'])
    need(read(root/WEB/'Web_Build_Manifest.json')['files_sha256']=={n:h for n,h in p['web'].items() if n!='Web_Build_Manifest.json'},'Internal web manifest differs')
    for name,n in p['regression_counts'].items():
        r=read(g/name);rows=[v for vs in r['groups'].values() for v in vs] if name=='US_Regression.json' else r['checks']
        need(r['status']=='PASS_PENDING_REVIEW' and len(rows)==n and len({v['name'] for v in rows})==n and all(v['pass'] is True for v in rows) and not r['page_errors'] and r.get('external_requests',r.get('remote_requests'))==[],'Failed historical check '+name)
    verify(root,p['code']);verify(root,p['research_sources']);verify(root,p['kr_lineage']);verify(root,p['kr_model_assets']);verify(root/p['runtime_regression_dir'],p['runtime_regression_files'])
    for mid in ['S5_KR','S7_KR','S10_KR']:
        files={n:h for n,h in p['kr_model_assets'].items() if '/Models/'+mid+'/' in n};need(files,'Missing frozen inventory');prefix=next(iter(files)).split('/Models/'+mid+'/')[0]+'/Models/'+mid
        exact(root/prefix,{n[len(prefix)+1:]:h for n,h in files.items()})
    k=root/QC/'Independent_Audits'/p['kr_run'];verify(k,{'Recovery_Manifest.json':p['kr_manifest_sha256'],'Frozen_Model_Assets.json':p['kr_assets_manifest_sha256'],'Synthetic_Model_Comparison.json':p['synthetic_sha256']})
    f=root/QC/'Independent_Audits'/p['f4_run'];verify(f,{'Stage41F4_Manifest.json':p['f4_manifest_sha256']})
    if check_env:
        for pkg,v in p['backend_versions'].items():need(importlib.metadata.version(pkg)==v,'Backend version mismatch '+pkg)
    print('Historical approval, 374 recorded checks, 9 web assets, 70 Korean frozen assets: PASS',flush=True)
    return g,k

def gcmd(root,p,port):return [sys.executable,str(root/GENTRY),'--project-root',str(root),'--serve','--verified-run',p['g_run'],'--port',str(port)]
def req(port,path,body=None,origin=None):
    con=http.client.HTTPConnection('127.0.0.1',port,timeout=130)
    try:
        headers={} if body is None else {'Content-Type':'application/json','Origin':origin or f'http://127.0.0.1:{port}','X-Stage41-Research':'1'}
        con.request('GET' if body is None else 'POST',path,body=None if body is None else json.dumps(body),headers=headers);r=con.getresponse();return r.status,r.read(),dict((k.lower(),v) for k,v in r.getheaders())
    finally:con.close()
def smoke(root,p,k,work):
    # Launch approved service, not a new inference implementation. No real participant data.
    log=work/'Local_Service_Startup.log';checks=[];child=None
    def ck(n,ok,**kw):
        checks.append({'name':n,'pass':bool(ok),**kw});need(ok,'Local delivery smoke failed: '+n)
    try:
        with log.open('xb') as f:
            child=subprocess.Popen(gcmd(root,p,0),stdout=f,stderr=subprocess.STDOUT,start_new_session=True,cwd=root)
            deadline=time.monotonic()+600;port=None
            while time.monotonic()<deadline:
                text=log.read_text(errors='replace');m=re.search(r'Loopback service: http://127\.0\.0\.1:(\d+)',text)
                if m:port=int(m.group(1));break
                need(child.poll() is None,'Approved service terminated; inspect Local_Service_Startup.log');time.sleep(.25)
            need(port is not None and port>0,'Approved service startup timeout')
            st,raw,h=req(port,'/');ck('Approved HTML byte identity',st==200 and hashlib.sha256(raw).hexdigest()==p['web']['index.html'])
            ck('CSP same-origin and no-store',"connect-src 'self'" in h.get('content-security-policy','') and h.get('cache-control')=='no-store')
            st,raw,_=req(port,'/api/health');j=json.loads(raw);ck('Three Korean models ready',st==200 and j['status']=='ready' and set(j['models'])=={'S5_KR','S7_KR','S10_KR'})
            rows=read(k/'Synthetic_Model_Comparison.json')['rows'];thresholds=read(root/WEB/'Approved_Reference_Thresholds.json')['thresholds']['KR']
            for mid in ['S5_KR','S7_KR','S10_KR']:
                row=next(r for r in rows if r['model']==mid and r['case']==0);body={'model':mid,'input':row['input'],'eligible':True,'context':'routine','current_sbp':None,'current_dbp':None}
                st,raw,_=req(port,'/api/kr/predict',body);r=json.loads(raw);pred=r.get('probability');err=abs(pred-row['singleton']) if isinstance(pred,(int,float)) else None
                b=None if mid!='S5_KR' or pred is None else ('low' if pred<thresholds['P60'] else 'middle' if pred<thresholds['P80'] else 'high')
                ck(mid+' signed hypothetical example',st==200 and r.get('model')==mid and err is not None and err<=1e-6 and r.get('band')==b and r.get('probability_scale')=='native_M0' and r.get('clinical_use') is False,abs_error=err)
            st,_,_=req(port,'/api/kr/predict',body,origin='https://example.invalid');ck('Foreign origin rejected',st==403)
            st,_,_=req(port,'/Reviewed_Pins.json');ck('Private file route rejected',st==404)
            need(child.poll() is None,'Service stopped unexpectedly')
    finally:
        if child and child.poll() is None:
            os.killpg(child.pid,signal.SIGINT)
            try:child.wait(timeout=45)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid,signal.SIGTERM)
                try:child.wait(timeout=10)
                except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
        dump(work/'Local_Deployment_Smoke.json',{'checks':checks,'status':'PASS' if len(checks)==8 and all(v['pass'] for v in checks) else 'FAIL_OR_BLOCKED','scope':'Local service smoke test using already frozen synthetic cases; not new statistical inference','public_network_tested':False})
    need(len(checks)==8 and all(v['pass'] for v in checks),'Local smoke incomplete')
    print('Local release smoke: 8/8 PASS',flush=True)

REVIEWER_README='''# HbA1c research demonstration — Stage 41 reviewer supplement\n\nThis is a technical supplement to the primary study reproduction materials, not a complete Stage 1–40 replication package and not a clinical tool. The exact Stage 41G approved web assets are included in Web/. The US calculator and aggregate research pages can be inspected by opening Web/index.html locally in a browser. The Korean calculator requires the original frozen Python inference service (not included as runnable model binaries). Korean predictions cannot be reproduced from this ZIP alone.\n\nCode/ preserves selected original relative source paths; the original code expects the complete project layout, signed manifests, models, and compatible environment. Frozen model binaries and participant-level source/analysis data are intentionally excluded, including AutoGluon caches. No new model fitting or statistics were performed. Data access and model redistribution must be evaluated by the authors under source terms before any external transfer. Source-level reproducibility and reported checks are separate from independent clean-environment reproducibility.\n\nResearch_Results/ contains the previously frozen aggregate Stage 32/33/35 tables; Evidence/ contains selected historical software test records and approvals. The checks are software checks, not clinical validation. M1/M2 apply only to the specified cross-country transport models. Local S5 reference thresholds are not clinical action thresholds.\n\nFigure 7 is deferred and not frozen. There is no public URL. This package is a candidate for author review before submission; review for privacy, institutional and source-data terms.\n\nFor a controlled demonstration on the original project host: run the registered Stage 41G entry with --project-root, --serve, --verified-run and --port. Use exactly http://127.0.0.1:8765/ in the browser, without query strings. Use hypothetical profiles only. Do not expose the service to the network.\n'''
PRIVATE_README='''Stage 41H local delivery archive (PRIVATE — not a public release).\nThis archive snapshots the approved evidence, code, aggregate research results, and approved web assets. Frozen model binaries and individual records are NOT copied; the model inventory points to the original local project. Keep that complete project and its .venv backed up privately. The original Korean loader and loopback-only server remain unchanged. This archive is not a standalone execution environment.\nFigure 7 remains a candidate only; the older candidate figures under historical approvals are NOT final manuscript figures. No public website has been deployed. Public release requires an approved hosting target, data/model redistribution and privacy review, host/security changes and live deployment verification. Do not expose the loopback server with a tunnel or change its binding to 0.0.0.0.\nThe Stage 41H local release locks the approved software/data snapshots only; Stage 41 overall/public release and final Figure 7 remain unapproved. No new training, statistical inference or clinical validation.\n'''

def write_text(p,s):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:f.write(s)
def build_reviewer(root,p,g,k,d):
    d.mkdir();write_text(d/'README.md',REVIEWER_README)
    copytree_signed(root/WEB,d/'Web',p['web'])
    for n,h in p['reviewer_code'].items():copy(root,n,d/'Code'/n,h)
    for n,h in p['research_sources'].items():
        if Path(n).name in {'Transport_Information_Gain.csv','Transport_Loss.csv','M1_M2_Parameters.csv','Update_Validation.csv','TopK_Capture.csv'}:copy(root,n,d/'Research_Results'/Path(n).name,h)
    for n in p['regression_counts']:copy(g,n,d/'Evidence'/n,p['g_outputs'][n])
    for n,files in p['approvals'].items():
        for f,h in files.items():
            if '/' not in f and f.endswith('_Human_Approval.json'):copy(root/n,f,d/'Evidence'/f,h)
    copy(k,'Synthetic_Model_Comparison.json',d/'Evidence/Synthetic_Model_Comparison.json',p['synthetic_sha256'])
    # Selected aggregate and source-only evidence from the prior approved reference/capacity archives.
    selections={
        'Stage41F_Reference_': ['Reference/Analysis_Protocol.json','Reference/Stage 41F_Reference_Population_Validation.py','Primary_Evaluation/Fixed_Threshold_Results.csv','Primary_Evaluation/Survey_Design_QC.json','R_Audit/Stage 41F_Independent_R_Survey_Audit.py','R_Audit/Stage41F_Independent_Survey_Audit.R','R_Audit/Stage41F_R_Audit_Protocol.json','R_Audit/R_Independent_Results.csv','R_Audit/R_Python_Numerical_Comparison.csv','R_Audit/Stage41F_R_Independent_Audit.json','Code/Stage 41F_Fixed_Reference_Approval_and_Web_Update.py','Code/build_web.py','Code/regression.py'],
        'Stage41F2b_Individual_Capacity_': ['Source/Individual_Capacity_Results.csv','Source/Boundary_Tie_QC.csv','Source/Cohort_QC.csv','Source/Historical_Comparison.csv','Source/Stage41F2b_Manifest.json']}
    for prefix,names in selections.items():
        folder,files=next((n,v) for n,v in p['approvals'].items() if Path(n).name.startswith(prefix))
        for n in names:copy(root/folder,n,d/'Evidence'/Path(folder).name/n,files[n])
    dump(d/'Frozen_Model_Inventory_NO_BINARIES.json',{'files_sha256':p['kr_model_assets'],'backend_versions':p['backend_versions'],'binaries_included':False,'participant_data_included':False})
    dump(d/'File_Hashes.json',tree(d))

def deliver(root,p):
    g,k=validate(root,p);dest=root/FINAL
    if dest.exists():
        m=read(dest/'Stage41H_Manifest.json');need(m['status']==STATUS and m['source_g_approval_sha256']==p['g_approval_sha256'],'Existing delivery differs')
        exact(dest,{**m['outputs_sha256'],'Stage41H_Manifest.json':sha(dest/'Stage41H_Manifest.json')});return export(dest,m)
    dest.parent.mkdir(parents=True,exist_ok=True);runid='Stage41H_Local_Release_'+stamp();work=Path(tempfile.mkdtemp(prefix='.stage41h_',dir=dest.parent))
    try:
        smoke(root,p,k,work)
        # Re-verify all signed assets after actual inference and service shutdown.
        validate(root,p)
        for n,files in p['approvals'].items():copytree_signed(root/n,work/'Private_Approvals'/Path(n).name,files)
        copytree_signed(root/WEB,work/'Approved_Web',p['web'])
        for n,h in p['code'].items():copy(root,n,work/'Source_Code'/n,h)
        for n,h in p['research_sources'].items():copy(root,n,work/'Historical_Research_Sources'/n,h)
        write_text(work/'README_PRIVATE.txt',PRIVATE_README)
        dump(work/'Private_Frozen_Model_Inventory.json',{'files_sha256':p['kr_model_assets'],'lineage_sha256':p['kr_lineage'],'backend_versions':p['backend_versions'],'model_binaries_copied':False,'cached_training_data_present_in_original_model_tree':True})
        dump(work/'Runtime_Environment.json',{'python':sys.version,'platform':platform.platform(),'packages':{dist.metadata['Name']:dist.version for dist in importlib.metadata.distributions() if dist.metadata['Name']}})
        build_reviewer(root,p,g,k,work/'Reviewer_Supplement')
        for n in ['Reviewed_Pins.json','Installation_Hashes.json','README_中文.txt']:
            copy(root/H,n,work/'Delivery_Code'/n,sha(root/H/n))
        copy(Path(__file__).parent,Path(__file__).name,work/'Delivery_Code'/Path(__file__).name,sha(Path(__file__)))
        manifest={'run_id':runid,'created_utc':stamp(),'status':STATUS,'source_g_run':p['g_run'],'source_g_approval_sha256':p['g_approval_sha256'],'approved_web_sha256':p['web'],'recorded_prior_software_checks':374,'new_local_smoke_checks':8,'local_web_release_frozen':True,'figure7_final_approved':False,'figure7_frozen':False,'public_release':False,'public_url':None,'stage41_freeze':False,'clinical_validation':False,'no_training':True,'no_new_statistical_inference':True,'individual_records_exported':False,'model_binaries_exported':False,'reviewer_supplement_requires_author_review':True,'reviewer_supplement_standalone_korean_runtime':False,'outputs_sha256':tree(work)}
        dump(work/'Stage41H_Manifest.json',manifest);need(not dest.exists(),'Concurrent delivery exists');work.rename(dest)
    except BaseException as e:
        if work.exists():
            write_text(work/'Failure_Trace.txt',traceback.format_exc());dump(work/'Stage41H_Failure.json',{'run_id':runid,'status':'FAIL_OR_BLOCKED','error':type(e).__name__+': '+str(e),'public_release':False,'figure7_frozen':False,'stage41_freeze':False,'outputs_sha256':tree(work)});failed=dest.parent/(runid+'_FAILED');work.rename(failed);archive(failed,Path.home()/'Downloads'/(runid+'_FAILED_Evidence.zip'));print('Failure archive:',failed,flush=True)
        raise
    return export(dest,manifest)

def export(dest,m):
    d=Path.home()/'Downloads';run=m['run_id'];private=d/(run+'_PRIVATE_Evidence.zip');reviewer=d/(run+'_Reviewer_Supplement_CANDIDATE.zip')
    archive(dest,private);archive(dest/'Reviewer_Supplement',reviewer)
    print('Stage41H:',m['status'],'\nPrivate evidence:',private,'\nReviewer supplement:',reviewer,'\nFigure 7: NOT FROZEN\nPublic deployment: NOT PERFORMED',flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project-root',type=Path,required=True);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--finalize-local',action='store_true');g.add_argument('--serve',action='store_true');p.add_argument('--port',type=int,default=8765);a=p.parse_args();root=a.project_root.resolve();pins=load_pins(root)
    if a.serve:
        dest=root/FINAL;m=read(dest/'Stage41H_Manifest.json');need(m['status']==STATUS and m['source_g_approval_sha256']==pins['g_approval_sha256'],'Local release not archived');exact(dest,{**m['outputs_sha256'],'Stage41H_Manifest.json':sha(dest/'Stage41H_Manifest.json')});validate(root,pins);need(1<=a.port<=65535,'Invalid port');print(f'Open manually: http://127.0.0.1:{a.port}/ (no query strings)',flush=True);return subprocess.call(gcmd(root,pins,a.port),cwd=root)
    deliver(root,pins);return 0
if __name__=='__main__':raise SystemExit(main())
