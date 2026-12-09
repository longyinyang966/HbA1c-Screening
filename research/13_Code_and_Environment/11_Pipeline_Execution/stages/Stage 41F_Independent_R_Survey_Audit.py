#!/usr/bin/env python3
"""Stage41F-1b independent R statistical audit; no approval or release."""
from __future__ import annotations
import argparse,csv,hashlib,json,math,shutil,subprocess,sys,traceback,zipfile
from pathlib import Path
from datetime import datetime,timezone
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution')
STAGES=PIPE/'stages'; SUPPORT=PIPE/'stage_support/Stage41/Independent_R_Audit'
STATS=Path('07_Statistical_Results/Stage41'); QC=Path('14_Quality_Control_and_Audit/Stage41')
NAME='Stage 41F_Independent_R_Survey_Audit.py'; RNAME='Stage41F_Independent_Survey_Audit.R'; PNAME='Stage41F_R_Audit_Protocol.json'
def need(x,msg):
    if not x: raise RuntimeError(msg)
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def write(p,x):
    with p.open('x',encoding='utf8') as f:json.dump(x,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def bound_file(root,rel,h,bound):
    p=root/rel;need(not Path(rel).is_absolute() and p.resolve().is_relative_to(root) and p.is_file() and not p.is_symlink(),'Missing or unsafe input '+str(rel));need(sha(p)==h,'SHA256 mismatch '+str(rel));rel=p.resolve().relative_to(root).as_posix();need(rel not in bound or bound[rel]==h,'Conflicting hashes '+rel);bound[rel]=h;return p
def read_csv(p):
    with Path(p).open(newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def write_csv(p,rows):
    need(bool(rows),'No comparison rows')
    with p.open('x',newline='',encoding='utf8') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def check_chain(root,cfg,bound):
    ref=STATS/cfg['reference_run']; m=load(bound_file(root,ref/'Reference_Manifest.json',cfg['reference_manifest_sha256'],bound))
    need(m['run_id']==cfg['reference_run'] and m['status']=='REFERENCE_CANDIDATE_PASS_PENDING_REVIEW' and m['target_rows_accessed'] is False,'Invalid reference manifest')
    need(m['outputs_sha256']==cfg['reference_outputs'],'Reference outputs mismatch')
    for n,h in m['outputs_sha256'].items():bound_file(root,ref/n,h,bound)
    for n,h in m['inputs_sha256'].items():bound_file(root,n,h,bound)
    th=load(root/ref/'Reference_Thresholds_CANDIDATE.json');need(set(th)=={'US','KR'},'Invalid reference country set')
    first=None;main_dir=None
    for rid,h in cfg['evaluation_manifests'].items():
        base=STATS/rid;ev=load(bound_file(root,base/'Evaluation_Manifest.json',h,bound))
        need(ev['run_id']==rid and ev['status']=='PASS_PENDING_INDEPENDENT_REVIEW' and ev['target_rows_accessed'] is True and ev['reference_manifest_sha256']==cfg['reference_manifest_sha256'],'Evaluation status/reference mismatch')
        for k in ('scientific_freeze_approved','clinical_validation_completed','public_release_approved'):need(ev[k] is False,'Unexpected approval '+k)
        need(ev['outputs_sha256']['Fixed_Threshold_Results.csv']==cfg['evaluation_results_sha256'] and ev['outputs_sha256']['Survey_Design_QC.json']==cfg['evaluation_qc_sha256'],'Repeated run result differs')
        for n,hh in ev['outputs_sha256'].items():bound_file(root,base/n,hh,bound)
        for n,hh in ev['inputs_sha256'].items():bound_file(root,n,hh,bound)
        lock=load(root/base/'Reference_Lock.json');need(lock['reference_run']==cfg['reference_run'] and lock['reference_manifest_sha256']==cfg['reference_manifest_sha256'] and lock['thresholds']==th and lock['target_rows_accessed_at_lock'] is False,'Locked threshold mismatch')
        if rid==cfg['primary_run']:first=ev;main_dir=root/base
    need(first is not None,'Primary run missing')
    # Identify eight exact paths only within the hash-bound primary evaluation manifest.
    targets={}
    for t,n in cfg['expected_n'].items():
        paths={}
        for key,suffix in [('predictions','_Frozen_Predictions.csv.gz'),('full_design','_Full_Design_Domain_For_R.csv.gz')]:
            matches=[p for p in first['inputs_sha256'] if Path(p).name==t+suffix]
            need(len(matches)==1,'Frozen source path not unique: '+t+suffix)
            paths[key]=str(root/matches[0]);paths[key+'_sha256']=first['inputs_sha256'][matches[0]]
        targets[t]={'country':'KR' if t.startswith('KR') else 'US','n':n,'full_n':cfg['expected_full'][t],'df':cfg['expected_df'][t],**paths}
    return main_dir,th,targets

def compare(cfg,th,original,actual,original_qc,actual_qc):
    checks=[]
    def check(group,key,field,a,b,tol=None):
        if tol is None:ok=str(a)==str(b);err=''
        else:
            try:
                av,bv=float(a),float(b);err=abs(av-bv);ok=math.isfinite(av) and math.isfinite(bv) and err<=tol
                if not math.isfinite(err):err='nonfinite'
            except (ValueError,TypeError):err='invalid';ok=False
        checks.append({'group':group,'key':key,'field':field,'python':a,'r':b,'abs_error':err,'tolerance': '' if tol is None else tol,'status':'PASS' if ok else 'FAIL'})
    def index(rows,fields):
        d={tuple(r[k] for k in fields):r for r in rows};need(len(d)==len(rows),'Duplicate result key');return d
    keys=('target','band','metric');old=index(original,keys);new=index(actual,keys)
    expected={(t,b,m) for t in cfg['expected_n'] for b in ('low','middle','high') for m in ('coverage','observed_prevalence','case_capture','mean_prediction')}
    need(set(old)==set(new)==expected,'Expected 48 unique metric combinations')
    tol=cfg['tolerance']
    for k in sorted(expected):
        a,b=old[k],new[k];s='/'.join(k)
        for f in ('model_id','ci_status'):check('metadata',s,f,a[f],b[f])
        for f in ('estimate','se','lower95','upper95'):check(f,s,f,a[f],b[f],tol[f])
        # Each row must carry its exact frozen country cutoffs, not rounded display values.
        c='KR' if k[0].startswith('KR') else 'US'
        for f in ('P60','P80'):
            check('threshold_row',s,f,th[c][f],b[f],tol['threshold']);need(float(a[f])==th[c][f],'Primary result cutoff mismatch')
        if k[2]=='coverage':check('band_count',s,'n_band',a['n_band'],b['n_band'])
        else:need(a['n_band']==old[(k[0],k[1],'coverage')]['n_band'] and b['n_band']==new[(k[0],k[1],'coverage')]['n_band'],'Repeated band count mismatch')
    oq=index(original_qc,('target',));rq=index(actual_qc,('target',));need(set(oq)==set(rq)=={(t,) for t in cfg['expected_n']},'Design QC keys mismatch')
    for t in cfg['expected_n']:
        a,b=oq[(t,)],rq[(t,)]
        for f in ('n_f4','full_frame_n','strata_n','psu_n'):check('design',t,f,a[f],b[f])
        check('design',t,'weight_sum_f4',a['weight_sum_f4'],b['weight_sum_f4'],tol['weight_sum_relative']*abs(float(a['weight_sum_f4'])))
        check('design_df',t,'df',cfg['expected_df'][t],b['df'])
        for k in expected:
            if k[0]==t:need(int(old[k]['df'])==cfg['expected_df'][t] and str(new[k]['df'])==str(b['df']),'Per-row df mismatch')
        for metric in ('coverage','case_capture'):
            check('closure',t,metric,1.0,sum(float(new[(t,bb,metric)]['estimate']) for bb in ('low','middle','high')),1e-10)
        need(sum(int(new[(t,bb,'coverage')]['n_band']) for bb in ('low','middle','high'))==cfg['expected_n'][t],'Band count closure')
    return checks

def package(out,export):
    export.mkdir(parents=True,exist_ok=True);p=export/(out.name+'_Evidence.zip')
    with zipfile.ZipFile(p,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.iterdir()):
            if f.is_file():z.write(f,f.name)
    print('Evidence ZIP:',p)

def run(root,export,rscript):
    need(Path(__file__).resolve()==(root/STAGES/NAME).resolve(),'Use canonical installed stage entry')
    support=root/SUPPORT;cfg=load(support/PNAME);reg=load(support/'Installation_Hashes.json')
    bound={}
    need(set(reg)=={(STAGES/NAME).as_posix(),(SUPPORT/RNAME).as_posix(),(SUPPORT/PNAME).as_posix()},'Installation manifest entries mismatch')
    for p,h in reg.items():bound_file(root,p,h,bound)
    bound_file(root,SUPPORT/'Installation_Hashes.json',sha(support/'Installation_Hashes.json'),bound)
    out=root/QC/'Independent_Audits'/('Stage41F_R_Survey_Audit_'+stamp());out.mkdir(parents=True,exist_ok=False)
    for p in (Path(__file__),support/RNAME,support/PNAME,support/'Installation_Hashes.json'):shutil.copyfile(p,out/p.name)
    report={'stage':'41F-1b','run_id':out.name,'primary_evaluation':cfg['primary_run'],'reference_run':cfg['reference_run'],'status':'FAIL_OR_BLOCKED','clinical_validation_completed':False,'scientific_freeze_approved':False,'public_release_approved':False,'human_approval':False,'scope':'Independent R verification of fixed-threshold temporal evaluation conditional on model and reference thresholds; not independent reference score generation or threshold uncertainty.'}
    rc=1
    try:
        main_dir,th,targets=check_chain(root,cfg,bound)
        print('Frozen input and historical output hash checks:',len(bound),'PASS',flush=True)
        write(out/'R_Run_Config.json',{'targets':targets,'thresholds':{c:{k:th[c][k] for k in ('P60','P80')} for c in th},'r_environment':cfg['r_environment']})
        for n in ('Evaluation_Manifest.json','Fixed_Threshold_Results.csv','Survey_Design_QC.json','Reference_Lock.json'):shutil.copyfile(main_dir/n,out/('Primary_'+n))
        for n in ('Reference_Manifest.json','Reference_Thresholds_CANDIDATE.json'):shutil.copyfile(root/STATS/cfg['reference_run']/n,out/n)
        exe=shutil.which(rscript);need(exe is not None,'BLOCKED: Rscript not available; preserve original environment')
        with (out/'R_Run.log').open('x',encoding='utf8') as log:
            p=subprocess.run([exe,'--vanilla',str(out/RNAME),str(out/'R_Run_Config.json'),str(out)],stdout=log,stderr=subprocess.STDOUT)
        print((out/'R_Run.log').read_text(encoding='utf8',errors='replace'),flush=True)
        need(p.returncode==0,'R execution failed or environment blocked; see R_Run.log')
        checks=compare(cfg,th,read_csv(main_dir/'Fixed_Threshold_Results.csv'),read_csv(out/'R_Independent_Results.csv'),load(main_dir/'Survey_Design_QC.json'),read_csv(out/'R_Survey_Design_QC.csv'))
        write_csv(out/'R_Python_Numerical_Comparison.csv',checks)
        groups={}
        for c in checks:
            g=groups.setdefault(c['group'],{'count':0,'failed':0,'max_abs_error':0.0});g['count']+=1;g['failed']+=c['status']!='PASS'
            if isinstance(c['abs_error'],(float,int)):g['max_abs_error']=max(g['max_abs_error'],c['abs_error'])
        report['checks']=groups;report['total_checks']=len(checks);report['failed_checks']=sum(c['status']!='PASS' for c in checks)
        for p,h in list(bound.items()):bound_file(root,p,h,{})
        need(report['failed_checks']==0,'Numerical mismatch; do not approve')
        report['status']='PASS_PENDING_HUMAN_APPROVAL';rc=0
    except Exception as exc:
        report['error']=str(exc);report['traceback']=traceback.format_exc();print('FAIL_OR_BLOCKED:',exc)
    finally:
        report['inputs_sha256']=bound;report['outputs_sha256']={p.name:sha(p) for p in sorted(out.iterdir()) if p.is_file()};write(out/'Stage41F_R_Independent_Audit.json',report);package(out,export)
        print('Stage41F-1b independent R survey audit:',report['status']);print('Audit directory:',out)
        for k,v in report.get('checks',{}).items():print(k,v)
        print('No automatic human approval, clinical validation, model retraining, webpage modification or scientific freeze.')
    return rc
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--project-root',type=Path,required=True);p.add_argument('--export-dir',type=Path,default=Path.home()/'Downloads');p.add_argument('--rscript',default='Rscript');a=p.parse_args();sys.exit(run(a.project_root.resolve(),a.export_dir,a.rscript))
