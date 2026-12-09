#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage38B R4: auditable, read-only reuse of signed R3 I3 models for target scoring.

This is a COMPLETE independent EVALUATION RECOVERY PROGRAM, not a patch to R3.

R3 models and target-access approval are immutable. The first R3 evaluation
aborted with an empty results directory because F4 string IDs and the signed
Stage10 target-feature IDs differ by a trailing '.0'. No target metrics were
written. This workflow records a new technical evaluation contract, requires
new explicit researcher approval, checks all four target ID joins after safe
normalization, and scores only the previously sealed model artifacts.

Usage after installation:
    --mode selftest
    --mode inspect --project-root ROOT
    --mode prepare --project-root ROOT
    --mode approve --project-root ROOT --run-id Stage38B_R4_...
    --mode evaluate --project-root ROOT --run-id ...
    --mode audit --project-root ROOT --run-id ...
    --mode freeze --project-root ROOT --run-id ...
    --mode verify --project-root ROOT --run-id ...

No model training, data rewriting, respondent-level export, CI, or P tests.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

R3_FILE = 'Stage 38B_Three_Predictor_Champion_Refit_and_Evaluation.py'
R3_SHA = 'b5e8e4b81f740e7fdaffec411c690f41940c357d0420c87d36ed6b9966cca2de'
PARENT_RID = 'Stage38B_20261121T054621_547431Z'
RELEASE = 'Stage38B_R4_20261121_F4_ID_NORMALIZATION_RECOVERY'
NAME = 'Stage 38B_Evaluation_Recovery_R4.py'
CODEDIR = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
QC = Path('14_Quality_Control_and_Audit/Stage38B/Evaluation_Recovery_R4')
RESULT = Path('07_Statistical_Results/Stage38B/Evaluation_Recovery_R4')
RID_RE = re.compile(r'^Stage38B_R4_\d{8}T\d{6}_\d{6}Z$')
THREAD_ENV = {'OMP_NUM_THREADS':'1', 'OPENBLAS_NUM_THREADS':'1',
              'MKL_NUM_THREADS':'1', 'VECLIB_MAXIMUM_THREADS':'1',
              'NUMEXPR_NUM_THREADS':'1', 'TOKENIZERS_PARALLELISM':'false'}
ID_PATTERN = r'^([0-9]+)\.0$'

class GateError(RuntimeError):
    pass

def need(ok, message):
    if not bool(ok):
        raise GateError('[STAGE38B_R4_BLOCK] ' + message)

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(4*1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

def encoded(x):
    return (json.dumps(x, ensure_ascii=False, indent=2, sort_keys=True,
                       allow_nan=False) + '\n').encode('utf-8')

def jload(path):
    need(Path(path).is_file(), 'Missing record: ' + str(path))
    with open(path, encoding='utf-8') as f:
        return json.load(f)

def once(path, data):
    path=Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as f:
        f.write(data)
    return sha(path)

def utc():
    return datetime.now(timezone.utc).isoformat()

def newid():
    return 'Stage38B_R4_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')

def rel(root,path):
    return Path(path).relative_to(root).as_posix()

def files(root,rid):
    need(RID_RE.fullmatch(rid or '') is not None, 'Invalid R4 evaluation run ID')
    return {
        'contract': root/QC/rid/'Stage38B_R4_Evaluation_Recovery_Contract.json',
        'approval': root/QC/rid/'Stage38B_R4_Technical_Recovery_Approval.json',
        'result': root/RESULT/rid,
        'manifest': root/RESULT/rid/'Stage38B_R4_Result_Manifest.json',
        'audit': root/QC/rid/'Stage38B_R4_Deterministic_Evaluation_Audit.json',
        'freeze': root/QC/rid/'Stage38B_R4_Scientific_Freeze_APPROVED.json',
    }

