#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage38B | Integrated three-predictor champion refit & exploratory evaluation.

ONE official entry point, independent of Stage25-39. Six frozen strategy identities;
no 30-model reselection. Three features: age, BMI, waist. Sequential modes:
 selftest -> inspect -> prepare -> approve -> fit -> audit-fit -> seal-models
 -> evaluate -> audit -> freeze -> verify-approved

First two JSON preflights produced by earlier helper scripts are *inputs*, not
runtime scripts. This entry point re-verifies their provenance itself.
No outputs or data are uploaded. Restricted model files remain LOCAL.

C-layer POST-HOC. Never implies confirmation, noninferiority or causality.
Results currently DESIGN-DESCRIPTIVE: no fabricated confidence intervals / P.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
import subprocess
import traceback
from datetime import datetime, timezone
from pathlib import Path

STAGE = 'Stage38B'
RELEASE = 'Stage38B_20261121_FRESH_ISOLATED_COHORT_LOADING_R3'
NAME = 'Stage 38B_Three_Predictor_Champion_Refit_and_Evaluation.py'
CODEDIR = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
QC = Path('14_Quality_Control_and_Audit/Stage38B')
RESULT = Path('07_Statistical_Results/Stage38B')
MODELS = Path('05_Modeling_and_Validation/Stage38B')
STAGE10 = Path('04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z')
EXPECTED_STAGE10_SHA = 'e9f393b174eafeb7034a53d311ede7297b6dd47b1586003275949a66fa9fcd99'
Y = 'Y_HbA1c_ge_5p7_candidate'
KEYS = ['period', 'participant_id']
FEATURES = ['I5_age_years','I5_bmi_kg_m2','I5_waist_cm']
RUNPAT = re.compile(r'^Stage38B_\d{8}T\d{6}_\d{6}Z$')
SEED = 20261121
CAPACITY = 0.20
# Stage17 signed recovery used the same controlled environment for isolated workers.
# Set these BEFORE any numpy/torch/AutoGluon native library loads in child Python.
ISOLATED_ENV = {
    'OMP_NUM_THREADS': '1',
    'OPENBLAS_NUM_THREADS': '1',
    'MKL_NUM_THREADS': '1',
    'VECLIB_MAXIMUM_THREADS': '1',
    'NUMEXPR_NUM_THREADS': '1',
    'TOKENIZERS_PARALLELISM': 'false',
}
PRE_1 = 'Stage38B_第1步只读预检结果.json'
PRE_2 = 'Stage38B_第2步数据结构与来源哈希核验.json'
SCRIPT_SOURCES = {
    'stage12':('Stage 12_Korea_Foldwise_Preprocessing_and_30_Algorithm_Registry.py','03ffad69d8dc437ee227b22a51eaa8fdf186d742d0584245e77af819d965dc76'),
    'stage13':('Stage 13_Korea_I5_30_Algorithm_Development.py','cab9cd8a46f1a081e8b795fdea670b1b30abd1636afdc2987802a2b3f15489a2'),
    'stage14':('Stage 14_Korea_I7_30_Algorithm_Development.py','65924ff1fb8a8b865ecf44dee875eeaf4195afa1b5f95563531fa596a3c7ef3c'),
    'stage15':('Stage 15_Korea_I10_30_Algorithm_Development.py','66060191f5a686a92b14da88d9d75b56b8bd1e67c3edd49c4905f243c5c23bdc'),
    'stage17':('Stage17_Recovery_Integrated/Stage 17_Korea_Champion_and_Bridge_Full_Refit.py','ecac030deeeca41b9c5d4462d8aef5c3e77786d798c322ac1bc5e6344292fc9d'),
    'stage19':('Stage 19_US_Foldwise_Preprocessing_30_Methods_and_Eligibility.py','1f5fee287ce21af8307a0d8a3c9576b24c5aceae9ad320ddb20ffd64388ccf55'),
    'stage24':('Stage 24_US_Champion_Bridge_Refit_and_Transfer_Update_Freeze.py','9a4e6ef3f0d11100f76a045d1177dfade0cc0d562c5b2d981547120bcbfcaef2'),
    'stage30':('Stage 30_US_to_KR_Direct_Transfer_M0.py','f37037a4404d8032e6cdde9bca756eb3d7017ad5f127e01604c1c08ef760ebb9'),
    'stage31':('Stage 31_KR_to_US_Direct_Transfer_M0.py','a06169e7b9ea464853ace05c210f6f6b8f908c39b9f8bb51e2621effb7da5313'),
    'stage35':('Stage 35_Risk_Stratification_and_Clinical_Utility.py','b2719b8e8bb37d30a612407030cd09e427ff3c29583a368baea0cc59247fab7c'),
}
TASKS = (
    ('KR_I3_M29_FROM_S5','S5_KR','KR','I5','M29',{'time_limit':120},'stage13'),
    ('KR_I3_M24_FROM_S7','S7_KR','KR','I7','M24',{'n_epochs':64},'stage14'),
    ('KR_I3_M29_FROM_S10','S10_KR','KR','I10','M29',{'time_limit':120},'stage15'),
    ('US_I3_M03_FROM_S5','S5_US','US','I5','M03',{'C':0.1,'l1_ratio':0.5,'penalty':'elasticnet','solver':'saga'},None),
    ('US_I3_M03_FROM_S7','S7_US','US','I7','M03',{'C':0.1,'l1_ratio':0.5,'penalty':'elasticnet','solver':'saga'},None),
    ('US_I3_M03_FROM_S10','S10_US','US','I10','M03',{'C':0.1,'l1_ratio':0.5,'penalty':'elasticnet','solver':'saga'},None),
)
TARGETS = {
    'KR2024':('KR',4369,None),
    'US2015_2016':('US',3993,'Analysis_NHANES_2015_2016.parquet'),
    'US2017_Mar2020':('US',5887,'Analysis_NHANES_2017_March2020.parquet'),
    'US2021_2023':('US',4572,'Analysis_NHANES_2021_2023.parquet'),
}
# Bind exactly one historical target source for each period; KR features come
# from the audited Stage30 replay, US2021-23 from audited Stage31 replay.
LIMITS = [
  'POST_HOC_C_ONLY: model inputs selected after earlier full-F4 SHAP and target outcomes were seen',
  'NO_30_MODEL_RESELECTION: six old strategy algorithm identities retained, fitted anew with I3 only',
  'KR M29: weight forwarded but backend consumption unverified; KR M24 explicitly trained unweighted',
  'SAME_HYPERPARAMETERS_NOT_SAME_MODEL: all six I3 refits kept separate until exact equivalence proven',
  'EXPECTED_Y: concurrent HbA1c >=5.7%; neither future incidence nor clinical diagnosis',
  'COHORT: paired same F4 subjects and same legal evaluation weights for comparator and I3',
  'DESIGN_DESCRIPTIVE: new comparisons have no approved survey-design CI or P values',
  'AUDIT_LIMIT: same-code deterministic rescore is not independent survey-statistical implementation',
  'PPV20: exactly 20% total survey weight allocated by symmetric fractional ties; not individual booking policy',
  'NO_ACCURACY_OPTIMIZATION: Accuracy fixed p>=0.5 and never threshold-tuned on targets',
  'NO_I3_WIDER_COVERAGE_CLAIM: non-F4 target Y eligibility remains unverified and is not inferred',
  'NO_MODIFICATION: old Stage25/38/38A/39 frozen results and their champion models untouched',
  'LOCAL_PRIVATE_ONLY: trained artifacts may include licensed/individual-derived backend assets; never upload',
]

class StageGate(RuntimeError): pass

def need(x,msg):
    if not bool(x):raise StageGate('[STAGE38B_BLOCK] '+str(msg))

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(4<<20),b''):h.update(chunk)
    return h.hexdigest()

def data_bytes(obj):
    return (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode('utf-8')

def jload(p):
    need(Path(p).is_file(),'Missing JSON '+str(p))
    val=json.loads(Path(p).read_text(encoding='utf-8-sig'))
    need(isinstance(val,dict),'Expected JSON object '+str(p))
    return val

def once(p,payload):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(payload)

def wj(p,obj):once(p,data_bytes(obj))

def csv_bytes(rows,columns):
    import csv,io
    stream=io.StringIO(newline='')
    w=csv.DictWriter(stream,fieldnames=columns,lineterminator='\n',extrasaction='ignore')
    w.writeheader()
    for row in rows:w.writerow({k:row.get(k,'') for k in columns})
    return stream.getvalue().encode('utf-8-sig')

def relative(root,p):
    root=root.resolve();p=Path(p).resolve()
    need(p.is_relative_to(root),'Outside project '+str(p))
    return p.relative_to(root).as_posix()

def safe(root,rel):
    rel=Path(rel)
    need(not rel.is_absolute() and '..' not in rel.parts,'Unsafe source path '+str(rel))
    p=(root/rel).resolve()
    need(p.is_relative_to(root) and p.is_file() and not (root/rel).is_symlink(),'Missing/unsafe source '+str(rel))
    return p

def now():return datetime.now(timezone.utc).isoformat()
def runid():return 'Stage38B_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')

