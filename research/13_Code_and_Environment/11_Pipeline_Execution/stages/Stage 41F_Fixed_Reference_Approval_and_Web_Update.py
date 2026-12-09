"""Local approval, exact reference lock, separate US S5 research prototype build.
No historical overwrite, no public deployment, no model retraining.
"""
import argparse,csv,hashlib,json,math,os,shutil,subprocess,sys,tempfile,zipfile
from datetime import datetime,timezone
from pathlib import Path
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution'); SUPPORT=PIPE/'stage_support/Stage41'; STAGES=PIPE/'stages'; STATS=Path('07_Statistical_Results/Stage41'); QC=Path('14_Quality_Control_and_Audit/Stage41'); BASE=SUPPORT/'HbA1c_Web'; NEW=SUPPORT/'HbA1c_Web_RealReference'; MOD=SUPPORT/'Fixed_Reference_Update'; ENTRY=STAGES/'Stage 41F_Fixed_Reference_Approval_and_Web_Update.py'

def require(x,msg):
    if not x: raise RuntimeError(msg)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def bsha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def encode(obj):return (json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
def safe(root,rel):
    rel=Path(rel);p=root/rel
    require(not rel.is_absolute() and '..' not in rel.parts and p.resolve().is_relative_to(root),'Unsafe path: '+str(rel));require(not p.is_symlink(),'Symlink rejected: '+str(rel));return p
def verify(root,rel,h):
    p=safe(root,rel);require(p.is_file(),'Missing: '+str(rel));require(sha(p)==h,'SHA256 mismatch: '+str(rel));return p
def write_new(p,b):
    with p.open('xb') as f:f.write(b)
def treehash(d):return {str(p.relative_to(d)):sha(p) for p in sorted(d.rglob('*')) if p.is_file()}
def publish_directory(dst,files):
    # Exact-content idempotence; reject partial or changed directories.
    expected={n:bsha(b) for n,b in files.items()}
    if dst.exists():
        require(dst.is_dir() and treehash(dst)==expected,'Existing directory differs; no overwrite: '+str(dst));return False
    dst.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.stage41_build_',dir=dst.parent) as td:
        tmp=Path(td)/'payload';tmp.mkdir()
        for n,b in files.items():
            p=safe(tmp,n);p.parent.mkdir(parents=True,exist_ok=True);write_new(p,b)
        require(treehash(tmp)==expected,'Staging hash mismatch');require(not dst.exists(),'Destination appeared');tmp.rename(dst)
    return True
def archive(d,out):
    with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(d.rglob('*')):
            if p.is_file():z.write(p,str(p.relative_to(d)))
    with zipfile.ZipFile(out) as z:require(z.testzip() is None,'Evidence ZIP failed integrity test')
def csvrows(p):
    with p.open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))

def verify_comparisons(rows):
    require(len(rows)==428 and len({(r['group'],r['key'],r['field']) for r in rows})==428,'Invalid comparison keys')
    for r in rows:
        require(r['status']=='PASS','Failed R comparison')
        if r['abs_error']!='':
            a=float(r['abs_error']);t=float(r['tolerance']);require(math.isfinite(a) and math.isfinite(t) and 0<=a<=t,'R comparison outside tolerance')
        else:require(r['python']==r['r'],'Metadata differs')

