#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage24B | US auxiliary same-algorithm I7/I10 refits | C-layer only.

ADDED SUPPORTING SUBSTAGE, not part of the original preregistration.
Exactly FOUR NHANES2011-2014 development-only models:
  M24 FT-Transformer x I7, I10; M29 AutoGluon x I7, I10.
Uses the previously frozen Stage13 model_fit/model_predict backend and Stage12
foldwise transform implementation, with the single-entry params and fixed
PSU-disjoint validation policy checked against approved Stage24A US I9 models.

DOES NOT train on US2015-16, US2021-23, KR2024, or other target/evaluation data.
DOES NOT score a target or automatically grant the Stage34 I9 score contract.
No retroactive approval, no modification to Stage17/24/24A/29-34 artifacts.

Commands:
  --mode selftest|inspect|preflight|prepare
  --mode approve|run|audit|freeze|verify-approved --run-id Stage24B_...
  --mode worker --run-id ... --task M24_I7   # INTERNAL, not for routine use

Execution contract: first complete inspect/preflight/prepare; investigator
must separately approve prospective four-model fit. Workspaces append-only:
failed or partial model directories cannot be silently replaced or reported
as completed. Large AutoGluon models are loaded only from SHA-verified local
project files; never load untrusted joblib/pickle material.

NOTE: The uploaded materials did not include the complete Stage24A script,
so actual local source/schema checks in preflight are essential. This code
is not represented as successfully run on the user's Mac until it passes.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import traceback
import types
import unittest
from datetime import datetime, timezone

import numpy as np
import pandas as pd

STAGE = 'Stage24B'
NAME = 'Stage 24B_US_M24_M29_I7_I10_Auxiliary_Refit_and_Freeze.py'
CODE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
QC = Path('14_Quality_Control_and_Audit/Stage24B')
MODELS_BASE = Path('05_Modeling_and_Validation/02_US_Experiments')
STAGE12 = 'Stage 12_Korea_Foldwise_Preprocessing_and_30_Algorithm_Registry.py'
STAGE13 = 'Stage 13_Korea_I5_30_Algorithm_Development.py'
STAGE24A = 'Stage 24A_I9_Sensitivity_Model_Refit_and_Freeze.py'
S10 = 'Stage10_20261116T083038_296643Z'
S12 = 'Stage12_20261116T103638_549956Z'
S24A = 'Stage24A_20261118T133119_982876Z'
S24 = 'Stage24_20261118T121245_246704Z'
DEVELOPMENT = Path('04_Analysis_Ready_Data')/S10/'Development/NHANES_DEVELOPMENT_I10_COMMON.parquet'
TARGET_LABEL = 'Y_HbA1c_ge_5p7_candidate'
EXPECTED_N = 8202
EXPECTED_DEV_SHA = '648bbf03f33454a4f4c8f6b448e59e80368c40841a00166032e028df0c2094db'
# This SHA is already included in the independently approved Korean Stage17 CODE_MAP.
STAGE13_FROZEN_SHA = 'cab9cd8a46f1a081e8b795fdea670b1b30abd1636afdc2987802a2b3f15489a2'
RUN_RE = re.compile(r'^Stage24B_\d{8}T\d{6}_\d{6}Z$')
TASKS = ('M24_I7','M24_I10','M29_I7','M29_I10')
FEATURES = [
    'I5_age_years', 'I5_female', 'I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker',
    'I7_education_3level','I7_hypertension_history','I10_sbp_mmHg',
    'I10_dbp_mmHg','I10_sedentary_min_day'
]
SETS = {'I7': FEATURES[:7], 'I9': FEATURES[:9], 'I10': FEATURES[:10]}
PARAMS = {'M24': {'n_epochs':64}, 'M29': {'time_limit':120}}
PARENT_I9_ALGOS = {'M24':'FT_Transformer', 'M29':'AutoGluon'}
GRADE = 'C_SUPPORT_ONLY_WITH_CAVEATS'
BACKEND_MODULE_NAME = 'stage12_signed_for_stage24b'
LIMITS = [
    'Stage24B is an ADDED investigator-approved C-layer support analysis, not original preregistration and not an official 30-method championship.',
    'Exactly four US2011-2014 same-algorithm I7/I10 support fits; Stage24A signed US I9 model settings are the comparator authority.',
    'Strictly no target-period labels or feature-based model selection; US development common I10 n=8202 is the only fitting data.',
    'M24 pytabkit FT-Transformer uses explicit UNWEIGHTED fitting, a PSU-group-disjoint internal validation split and frozen n_epochs.',
    'M29 AutoGluon receives mean-one development weights via API and PSU-group-disjoint tuning_data, but internal ensemble base-learner weight consumption remains UNVERIFIED.',
    'Internal PSU validation reduces the actual backend fit pool; do not describe every model as a literal 100%-sample training fit.',
    'Identical algorithm IDs and hyperparameters across I7/I9/I10 do not imply identical trained estimators or identical backend weights.',
    'Stage24A I9 is post-original C-layer: I7->I9 and I9->I10 are noncausal input-set comparisons, not the causal effect of sedentary time.',
    'Development in-sample reload checks are not out-of-fold or independent external validation performance.',
    'Stage34 independently audited, label-free scores and its own signed scoring contract remain necessary after Stage24B freeze.',
    'The recorded local yes/no is an investigator declaration, not cryptographic identity authentication.'
]


def need(condition, message):
    if not bool(condition):
        raise RuntimeError('[STAGE24B_BLOCK] ' + str(message))


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):
            h.update(b)
    return h.hexdigest()


def canon(obj):
    return (json.dumps(obj,indent=2,sort_keys=True,ensure_ascii=False,
                       allow_nan=False,default=str)+'\n').encode('utf-8')


