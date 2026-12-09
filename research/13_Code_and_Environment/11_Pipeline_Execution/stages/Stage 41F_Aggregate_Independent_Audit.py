#!/usr/bin/env python3
"""Independent aggregate audit; no estimator execution or individual records.
Uses Decimal arithmetic, not the producing script. Does not grant approval.
"""
import argparse, csv, hashlib, json, shutil, sys, zipfile
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from pathlib import Path

BASE = Path('07_Statistical_Results/Stage35/Stage35_20261120T065427_246053Z')
STAGE = Path('07_Statistical_Results/Stage41')
CODE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 41F_Aggregate_Recheck.py')
HIST = {'Risk_Stratification.csv':'bb8c13de88b383c8a71ced9149f0efd5fee5ec9c86d6df359a1cf7456a195057','TopK_Capture.csv':'344dc1bd707c83ab4e662a4a9a0b04690e78a1a75df8d5df02b1a577e4577b23'}
PRODUCER = 'dce4bcaea1d1b5daba921ab0211d4f9615c52fdbf3e678746357d0de66e80036'
COHORTS = {'KR2024':4369,'US2015_2016':3993,'US2017_Mar2020':5887,'US2021_2023':4572}
TOL = Decimal('1e-10')
FILES = {'Risk_Bands_S5_Local.csv','Capacity_S5_Local.csv','Capacity_Identity_Check.csv','Stage41F_Aggregate_Recheck.py'}
LIMITS = ['Post-hoc aggregate descriptive re-expression; no design CI or individual band counts', 'No fixed reference thresholds or independent threshold validation', 'No individual-record or web-engine replay', 'No clinical safety, deferral, public release or scientific freeze approval']

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def load(p): return json.loads(p.read_text(encoding='utf-8'))
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f); require(r.fieldnames and len(set(r.fieldnames))==len(r.fieldnames),f'Invalid CSV header: {p}')
        return list(r)
def d(x):
    v=Decimal(str(x));require(v.is_finite(),f'Nonfinite number: {x}');return v
def index(rs,fn):
    result={}
    for r in rs:
        k=fn(r);require(k not in result,f'Duplicate key: {k}');result[k]=r
    return result

def audit(root, run, report, comparisons):
    reg=load(root/STAGE/'Stage41_Registration.json')
    registered=reg['registered_files_sha256']; require(bool(registered),'Empty registration')
    for name,h in registered.items():
        p=(root/name).resolve();require(p.is_relative_to(root) and p.is_file() and sha(p)==h,f'Registered file mismatch: {name}')
    report['registration_files_verified']=len(registered)
    require(sha(root/CODE)==PRODUCER,'Installed producer hash mismatch')
    manifest=load(run/'Stage41F_Aggregate_Manifest.json')
    require(manifest['stage']=='41F' and manifest['status']=='PASS_PENDING_REVIEW','Unexpected source run status')
    require(manifest['cohorts']==COHORTS and manifest['checks']==16 and d(manifest['tolerance'])==TOL,'Unexpected source manifest parameters')
    require(manifest['source_files']=={str(BASE/n):h for n,h in HIST.items()},'Source manifest mismatch')
    require(set(manifest['outputs_sha256'])==FILES,'Unexpected output file set')
    for name,h in HIST.items(): require(sha(root/BASE/name)==h,f'Historical hash mismatch: {name}')
    report['historical_source_hashes']=HIST
    for name,h in manifest['outputs_sha256'].items(): require(sha(run/name)==h,f'Output hash mismatch: {name}')
    require(sha(run/'Stage41F_Aggregate_Recheck.py')==PRODUCER,'Archived producer hash mismatch')
    report['output_hashes_verified']=manifest['outputs_sha256']
    report['source_manifest_sha256']=sha(run/'Stage41F_Aggregate_Manifest.json')
    def compare(group,key,field,expected,actual):
        err=abs(d(expected)-d(actual)); ok=err<=TOL
        comparisons.append(dict(group=group,key=str(key),field=field,expected=str(expected),actual=str(actual),abs_error=str(err),status='PASS' if ok else 'FAIL'))
    dec=index([r for r in rows(root/BASE/'Risk_Stratification.csv') if r['strategy']=='S5_LOCAL' and r['target'] in COHORTS],lambda r:(r['target'],int(r['risk_decile_high_to_low'])))
    hist=index([r for r in rows(root/BASE/'TopK_Capture.csv') if r['strategy']=='S5_LOCAL' and r['target'] in COHORTS],lambda r:(r['target'],d(r['capacity'])))
    bands=index(rows(run/'Risk_Bands_S5_Local.csv'),lambda r:(r['target'],r['relative_band']))
    caps=index(rows(run/'Capacity_S5_Local.csv'),lambda r:(r['target'],d(r['capacity'])))
    checks=index(rows(run/'Capacity_Identity_Check.csv'),lambda r:(r['target'],d(r['capacity'])))
    capkeys={(t,Decimal(k)/10) for t in COHORTS for k in range(1,5)}
    require(set(dec)=={(t,k) for t in COHORTS for k in range(1,11)},'Decile keys mismatch')
    require(set(hist)==set(caps)==set(checks)==capkeys,'Capacity keys mismatch')
    require(set(bands)=={(t,b) for t in COHORTS for b in ('Higher','Middle','Lower')},'Band keys mismatch')
    with localcontext() as ctx:
        ctx.prec=50
        for t,n in COHORTS.items():
            pop=[]; events=[]; predicted=[]
            for k in range(1,11):
                r=dec[t,k]; require(int(r['n_f4'])==n,'Decile cohort count mismatch')
                w,y,p=map(d,(r['weighted_fraction'],r['observed_event_fraction'],r['mean_prediction']))
                require(abs(w-Decimal('.1'))<=TOL and 0<=y<=1 and 0<=p<=1,'Invalid decile values')
                pop.append(w);events.append(w*y);predicted.append(w*p)
            prevalence=sum(events);require(prevalence>0 and abs(sum(pop)-1)<=TOL,'Invalid population totals')
            for b,start,end in [('Higher',0,2),('Middle',2,4),('Lower',4,10)]:
                key=(t,b);r=bands[key];mass=sum(pop[start:end]);ev=sum(events[start:end]);pr=sum(predicted[start:end])
                require(r['strategy']=='S5_LOCAL' and int(r['cohort_n_f4'])==n and r['deciles_high_to_low']==f'{start+1}-{end}' and r['evidence']=='POST_HOC_AGGREGATE_DESCRIPTIVE_NO_CI',f'Band metadata mismatch: {key}')
                vals={'weighted_population_fraction':mass,'observed_event_fraction':ev/mass,'mean_prediction':pr/mass,'case_capture_fraction':ev/prevalence,'cases_per_1000_total':1000*ev}
                for field,value in vals.items():compare('bands',key,field,value,r[field])
            for k in range(1,5):
                q=Decimal(k)/10;key=(t,q);r=caps[key];h=hist[key];c=checks[key]
                mass=sum(pop[:k]);ev=sum(events[:k]);ppv=ev/mass;capture=ev/prevalence
                require(r['strategy']=='S5_LOCAL' and r['evidence']=='STAGE35_AGGREGATE_IDENTITY_RECHECK_NO_CI' and int(h['n_f4'])==n,f'Capacity metadata mismatch: {key}')
                require(c['status']=='PASS' and int(c['metrics_compared'])==10 and 0<=d(c['max_abs_error'])<=TOL,f'Invalid producer check: {key}')
                vals={'actual_fraction':mass,'capture':capture,'missed':1-capture,'PPV':ppv,'NNS':1/ppv,'prevalence':prevalence,'cases_per_1000':1000*ev,'weighted_event_fraction':prevalence,'baseline_random_expected_capture':q,'delta_capture_vs_random':capture-q}
                for field,value in vals.items():
                    compare('capacity',key,field,value,r[field]);compare('historical_topk',key,field,value,h[field])
                producer_err=max(abs(d(r[field])-d(h[field])) for field in vals)
                compare('producer_check',key,'max_abs_error',producer_err,c['max_abs_error'])
    compare('producer_manifest','all','max_abs_error',max(d(c['max_abs_error']) for c in checks.values()),manifest['max_abs_error'])
    groups={g:[r for r in comparisons if r['group']==g] for g in ('bands','capacity','historical_topk','producer_check','producer_manifest')}
    report['independent_recalculation']={g:{'count':len(rs),'max_abs_error':str(max(d(r['abs_error']) for r in rs)),'failed':sum(r['status']=='FAIL' for r in rs)} for g,rs in groups.items()}
    require([len(rs) for rs in groups.values()]==[60,160,160,16,1],'Unexpected comparison count')
    require(all(r['status']=='PASS' for r in comparisons),'Independent numerical comparison failed')