def paths(root,rid):
    need(RUNPAT.fullmatch(rid or ''),'Invalid Stage38B run ID')
    return {
        'plan':root/QC/'Contracts'/rid/'Stage38B_Study_Contract.json',
        'approval':root/QC/'Approvals'/rid/'Stage38B_Researcher_Approval.json',
        'modeldir':root/MODELS/rid,
        'model_manifest':root/MODELS/rid/'Stage38B_Model_Manifest.json',
        'fit_audit':root/QC/'Independent_Audits'/rid/'Stage38B_Model_Replay_Audit.json',
        'model_freeze':root/QC/'Model_Freeze'/rid/'Stage38B_Model_Freeze_APPROVED.json',
        'target_approval':root/QC/'Approvals'/rid/'Stage38B_Target_Outcome_Access_APPROVED.json',
        'results':root/RESULT/rid,
        'out_manifest':root/RESULT/rid/'Stage38B_Result_Manifest.json',
        'audit':root/QC/'Independent_Audits'/rid/'Stage38B_Independent_Result_Audit.json',
        'freeze':root/QC/'Scientific_Freeze'/rid/'Stage38B_Scientific_Freeze_APPROVED.json',
    }

def src(root,which):
    name,codehash=SCRIPT_SOURCES[which]
    p=safe(root,CODEDIR/name)
    if codehash:need(sha(p)==codehash,'Reviewed original code hash differs: '+name)
    return p

def load_mod(p,alias):
    # Only source code from provenance-verified local research project.
    spec=importlib.util.spec_from_file_location(alias,str(p))
    need(spec is not None and spec.loader is not None,'Cannot import source '+str(p))
    mod=importlib.util.module_from_spec(spec)
    sys.modules[alias]=mod
    spec.loader.exec_module(mod)
    return mod

def get_pre(root,filename,provided=None):
    attempts=([Path(provided)] if provided else [])+[
        root/QC/'Preflight'/filename,Path.home()/'Downloads'/filename]
    for p in attempts:
        if p.is_file():return p
    raise StageGate('[STAGE38B_BLOCK] Missing earlier preflight JSON '+filename+'; supply --preflight1/2')

def metadata_gate(root,p1,p2):
    """Always recheck exact Stage10/manifests/code; never trust a PASS string."""
    a,b=jload(p1),jload(p2)
    need(a.get('status')=='PASS_SOURCE_CONTRACTS_FOUND','Step1 failed')
    need(b.get('status')=='DEVELOPMENT_SCHEMA_AND_SOURCE_GATE_PASS__NO_TRAINING_AUTHORIZED','Step2 failed')
    need(b.get('previous_preflight_sha256')==sha(p1),'Step1->Step2 hash link broken')
    need(a.get('planned_input_features')==FEATURES and b.get('proposed_three_features')==FEATURES,'I3 feature drift')
    need(a.get('outcome_definition')=='CONCURRENT_HBA1C_GE_5_7_PERCENT','Unexpected outcome')
    need(b.get('issues')==[] and b.get('training_authorized') is False,'Step2 reported training/issue')
    need(b.get('group_reuse_approved') is False,'Step2 reuse unexpectedly approved')
    need(b.get('source_runs')=={'KR':'Stage17_20261117T114840580832Z','US':'Stage24_20261118T121245_246704Z'},'Champion parent drift')
    need(sha(safe(root,STAGE10/'Stage10_Manifest.json'))==EXPECTED_STAGE10_SHA==b.get('stage10_manifest_sha256'),'Stage10 manifest changed')
    manifest=jload(root/STAGE10/'Stage10_Manifest.json')
    snapshot={}
    def record(p,expected=None):
        need(p.is_file(),'Missing '+str(p))
        digest=sha(p)
        if expected:need(digest==expected,'SHA mismatch '+str(p))
        snapshot[relative(root,p)]=digest
    record(root/STAGE10/'Stage10_Manifest.json',EXPECTED_STAGE10_SHA)
    for entry in b.get('source_metadata_matches',[]):
        need(entry['match'] is True,'Invalid source hash declaration')
        record(safe(root,entry['relative_path']),entry['sha256'])
    need(len(b.get('source_metadata_matches',[]))==11,'Expected 11 prior champion documents')
    for entry in b.get('model_source_matches',[]):
        record(safe(root,entry['file']),entry['observed_code_sha256'])
        if entry.get('expected_code_sha256'):
            need(entry['expected_code_sha256']==entry['observed_code_sha256'] and entry['match'] is True,'Original signed code mismatch')
    need(len(b.get('model_source_matches',[]))==4,'Expected 4 model source codes')
    for key in ('stage12','stage13','stage14','stage15','stage17','stage19','stage24','stage30','stage31','stage35'):
        record(src(root,key),SCRIPT_SOURCES[key][1])
    d=b.get('development_datasets',[])
    need(len(d)==2 and {r['country'] for r in d}=={'KR','US'},'Need KR and US development sources')
    for entry in d:
        need(entry.get('schema_only_no_rows_read') is True and entry.get('required_columns_all_found') is True,'Development schema rejected')
        p=safe(root,entry['relative_path'])
        record(p,entry['expected_hash_from_stage10_manifest'])
        need(manifest.get('outputs',{}).get(relative(root,p))==sha(p),'Development data not Stage10 signed')
        need(entry['rows_from_footer']==(8243 if entry['country']=='KR' else 8202),'Unexpected development count')
    need(len(set(snapshot))==len(snapshot),'Repeated source key unexpectedly overwritten')
    return {'preflight1_sha256':sha(p1),'preflight2_sha256':sha(p2),
            'inputs_sha256':dict(sorted(snapshot.items())),
            'development_files':{e['country']:e['relative_path'] for e in d}}

def policy():
    return {
        'release':RELEASE,
        'features':FEATURES,'endpoint':Y,'cohort':'SIGNED_STAGE10_DEVELOPMENT_I10_COMMON',
        'country_development':{'KR':'2022_2023','US':'2011_2014'},
        'tasks':[{'id':r[0],'original':r[1],'country':r[2], 'original_information_set':r[3],
                  'method_id':r[4],'params':r[5], 'backend_code_key':r[6]} for r in TASKS],
        'original_approach':'REUSE_CHAMPION_ALGORITHM_AND_FIXED_PARAMETERS__RETRAIN_ONLY_3_INPUTS',
        'model_reuse':'NOT_APPROVED__ALL_SIX_TASK_IDENTITIES_REMAIN_SEPARATE',
        'runtime_recovery':'SIX_ISOLATED_WORKER_PROCESSES_COUNTRY_SPECIFIC_DEVELOPMENT_LOAD',
        'signed_stage17_recovery_thread_env':ISOLATED_ENV,
        'evaluation_targets':list(TARGETS),'evaluation_original_comparator':'SAME_ORIGINAL_S5_S7_S10_ID',
        'same_F4':True,'fixed_probability_threshold':0.5,
        'topk_capacity':CAPACITY,'topk_ties':'FRACTIONAL_SYMMETRIC_EXACT_WEIGHTED_CAPACITY',
        'primary_exploratory_metric':'DELTA_PPV20_I3_MINUS_ORIGINAL',
        'key_exploratory_metric':'DELTA_BRIER_ORIGINAL_MINUS_I3',
        'survey_inference':'DESCRIPTIVE_ONLY_NO_DESIGN_BASED_CI_NO_P',
        'audit_scope':'DETERMINISTIC_SAME_IMPLEMENTATION_REGENERATION_NOT_INDEPENDENT_STATISTICAL_IMPLEMENTATION',
        'assessment_grade':'POST_HOC_C_SUPPORT_ONLY_WITH_CAVEATS',
        'hypothesis_direction_not_guaranteed':True,
        'no_training_using_target_outcomes':True,
        'limitations':LIMITS,
    }

def inspect(root,p1,p2):
    evidence=metadata_gate(root,p1,p2)
    print('[STAGE38B_6_CHAMPION_SOURCES_VERIFIED]')
    print('[STAGE38B_DEV_KR_8243_US_8202_HASH_VERIFIED]')
    print('[STAGE38B_THREE_PREDICTORS]',','.join(FEATURES))
    print('[STAGE38B_NO_MODEL_TRAINING_NO_TARGET_OUTCOME_ACCESS]')
    return evidence