def write_bytes_new(path, blob):
    p=Path(path)
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:
        f.write(blob)
    return p


def writej(path,data):
    return write_bytes_new(path,canon(data))


def readj(path):
    p=Path(path)
    need(p.is_file(),'Required JSON missing: '+str(p))
    obj=json.loads(p.read_text(encoding='utf-8-sig'))
    need(isinstance(obj,dict),'JSON object required: '+str(p))
    return obj


def rel(root,p):
    r=Path(root).resolve()
    q=Path(p).resolve()
    need(q.is_relative_to(r),'Path outside project root: '+str(p))
    return q.relative_to(r).as_posix()


def project_root():
    here=Path(__file__).resolve()
    for r in here.parents:
        if (r/CODE/NAME).resolve()==here and (r/MODELS_BASE).is_dir():
            return r
    raise RuntimeError('[STAGE24B_BLOCK] Place the single .py under the existing 13_Code_and_Environment/11_Pipeline_Execution/stages directory')


def active_source(root):
    p=root/CODE/NAME
    need(p.is_file() and p.resolve()==Path(__file__).resolve(),'Stage24B source location mismatch')
    return p


def runpaths(root, runid):
    need(bool(RUN_RE.fullmatch(runid or '')),'Invalid Stage24B run-id')
    return {
        'models': root/MODELS_BASE/(runid+'_US'),
        'plan': root/QC/'Contracts'/runid/'Stage24B_Prospective_Fit_Plan.json',
        'approval': root/QC/'Approvals'/runid/'Stage24B_Prospective_Approval.json',
        'audit': root/QC/'Independent_Audits'/runid/'Stage24B_Independent_Audit.json',
        'freeze': root/QC/'Scientific_Freeze'/runid/'Stage24B_Scientific_Freeze_APPROVED.json'
    }


def signed_parent_locations(root):
    return {
        'manifest24a':root/QC.parent/'Stage24A'/'Contracts'/S24A/'Stage24A_Freeze_Manifest.json',
        'audit24a':root/QC.parent/'Stage24A'/'Independent_Audits'/S24A/'Stage24A_Independent_Audit.json',
        'freeze24a':root/QC.parent/'Stage24A'/'Scientific_Freeze'/S24A/'Stage24A_Scientific_Freeze_APPROVED.json',
        'code24a':root/CODE/STAGE24A,
        'manifest24':root/MODELS_BASE/S24/'Stage24_Manifest.json',
        'code12':root/CODE/STAGE12,
        'code13':root/CODE/STAGE13,
        'dev':root/DEVELOPMENT,
        'stage12_approval':root/'14_Quality_Control_and_Audit/Stage12/Approvals'/S12/'Stage12_Scientific_Freeze_APPROVED.json',
    }


def stage24a_descriptor(root,method):
    return root/MODELS_BASE/(S24A+'_US')/'Models'/method/'Model_Descriptor.json'


def signed_sha_match(root, lookup, path, label):
    need(isinstance(lookup,dict) and len(lookup)>0,label+' digest map absent')
    k=rel(root,path)
    need(k in lookup,label+' not listed in signed output/source hash map: '+k)
    need(lookup[k]==sha(path),label+' SHA mismatch: '+k)


def strict_descriptor(method,d):
    need(d.get('stage')=='Stage24A' and d.get('country')=='US',method+' signed US Stage24A descriptor identity incorrect')
    need(d.get('method_id')==method and d.get('algorithm')==PARENT_I9_ALGOS[method],method+' algorithm identity mismatch')
    need(d.get('features')==SETS['I9'],method+' I9 feature ordering changed')
    need(d.get('frozen_params')==PARAMS[method],method+' frozen M24/M29 hyperparameters changed')
    need(d.get('n_development')==EXPECTED_N,method+' development n changed')
    need(d.get('target_outcomes_accessed') is False,method+' descriptor shows target outcome access')
    need(d.get('predictions_are_only_development_resubstitution') is True,method+' development probe interpretation changed')
    need(d.get('internal_split')==('GROUPED_PSU_EXPLICIT_VAL_IDXS' if method=='M24' else 'GROUPED_PSU_EXPLICIT_TUNING_DATA'),method+' internal PSU split contract changed')
    need(d.get('trained_weight_applied') is (method=='M29'),method+' explicit weight API policy mismatch')
    if method=='M29':
        need(d.get('backend_internal_weight_consumption_verified') is False,'M29 backend training-weight uncertainty suppressed')
    return True