def r3_module(root):
    r3_path=root/CODEDIR/R3_FILE
    need(r3_path.is_file() and not r3_path.is_symlink(), 'Signed R3 entrypoint not found')
    need(sha(r3_path)==R3_SHA, 'Signed R3 source SHA-256 differs; do not overwrite it')
    spec=importlib.util.spec_from_file_location('stage38b_r3_readonly', r3_path)
    need(spec is not None and spec.loader is not None, 'Cannot load verified R3 source')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def legacy_chain(root, *, require_empty=True):
    """Verify the original SHA-bound frozen models without changing original files."""
    r3=r3_module(root)
    p=r3.models_sealed(root,PARENT_RID)
    old_access=jload(p['target_approval'])
    need(old_access.get('run_id')==PARENT_RID and
         old_access.get('decision')=='yes' and
         old_access.get('status')=='POST_HOC_TARGET_OUTCOME_ACCESS_APPROVED' and
         old_access.get('model_freeze_sha256')==sha(p['model_freeze']) and
         old_access.get('contract_sha256')==sha(p['plan']),
         'Original outcome-access authorization invalid')
    if require_empty:
        need(p['results'].is_dir(), 'Original failed evaluation result directory missing')
        need(not any(p['results'].iterdir()),
             'Original failed evaluation directory no longer empty: STOP for manual audit')
        need(not p['out_manifest'].exists(),
             'Original result manifest exists: not eligible for empty-result recovery')
    snap={
        'parent_run_id':PARENT_RID,
        'r3_source_sha256':R3_SHA,
        'r3_contract_sha256':sha(p['plan']),
        'r3_researcher_approval_sha256':sha(p['approval']),
        'r3_model_manifest_sha256':sha(p['model_manifest']),
        'r3_fit_audit_sha256':sha(p['fit_audit']),
        'r3_model_freeze_sha256':sha(p['model_freeze']),
        'r3_target_approval_sha256':sha(p['target_approval']),
        'parent_failed_evaluation_result_directory_empty':True,
    }
    return r3,p,snap

def codepath(root):
    expected=root/CODEDIR/NAME
    need(expected.is_file() and expected.resolve()==Path(__file__).resolve(),
         'Install R4 as a new separate program in stages; do not replace signed R3')
    return expected

def inspect(root):
    codepath(root)
    r3,p,snap=legacy_chain(root)
    need(len(r3.TASKS)==6 and len(r3.TARGETS)==4,
         'Frozen task/target matrix changed')
    need(list(r3.FEATURES)==['I5_age_years','I5_bmi_kg_m2','I5_waist_cm'],
         'Frozen predictor contract changed')
    print('[STAGE38B_R4_SIGNED_R3_SIX_MODELS_VERIFIED]',PARENT_RID)
    print('[STAGE38B_R4_ORIGINAL_FAILED_RESULT_DIRECTORY_EMPTY]')
    print('[STAGE38B_R4_NO_MODEL_REFIT_NO_TARGET_LABEL_ACCESS]')
    return snap

def prepare(root):
    snapshot=inspect(root)
    rid=newid()
    p=files(root,rid)
    contract={
        'stage':'Stage38B','release':RELEASE,'run_id':rid,
        'created_utc':utc(),'status':'PREPARED_NOT_APPROVED',
        'evaluation_source_sha256':sha(codepath(root)),
        'frozen_r3_model_and_target_authorization_chain':snapshot,
        'cause':'F4 ID strings and signed target feature ID strings differ by numeric .0 suffix',
        'prior_observation':{'US2015_2016_F4_n':3993,
            'unreconciled_id_matches':0,'normalized_id_matches':3993,
            'raw_f4_ids_unique':True,'raw_feature_ids_unique':True},
        'technical_rule':'strip surrounding whitespace then ONLY ^([0-9]+)\\.0$ to group 1',
        'technical_guards':['normalize both F4 and feature IDs','no null IDs',
           'no normalized ID collisions','one-to-one join','all F4 IDs matched in each of 4 targets',
           'all 3 predictors finite','no label-based model or threshold tuning'],
        'output_policy':'new R4 result directory only; original R3 result folder preserved empty',
        'scientific_grade':'POST_HOC_C_DESCRIPTIVE_NO_NEW_CI_OR_P',
        'no_model_retraining_or_new_model_selection':True,
        'researcher_approval_required':True,
    }
    once(p['contract'],encoded(contract))
    print('[STAGE38B_R4_PREPARED_NOT_APPROVED]',rid)
    print('[STAGE38B_R4_CONTRACT]',rel(root,p['contract']))
    return rid