def prepare(root,p1,p2):
    provenance=inspect(root,p1,p2)
    rid=runid();p=paths(root,rid)
    plan={'stage':STAGE,'release':RELEASE,'run_id':rid,'created_utc':now(),
          'status':'PREPARED_NOT_APPROVED','source_code_sha256':sha(Path(__file__)),
          'original_development_provenance':provenance,
          'policy':policy(),'researcher_approval_needed':True,
          'model_training_ever_performed':False,'target_outcome_values_accessed':False}
    wj(p['plan'],plan)
    print('[STAGE38B_PREPARED_NOT_APPROVED]',rid)
    print('[STAGE38B_CONTRACT]',relative(root,p['plan']))
    return rid

def contract(root,rid,approved=False):
    p=paths(root,rid);c=jload(p['plan'])
    need(c.get('stage')==STAGE and c.get('release')==RELEASE and c.get('run_id')==rid and c.get('status')=='PREPARED_NOT_APPROVED','Invalid contract or release')
    need(c.get('source_code_sha256')==sha(Path(__file__)),'Stage38B main source changed after prepare')
    need(c.get('policy')==policy(),'Research policy changed after prepare')
    for path,codehash in c['original_development_provenance']['inputs_sha256'].items():
        need(sha(safe(root,path))==codehash,'Frozen upstream drift '+path)
    if approved:
        a=jload(p['approval'])
        need(a.get('run_id')==rid and a.get('decision')=='yes' and
             a.get('contract_sha256')==sha(p['plan']) and a.get('source_code_sha256')==sha(Path(__file__)),
             'Researcher approval absent/changed')
    return p,c

def yes(question):
    try:v=input(question+' 输入 yes/no：').strip().lower()
    except EOFError:raise StageGate('需要可交互终端和人工批准（不能在heredoc中运行）')
    need(v in ('yes','no'),'Enter exact yes or no')
    return v=='yes'

def approve(root,rid):
    p,c=contract(root,rid)
    need(not p['approval'].exists(),'Already approved; cannot overwrite')
    print('Stage38B POST-HOC C-LAYER APPROVAL')
    print('Only Age, BMI, waist; six separate original champion strategy identities.')
    print('Original training/PSU backend and weight caveats preserved; no original model weights reused.')
    print('After MODEL FREEZE only, 4 earlier target periods may be used for exploratory comparisons.')
    print('Brier/AUROC/Accuracy0.5/PPV20/Capture20; NO CI/P until separate approved design inference.')
    print('Stage25/38/38A/39 immutable; target data and original model files stay local.')
    if not yes('批准新三变量模型开发合同及上述限制？'):
        print('[STAGE38B_APPROVAL_DECLINED]');return
    wj(p['approval'],{'stage':STAGE,'run_id':rid,'decision':'yes','status':'POST_HOC_C_MODEL_REFIT_APPROVED',
                     'contract_sha256':sha(p['plan']),'source_code_sha256':sha(Path(__file__)),
                     'approved_utc':now(),'researcher_local_declaration_not_digital_identity':True})
    print('[STAGE38B_APPROVED_FOR_DEVELOPMENT_TRAINING]',rid)

def _check_development_frame(country, d):
    """Country-limited scientific checks; never open another country's cohort."""
    n = 8243 if country == 'KR' else 8202
    need(len(d) == n, country + ' development n mismatch')
    required = set([*FEATURES, Y, 'development_weight', 'group_key', *KEYS])
    need(required.issubset(d.columns), country + ' required development fields absent')
    need(not d.duplicated(KEYS).any(), country + ' duplicate development person')
    need(d[Y].isin([0, 1]).all(), country + ' invalid development outcome')
    import numpy as np
    weights = d['development_weight'].to_numpy(dtype=float)
    need(np.isfinite(weights).all() and (weights > 0).all(),
         country + ' invalid training weights')
    return d


def load_kr_train(root):
    """Only Korea's frozen training reconstruction in Korean workers."""
    kr17 = load_mod(src(root, 'stage17'), 'stage38b_signed_stage17')
    verification = kr17.verify_all(root, deep=True)
    cohort = _check_development_frame('KR', kr17.get_data(root, verification))
    print('[STAGE38B_KR_DEV_ONLY_RECONSTRUCTED]', len(cohort), flush=True)
    return kr17, verification, cohort


def load_us_train(root):
    """Only USA's frozen training reconstruction in US workers."""
    us24 = load_mod(src(root, 'stage24'), 'stage38b_signed_stage24')
    upstream, consensus, evidence, hashes = us24.load_context(
        root, us24.PARENT_RUN, verify=True)
    cohort = _check_development_frame('US', upstream['data'])
    print('[STAGE38B_US_DEV_ONLY_RECONSTRUCTED]', len(cohort), flush=True)
    return us24, upstream, cohort

def kr_proxy(original_stage12):
    # Stage13/14/15 use mod.SETS[original-information-set] to route features.
    # Reuse their exact Stage12 foldwise transformation and internal group split.
    from types import SimpleNamespace
    return SimpleNamespace(SETS={'I5':FEATURES,'I7':FEATURES,'I10':FEATURES},
          FEATURES=FEATURES,FoldwiseTransform=original_stage12.FoldwiseTransform,
          BINARY=original_stage12.BINARY,EDU=original_stage12.EDU,
          WeightedShrinkageQDA=getattr(original_stage12,'WeightedShrinkageQDA',None))

def training_model_hashes(root,folder):
    out={}
    for f in sorted(folder.rglob('*')):
        if f.is_file():out[relative(root,f)]=sha(f)
    return out

def kr_predict(root,folder,mod,stage12,info,d):
    # Import Stage12 with stable alias before joblib unpickle.
    from pathlib import Path
    kr17=load_mod(src(root,'stage17'),'stage38b_stage17_predict')
    return kr17.loaded_predict(folder,mod, d, stage12,info)

def checked_worker_environment():
    env=os.environ.copy()
    env.update(ISOLATED_ENV)
    # Never suppress an OpenMP duplicate-runtime warning.
    env.pop('KMP_DUPLICATE_LIB_OK',None)
    env['PYTHONUNBUFFERED']='1'
    env['PYTHONFAULTHANDLER']='1'
    return env


def require_worker_environment():
    need(all(os.environ.get(k)==v for k,v in ISOLATED_ENV.items()),
         'Stage38B worker was not launched with the signed recovery environment')
    need(os.environ.get('KMP_DUPLICATE_LIB_OK') is None,
         'KMP_DUPLICATE_LIB_OK bypass is forbidden')


def isolated_worker(root,rid,mode,task_id):
    need(mode in ('worker-fit','worker-audit-fit'),'Invalid internal worker mode')
    need(task_id in [t[0] for t in TASKS],'Unknown Stage38B task')
    logdir=root/QC/'Worker_Logs'/rid
    logdir.mkdir(parents=True,exist_ok=True)
    log=logdir/(mode+'__'+task_id+'.log')
    argv=[sys.executable,str(Path(__file__).resolve()),'--mode',mode,
          '--project-root',str(root),'--run-id',rid,'--task-id',task_id]
    print('[STAGE38B_ISOLATED_WORKER_START]',mode,task_id,flush=True)
    with log.open('x',encoding='utf-8') as fh:
        fh.write('INTERNAL_WORKER: '+mode+' '+task_id+'\n')
        fh.write('ISOLATED_ENV: '+json.dumps(ISOLATED_ENV,sort_keys=True)+'\n')
        fh.flush()
        with subprocess.Popen(argv,env=checked_worker_environment(),cwd=str(root),
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              text=True,bufsize=1,start_new_session=(os.name=='posix')) as proc:
            for line in proc.stdout:
                fh.write(line);fh.flush()
                print(line,end='',flush=True)
            rc=proc.wait()
    if rc!=0:
        p=paths(root,rid)
        folder=p['modeldir']/'Models'/task_id
        partial=training_model_hashes(root,folder) if folder.exists() else {}
        diagnosis=root/QC/'Failures'/rid/(mode+'__'+task_id+'.json')
        wj(diagnosis,{'stage':STAGE,'run_id':rid,'status':'NATIVE_WORKER_OR_PYTHON_FAILURE',
            'internal_worker_mode':mode,'task_id':task_id,'exit_code':rc,
            'source_sha256':sha(Path(__file__)),'worker_log_sha256':sha(log),
            'worker_log_path':relative(root,log),'environment':ISOLATED_ENV,
            'partial_model_file_sha256':partial,'recorded_utc':now(),
            'no_target_access':mode=='worker-fit'})
        raise StageGate('Isolated worker failed (exit='+str(rc)+') for '+task_id+
            '; preserved log '+relative(root,log)+' and diagnostic '+relative(root,diagnosis))
    print('[STAGE38B_ISOLATED_WORKER_PASS]',mode,task_id,flush=True)
    return log


