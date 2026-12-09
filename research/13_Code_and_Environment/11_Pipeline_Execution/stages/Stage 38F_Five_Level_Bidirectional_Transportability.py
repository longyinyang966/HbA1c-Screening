#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage38F: five-level bidirectional cross-national direct transfer (post-hoc M0).
Uses the frozen Stage38D models, signed Stage38E target contracts and the
opposite source country. No recalibration, training or target tuning.
Prepare -> approve -> run -> audit -> freeze -> verify. Stage38G handles inference.
"""
from __future__ import annotations
import argparse, importlib.util, os, re, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

D_NAME='Stage 38D_Five_Level_Fixed_Algorithm_Development_and_Freeze.py'
D_PATH=Path(__file__).resolve().with_name(D_NAME)
E_PATH=Path(__file__).resolve().with_name('Stage 38E_Five_Level_Domestic_Temporal_Evaluation.py')
def load_e():
    sp=importlib.util.spec_from_file_location('hb38e_companion',E_PATH)
    if not sp or not sp.loader:raise RuntimeError('Missing companion Stage38E script')
    m=importlib.util.module_from_spec(sp);sys.modules[sp.name]=m;sp.loader.exec_module(m);return m
E=load_e();D=E.D
QC=Path('14_Quality_Control_and_Audit/Stage38F')
RESULT=Path('07_Statistical_Results/Stage38F')
TARGETS={'KR2024':('KR',4369,None),'US2015_2016':('US',3993,'Analysis_NHANES_2015_2016.parquet'),'US2017_Mar2020':('US',5887,'Analysis_NHANES_2017_March2020.parquet'),'US2021_2023':('US',4572,None)}
CAPS=(.10,.20,.30,.40)
THRESHOLDS=tuple(round(i/100,2) for i in range(5,81,5))
GRADE='POST_HOC_EXPLORATORY_CROSS_NATIONAL_M0_DESCRIPTIVE_NO_CI_P'
LIMITS=[
 'All four common F4 cohorts, 60 opposite-country direct transfer M0 cells (4 targets x 3 methods x 5 information sets). Stage38E must be scientifically frozen and verified.',
 'No retraining, re-selection, recalibration, target-driven threshold tuning or imputation from target data. Use only source-fitted preprocessing and model assets. Measurement harmonisation is not proof of cross-country equivalence.',
 'Comparisons are between fixed algorithm procedures, not the original independent-selection confirmatory strategies. Earlier US target cycles are retrospective geographic/period transport evaluations, not prospective temporal validation.',
 'AutoGluon optional backend availability and realised ensemble composition remain potential limitations; model reload checks do not establish identical backend composition.',
 'Survey-weighted descriptive point estimates only; Stage38G must use the signed FULL design frame for design-based variance and paired inference.',
 'M24 unweighted training; M29 weight API forwarded but internal use unverified; M03 weighted development fitting.',
 'Exact weighted Top-K with symmetric fractional cutoff ties; not a unique-person scheduling rule.',
 'Calibration intercept/slope are descriptive weighted logistic fits, not model updates. DCA thresholds are fixed; accuracy at 0.5.',
 'Private participant-level F4 prediction files stay on local machine, never include them in manuscript/export archives.',
 'All analysis is post-hoc; no change to Stage25/Stage39 historical conclusions or frozen sources.'
]
def need(ok,msg):
    if not ok:raise RuntimeError('STAGE38F_STOP: '+str(msg))
def paths(root,rid):
    need(re.fullmatch(r'Stage38F_\d{8}T\d{6}_\d{6}Z',rid or '') is not None,'invalid run ID')
    q=root/QC/rid;r=root/RESULT/rid
    return {'qc':q,'result':r,'plan':q/'Evaluation_Contract.json','approval':q/'Target_Outcome_Access_APPROVED.json','private':r/'Private_Predictions','manifest':r/'Result_Manifest.json','audit':q/'Independent_Replay_Audit.json','freeze':q/'Scientific_Freeze_APPROVED.json'}
normalize_ids=E.normalize_ids

keys=E.keys

def source_country(target_country):
    need(target_country in ('KR','US'),'invalid target country')
    return 'US' if target_country=='KR' else 'KR'

def snapshot(root,erid):
    E.verify(root,erid)
    ep=E.paths(root,erid);epl=D.readj(ep['plan'])
    need(epl['run_id']==erid and set(epl['target_sources'])==set(TARGETS),'Stage38E target contract mismatch')
    need(epl['code_sha256']==D.sha(E_PATH),'Stage38E code drift')
    need(epl['d_code_sha256']==D.sha(D_PATH),'Stage38D code drift')
    need(epl['capacities']==list(CAPS) and epl['thresholds']==list(THRESHOLDS),'metric contract drift')
    for t,(c,n,_) in TARGETS.items():
        need(E.TARGETS[t]==TARGETS[t],'target metadata drift '+t)
    return {**{k:epl[k] for k in ('d_run_id','d_freeze_sha256','d_manifest_sha256','d_code_sha256','target_sources','feature_sources','backend_sources','environment')},'e_run_id':erid,'e_code_sha256':D.sha(E_PATH),'e_freeze_sha256':D.sha(ep['freeze']),'e_manifest_sha256':D.sha(ep['manifest']),'e_plan_sha256':D.sha(ep['plan']),'code_sha256':D.sha(__file__),'policy':LIMITS,'grade':GRADE,'capacities':list(CAPS),'thresholds':list(THRESHOLDS),'routing':{t:source_country(c) for t,(c,_,_) in TARGETS.items()}}

def prepare(root,erid):
    snap=snapshot(root,erid);rid='Stage38F_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ');p=paths(root,rid)
    D.putj(p['plan'],{'stage':'Stage38F','run_id':rid,'created_utc':D.utc(),**snap});print('[PREPARED_METADATA_ONLY]',rid);print('Contract SHA256:',D.sha(p['plan']));print('Next: --mode approve --run-id',rid)

def checked(root,rid,approved=True):
    p=paths(root,rid);pl=D.readj(p['plan']);need(pl['stage']=='Stage38F' and pl['run_id']==rid,'evaluation plan identity mismatch');snap=snapshot(root,pl['e_run_id']);need(all(pl.get(k)==v for k,v in snap.items()),'frozen evaluation sources/plan/environment drift')
    if approved:
        a=D.readj(p['approval']);need(a.get('local_researcher_declaration') is True and a.get('decision')=='yes' and a.get('run_id')==rid and a.get('e_freeze_sha256')==pl['e_freeze_sha256'] and a.get('plan_sha256')==D.sha(p['plan']) and a.get('d_freeze_sha256')==pl['d_freeze_sha256'],'target access authorization invalid')
    return p,pl

def approve(root,rid):
    p,pl=checked(root,rid,False);need(not p['approval'].exists(),'approval already exists; use inspect/verify via original run ID');print('\n'.join(LIMITS));print('Plan SHA256:',D.sha(p['plan']))
    if input('Approve post-hoc opposite-country M0 evaluation? Type yes: ').strip()!='yes':return
    D.putj(p['approval'],{'decision':'yes','run_id':rid,'plan_sha256':D.sha(p['plan']),'d_freeze_sha256':pl['d_freeze_sha256'],'e_freeze_sha256':pl['e_freeze_sha256'],'time_utc':D.utc(),'local_researcher_declaration':True})

features=E.features

private_write=E.private_write

def score_worker(root,rid,task,replay=False):
    import pandas as pd
    # Parent run/audit revalidates the complete signed matrix. Each isolated
    # scoring worker revalidates its own immutable model and all files it reads,
    # rather than repeatedly rehashing 29 unrelated large model bundles.
    p=paths(root,rid);pl=D.readj(p['plan']);ap=D.readj(p['approval'])
    need(pl['run_id']==rid and pl['code_sha256']==D.sha(__file__) and pl['d_code_sha256']==D.sha(D_PATH) and pl['e_code_sha256']==D.sha(E_PATH) and ap['local_researcher_declaration'] is True and ap['run_id']==rid and ap['e_freeze_sha256']==pl['e_freeze_sha256'] and ap['decision']=='yes' and ap['plan_sha256']==D.sha(p['plan']) and ap['d_freeze_sha256']==pl['d_freeze_sha256'],'worker authorization invalid')
    ep=E.paths(root,pl['e_run_id']);need(D.sha(ep['freeze'])==pl['e_freeze_sha256'] and D.sha(ep['manifest'])==pl['e_manifest_sha256'] and D.sha(ep['plan'])==pl['e_plan_sha256'],'E freeze changed')
    dp=D.paths(root,pl['d_run_id']);need(D.sha(dp['freeze'])==pl['d_freeze_sha256'] and D.sha(dp['manifest'])==pl['d_manifest_sha256'],'D freeze changed')
    dm=D.readj(dp['manifest']);e=next(x for x in dm['entries'] if x['task']==task);D.verify_entry(root,e);c,m,i=task.split('_')
    for t,(country,n,_) in TARGETS.items():
        if c!=source_country(country):continue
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
def expected_scores(p):return {(t,task):score_path(p,t,task) for t,(c,_,_) in TARGETS.items() for task in D.TASKS if task.startswith(source_country(c)+'_')}

def seal_scores(root,p,pl):
    expected=expected_scores(p);need(len(expected)==60 and all(f.is_file() for f in expected.values()),'not all 60 label-free scores exist')
    return {D.relative(root,f):D.sha(f) for f in expected.values()}

calibration=E.calibration

metrics=E.metrics

outcome_frame=E.outcome_frame

def calculate(root,p,pl,write):
    import pandas as pd
    s35=D.mod(root,'s35');rows=[];tops=[];dcas=[]
    for t,(country,n,_) in TARGETS.items():
        c=source_country(country)
        local=outcome_frame(root,pl,t);combined=local.copy()
        for m in D.METHODS:
            for i in D.SETS:
                task=f'{c}_{m}_{i}';f=score_path(p,t,task);v=pd.read_parquet(f)
                need(v[D.KEYS].astype(str).equals(local[D.KEYS].astype(str)),'score/label key mismatch '+t+' '+task)
                pr=D.prob(v.probability,n);combined[f'p_{m}_{i}']=pr
                met,top,dca=metrics(local[D.Y].to_numpy(),pr,local.w_eval.to_numpy(),s35)
                ids={'target':t,'target_country':country,'source_country':c,'algorithm':m,'information_set':i,'task':task,'grade':GRADE}
                rows.append({**ids,**met});tops.extend({**ids,**r} for r in top);dcas.extend({**ids,**r} for r in dca)
        dest=p['private']/'F4_Paired'/f'{t}.parquet'
        if write:private_write(combined,dest)
        else:
            old=pd.read_parquet(dest);pd.testing.assert_frame_equal(old,combined,check_exact=True,check_dtype=False)
    need(len(rows)==60 and len(tops)==240 and len(dcas)==60*len(THRESHOLDS),'incomplete metrics matrix')
    return {'Cross_National_Five_Level_Performance.csv':pd.DataFrame(rows),'TopK_Capture.csv':pd.DataFrame(tops),'DCA_Data.csv':pd.DataFrame(dcas)}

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
    private=D.model_files(root,p['private']);D.putj(p['manifest'],{'run_id':rid,'grade':GRADE,'status':'COMPLETE_AWAIT_REPLAY_AUDIT','d_freeze_sha256':pl['d_freeze_sha256'],'e_freeze_sha256':pl['e_freeze_sha256'],'plan_sha256':D.sha(p['plan']),'approval_sha256':D.sha(p['approval']),'score_seal_sha256':D.sha(score_seal),'aggregate_sha256':aggregate,'private_sha256':private,'cells':60,'no_confirmatory_claim':True})
    print('[STAGE38F_COMPLETE]',rid,'60 performance cells, 240 capacity cells,',60*len(THRESHOLDS),'DCA rows')

def verified_manifest(root,rid):
    p,pl=checked(root,rid);m=D.readj(p['manifest']);need(m['run_id']==rid and m['plan_sha256']==D.sha(p['plan']) and m['approval_sha256']==D.sha(p['approval']) and m['d_freeze_sha256']==pl['d_freeze_sha256'] and m['e_freeze_sha256']==pl['e_freeze_sha256'] and m['cells']==60,'evaluation result chain mismatch')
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
    if input('Freeze the 60 post-hoc cross-national M0 evaluation cells? Type yes: ').strip()!='yes':return
    D.putj(p['freeze'],{'status':'STAGE38F_SCIENTIFIC_FREEZE_WITH_LIMITS','decision':'yes','run_id':rid,'result_manifest_sha256':D.sha(p['manifest']),'audit_sha256':D.sha(p['audit']),'grade':GRADE,'time_utc':D.utc()});print('[FROZEN]',rid)

def verify(root,rid):
    p,pl,m=verified_manifest(root,rid);f=D.readj(p['freeze']);a=D.readj(p['audit']);need(f['run_id']==rid and a['run_id']==rid and a['status']=='PASS_FRESH_PROCESS_SCORE_AND_SAME_CODE_METRIC_REPLAY' and a['result_manifest_sha256']==D.sha(p['manifest']) and f['decision']=='yes' and f['status']=='STAGE38F_SCIENTIFIC_FREEZE_WITH_LIMITS' and f['result_manifest_sha256']==D.sha(p['manifest']) and f['audit_sha256']==D.sha(p['audit']) and a['score_cells']==60 and a['metric_cells']==60,'scientific freeze invalid');print('[VERIFIED_STAGE38F_FREEZE]',rid)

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
    assert sum(1 for t,(c,n,f) in TARGETS.items() for task in D.TASKS if task.startswith(source_country(c)+'_'))==60
    assert source_country('KR')=='US' and source_country('US')=='KR'
    cells=expected_scores({'private':Path('synthetic')});assert len(cells)==60
    assert all(task.startswith(source_country(TARGETS[t][0])+'_') for t,task in cells)
    assert sum(t=='KR2024' for t,task in cells)==15
    assert sum(t!='KR2024' for t,task in cells)==45
    print('Stage38F synthetic metric, ID and opposite-country routing selftest PASS (not a real-data execution)')

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',type=Path,default=Path.cwd());ap.add_argument('--mode',choices=['inspect','prepare','approve','run','score-worker','replay-worker','audit','freeze','verify','selftest'],default='inspect');ap.add_argument('--e-run-id');ap.add_argument('--run-id');ap.add_argument('--task');a=ap.parse_args();root=a.root.resolve()
    if a.mode=='selftest':selftest();return
    if a.mode in ('inspect','prepare'):
        need(a.e_run_id,'--e-run-id required (frozen Stage38E)')
        if a.mode=='prepare':prepare(root,a.e_run_id)
        else:snapshot(root,a.e_run_id);print('[METADATA_ONLY_PASS] 4 signed target cohorts; 60 opposite-country M0 evaluation cells')
        return
    need(a.run_id,'--run-id required')
    if a.mode in ('score-worker','replay-worker'):
        need(a.task in D.TASKS,'--task required');score_worker(root,a.run_id,a.task,a.mode=='replay-worker');return
    {'approve':approve,'run':run,'audit':audit,'freeze':freeze,'verify':verify}[a.mode](root,a.run_id)
if __name__=='__main__':main()