def verify_reviewed(root,c):
    require(len(c['inputs_sha256'])==183 and len(c['audit_outputs_sha256'])==18,'Incorrect pin inventory')
    for rel,h in c['inputs_sha256'].items():verify(root,rel,h)
    print('Reviewed historical input hashes: 183/183 PASS',flush=True)
    audit=safe(root,QC/'Independent_Audits'/c['audit_run']); report=verify(root,audit.relative_to(root)/'Stage41F_R_Independent_Audit.json',c['audit_report_sha256']); a=load(report)
    require(a['status']=='PASS_PENDING_HUMAN_APPROVAL' and a['total_checks']==428 and a['failed_checks']==0 and a['run_id']==c['audit_run'] and a['primary_evaluation']==c['primary_evaluation'] and a['reference_run']==c['reference_run'],'Unexpected audit metadata')
    require(a['inputs_sha256']==c['inputs_sha256'] and a['outputs_sha256']==c['audit_outputs_sha256'],'Audit pin mismatch')
    for n,h in a['outputs_sha256'].items():verify(root,audit.relative_to(root)/n,h)
    verify_comparisons(csvrows(audit/'R_Python_Numerical_Comparison.csv'))
    ref=safe(root,STATS/c['reference_run']); primary=safe(root,STATS/c['primary_evaluation']); candidate=load(ref/'Reference_Thresholds_CANDIDATE.json');lock=load(primary/'Reference_Lock.json')
    require(lock['thresholds']==candidate and lock['reference_manifest_sha256']==sha(ref/'Reference_Manifest.json') and lock['reference_run']==c['reference_run'],'Reference lock mismatch')
    for k,n in [('US',8202),('KR',8243)]:
        t=candidate[k];require(t['model_id']=='S5_'+k and t['n']==n and 0<t['P60']<t['P80']<1 and t['independent_quantile_check']=='PASS','Invalid reference candidate')
    result=primary/'Fixed_Threshold_Results.csv';rows=csvrows(result)
    targets={'KR2024':('KR',4369),'US2015_2016':('US',3993),'US2017_Mar2020':('US',5887),'US2021_2023':('US',4572)}
    require(len(rows)==48 and len({(r['target'],r['band'],r['metric']) for r in rows})==48,'Wrong primary result size')
    for r in rows:
        country,n=targets[r['target']];t=candidate[country];require(r['model_id']==t['model_id'] and float(r['P60'])==t['P60'] and float(r['P80'])==t['P80'],'Primary model threshold mismatch')
    for target,(country,n) in targets.items():require(sum(int(r['n_band']) for r in rows if r['target']==target and r['metric']=='coverage')==n,'Primary count mismatch')
    for run in c['repeat_runs']:
        p=safe(root,STATS/run);require(sha(p/'Fixed_Threshold_Results.csv')==sha(result) and load(p/'Reference_Lock.json')['thresholds']==candidate,'Repeat differs')
    for x,y in [('Primary_Evaluation_Manifest.json',primary/'Evaluation_Manifest.json'),('Primary_Fixed_Threshold_Results.csv',result),('Primary_Reference_Lock.json',primary/'Reference_Lock.json'),('Primary_Survey_Design_QC.json',primary/'Survey_Design_QC.json'),('Reference_Manifest.json',ref/'Reference_Manifest.json'),('Reference_Thresholds_CANDIDATE.json',ref/'Reference_Thresholds_CANDIDATE.json')]:require(sha(audit/x)==sha(y),'R evidence copy differs: '+x)
    print('R audit outputs: 18/18; numerical comparisons: 428/428; repeated results and reference lock: PASS',flush=True)
    return audit,ref,primary,lock