def worker_fit(root,rid,requested_task):
    # Only called from an isolated subprocess; the parent never loads heavy fit libraries.
    require_worker_environment()
    import numpy as np
    import pandas as pd
    import joblib
    p,c=contract(root,rid,approved=True)
    need(p['modeldir'].is_dir() and not p['model_manifest'].exists(),
         'Worker model directory or fit state invalid')
    matches=[t for t in TASKS if t[0]==requested_task]
    need(len(matches)==1,'Unknown worker fit task')
    task_id,source,country,info,method,params,backend=matches[0]
    folder=p['modeldir']/'Models'/task_id
    need(folder.is_dir() and not (folder/'Fit_Meta.json').exists(),
         'Worker cannot overwrite fitted task')
    if country == 'KR':
        kr17, verification, kr = load_kr_train(root)
        pp = kr_proxy(verification['stage12'])
        mm = load_mod(src(root, backend), 'stage38b_isolated_' + info)
    else:
        us24, upstream, us = load_us_train(root)
        # Stage13 defines the same audited M03 estimator seed as Stage24,
        # but do NOT reconstruct Korean development participants in a US worker.
        signed_kr13 = load_mod(src(root, 'stage13'),
                               'stage38b_us_estimator_seed_source')
        m19 = load_mod(src(root, 'stage19'), 'stage38b_isolated_stage19')
    # Exactly the original six-strategy fit body, executed one task per process.
    if country=='KR':
        state=mm.model_fit(pp,method,params,kr,folder,
              {'allow_unweighted':True,'allow_automl_exploratory':True,'allow_pytabkit_wrapper':True})
        need(state['internal_validation_evidence'] is not None and
             state['internal_validation_evidence']['overlap_psu_count']==0,
             task_id+' internal PSU isolation failed')
        need(state['internal_split']==('GROUPED_PSU_EXPLICIT_TUNING_DATA' if method=='M29' else 'GROUPED_PSU_EXPLICIT_VAL_IDXS'),
             task_id+' original internal fit procedure differs')
        need(state['trained_weight_applied']==(method=='M29'),'Unexpected KR backend weight routing')
        before=np.asarray(mm.model_predict(state,method,kr,pp),float)
        kr17.persist_fit(folder,state,method)
        after=np.asarray(kr17.loaded_predict(folder,method,kr,mm,pp,info),float)
        need(np.allclose(before,after,rtol=0,atol=1e-8),'Korean model reload prediction differs')
        meta={'task_id':task_id,'original_strategy':source,'method_id':method,'original_information_set':info,
              'features':FEATURES,'fit_params':params,'development_n':len(kr),
              'development_event_n':int(kr[Y].sum()),
              'original_backend_code_sha256':sha(src(root,backend)),
              'training_weight_policy':state['weight_policy'],
              'trained_weight_api_applied':bool(state['trained_weight_applied']),
              'backend_weight_consumption_verified':state['backend_internal_weight_consumption_verified'],
              'internal_psu_validation':state['internal_validation_evidence'],
              'internal_split':state['internal_split'],'max_reload_difference':float(np.max(abs(before-after))),
              'development_resubstitution_not_validation':True,'fitted_utc':now()}
    else:
        from sklearn.linear_model import LogisticRegression
        # Original Stage19 preprocessing, but only the three numeric columns.
        pr=m19.FoldwisePreprocessor('I5','linear')
        pr.features=list(FEATURES)
        pr.fit(us[FEATURES].copy())
        x=pr.transform(us[FEATURES].copy())
        weights=us.development_weight.to_numpy(float)
        weights/=weights.mean()
        est=LogisticRegression(C=0.1,penalty='elasticnet',l1_ratio=0.5,solver='saga',
                    max_iter=4000,random_state=signed_kr13.SEED,n_jobs=1)
        est.fit(x,us[Y].astype(int).to_numpy(),sample_weight=weights)
        model_file=folder/'Estimator.joblib'
        joblib.dump(est,model_file,compress=3)
        spec={'task_id':task_id,'features':FEATURES,'source_information_set':info,
              'method_id':'M03','params':params,
              'stage19_mode':'linear','stage19_parameters':pr.parameters,
              'stage19_features_after_transform':list(x.columns),
              'coefficients':est.coef_.tolist(),'intercept':est.intercept_.tolist(),
              'classes':est.classes_.tolist(),
              'fit_sample_n':len(us),'training_weight_policy':'MEAN_ONE_FULL_DEVELOPMENT',
              'no_target_based_calibration':True}
        wj(folder/'Model_Spec.json',spec)
        rebuilt=us_predict(root,folder,us[FEATURES])
        original=est.predict_proba(x)[:,1]
        need(np.allclose(rebuilt,original,rtol=0,atol=1e-12),'US model replay mismatch')
        meta={'task_id':task_id,'original_strategy':source,'method_id':method,'original_information_set':info,
              'features':FEATURES,'fit_params':params,'development_n':len(us),
              'development_event_n':int(us[Y].sum()),'training_weight_policy':'MEAN_ONE_FULL_DEVELOPMENT',
              'max_reload_difference':float(np.max(abs(original-rebuilt))),
              'preprocessor_fingerprint':pr.fingerprint(),'fitted_utc':now(),
              'development_resubstitution_not_validation':True}
    wj(folder/'Fit_Meta.json',meta)
    print('[STAGE38B_I3_MODEL_RETRAINED_AND_RELOAD_PASS]',task_id,flush=True)


def fit(root,rid):
    p,c=contract(root,rid,approved=True)
    need(not p['modeldir'].exists(),'Models directory already exists; no overwrite/resume by default')
    need(os.environ.get('KMP_DUPLICATE_LIB_OK') is None,
         'Unsafe duplicate OpenMP runtime bypass is set in parent')
    from importlib import metadata as md
    try:
        ag_version=md.version('autogluon.tabular')
        pytab_version=md.version('pytabkit')
    except md.PackageNotFoundError as exc:
        raise StageGate('Missing champion backend dependency: '+str(exc)) from exc
    need(ag_version=='1.6.3','Original Korean M29 AutoGluon version must be 1.6.3; found '+ag_version)
    need(bool(pytab_version),'Missing pytabkit version')
    print('[STAGE38B_BACKEND_READINESS] autogluon.tabular='+ag_version+' pytabkit='+pytab_version,flush=True)
    p['modeldir'].mkdir(parents=True,exist_ok=False)
    os.chmod(p['modeldir'],0o700)
    logs={}
    for task in TASKS:
        task_id=task[0]
        folder=p['modeldir']/'Models'/task_id
        folder.mkdir(parents=True,exist_ok=False)
        os.chmod(folder,0o700)
        log=isolated_worker(root,rid,'worker-fit',task_id)
        need((folder/'Fit_Meta.json').is_file(),'Worker passed but task metadata missing '+task_id)
        logs[relative(root,log)]=sha(log)
    for t in TASKS:
        meta = jload(p['modeldir']/'Models'/t[0]/'Fit_Meta.json')
        need(meta.get('features') == FEATURES and
             meta.get('task_id') == t[0] and
             meta.get('max_reload_difference', float('inf')) <= 1e-8,
             'Fit provenance/reload incomplete: ' + t[0])
    snapshot=training_model_hashes(root,p['modeldir']/'Models')
    need(len(snapshot)>15,'Unexpectedly empty model assets')
    wj(p['model_manifest'],{'stage':STAGE,'run_id':rid,'status':'FITTED_AUDIT_PENDING',
          'contract_sha256':sha(p['plan']),'approval_sha256':sha(p['approval']),
          'code_sha256':sha(Path(__file__)),'task_names':[t[0] for t in TASKS],
          'model_files_sha256':snapshot,'isolated_fit_logs_sha256':logs,
          'execution_environment':ISOLATED_ENV,'created_utc':now(),'no_target_data_access':True})
    print('[STAGE38B_FIT_COMPLETE_AUDIT_PENDING]',rid)