def parent_evidence(root, check_schema=True):
    """Only reads signed JSON, source bytes/hashes and optionally Parquet METADATA.

    Does NOT open participant rows, target features, model pickle, or labels.
    """
    p=signed_parent_locations(root)
    for k,f in p.items():
        need(f.is_file(),'Missing signed source '+k+': '+str(f))
    a=readj(p['manifest24a']);ia=readj(p['audit24a']);f=readj(p['freeze24a'])
    need(a.get('stage')=='Stage24A' and a.get('run_id')==S24A and a.get('supporting_I9_only') is True,'Stage24A wrong frozen manifest')
    need(a.get('parent_US_Stage24')==S24 and a.get('external_target_outcomes_accessed') is False,'Stage24A source lineage / target use changed')
    need(ia.get('stage')=='Stage24A' and ia.get('run_id')==S24A and ia.get('counts')=={'SUCCEEDED':4,'FAILED':0},'Stage24A 4/4 audit absent')
    need(ia.get('manifest_sha256')==sha(p['manifest24a']) and ia.get('verification')=='SOURCE_HASHES_AND_SUCCESSFUL_MODELS_DISK_RELOADED', 'Stage24A independent audit does not bind frozen outputs')
    need(f.get('run_id')==S24A and f.get('stage')=='Stage24A' and f.get('status')=='STAGE24A_SCIENTIFIC_FREEZE_WITH_LIMITS' and f.get('decision')=='yes','Stage24A scientific freeze invalid')
    need(f.get('counts')=={'SUCCEEDED':4,'FAILED':0} and f.get('manifest_sha256')==sha(p['manifest24a']) and f.get('source_code_sha256')==sha(p['code24a']), 'Stage24A freeze hashes invalid')
    need(a.get('source_code_sha256')==sha(p['code24a'])==ia.get('source_code_sha256'),'Stage24A active source SHA drift')
    signed_out=a.get('output_sha256')
    need(isinstance(signed_out,dict),'Stage24A output SHA map missing')
    for m in ('M24','M29'):
        desc=stage24a_descriptor(root,m)
        need(desc.is_file(),'Missing frozen Stage24A US I9 descriptor: '+str(desc))
        signed_sha_match(root,signed_out,desc,'Stage24A '+m+' model descriptor')
        strict_descriptor(m,readj(desc))
    ms=readj(p['manifest24'])
    need(ms.get('stage')=='Stage24' and ms.get('run_id')==S24 and ms.get('common_n')==EXPECTED_N and ms.get('external_target_outcomes_accessed') is False,'Stage24 original development freeze wrong')
    need(ms.get('development_periods')==['2011_2012','2013_2014'],'Stage24 US2011-14 periods differ')
    sm=ms.get('source_sha256')
    signed_sha_match(root,sm,p['dev'],'Stage24 US development cohort')
    need(sha(p['dev'])==EXPECTED_DEV_SHA,'US development cohort SHA differs from frozen expected')
    a12=readj(p['stage12_approval'])
    need(a12.get('stage12_code_sha256')==sha(p['code12']),'Stage12 signed transformer source mismatch')
    need(sha(p['code13'])==STAGE13_FROZEN_SHA,'Stage13 frozen backend source hash mismatch')
    signed24a_sources=a.get('source_sha256',{})
    if rel(root,p['code13']) in signed24a_sources:
        signed_sha_match(root,signed24a_sources,p['code13'],'Stage24A Stage13 fitting backend')
    if rel(root,p['code12']) in signed24a_sources:
        signed_sha_match(root,signed24a_sources,p['code12'],'Stage24A Stage12 transformer backend')
    if check_schema:
        try:
            import pyarrow.parquet as pq
        except ImportError as e:
            raise RuntimeError('[STAGE24B_BLOCK] pyarrow required for metadata-only preflight (no subjects read)') from e
        pf=pq.ParquetFile(p['dev'])
        columns=set(pf.schema_arrow.names)
        required=set(FEATURES)|{'period','participant_id','survey_stratum_key','survey_psu_key','development_weight',TARGET_LABEL}
        need(required.issubset(columns),'US Stage10 dev missing columns: '+str(sorted(required-columns)))
        need(pf.metadata.num_rows==EXPECTED_N,'Stage10 US development sample count not 8202')
    return {
        'parent_stage24a_manifest_sha256':sha(p['manifest24a']),
        'parent_stage24a_audit_sha256':sha(p['audit24a']),
        'parent_stage24a_freeze_sha256':sha(p['freeze24a']),
        'parent_stage24_manifest_sha256':sha(p['manifest24']),
        'stage24a_source_sha256':sha(p['code24a']),
        'stage13_source_sha256':sha(p['code13']),
        'stage12_source_sha256':sha(p['code12']),
        'development_source_sha256':sha(p['dev']),
        'stage24a_model_descriptors':{m:sha(stage24a_descriptor(root,m)) for m in ('M24','M29')},
        'model_methods':list(TASKS),
        'development_n':EXPECTED_N,
        'all_parent_checks':'PASS_METADATA_ONLY_NO_OUTCOME_READ'
    }


def inspect(root):
    p=signed_parent_locations(root)
    print('Stage24B | READ-ONLY inventory; NO participant rows or outcome labels')
    for label,path in p.items():
        print(('[FOUND] ' if path.is_file() else '[MISSING] ')+label+' '+rel(root,path))
    for method in ('M24','M29'):
        desc=stage24a_descriptor(root,method)
        print(('[FOUND] ' if desc.is_file() else '[MISSING] ')+f'US I9 {method} '+rel(root,desc))
        if desc.is_file():
            d=readj(desc)
            print(f'[I9_REFERENCE] {method} algorithm={d.get("algorithm")} frozen_params={d.get("frozen_params")} weight_policy={d.get("weight_policy")}')
    print('[TRAINING_TASKS] '+', '.join(TASKS))
    print('[TRAINING_ONLY] US NHANES 2011-2014 n=8202 | NO Stage25/26/28/29/30/31/32/33/34 target data')
    print('[PENDING] Stage34 requires separate audited label-free target score exports after Stage24B freeze')


def preflight(root):
    active_source(root)
    ev=parent_evidence(root,check_schema=True)
    # No actual label/subject data are read in this step.
    for pkg in ('pytabkit','autogluon.tabular','joblib','scikit-learn','pyarrow'):
        try: version=importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            raise RuntimeError('[STAGE24B_BLOCK] Missing training dependency '+pkg)
        ev.setdefault('environment_versions',{})[pkg]=version
    need(ev['environment_versions']['autogluon.tabular']=='1.6.3',
         'AutoGluon version must match previously frozen audited 1.6.3; no silent backend substitution')
    need(importlib.util.find_spec('pytabkit') is not None,'pytabkit runtime unavailable')
    ev['code_sha256']=sha(root/CODE/NAME)
    print('[STAGE24B_PREFLIGHT_PASS] frozen Stage24A 4/4+Stage24+Stage12+Stage13+US2011-14 schema and SHA checked')
    print('[STAGE24B_ONLY_METADATA] development row values and target outcomes NOT read')
    print('[STAGE24B_C_LAYER] '+GRADE)
    return ev


