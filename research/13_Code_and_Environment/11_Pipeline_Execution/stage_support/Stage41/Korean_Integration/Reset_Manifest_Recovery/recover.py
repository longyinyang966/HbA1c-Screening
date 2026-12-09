#!/usr/bin/env python3
"""Stage41F-3 transport recovery; no new stage, no overwrite or reapproval."""
import argparse,hashlib,importlib.util,json,os,subprocess,sys,threading,time,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution');SUP=PIPE/'stage_support/Stage41/Korean_Integration';ENTRY=PIPE/'stages/Stage 41F_Korean_Frozen_Model_Integration.py';QC=Path('14_Quality_Control_and_Audit/Stage41');WEB=PIPE/'stage_support/Stage41/HbA1c_Web_US_KR';FAIL='Stage41F3_Korean_Integration_20261204T170840_692107Z'
FAIL_SHA='ef0f098922d68bf21b25787c68cfc41a907d5102ea7c2752dab6731b29a469fe'
APP_SHA='624bd809ba18109bfcf3d6c03018a18756b2bd99068076296c39b3c508d58fc9'
INSTALL_SHA='959019ded475efe793423b696fcc5323f5d0cc692210adc9c0c5a6e17aaf7222'

RECOVERY_FAIL='Stage41F3_Transport_Recovery_20261204T171509_473551Z'
RECOVERY_FAIL_SHA='e75b93e83c2d1d6a20a9a0fac930883bdbd6f368f7af5ed1160510cf75a2b0f3'
CSP_WEB=PIPE/'stage_support/Stage41/HbA1c_Web_US_KR_CSP'

def build_csp_candidate(source,dest,fm,orig):
    import hashlib
    def digest(b):return hashlib.sha256(b).hexdigest()
    files={n:(source/n).read_bytes() for n in fm['web_files_sha256']}
    before=files['index.html']
    old=b"connect-src 'none'"
    new=b"connect-src 'self'"
    marker=b'<meta http-equiv="Content-Security-Policy"'
    if before.count(marker)!=1 or before.count(old)!=1:
        raise RuntimeError('Unexpected CSP source structure')
    start=before.index(marker);end=before.index(b'>',start)
    if old not in before[start:end]:raise RuntimeError('CSP token not in meta element')
    after=before.replace(old,new,1)
    if after.replace(new,old,1)!=before:raise RuntimeError('Non-CSP HTML change')
    files['index.html']=after
    bm=json.loads(files['Web_Build_Manifest.json'])
    bm['source_html_sha256']=digest(before)
    bm['csp_repair']={'source_recovery_manifest_sha256':RECOVERY_FAIL_SHA,'old':"connect-src 'none'",'new':"connect-src 'self'",'scope':'same-origin loopback only'}
    bm['files_sha256']={n:digest(b) for n,b in sorted(files.items()) if n!='Web_Build_Manifest.json'}
    files['Web_Build_Manifest.json']=(json.dumps(bm,ensure_ascii=False,indent=2)+'\\n').encode()
    if dest.exists():
        if orig.tree(dest)!={n:digest(b) for n,b in files.items()}:raise RuntimeError('Existing CSP candidate differs; no overwrite')
    else:
        dest.mkdir(parents=True,exist_ok=False)
        for n,b in files.items():
            with (dest/n).open('xb') as f:f.write(b)
    return {'source_html_sha256':digest(before),'patched_html_sha256':digest(after),'changed_files':['index.html','Web_Build_Manifest.json'],'all_other_files_unchanged':True,'source_csp':old.decode(),'candidate_csp':new.decode()}

RESET_WEB=PIPE/'stage_support/Stage41/HbA1c_Web_US_KR_Reset_Manifest'
CSP_FAIL='Stage41F3_CSP_Recovery_20261204T172601_446342Z'
CSP_CODE_PINS={'recover.py': '6998b8e65ab2ffbda34fb8a4a1fa1d96a1d0a16f9dcf06eea2106ac571f84000', 'kr_transport.py': '2b77cfe7b07cbd5e1f02d40cbcb01dfe7d661355706ae1523c7d703a2ea34017', 'kr_browser_recovery_test.py': '05d26d3c7b93971b8d03d80c9e91d5da989eade45182c2cbcb4ad01adfadb11d', 'README.txt': '9e1c9224d9a9514c11341a61ee24ed24c26f3bbe96bddd5f5fbfb0ecb828d318'}
OLD_BIND=b"ke('krForm').oninput=krReset;ke('krForm').onchange=krReset;"
NEW_BIND=b"ke('krForm').oninput=()=>krReset();ke('krForm').onchange=()=>krReset();"