def us_predict(root,folder,d):
    import joblib
    import numpy as np
    m19=load_mod(src(root,'stage19'),'stage38b_signed_stage19')
    spec=jload(folder/'Model_Spec.json')
    need(spec['features']==FEATURES and spec['method_id']=='M03','Unknown US I3 model spec')
    pr=m19.FoldwisePreprocessor('I5','linear')
    pr.features=list(FEATURES)
    pr.parameters=spec['stage19_parameters']
    x=pr.transform(d[FEATURES])
    need(list(x.columns)==spec['stage19_features_after_transform'],'Feature ordering drift')
    est=joblib.load(folder/'Estimator.joblib')  # locally generated, pinned via manifest
    need(est.__class__.__name__=='LogisticRegression' and list(est.classes_)==[0,1] and
         np.array_equal(est.coef_,np.asarray(spec['coefficients'])) and
         np.array_equal(est.intercept_,np.asarray(spec['intercept'])),'US model serialized coefficients changed')
    return np.asarray(est.predict_proba(x)[:,1],float)


def verify_models(root,rid):
    p,c=contract(root,rid,approved=True)
    man=jload(p['model_manifest'])
    need(man.get('run_id')==rid and man.get('status')=='FITTED_AUDIT_PENDING' and
         man['contract_sha256']==sha(p['plan']) and man['approval_sha256']==sha(p['approval']) and
         man['code_sha256']==sha(Path(__file__)),'Invalid I3 model manifest')
    need(man['task_names']==[t[0] for t in TASKS],'Six task labels mismatch')
    snap=man['model_files_sha256']
    current=training_model_hashes(root,p['modeldir']/'Models')
    need(snap==current,'Trained model artifacts changed/extra/deleted')
    return p,man


def predict_models(root,p,targetfeatures,country):
    import numpy as np
    pred={}
    stage12=load_mod(src(root,'stage12'),'stage12_frozen_for_stage17')
    kr17=load_mod(src(root,'stage17'),'stage38b_stage17_reloaded')
    backend_cache={}
    proxy=kr_proxy(stage12)
    for tid,sid,task_country,info,method,params,code in TASKS:
        if task_country != country: continue
        folder=p['modeldir']/'Models'/tid
        if country=='KR':
            if info not in backend_cache:
                backend_cache[info]=load_mod(src(root,code),'stage38b_replay_'+info)
            raw=kr17.loaded_predict(folder,method,targetfeatures,backend_cache[info],proxy,info)
        else:
            raw=us_predict(root,folder,targetfeatures)
        raw=np.asarray(raw,float)
        need(len(raw)==len(targetfeatures) and np.isfinite(raw).all() and
             (raw>=0).all() and (raw<=1).all(),'Invalid I3 probability '+tid)
        pred[tid]=raw
    return pred


def worker_audit_fit(root,rid,task_id):
    # One independent Python process per frozen trained model replay.
    require_worker_environment()
    import numpy as np
    import pandas as pd
    p,man=verify_models(root,rid)
    matches=[t for t in TASKS if t[0]==task_id]
    need(len(matches)==1,'Unknown worker audit task')
    task_id,sid,country,info,method,params,code=matches[0]
    filename=('KNHANES_DEVELOPMENT_I10_COMMON.parquet' if country=='KR'
              else 'NHANES_DEVELOPMENT_I10_COMMON.parquet')
    n=8243 if country=='KR' else 8202
    m=jload(root/STAGE10/'Stage10_Manifest.json')
    available=[(k,v) for k,v in m['outputs'].items() if Path(k).name==filename]
    need(len(available)==1,'Frozen development dataset missing')
    relp,hs=available[0]
    need(sha(safe(root,relp))==hs,'Development source drift')
    d=pd.read_parquet(root/relp,columns=FEATURES)
    need(len(d)==n,'Development n changed')
    folder=p['modeldir']/'Models'/task_id
    if country=='US':
        pr=us_predict(root,folder,d)
    else:
        stage12=load_mod(src(root,'stage12'),'stage12_frozen_for_stage17')
        kr17=load_mod(src(root,'stage17'),'stage38b_stage17_reloaded')
        mod=load_mod(src(root,code),'stage38b_replay_'+info)
        pr=kr17.loaded_predict(folder,method,d,mod,kr_proxy(stage12),info)
    pr=np.asarray(pr,float)
    need(len(pr)==n and np.isfinite(pr).all() and np.all((pr>=0)&(pr<=1)),
         task_id+' reload probabilities fail')
    meta=jload(folder/'Fit_Meta.json')
    need(meta['task_id']==task_id and meta['features']==FEATURES and
         meta['max_reload_difference']<=1e-8,task_id+' fit metadata issue')
    row={'task_id':task_id,'n':n,'mean_probability':float(pr.mean()),
         'status':'PASS','no_target_access':True}
    interim=root/QC/'Worker_Audit_Tmp'/rid/(task_id+'.json')
    wj(interim,row)
    print('[STAGE38B_WORKER_AUDIT_FIT_PASS]',task_id,flush=True)


def audit_fit(root,rid):
    p,man=verify_models(root,rid)
    need(not p['fit_audit'].exists(),'Training audit exists')
    logs={};rows=[]
    for task in TASKS:
        task_id=task[0]
        log=isolated_worker(root,rid,'worker-audit-fit',task_id)
        logs[relative(root,log)]=sha(log)
        row=jload(root/QC/'Worker_Audit_Tmp'/rid/(task_id+'.json'))
        need(row['task_id']==task_id and row['status']=='PASS',
             'Invalid isolated worker audit output')
        rows.append(row)
    verify_models(root,rid)
    need(len(rows)==6,'Missing model replay tasks')
    wj(p['fit_audit'],{'stage':STAGE,'run_id':rid,'status':'INDEPENDENT_MODEL_RELOAD_PASS',
         'model_manifest_sha256':sha(p['model_manifest']),'code_sha256':sha(Path(__file__)),
         'rows':rows,'isolated_audit_logs_sha256':logs,'created_utc':now(),
         'no_development_resubstitution_performance_claim':True})
    print('[STAGE38B_INDEPENDENT_MODEL_RELOAD_AUDIT_PASS]',rid)


def seal_models(root,rid):
    p,man=verify_models(root,rid)
    a=jload(p['fit_audit'])
    need(a['status']=='INDEPENDENT_MODEL_RELOAD_PASS' and a['model_manifest_sha256']==sha(p['model_manifest']),
         'Model replay audit not valid')
    need(not p['model_freeze'].exists(),'Already sealed')
    if not yes('所有I3模型已重新拟合、重载审计通过。现在冻结模型，之后才允许目标期评价？'):
        print('[STAGE38B_MODEL_FREEZE_DECLINED]');return
    wj(p['model_freeze'],{'run_id':rid,'stage':STAGE,'status':'STAGE38B_I3_MODEL_FREEZE_WITH_LIMITS',
        'decision':'yes','model_manifest_sha256':sha(p['model_manifest']),
        'fit_audit_sha256':sha(p['fit_audit']),'plan_sha256':sha(p['plan']),
        'approved_utc':now(),'no_target_model_tuning':True})
    print('[STAGE38B_FROZEN_MODELS_APPROVED]',rid)


def models_sealed(root,rid):
    p,man=verify_models(root,rid)
    audit=jload(p['fit_audit']);freeze=jload(p['model_freeze'])
    need(audit['model_manifest_sha256']==sha(p['model_manifest']) and audit['status']=='INDEPENDENT_MODEL_RELOAD_PASS','Fit audit drift')
    need(freeze['decision']=='yes' and freeze['model_manifest_sha256']==sha(p['model_manifest']) and
         freeze['fit_audit_sha256']==sha(p['fit_audit']),'Model freeze chain broken')
    return p


def weighted_capacity(prob,w,q=CAPACITY):
    import numpy as np
    prob=np.asarray(prob,float);w=np.asarray(w,float)
    need(prob.ndim==w.ndim==1 and len(prob)==len(w)>0 and
         np.isfinite(prob).all() and np.all((prob>=0)&(prob<=1)) and
         np.isfinite(w).all() and np.all(w>0),'Invalid Top20 input')
    rank=np.argsort(-prob,kind='stable')
    ps=prob[rank]; ws=w[rank]
    inclusion=np.zeros(len(prob),float);budget=q*float(ws.sum());i=0
    while i<len(prob) and budget>1e-12*float(ws.sum()):
        j=i+1
        while j<len(prob) and ps[j]==ps[i]:j+=1
        size=float(ws[i:j].sum());frac=min(1.,max(0.,budget/size))
        inclusion[rank[i:j]]=frac
        budget-=min(budget,size);i=j
    need(abs(float(np.dot(inclusion,w)/w.sum())-q)<1e-10,'Top20 weighted capacity not exact')
    return inclusion


