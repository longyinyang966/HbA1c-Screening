#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage38E: five-level domestic temporal evaluation (post-hoc only).

Requires the companion Stage38D script and an approved model freeze. Uses the
original four signed F4 cohorts and exact survey weights. All predictions are
made before opening target outcome columns in this stage. No target tuning.
Prepare -> approve -> run -> audit -> freeze -> verify. Stage38G must perform
survey-design inference separately; this stage publishes point estimates only.
"""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, math, os, re, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

D_NAME='Stage 38D_Five_Level_Fixed_Algorithm_Development_and_Freeze.py'
D_PATH=Path(__file__).resolve().with_name(D_NAME)
def load_d():
    sp=importlib.util.spec_from_file_location('hb38d_companion',D_PATH)
    if not sp or not sp.loader:raise RuntimeError('Missing companion Stage38D script')
    m=importlib.util.module_from_spec(sp);sys.modules[sp.name]=m;sp.loader.exec_module(m);return m
D=load_d()
QC=Path('14_Quality_Control_and_Audit/Stage38E')
RESULT=Path('07_Statistical_Results/Stage38E')
TARGETS={'KR2024':('KR',4369,None),'US2015_2016':('US',3993,'Analysis_NHANES_2015_2016.parquet'),'US2017_Mar2020':('US',5887,'Analysis_NHANES_2017_March2020.parquet'),'US2021_2023':('US',4572,None)}
CAPS=(.10,.20,.30,.40)
THRESHOLDS=tuple(round(i/100,2) for i in range(5,81,5))
GRADE='POST_HOC_EXPLORATORY_DESCRIPTIVE_NO_CI_P'
LIMITS=[
 'All four common F4 cohorts, 60 fixed-algorithm cells (4 targets x 3 methods x 5 information sets).',
 'No re-selection, recalibration, target-driven threshold tuning or imputation from target data.',
 'Comparisons are between fixed algorithm procedures, not the original independent-selection confirmatory strategies.',
 'Survey-weighted descriptive point estimates only; Stage38G must use the signed FULL design frame for design-based variance and paired inference.',
 'M24 unweighted training; M29 weight API forwarded but internal use unverified; M03 weighted development fitting.',
 'Exact weighted Top-K with symmetric fractional cutoff ties; not a unique-person scheduling rule.',
 'Calibration intercept/slope are descriptive weighted logistic fits, not model updates. DCA thresholds are fixed; accuracy at 0.5.',
 'Private participant-level F4 prediction files stay on local machine, never include them in manuscript/export archives.',
 'All analysis is post-hoc; no change to Stage25/Stage39 historical conclusions or frozen sources.'
]
def need(ok,msg):
    if not ok:raise RuntimeError('STAGE38E_STOP: '+str(msg))
def paths(root,rid):
    need(re.fullmatch(r'Stage38E_\d{8}T\d{6}_\d{6}Z',rid or '') is not None,'invalid run ID')
    q=root/QC/rid;r=root/RESULT/rid
    return {'qc':q,'result':r,'plan':q/'Evaluation_Contract.json','approval':q/'Target_Outcome_Access_APPROVED.json','private':r/'Private_Predictions','manifest':r/'Result_Manifest.json','audit':q/'Independent_Replay_Audit.json','freeze':q/'Scientific_Freeze_APPROVED.json'}
def normalize_ids(s):
    return s.astype('string').str.strip().str.replace(r'^([0-9]+)\.0$',r'\1',regex=True)
def keys(frame,target,s35):
    x=frame.copy()
    # Stage35.target_data already canonicalizes period. Stage10 uses a
    # distinct frozen underscore spelling for the 2017-March2020 cycle.
    raw=x['period'].astype(str).str.strip()
    if set(raw)=={target}:
        x['period']=target
    else:
        if target=='US2017_Mar2020':x['period']=raw.replace({'2017_March2020':'2017_Mar2020'})
        x=s35.canonical_period(x,target)
    x['participant_id']=normalize_ids(x['participant_id'])
    need(x['participant_id'].notna().all() and x['participant_id'].str.len().gt(0).all() and not x.duplicated(D.KEYS).any(),target+' invalid normalized keys')
    return x

def snapshot(root,drid):
    dp,dm=D.verify(root,drid)
    s35=D.mod(root,'s35');e=s35.preflight(root,announce=False)
    need(set(e['paths'])==set(TARGETS),'four target contract mismatch')
    inputs={}
    for t,ps in e['paths'].items():
        need(ps['country']==TARGETS[t][0],'target country drift '+t)
        inputs[t]={role:{'path':path,'sha256':D.sha(D.safe(root,path))} for role,path in ps.items() if role!='country'}
    stage10=D.readj(D.pinned(root,D.STAGE10));feature_sources={}
    for t,(_,_,fname) in TARGETS.items():
        if fname:
            hits=[(p,h) for p,h in stage10['outputs'].items() if Path(p).name==fname]
            need(len(hits)==1,'ambiguous Stage10 target source '+t)
            D.pinned(root,hits[0]);feature_sources[t]={'path':hits[0][0],'sha256':hits[0][1]}
        else:
            # Use the exact Stage30/31 controlled release loaders, which select
            # the frozen F4 keys without reading HbA1c labels.
            key='s30' if t=='KR2024' else 's31';m=D.mod(root,key)
            ev=m.base_evidence(root) if t=='KR2024' else m.evidence(root)
            f=Path(ev['stage25' if t=='KR2024' else 'stage28']['clinical'])
            if not f.is_absolute():f=root/f
            feature_sources[t]={'path':D.relative(root,f),'sha256':D.sha(f),'loader':key}
    return {'d_run_id':drid,'d_freeze_sha256':D.sha(dp['freeze']),'d_manifest_sha256':D.sha(dp['manifest']),'d_code_sha256':D.sha(D_PATH),'code_sha256':D.sha(__file__),'target_sources':inputs,'feature_sources':feature_sources,'backend_sources':{k:D.sha(D.source(root,k)) for k in ('s30','s31','s35')},'environment':D.env_versions(),'policy':LIMITS,'grade':GRADE,'capacities':list(CAPS),'thresholds':list(THRESHOLDS)}

def prepare(root,drid):
    snap=snapshot(root,drid);rid='Stage38E_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ');p=paths(root,rid)
    D.putj(p['plan'],{'stage':'Stage38E','run_id':rid,'created_utc':D.utc(),**snap});print('[PREPARED_METADATA_ONLY]',rid);print('Contract SHA256:',D.sha(p['plan']));print('Next: --mode approve --run-id',rid)

def checked(root,rid,approved=True):
    p=paths(root,rid);pl=D.readj(p['plan']);need(pl['run_id']==rid,'evaluation plan identity mismatch');snap=snapshot(root,pl['d_run_id']);need(all(pl.get(k)==v for k,v in snap.items()),'frozen evaluation sources/plan/environment drift')
    if approved:
        a=D.readj(p['approval']);need(a.get('decision')=='yes' and a.get('plan_sha256')==D.sha(p['plan']) and a.get('d_freeze_sha256')==pl['d_freeze_sha256'],'target access authorization invalid')
    return p,pl

def approve(root,rid):
    p,pl=checked(root,rid,False);print('\n'.join(LIMITS));print('Plan SHA256:',D.sha(p['plan']))
    if input('Approve post-hoc frozen target evaluation? Type yes: ').strip()!='yes':return
    D.putj(p['approval'],{'decision':'yes','run_id':rid,'plan_sha256':D.sha(p['plan']),'d_freeze_sha256':pl['d_freeze_sha256'],'time_utc':D.utc(),'local_researcher_declaration':True})

def features(root,pl,target):
    import pandas as pd,numpy as np
    s35=D.mod(root,'s35');f=pl['feature_sources'][target];path=D.pinned(root,(f['path'],f['sha256']))
    if target in ('KR2024','US2021_2023'):
        m=D.mod(root,f['loader']);ev=m.base_evidence(root) if target=='KR2024' else m.evidence(root);raw=m.load_features(ev)
    else:raw=pd.read_parquet(path,columns=D.KEYS+D.FEATURES)
    raw=keys(raw[D.KEYS+D.FEATURES],target,s35)
    local=pl['target_sources'][target]['local'];p=D.pinned(root,(local['path'],local['sha256']))
    # Membership only, no Y or pre-existing model predictions loaded here.
    kk=keys(pd.read_csv(p,usecols=D.KEYS,dtype='string'),target,s35)
    n=TARGETS[target][1];need(len(kk)==n,target+' F4 count mismatch')
    x=kk.merge(raw,on=D.KEYS,how='left',validate='one_to_one',indicator=True)
    need(len(x)==n and x['_merge'].eq('both').all(),target+' incomplete feature/F4 alignment')
    x=x.drop(columns='_merge').sort_values(D.KEYS,kind='mergesort').reset_index(drop=True)
    for k in D.FEATURES:x[k]=pd.to_numeric(x[k],errors='raise')
    need(np.isfinite(x[D.FEATURES].to_numpy(float)).all(),target+' nonfinite common F4 features')
    for k in ('I5_female','I5_current_smoker','I7_hypertension_history'):need(set(x[k]).issubset({0,1}),target+' binary coding drift')
    need(set(x['I7_education_3level']).issubset({1,2,3}),target+' education coding drift')
    return x

def private_write(df,p):
    p.parent.mkdir(parents=True,exist_ok=True,mode=0o700);need(not p.exists(),'refuse overwrite '+str(p));df.to_parquet(p,index=False);p.chmod(0o600)

def score_worker(root,rid,task,replay=False):
    import pandas as pd
    # Parent run/audit revalidates the complete signed matrix. Each isolated
    # scoring worker revalidates its own immutable model and all files it reads,
    # rather than repeatedly rehashing 29 unrelated large model bundles.
    p=paths(root,rid);pl=D.readj(p['plan']);ap=D.readj(p['approval'])
    need(pl['run_id']==rid and pl['code_sha256']==D.sha(__file__) and pl['d_code_sha256']==D.sha(D_PATH) and ap['decision']=='yes' and ap['plan_sha256']==D.sha(p['plan']) and ap['d_freeze_sha256']==pl['d_freeze_sha256'],'worker authorization invalid')
    dp=D.paths(root,pl['d_run_id']);need(D.sha(dp['freeze'])==pl['d_freeze_sha256'] and D.sha(dp['manifest'])==pl['d_manifest_sha256'],'D freeze changed')
    dm=D.readj(dp['manifest']);e=next(x for x in dm['entries'] if x['task']==task);D.verify_entry(root,e);c,m,i=task.split('_')
    for t,(country,n,_) in TARGETS.items():
        if c!=country:continue
        df=features(root,pl,t);pred=D.predict(root,e,df);D.verify_entry(root,e)
        dest=p['private']/'Label_Free_Scores'/t/f'{task}.parquet'
        if replay:
            old=pd.read_parquet(dest);need(old[D.KEYS].astype(str).equals(df[D.KEYS].astype(str)),'score replay keys changed '+task+' '+t)
            import numpy as np
            need(np.allclose(old['probability'],pred,rtol=0,atol=1e-10),'fresh process score replay differs '+task+' '+t)
        else:private_write(df[D.KEYS].assign(probability=pred),dest)
    print('[REPLAY_PASS]' if replay else '[SCORE_PASS]',task,flush=True)

def launch(root,rid,task,replay=False):
    p=paths(root,rid);mode='replay-worker' if replay else 'score-worker';log=p['qc']/'Logs'/f'{mode}_{task}_{datetime.now(timezone.utc).strftime("%H%M%S_%f")}.log';log.parent.mkdir(parents=True,exist_ok=True)
    print('[WORKER]',mode,task,flush=True)
    with log.open('x') as f:cp=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--root',str(root),'--mode',mode,'--run-id',rid,'--task',task],cwd=root,env={**os.environ,**D.THREADS},stdout=f,stderr=subprocess.STDOUT)
    print(log.read_text(errors='replace')[-2200:],flush=True);need(cp.returncode==0,'worker failed; inspect '+str(log))

def score_path(p,t,task):return p['private']/'Label_Free_Scores'/t/f'{task}.parquet'
def expected_scores(p):return {(t,task):score_path(p,t,task) for t,(c,_,_) in TARGETS.items() for task in D.TASKS if task.startswith(c+'_')}

def seal_scores(root,p,pl):
    expected=expected_scores(p);need(len(expected)==60 and all(f.is_file() for f in expected.values()),'not all 60 label-free scores exist')
    return {D.relative(root,f):D.sha(f) for f in expected.values()}

def calibration(y,p,w):
    import numpy as np
    from scipy.special import expit
    from scipy.optimize import brentq,minimize
    z=np.log(np.clip(p,1e-6,1-1e-6)/np.clip(1-p,1e-6,1-1e-6));v=w/w.sum()
    intercept=brentq(lambda a:float(np.dot(v,expit(a+z)-y)),-60,60)
    if np.ptp(z)<1e-10:return float(intercept),None,None,'SLOPE_NOT_ESTIMABLE_CONSTANT_PROBABILITY'
    X=np.column_stack([np.ones(len(z)),z])
    def obj(b):
        h=X@b;return float(np.dot(v,np.logaddexp(0,h)-y*h))
    def jac(b):return X.T@(v*(expit(X@b)-y))
    out=minimize(obj,[0.,1.],jac=jac,method='BFGS',options={'gtol':1e-9,'maxiter':1000})
    if not np.isfinite(out.x).all() or np.linalg.norm(jac(out.x),ord=np.inf)>1e-7 or np.max(np.abs(out.x))>50:return float(intercept),None,None,'SLOPE_NOT_ESTIMABLE_NUMERICAL_OR_SEPARATION'
    return float(intercept),float(out.x[0]),float(out.x[1]),'DESCRIPTIVE'

def metrics(y,p,w,s35):
    import numpy as np
    from sklearn.metrics import roc_auc_score
    y=np.asarray(y,float);p=D.prob(p,len(y));w=np.asarray(w,float)
    need(y.shape==w.shape and len(y)>1 and set(y)=={0.,1.} and np.isfinite(w).all() and (w>0).all(),'invalid evaluation Y/weights')
    total=w.sum();obs=np.dot(w,y)/total;meanp=np.dot(w,p)/total;pred=p>=.5
    tp=np.dot(w,pred&(y==1));tn=np.dot(w,(~pred)&(y==0));fp=np.dot(w,pred&(y==0));fn=np.dot(w,(~pred)&(y==1))
    divide=lambda a,b:float(a/b) if b>0 else None
    ci,intercept,slope,status=calibration(y,p,w)
    met={'n_F4':len(y),'weighted_prevalence':float(obs),'brier':float(np.dot(w,(y-p)**2)/total),'auroc':float(roc_auc_score(y,p,sample_weight=w)),'mean_prediction':float(meanp),'observed_expected_ratio':divide(obs,meanp),'calibration_in_large_intercept':ci,'joint_calibration_intercept':intercept,'calibration_slope':slope,'calibration_status':status,'accuracy_at_0_5':divide(tp+tn,total),'sensitivity_at_0_5':divide(tp,tp+fn),'specificity_at_0_5':divide(tn,tn+fp),'ppv_at_0_5':divide(tp,tp+fp),'npv_at_0_5':divide(tn,tn+fn)}
    top=[];dca=[]
    for q in CAPS:
        a=s35.weighted_capacity(p,w,q);picked=float(np.dot(w,a));positive=float(np.dot(w*a,y));need(abs(picked/total-q)<1e-10,'weighted capacity mismatch')
        top.append({'capacity':q,'effective_weighted_capacity':picked/total,'capture':divide(positive,np.dot(w,y)),'ppv':divide(positive,picked),'nns':divide(picked,positive)})
    t20=next(a for a in top if a['capacity']==.2);met.update(capture_at_20=t20['capture'],ppv_at_20=t20['ppv'],nns_at_20=t20['nns'])
    for t in THRESHOLDS:
        chosen=p>=t;nb=(np.dot(w,chosen&(y==1))-np.dot(w,chosen&(y==0))*t/(1-t))/total
        dca.append({'threshold':t,'net_benefit':float(nb),'treat_all':float(obs-(1-obs)*t/(1-t)),'treat_none':0.})
    return met,top,dca

def outcome_frame(root,pl,target):
    import pandas as pd,numpy as np
    s35=D.mod(root,'s35');ps={k:v['path'] for k,v in pl['target_sources'][target].items()};ps['country']=TARGETS[target][0]
    # This original signed function also checks membership and weights against
    # the full survey design, and M0/M1/M2 provenance where available.
    local=s35.target_data(root,target,ps);local=keys(local,target,s35)
    cols=D.KEYS+[D.Y,'w_eval','survey_stratum_key','survey_psu_key']
    local=local[cols].sort_values(D.KEYS,kind='mergesort').reset_index(drop=True)
    need(len(local)==TARGETS[target][1],target+' F4 count changed')
    need(set(local[D.Y])=={0,1} and np.isfinite(local.w_eval.to_numpy(float)).all() and local.w_eval.gt(0).all(),target+' bad labels/weights')
    return local

def calculate(root,p,pl,write):
    import pandas as pd
    s35=D.mod(root,'s35');rows=[];tops=[];dcas=[]
    for t,(c,n,_) in TARGETS.items():
        local=outcome_frame(root,pl,t);combined=local.copy()
        for m in D.METHODS:
            for i in D.SETS:
                task=f'{c}_{m}_{i}';f=score_path(p,t,task);v=pd.read_parquet(f)
                need(v[D.KEYS].astype(str).equals(local[D.KEYS].astype(str)),'score/label key mismatch '+t+' '+task)
                pr=D.prob(v.probability,n);combined[f'p_{m}_{i}']=pr
                met,top,dca=metrics(local[D.Y].to_numpy(),pr,local.w_eval.to_numpy(),s35)
                ids={'target':t,'source_country':c,'algorithm':m,'information_set':i,'task':task,'grade':GRADE}
                rows.append({**ids,**met});tops.extend({**ids,**r} for r in top);dcas.extend({**ids,**r} for r in dca)
        dest=p['private']/'F4_Paired'/f'{t}.parquet'
        if write:private_write(combined,dest)
        else:
            old=pd.read_parquet(dest);pd.testing.assert_frame_equal(old,combined,check_exact=True,check_dtype=False)
    need(len(rows)==60 and len(tops)==240 and len(dcas)==60*len(THRESHOLDS),'incomplete metrics matrix')
    return {'Local_Five_Level_Performance.csv':pd.DataFrame(rows),'TopK_Capture.csv':pd.DataFrame(tops),'DCA_Data.csv':pd.DataFrame(dcas)}

def csv_bytes(df):return df.to_csv(index=False,float_format='%.15g',lineterminator='\n').encode('utf-8')
def write_csv(p,df):
    with p.open('xb') as f:f.write(csv_bytes(df))

def run(root,rid):
    p,pl=checked(root,rid);need(not p['manifest'].exists(),'already evaluated');p['private'].mkdir(parents=True,exist_ok=True,mode=0o700);p['private'].chmod(0o700)
    score_seal=p['qc']/'Label_Free_Score_Seal.json'
    if not score_seal.exists():
        for task in D.TASKS:
            dests=[f for (t,ta),f in expected_scores(p).items() if ta==task]
            if all(f.exists() for f in dests):
                # No silent trust of partial/previous worker results: replay them.
                launch(root,rid,task,True);continue
            need(not any(f.exists() for f in dests),'partial task scoring; preserve and inspect '+task)
            launch(root,rid,task)
        D.putj(score_seal,{'plan_sha256':D.sha(p['plan']),'status':'ALL_60_SCORES_BEFORE_OUTCOME_COLUMNS','score_sha256':seal_scores(root,p,pl)})
    seal=D.readj(score_seal);need(seal['plan_sha256']==D.sha(p['plan']) and seal['score_sha256']==seal_scores(root,p,pl),'label-free scores changed')
    print('[LABEL_FREE_SCORES_SEALED] Now opening target Y for descriptive evaluation.',flush=True)
    # Outcome calculation is separate from all fit/scoring workers. Existing
    # partial outputs are never overwritten after an interrupted evaluation.
    need(not (p['private']/'F4_Paired').exists(),'partial paired result exists; preserve and inspect')
    tables=calculate(root,p,pl,True)
    for name,df in tables.items():write_csv(p['result']/name,df)
    full={t:pl['target_sources'][t]['full'] for t in TARGETS}
    D.putj(p['result']/'Stage38G_Full_Design_Source_Contract.json',{'grade':GRADE,'full_design_sources':full,'join_keys':D.KEYS,'f4_private_files':{t:D.relative(root,p['private']/'F4_Paired'/f'{t}.parquet') for t in TARGETS},'period_normalization':'Stage35 canonical_period then Stage38B R4 trailing .0 ID normalization','warning':'Use original full frame for survey-domain variance; F4-only data not full design. Private data must never be exported.'})
    aggregate={D.relative(root,p['result']/n):D.sha(p['result']/n) for n in [*tables,'Stage38G_Full_Design_Source_Contract.json']}
    private=D.model_files(root,p['private']);D.putj(p['manifest'],{'run_id':rid,'grade':GRADE,'status':'COMPLETE_AWAIT_REPLAY_AUDIT','d_freeze_sha256':pl['d_freeze_sha256'],'plan_sha256':D.sha(p['plan']),'approval_sha256':D.sha(p['approval']),'score_seal_sha256':D.sha(score_seal),'aggregate_sha256':aggregate,'private_sha256':private,'cells':60,'no_confirmatory_claim':True})
    print('[STAGE38E_COMPLETE]',rid,'60 performance cells, 240 capacity cells,',60*len(THRESHOLDS),'DCA rows')

def verified_manifest(root,rid):
    p,pl=checked(root,rid);m=D.readj(p['manifest']);need(m['run_id']==rid and m['plan_sha256']==D.sha(p['plan']) and m['approval_sha256']==D.sha(p['approval']) and m['d_freeze_sha256']==pl['d_freeze_sha256'] and m['cells']==60,'evaluation result chain mismatch')
    need(m['score_seal_sha256']==D.sha(p['qc']/'Label_Free_Score_Seal.json'),'score seal changed')
    for k,v in m['aggregate_sha256'].items():D.pinned(root,(k,v))
    need(D.model_files(root,p['private'])==m['private_sha256'],'private score/pair bytes changed')
    return p,pl,m

def audit(root,rid):
    p,pl,m=verified_manifest(root,rid);need(not p['audit'].exists(),'audit already sealed')
    for task in D.TASKS:launch(root,rid,task,True)
    tables=calculate(root,p,pl,False)
    for name,df in tables.items():need((p['result']/name).read_bytes()==csv_bytes(df),'aggregate replay mismatch '+name)
    D.putj(p['audit'],{'status':'PASS_FRESH_PROCESS_SCORE_AND_SAME_CODE_METRIC_REPLAY','run_id':rid,'result_manifest_sha256':D.sha(p['manifest']),'score_cells':60,'metric_cells':60,'grade':GRADE,'not_independent_survey_inference':True});print('[AUDIT_PASS]',rid)

def freeze(root,rid):
    p,pl,m=verified_manifest(root,rid);a=D.readj(p['audit']);need(a['status']=='PASS_FRESH_PROCESS_SCORE_AND_SAME_CODE_METRIC_REPLAY' and a['result_manifest_sha256']==D.sha(p['manifest']),'result replay gate closed');print('\n'.join(LIMITS))
    if input('Freeze the 60 post-hoc evaluation cells? Type yes: ').strip()!='yes':return
    D.putj(p['freeze'],{'status':'STAGE38E_SCIENTIFIC_FREEZE_WITH_LIMITS','decision':'yes','run_id':rid,'result_manifest_sha256':D.sha(p['manifest']),'audit_sha256':D.sha(p['audit']),'grade':GRADE,'time_utc':D.utc()});print('[FROZEN]',rid)

def verify(root,rid):
    p,pl,m=verified_manifest(root,rid);f=D.readj(p['freeze']);a=D.readj(p['audit']);need(f['decision']=='yes' and f['status']=='STAGE38E_SCIENTIFIC_FREEZE_WITH_LIMITS' and f['result_manifest_sha256']==D.sha(p['manifest']) and f['audit_sha256']==D.sha(p['audit']) and a['score_cells']==60 and a['metric_cells']==60,'scientific freeze invalid');print('[VERIFIED_STAGE38E_FREEZE]',rid)

def selftest():
    import pandas as pd,numpy as np
    from types import SimpleNamespace
    # Synthetic tests, including ties; no project data read.
    def cap(p,w,q):
        order=np.argsort(-p,kind='stable');a=np.zeros(len(p));budget=q*w.sum();i=0
        while i<len(p) and budget>1e-12:
            j=i+1
            while j<len(p) and p[order[j]]==p[order[i]]:j+=1
            g=order[i:j];size=w[g].sum();a[g]=min(1,budget/size);budget-=min(budget,size);i=j
        return a
    y=np.array([0,1,0,1,1,0.]);p=np.array([.1,.8,.8,.8,.5,.2]);w=np.array([1.,2.,1.,1.,3.,2.]);met,top,dc=metrics(y,p,w,SimpleNamespace(weighted_capacity=cap))
    assert abs(met['brier']-np.average((y-p)**2,weights=w))<1e-12
    assert len(top)==4 and len(dc)==16 and abs(top[1]['effective_weighted_capacity']-.2)<1e-12
    assert list(normalize_ids(pd.Series([' 100.0 ','K01','001'])))==['100','K01','001']
    assert sum(1 for t,(c,n,f) in TARGETS.items() for task in D.TASKS if task.startswith(c+'_'))==60
    print('Stage38E synthetic metric, ID and matrix selftest PASS (not a real-data execution)')

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',type=Path,default=Path.cwd());ap.add_argument('--mode',choices=['inspect','prepare','approve','run','score-worker','replay-worker','audit','freeze','verify','selftest'],default='inspect');ap.add_argument('--d-run-id');ap.add_argument('--run-id');ap.add_argument('--task');a=ap.parse_args();root=a.root.resolve()
    if a.mode=='selftest':selftest();return
    if a.mode in ('inspect','prepare'):
        need(a.d_run_id,'--d-run-id required (frozen Stage38D)')
        if a.mode=='prepare':prepare(root,a.d_run_id)
        else:snapshot(root,a.d_run_id);print('[METADATA_ONLY_PASS] 4 signed target cohorts; 60 evaluation cells')
        return
    need(a.run_id,'--run-id required')
    if a.mode in ('score-worker','replay-worker'):
        need(a.task in D.TASKS,'--task required');score_worker(root,a.run_id,a.task,a.mode=='replay-worker');return
    {'approve':approve,'run':run,'audit':audit,'freeze':freeze,'verify':verify}[a.mode](root,a.run_id)
if __name__=='__main__':main()