def prepare(root):
    ev=preflight(root)
    rid='Stage24B_'+stamp()
    z=runpaths(root,rid)
    plan={
        'stage':STAGE,'run_id':rid,'status':'PREPARED_NOT_APPROVED',
        'created_utc':utc(),'source_code_sha256':sha(root/CODE/NAME),
        'parent_evidence':ev,'development_country':'US',
        'development_periods':['2011_2012','2013_2014'],
        'development_n':EXPECTED_N,'development_only':True,
        'tasks':[{'task_id':task,'method_id':task.split('_')[0],
                  'information_set':task.split('_')[1],
                  'features':SETS[task.split('_')[1]],
                  'params':PARAMS[task.split('_')[0]]} for task in TASKS],
        'backend':'SIGNED_STAGE13_MODEL_FIT_AND_STAGE12_FOLDWISE_TRANSFORM',
        'internal_psu_validation':'GROUPED_PSU_20_PERCENT_LABEL_INDEPENDENT_GROUP_SPLIT',
        'no_target_labels_or_frozen_champion_reselection':True,
        'support_only_grade':GRADE,'limitations':LIMITS}
    writej(z['plan'],plan)
    print('[STAGE24B_PREPARED_NOT_APPROVED] '+rid)
    print('[STAGE24B_PLAN] '+rel(root,z['plan']))
    return rid


def verify_plan(root,rid,approval=False,deep=False):
    z=runpaths(root,rid)
    pl=readj(z['plan'])
    need(pl.get('stage')==STAGE and pl.get('run_id')==rid and pl.get('status')=='PREPARED_NOT_APPROVED','Prospective plan missing/invalid')
    need(pl.get('source_code_sha256')==sha(root/CODE/NAME),'Stage24B source changed after plan prepared')
    need(pl.get('development_only') is True and pl.get('no_target_labels_or_frozen_champion_reselection') is True,
         'Research role isolation or winner selection contract modified')
    expected=[{'task_id':task,'method_id':task.split('_')[0],
               'information_set':task.split('_')[1],
               'features':SETS[task.split('_')[1]],'params':PARAMS[task.split('_')[0]]} for task in TASKS]
    need(pl.get('tasks')==expected and pl.get('support_only_grade')==GRADE,'Four-model support roster changed')
    if deep:
        ev=parent_evidence(root,check_schema=True)
        frozen=pl.get('parent_evidence',{})
        for k,v in ev.items():
            need(frozen.get(k)==v,'Parent frozen evidence changed: '+k)
    if approval:
        ap=readj(z['approval'])
        need(ap.get('decision')=='yes' and ap.get('status')=='PROSPECTIVE_APPROVED_WITH_LIMITS'
             and ap.get('plan_sha256')==sha(z['plan'])
             and ap.get('source_code_sha256')==sha(root/CODE/NAME),
             'Formal researcher approval missing or differs from locked plan')
    return pl,z


def ask(question):
    return input(question+' 输入 yes/no：').strip().lower()=='yes'


def approve(root,rid):
    pl,z=verify_plan(root,rid,deep=True)
    need(not z['approval'].exists(),'Approval exists, do not overwrite')
    print('STAGE24B | PROSPECTIVE SCIENTIFIC CONTRACT | C-LAYER SUPPORT ONLY')
    for i,s in enumerate(LIMITS,1):
        print(f'{i}. {s}')
    if not ask('是否独立批准在美国2011–2014开发集拟合4个M24/M29同算法I7/I10辅助模型，并承认全部限制？'):
        print('[STAGE24B_NOT_APPROVED] No development model fitted')
        return
    writej(z['approval'],{
        'stage':STAGE,'run_id':rid,'decision':'yes',
        'status':'PROSPECTIVE_APPROVED_WITH_LIMITS',
        'plan_sha256':sha(z['plan']),
        'source_code_sha256':sha(root/CODE/NAME),
        'created_utc':utc(),'local_yes_no_only':True,'support_grade':GRADE,
        'target_outcomes_not_authorized':True,'limitations':LIMITS})
    print('[STAGE24B_PROSPECTIVE_APPROVED_WITH_LIMITS] '+rid)


def read_development(root):
    """Only called by approved worker/audit, never by inspect/preflight/prepare."""
    parent_evidence(root,check_schema=True)
    cols=['period','participant_id','survey_stratum_key','survey_psu_key',
          'development_weight',TARGET_LABEL]+FEATURES
    d=pd.read_parquet(root/DEVELOPMENT,columns=cols)
    need(len(d)==EXPECTED_N,'Unexpected development sample size')
    need(d['participant_id'].notna().all(),'Missing development participant ID')
    d['period']=d['period'].astype(str).str.replace('-','_',regex=False)
    need(set(d['period'])=={'2011_2012','2013_2014'},'Unexpected US development period')
    d['participant_id']=d['participant_id'].astype('string')
    need(not d.duplicated(['period','participant_id']).any(),'Duplicate US development key')
    need(d[['survey_stratum_key','survey_psu_key']].notna().all().all(),'Missing US development PSU/stratum')
    for field in ['development_weight',TARGET_LABEL]:
        d[field]=pd.to_numeric(d[field],errors='coerce')
    w=d['development_weight'].to_numpy(float)
    y=d[TARGET_LABEL].to_numpy(float)
    need(np.isfinite(w).all() and np.all(w>0),'US development training weights invalid')
    need(np.isfinite(y).all() and set(np.unique(y))=={0.0,1.0},'Development HbA1c label not binary/complete')
    # Local US design group is unique per period and stratum and PSU; same PSU
    # numbers reused in separate survey cycles must not be merged by accident.
    d['group_key']=(d['period'].astype(str)+'||'+d['survey_stratum_key'].astype(str)
                    +'||'+d['survey_psu_key'].astype(str))
    need(d['group_key'].nunique()>=5,'Insufficient development design PSU groups')
    d=d.sort_values(['period','participant_id'],kind='mergesort').reset_index(drop=True)
    return d