def metrics(y,p,w):
    import numpy as np
    from sklearn.metrics import roc_auc_score
    y=np.asarray(y,float);p=np.asarray(p,float);w=np.asarray(w,float)
    need(len(y)==len(p)==len(w) and len(y)>1 and np.isin(y,[0.,1.]).all() and
         np.isfinite(y).all() and np.isfinite(p).all() and np.isfinite(w).all() and
         (w>0).all() and (p>=0).all() and (p<=1).all(),'Invalid metrics')
    need(0<y.sum()<len(y),'AUROC undefined for one-class target')
    total=float(w.sum());pos=float(np.dot(w,y));neg=total-pos
    selected=weighted_capacity(p,w)
    tp20=float(np.dot(w*selected,y));chosen=float(np.dot(w,selected))
    pred=(p>=0.5).astype(float)
    tp=float(np.dot(w,(pred==1)&(y==1)));tn=float(np.dot(w,(pred==0)&(y==0)))
    fp=float(np.dot(w,(pred==1)&(y==0)));fn=float(np.dot(w,(pred==0)&(y==1)))
    return {
        'n':int(len(y)),'weighted_prevalence':pos/total,
        'brier':float(np.dot(w,(y-p)**2)/total),
        'auroc':float(roc_auc_score(y,p,sample_weight=w)),
        'accuracy_at_0_5':(tp+tn)/total,
        'sensitivity_at_0_5':tp/(tp+fn) if tp+fn>0 else None,
        'specificity_at_0_5':tn/(tn+fp) if tn+fp>0 else None,
        'ppv_at_0_5':tp/(tp+fp) if tp+fp>0 else None,
        'npv_at_0_5':tn/(tn+fn) if tn+fn>0 else None,
        'ppv_at_20':tp20/chosen,
        'capture_at_20':tp20/pos,
        'effective_weighted_capacity':chosen/total,
        'nns_at_20':chosen/tp20 if tp20>0 else None,
    }


def verify_targets(root):
    """Use Stage35's signed source chain, then NO target Y until evaluate."""
    m=load_mod(src(root,'stage35'),'stage38b_frozen_stage35')
    info=m.preflight(root,announce=False)
    # Stage35 independently verifies signed Stage25/26/27/28 and model outputs.
    need(set(info['paths'])==set(TARGETS),'Four target periods mismatch')
    return m,info


def target_features(root,target,ref):
    """Approved, signed target non-lab features; no target labels."""
    import pandas as pd
    country,n,filename=TARGETS[target]
    if target in ('KR2024','US2021_2023'):
        key='stage30' if country=='KR' else 'stage31'
        mm=load_mod(src(root,key),'stage38b_frozen_'+key)
        ev=mm.base_evidence(root) if country=='KR' else mm.evidence(root)
        d=mm.load_features(ev)
    else:
        manifest=jload(root/STAGE10/'Stage10_Manifest.json')
        hits=[(q,h) for q,h in manifest['outputs'].items() if Path(q).name==filename]
        need(len(hits)==1,'Missing signed Stage10 target feature source '+target)
        q,h=hits[0]
        need(sha(safe(root,q))==h,'Target feature source hash drift '+target)
        d=pd.read_parquet(root/q,columns=[*KEYS,*FEATURES])
    need(set(KEYS+FEATURES).issubset(d.columns),'Missing three features or keys '+target)
    d=d[[*KEYS,*FEATURES]].copy()
    d['participant_id']=d['participant_id'].astype('string').str.strip()
    need(d['participant_id'].notna().all() and not d['participant_id'].duplicated().any(),target+' target feature id is not unique')
    return d


def computed_eval(root,rid):
    import numpy as np
    import pandas as pd
    # This function touches target outcomes; only run after seal-models.
    p=models_sealed(root,rid)
    m,source=verify_targets(root)
    rows=[];pairs=[];inventory={}
    for target,(country,expected_n,filename) in TARGETS.items():
        local=m.target_data(root,target,source['paths'][target])
        need(len(local)==expected_n,target+' signed F4 count changed')
        feats=target_features(root,target,source)
        f4=local[['participant_id',Y,'w_eval',*[f'p_S{i}_{country}' for i in (5,7,10)]]].copy()
        f4['participant_id']=f4['participant_id'].astype('string').str.strip()
        need(not f4['participant_id'].duplicated().any(),'Local signed F4 ID duplicate')
        merged=f4.merge(feats[['participant_id',*FEATURES]],on='participant_id',validate='one_to_one',how='left',indicator=True)
        need(merged['_merge'].eq('both').all() and len(merged)==expected_n,target+' target F4 feature IDs incomplete')
        merged=merged.drop(columns='_merge')
        for feature in FEATURES:
            v=pd.to_numeric(merged[feature],errors='coerce')
            need(np.isfinite(v.to_numpy(float)).all(),target+' F4 I3 feature missing '+feature)
        y=merged[Y].to_numpy(float);w=merged['w_eval'].to_numpy(float)
        prediction=predict_models(root,p,merged[FEATURES],country)
        for tid,sid,ctry,information,method,params,code in TASKS:
            if ctry!=country:continue
            old=merged['p_'+sid].to_numpy(float)
            i3=prediction[tid]
            original=metrics(y,old,w);new=metrics(y,i3,w)
            for desc,value in [('ORIGINAL',original),('I3_REFIT',new)]:
                rows.append({'target':target,'country':country,'task_id':tid,'original_strategy':sid,
                    'variant':desc,'method_id':method,'feature_count':3 if desc=='I3_REFIT' else int(information[1:]),
                    'statistical_grade':'POST_HOC_C_DESCRIPTIVE_NO_CI',**value})
            pairs.append({'target':target,'country':country,'original_strategy':sid,
                'i3_task_id':tid,'n_paired':expected_n,
                'delta_ppv20_i3_minus_original':new['ppv_at_20']-original['ppv_at_20'],
                'delta_capture20_i3_minus_original':new['capture_at_20']-original['capture_at_20'],
                'delta_brier_original_minus_i3':original['brier']-new['brier'],
                'delta_auroc_i3_minus_original':new['auroc']-original['auroc'],
                'delta_accuracy0_5_i3_minus_original':new['accuracy_at_0_5']-original['accuracy_at_0_5'],
                'confidence_interval':'NOT_ESTIMATED','p_value':'NOT_ESTIMATED',
                'scientific_grade':'POST_HOC_C_SUPPORT_ONLY'})
        inventory[target]={'n':expected_n,'country':country,'same_F4':True,
             'source':source['paths'][target],
             'features_source':'SIGNED_STAGE30_31_REPLAY' if target in ('KR2024','US2021_2023') else 'SIGNED_STAGE10_EVALUATION_FEATURES'}
    need(len(rows)==24 and len(pairs)==12,'Expected 12 pair comparisons/24 variant rows')
    return rows,pairs,inventory


METRIC_COLS=['target','country','task_id','original_strategy','variant','method_id','feature_count',
             'statistical_grade','n','weighted_prevalence','brier','auroc','accuracy_at_0_5',
             'sensitivity_at_0_5','specificity_at_0_5','ppv_at_0_5','npv_at_0_5',
             'ppv_at_20','capture_at_20','effective_weighted_capacity','nns_at_20']
PAIR_COLS=['target','country','original_strategy','i3_task_id','n_paired',
           'delta_ppv20_i3_minus_original','delta_capture20_i3_minus_original',
           'delta_brier_original_minus_i3','delta_auroc_i3_minus_original',
           'delta_accuracy0_5_i3_minus_original','confidence_interval','p_value','scientific_grade']

def eval_bytes(rows,pairs,inventory):
    return {
        'I3_and_Original_Performance_F4.csv':csv_bytes(rows,METRIC_COLS),
        'I3_vs_Original_Six_Strategies_Paired_Contrasts.csv':csv_bytes(pairs,PAIR_COLS),
        'Stage38B_F4_Source_Reconciliation.json':data_bytes({'status':'ALL_FOUR_TARGETS_F4_MATCHED',
                     'no_patient_level_file_export':True,'targets':inventory}),
        'Stage38B_Limitations.json':data_bytes({'grade':'POST_HOC_C_SUPPORT_ONLY_WITH_LIMITS',
                     'no_design_based_CI_or_P':True,'limitations':LIMITS,
                     'wider_I3_only_population_performance':'NOT_ESTIMABLE_IN_THIS_LOCKED_F4_COMPARISON'}),
    }


