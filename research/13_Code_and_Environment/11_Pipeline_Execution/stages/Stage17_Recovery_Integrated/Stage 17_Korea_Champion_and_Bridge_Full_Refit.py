#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage17 | frozen Korean champions + algorithm-bridge full-development refits.

One integrated stage program: selftest, prepare, approve, run, audit,
export-review, scientific-freeze. Append-only outputs. No KR2024 reads.
Uses unchanged, hash-verified Stage13/14/15 model_fit+model_predict implementations
and frozen Stage12 transforms; no unapproved model or calibration replacement.
"""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, os, platform, shutil, sys, zipfile
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd

ROOT_CODE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
BASE = Path('05_Modeling_and_Validation/01_Korea_Experiments')
QC = Path('14_Quality_Control_and_Audit/Stage17')
CONTRACT = QC/'Contracts/Stage17_Method_Contract_DRAFT.json'
S10='Stage10_20261116T083038_296643Z'
S12='Stage12_20261116T103638_549956Z'
S16='Stage16_20261117T083025745168Z'
S16_RUN_SHA='6dd3b704d98dfcc513160382cff0508ba5fa192ba74eb0223060157ef89a8f4a'
S16_FREEZE_NAME='Stage16_Scientific_Freeze_APPROVED_20261117T100847129550Z.json'
S16_FREEZE_SHA='1db366124e618c4643a0565ae53d1fe2804c9f79c3854090c7a2fb6fff712208'
S16_AUDIT_SHA='e0714fd8fb6c56bf9c463302efc4a20618b71e84eb6e242b1f7a4fa087881ae4'
S16_AUDITOR_SHA='5651385b0f0de278ecd18f7d9cee6d10ea4b9652482521369efd6d9b58993624'
S16_CODE_SHA='96bb24c9c5cf99f6dfa4782afae06cf2c7aaedd90318ec06afe46134e92f5eda'
S12_NAME='Stage 12_Korea_Foldwise_Preprocessing_and_30_Algorithm_Registry.py'
S16_NAME='Stage 16_Korea_Three_Strategies_Selection_and_PSU_Stability.py'
CODE_MAP={
 'I5': ('Stage 13_Korea_I5_30_Algorithm_Development.py','cab9cd8a46f1a081e8b795fdea670b1b30abd1636afdc2987802a2b3f15489a2'),
 'I7': ('Stage 14_Korea_I7_30_Algorithm_Development.py','65924ff1fb8a8b865ecf44dee875eeaf4195afa1b5f95563531fa596a3c7ef3c'),
 'I10':('Stage 15_Korea_I10_30_Algorithm_Development.py','66060191f5a686a92b14da88d9d75b56b8bd1e67c3edd49c4905f243c5c23bdc')}
# Algorithm-bridge grid is an explicit STAGE17 PROPOSAL made AFTER Stage16
# champion selection, not retrospectively represented as a pre-Stage13 plan.
TASKS=(
 ('S5_KR','I5','M29','CHAMPION'),
 ('S7_KR','I7','M24','CHAMPION'),
 ('S10_KR','I10','M29','CHAMPION'),
 ('BR_M24_I5','I5','M24','BRIDGE'),
 ('BR_M29_I7','I7','M29','BRIDGE'),
 ('BR_M24_I10','I10','M24','BRIDGE'))
PARAMS={'M29':{'time_limit':120},'M24':{'n_epochs':64}}
CONFIRM_METHOD='I_APPROVE_STAGE17_SIX_REFITS_WITH_BRIDGES_AND_REPORTED_WEIGHT_LIMITATIONS'
CONFIRM_FREEZE='I_APPROVE_STAGE17_SCIENTIFIC_FREEZE_WITH_REPORTED_LIMITATIONS'
N=8243
Y='Y_HbA1c_ge_5p7_candidate'


def need(b,m):
    if not b: raise RuntimeError('STAGE17_STOP: '+m)

def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''): h.update(block)
    return h.hexdigest()

def stamp(): return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')

def nowiso(): return datetime.now(timezone.utc).isoformat()

def readj(p): return json.loads(Path(p).read_text(encoding='utf-8'))

def writej(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,sort_keys=True,default=str)
        f.write('\n')

def rel(root,p):
    p=Path(p).resolve();need(p.is_relative_to(root),'Path escapes project root: '+str(p))
    return p.relative_to(root).as_posix()

def load_mod(path,tag):
    sp=importlib.util.spec_from_file_location(tag,str(path))
    need(sp is not None and sp.loader is not None,'Cannot load signed source '+str(path))
    m=importlib.util.module_from_spec(sp)
    sys.modules[tag]=m  # required for joblib to round-trip signed Stage12 transformers
    try: sp.loader.exec_module(m)
    except Exception:
        sys.modules.pop(tag,None)
        raise
    return m

def project_root(path):
    r=Path(path).resolve()
    need(r.is_dir() and (r/ROOT_CODE).is_dir() and (r/BASE).is_dir(),'Incorrect project root')
    return r

def contract_verify(root):
    p=root/CONTRACT;need(p.is_file(),'Stage17 contract absent: '+str(p))
    c=readj(p)
    expected=[dict(task_id=t,information_set=i,method_id=m,role=role,parameters=PARAMS[m]) for t,i,m,role in TASKS]
    need(c.get('stage')=='Stage17' and c.get('status')=='DRAFT_PENDING_RESEARCHER_APPROVAL', 'Wrong Stage17 contract version/status')
    need(c.get('refit_roster')==expected,'Six-task champion/bridge roster modified')
    need(c.get('holdout_KR2024')=='DO_NOT_READ' and c.get('probability_calibration')=='NONE_CARRY_FORWARD_STAGE13_15','Unsafe holdout/calibration contract')
    need(c.get('frozen_parent_stage16_sha256')==S16_FREEZE_SHA,'Contract parent Stage16 changed')
    return c,digest(p)

def signed_sources(root):
    out={}
    for info,(name,d) in CODE_MAP.items():
        p=root/ROOT_CODE/name
        need(p.is_file() and digest(p)==d,'Frozen modeling code altered: '+info)
        out[info]=p
    p12=root/ROOT_CODE/S12_NAME
    need(p12.is_file(),'Frozen Stage12 source missing')
    inte=root/ROOT_CODE/'Stage16_Integrated'/S16_NAME
    old=root/ROOT_CODE/S16_NAME
    need(inte.is_file() and digest(inte)==S16_AUDITOR_SHA,'Stage16 integrated source changed')
    need(old.is_file() and digest(old)==S16_CODE_SHA,'Stage16 original execution source changed')
    return {'stage12':p12,'stage16':inte,'original_stage16':old,'model':out}

def signed_stage16(root):
    p=root/'14_Quality_Control_and_Audit/Stage16/Approvals/Scientific_Freeze'/S16/S16_FREEZE_NAME
    need(p.is_file() and digest(p)==S16_FREEZE_SHA,'Stage16 scientific freeze changed/missing')
    f=readj(p)
    need(f.get('run_id')==S16 and f.get('status')=='STAGE16_SCIENTIFIC_FREEZE_APPROVED_WITH_DISCLOSED_LIMITATIONS' and f.get('KR2024_accessed') is False,'Stage16 scientific freeze rejected')
    exp={'I5':('M29','S5_KR'),'I7':('M24','S7_KR'),'I10':('M29','S10_KR')}
    for info,(mid,strategy) in exp.items():
        v=f['winners_frozen'][info]
        need(v['method_id']==mid and v['strategy']==strategy,'Stage16 champion mismatch '+info)
    man=root/BASE/S16/'Stage16_Run_Manifest.json'
    need(man.is_file() and digest(man)==S16_RUN_SHA,'Stage16 result manifest changed')
    au=root/'14_Quality_Control_and_Audit/Stage16/Independent_Audits'/S16
    matches=[x for x in au.glob('Audit_*/Stage16_Independent_Audit_Result.json') if digest(x)==S16_AUDIT_SHA]
    need(len(matches)==1,'Stage16 unique signed independent audit missing')
    return {'freeze':p,'manifest':man,'audit':matches[0],'freeze_json':f}

def verify_all(root,deep=True):
    c,contract_sha=contract_verify(root)
    paths=signed_sources(root)
    frozen=signed_stage16(root)
    s16=load_mod(paths['stage16'],'stage16_frozen_for_stage17')
    upstream=s16.upstream(root,deep=deep)
    need(upstream['source_development'].is_file(),'Signed Stage10 cohort missing')
    stage12=load_mod(paths['stage12'],'stage12_frozen_for_stage17')
    need(set(stage12.SETS)=={'I5','I7','I10'},'Stage12 clinical information sets changed')
    for info,p in paths['model'].items():
        mm=load_mod(p,'stage'+info+'_for_17')
        # Zero data-driven hyperparameter selection: these original grids contain one config each.
        hyper=readj(root/BASE/S12/'KR_Hyperparameter_Protocol.json')
        grids=mm.param_grids(hyper)
        for mid in ['M29','M24']:
            need(grids[mid]==[PARAMS[mid]],'Original frozen grid for '+mid+' differs '+info)
    return {'sources':paths,'stage16':frozen,'stage12':stage12,'stage16module':s16,
            'upstream':upstream,'contract_sha':contract_sha,'contract':c}

def get_data(root,v):
    # The only row-level data read here are the signed Korean 2022/23 development rows.
    basis=v['stage16module'].cohort(root,v['upstream'])
    s10_path=v['upstream']['source_development']
    features=v['stage12'].FEATURES[:10]
    frame=pd.read_parquet(s10_path,columns=['period','participant_id',*features])
    frame['period']=frame['period'].astype(str);frame['participant_id']=frame['participant_id'].astype(str)
    need(len(frame)==N and not frame.duplicated(['period','participant_id']).any(),'Stage10 feature rows changed')
    merged=basis.merge(frame,on=['period','participant_id'],how='left',indicator=True,validate='one_to_one')
    need(merged['_merge'].eq('both').all() and len(merged)==N,'Full development feature joins incomplete')
    need(all(x in merged.columns for x in features),'Signed Stage12 feature columns absent')
    need(set(merged['period'])=={'2022','2023'} and int(merged[Y].sum())==2058,'Wrong participants/labels')
    need(merged['development_weight'].gt(0).all() and merged['group_key'].nunique()>=300,'Invalid fit weight or PSU roster')
    return merged.drop(columns=['_merge'])

def preview(root):
    v=verify_all(root,deep=True)
    df=get_data(root,v)
    import importlib.metadata as md
    from collections import Counter
    details={}
    for package in ('autogluon.tabular','pytabkit','numpy','pandas','scikit-learn','joblib'):
        try:details[package]=md.version(package)
        except md.PackageNotFoundError:raise RuntimeError('STAGE17_STOP: required dependency not installed: '+package)
    # Stage15 source/meta evidence uses autogluon 1.6.3; disallow a different backend silently.
    need(details['autogluon.tabular']=='1.6.3','AutoGluon version differs from M29 audited 1.6.3')
    need(details['pytabkit'].strip()!='','pytabkit missing version')
    psu_count=df.groupby(['period','survey_stratum_key','survey_psu_key'],dropna=False).ngroups
    return {'stage':'Stage17','status':'PREEXECUTION_PASS_NO_MODELS_REFIT',
        'checked_utc':nowiso(),'project_source_sha256':digest(Path(__file__).resolve()),
        'contract_sha256':v['contract_sha'],'stage16_freeze_sha256':S16_FREEZE_SHA,
        'stage16_run_manifest_sha256':S16_RUN_SHA,'stage16_independent_audit_sha256':S16_AUDIT_SHA,
        'stage10_development_parquet_sha256':digest(v['upstream']['source_development']),
        'sample_n':len(df),'event_n':int(df[Y].sum()),'year_PSU_groups':psu_count,
        'tasks':[list(t) for t in TASKS], 'versions':details,
        'calibration':'NONE_CARRY_FORWARD_STAGE13_15',
        'M29_weight_qualification':'WEIGHT_API_FORWARDED_MIXED_BACKEND_SUPPORT_NN_IGNORE_3_FOLDS_HISTORY',
        'M24_weight_qualification':'EXPLICIT_UNWEIGHTED_FIT',
        'model_fit_internal_holdout':'EXPLICIT_20PCT_PSU_GROUP_DISJOINT_FOR_BACKEND_VALIDATION',
        'internal_training_sample_clarification':'Full 8243 participants enter fitting+tuning pool; estimator fit may reserve approximately 20% PSU groups as internal validation, as in frozen Stage13-15',
        'holdout_KR2024_accessed':False,'model_selection_performed':False,
        'bridges_are_stage17_post_selection_specified':True}

def prepare(root):
    p=preview(root)
    d=root/QC/'PreExecution'/('Stage17_PreExecution_'+stamp())
    d.mkdir(parents=True,exist_ok=False)
    result=d/'Stage17_PreExecution_Diagnostics.json';writej(result,p)
    print('STAGE17_PREEXECUTION_8243_AND_STAGE16_FROZEN_CHAIN_PASS')
    print('STAGE17_CHAMPIONS_3_BRIDGES_3_REGISTERED_NOT_TRAINED')
    print('PREFLIGHT_JSON:',result)

def valid_preflight(root,path):
    p=Path(path).resolve()
    need(p.is_file() and p.is_relative_to((root/QC/'PreExecution').resolve()),'Preflight not in Stage17 QC')
    a=readj(p)
    need(a.get('status')=='PREEXECUTION_PASS_NO_MODELS_REFIT' and a.get('sample_n')==N and a.get('holdout_KR2024_accessed') is False,'Preflight status invalid')
    need(a['project_source_sha256']==digest(Path(__file__).resolve()) and a['contract_sha256']==digest(root/CONTRACT),'Preflight code/contract has changed')
    return a,digest(p)

def approve(root,preflight,approver,confirm):
    need(confirm==CONFIRM_METHOD,'Exact methodology approval declaration required')
    need(approver.strip()!='','Approver declaration required')
    pre,pre_sha=valid_preflight(root,preflight)
    # Freshly verify source and full frozen upstream chain at the approval point.
    verify_all(root,deep=True)
    approval={'stage':'Stage17','status':'STAGE17_METHOD_APPROVED_FOR_SIX_FULL_DEVELOPMENT_REFITS',
        'approved_utc':nowiso(),'approver_declared':approver,
        'approval_type':'EXPLICIT_TERMINAL_DECLARATION_NOT_CRYPTOGRAPHIC_SIGNATURE',
        'preflight_sha256':pre_sha,'code_sha256':pre['project_source_sha256'],
        'contract_sha256':pre['contract_sha256'],
        'stage16_freeze_sha256':S16_FREEZE_SHA,'training_weights_caveats_acknowledged':True,
        'bridge_roster_explicitly_approved_after_stage16':True,'KR2024_accessed':False}
    d=root/QC/'Approvals/Method';d.mkdir(parents=True,exist_ok=True)
    out=d/('Stage17_Method_Approval_'+stamp()+'.json');writej(out,approval)
    print('STAGE17_METHOD_APPROVAL_RECORDED_NOT_MODEL_TRAINING')
    print('APPROVAL_JSON:',out)

def valid_approval(root,path,pre_sha):
    p=Path(path).resolve()
    need(p.is_file() and p.is_relative_to((root/QC/'Approvals/Method').resolve()),'Approval not Stage17 QC method directory')
    a=readj(p)
    need(a.get('status')=='STAGE17_METHOD_APPROVED_FOR_SIX_FULL_DEVELOPMENT_REFITS' and a.get('preflight_sha256')==pre_sha,'Stage17 approval/preflight mismatch')
    need(a['code_sha256']==digest(Path(__file__).resolve()) and a['contract_sha256']==digest(root/CONTRACT) and a['stage16_freeze_sha256']==S16_FREEZE_SHA,'Stage17 approval provenance changed')
    return a,digest(p)

def artifacts(root,folder):
    out={}
    for p in sorted(Path(folder).rglob('*')):
        if p.is_file() and p.name!='Freeze_Manifest.json':out[rel(root,p)]=digest(p)
    return out

def prediction_fingerprint(proba):
    p=np.asarray(proba,dtype=np.float64)
    need(len(p)==N and np.isfinite(p).all() and np.all((p>=0)&(p<=1)),'Invalid saved development-only probabilities')
    b=np.ascontiguousarray(np.round(p,8),dtype='<f8').tobytes()
    return {'probability_rounded_8dp_sha256':hashlib.sha256(b).hexdigest(),
        'probability_min':float(p.min()),'probability_max':float(p.max()),
        'probability_mean':float(p.mean()),'row_count':len(p)}

def persist_fit(workspace,state,mid):
    import joblib
    workspace=Path(workspace)
    bundle={'algorithm':mid,'kind':'autogluon' if mid=='M29' else 'pytabkit',
        'prediction_contract':'RAW_PROBABILITY_NO_EXTRA_STAGE17_CALIBRATION'}
    prep=workspace/'fitted_preprocessor.joblib'
    joblib.dump(state['prep'],prep)
    if mid=='M29':
        folder=workspace/'autogluon'
        need(folder.is_dir(),'AutoGluon model directory missing after fit')
        bundle['predictor_path']='autogluon'
        # AutoGluon manages its own on-disk fitted model; do not joblib it.
    else:
        path=workspace/'fitted_estimator.joblib'
        joblib.dump(state['model'],path)
        bundle['estimator_path']='fitted_estimator.joblib'
    writej(workspace/'Model_Descriptor.json',bundle)

def loaded_predict(workspace,mid,data,mod,stage12,info):
    import joblib
    workspace=Path(workspace);bundle=readj(workspace/'Model_Descriptor.json')
    need(bundle['algorithm']==mid and bundle['kind']==('autogluon' if mid=='M29' else 'pytabkit'),'Model bundle identity changed')
    prep=joblib.load(workspace/'fitted_preprocessor.joblib')
    X=prep.transform(data[stage12.SETS[info]])
    if mid=='M29':
        from autogluon.tabular import TabularPredictor
        model=TabularPredictor.load(str(workspace/bundle['predictor_path']))
        raw=model.predict_proba(X,as_multiclass=False)
    else:
        model=joblib.load(workspace/bundle['estimator_path'])
        raw=model.predict_proba(X)
    if isinstance(raw,pd.Series):raw=raw.to_numpy()
    return mod.validate_prob(raw,len(data))

def _one_fit(root,run,task,data,v,versions):
    tid,info,mid,role=task
    code=v['sources']['model'][info]
    mm=load_mod(code,'stage17_backend_'+info+'_'+tid)
    w=run/'Models'/tid
    need(not w.exists(),'Refuse to overwrite/retry incomplete model folder: '+str(w))
    w.mkdir(parents=True,exist_ok=False)
    options={'allow_unweighted':True,'allow_automl_exploratory':True,'allow_pytabkit_wrapper':True}
    print('STAGE17_FIT_START',tid,flush=True)
    state=mm.model_fit(v['stage12'],mid,PARAMS[mid],data,w,options)
    need(state['internal_validation_evidence'] is not None and state['internal_validation_evidence']['overlap_psu_count']==0,'Internal group validation PSU overlap')
    need(state['internal_split']=='GROUPED_PSU_EXPLICIT_TUNING_DATA' if mid=='M29' else state['internal_split']=='GROUPED_PSU_EXPLICIT_VAL_IDXS','Unexpected internal validation routing')
    need(bool(state['trained_weight_applied'])==(mid=='M29'),'Model fit weight policy changed')
    raw=mm.model_predict(state,mid,data,v['stage12'])
    persist_fit(w,state,mid)
    restored=loaded_predict(w,mid,data,mm,v['stage12'],info)
    need(np.max(np.abs(raw-restored))<=1e-8,'Reloaded model predictions differ from fitted model '+tid)
    sig=prediction_fingerprint(restored)
    evidence={'task_id':tid,'role':role,'information_set':info,'method_id':mid,
        'parameters':PARAMS[mid],'model_source_sha256':digest(code),
        'development_pool_n':len(data),'event_n':int(data[Y].sum()),
        'backend':state['backend'],'backend_versions':versions,
        'weight_policy':state['weight_policy'],
        'training_weight_argument_submitted':state['trained_weight_applied'],
        'backend_internal_weight_consumption_verified':state['backend_internal_weight_consumption_verified'],
        'internal_validation_evidence':state['internal_validation_evidence'],
        'internal_split':state['internal_split'],'calibration':'NONE_PREDICT_PROBA',
        'holdout_KR2024_accessed':False,
        'development_probability_sanity_ONLY_NOT_PERFORMANCE':sig,
        'model_directory':'Models/'+tid,
        'weight_interpretation':'M29_MIXED_SUPPORT_NEURALNETTORCH_IGNORES_TRAIN_WEIGHT' if mid=='M29' else 'M24_EXPLICIT_UNWEIGHTED',
        'external_evaluation_done':False}
    # Recorded only after complete model and successful reload test.
    writej(w/'Fit_Complete.json',evidence)
    print('STAGE17_FIT_RELOADED_AND_VALIDATED',tid,flush=True)
    return evidence

def run_models(root,preflight,approval):
    pf,ps=valid_preflight(root,preflight);_,aps=valid_approval(root,approval,ps)
    v=verify_all(root,deep=True)
    d=get_data(root,v)
    # Each scientific method approval may authorize ONE initial run only.
    # Interrupted/partial work must be inspected, never silently restarted.
    for prior in sorted((root/BASE).glob('Stage17_*/Stage17_Run_Context.json')):
        try: ctx0=readj(prior)
        except Exception: raise RuntimeError('STAGE17_STOP: unreadable previous Stage17 run context: '+str(prior))
        need(ctx0.get('approval_sha256')!=aps, 'This method approval already has a Stage17 run: '+str(prior.parent))
    r=root/BASE/('Stage17_'+stamp());r.mkdir(parents=True,exist_ok=False)
    ctx={'stage':'Stage17','run_id':r.name,'status':'EXECUTION_STARTED_NOT_FROZEN',
        'created_utc':nowiso(),'source_code_sha256':digest(Path(__file__).resolve()),
        'contract_sha256':v['contract_sha'],'preflight_sha256':ps,'approval_sha256':aps,
        'stage16_freeze_sha256':S16_FREEZE_SHA,'stage16_manifest_sha256':S16_RUN_SHA,
        'stage10_data_sha256':digest(v['upstream']['source_development']),
        'tasks':[list(x) for x in TASKS], 'KR2024_accessed':False}
    writej(r/'Stage17_Run_Context.json',ctx)
    print('RUN_DIRECTORY:',r,flush=True)
    try:
        completed=[]
        for t in TASKS: completed.append(_one_fit(root,r,t,d,v,pf['versions']))
        win={'stage':'Stage17','run_id':r.name,'development_n':N,
            'frozen_winners':{t:{'method_id':m,'information_set':i,'model_dir':'Models/'+t,'external_validation_status':'NOT_STARTED'} for t,i,m,role in TASKS if role=='CHAMPION'},
            'source_stage16_scientific_freeze_sha256':S16_FREEZE_SHA,
            'probability_calibration':'NONE_AS_PREDECLARED','KR2024_accessed':False}
        bridge={'stage':'Stage17','run_id':r.name,
            'meaning':'POST_STAGE16_SPECIFIED_FIXED_ALGORITHM_CROSS_INFORMATION_SET_BRIDGES',
            'bridges':{t:{'method_id':m,'information_set':i,'model_dir':'Models/'+t} for t,i,m,role in TASKS if role=='BRIDGE'},
            'algorithm_set':['M24','M29'],'information_sets':['I5','I7','I10'],
            'interpretation':'Descriptive fixed-algorithm comparisons; NOT causal attribution',
            'KR2024_accessed':False}
        writej(r/'KR_Frozen_S5_S7_S10.json',win)
        writej(r/'Bridge_Models.json',bridge)
        writej(r/'Stage17_Execution_Complete.json',{'status':'ALL_6_FITS_PERSISTED_RELOADED_NOT_AUDITED_NOT_FROZEN',
            'run_id':r.name,'complete_utc':nowiso(),'successful_tasks':[x['task_id'] for x in completed],
            'KR2024_accessed':False})
        writej(r/'Freeze_Manifest.json',{'stage':'Stage17','run_id':r.name,
            'status':'RESULT_BYTES_SEALED_AWAIT_INDEPENDENT_AUDIT_AND_SCIENTIFIC_FREEZE',
            'files_sha256':artifacts(root,r), 'created_utc':nowiso(),
            'source_code_sha256':ctx['source_code_sha256'],
            'approval_sha256':aps,'KR2024_accessed':False})
        print('STAGE17_SIX_REFITS_SEALED_PENDING_INDEPENDENT_AUDIT',flush=True)
    except Exception as e:
        print('STAGE17_INTERRUPTED_PRESERVE_RUN_DIRECTORY:',r,file=sys.stderr)
        print('STAGE17_DO_NOT_DELETE_OR_OVERWRITE_OR_AUTOMATICALLY_RETRAIN',file=sys.stderr)
        raise

def valid_run(root,r):
    p=Path(r).resolve()
    need(p.is_dir() and p.parent==(root/BASE).resolve() and p.name.startswith('Stage17_'),'Unsafe Stage17 run dir')
    mf=p/'Freeze_Manifest.json';need(mf.is_file(),'Stage17 missing sealed manifest (partial/interrupted run)')
    j=readj(mf)
    need(j['status']=='RESULT_BYTES_SEALED_AWAIT_INDEPENDENT_AUDIT_AND_SCIENTIFIC_FREEZE' and j['run_id']==p.name and j['KR2024_accessed'] is False,'Stage17 result manifest status invalid')
    need(set(j['files_sha256'])==set(artifacts(root,p)),'Stage17 sealed output inventory changed')
    for name,d in j['files_sha256'].items():need(digest(root/name)==d,'Stage17 sealed file edited: '+name)
    return p,j,digest(mf)

def audit(root,r):
    # Unlike chat-generated summaries, this audit genuinely reloads all six model
    # bundles and recomputes development-only prediction identities on the Mac.
    run,man,man_sha=valid_run(root,r)
    v=verify_all(root,deep=True)
    d=get_data(root,v)
    results=[]
    import importlib.metadata as md
    for tid,info,mid,role in TASKS:
        path=run/'Models'/tid
        ev=readj(path/'Fit_Complete.json')
        mm=load_mod(v['sources']['model'][info],'audit_stage17_'+info+'_'+tid)
        need(ev['task_id']==tid and ev['role']==role and ev['method_id']==mid and ev['information_set']==info,'Task metadata changed')
        for package,trained_version in ev['backend_versions'].items():
            need(md.version(package)==trained_version,'Backend version drift since fitted model: '+package)
        need(ev['model_source_sha256']==digest(v['sources']['model'][info]),'Task model source changed')
        need(ev['development_pool_n']==N and ev['event_n']==2058 and ev['holdout_KR2024_accessed'] is False,'Task fitted on wrong sample')
        need(ev['internal_validation_evidence']['overlap_psu_count']==0,'Internal validation PSU overlap')
        need(ev['calibration']=='NONE_PREDICT_PROBA','Unapproved probability calibration')
        pp=loaded_predict(path,mid,d,mm,v['stage12'],info)
        sig=prediction_fingerprint(pp)
        need(sig['row_count']==N and sig['probability_rounded_8dp_sha256']==ev['development_probability_sanity_ONLY_NOT_PERFORMANCE']['probability_rounded_8dp_sha256'],'Persisted model prediction fingerprint changed '+tid)
        need(ev['training_weight_argument_submitted']==(mid=='M29'),'Unexpected weight API behavior')
        results.append({'task_id':tid,'method_id':mid,'information_set':info,'role':role,
            'reload_prediction_hash_match':True,'training_weight_policy':ev['weight_policy'],
            'internal_psu_overlap_count':0,'model_directory':ev['model_directory']})
        print('STAGE17_INDEPENDENT_MODEL_RELOAD_AND_PREDICTION_PASS',tid,flush=True)
    a=root/QC/'Independent_Audits'/run.name/('Audit_'+stamp())
    a.mkdir(parents=True,exist_ok=False)
    outfile=a/'Stage17_Independent_Audit_Result.json'
    report={'stage':'Stage17','status':'STAGE17_INDEPENDENT_SIX_MODEL_RELOAD_AUDIT_PASS',
        'run_id':run.name,'audited_utc':nowiso(),'auditor_source_sha256':digest(Path(__file__).resolve()),
        'stage17_run_manifest_sha256':man_sha,'stage16_scientific_freeze_sha256':S16_FREEZE_SHA,
        'n_models':len(results),'models':results,'development_sample_n':N,'KR2024_accessed':False,
        'evidence_boundary':'Replayed saved model predictions on signed development data; NOT independent future-outcome validation or independent third-party audit',
        'reported_limits':['M29 backend mixed weight; NeuralNetTorch can ignore training weight','M24 explicitly unweighted','20% of grouped PSUs serve as backend internal validation; all 8243 enter refit+tuning pool','No new recalibration; no held-out KR2024 access']}
    writej(outfile,report)
    integ=a/'Stage17_Independent_Audit_Integrity.json'
    writej(integ,{'stage':'Stage17','status':'AUDIT_INTEGRITY_SEALED',
        'result_sha256':digest(outfile),'auditor_source_sha256':report['auditor_source_sha256'],
        'stage17_run_manifest_sha256':man_sha})
    reportdir=root/'00_Project_Management/04_Organization_Reports';reportdir.mkdir(parents=True,exist_ok=True)
    zpath=reportdir/('Stage17_Independent_Audit_Review_'+stamp()+'.zip')
    with zipfile.ZipFile(zpath,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in [outfile,integ]:z.write(p,arcname=p.name)
    print('STAGE17_INDEPENDENT_AUDIT_PASS_NOT_SCIENTIFIC_FREEZE')
    print('AUDIT_RESULT_JSON:',outfile)
    print('REVIEW_ZIP:',zpath)

def scientific_freeze(root,r,auditfile,approver,confirm):
    need(confirm==CONFIRM_FREEZE,'Exact scientific freeze confirmation required')
    need(approver.strip()!='','Approver declaration required')
    run,man,man_sha=valid_run(root,r)
    x=Path(auditfile).resolve()
    need(x.is_file() and x.is_relative_to((root/QC/'Independent_Audits'/run.name).resolve()),'Audit source not Stage17 independent QC')
    a=readj(x)
    integrity=x.parent/'Stage17_Independent_Audit_Integrity.json'
    need(integrity.is_file(),'Independent audit integrity statement missing')
    ai=readj(integrity)
    need(ai.get('status')=='AUDIT_INTEGRITY_SEALED' and ai.get('result_sha256')==digest(x) and ai.get('auditor_source_sha256')==digest(Path(__file__).resolve()) and ai.get('stage17_run_manifest_sha256')==man_sha,'Independent audit integrity chain invalid')
    need(a['run_id']==run.name and a['status']=='STAGE17_INDEPENDENT_SIX_MODEL_RELOAD_AUDIT_PASS' and a['stage17_run_manifest_sha256']==man_sha and a['n_models']==6 and len(a['models'])==6,'Stage17 independent audit insufficient')
    need(set(row['task_id'] for row in a['models'])==set(t[0] for t in TASKS) and all(row['reload_prediction_hash_match'] and row['internal_psu_overlap_count']==0 for row in a['models']),'Audit six task results incomplete')
    v=verify_all(root,deep=True)
    dest=root/QC/'Approvals/Scientific_Freeze'/run.name
    need(not dest.exists(),'Stage17 already has scientific freeze approval dir; no second approval')
    dest.mkdir(parents=True,exist_ok=False)
    o=dest/('Stage17_Scientific_Freeze_APPROVED_'+stamp()+'.json')
    writej(o,{'stage':'Stage17','status':'STAGE17_SCIENTIFIC_FREEZE_APPROVED_WITH_LIMITATIONS',
        'run_id':run.name,'approved_utc':nowiso(),'approver_declared':approver,
        'approval_type':'EXPLICIT_TERMINAL_DECLARATION_NOT_CRYPTOGRAPHIC_SIGNATURE',
        'run_manifest_sha256':man_sha,'independent_audit_sha256':digest(x),
        'parent_stage16_freeze_sha256':S16_FREEZE_SHA,'stage17_code_sha256':digest(Path(__file__).resolve()),
        'method_contract_sha256':v['contract_sha'],'frozen_champion_models':['S5_KR','S7_KR','S10_KR'],
        'frozen_bridge_models':['BR_M24_I5','BR_M29_I7','BR_M24_I10'],
        'known_weight_limitations_retained':True,
        'full_8243_including_internal_validation_pool_NOT_all_estimator_weight_updates':True,
        'KR2024_accessed':False,'digitally_signed':False})
    print('STAGE17_SCIENTIFIC_FREEZE_APPROVED_FILE_GENERATED')
    print('SCIENTIFIC_FREEZE_JSON:',o)

def selftest():
    need(len(TASKS)==6 and len(set(t[0] for t in TASKS))==6,'Wrong task roster')
    m={(x[1],x[2]) for x in TASKS}
    need(m=={(i,x) for i in ['I5','I7','I10'] for x in ['M24','M29']},'Incomplete algorithm/info bridges')
    need({x[0] for x in TASKS if x[3]=='CHAMPION'}=={'S5_KR','S7_KR','S10_KR'},'Winner roster changed')
    need(PARAMS=={'M29':{'time_limit':120},'M24':{'n_epochs':64}},'Frozen one-candidate configs changed')
    dummy=np.linspace(0.01,0.99,N)
    need(prediction_fingerprint(dummy)['row_count']==N,'Probability fingerprint selftest failed')
    try:prediction_fingerprint(np.ones(N)*2)
    except RuntimeError:pass
    else:raise RuntimeError('Invalid probability not rejected')
    print('STAGE17_SELFTEST_PASS_SIX_TASKS_BRIDGES_AND_PROBABILITY_FINGERPRINT')

# ======================================================================
# Stage17 controlled recovery, 2026-11-17. This is the COMPLETE integrated
# stage source, not a patch on the sealed original Stage17 source.
# Original Stage17 code above is retained for audit/reference. Recovery
# runs only after new explicit authorization and in isolated Python workers.
# ======================================================================
import subprocess
import traceback

ORIGINAL_STAGE17_SOURCE_SHA = '19e3e78010dac1e69e7b6be944a8b07997444630d243e3904a8091c85dd6364d'
ORIGINAL_STAGE17_METHOD_APPROVAL_SHA = '9f732fe181d8d91ab1b2efdb10ec448727b3f93956f9736fd0a04be2b6d15be1'
ORIGINAL_STAGE17_PREFLIGHT_SHA = '0bcdddafc340480d7b191cded4affc063dc093b01c0688bcf65e8b0d1e2715c8'
RECOVERY_PARENT_ID = 'Stage17_20261117T111336291267Z'
RECOVERY_ORIGINAL_FILENAME = 'Stage 17_Korea_Champion_and_Bridge_Full_Refit.py'
RECOVERY_STAGE_SOURCE = ROOT_CODE/'Stage17_Recovery_Integrated'/RECOVERY_ORIGINAL_FILENAME
RECOVERY_QC = QC/'Recovery'
RECOVERY_CONFIRM = 'I_APPROVE_STAGE17_ISOLATED_WORKER_RECOVERY_SAME_SIX_MODELS_NO_PARAMETER_CHANGE'
RECOVERY_ENV = {
    'OMP_NUM_THREADS':'1',
    'OPENBLAS_NUM_THREADS':'1',
    'MKL_NUM_THREADS':'1',
    'VECLIB_MAXIMUM_THREADS':'1',
    'NUMEXPR_NUM_THREADS':'1',
    'TOKENIZERS_PARALLELISM':'false',
}


def recovery_find_original_approval(root):
    origin = root/ROOT_CODE/RECOVERY_ORIGINAL_FILENAME
    need(origin.is_file() and digest(origin)==ORIGINAL_STAGE17_SOURCE_SHA,
         'Original Stage17 code must remain byte-identical')
    a_dir = root/QC/'Approvals/Method'
    matches=[p for p in a_dir.glob('Stage17_Method_Approval_*.json')
             if p.is_file() and digest(p)==ORIGINAL_STAGE17_METHOD_APPROVAL_SHA]
    need(len(matches)==1,'Missing/ambiguous original Stage17 method approval')
    a=readj(matches[0]); need(a.get('code_sha256')==ORIGINAL_STAGE17_SOURCE_SHA and
             a.get('preflight_sha256')==ORIGINAL_STAGE17_PREFLIGHT_SHA and
             a.get('status')=='STAGE17_METHOD_APPROVED_FOR_SIX_FULL_DEVELOPMENT_REFITS',
             'Original Stage17 method approval invalid')
    return origin,matches[0]


def recovery_parent_inventory(root):
    parent=(root/BASE/RECOVERY_PARENT_ID).resolve()
    need(parent.is_dir() and parent.parent==(root/BASE).resolve(),
         'Original failed Stage17 run missing')
    ctx_path=parent/'Stage17_Run_Context.json'
    need(ctx_path.is_file() and not (parent/'Freeze_Manifest.json').exists(),
         'Parent run must be interrupted and unsealed')
    ctx=readj(ctx_path)
    need(ctx.get('status')=='EXECUTION_STARTED_NOT_FROZEN' and
         ctx.get('source_code_sha256')==ORIGINAL_STAGE17_SOURCE_SHA and
         ctx.get('approval_sha256')==ORIGINAL_STAGE17_METHOD_APPROVAL_SHA and
         ctx.get('stage16_freeze_sha256')==S16_FREEZE_SHA and
         ctx.get('KR2024_accessed') is False, 'Parent run context does not match approved run')
    complete=[]
    for tid,_,_,_ in TASKS:
        if (parent/'Models'/tid/'Fit_Complete.json').exists():complete.append(tid)
    need(not complete,'Original failure contains completed tasks; a different recovery plan is necessary: '+repr(complete))
    return parent,ctx,digest(ctx_path),artifacts(root,parent)


def recovery_crash_metadata():
    p=Path.home()/'Library/Logs/DiagnosticReports/Python-2026-11-17-191342.ips'
    need(p.is_file(),'macOS original Python crash report not found; do not infer the cause')
    lines=p.read_text(encoding='utf-8',errors='replace').splitlines()
    try: report=json.loads('\n'.join(lines[1:])); meta=json.loads(lines[0])
    except (ValueError,IndexError):report=json.loads('\n'.join(lines));meta={}
    ex=report.get('exception',{})
    threads=report.get('threads',[])
    imgs=report.get('usedImages',[])
    fault=report.get('faultingThread')
    if not isinstance(fault,int):
        fault=next((i for i,t in enumerate(threads) if t.get('triggered')),None)
    frame_library=[]
    if isinstance(fault,int) and 0<=fault<len(threads):
        for f in threads[fault].get('frames',[])[:10]:
            ix=f.get('imageIndex')
            lib=Path(imgs[ix].get('name','')).name if isinstance(ix,int) and ix<len(imgs) else 'UNKNOWN'
            frame_library.append({'library':lib,'symbol':f.get('symbol','UNKNOWN')})
    need(ex.get('signal')=='SIGSEGV' and any('libomp.dylib' in x['library'] for x in frame_library),
         'Original report does not evidence SIGSEGV in libomp worker')
    relevant_libraries=[{'path':im.get('name',''), 'uuid':im.get('uuid','')} for im in imgs
                        if any(w in im.get('name','').lower() for w in
                               ('libomp','libiomp','libtorch','lightgbm','catboost'))]
    return {'original_crash_report_path':str(p),'original_crash_report_sha256':digest(p),
            'crash_timestamp':meta.get('timestamp'), 'exception':ex,
            'faulting_thread_frame_excerpt':frame_library,
            'relevant_loaded_library_images':relevant_libraries,
            'interpretation':'Observed OpenMP worker SIGSEGV; root cause (duplicate runtimes, binary mismatch, or other) NOT established'}


def recovery_prepare(root):
    # Read all original evidence *before* writing a new immutable diagnosis.
    verify_all(root,deep=True)
    origin,approval=recovery_find_original_approval(root)
    parent,ctx,parent_ctx_sha,inventory=recovery_parent_inventory(root)
    crash=recovery_crash_metadata()
    upstream=verify_all(root,deep=True)['upstream']
    d={'stage':'Stage17','status':'STAGE17_RECOVERY_PREFLIGHT_PASS_NOT_APPROVED_NOT_TRAINED',
       'reviewed_utc':nowiso(),'parent_failed_run':parent.name,
       'parent_context_sha256':parent_ctx_sha,'parent_file_inventory_sha256':inventory,
       'original_stage17_code_sha256':digest(origin),
       'original_stage17_method_approval_sha256':digest(approval),
       'new_integrated_recovery_code_sha256':digest(Path(__file__).resolve()),
       'contract_sha256':digest(root/CONTRACT),
       'stage10_development_parquet_sha256':digest(upstream['source_development']),
       'method_unchanged':{'tasks':[list(t) for t in TASKS], 'hyperparameters':PARAMS,
                           'Stage12_transforms':'SIGNED_UNCHANGED',
                           'training_backend':'SIGNED_STAGE13_15_SAME',
                           'training_weight_routing':'SIGNED_STAGE13_15_SAME',
                           'KR2024_accessed':False},
       'execution_change':'Separate child Python process for EACH model fit and EACH model reload audit; use frozen Stage13-15 CPU thread environment',
       'runtime_environment':RECOVERY_ENV,
       'limitations':['No guarantee OpenMP process crash is fixed',
                     'Not a retrospective correction to existing completed Stage16 model selection',
                     'Entire previous failed run is preserved read-only'],
       'crash':crash}
    target=root/RECOVERY_QC/'Diagnoses'/parent.name
    target.mkdir(parents=True,exist_ok=True)
    p=target/('Stage17_Recovery_Preflight_'+stamp()+'.json')
    writej(p,d)
    print('STAGE17_ORIGINAL_SIGSEGV_LIBOMP_CRASH_CONFIRMED_NO_CAUSAL_ATTRIBUTION',flush=True)
    print('STAGE17_RECOVERY_PREFLIGHT_PASS_NOT_APPROVED_NOT_TRAINED',flush=True)
    print('RECOVERY_PREFLIGHT_JSON:',p,flush=True)


def recovery_valid_preflight(root,path):
    p=Path(path).resolve()
    need(p.is_file() and p.is_relative_to((root/RECOVERY_QC/'Diagnoses'/RECOVERY_PARENT_ID).resolve()),
         'Recovery preflight not in Stage17 QC')
    v=readj(p)
    need(v.get('status')=='STAGE17_RECOVERY_PREFLIGHT_PASS_NOT_APPROVED_NOT_TRAINED' and
         v.get('parent_failed_run')==RECOVERY_PARENT_ID and
         v.get('new_integrated_recovery_code_sha256')==digest(Path(__file__).resolve()) and
         v.get('contract_sha256')==digest(root/CONTRACT),
         'Recovery code/contract/preflight mismatch')
    _,_,context_sha,inventory=recovery_parent_inventory(root)
    need(v.get('parent_context_sha256')==context_sha and
         v.get('parent_file_inventory_sha256')==inventory,
         'Original failed run files have changed since recovery preflight')
    need(recovery_crash_metadata()['original_crash_report_sha256']==v['crash']['original_crash_report_sha256'],
         'Crash report changed')
    return p,v,digest(p)


def recovery_approve(root,preflight,approver,confirm):
    need(confirm==RECOVERY_CONFIRM and approver.strip(),'Explicit researcher recovery approval required')
    _,v,sha=recovery_valid_preflight(root,preflight)
    verify_all(root,deep=True)
    folder=root/RECOVERY_QC/'Approvals';folder.mkdir(parents=True,exist_ok=True)
    approval={'stage':'Stage17','status':'STAGE17_CONTROLLED_RECOVERY_APPROVED_NOT_TRAINED',
        'approver_declared':approver,'approval_time_utc':nowiso(),
        'approval_type':'EXPLICIT_TERMINAL_DECLARATION_NOT_CRYPTOGRAPHIC_SIGNATURE',
        'recovery_preflight_sha256':sha,
        'recovery_code_sha256':digest(Path(__file__).resolve()),
        'original_method_approval_sha256':ORIGINAL_STAGE17_METHOD_APPROVAL_SHA,
        'parent_failed_run':RECOVERY_PARENT_ID,
        'original_failed_inventory_sha256':v['parent_file_inventory_sha256'],
        'method_parameters_and_six_tasks_unchanged':True,
        'isolated_worker_environment':RECOVERY_ENV,
        'accepted_technical_risk':'OpenMP native crash may recur despite process isolation',
        'KR2024_accessed':False}
    out=folder/('Stage17_Recovery_Approval_'+stamp()+'.json')
    writej(out,approval)
    print('STAGE17_CONTROLLED_RECOVERY_AUTHORIZED_NOT_TRAINED',flush=True)
    print('RECOVERY_APPROVAL_JSON:',out,flush=True)


def recovery_valid_approval(root,preflight,approval):
    _,v,pre_sha=recovery_valid_preflight(root,preflight)
    p=Path(approval).resolve()
    need(p.is_file() and p.is_relative_to((root/RECOVERY_QC/'Approvals').resolve()),
         'Recovery approval outside QC')
    a=readj(p)
    need(a.get('status')=='STAGE17_CONTROLLED_RECOVERY_APPROVED_NOT_TRAINED' and
         a.get('recovery_preflight_sha256')==pre_sha and
         a.get('original_method_approval_sha256')==ORIGINAL_STAGE17_METHOD_APPROVAL_SHA and
         a.get('recovery_code_sha256')==digest(Path(__file__).resolve()) and
         a.get('KR2024_accessed') is False,'Controlled recovery approval invalid')
    return p,a,digest(p),v,pre_sha


def recovery_valid_run_context(root,r,require_sealed=False):
    run=Path(r).resolve()
    need(run.is_dir() and run.parent==(root/BASE).resolve() and run.name.startswith('Stage17_'),
         'Not a safe recovery run directory')
    p=run/'Stage17_Recovery_Context.json'
    need(p.is_file(),'Recovery run context absent')
    x=readj(p)
    need(x['new_recovery_code_sha256']==digest(Path(__file__).resolve()) and
         x['parent_failed_run']==RECOVERY_PARENT_ID and
         x['runtime_environment']==RECOVERY_ENV,
         'Recovery run context invalid')
    if require_sealed:valid_run(root,run)
    return run,x


def recovery_worker_environment():
    e=os.environ.copy()
    # Set before the worker imports numpy/pandas/torch/catboost/OpenMP libraries.
    e.update(RECOVERY_ENV)
    # This bypass is specifically unsafe in the case of duplicate runtimes.
    e.pop('KMP_DUPLICATE_LIB_OK',None)
    return e


def recovery_worker_fit(root,r,task_id):
    run,x=recovery_valid_run_context(root,r)
    need(all(os.environ.get(k)==v for k,v in RECOVERY_ENV.items()),
         'Worker did not inherit controlled environment')
    need(os.environ.get('KMP_DUPLICATE_LIB_OK') is None,
         'Unsafe duplicate OpenMP runtime bypass detected')
    need(not (run/'Freeze_Manifest.json').exists(),
         'Cannot work on sealed recovery run')
    matches=[t for t in TASKS if t[0]==task_id]
    need(len(matches)==1,'Unknown Stage17 recovery task')
    v=verify_all(root,deep=True)
    data=get_data(root,v)
    import importlib.metadata as md
    versions={k:md.version(k) for k in ('autogluon.tabular','pytabkit','numpy','pandas','scikit-learn','joblib')}
    _one_fit(root,run,matches[0],data,v,versions)
    print('STAGE17_ISOLATED_WORKER_FIT_PASS',task_id,flush=True)


def recovery_spawn(root,cmd,log):
    log=Path(log)
    need(not log.exists(),'Worker log cannot be overwritten')
    log.parent.mkdir(parents=True,exist_ok=True)
    argv=[sys.executable,str(Path(__file__).resolve()),cmd[0],
          '--project-root',str(root),*cmd[1:]]
    with log.open('x',encoding='utf-8') as f:
        f.write('COMMAND: '+repr([Path(argv[0]).name,Path(argv[1]).name,*argv[2:]])+'\n')
        f.write('ENV: '+json.dumps(RECOVERY_ENV,sort_keys=True)+'\n')
        f.flush()
        with subprocess.Popen(argv,cwd=str(root),env=recovery_worker_environment(),
                              stdout=f,stderr=subprocess.STDOUT,
                              start_new_session=(os.name=='posix')) as p:
            rc=p.wait()
    return rc


def recovery_run(root,preflight,approval):
    _,a,asha,v,psha=recovery_valid_approval(root,preflight,approval)
    verified=verify_all(root,deep=True)
    # The same recovery authorization may launch at most ONE attempt.
    for p in (root/BASE).glob('Stage17_*/Stage17_Recovery_Context.json'):
        try: old=readj(p)
        except Exception:raise RuntimeError('STAGE17_STOP: Unreadable recovery context '+str(p))
        need(old.get('recovery_approval_sha256')!=asha,
             'Recovery approval already has an attempt: '+str(p.parent))
    run=root/BASE/('Stage17_'+stamp());run.mkdir(parents=True,exist_ok=False)
    ctx={'stage':'Stage17','run_id':run.name,'status':'EXECUTION_STARTED_NOT_FROZEN',
         'created_utc':nowiso(),'source_code_sha256':digest(Path(__file__).resolve()),
         'contract_sha256':digest(root/CONTRACT),
         'preflight_sha256':ORIGINAL_STAGE17_PREFLIGHT_SHA,
         'approval_sha256':ORIGINAL_STAGE17_METHOD_APPROVAL_SHA,
         'stage16_freeze_sha256':S16_FREEZE_SHA,'stage16_manifest_sha256':S16_RUN_SHA,
         'parent_failed_run':RECOVERY_PARENT_ID,
         'recovery_approval_sha256':asha,
         'stage10_data_sha256':digest(verified['upstream']['source_development']),
         'tasks':[list(t) for t in TASKS], 'KR2024_accessed':False}
    writej(run/'Stage17_Run_Context.json',ctx)
    writej(run/'Stage17_Recovery_Context.json',{
         'stage':'Stage17','run_id':run.name,'parent_failed_run':RECOVERY_PARENT_ID,
         'parent_failure_run_context_sha256':v['parent_context_sha256'],
         'parent_failure_inventory_sha256':v['parent_file_inventory_sha256'],
         'original_method_approval_sha256':ORIGINAL_STAGE17_METHOD_APPROVAL_SHA,
         'recovery_approval_sha256':asha,'recovery_preflight_sha256':psha,
         'new_recovery_code_sha256':digest(Path(__file__).resolve()),
         'runtime_environment':RECOVERY_ENV,'KR2024_accessed':False})
    print('RUN_DIRECTORY:',run,flush=True)
    logs=root/RECOVERY_QC/'Worker_Logs'/run.name
    all_evidence=[]
    try:
        for tid,_,_,_ in TASKS:
            print('STAGE17_ISOLATED_FIT_START',tid,flush=True)
            logfile=logs/(tid+'.fit.log')
            rc=recovery_spawn(root,['recovery-worker-fit','--run-dir',str(run),
                                    '--task-id',tid],logfile)
            record={'task_id':tid,'exit_code':rc,'worker_log_sha256':digest(logfile),
                    'worker_log_project_path':rel(root,logfile),
                    'fit_complete_file_exists':(run/'Models'/tid/'Fit_Complete.json').is_file()}
            all_evidence.append(record)
            print('STAGE17_ISOLATED_FIT_WORKER_EXIT',tid,rc,flush=True)
            if rc!=0 or not record['fit_complete_file_exists']:
                raise RuntimeError('STAGE17_STOP: child worker failed for '+tid+
                                   ' (exit '+str(rc)+'); preserve '+str(logfile))
            print('STAGE17_ISOLATED_FIT_COMPLETE',tid,flush=True)
        win={'stage':'Stage17','run_id':run.name,'development_n':N,
            'frozen_winners':{t:{'method_id':m,'information_set':i,'model_dir':'Models/'+t,
                                  'external_validation_status':'NOT_STARTED'}
                              for t,i,m,role in TASKS if role=='CHAMPION'},
            'source_stage16_scientific_freeze_sha256':S16_FREEZE_SHA,
            'probability_calibration':'NONE_AS_PREDECLARED','KR2024_accessed':False}
        bridge={'stage':'Stage17','run_id':run.name,
            'meaning':'POST_STAGE16_SPECIFIED_FIXED_ALGORITHM_CROSS_INFORMATION_SET_BRIDGES',
            'bridges':{t:{'method_id':m,'information_set':i,'model_dir':'Models/'+t}
                       for t,i,m,role in TASKS if role=='BRIDGE'},
            'algorithm_set':['M24','M29'],'information_sets':['I5','I7','I10'],
            'interpretation':'Descriptive fixed-algorithm comparisons; NOT causal attribution',
            'KR2024_accessed':False}
        writej(run/'KR_Frozen_S5_S7_S10.json',win)
        writej(run/'Bridge_Models.json',bridge)
        writej(run/'Stage17_Execution_Complete.json',{
            'status':'ALL_6_FITS_PERSISTED_RELOADED_NOT_AUDITED_NOT_FROZEN',
            'run_id':run.name,'complete_utc':nowiso(),
            'successful_tasks':[t[0] for t in TASKS],
            'worker_logs_sha256':all_evidence,'KR2024_accessed':False})
        writej(run/'Freeze_Manifest.json',{
            'stage':'Stage17','run_id':run.name,
            'status':'RESULT_BYTES_SEALED_AWAIT_INDEPENDENT_AUDIT_AND_SCIENTIFIC_FREEZE',
            'files_sha256':artifacts(root,run),'created_utc':nowiso(),
            'source_code_sha256':digest(Path(__file__).resolve()),
            'approval_sha256':asha,'KR2024_accessed':False})
        print('STAGE17_SIX_REFITS_SEALED_PENDING_INDEPENDENT_AUDIT',flush=True)
    except BaseException as ex:
        failure=root/RECOVERY_QC/'Failures'/run.name
        failure.mkdir(parents=True,exist_ok=True)
        artifact={'stage':'Stage17','status':'STAGE17_RECOVERY_ATTEMPT_INTERRUPTED',
                  'run_id':run.name,'parent_failed_run':RECOVERY_PARENT_ID,
                  'recovery_approval_sha256':asha,'diagnosed_utc':nowiso(),
                  'exception':repr(ex),'completed_and_failed_workers':all_evidence,
                  'run_context_sha256':digest(run/'Stage17_Run_Context.json'),
                  'partial_file_inventory_sha256':artifacts(root,run),
                  'no_retraining_or_overwrite_authorized':True}
        writej(failure/('Stage17_Recovery_Failure_'+stamp()+'.json'),artifact)
        print('STAGE17_RECOVERY_FAILED_PRESERVE_BOTH_RUNS_AND_QC_LOGS',file=sys.stderr,flush=True)
        raise


def recovery_worker_audit(root,r,task_id,out):
    run,x=recovery_valid_run_context(root,r,require_sealed=True)
    need(all(os.environ.get(k)==v for k,v in RECOVERY_ENV.items()) and
         os.environ.get('KMP_DUPLICATE_LIB_OK') is None,
         'Audit worker env mismatch')
    matches=[t for t in TASKS if t[0]==task_id]
    need(len(matches)==1,'Unknown audit task')
    tid,info,mid,role=matches[0]
    v=verify_all(root,deep=True)
    data=get_data(root,v)
    ev=readj(run/'Models'/tid/'Fit_Complete.json')
    mm=load_mod(v['sources']['model'][info],'stage17_recovery_audit_'+tid)
    import importlib.metadata as md
    need(ev['task_id']==tid and ev['role']==role and ev['method_id']==mid and
         ev['information_set']==info and ev['model_source_sha256']==digest(v['sources']['model'][info]) and
         ev['development_pool_n']==N and ev['event_n']==2058 and
         ev['holdout_KR2024_accessed'] is False,'Wrong audit model identity or sample')
    for package,trained_version in ev['backend_versions'].items():
        need(md.version(package)==trained_version,'Backend version drift: '+package)
    need(ev['internal_validation_evidence']['overlap_psu_count']==0 and
         ev['training_weight_argument_submitted']==(mid=='M29'),
         'Audit PSU overlap or fit weight routing mismatch')
    raw=loaded_predict(run/'Models'/tid,mid,data,mm,v['stage12'],info)
    fp=prediction_fingerprint(raw)
    need(fp['probability_rounded_8dp_sha256']==ev['development_probability_sanity_ONLY_NOT_PERFORMANCE']['probability_rounded_8dp_sha256'],
         'Model reload prediction mismatch')
    a={'task_id':tid,'method_id':mid,'information_set':info,'role':role,
       'reload_prediction_hash_match':True,'training_weight_policy':ev['weight_policy'],
       'internal_psu_overlap_count':0,'model_directory':ev['model_directory'],
       'auditor_source_sha256':digest(Path(__file__).resolve()),
       'model_fit_complete_sha256':digest(run/'Models'/tid/'Fit_Complete.json'),
       'run_manifest_sha256':digest(run/'Freeze_Manifest.json')}
    path=Path(out).resolve();need(path.is_relative_to((root/QC/'Independent_Audits'/run.name).resolve()),'Unsafe worker audit output')
    writej(path,a)
    print('STAGE17_RECOVERY_WORKER_RELOAD_AUDIT_PASS',tid,flush=True)


def recovery_audit(root,r):
    run,ctx=recovery_valid_run_context(root,r,require_sealed=True)
    _,man,man_sha=valid_run(root,run)
    qa=root/QC/'Independent_Audits'/run.name
    # Never accidentally issue two differently signed audits of one attempt.
    need(not list(qa.glob('Audit_*/Stage17_Independent_Audit_Result.json')),
         'A completed independent audit already exists')
    audit_dir=qa/('Audit_'+stamp());audit_dir.mkdir(parents=True,exist_ok=False)
    evid_dir=audit_dir/'Worker_Audits';evid_dir.mkdir(parents=True,exist_ok=True)
    worker_logs=root/RECOVERY_QC/'Worker_Logs'/run.name
    rows=[];logs=[]
    for tid,info,mid,role in TASKS:
        out=evid_dir/(tid+'.json')
        logfile=worker_logs/(tid+'.audit.log')
        rc=recovery_spawn(root,['recovery-worker-audit','--run-dir',str(run),
                                    '--task-id',tid,'--worker-output',str(out)],logfile)
        need(rc==0 and out.is_file(),
             'Isolated audit failed for '+tid+'; preserve log '+str(logfile)+' exit '+str(rc))
        row=readj(out)
        need(row['task_id']==tid and row['run_manifest_sha256']==man_sha and
             row['auditor_source_sha256']==digest(Path(__file__).resolve()) and
             row['reload_prediction_hash_match'], 'Worker audit evidence differs')
        rows.append(row);logs.append({'task_id':tid,'log_project_path':rel(root,logfile),
                                      'log_sha256':digest(logfile),'worker_evidence_sha256':digest(out)})
        print('STAGE17_INDEPENDENT_MODEL_RELOAD_AND_PREDICTION_PASS',tid,flush=True)
    orig=run/'Stage17_Execution_Complete.json'
    complete=readj(orig)
    for p in complete['worker_logs_sha256']:
        log=root/p['worker_log_project_path']
        need(log.is_file() and digest(log)==p['worker_log_sha256'],
             'Original isolated model-fit log changed')
    report={'stage':'Stage17','status':'STAGE17_INDEPENDENT_SIX_MODEL_RELOAD_AUDIT_PASS',
        'run_id':run.name,'audited_utc':nowiso(),
        'auditor_source_sha256':digest(Path(__file__).resolve()),
        'stage17_run_manifest_sha256':man_sha,
        'stage16_scientific_freeze_sha256':S16_FREEZE_SHA,
        'original_stage17_method_approval_sha256':ORIGINAL_STAGE17_METHOD_APPROVAL_SHA,
        'recovery_approval_sha256':ctx['recovery_approval_sha256'],
        'parent_failed_run':RECOVERY_PARENT_ID,
        'recovery_worker_audit_log_sha256':logs,
        'original_fit_worker_log_sha256':complete['worker_logs_sha256'],
        'n_models':len(rows),'models':rows,'development_sample_n':N,
        'KR2024_accessed':False,
        'evidence_boundary':'Independent saved-model reload in isolated processes on development rows; NOT external validation or third-party reimplementation',
        'reported_limits':['M29 mixed backend weight support','M24 unweighted',
          'Fixed internal 20% PSU group validation is part of the original model fitting API',
          'OpenMP worker environment stabilization is a controlled execution revision, not a modeling change']}
    out=audit_dir/'Stage17_Independent_Audit_Result.json';writej(out,report)
    integ=audit_dir/'Stage17_Independent_Audit_Integrity.json'
    writej(integ,{'stage':'Stage17','status':'AUDIT_INTEGRITY_SEALED',
         'result_sha256':digest(out),'auditor_source_sha256':digest(Path(__file__).resolve()),
         'stage17_run_manifest_sha256':man_sha,
         'worker_audit_evidence_sha256':{p.name:digest(p) for p in sorted(evid_dir.glob('*.json'))}})
    reportdir=root/'00_Project_Management/04_Organization_Reports';reportdir.mkdir(parents=True,exist_ok=True)
    zpath=reportdir/('Stage17_Independent_Audit_Review_'+stamp()+'.zip')
    with zipfile.ZipFile(zpath,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in [out,integ,*sorted(evid_dir.glob('*.json'))]:z.write(p,arcname=p.name)
    print('STAGE17_INDEPENDENT_AUDIT_PASS_NOT_SCIENTIFIC_FREEZE',flush=True)
    print('AUDIT_RESULT_JSON:',out,flush=True)
    print('REVIEW_ZIP:',zpath,flush=True)


def recovery_scientific_freeze(root,r,audit_file,approver,confirm):
    run,ctx=recovery_valid_run_context(root,r,require_sealed=True)
    a=readj(audit_file)
    need(a.get('recovery_approval_sha256')==ctx['recovery_approval_sha256'] and
         a.get('parent_failed_run')==RECOVERY_PARENT_ID and
         a.get('auditor_source_sha256')==digest(Path(__file__).resolve()),
         'Recovery audit provenance mismatch')
    # The original integrated Stage17 scientific_freeze validates audit file,
    # every saved result byte, the immutable upstream chain, and user consent.
    scientific_freeze(root,run,audit_file,approver,confirm)


def recovery_selftest():
    selftest()
    need(RECOVERY_ENV['OMP_NUM_THREADS']=='1' and
         RECOVERY_ENV['OPENBLAS_NUM_THREADS']=='1' and
         RECOVERY_ENV['MKL_NUM_THREADS']=='1' and
         'KMP_DUPLICATE_LIB_OK' not in recovery_worker_environment(),
         'OpenMP execution environment not safe')
    need(ORIGINAL_STAGE17_SOURCE_SHA!=digest(Path(__file__).resolve()),
         'Recovery version must not reuse old frozen Stage17 source hash')
    print('STAGE17_INTEGRATED_RECOVERY_SELFTEST_PASS_NO_DATA_READ',flush=True)


def main():
    q=argparse.ArgumentParser(description=__doc__)
    sub=q.add_subparsers(dest='action',required=True)
    sub.add_parser('selftest')
    p=sub.add_parser('recovery-prepare');p.add_argument('--project-root',required=True)
    p=sub.add_parser('recovery-approve');p.add_argument('--project-root',required=True);p.add_argument('--preflight',required=True);p.add_argument('--approver',required=True);p.add_argument('--confirm',required=True)
    p=sub.add_parser('recovery-run');p.add_argument('--project-root',required=True);p.add_argument('--preflight',required=True);p.add_argument('--approval',required=True)
    p=sub.add_parser('recovery-worker-fit');p.add_argument('--project-root',required=True);p.add_argument('--run-dir',required=True);p.add_argument('--task-id',required=True)
    p=sub.add_parser('recovery-audit');p.add_argument('--project-root',required=True);p.add_argument('--run-dir',required=True)
    p=sub.add_parser('recovery-worker-audit');p.add_argument('--project-root',required=True);p.add_argument('--run-dir',required=True);p.add_argument('--task-id',required=True);p.add_argument('--worker-output',required=True)
    p=sub.add_parser('recovery-scientific-freeze');p.add_argument('--project-root',required=True);p.add_argument('--run-dir',required=True);p.add_argument('--audit-file',required=True);p.add_argument('--approver',required=True);p.add_argument('--confirm',required=True)
    a=q.parse_args()
    if a.action=='selftest': recovery_selftest();return
    root=project_root(a.project_root)
    if a.action=='recovery-prepare':recovery_prepare(root)
    elif a.action=='recovery-approve':recovery_approve(root,a.preflight,a.approver,a.confirm)
    elif a.action=='recovery-run':recovery_run(root,a.preflight,a.approval)
    elif a.action=='recovery-worker-fit':recovery_worker_fit(root,a.run_dir,a.task_id)
    elif a.action=='recovery-audit':recovery_audit(root,a.run_dir)
    elif a.action=='recovery-worker-audit':recovery_worker_audit(root,a.run_dir,a.task_id,a.worker_output)
    elif a.action=='recovery-scientific-freeze':recovery_scientific_freeze(root,a.run_dir,a.audit_file,a.approver,a.confirm)

if __name__=='__main__':main()
