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

def loaded_predict(workspace,mid,data,mod,info):
    import joblib
    workspace=Path(workspace);bundle=readj(workspace/'Model_Descriptor.json')
    need(bundle['algorithm']==mid and bundle['kind']==('autogluon' if mid=='M29' else 'pytabkit'),'Model bundle identity changed')
    prep=joblib.load(workspace/'fitted_preprocessor.joblib')
    X=prep.transform(data[mod.SETS[info]])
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
    restored=loaded_predict(w,mid,data,mm,info)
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
        pp=loaded_predict(path,mid,d,mm,info)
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

def main():
    q=argparse.ArgumentParser(description=__doc__)
    sub=q.add_subparsers(dest='action',required=True)
    sub.add_parser('selftest')
    p=sub.add_parser('prepare');p.add_argument('--project-root',required=True)
    p=sub.add_parser('approve');p.add_argument('--project-root',required=True);p.add_argument('--preflight',required=True);p.add_argument('--approver',required=True);p.add_argument('--confirm',required=True)
    p=sub.add_parser('run');p.add_argument('--project-root',required=True);p.add_argument('--preflight',required=True);p.add_argument('--approval',required=True)
    p=sub.add_parser('audit');p.add_argument('--project-root',required=True);p.add_argument('--run-dir',required=True)
    p=sub.add_parser('scientific-freeze');p.add_argument('--project-root',required=True);p.add_argument('--run-dir',required=True);p.add_argument('--audit-file',required=True);p.add_argument('--approver',required=True);p.add_argument('--confirm',required=True)
    a=q.parse_args()
    if a.action=='selftest':selftest();return
    root=project_root(a.project_root)
    if a.action=='prepare':prepare(root)
    elif a.action=='approve':approve(root,a.preflight,a.approver,a.confirm)
    elif a.action=='run':run_models(root,a.preflight,a.approval)
    elif a.action=='audit':audit(root,a.run_dir)
    elif a.action=='scientific-freeze':scientific_freeze(root,a.run_dir,a.audit_file,a.approver,a.confirm)

if __name__=='__main__': main()
