#!/usr/bin/env python3
"""Stage41F-2b: independent descriptive replay, not new inference or model fitting."""
import argparse, csv, hashlib, json, math, shutil, sys, zipfile
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict

NAME='Stage 41F_Individual_Capacity_Replay.py'
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution')
SUP=PIPE/'stage_support/Stage41/Individual_Capacity_Replay'
QC=Path('14_Quality_Control_and_Audit/Stage41/Independent_Audits')
RESULT=Path('07_Statistical_Results/Stage41')
CAPS=(.1,.2,.3,.4)
TOL=1e-10
METRICS=('actual_fraction','capture','missed','PPV','NNS','prevalence','cases_per_1000','weighted_event_fraction','baseline_random_expected_capture','delta_capture_vs_random')
Y='Y_HbA1c_ge_5p7_candidate'
ALLOWED={'KR2024':{'2024','KNHANES_2024'},'US2015_2016':{'2015_2016','2015-2016'},'US2017_Mar2020':{'2017_Mar2020','2017-Mar2020','2017-2020Mar','2017_2020_03','2017-2020-03','2017-March2020'},'US2021_2023':{'2021_2023','2021-2023'}}

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()
def safe(root,rel):
    p=(root/rel).resolve();need(p.is_relative_to(root),'Path outside root');return p