def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,str(path))
    need(spec is not None and spec.loader is not None,'Cannot load audited modeling backend: '+str(path))
    mod=importlib.util.module_from_spec(spec)
    sys.modules[name]=mod   # essential: fitted preprocessing class joblib module identity
    try: spec.loader.exec_module(mod)
    except Exception:
        sys.modules.pop(name,None)
        raise
    return mod


def models_backend(root,info):
    # HASHED, vetted source, never an unapproved replacement implementation.
    p=signed_parent_locations(root)
    need(sha(p['code13'])==STAGE13_FROZEN_SHA,'Stage13 source drift')
    stage12=load_module(p['code12'],BACKEND_MODULE_NAME)
    stage13=load_module(p['code13'],'stage13_frozen_for_stage24b')
    need(hasattr(stage12,'FoldwiseTransform') and hasattr(stage13,'model_fit')
         and hasattr(stage13,'model_predict'),'Signed Stage12/13 model_fit API missing')
    mod=types.SimpleNamespace(
        SETS={'I5':SETS[info]},FoldwiseTransform=stage12.FoldwiseTransform,
        BINARY=stage12.BINARY,EDU=stage12.EDU)
    return stage12,stage13,mod


def validated_probability(p,n):
    a=np.asarray(p,dtype=float)
    if a.ndim==2:
        need(a.shape==(n,2),'Non-binary prediction matrix')
        a=a[:,1]
    a=a.reshape(-1)
    need(len(a)==n and np.isfinite(a).all() and (a>=0).all() and (a<=1).all(),
         'Invalid prediction probabilities')
    return a


def proba_fingerprint(p):
    q=np.ascontiguousarray(np.round(validated_probability(p,len(p)),8),dtype='<f8')
    return {
        'development_resubstitution_rounded_8dp_SHA256':hashlib.sha256(q.tobytes()).hexdigest(),
        'development_resubstitution_n':int(len(q)),
        'development_resubstitution_probability_mean':float(q.mean()),
        'development_resubstitution_ONLY_NOT_OOF_OR_EXTERNAL':True
    }


def saved_reload_predict(modeldir,method,info,development,root):
    # Joblib / AutoGluon pickle must only be loaded AFTER signed manifest
    # provenance check, or while verifying our freshly created local bundle.
    import joblib
    _,_,mod=models_backend(root,info)
    prep=joblib.load(modeldir/'Preprocessor.joblib')
    X=prep.transform(development[SETS[info]])
    if method=='M24':
        est=joblib.load(modeldir/'Estimator.joblib')
        raw=est.predict_proba(X)
    else:
        from autogluon.tabular import TabularPredictor
        est=TabularPredictor.load(str(modeldir/'Fit_Workspace'/'autogluon'))
        raw=est.predict_proba(X,as_multiclass=False)
    return validated_probability(raw,len(development))


def fit_one(root,rid,task):
    need(task in TASKS,'Invalid trained task')
    pl,z=verify_plan(root,rid,approval=True,deep=True)
    method,info=task.split('_')
    d=read_development(root)
    _,m13,mod=models_backend(root,info)
    modeldir=z['models']/'Models'/task
    need(not modeldir.exists(),'Existing task workspace cannot be overwritten/retrained: '+task)
    modeldir.mkdir(parents=True,exist_ok=False)
    # No pre-existing model or score is tuned on any target cohort.
    workspace=modeldir/'Fit_Workspace'
    try:
        state=m13.model_fit(mod,method,PARAMS[method],d,workspace,
            {'allow_unweighted':True,'allow_automl_exploratory':True,'allow_pytabkit_wrapper':True})
        split=('GROUPED_PSU_EXPLICIT_VAL_IDXS' if method=='M24' else 'GROUPED_PSU_EXPLICIT_TUNING_DATA')
        need(state.get('internal_split')==split,task+' backend split not approved')
        ev=state.get('internal_validation_evidence')
        need(isinstance(ev,dict) and ev.get('overlap_psu_count')==0,task+' PSU internal validation leakage')
        need(state.get('trained_weight_applied') is (method=='M29'),task+' actual training weight policy differs')
        need(state.get('weight_policy')==('UNWEIGHTED_EXPLICIT' if method=='M24' else 'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED'),
             task+' backend weight policy changed')
        if method=='M29':
            need(state.get('backend_internal_weight_consumption_verified') is False,
                 'Unverified AutoGluon backend weights cannot be promoted to VERIFIED')
        native=m13.model_predict(state,method,d,mod)
        import joblib
        joblib.dump(state['prep'],modeldir/'Preprocessor.joblib')
        if method=='M24':
            joblib.dump(state['model'],modeldir/'Estimator.joblib')
        else:
            need((workspace/'autogluon').is_dir(),'AutoGluon fitted model directory missing')
        reload_p=saved_reload_predict(modeldir,method,info,d,root)
        need(np.max(np.abs(native-reload_p))<=1e-8,task+' deserialization changed probabilities')
        descriptor={
            'stage':STAGE,'run_id':rid,'country':'US',
            'role':'SUPPORTING_C_LAYER_SAME_ALGORITHM_I9_COMPARATOR',
            'algorithm':PARENT_I9_ALGOS[method], 'method_id':method,
            'information_set':info,'features':SETS[info],
            'frozen_params':PARAMS[method],'n_development':len(d),
            'stage24a_us_i9_descriptor_sha256':pl['parent_evidence']['stage24a_model_descriptors'][method],
            'backend_source_stage13_sha256':pl['parent_evidence']['stage13_source_sha256'],
            'preprocessor_source_stage12_sha256':pl['parent_evidence']['stage12_source_sha256'],
            'development_sha256':pl['parent_evidence']['development_source_sha256'],
            'internal_split':state['internal_split'],
            'internal_validation_evidence':ev,
            'trained_weight_applied':state['trained_weight_applied'],
            'backend_internal_weight_consumption_verified':state.get('backend_internal_weight_consumption_verified'),
            'weight_policy':state['weight_policy'],
            'development_probe':proba_fingerprint(reload_p),
            'predictions_are_only_development_resubstitution':True,
            'target_outcomes_accessed':False,'model_selection_performed':False,
            'support_grade':GRADE,'model_pickle_must_be_hash_verified_before_external_loading':True
        }
        writej(modeldir/'Model_Descriptor.json',descriptor)
        writej(modeldir/'Fit_Complete.json',{
            'stage':STAGE,'run_id':rid,'task':task,
            'descriptor_sha256':sha(modeldir/'Model_Descriptor.json'),
            'status':'SUCCESS_AND_DISK_RELOAD_VERIFIED',
            'development_only':True,'time_utc':utc()})
        print('[STAGE24B_TASK_SUCCESS] '+task+' reloaded development-only, no target labels',flush=True)
    except Exception:
        # Retain all partial files. Never label a failed fit as successful.
        writej(modeldir/'Task_Failure.json',{
            'stage':STAGE,'run_id':rid,'task':task,'status':'FAILED_PRESERVED',
            'error':traceback.format_exc()[-12000:],'time_utc':utc()})
        raise