def approved(root,rid,*, approval_required=True):
    src=sha(codepath(root))
    p=files(root,rid)
    c=jload(p['contract'])
    need(c.get('release')==RELEASE and c.get('run_id')==rid and
         c.get('status')=='PREPARED_NOT_APPROVED' and
         c.get('evaluation_source_sha256')==src,
         'Recovery source or contract modified after prepare')
    r3,parent,snap=legacy_chain(root)
    need(c['frozen_r3_model_and_target_authorization_chain']==snap,
         'R3 signed model/target approval provenance changed')
    if approval_required:
        a=jload(p['approval'])
        need(a.get('decision')=='yes' and a.get('run_id')==rid and
             a.get('evaluation_source_sha256')==src and
             a.get('contract_sha256')==sha(p['contract']) and
             a.get('r3_model_freeze_sha256')==sha(parent['model_freeze']),
             'Explicit R4 technical recovery approval absent/changed')
    return r3,parent,p,c

def approve(root,rid):
    r3,parent,p,c=approved(root,rid,approval_required=False)
    need(not p['approval'].exists(),'Recovery already approved')
    print('Stage38B R4: 技术性目标期 ID 规范化后的独立评价恢复。')
    print('沿用已冻结的R3六个模型；不重训、不调参、不重新筛选算法。')
    print('所有四个目标期须逐一通过ID一对一全匹配和列值检查。')
    print('保留R3失败评价空目录与原目标期访问审批；新结果只存放R4目录。')
    print('仅允许事后C层描述性比较；不提供新的确认性CI/P值。')
    try:
        response=input('批准这个R4评价恢复合同及上述限制？ 输入 yes/no：').strip().lower()
    except EOFError:
        raise GateError('Researcher interactive terminal approval required')
    need(response in ('yes','no'),'Only yes or no accepted')
    if response=='no':
        print('[STAGE38B_R4_APPROVAL_DECLINED]')
        return
    once(p['approval'],encoded({
        'stage':'Stage38B','release':RELEASE,'run_id':rid,
        'decision':'yes','status':'TECHNICAL_ID_RECONCILIATION_APPROVED',
        'contract_sha256':sha(p['contract']),
        'evaluation_source_sha256':sha(codepath(root)),
        'r3_model_freeze_sha256':sha(parent['model_freeze']),
        'r3_target_approval_sha256':sha(parent['target_approval']),
        'approved_utc':utc(),
    }))
    print('[STAGE38B_R4_EVALUATION_RECOVERY_APPROVED]',rid)

def normalize_ids(s):
    """Only normalize unambiguous integer-as-float IDs. Never coerce to float."""
    ids=s.astype('string').str.strip()
    return ids.str.replace(ID_PATTERN,r'\1',regex=True)