def evaluate(root,rid):
    p=models_sealed(root,rid)
    need(not p['results'].exists(),'Evaluation results already exist; cannot rerun/overwrite')
    # This approval is separate from training approval and model freeze.
    print('Stage38B: FOUR EVALUATION PERIODS; ALL PRIOR TARGET OUTCOMES WERE SEEN BEFORE I3 WAS PROPOSED.')
    print('No threshold tuning, algorithm selection or confirmatory CI/P allowed here.')
    if not yes('模型冻结后，批准读取四个目标期的已签署标签用于事后配对评价？'):
        print('[STAGE38B_EVALUATION_DECLINED]');return
    need(not p['target_approval'].exists(),'Target outcome approval already exists')
    wj(p['target_approval'],{'run_id':rid,'stage':STAGE,'status':'POST_HOC_TARGET_OUTCOME_ACCESS_APPROVED',
        'decision':'yes','model_freeze_sha256':sha(p['model_freeze']),
        'contract_sha256':sha(p['plan']),'created_utc':now()})
    out=p['results'];out.mkdir(parents=True,exist_ok=False);os.chmod(out,0o700)
    b=eval_bytes(*computed_eval(root,rid))
    for n,raw in b.items():once(out/n,raw)
    hashes={relative(root,out/n):sha(out/n) for n in b}
    wj(p['out_manifest'],{'stage':STAGE,'run_id':rid,'status':'EVALUATED_AUDIT_PENDING',
          'model_freeze_sha256':sha(p['model_freeze']),'model_manifest_sha256':sha(p['model_manifest']),
          'target_approval_sha256':sha(p['target_approval']),
          'code_sha256':sha(Path(__file__)),'outputs_sha256':hashes,'created_utc':now(),
          'no_respondent_level_export':True})
    print('[STAGE38B_12_PAIR_CONTRASTS_COMPLETE_AUDIT_PENDING]',rid)


def audit(root,rid):
    p=models_sealed(root,rid)
    m=jload(p['out_manifest'])
    need(m['status']=='EVALUATED_AUDIT_PENDING' and m['run_id']==rid and
         m['model_freeze_sha256']==sha(p['model_freeze']) and
         m['target_approval_sha256']==sha(p['target_approval']) and m['code_sha256']==sha(Path(__file__)),
         'Invalid Stage38B result manifest')
    need(not p['audit'].exists(),'Result audit already exists')
    b=eval_bytes(*computed_eval(root,rid))
    for n,content in b.items():
        name=relative(root,p['results']/n)
        need(m['outputs_sha256'].get(name)==sha(p['results']/n),'Frozen result file hash changed '+name)
        need((p['results']/n).read_bytes()==content,'Independent deterministic rescore mismatch '+n)
    need(len(m['outputs_sha256'])==len(b),'Output inventory unexpected')
    wj(p['audit'],{'stage':STAGE,'run_id':rid,'status':'STAGE38B_DETERMINISTIC_RELOAD_RECOMPUTE_PASS',
        'result_manifest_sha256':sha(p['out_manifest']),
        'model_freeze_sha256':sha(p['model_freeze']),'code_sha256':sha(Path(__file__)),
        'four_targets':list(TARGETS),'paired_comparisons':12,
        'design_CI_or_new_P_claimed':False,'audited_utc':now()})
    print('[STAGE38B_DETERMINISTIC_EVALUATION_RECOMPUTE_PASS]',rid)


def freeze(root,rid):
    p=models_sealed(root,rid)
    m=jload(p['out_manifest']);a=jload(p['audit'])
    need(a['status']=='STAGE38B_DETERMINISTIC_RELOAD_RECOMPUTE_PASS' and
         a['result_manifest_sha256']==sha(p['out_manifest']), 'Result audit missing/fail')
    need(m['code_sha256']==sha(Path(__file__)) and
         m['target_approval_sha256']==sha(p['target_approval']),'Stage38B code or target approval changed')
    need(not p['freeze'].exists(),'Already scientifically frozen')
    print('Scientific grade C: Post-hoc reduction to age/BMI/waist; all targets previously examined.')
    print('No new confirmatory result; no formal survey design CI/P computed by this integrated program.')
    print('Model weight and measurement limitations retained. Existing Stage25-39 results remain unchanged.')
    if not yes('批准仅冻结当前Stage38B探索性描述性评价与全部限制？'):
        print('[STAGE38B_FREEZE_DECLINED]');return
    wj(p['freeze'],{'stage':STAGE,'run_id':rid,'decision':'yes',
       'status':'STAGE38B_EXPLORATORY_C_LAYER_SCIENTIFIC_FREEZE_WITH_LIMITS',
       'manifest_sha256':sha(p['out_manifest']),'audit_sha256':sha(p['audit']),
       'model_freeze_sha256':sha(p['model_freeze']),'code_sha256':sha(Path(__file__)),
       'signed_utc':now(),'no_inference_or_noninferiority_claim':True})
    print('[STAGE38B_SCIENTIFIC_FREEZE_WITH_LIMITS]',rid)


def verify_approved(root,rid):
    p=models_sealed(root,rid)
    m=jload(p['out_manifest']);a=jload(p['audit']);f=jload(p['freeze'])
    need(f['run_id']==rid and f['decision']=='yes' and
         f['status']=='STAGE38B_EXPLORATORY_C_LAYER_SCIENTIFIC_FREEZE_WITH_LIMITS' and
         f['manifest_sha256']==sha(p['out_manifest']) and
         f['audit_sha256']==sha(p['audit']) and
         f['model_freeze_sha256']==sha(p['model_freeze']) and
         f['code_sha256']==sha(Path(__file__)) and
         m['target_approval_sha256']==sha(p['target_approval']),'Scientific freeze chain broken')
    need(a['result_manifest_sha256']==sha(p['out_manifest']) and
         a['model_freeze_sha256']==sha(p['model_freeze']), 'Audit chain broken')
    need(len(m['outputs_sha256'])==4,'Unexpected output inventory')
    for relpath,digest in m['outputs_sha256'].items():
        need(sha(safe(root,relpath))==digest,'Result output drift '+relpath)
    print('[VERIFIED_STAGE38B_POST_HOC_I3_FROZEN_WITH_LIMITS]',rid)


def isolated_stage_mode(root,rid,mode):
    # For target workflows the original prompted approval stays in the worker.
    # It has the same user-visible terminal and separate native-runtime state.
    need(mode in ('evaluate','audit'),'Only target-stage isolation supported')
    p,c=contract(root,rid,approved=True)
    need(os.environ.get('KMP_DUPLICATE_LIB_OK') is None,'Unsafe duplicate runtime bypass in parent')
    env=checked_worker_environment()
    env['STAGE38B_ISOLATED_MODE']=mode
    cmd=[sys.executable,str(Path(__file__).resolve()),'--mode',mode,
         '--project-root',str(root),'--run-id',rid]
    print('[STAGE38B_ISOLATED_STAGE_START]',mode,flush=True)
    rc=subprocess.call(cmd,env=env,cwd=str(root))
    need(rc==0,'Isolated '+mode+' subprocess failed exit='+str(rc)+
         '; inspect current partial target output before taking any action')
    if mode=='evaluate':
        if not paths(root,rid)['out_manifest'].is_file():
            print('[STAGE38B_ISOLATED_STAGE_NOT_COMPLETED]',mode,flush=True);return
    if mode=='audit':
        need(paths(root,rid)['audit'].is_file(),'Isolated audit returned without writing audit')
    print('[STAGE38B_ISOLATED_STAGE_PASS]',mode,flush=True)

def selftest():
    import numpy as np
    # Weighted capacity, equal scores get same inclusion fraction; no target Y tie breaking.
    probs=np.array([.9,.9,.4,.1]);weights=np.array([2.,1.,1.,1.]);z=weighted_capacity(probs,weights,.2)
    need(np.allclose(z[:2],[1/3,1/3]) and np.allclose(z[2:],[0,0]),'Top20 tie allocation smoke failed')
    y=np.array([1,0,0,1]);out=metrics(y,probs,np.ones(4))
    need(abs(out['brier']-np.mean((y-probs)**2))<1e-12,'Brier wrong')
    need(abs(out['effective_weighted_capacity']-.2)<1e-12,'Top20 quota wrong')
    need(len(TASKS)==6 and len({t[1] for t in TASKS})==6 and
         all(len(FEATURES)==3 for _ in TASKS),'Training roster wrong')
    need(len(TARGETS)==4 and sum(3 for _ in TARGETS)==12,'Comparison matrix wrong')
    print('[STAGE38B_SELFTEST_PASS]', RELEASE)




OLD_FAILED_RUN = 'Stage38B_20261121T050924_659596Z'


R2_INSTALLED_SHA256 = 'cf8dd0be084757d42b8e5309215e0b54e90e214888aa9012787b1e763b414b91'