def dump(p,obj):
    with p.open('x',encoding='utf8') as f:json.dump(obj,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
def table(p,rows):
    need(bool(rows),'Empty table');
    with p.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def readcsv(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def close(a,b,tol=TOL):return math.isfinite(a) and math.isfinite(b) and abs(a-b)<=tol

def grouped_replay(y,p,w,q):
    # Independent group-level sums; no Stage35 import or individual selection-vector routine.
    need(len(y)==len(p)==len(w)>0 and 0<q<1,'Invalid array lengths or capacity')
    g=defaultdict(lambda:([],[]))
    for yi,pi,wi in zip(y,p,w):
        need(yi in (0,1) and math.isfinite(pi) and 0<=pi<=1 and math.isfinite(wi) and wi>0,'Invalid binary outcome, score or weight')
        g[pi][0].append(wi);g[pi][1].append(wi*yi)
    total=math.fsum(w);pos=math.fsum(wi*yi for wi,yi in zip(w,y));need(pos>0,'No events')
    groups=[(s,math.fsum(g[s][0]),math.fsum(g[s][1]),len(g[s][0])) for s in sorted(g,reverse=True)]
    budget=q*total; remaining=budget;mass=[];event=[];boundary=None
    for s,m,e,n in groups:
        if remaining<=0:break
        take=min(m,remaining);f=take/m
        mass.append(take);event.append(f*e);remaining-=take
        boundary=(s,m,n,f)
    a=math.fsum(mass);tp=math.fsum(event);need(a>0 and tp>0 and boundary is not None,'Empty selection or events')
    prev=pos/total;cap=tp/pos;ppv=tp/a
    v=dict(actual_fraction=a/total,capture=cap,missed=1-cap,PPV=ppv,NNS=1/ppv,prevalence=prev,cases_per_1000=1000*tp/total,weighted_event_fraction=prev,baseline_random_expected_capture=q,delta_capture_vs_random=cap-q)
    need(close(v['actual_fraction'],q),'Weighted capacity not exact')
    need(close(v['cases_per_1000'],1000*v['actual_fraction']*v['PPV']) and close(cap*prev,tp/total),'Metric identity failed')
    s,m,n,f=boundary
    return v,dict(boundary_score=s,boundary_group_n=n,boundary_group_weight_fraction=m/total,boundary_inclusion_fraction=f,weighted_capacity_error=abs(a/total-q),score_groups=len(groups))

def selftest():
    y=[1,0,1,0];p=[.9,.8,.8,.1];w=[1.,2.,3.,4.]
    v,b=grouped_replay(y,p,w,.3)
    need(close(v['capture'],.55) and close(v['PPV'],2.2/3) and close(b['boundary_inclusion_fraction'],.4),'Known fractional tie case')
    v2,b2=grouped_replay(y[::-1],p[::-1],w[::-1],.3)
    need(all(close(v[k],v2[k]) for k in METRICS) and b==b2,'Permutation invariance')
    v3,b3=grouped_replay(y,p,[x*17 for x in w],.3)
    need(all(close(v[k],v3[k]) for k in METRICS),'Weight rescaling invariance')
    v4,b4=grouped_replay(y,p,w,.1);need(close(v4['capture'],.25) and close(b4['boundary_inclusion_fraction'],1),'Exact boundary')
    for bad in ([1.,-2.,3.,4.],[1.,float('nan'),3.,4.]):
        try:grouped_replay(y,p,bad,.3)
        except RuntimeError:pass
        else:raise RuntimeError('Bad weight accepted')
    return ['known_fractional_tie','permutation_invariance','weight_rescaling','exact_boundary','negative_weight_rejected','nonfinite_weight_rejected']

def records(root,target,spec):
    import pandas as pd
    import numpy as np
    c=spec['country'];wn='evaluation_weight_25' if c=='KR' else 'evaluation_weight';pn='p_S5_'+c
    def load(role,cols):
        d=pd.read_csv(safe(root,spec[role]),compression='infer',dtype={'period':'string','participant_id':'string'},usecols=cols)
        for k in ('period','participant_id'):
            need(d[k].notna().all(),'Missing key '+target);d[k]=d[k].str.strip();need(d[k].str.len().gt(0).all(),'Empty key '+target)
        need(set(d.period).issubset(ALLOWED[target]),'Period mismatch '+target)
        need(not d.participant_id.duplicated().any(),'Duplicate key '+target)
        return d
    d=load('predictions',['period','participant_id',Y,pn,wn,'survey_stratum_key','survey_psu_key'])
    f=load('full_design',['period','participant_id','strata','psu','w','F4'])
    need(len(d)==spec['n'] and len(f)==spec['full_n'],'Cohort count mismatch '+target)
    need(f.F4.isin([0,1]).all() and np.isfinite(f.w).all() and (f.w>0).all(),'Invalid full-frame domain or weights '+target)
    for key in ('strata','psu'):need(f[key].notna().all() and f[key].astype(str).str.strip().str.len().gt(0).all(),'Invalid design key '+target)
    domain=f.loc[f.F4==1,['participant_id','strata','psu','w']]
    need(len(domain)==len(d),'F4 size mismatch '+target)
    m=d.merge(domain,on='participant_id',validate='one_to_one');need(len(m)==len(d),'F4 key mismatch '+target)
    need(np.allclose(m[wn],m.w,rtol=1e-8,atol=1e-6),'Weight mismatch '+target)
    for a,b in [('survey_stratum_key','strata'),('survey_psu_key','psu')]:
        need(m[a].notna().all() and (m[a].astype(str).str.strip()==m[b].astype(str).str.strip()).all(),'Design key mismatch '+target)
    return d[Y].astype(float).tolist(),d[pn].astype(float).tolist(),d[wn].astype(float).tolist(),dict(target=target,n_f4=len(d),full_frame_n=len(f),weight_sum_f4=math.fsum(d[wn]),domain_keys='PASS',weight_match='PASS',design_keys='PASS')

def index_rows(rows,targets):
    ix={}
    for r in rows:
        if r['strategy']!='S5_LOCAL':continue
        k=(r['target'],float(r['capacity']));need(k[0] in targets and k[1] in CAPS and k not in ix,'Unexpected or duplicate historical key')
        ix[k]=r
    need(set(ix)=={(t,q) for t in targets for q in CAPS},'Historical key grid incomplete');return ix

def compare(vals,row,target,q,source):
    out=[]
    for k in METRICS:
        a=vals[k];b=float(row[k]);e=abs(a-b);out.append(dict(target=target,capacity=q,source=source,metric=k,recomputed=a,historical=b,abs_error=e,tolerance=TOL,status='PASS' if close(a,b) else 'FAIL'))
    return out

def run(root,download):
    pinpath=root/SUP/'Stage41F2b_Input_Pins.json';install=root/SUP/'Installation_Hashes.json'
    need((root/RESULT).is_dir() and (root/QC).is_dir(),'Stage41 directories absent')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ');dest=root/QC/('Stage41F2b_Individual_Capacity_'+stamp);dest.mkdir(exist_ok=False)
    status='FAIL_OR_BLOCKED';error=None;checks=[];inputs={};qc=[];out=[];bound=[];tests=[]
    try:
        for rel,h in json.loads(install.read_text())['files_sha256'].items():need(sha(safe(root,rel))==h,'Installed code drift: '+rel)
        pins=json.loads(pinpath.read_text());ap=pins['aggregate_approval'];inputs={ap['path']:ap['sha256'],**pins['aggregate_evidence_sha256']}
        for s in pins['targets'].values():
            for role in ('predictions','full_design'):inputs[s[role]]=s[role+'_sha256']
        for rel,h in inputs.items():need(sha(safe(root,rel))==h,'Frozen file hash mismatch: '+rel)
        approval=json.loads(safe(root,ap['path']).read_text());need(approval['status']=='APPROVED_AGGREGATE_ONLY' and approval['human_approval'] is True and set(approval['approval_scope'])=={'41F-1a','41F-2a'},'Historical approval scope mismatch')
        tests=selftest();print('Frozen inputs and synthetic selftests: PASS',flush=True)
        hrows=readcsv(safe(root,pins['stage35_topk']));arows=readcsv(safe(root,pins['aggregate_capacity']));targets=pins['targets'];hi=index_rows(hrows,targets);ai=index_rows(arows,targets)
        for target,spec in targets.items():
            y,p,w,qc_row=records(root,target,spec);qc.append(qc_row)
            for q in CAPS:
                need(int(hi[target,q]['n_f4'])==spec['n'],'Historical sample mismatch')
                vals,b=grouped_replay(y,p,w,q)
                out.append(dict(target=target,strategy='S5_LOCAL',n_f4=spec['n'],capacity=q,**vals,evidence='DESCRIPTIVE_NO_CI_FRACTIONAL_TIES'))
                bound.append(dict(target=target,capacity=q,**b))
                checks.extend(compare(vals,hi[target,q],target,q,'Stage35'));checks.extend(compare(vals,ai[target,q],target,q,'Stage41F_aggregate'))
            print(target,':',len(y),'F4 records; four capacities replayed',flush=True)
        need(len(checks)==320 and len(out)==16 and len(qc)==4,'Incomplete comparisons')
        table(dest/'Individual_Capacity_Results.csv',out);table(dest/'Boundary_Tie_QC.csv',bound);table(dest/'Cohort_QC.csv',qc);table(dest/'Historical_Comparison.csv',checks)
        need(all(r['status']=='PASS' for r in checks),'Historical numerical mismatch; see comparison CSV')
        # Preserve original approved point estimates for display, not newly rounded numbers.
        display=[{k:(float(r[k]) if k in METRICS or k=='capacity' else int(r[k]) if k=='n_f4' else r[k]) for k in ('target','strategy','n_f4','capacity',*METRICS,'evidence')} for r in hi.values()]
        dump(dest/'Capacity_Web_Data_CANDIDATE.json',{'endpoint':'concurrent HbA1c >=5.7%','source':pins['stage35_topk'],'source_sha256':inputs[pins['stage35_topk']],'scope':'S5_LOCAL only; historical cohort-level point estimates; no CI; fractional ties; not a patient scheduling rule','rows':display,'status':'PASS_PENDING_REVIEW','public_release_approved':False})
        status='PASS_PENDING_REVIEW'
    except Exception as e:
        # Do not export participant records or stack traces.
        error=str(e) if isinstance(e,(RuntimeError,FileNotFoundError)) else type(e).__name__+' (inspect local code/environment)'
        print('STOP:',error,flush=True)
    for p in (Path(__file__).resolve(),pinpath,install):
        if p.is_file():shutil.copyfile(p,dest/p.name)
    manifest=dict(stage='41F-2b',status=status,created_utc=stamp,scope='Retrospective descriptive replay of existing S5_LOCAL Stage35 capacity outputs; no new statistical inference',inputs_sha256_expected=inputs,inputs_all_verified=bool(tests),selftests=tests,cohorts=len(qc),n_f4=sum(r['n_f4'] for r in qc),comparisons=len(checks),failed=sum(r['status']!='PASS' for r in checks),max_abs_error=max((r['abs_error'] for r in checks),default=None),tolerance=TOL,error=error,outputs_sha256={p.name:sha(p) for p in sorted(dest.iterdir())},human_approval=False,public_release_approved=False,clinical_validation_completed=False,individual_records_exported=False)
    dump(dest/'Stage41F2b_Manifest.json',manifest)
    download.mkdir(parents=True,exist_ok=True);archive=download/(dest.name+'_Evidence.zip')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(dest.iterdir()):z.write(p,p.name)
    print('Stage41F-2b:',status,'\nComparisons:',len(checks),'Failed:',manifest['failed'],'Max error:',manifest['max_abs_error'],'\nEvidence ZIP:',archive)
    return 0 if status=='PASS_PENDING_REVIEW' else 1

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project-root',type=Path);ap.add_argument('--self-test',action='store_true');a=ap.parse_args()
    if a.self_test:print('Synthetic selftest: PASS',selftest());return 0
    need(a.project_root is not None,'--project-root required');return run(a.project_root.resolve(),Path.home()/'Downloads')
if __name__=='__main__':sys.exit(main())