def checked_join(r3, local, feats, target, expected_n):
    import pandas as pd
    need(len(local)==expected_n, target+' signed F4 n changed')
    need(set(['participant_id',r3.Y,'w_eval',
        *[f'p_S{i}_{r3.TARGETS[target][0]}' for i in (5,7,10)]]).issubset(local.columns),
        target+' signed F4 missing outcome/weight/prediction fields')
    need(set(['participant_id',*r3.FEATURES]).issubset(feats.columns),
        target+' signed features missing')
    f4=local[['participant_id',r3.Y,'w_eval',
                *[f'p_S{i}_{r3.TARGETS[target][0]}' for i in (5,7,10)]]].copy()
    feat=feats[['participant_id',*r3.FEATURES]].copy()
    a=f4['participant_id'].astype('string').str.strip()
    b=feat['participant_id'].astype('string').str.strip()
    an=normalize_ids(f4['participant_id'])
    bn=normalize_ids(feat['participant_id'])
    need(an.notna().all() and bn.notna().all(),target+' null IDs after normalization')
    need(an.is_unique and bn.is_unique,target+' collision/duplicate ID after normalization')
    direct_matches=int(a.isin(set(b)).sum())
    normalized_matches=int(an.isin(set(bn)).sum())
    f4['participant_id']=an
    feat['participant_id']=bn
    merged=f4.merge(feat,on='participant_id',how='left',validate='one_to_one',indicator=True)
    need(len(merged)==expected_n and merged['_merge'].eq('both').all(),
         target+f' signed F4 IDs not fully matched after normalization ({normalized_matches}/{expected_n})')
    merged=merged.drop(columns=['_merge'])
    import numpy as np
    for variable in r3.FEATURES:
        x=pd.to_numeric(merged[variable],errors='coerce').to_numpy(float)
        need(np.isfinite(x).all(),target+' nonfinite I3 predictor '+variable)
    diag={
        'country':r3.TARGETS[target][0], 'n_f4':expected_n,
        'n_signed_target_features':len(feat),
        'raw_id_matches':direct_matches,
        'normalized_id_matches':normalized_matches,
        'normalized_f4_unique':True,
        'normalized_feature_unique':True,
        'normalized_full_one_to_one_join':True,
        'id_rule':ID_PATTERN,
        'no_individual_identifier_export':True,
    }
    print('[STAGE38B_R4_TARGET_ID_RECONCILED]',target,
          f'{normalized_matches}/{expected_n}',flush=True)
    return merged,diag

def score_all(root,rid):
    """Reproduce the frozen R3 12 paired contrasts with only a guarded ID join change."""
    r3,parent,p,c=approved(root,rid)
    m,sources=r3.verify_targets(root)
    import numpy as np
    # Validate all four one-to-one ID joins BEFORE scoring any frozen model.
    joined={}
    for target,(country,n,filename) in r3.TARGETS.items():
        local=m.target_data(root,target,sources['paths'][target])
        feats=r3.target_features(root,target,sources)
        joined[target]=checked_join(r3,local,feats,target,n)
    print('[STAGE38B_R4_FOUR_TARGET_ID_GATES_PASS]',flush=True)
    rows=[];pairs=[];inventory={}
    for target,(country,n,filename) in r3.TARGETS.items():
        merged,diagnostic=joined[target]
        y=merged[r3.Y].to_numpy(float)
        w=merged['w_eval'].to_numpy(float)
        prediction=r3.predict_models(root,parent,merged[r3.FEATURES],country)
        for tid,sid,ctry,info,method,params,source in r3.TASKS:
            if country!=ctry:continue
            original=r3.metrics(y,merged['p_'+sid].to_numpy(float),w)
            new=r3.metrics(y,prediction[tid],w)
            for variant,metric in [('ORIGINAL',original),('I3_REFIT',new)]:
                rows.append({'target':target,'country':country,'task_id':tid,
                    'original_strategy':sid,'variant':variant,
                    'method_id':method,'feature_count':3 if variant=='I3_REFIT' else int(info[1:]),
                    'statistical_grade':'POST_HOC_C_DESCRIPTIVE_NO_CI',**metric})
            pairs.append({'target':target,'country':country,
                'original_strategy':sid,'i3_task_id':tid,'n_paired':n,
                'delta_ppv20_i3_minus_original':new['ppv_at_20']-original['ppv_at_20'],
                'delta_capture20_i3_minus_original':new['capture_at_20']-original['capture_at_20'],
                'delta_brier_original_minus_i3':original['brier']-new['brier'],
                'delta_auroc_i3_minus_original':new['auroc']-original['auroc'],
                'delta_accuracy0_5_i3_minus_original':new['accuracy_at_0_5']-original['accuracy_at_0_5'],
                'confidence_interval':'NOT_ESTIMATED','p_value':'NOT_ESTIMATED',
                'scientific_grade':'POST_HOC_C_SUPPORT_ONLY'})
        diagnostic['source']=sources['paths'][target]
        diagnostic['source_method']='SIGNED_STAGE30_31_REPLAY' if target in ('KR2024','US2021_2023') else 'SIGNED_STAGE10_EVALUATION_FEATURES'
        inventory[target]=diagnostic
    need(len(rows)==24 and len(pairs)==12 and len(inventory)==4,
         'Expected four targets, 12 paired contrasts and 24 model rows')
    b=r3.eval_bytes(rows,pairs,inventory)
    b['Stage38B_R4_ID_Normalization_Provenance.json']=encoded({
        'status':'FOUR_TARGETS_NORMALIZED_IDS_ONE_TO_ONE_VERIFIED',
        'scientific_grade':'POST_HOC_C_DESCRIPTIVE_NO_CI_P',
        'parent_R3_run_id':PARENT_RID,
        'parent_R3_source_sha256':R3_SHA,
        'evaluation_R4_source_sha256':sha(codepath(root)),
        'technical_change_only':'strip whitespace and normalize integer-as-float trailing .0 in both join keys',
        'signed_model_weights_unchanged':True,
        'target_labels_unchanged':True,
        'original_F4_probabilities_unchanged':True,
        'no_individual_records_exported':True,
        'targets':inventory,
    })
    return b