def run(root,rid):
    pl,z=verify_plan(root,rid,approval=True,deep=True)
    need(not (z['models']/'Stage24B_Freeze_Manifest.json').exists(),'Already completed; no duplicate training')
    z['models'].mkdir(parents=True,exist_ok=True)
    logdir=z['models']/'Worker_Logs';logdir.mkdir(exist_ok=True)
    for task in TASKS:
        modeldir=z['models']/'Models'/task
        good=modeldir/'Fit_Complete.json'
        need(not (modeldir/'Task_Failure.json').exists(),task+' previously failed; preserve failure and prepare a new approved run')
        if good.is_file():
            print('[STAGE24B_ALREADY_SUCCESSFUL_NOT_RETRAINED]',task)
            continue
        need(not modeldir.exists(),task+' partial folder exists; refuse unapproved rerun')
        log=logdir/(task+'.log')
        need(not log.exists(),'Worker log already exists '+task)
        cmd=[sys.executable,'-u',str(root/CODE/NAME),'--mode','worker','--run-id',rid,'--task',task]
        env=os.environ.copy()
        env.update({'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1',
                    'VECLIB_MAXIMUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1',
                    'TOKENIZERS_PARALLELISM':'false'})
        print('[STAGE24B_FIT_START] '+task,flush=True)
        with log.open('x',encoding='utf-8') as f:
            result=subprocess.run(cmd,cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT,check=False)
        if result.returncode!=0:
            print('[STAGE24B_FIT_FAILED_PRESERVED]',task,'log=',rel(root,log),flush=True)
            raise RuntimeError('[STAGE24B_BLOCK] Worker failed; inspect log; preserve partial output and frozen parents')
        need(good.is_file(),'Worker exited but signed Fit_Complete absent: '+task)
        print('[STAGE24B_TASK_DONE] '+task,flush=True)
    entries={}
    for task in TASKS:
        modeldir=z['models']/'Models'/task
        good=readj(modeldir/'Fit_Complete.json')
        need(good.get('status')=='SUCCESS_AND_DISK_RELOAD_VERIFIED' and good.get('task')==task,'Worker success not verified '+task)
        desc=modeldir/'Model_Descriptor.json'
        need(good.get('descriptor_sha256')==sha(desc), 'Worker descriptor hash changed')
        entries[task]=readj(desc)
    need(len(entries)==4,'All 4 support models must succeed')
    files=sorted(f for f in z['models'].rglob('*') if f.is_file() and f.name!='Stage24B_Freeze_Manifest.json')
    need(len(files)>8,'Model outputs suspiciously incomplete')
    manifest={
        'stage':STAGE,'run_id':rid,'status':'RUN_COMPLETE_AUDIT_PENDING',
        'country':'US','development_periods':['2011_2012','2013_2014'],
        'development_n':EXPECTED_N,'counts':{'SUCCEEDED':4,'FAILED':0},
        'tasks':list(TASKS),'plan_sha256':sha(z['plan']),
        'approval_sha256':sha(z['approval']),
        'source_code_sha256':sha(root/CODE/NAME),
        'parent_evidence':pl['parent_evidence'],
        'output_sha256':{rel(root,p):sha(p) for p in files},
        'development_only':True,'target_outcomes_accessed':False,
        'support_grade':GRADE,'time_utc':utc(), 'limitations':LIMITS}
    writej(z['models']/'Stage24B_Freeze_Manifest.json',manifest)
    print('[STAGE24B_RUN_COMPLETE_AUDIT_PENDING] '+rid)
    print('[STAGE24B_SCIENCE_CAVEAT] development probes are RESUBSTITUTION ONLY; model fit-group may exclude internal PSU holdout')