def approval(root,c,audit,ref,primary,lock,authorized):
    dst=safe(root,QC/'Approvals'/c['reference_run']); srcs={}
    # Only aggregate reports and code are archived, not individual-level data.
    for prefix,d in [('Reference',ref),('Primary_Evaluation',primary),('R_Audit',audit)]:
        for p in sorted(d.iterdir()):
            if p.is_file():
                require(p.suffix in ('.json','.csv','.py','.R','.txt','.log'),'Unexpected evidence file: '+str(p));srcs[f'{prefix}/{p.name}']=p.read_bytes()
    for run in c['repeat_runs']:
        d=root/STATS/run
        for n in ('Evaluation_Manifest.json','Fixed_Threshold_Results.csv','Reference_Lock.json','Survey_Design_QC.json'):
            srcs[f'Repeat/{run}/{n}']=(d/n).read_bytes()
    for p in (root/ENTRY,root/MOD/'build_web.py',root/MOD/'regression.py',root/MOD/'Reviewed_Evidence_Pins.json'):
        srcs['Code/'+p.name]=p.read_bytes()
    final_lock={'status':'APPROVED_FIXED_REFERENCE_ONLY','reference_run':c['reference_run'],'primary_evaluation':c['primary_evaluation'],'r_audit_run':c['audit_run'],'reference_manifest_sha256':lock['reference_manifest_sha256'],'thresholds':lock['thresholds'],'boundary_rule':'p < P60 low; P60 <= p < P80 middle; p >= P80 high; use native M0 full precision','clinical_cutoff':False,'public_release_approved':False,'stage41_scientific_freeze':False}
    srcs['Approved_Reference_Thresholds.json']=encode(final_lock)
    approval_path=dst/'Stage41F1b_Human_Approval.json'
    if dst.exists():
        existing=load(approval_path);require(existing['status']=='APPROVED_FIXED_REFERENCE_ONLY' and existing['reference_run']==c['reference_run'] and existing['r_audit_sha256']==c['audit_report_sha256'] and existing['approval_scope']==['reference thresholds','fixed-threshold temporal evaluation','independent R survey audit'],'Existing approval scope differs');srcs[approval_path.name]=approval_path.read_bytes()
    else:
        require(authorized,'First approval requires --approve-f1b (explicit researcher authorization)')
        srcs[approval_path.name]=encode({'status':'APPROVED_FIXED_REFERENCE_ONLY','created_utc':stamp(),'reference_run':c['reference_run'],'primary_evaluation':c['primary_evaluation'],'r_audit_run':c['audit_run'],'r_audit_sha256':c['audit_report_sha256'],'approval_scope':['reference thresholds','fixed-threshold temporal evaluation','independent R survey audit'],'human_authorization':'Researcher explicitly approved Stage41F-1b and invoked --approve-f1b','reference_lock_sha256':bsha(srcs['Approved_Reference_Thresholds.json']),'historical_input_hashes_verified':183,'R_output_hashes_verified':18,'comparison_count':428,'clinical_validation_completed':False,'public_release_approved':False,'stage41_scientific_freeze':False})
    srcs['Approval_File_Hashes.json']=encode({n:bsha(b) for n,b in sorted(srcs.items())});publish_directory(dst,srcs)
    print('Stage41F-1b: APPROVED_FIXED_REFERENCE_ONLY',flush=True)
    out=Path.home()/'Downloads'/f'Stage41F1b_Approval_Evidence_{stamp()}.zip';archive(dst,out);print('Approval evidence:',out,flush=True)
    return dst