def evaluate_worker(root,rid):
    approved(root,rid)
    p=files(root,rid)
    need(not p['result'].exists(),'Recovery output directory already exists; never overwrite')
    # Compute ALL results in memory before creating any output folder.
    payload=score_all(root,rid)
    p['result'].mkdir(parents=True,exist_ok=False)
    os.chmod(p['result'],0o700)
    hashes={}
    for name,data in payload.items():
        file=p['result']/name
        hashes[rel(root,file)]=once(file,data)
    once(p['manifest'],encoded({
        'stage':'Stage38B','release':RELEASE,'run_id':rid,
        'status':'R4_RECONCILED_TARGET_EVALUATION_AUDIT_PENDING',
        'parent_run_id':PARENT_RID,
        'r3_model_manifest_sha256':sha(root/'05_Modeling_and_Validation/Stage38B'/PARENT_RID/'Stage38B_Model_Manifest.json'),
        'evaluation_source_sha256':sha(codepath(root)),
        'contract_sha256':sha(p['contract']),
        'approval_sha256':sha(p['approval']),
        'outputs_sha256':hashes,'created_utc':utc(),
        'number_of_paired_comparisons':12,
        'no_respondent_level_export':True,
    }))
    print('[STAGE38B_R4_12_PAIR_CONTRASTS_COMPLETE_AUDIT_PENDING]',rid)

def audit_worker(root,rid):
    approved(root,rid)
    p=files(root,rid)
    manifest=jload(p['manifest'])
    need(manifest.get('run_id')==rid and manifest.get('release')==RELEASE and
         manifest.get('evaluation_source_sha256')==sha(codepath(root)) and
         manifest.get('contract_sha256')==sha(p['contract']) and
         manifest.get('approval_sha256')==sha(p['approval']) and
         manifest.get('status')=='R4_RECONCILED_TARGET_EVALUATION_AUDIT_PENDING',
         'Recovery result manifest signature failed')
    need(not p['audit'].exists(),'Recovery audit already exists')
    recomputed=score_all(root,rid)
    need(len(manifest['outputs_sha256'])==len(recomputed),
         'Recovery result inventory count changed')
    for name,data in recomputed.items():
        file=p['result']/name
        need(file.is_file() and manifest['outputs_sha256'].get(rel(root,file))==sha(file),
             'Recovery output hash differs: '+name)
        need(file.read_bytes()==data,'Independent deterministic rescore differs: '+name)
    once(p['audit'],encoded({
        'stage':'Stage38B','release':RELEASE,'run_id':rid,
        'status':'R4_DETERMINISTIC_RESCORING_AND_HASH_AUDIT_PASS',
        'result_manifest_sha256':sha(p['manifest']),
        'evaluation_source_sha256':sha(codepath(root)),
        'r3_model_freeze_sha256':sha(root/'14_Quality_Control_and_Audit/Stage38B/Model_Freeze'/PARENT_RID/'Stage38B_Model_Freeze_APPROVED.json'),
        'result_comparisons':12,'statistical_grade':'POST_HOC_C_DESCRIPTIVE_NO_CI_P',
        'not_independent_survey_design_statistical_inference':True,
        'audited_utc':utc(),
    }))
    print('[STAGE38B_R4_DETERMINISTIC_EVALUATION_AUDIT_PASS]',rid)