def audit(root,rid):
    pl,z=verify_plan(root,rid,approval=True,deep=True)
    mf=z['models']/'Stage24B_Freeze_Manifest.json'
    m=readj(mf)
    need(m.get('stage')==STAGE and m.get('run_id')==rid and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING','Stage24B full run incomplete')
    need(m.get('counts')=={'SUCCEEDED':4,'FAILED':0} and m.get('tasks')==list(TASKS),'Expected 4/4 model success')
    need(m.get('plan_sha256')==sha(z['plan']) and m.get('approval_sha256')==sha(z['approval']),
         'Stage24B approval provenance changed')
    need(m.get('source_code_sha256')==sha(root/CODE/NAME),'Stage24B code changed since training')
    need(m.get('parent_evidence')==pl['parent_evidence'],'Upstream signed evidence changed')
    need(m.get('development_n')==EXPECTED_N and m.get('target_outcomes_accessed') is False,'Data role contract drift')
    outputs=m.get('output_sha256')
    need(isinstance(outputs,dict) and outputs,'Missing sealed outputs')
    actual={rel(root,p):sha(p) for p in z['models'].rglob('*') if p.is_file() and p!=mf}
    need(actual==outputs,'Any auxiliary artifact changed, added or removed after run')
    d=read_development(root)  # approved development data ONLY, no target
    proofs={}
    for task in TASKS:
        method,info=task.split('_')
        md=z['models']/'Models'/task
        desc=readj(md/'Model_Descriptor.json')
        status=readj(md/'Fit_Complete.json')
        need(status.get('descriptor_sha256')==sha(md/'Model_Descriptor.json') and
             status.get('status')=='SUCCESS_AND_DISK_RELOAD_VERIFIED','Fit descriptor not sealed')
        need(desc.get('stage')==STAGE and desc.get('run_id')==rid and desc.get('country')=='US'
             and desc.get('method_id')==method and desc.get('information_set')==info
             and desc.get('features')==SETS[info] and desc.get('frozen_params')==PARAMS[method],
             'Auxiliary model/feature/parameter identity mismatch '+task)
        need(desc.get('internal_split')==('GROUPED_PSU_EXPLICIT_VAL_IDXS' if method=='M24' else 'GROUPED_PSU_EXPLICIT_TUNING_DATA'),
             'Unapproved internal PSU split '+task)
        need(desc.get('internal_validation_evidence',{}).get('overlap_psu_count')==0,'Internal validation PSU overlap '+task)
        need(desc.get('trained_weight_applied') is (method=='M29') and desc.get('target_outcomes_accessed') is False,
             'Weight/target use flags invalid '+task)
        if method=='M29':
            need(desc.get('backend_internal_weight_consumption_verified') is False,'M29 unverifiable weight limitation removed')
        pred=saved_reload_predict(md,method,info,d,root)
        proof=proba_fingerprint(pred)
        need(desc.get('development_probe')==proof,'Fresh independent model reload differs from original development probe '+task)
        proofs[task]={'descriptor_sha256':sha(md/'Model_Descriptor.json'),
                      'development_fingerprint':proof['development_resubstitution_rounded_8dp_SHA256'],
                      'reload_probe_match':True}
    report={
        'stage':STAGE,'run_id':rid,'status':'INDEPENDENT_AUDIT_PASS',
        'manifest_sha256':sha(mf),'source_code_sha256':sha(root/CODE/NAME),
        'development_n':EXPECTED_N,'counts':{'SUCCEEDED':4,'FAILED':0},
        'output_hashes_recomputed':True,
        'disk_model_reload_all_four_probes_match':True,
        'independent_target_outcomes_read':False,
        'model_refits_performed_during_audit':False,
        'proofs':proofs,'support_grade':GRADE,'limitations':LIMITS}
    if z['audit'].is_file():
        need(readj(z['audit'])==report,'Existing audit statement changed')
    else:
        writej(z['audit'],report)
    print('[STAGE24B_INDEPENDENT_AUDIT_PASS] 4/4 development-only refits, all files SHA-256, disk reload replay')
    return report


def freeze(root,rid):
    audit(root,rid)
    z=runpaths(root,rid)
    need(not z['freeze'].exists(),'Scientific freeze already exists')
    print('STAGE24B SCIENTIFIC REVIEW: US2011-2014 development-only | M24/M29 I7/I10 | C-LAYER SUPPORT')
    for i,s in enumerate(LIMITS,1):
        print(f'{i}. {s}')
    if not ask('是否批准四个模型均已独立审计且C层限制全部保留，并进行科研冻结？'):
        print('[STAGE24B_SCIENTIFIC_FREEZE_DECLINED]')
        return
    mf=z['models']/'Stage24B_Freeze_Manifest.json'
    writej(z['freeze'],{
        'stage':STAGE,'run_id':rid,'status':'STAGE24B_SCIENTIFIC_FREEZE_WITH_LIMITS',
        'decision':'yes','manifest_sha256':sha(mf),
        'audit_sha256':sha(z['audit']),
        'approval_sha256':sha(z['approval']),
        'source_code_sha256':sha(root/CODE/NAME),
        'counts':{'SUCCEEDED':4,'FAILED':0},
        'target_outcomes_accessed':False,'support_grade':GRADE,
        'limitations':LIMITS,'local_yes_no_only':True,'approved_utc':utc()})
    print('[STAGE24B_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS] '+rid)


def verify_approved(root,rid):
    z=runpaths(root,rid)
    au=audit(root,rid)
    f=readj(z['freeze'])
    need(f.get('status')=='STAGE24B_SCIENTIFIC_FREEZE_WITH_LIMITS'
         and f.get('decision')=='yes' and f.get('support_grade')==GRADE,
         'Stage24B scientific freeze not valid')
    need(f.get('counts')=={'SUCCEEDED':4,'FAILED':0} and f.get('target_outcomes_accessed') is False,
         'Stage24B frozen science status changed')
    need(f.get('manifest_sha256')==sha(z['models']/'Stage24B_Freeze_Manifest.json')
         and f.get('audit_sha256')==sha(z['audit'])
         and f.get('approval_sha256')==sha(z['approval'])
         and f.get('source_code_sha256')==sha(root/CODE/NAME),
         'Stage24B freeze source/manifest/audit/approval hashes changed')
    print('[VERIFIED_STAGE24B_SCIENTIFIC_FREEZE_WITH_C_LAYER_LIMITS] '+rid)
    print('[NEXT] Separate Stage34 label-free target scoring and audited SHA-256 scoring contract; do not claim Stage34 preflight yet')


class SyntheticTests(unittest.TestCase):
    def test_four_tasks(self):
        self.assertEqual(TASKS,('M24_I7','M24_I10','M29_I7','M29_I10'))
    def test_nested_features(self):
        self.assertEqual(SETS['I7'],FEATURES[:7]);self.assertEqual(SETS['I9'],FEATURES[:9]);self.assertEqual(SETS['I10'],FEATURES)
    def test_sedentary_not_in_i9(self):
        self.assertNotIn('I10_sedentary_min_day',SETS['I9'])
    def test_i9_plus_sedentary_i10(self):
        self.assertEqual(SETS['I9']+['I10_sedentary_min_day'],SETS['I10'])
    def test_fixed_algorithms(self):
        self.assertEqual(PARENT_I9_ALGOS,{'M24':'FT_Transformer','M29':'AutoGluon'})
    def test_fixed_params(self):
        self.assertEqual(PARAMS,{'M24':{'n_epochs':64},'M29':{'time_limit':120}})
    def test_c_support_grade(self):
        self.assertEqual(GRADE,'C_SUPPORT_ONLY_WITH_CAVEATS')
    def test_no_eval_feature_paths(self):
        self.assertTrue('NHANES_DEVELOPMENT_I10_COMMON.parquet' in str(DEVELOPMENT))
        self.assertNotIn('KR2024',str(DEVELOPMENT))
    def test_run_id(self):
        self.assertTrue(RUN_RE.fullmatch('Stage24B_20261120T000000_000001Z'))
        self.assertIsNone(RUN_RE.fullmatch('../Stage24B_20261120T000000_000001Z'))
    def test_local_approval_not_authentication(self):
        self.assertIn('not cryptographic identity',LIMITS[-1])
    def test_read_preflight_no_label_read(self):
        import inspect
        s=inspect.getsource(parent_evidence)
        self.assertNotIn('pd.read_parquet(',s)
    def test_no_unapproved_target_scoring(self):
        import inspect
        s=inspect.getsource(fit_one)
        self.assertNotIn('US2021_2023',s)
        self.assertNotIn('KR2024',s)
    def test_bad_descriptor_fails(self):
        d=dict(stage='Stage24A',country='US',method_id='M24',algorithm='FT_Transformer',features=SETS['I9'],frozen_params=PARAMS['M24'],n_development=EXPECTED_N,
               target_outcomes_accessed=False,predictions_are_only_development_resubstitution=True,
               internal_split='GROUPED_PSU_EXPLICIT_VAL_IDXS',trained_weight_applied=False)
        self.assertTrue(strict_descriptor('M24',d))
        d['frozen_params']={'n_epochs':65}
        with self.assertRaises(RuntimeError): strict_descriptor('M24',d)
    def test_bad_probability_fails(self):
        with self.assertRaises(RuntimeError):validated_probability([0.2,1.5],2)
    def test_probability_fingerprint_stable(self):
        x=proba_fingerprint(np.array([.125,.333333333333333,1.0]))
        self.assertEqual(x,proba_fingerprint(np.array([.125,.333333333333333,1.0])))
    def test_invalid_group_psu_requires_period(self):
        self.assertIn('d[\'period\'].astype(str)',inspect_source(read_development))
    def test_no_staged_retraining_in_audit(self):
        self.assertNotIn('m13.model_fit(',inspect_source(audit))
    def test_model_reload_is_development_only(self):
        self.assertIn('development',inspect_source(saved_reload_predict))
    def test_no_freeze_without_audit(self):
        self.assertIn('audit(root,rid)',inspect_source(freeze))
    def test_immutable_write(self):
        import inspect
        self.assertIn("open('xb')",inspect.getsource(write_bytes_new))


def inspect_source(func):
    import inspect
    return inspect.getsource(func)


def selftest():
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(SyntheticTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    need(result.wasSuccessful(),'synthetic selftest failed')
    print(f'[STAGE24B_SELFTEST_PASS] {result.testsRun} synthetic tests; NO real data/models accessed')


def main():
    ap=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--mode',required=True,
       choices=['selftest','inspect','preflight','prepare','approve','run','worker','audit','freeze','verify-approved'])
    ap.add_argument('--run-id')
    ap.add_argument('--task',choices=TASKS)
    args=ap.parse_args()
    if args.mode=='selftest':selftest();return
    root=project_root()
    if args.mode=='inspect':inspect(root);return
    if args.mode=='preflight':preflight(root);return
    if args.mode=='prepare':prepare(root);return
    need(bool(args.run_id),'Stage24B --run-id required for approval/execution/audit/freeze')
    if args.mode=='approve':approve(root,args.run_id)
    elif args.mode=='run':run(root,args.run_id)
    elif args.mode=='worker':
        need(bool(args.task),'Internal worker task missing')
        fit_one(root,args.run_id,args.task)
    elif args.mode=='audit':audit(root,args.run_id)
    elif args.mode=='freeze':freeze(root,args.run_id)
    elif args.mode=='verify-approved':verify_approved(root,args.run_id)


if __name__=='__main__':
    try:
        main()
    except Exception as e:
        print('[STAGE24B_STOP]',str(e),file=sys.stderr)
        sys.exit(2)