def build_reset_candidate(source,dest,orig,previous_hash):
    files={n:(source/n).read_bytes() for n in orig.tree(source)}
    before=files['index.html']
    if before.count(OLD_BIND)!=1 or before.count(NEW_BIND)!=0 or before.count(b"delete ke('krProb').dataset.raw")!=1:
        raise RuntimeError('Unexpected Korean reset source structure')
    after=before.replace(OLD_BIND,NEW_BIND,1)
    if after.replace(NEW_BIND,OLD_BIND,1)!=before:raise RuntimeError('Unexpected HTML changes')
    files['index.html']=after
    digest=lambda b:hashlib.sha256(b).hexdigest()
    raw_manifest=files['Web_Build_Manifest.json']
    # Source has already passed historical tree/hash checks in main(). Accept only
    # the exact serialization produced by the pinned historical CSP builder.
    suffix=bytes((92,110))
    if not raw_manifest.endswith(suffix):
        raise RuntimeError('Unexpected CSP manifest suffix; no automatic repair')
    bm=json.loads(raw_manifest[:-2])
    if not isinstance(bm,dict) or (json.dumps(bm,ensure_ascii=False,indent=2).encode()+suffix)!=raw_manifest:
        raise RuntimeError('CSP manifest differs from known historical serialization')
    old_assets={n:digest(b) for n,b in sorted(files.items()) if n not in ('Web_Build_Manifest.json','index.html')}
    old_assets['index.html']=digest(before)
    if bm.get('files_sha256')!=old_assets:
        raise RuntimeError('CSP manifest asset hashes mismatch')
    normalized=raw_manifest[:-2]+bytes((10,))
    if json.loads(normalized)!=bm:
        raise RuntimeError('Manifest normalization changed JSON semantics')
    manifest_repair={'source_manifest_sha256':digest(raw_manifest),'normalized_source_manifest_sha256':digest(normalized),'removed_suffix_hex':suffix.hex(),'replacement_suffix_hex':'0a','source_unchanged':True}
    bm['manifest_format_repair']=manifest_repair
    bm['source_html_sha256']=digest(before)
    bm['reset_repair']={'source_csp_failure_manifest_sha256':previous_hash,'scope':'Korean input/change events call the current reset function; no model or threshold changes'}
    bm['files_sha256']={n:digest(b) for n,b in sorted(files.items()) if n!='Web_Build_Manifest.json'}
    files['Web_Build_Manifest.json']=(json.dumps(bm,ensure_ascii=False,indent=2)+'\n').encode()
    for n,b in files.items():
        if n.endswith('.json'):json.loads(b)
    if json.loads(files['Web_Build_Manifest.json'])['files_sha256']!={n:digest(b) for n,b in sorted(files.items()) if n!='Web_Build_Manifest.json'}:
        raise RuntimeError('New manifest asset hashes mismatch')
    if dest.exists():
        if orig.tree(dest)!={n:digest(b) for n,b in files.items()}:raise RuntimeError('Existing reset candidate differs; no overwrite')
    else:
        dest.mkdir(parents=True,exist_ok=False)
        for n,b in files.items():
            with (dest/n).open('xb') as f:f.write(b)
    return {'source_html_sha256':digest(before),'patched_html_sha256':digest(after),'changed_files':['index.html','Web_Build_Manifest.json'],'all_other_files_unchanged':True,'source_csp_failure_manifest_sha256':previous_hash,'old_binding':OLD_BIND.decode(),'new_binding':NEW_BIND.decode(),'manifest_format_repair':manifest_repair,'new_manifest_sha256':digest(files['Web_Build_Manifest.json'])}