def install_new(root):
    """Install complete program. Upgrade a validated R2 in-place, or retire old crash once.

    For R2->R3, the old crash archive already exists, so NEVER attempt to
    recreate it. Back up the R2 entrypoint and record an independent upgrade
    receipt. Any new research contract prevents changing source code.
    """
    import shutil
    import tempfile

    incoming = Path(__file__).resolve()
    destination = root / CODEDIR / NAME
    need(incoming.name in (NAME, 'Stage38B_Fresh_Complete_20261121.py'),
         'Unexpected incoming complete Stage38B program filename')
    need(incoming != destination.resolve(), 'Already running the installed Stage38B program')
    need(destination.is_file() and not destination.is_symlink() and destination.parent.is_dir(),
         'Missing or unsafe installed Stage38B main program')
    incoming_sha = sha(incoming)
    installed_sha = sha(destination)
    need(incoming_sha != installed_sha, 'Identical Stage38B already installed')
    old_run = paths(root, OLD_FAILED_RUN)
    need(old_run['modeldir'].is_dir() and not old_run['model_manifest'].exists() and
         not old_run['model_freeze'].exists() and not old_run['freeze'].exists(),
         'Old failed run changed; automatic install forbidden')
    # No later prepared contracts may have seen an older executable's hash.
    contracts_dir = root / QC / 'Contracts'
    if contracts_dir.is_dir():
        other_contracts = [c for c in contracts_dir.iterdir()
                           if c.is_dir() and c.name != OLD_FAILED_RUN
                           and (c / 'Stage38B_Study_Contract.json').exists()]
        need(not other_contracts,
             'New Stage38B contract already exists; source upgrade forbidden: '
             + ', '.join(c.name for c in other_contracts[:4]))
    archive = root / QC / 'Failed_Runs' / OLD_FAILED_RUN
    if archive.is_dir():
        # This is the expected R2 -> R3 single-file full-source replacement path.
        need(installed_sha == R2_INSTALLED_SHA256,
             'Pre-existing archived failure but installed source is not exact R2')
        inventory = jload(archive / 'Stage38B_Retired_Failed_Run_Inventory.json')
        need(inventory.get('retired_run_id') == OLD_FAILED_RUN and
             inventory.get('new_source_sha256') == R2_INSTALLED_SHA256 and
             inventory.get('status') == 'FAILED_RUN_RETIRED_WITH_PARTIAL_MODEL_ASSETS_IN_PLACE',
             'Old failed-run archive provenance mismatch')
        upgrade_dir = root / QC / 'Source_Upgrades' / 'R2_to_R3'
        need(not upgrade_dir.exists(), 'R2-to-R3 source upgrade was already recorded')
        upgrade_dir.mkdir(parents=True, exist_ok=False)
        shutil.copy2(destination, upgrade_dir / 'Stage38B_R2_Prior_Complete_Main.py')
        need(sha(upgrade_dir / 'Stage38B_R2_Prior_Complete_Main.py') == installed_sha,
             'R2 source backup verification failed')
        wj(upgrade_dir / 'Stage38B_R2_to_R3_Source_Upgrade_Receipt.json',
           {'stage':STAGE,'change_reason':'R2 prepare omitted top-level release key required by contract()',
            'preparation_approved_or_trained':False,'old_failed_run_archive_retained':True,
            'r2_source_sha256':installed_sha,'r3_source_sha256':incoming_sha,
            'upgraded_utc':now(), 'new_contract_required':True})
    else:
        # Only for the original R1 -> new executable installation. Preserve the
        # frozen/failed training evidence in-place, plus a hash-only inventory.
        old_plan = jload(old_run['plan']) if old_run['plan'].is_file() else {}
        old_approval = jload(old_run['approval']) if old_run['approval'].is_file() else {}
        prior_contract_sha = sha(old_run['plan']) if old_run['plan'].is_file() else None
        prior_code_sha = old_plan.get('source_code_sha256')
        approval_consistent = (
            old_approval.get('decision') == 'yes' and
            old_approval.get('run_id') == OLD_FAILED_RUN and
            prior_contract_sha is not None and
            old_approval.get('contract_sha256') == prior_contract_sha and
            old_approval.get('source_code_sha256') == prior_code_sha)
        inventory = training_model_hashes(root,old_run['modeldir'])
        crash_file = Path.home() / 'Library/Logs/DiagnosticReports/Python-2026-11-21-131309.ips'
        archive.mkdir(parents=True,exist_ok=False)
        os.chmod(archive,0o700)
        shutil.copy2(destination,archive / 'Stage38B_Original_Executable_Before_Fresh_Install.py')
        need(sha(archive / 'Stage38B_Original_Executable_Before_Fresh_Install.py')==installed_sha,
             'Old Stage38B source backup failed')
        wj(archive/'Stage38B_Retired_Failed_Run_Inventory.json',
           {'stage':STAGE,'retired_run_id':OLD_FAILED_RUN,
            'retirement_reason':'TRAINING_SIGSEGV_IN_LIBOMP_DURING_FIRST_KR_M29',
            'status':'FAILED_RUN_RETIRED_WITH_PARTIAL_MODEL_ASSETS_IN_PLACE',
            'observed_old_source_sha256':installed_sha,
            'approved_old_source_sha256':prior_code_sha,
            'old_source_matches_original_contract':prior_code_sha==installed_sha,
            'old_contract_and_approval_chain_valid':approval_consistent,
            'new_source_sha256':incoming_sha,
            'partially_created_files_sha256':inventory,
            'macos_crash_report_sha256':sha(crash_file) if crash_file.is_file() else None,
            'old_model_manifest_present':False,'old_model_freeze_present':False,
            'new_contract_and_new_researcher_approval_required':True,
            'retired_utc':now()})

    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb',prefix='.stage38b_complete_',
                                          suffix='.py',dir=destination.parent,
                                          delete=False) as fh:
            tmp = Path(fh.name)
            fh.write(incoming.read_bytes())
        need(sha(tmp) == incoming_sha, 'Complete source staging mismatch')
        os.chmod(tmp,0o644)
        os.replace(tmp,destination)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()
    need(sha(destination) == incoming_sha, 'Installed Stage38B verification failed')
    print('[STAGE38B_COMPLETE_SOURCE_INSTALLED]',relative(root,destination))
    print('[STAGE38B_NEW_SOURCE_SHA256]',incoming_sha)
    print('[STAGE38B_NEW_RUN_AND_APPROVAL_REQUIRED]')
    print('[STAGE38B_NO_TRAINING_NO_TARGET_ACCESS]')

def main():
    ap=argparse.ArgumentParser(description='ONE Stage38B program with scientific gates and frozen model lifecycles.')
    ap.add_argument('--mode',required=True,choices=['install','selftest','inspect','prepare','approve','fit','audit-fit',
        'seal-models','evaluate','audit','freeze','verify-approved','worker-fit','worker-audit-fit'])
    ap.add_argument('--project-root',default='.')
    ap.add_argument('--run-id')
    ap.add_argument('--task-id',help=argparse.SUPPRESS)
    ap.add_argument('--preflight1')
    ap.add_argument('--preflight2')
    a=ap.parse_args()
    if a.mode=='selftest':selftest();return
    root=Path(a.project_root).resolve()
    if a.mode=='install':
        need(root.is_dir(), 'Project root does not exist')
        install_new(root)
        return
    need(root.is_dir() and (root/CODEDIR/NAME).is_file(),'Install this exact main file in the project stages/ directory')
    need((root/CODEDIR/NAME).resolve()==Path(__file__).resolve(),'Run only canonical installed Stage38B entrypoint')
    if a.mode in ('inspect','prepare'):
        p1=get_pre(root,PRE_1,a.preflight1)
        p2=get_pre(root,PRE_2,a.preflight2)
        if a.mode=='inspect':inspect(root,p1,p2)
        else:prepare(root,p1,p2)
        return
    need(a.run_id is not None,'Specify --run-id from prepare output')
    if a.mode in ('worker-fit','worker-audit-fit'):
        require_worker_environment()
        need(a.task_id is not None,'Internal worker requires task identity')
        if a.mode=='worker-fit':worker_fit(root,a.run_id,a.task_id)
        else:worker_audit_fit(root,a.run_id,a.task_id)
        return
    if a.mode in ('evaluate','audit') and os.environ.get('STAGE38B_ISOLATED_MODE') != a.mode:
        isolated_stage_mode(root,a.run_id,a.mode)
        return
    if a.mode in ('evaluate','audit'):
        require_worker_environment()
    {
      'approve':approve,'fit':fit,'audit-fit':audit_fit,
      'seal-models':seal_models,'evaluate':evaluate,'audit':audit,
      'freeze':freeze,'verify-approved':verify_approved,
    }[a.mode](root,a.run_id)

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('[STAGE38B_STOP]',type(exc).__name__,str(exc),file=sys.stderr)
        # Original partial model directory is intentionally left untouched for forensic QC.
        sys.exit(2)