def build_candidate(root,c,approval_dir,primary):
    sys.path.insert(0,str(root/MOD));from build_web import build
    old=verify(root,BASE/'index.html',c['source_web_sha256']); approved=approval_dir/'Approved_Reference_Thresholds.json';lock=load(approved);require(lock['status']=='APPROVED_FIXED_REFERENCE_ONLY','No lock approval')
    r=primary/'Fixed_Threshold_Results.csv';files={'index.html':build(old.read_text(encoding='utf-8'),lock,r.read_text(encoding='utf-8')).encode(),'Approved_Reference_Thresholds.json':approved.read_bytes(),'Approved_Fixed_Threshold_Results.csv':r.read_bytes()}
    for n in ('model_specs.json','synthetic_fixtures.json'):files[n]=(root/BASE/n).read_bytes()
    files['README_中文.txt']='本目录为独立本地研究原型，不覆盖旧网页。只启用美国 S5 原始 M0 固定参考分层；S7/S10 无固定界值，韩国未接入。容量演示仍为合成数据；不可用于临床或公开发布。网页无外部网络依赖。打开 index.html。正式使用前须核查本次回归测试证据。\n'.encode()
    files['Web_Build_Manifest.json']=encode({'status':'LOCAL_CANDIDATE_ONLY','source_index_sha256':sha(old),'approved_thresholds_sha256':sha(approved),'approval_sha256':sha(approval_dir/'Stage41F1b_Human_Approval.json'),'primary_results_sha256':sha(r),'active_fixed_strata':['S5_US'],'clinical_validation':False,'public_release':False,'files_sha256':{n:bsha(b) for n,b in sorted(files.items())}})
    dst=safe(root,NEW);publish_directory(dst,files);print('New local research webpage:',dst/'index.html',flush=True);return dst

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project-root',required=True);ap.add_argument('--approve-f1b',action='store_true');ap.add_argument('--browser-python',required=True);ap.add_argument('--browser-executable');args=ap.parse_args();root=Path(args.project_root).resolve();c=load(root/MOD/'Reviewed_Evidence_Pins.json')
    inst=load(root/MOD/'Installation_Hashes.json');require(set(inst)=={str(ENTRY),str(MOD/'build_web.py'),str(MOD/'regression.py'),str(MOD/'Reviewed_Evidence_Pins.json')},'Installation inventory differs')
    for rel,h in inst.items():verify(root,rel,h)
    audit,ref,primary,lock=verify_reviewed(root,c);approved=approval(root,c,audit,ref,primary,lock,args.approve_f1b);web=build_candidate(root,c,approved,primary)
    run=safe(root,QC/'Independent_Audits'/('Stage41F_Web_Regression_'+stamp()));run.mkdir(parents=True,exist_ok=False);report=run/'Browser_Regression.json';command=[args.browser_python,str(root/MOD/'regression.py'),'--web',str(web),'--lock',str(approved/'Approved_Reference_Thresholds.json'),'--report',str(report)]
    if args.browser_executable:command+=['--browser-executable',args.browser_executable]
    try:
        p=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=240);log=p.stdout;rc=p.returncode
    except Exception as e:log=repr(e);rc=1
    write_new(run/'Browser_Run.log',log.encode());print(log,flush=True)
    if not report.exists():write_new(report,encode({'status':'BLOCKED_OR_FAILED','error':log,'groups':{}}))
    result=load(report);ok=rc==0 and result['status']=='PASS_PENDING_REVIEW' and {k:len(v) for k,v in result['groups'].items()}=={'historical_C':24,'historical_D':24,'fixed_reference':44} and result['prediction_count']==396 and result['max_prediction_error']<=1e-12 and not result['page_errors'] and not result['remote_requests'] and all(r['pass'] for v in result['groups'].values() for r in v)
    for name in ('Web_Build_Manifest.json','index.html','Approved_Reference_Thresholds.json','Approved_Fixed_Threshold_Results.csv'):
        write_new(run/name,(web/name).read_bytes())
    for p in (root/ENTRY,root/MOD/'build_web.py',root/MOD/'regression.py',root/MOD/'Reviewed_Evidence_Pins.json',root/MOD/'Installation_Hashes.json'):
        write_new(run/p.name,p.read_bytes())
    # Verify old source still intact after update and bind evidence to exact candidate build.
    verify(root,BASE/'index.html',c['source_web_sha256']);manifest={'status':'PASS_PENDING_REVIEW' if ok else 'FAIL_OR_BLOCKED','approval_sha256':sha(approved/'Stage41F1b_Human_Approval.json'),'old_index_sha256':sha(root/BASE/'index.html'),'new_index_sha256':sha(web/'index.html'),'new_web_files_sha256':treehash(web),'test_groups':{k:len(v) for k,v in result['groups'].items()},'public_release_approved':False,'clinical_validation_completed':False,'scientific_freeze_approved':False,'outputs_sha256':treehash(run)};write_new(run/'Web_Regression_Manifest.json',encode(manifest));out=Path.home()/'Downloads'/f'{run.name}_Evidence.zip';archive(run,out);print('Stage41F web regression:',manifest['status']);print('Regression evidence:',out);print('Original webpage unchanged. No public release or overall scientific freeze.');return 0 if ok else 1
if __name__=='__main__':sys.exit(main())