def isolated(root,rid,mode):
    need(mode in ('evaluate','audit'),'Unsupported isolated mode')
    need(os.environ.get('KMP_DUPLICATE_LIB_OK') is None,
         'Unsafe KMP_DUPLICATE_LIB_OK bypass detected')
    env=os.environ.copy()
    env.update(THREAD_ENV)
    env['STAGE38B_R4_WORKER_MODE']=mode
    worker='worker-'+mode
    print('[STAGE38B_R4_ISOLATED_STAGE_START]',mode,flush=True)
    rc=subprocess.call([sys.executable,str(codepath(root)),'--mode',worker,
       '--project-root',str(root),'--run-id',rid],env=env,cwd=str(root))
    need(rc==0, 'Isolated R4 '+mode+' exited '+str(rc)+
         '; preserve output/approval state and do not rerun')
    print('[STAGE38B_R4_ISOLATED_STAGE_PASS]',mode,flush=True)

def freeze(root,rid):
    r3,parent,p,c=approved(root,rid)
    m=jload(p['manifest']);a=jload(p['audit'])
    need(a.get('status')=='R4_DETERMINISTIC_RESCORING_AND_HASH_AUDIT_PASS' and
         a.get('result_manifest_sha256')==sha(p['manifest']) and
         a.get('evaluation_source_sha256')==sha(codepath(root)) and
         m.get('evaluation_source_sha256')==sha(codepath(root)),
         'R4 signed result and audit records incomplete')
    need(not p['freeze'].exists(),'R4 output already frozen')
    print('Stage38B R4 findings are post-hoc C-layer descriptive ONLY.')
    print('Original R3 models retained, technical ID normalization re-approved.')
    print('No new confirmatory inference or survey-design CI/P; no algorithm reselection.')
    try:
        response=input('批准R4评价结果科学冻结并保留上述限制？ 输入 yes/no：').strip().lower()
    except EOFError:
        raise GateError('Interactive researcher consent required')
    need(response in ('yes','no'),'Only yes/no accepted')
    if response=='no':
        print('[STAGE38B_R4_FREEZE_DECLINED]');return
    once(p['freeze'],encoded({
        'stage':'Stage38B','release':RELEASE,'run_id':rid,
        'decision':'yes','status':'STAGE38B_R4_POST_HOC_C_SCIENTIFIC_FREEZE_WITH_LIMITS',
        'parent_R3_run_id':PARENT_RID,
        'model_freeze_sha256':sha(parent['model_freeze']),
        'evaluation_source_sha256':sha(codepath(root)),
        'result_manifest_sha256':sha(p['manifest']),
        'result_audit_sha256':sha(p['audit']),
        'no_survey_design_inference_claim':True,
        'approved_utc':utc(),
    }))
    print('[STAGE38B_R4_SCIENTIFIC_FREEZE_WITH_LIMITS]',rid)