def main():
    p=argparse.ArgumentParser();p.add_argument('--project-root',required=True,type=Path);p.add_argument('--run-id',required=True);p.add_argument('--export-dir',type=Path,default=Path.home()/'Downloads');a=p.parse_args()
    root=a.project_root.resolve();require(Path(a.run_id).name==a.run_id and a.run_id.startswith('Stage41F_Aggregate_'),'Invalid run ID')
    run=root/STAGE/a.run_id;require(run.is_dir(),'Source run missing');qc=root/'14_Quality_Control_and_Audit/Stage41';require(qc.is_dir(),'Stage41 QC directory missing')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ');dest=qc/'Independent_Audits'/('Stage41F_Aggregate_Audit_'+stamp);dest.mkdir(parents=True,exist_ok=False)
    report={'stage':'41F','run_id':a.run_id,'audit_utc':stamp,'status':'FAIL','tolerance':str(TOL),'method':'Independent standard-library Decimal weighted sums; does not import producer','audit_code_sha256':sha(Path(__file__)),'human_approval':False,'scientific_freeze_approved':False,'public_release_approved':False,'clinical_validation_completed':False,'limitations':LIMITS}
    comparisons=[]
    try:
        audit(root,run,report,comparisons);report['status']='PASS_PENDING_HUMAN_APPROVAL'
    except Exception as exc: report['error']=f'{type(exc).__name__}: {exc}'
    if comparisons:
        with (dest/'Independent_Numerical_Checks.csv').open('x',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(comparisons[0]));w.writeheader();w.writerows(comparisons)
    shutil.copyfile(Path(__file__).resolve(),dest/'Stage41F_Aggregate_Independent_Audit.py')
    report['audit_output_sha256']={p.name:sha(p) for p in sorted(dest.iterdir())}
    (dest/'Stage41F_Aggregate_Independent_Review.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    a.export_dir.mkdir(parents=True,exist_ok=True);archive=a.export_dir/('Stage41F_Independent_Audit_Evidence_'+stamp+'.zip')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(dest.iterdir()):z.write(f,f.name)
    print('Stage41F independent aggregate audit:',report['status'])
    for k,v in report.get('independent_recalculation',{}).items(): print(k,v)
    if 'error' in report:print(report['error'])
    print('Audit directory:',dest,'\nEvidence ZIP:',archive)
    print('No automatic human approval, clinical validation, public release or scientific freeze.')
    return 0 if report['status']=='PASS_PENDING_HUMAN_APPROVAL' else 1
if __name__=='__main__':sys.exit(main())