def main():
    p=argparse.ArgumentParser();p.add_argument('--project-root',type=Path,required=True);p.add_argument('--browser-python');p.add_argument('--browser-executable');p.add_argument('--serve',action='store_true');p.add_argument('--verified-run');p.add_argument('--port',type=int,default=8765);a=p.parse_args();root=a.project_root.resolve();sys.dont_write_bytecode=True
    sys.path.insert(0,str(root/SUP));from kr_engine import Engine,ENV,verify,sha,need,read
    if any(os.environ.get(k)!=v for k,v in ENV.items()) or 'KMP_DUPLICATE_LIB_OK' in os.environ:
        env={**os.environ,**ENV};env.pop('KMP_DUPLICATE_LIB_OK',None);env['PYTHONDONTWRITEBYTECODE']='1';return subprocess.call([sys.executable,str(Path(__file__).resolve()),*sys.argv[1:]],env=env)
    need(sha(root/SUP/'Installation_Hashes.json')==INSTALL_SHA,'Original installation registration changed');verify(root,read(root/SUP/'Installation_Hashes.json')['files_sha256']);verify(HERE,read(HERE/'Recovery_Installation_Hashes.json')['files_sha256'])
    spec=importlib.util.spec_from_file_location('original_entry',root/ENTRY);orig=importlib.util.module_from_spec(spec);spec.loader.exec_module(orig)
    from kr_transport import server_for
    pins=read(root/SUP/'Reviewed_Pins.json');old,lock=orig.previous(root,pins);approval=orig.validate_capacity(root,pins,False);need(sha(approval/'Stage41F2b_Human_Approval.json')==APP_SHA,'Capacity approval changed')
    prior=root/QC/'Independent_Audits'/FAIL;need(sha(prior/'Stage41F3_Manifest.json')==FAIL_SHA,'Failure manifest changed');fm=read(prior/'Stage41F3_Manifest.json');verify(prior,fm['outputs_sha256']);need(fm['status']=='FAIL_OR_BLOCKED' and fm['approval_sha256']==APP_SHA,'Original failure lineage mismatch')
    source=root/WEB;verify(source,fm['web_files_sha256']);need(orig.tree(source)==fm['web_files_sha256'],'Original candidate changed; no overwrite')
    prior_recovery=root/QC/'Independent_Audits'/RECOVERY_FAIL
    need(sha(prior_recovery/'Recovery_Manifest.json')==RECOVERY_FAIL_SHA,'Recovery failure manifest changed')
    rm=read(prior_recovery/'Recovery_Manifest.json');verify(prior_recovery,rm['outputs_sha256'])
    need(rm['status']=='FAIL_OR_BLOCKED' and rm['approval_sha256']==APP_SHA and rm['web_files_sha256']==fm['web_files_sha256'],'Recovery lineage mismatch')
    verify(root/SUP/'Recovery',rm['recovery_code_sha256'])
    diagnostic=read(prior_recovery/'Korean_Browser_Regression.json')
    need(any("connect-src 'none'" in e.get('text','') and 'Content Security Policy' in e.get('text','') for e in diagnostic['network']),'CSP diagnosis missing')
    csp_web=root/CSP_WEB;build_csp_candidate(source,csp_web,fm,orig)
    verify(root/SUP/'CSP_Recovery',CSP_CODE_PINS)
    csp_run=root/QC/'Independent_Audits'/CSP_FAIL
    cm=read(csp_run/'Recovery_Manifest.json');csp_hash=sha(csp_run/'Recovery_Manifest.json');verify(csp_run,cm['outputs_sha256'])
    need(cm['status']=='FAIL_OR_BLOCKED' and cm['run_id']==CSP_FAIL and cm['approval_sha256']==APP_SHA and cm['source_failure_manifest_sha256']==FAIL_SHA and cm['source_recovery_manifest_sha256']==RECOVERY_FAIL_SHA,'CSP failure lineage mismatch')
    verify(csp_web,cm['web_files_sha256']);need(orig.tree(csp_web)==cm['web_files_sha256'],'CSP candidate changed')
    verify(root/SUP/'CSP_Recovery',cm['recovery_code_sha256'])
    cb=read(csp_run/'Korean_Browser_Regression.json');failed={r['name'] for r in cb['checks'] if not r['pass']}
    need(len(cb['checks'])==77 and len({r['name'] for r in cb['checks']})==77 and failed=={m+' stale result cleared' for m in ('S5_KR','S7_KR','S10_KR')} and not cb.get('error'),'Unexpected CSP failure scope')
    web=root/RESET_WEB;patch=build_reset_candidate(csp_web,web,orig,csp_hash)
    print('CSP manifest format recovery: PASS (historical bytes preserved; new JSON validated)',flush=True)
    if a.serve:
        need(a.verified_run and Path(a.verified_run).name==a.verified_run and a.verified_run.startswith('Stage41F3_Reset_Manifest_Recovery_'),'Provide passed recovery run ID');run=root/QC/'Independent_Audits'/a.verified_run;m=read(run/'Recovery_Manifest.json');need(m['status']=='PASS_PENDING_REVIEW' and m['approval_sha256']==APP_SHA and m['source_failure_manifest_sha256']==FAIL_SHA and m['source_recovery_manifest_sha256']==RECOVERY_FAIL_SHA and m['source_csp_failure_manifest_sha256']==csp_hash,'Recovery not passed');verify(run,m['outputs_sha256']);verify(web,m['web_files_sha256']);need(orig.tree(web)==m['web_files_sha256'],'Candidate tree changed');need(m['recovery_code_sha256']==orig.tree(HERE),'Recovery code changed')
        eng=Engine(root,pins)
        try:
            with_server(eng,web,lock,a.port,None,None)
        finally:eng.close();verify(root,eng.signed)
        return 0
    run=root/QC/'Independent_Audits'/('Stage41F3_Reset_Manifest_Recovery_'+orig.stamp());run.mkdir(parents=True,exist_ok=False);status='FAIL_OR_BLOCKED';error=None;eng=None;hist=[];synthetic=[];browser={};us={}
    orig.dump(run/'Reset_Patch.json',patch)
    try:
        need(a.browser_python and Path(a.browser_python).is_file(),'Missing browser interpreter');need(a.browser_executable and Path(a.browser_executable).is_file(),'Missing browser executable')
        eng=Engine(root,pins);orig.dump(run/'Frozen_Model_Assets.json',{'files_sha256':eng.signed,'backend_versions':eng.versions});hist=eng.history();orig.dump(run/'Historical_Model_Replay.json',hist);need(len(hist)==3 and all(r['passed'] for r in hist),'Historical model mismatch')
        synthetic=eng.synthetic();orig.dump(run/'Synthetic_Model_Comparison.json',{'rows':synthetic,'thresholds':{k:lock['thresholds']['KR'][k] for k in ['P60','P80']}});need(len(synthetic)==18 and all(r['passed'] for r in synthetic),'Synthetic model mismatch')
        oldreg=root/pins['web_regression_dir']/'regression.py';ret=subprocess.run([a.browser_python,str(oldreg),'--web',str(web),'--lock',str(web/'Approved_Reference_Thresholds.json'),'--browser-executable',a.browser_executable,'--report',str(run/'US_Regression.json')]);us=read(run/'US_Regression.json');need(ret.returncode==0 and us['status']=='PASS_PENDING_REVIEW' and sum(len(v) for v in us['groups'].values())==92,'US regression failure')
        cmd=[a.browser_python,str(HERE/'kr_browser_recovery_test.py'),'--expected',str(run/'Synthetic_Model_Comparison.json'),'--report',str(run/'Korean_Browser_Regression.json'),'--browser-executable',a.browser_executable]
        ret=with_server(eng,web,lock,0,cmd,run);browser=read(run/'Korean_Browser_Regression.json');need(ret==0 and browser['status']=='PASS_PENDING_REVIEW' and len(browser['checks'])==77 and len({r['name'] for r in browser['checks']})==77 and all(r['pass'] for r in browser['checks']) and not browser['page_errors'] and not browser['external_requests'],'Korean recovery browser failure: '+str(browser.get('error','check failure')))
        verify(root,eng.signed);verify(root,pins['korean_lineage']);verify(old,pins['previous_web_files']);verify(source,fm['web_files_sha256']);need(build_reset_candidate(csp_web,web,orig,csp_hash)==patch,'Reset candidate drift');verify(csp_web,cm['web_files_sha256']);status='PASS_PENDING_REVIEW'
    except Exception as e:
        error=type(e).__name__+': '+str(e);print('STOP:',error,flush=True);orig.write(run/'Failure_Trace.txt',traceback.format_exc().encode())
    finally:
        if eng:eng.close()
    for n in ['recover.py','kr_transport.py','kr_browser_recovery_test.py','Recovery_Installation_Hashes.json','README.txt']:
        orig.write(run/'Code'/n,(HERE/n).read_bytes())
    for n in ['kr_engine.py','kr_web.py','kr_browser_test.py','Reviewed_Pins.json','Installation_Hashes.json']:
        orig.write(run/'Original_Code'/n,(root/SUP/n).read_bytes())
    orig.write(run/'Original_Failure_Manifest.json',(prior/'Stage41F3_Manifest.json').read_bytes());orig.write(run/'Original_Browser_Failure.json',(prior/'Korean_Browser_Regression.json').read_bytes())
    orig.write(run/'Previous_Recovery_Manifest.json',(prior_recovery/'Recovery_Manifest.json').read_bytes());orig.write(run/'Previous_Recovery_Browser_Failure.json',(prior_recovery/'Korean_Browser_Regression.json').read_bytes())
    orig.write(run/'Previous_Recovery_Transport_Diagnostics.json',(prior_recovery/'Transport_Diagnostics.json').read_bytes())
    orig.write(run/'CSP_Source_Web_Build_Manifest.raw',(csp_web/'Web_Build_Manifest.json').read_bytes())
    orig.write(run/'CSP_Failure_Manifest.json',(csp_run/'Recovery_Manifest.json').read_bytes());orig.write(run/'CSP_Browser_Failure.json',(csp_run/'Korean_Browser_Regression.json').read_bytes())
    for n in ['index.html','Web_Build_Manifest.json','Approved_Reference_Thresholds.json','Approved_Capacity_Web_Data.json']:orig.write(run/'Web'/n,(web/n).read_bytes())
    orig.dump(run/'Recovery_Manifest.json',{'status':status,'run_id':run.name,'source_failure_manifest_sha256':FAIL_SHA,'source_recovery_manifest_sha256':RECOVERY_FAIL_SHA,'source_csp_failure_manifest_sha256':csp_hash,'approval_sha256':APP_SHA,'historical_model_fingerprints':len(hist),'historical_model_failed':sum(not r['passed'] for r in hist),'synthetic_predictions':len(synthetic),'synthetic_failed':sum(not r['passed'] for r in synthetic),'us_browser_checks':sum(len(v) for v in us.get('groups',{}).values()),'korean_browser_checks':len(browser.get('checks',[])),'korean_browser_failed':sum(not r['pass'] for r in browser.get('checks',[])),'recovery_code_sha256':orig.tree(HERE),'web_files_sha256':orig.tree(web),'outputs_sha256':orig.tree(run),'error':error,'no_training':True,'no_new_statistical_inference':True,'individual_records_exported':False,'clinical_validation':False,'public_release':False,'stage41_freeze':False})
    out=orig.archive(run,Path.home()/'Downloads'/(run.name+'_Evidence.zip'));print('Stage41F-3 recovery:',status,'\nEvidence:',out,'\nRun ID:',run.name,flush=True);return 0 if status=='PASS_PENDING_REVIEW' else 1

def with_server(eng,web,lock,port,cmd,run):
    from kr_transport import server_for
    srv,proxy=server_for(eng,(web/'index.html').read_bytes(),lock['thresholds']['KR'],port);thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start();child=None
    url=f'http://127.0.0.1:{srv.server_port}';print('Loopback service:',url,flush=True)
    try:
        if cmd:child=subprocess.Popen(cmd+['--url',url]);deadline=time.monotonic()+900
        else:print('Local research demo only. Ctrl+C to stop.',flush=True)
        while child is None or child.poll() is None:
            proxy.pump(.1)
            if child and time.monotonic()>deadline:raise RuntimeError('Browser batch exceeded 900 seconds')
        return child.returncode
    except KeyboardInterrupt:
        if child:raise
        return 0
    finally:
        if child and child.poll() is None:child.terminate();child.wait(timeout=10)
        srv.shutdown();thread.join(timeout=10);srv.server_close()
        if run:
            from kr_engine import read
            (run/'Transport_Diagnostics.json').write_text(json.dumps(proxy.snapshot(),indent=2)+'\n')
if __name__=='__main__':raise SystemExit(main())