def verify(root,rid):
    r3,parent,p,c=approved(root,rid)
    man=jload(p['manifest']);a=jload(p['audit']);f=jload(p['freeze'])
    need(f.get('status')=='STAGE38B_R4_POST_HOC_C_SCIENTIFIC_FREEZE_WITH_LIMITS' and
         f.get('decision')=='yes' and f.get('run_id')==rid and
         f.get('model_freeze_sha256')==sha(parent['model_freeze']) and
         f.get('evaluation_source_sha256')==sha(codepath(root)) and
         f.get('result_manifest_sha256')==sha(p['manifest']) and
         f.get('result_audit_sha256')==sha(p['audit']) and
         a.get('result_manifest_sha256')==sha(p['manifest']),
         'R4 freeze/audit chain invalid')
    for name,digest in man['outputs_sha256'].items():
        path=root/name
        need(path.is_file() and path.resolve().is_relative_to(p['result'].resolve())
             and sha(path)==digest,'R4 frozen file drift '+name)
    need(len(man['outputs_sha256'])==5,'Unexpected R4 output file count')
    print('[STAGE38B_R4_VERIFIED_FROZEN_C_SUPPORT_ONLY]',rid)

def selftest():
    import pandas as pd
    a=pd.Series(['83732.0',' 01234.0 ','US-7','123.00'])
    b=normalize_ids(a).tolist()
    need(b==['83732','01234','US-7','123.00'],
         'ID normalization did not preserve leading zero or non-IDs')
    need(R3_SHA == 'b5e8e4b81f740e7fdaffec411c690f41940c357d0420c87d36ed6b9966cca2de',
         'Signed R3 SHA changed')
    print('[STAGE38B_R4_SELFTEST_PASS]')

def install(root):
    import shutil
    source=Path(__file__).resolve()
    destination=root/CODEDIR/NAME
    need(source.name==NAME, 'Downloaded recovery file name must be '+NAME)
    need(source!=destination.resolve(), 'R4 already installed; do not overwrite')
    need(not destination.exists(), 'R4 already installed; do not overwrite')
    # Verify R3 signed freeze and empty original failed output before installation.
    r3,parent,snapshot=legacy_chain(root)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('xb') as f:
        f.write(source.read_bytes())
    need(sha(destination)==sha(source),'R4 installation source SHA mismatch')
    os.chmod(destination,0o644)
    print('[STAGE38B_R4_INSTALLED_SEPARATE_FROM_SIGNED_R3]',rel(root,destination))
    print('[STAGE38B_R4_SOURCE_SHA256]',sha(destination))
    print('[STAGE38B_R4_PREPARE_AND_NEW_APPROVAL_REQUIRED]')
    print('[STAGE38B_R3_MODELS_NOT_RETRAINED_OR_MODIFIED]')

def main():
    ap=argparse.ArgumentParser(description='Auditable post-freeze Stage38B R3 target evaluation ID recovery')
    ap.add_argument('--mode',required=True,
      choices=['install','selftest','inspect','prepare','approve','evaluate','audit','freeze','verify',
               'worker-evaluate','worker-audit'])
    ap.add_argument('--project-root',default='.')
    ap.add_argument('--run-id')
    args=ap.parse_args()
    if args.mode=='selftest':
        selftest();return
    root=Path(args.project_root).resolve()
    need(root.is_dir(),'Project directory not found')
    if args.mode=='install':
        install(root);return
    if args.mode=='inspect':
        inspect(root);return
    if args.mode=='prepare':
        prepare(root);return
    need(args.run_id is not None,'Specify R4 run-id from prepare')
    if args.mode=='approve':
        approve(root,args.run_id)
    elif args.mode in ('evaluate','audit'):
        isolated(root,args.run_id,args.mode)
    elif args.mode=='worker-evaluate':
        need(os.environ.get('STAGE38B_R4_WORKER_MODE')=='evaluate',
             'Direct evaluation worker invocation prohibited')
        evaluate_worker(root,args.run_id)
    elif args.mode=='worker-audit':
        need(os.environ.get('STAGE38B_R4_WORKER_MODE')=='audit',
             'Direct audit worker invocation prohibited')
        audit_worker(root,args.run_id)
    elif args.mode=='freeze':
        freeze(root,args.run_id)
    elif args.mode=='verify':
        verify(root,args.run_id)

if __name__=='__main__':
    try:
        main()
    except Exception as e:
        print('[STAGE38B_R4_STOP]',type(e).__name__,str(e),file=sys.stderr,flush=True)
        sys.exit(2)
