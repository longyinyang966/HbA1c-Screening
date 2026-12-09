#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage24 | US full-development champion/bridge refit and transfer-update contract.

Only already frozen Stage23 S5_US/S7_US/S10_US identities are used.
Training cohort: exactly signed NHANES 2011-2014 common N=8202.

Workflow: selftest -> preflight -> prepare -> approve (yes/no) -> run/resume
          -> audit -> freeze (yes/no) -> verify-approved.

No target/validation labels, re-selection of 30 algorithms, or I9 fitting.
The bridge model method is held fixed; independently stored refits use a source
information set's Stage20-22 *inner-CV winning-parameter consensus* on a target
information set. Their future performance is NOT evaluated in Stage24.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import re
import sys
import time
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

STAGE = 'Stage24'
NAME = 'Stage 24_US_Champion_Bridge_Refit_and_Transfer_Update_Freeze.py'
STAGE23_NAME = 'Stage 23_US_Independent_Selection_and_PSU_Stability.py'
STAGE23_SHA = '061bb6586f29ea304f6d81609e421af9b3940245854abc20b902e90606c70cff'
PARENT_RUN = 'Stage23_20261118T114530_223474Z'
CODE_BASE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
US_BASE = Path('05_Modeling_and_Validation/02_US_Experiments')
APPROVAL_BASE = Path('14_Quality_Control_and_Audit/Stage24/Approvals')
SETS = ('I5', 'I7', 'I10')
STRATEGY_INFO = {'S5_US': 'I5', 'S7_US': 'I7', 'S10_US': 'I10'}
PARENT_STAGES = {'I5': 'Stage20', 'I7': 'Stage21', 'I10': 'Stage22'}
PARENT_RUNS = {
 'I5':'Stage20_20261118T034108_198521Z',
 'I7':'Stage21_20261118T065545_020369Z',
 'I10':'Stage22_20261118T085530_322726Z',
}
Y = 'Y_HbA1c_ge_5p7_candidate'
N = 8202
WINNER = 'M03'
RUN_RE = re.compile(r'^Stage24_\d{8}T\d{6}_\d{6}Z$')
PARENT_RE = re.compile(r'^Stage23_\d{8}T\d{6}_\d{6}Z$')
MODELS = {
 'S5_US': {'target_information_set':'I5','source_information_set':'I5','role':'CHAMPION'},
 'S7_US': {'target_information_set':'I7','source_information_set':'I7','role':'CHAMPION'},
 'S10_US':{'target_information_set':'I10','source_information_set':'I10','role':'CHAMPION'},
 'Bridge_A5_on_I7': {'target_information_set':'I7','source_information_set':'I5','role':'BRIDGE'},
 'Bridge_A5_on_I10':{'target_information_set':'I10','source_information_set':'I5','role':'BRIDGE'},
 'Bridge_A7_on_I10':{'target_information_set':'I10','source_information_set':'I7','role':'BRIDGE'},
}
PREFERRED_ORDER = tuple(MODELS)
PARAM_POLICY = {
 'model':'M03_ELASTIC_NET_LOGISTIC_SKLEARN_SAGA',
 'grid':'SIGNED_KOREAN_STAGE12_M03_GRID_THROUGH_STAGE13',
 'full_refit_parameter_selection':'MODAL_BEST_INNER_CV_GRID_INDEX_ACROSS_FIVE_FROZEN_OUTER_FOLDS',
 'modal_tie_1':'LOWEST_MEAN_WEIGHTED_INNER_OOF_BRIER_AMONG_FOLDS_SELECTING_INDEX',
 'modal_tie_2':'LOWEST_GRID_INDEX',
 'bridge_parameter_rule':'CARRY_SOURCE_INFORMATION_SET_CONSENSUS_PARAMS_TO_TARGET_FEATURES',
 'train_data':'FULL_SIGNED_US_2011_2014_COMMON_8202',
 'train_weight':'DEVELOPMENT_WEIGHT_DIVIDED_BY_FULL_FIT_SAMPLE_MEAN',
 'preprocessing':'SIGNED_STAGE19_FULL_TRAINING_FIT_ONLY_NO_TARGET_REESTIMATION',
 'calibration':'M03_NATIVE_LOGISTIC_PREDICT_PROBA_NO_POSTHOC_RECALIBRATION',
 'inference':'RELOAD_SIGNED_SKLEARN_ESTIMATOR_AND_SAVED_STAGE19_PREPROCESSOR_PARAMETERS',
 'bridge_interpretation':'FIXED_METHOD_WITH_SOURCE_TUNING_PARAMS_NOT_CAUSAL_ALGORITHM_EFFECT',
 'target_outcomes_accessed':False,
}
UPDATE_POLICY = {
 'version':'STAGE24_US_TO_KR_AND_US_TEMPORAL_ROUTE_V1',
 'M0':{'formula':'p_target = p_frozen','fitted_on_update_set':False},
 'M1':{'formula':'logit(p_updated) = alpha + offset(logit(p_frozen))',
       'free_parameters':['alpha'],'offset_coefficient':1.0},
 'M2':{'formula':'logit(p_updated) = alpha + beta * logit(p_frozen)',
       'free_parameters':['alpha','beta']},
 'link':'logit','probability_clip_for_update_only':1e-12,
 'update_weight':'TARGET_PERIOD_LEGAL_SURVEY_WEIGHT_TO_BE_APPROVED_IN_LATER_STAGE',
 'update_grouping':'INDEPENDENT_PSU_AWARE_UPDATE_SET; NO_SHARED_PARTICIPANTS_WITH_TARGET_EVALUATION',
 'update_training_label_use':'ONLY_IN_LATER_STAGE33_SEPARATE_UPDATE_COHORT',
 'same_target_evaluation_label_for_update_and_test':False,
 'M1_M2_parameters_fitted_in_stage24':False,
 'M0_direct_uses_frozen_US_model':True,
 'time_validation_targets':['NHANES_2015_2016','NHANES_2017_2020_MARCH','NHANES_2021_2023'],
 'US_to_KR_M0_target':'KNHANES_2024',
 'US_to_KR_M1_M2_update_period':'KNHANES_2022_2023',
 'US_to_KR_M1_M2_evaluation_period':'KNHANES_2024',
 'transfer_direction':'US_TO_KR; KR_TO_US_INDEPENDENT_KOREAN_STAGE17',
 'dynamic_fallback':'I10_IF_SCOREABLE_ELSE_I7_ELSE_I5_ELSE_NOT_SCOREABLE',
 'no_korean_or_later_us_target_outcomes_accessed_in_stage24':True,
 'measurement_gate':'REQUIRES_STAGE08_VARIABLE_HARMONIZATION_AND_LATER_TARGET_GATE',
 'no_auto_equivalence_of_questionnaire_definitions':True,
}
LIMITS = [
 'Only signed Stage23 S5_US/S7_US/S10_US numerical champions (all M03) are refitted; Stage23 champion identity is immutable.',
 'Only NHANES2011-2014 frozen 8202-person common development data and its development training weights are used; no external target data or outcomes.',
 'Five signed outer-fold inner-CV winning grid indices are aggregated by prospectively approved modal rule, not freshly optimized on target outcomes.',
 'M03 uses signed Stage13 sklearn elastic-net logistic backend and Stage19 full-development-only preprocessing; refit weights normalized to mean one.',
 'No posthoc model calibration is fitted: M03 native predicted probabilities are frozen; later M1/M2 recalibration is only a contract.',
 'S5/S7/S10 remain separate fitted models despite identical M03 algorithm IDs and potential coincidence of optimal hyperparameters.',
 'Three separately registered bridge refits hold a source information-set tuning configuration fixed on an expanded target feature set.',
 'Bridge contrasts are descriptive conditional model-strategy comparisons, not a causal decomposition of algorithm complexity.',
 'No development resubstitution predictions may be reported as OOF scores or validation performance; Stage20-23 OOF remains unchanged.',
 'Full-sample estimator is serialized in joblib and independently reload-verified; model artifacts and code use SHA256; untrusted joblib must never be loaded.',
 'M0 predictions use frozen model unchanged; M1 update only intercept and M2 update intercept/slope on later independent update cohorts.',
 'Target evaluation periods and KR2024 outcome never calibrate, tune, train or select any Stage24 model.',
 'US->KR transport must first pass Stage08 variable and measurement harmonization gates, including education and smoking definitions.',
 'This Stage24 specific parameter-consensus and bridge-parameter policy is prospectively approved for refit, not retroactively represented as earlier preregistration.',
 'Scientific yes/no is a local recorded researcher declaration, not authenticated digital identity.',
]


def need(ok, msg):
    if not bool(ok):
        raise RuntimeError('[STAGE24_BLOCK] ' + str(msg))


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1048576), b''):
            h.update(b)
    return h.hexdigest()


def rel(root,path):
    p=Path(path).resolve(); r=root.resolve()
    need(p.is_relative_to(r), 'Path outside project: '+str(path))
    return p.relative_to(r).as_posix()


def readj(path):
    p=Path(path)
    need(p.is_file(), 'Missing JSON: '+str(path))
    d=json.loads(p.read_text(encoding='utf-8-sig'))
    need(isinstance(d,dict), 'Expected JSON object '+str(path))
    return d


def jbytes(obj):
    return (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode('utf-8')


def write_once(p, b):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    need(not p.exists(), 'Refuse overwrite prior source/result: '+str(p))
    with p.open('xb') as f: f.write(b)


def import_source(path, key):
    spec=importlib.util.spec_from_file_location(key,path)
    need(spec is not None and spec.loader is not None,'Cannot import signed source: '+str(path))
    mod=importlib.util.module_from_spec(spec)
    sys.modules[key]=mod
    spec.loader.exec_module(mod)
    return mod


def runpath(root,runid):
    need(bool(runid) and RUN_RE.fullmatch(runid),'Specify real exact Stage24 run ID')
    b=(root/US_BASE).resolve();p=(b/runid).resolve()
    need(p.parent==b and p.is_dir(),'Missing Stage24 run '+str(runid))
    return p


def yesno(msg):
    try: x=input(msg+' 输入 yes/no：').strip().lower()
    except EOFError as exc:
        raise RuntimeError('Interactive terminal required: do not run yes/no inside a Python heredoc') from exc
    need(x in ('yes','no'),'Input exactly yes or no')
    return x=='yes'


def signed_parent(root, parent_id, verify=True, data=True):
    need(parent_id == PARENT_RUN and bool(PARENT_RE.fullmatch(parent_id)),
         'Stage24 accepts only the actual signed Stage23 winner run')
    code=root/CODE_BASE/STAGE23_NAME
    need(code.is_file() and sha(code)==STAGE23_SHA,
         'Stage23 source differs from signed/installed ACTIVE version')
    s23=import_source(code,'stage23_signed_stage24')
    folder=(root/US_BASE/parent_id).resolve()
    need(folder.is_dir(), 'Signed Stage23 run absent')
    approval=root/'14_Quality_Control_and_Audit/Stage23/Approvals'/parent_id/'Stage23_Scientific_Freeze_APPROVED.json'
    man=folder/'Stage23_Manifest.json'
    sm=folder/'US_Three_Strategies_Manifest.json'
    a=readj(approval);m=readj(man);strategies=readj(sm)
    need(a.get('decision')=='yes' and a.get('run_id')==parent_id and
         a.get('manifest_sha256')==sha(man) and
         a.get('code_sha256')==STAGE23_SHA and
         m.get('source_code_sha256')==STAGE23_SHA and
         m.get('run_id')==parent_id and
         strategies.get('strategy_ids')==['S5_US','S7_US','S10_US'] and
         strategies.get('numeric_development_champions_only') is True and
         all(strategies['strategies'][sid]['method_id']==WINNER for sid in STRATEGY_INFO) and
         all(strategies['strategies'][sid]['information_set']==is_ for sid,is_ in STRATEGY_INFO.items()) and
         a.get('strategies')=={sid:WINNER for sid in STRATEGY_INFO},
         'Stage23 approved model identity, source or output hash mismatch')
    if verify:
        s23.verify_approved(root,parent_id)
        print('[PASS] Stage23 science freeze and 90-OOF chain independently re-audited',flush=True)
    result={'s23':s23,'folder':folder,'approval':approval,'manifest':man,'strategies_path':sm,
            'strategies':strategies,'parent_id':parent_id,'stage23_code':code}
    if data:
        # Reuse real signed Stage22 data loader. It carries Stage21 -> Stage20 ->
        # Stage19 -> Stage18 -> Stage10 validations, preserving exact code paths.
        s22=import_source(root/CODE_BASE/s23.PARENTS['I10'][2],'stage22_signed_stage24')
        info=s22.inputs(root,s23.PARENTS['I7'][1],full=False,with_data=True)
        d=info['data']
        need(len(d)==N and int(d[Y].sum())==2593 and
             not d[['period','participant_id']].duplicated().any() and
             all(c in d.columns for c in info['m19'].I10) and
             d.development_weight.gt(0).all() and
             np.isfinite(d.development_weight.to_numpy(float)).all() and
             d['group_key'].nunique()>=30,
             'Signed 8202-person full-development training data invalid')
        need(s23.PARENTS['I5'][1]==PARENT_RUNS['I5'] and
             s23.PARENTS['I7'][1]==PARENT_RUNS['I7'] and
             s23.PARENTS['I10'][1]==PARENT_RUNS['I10'],
             'Signed Stage23 upstream runs mismatch')
        result.update(info=info,s22=s22,data=d)
    return result


def params_from_outer_folds(root, upstream, info):
    """No target labels or target evaluations are read to pick hyperparameters."""
    grid=info['grids'][WINNER]
    need(len(grid)>0,'Signed M03 hyperparameter grid empty')
    chosen={}; evidence={}
    for is_ in SETS:
        parent=root/US_BASE/PARENT_RUNS[is_]
        status=readj(parent/'Status_M03.json')
        need(status.get('selection_eligible') is True and
             status.get('status')=='SUCCEEDED' and
             status.get(f'{is_}_oof_weighted_brier') is not None,
             'Signed selected M03 is not successful/eligible: '+is_)
        rows=[]
        for k in range(5):
            p=parent/'Method_Work'/'M03'/f'Outer_{k}_Meta.json'
            m=readj(p); bc=m['best_candidate']
            idx=int(bc['grid_index']); score=float(bc['weighted_inner_oof_brier'])
            need(m['method_id']==WINNER and m['outer_fold']==k and
                 0<=idx<len(grid) and bc['params']==grid[idx] and np.isfinite(score),
                 'Selected M03 inner-CV winning grid evidence invalid: '+str(p))
            rows.append({'outer_fold':k,'grid_index':idx,'params':grid[idx],
                         'weighted_inner_oof_brier':score,
                         'signed_outer_meta_sha256':sha(p)})
        selected=consensus(rows)
        need(grid[selected]==rows[next(i for i,r in enumerate(rows) if r['grid_index']==selected)]['params'],
             'M03 signed grid consensus invalid')
        chosen[is_]={'method_id':WINNER,'grid_index':selected,'params':grid[selected],
                    'votes':{str(k):int(v) for k,v in sorted(Counter(q['grid_index'] for q in rows).items())},
                    'source':'FIVE_FROZEN_OUTER_FOLD_INNER_CV_WINNERS_NOT_EXTERNAL_OOF'}
        evidence[is_]=rows
    return chosen,evidence


def consensus(rows):
    need(len(rows)==5 and {r['outer_fold'] for r in rows}==set(range(5)),
         'Exactly five signed outer-fold best inner-CV configurations required')
    votes=Counter(int(r['grid_index']) for r in rows)
    best=max(votes.values())
    tied=[idx for idx,c in votes.items() if c==best]
    def key(idx):
        scores=[float(r['weighted_inner_oof_brier']) for r in rows if int(r['grid_index'])==idx]
        need(scores and all(np.isfinite(scores)), 'Missing valid inner scores')
        return (float(np.mean(scores)),int(idx))
    return min(tied,key=key)


def source_hashes(root,upstream,info,evidence):
    paths=[upstream[x] for x in ('stage23_code','approval','manifest','strategies_path')]
    p=upstream['folder']
    paths.extend([p/'Stage23_Execution_Contract.json',p/'Stage23_Prospective_Approval.json',
                  p/'Stage23_Scientific_Gate.json',p/'US_Winner_RunnerUp.csv',
                  p/'Stage23_Prospective_Selection_Plan.json',
                  root/CODE_BASE/upstream['s23'].PARENTS['I10'][2],
                  root/CODE_BASE/upstream['s23'].PARENTS['I7'][2],
                  root/CODE_BASE/upstream['s23'].PARENTS['I5'][2],
                  root/CODE_BASE/'Stage 19_US_Foldwise_Preprocessing_30_Methods_and_Eligibility.py'])
    paths.extend([root/US_BASE/PARENT_RUNS[s]/'Status_M03.json' for s in SETS])
    paths.extend([root/US_BASE/PARENT_RUNS[s]/'Method_Work/M03'/f'Outer_{k}_Meta.json'
                  for s in SETS for k in range(5)])
    paths.append(info['frozen'])
    result={}
    for path in paths:
        need(path.is_file(),'Stage24 training source missing: '+str(path))
        result[rel(root,path)]=sha(path)
    return dict(sorted(result.items()))


def load_context(root,parent_id,verify=True):
    up=signed_parent(root,parent_id,verify=verify,data=True)
    c,e=params_from_outer_folds(root,up,up['info'])
    hashes=source_hashes(root,up,up['info'],e)
    return up,c,e,hashes


def preflight(root,parent_id):
    up,c,e,h=load_context(root,parent_id,verify=True)
    need(all(c[s]['method_id']==WINNER for s in SETS),'M03 identity changed')
    for s in SETS:
        print('[CONSENSUS]',s,WINNER,'grid_index',c[s]['grid_index'],
              'params',c[s]['params'],'votes',c[s]['votes'])
    print('[PREFLIGHT_PASS] Stage23 signed and Stage20-22 best inner-CV grid evidence verified; sources:',len(h))
    print('[NO_REFIT] Read-only preflight; NO Stage24 model fitted')


def prepare(root,parent_id):
    up,c,e,h=load_context(root,parent_id,verify=True)
    runid='Stage24_'+stamp()
    out=root/US_BASE/runid
    out.mkdir(parents=True,exist_ok=False)
    plan={'stage':STAGE,'run_id':runid,'parent_stage23_run':parent_id,
          'country':'NHANES','development_periods':['2011_2012','2013_2014'],
          'development_n':N,'positive_n':2593,'champion_method_ids':{x:WINNER for x in STRATEGY_INFO},
          'information_sets':list(SETS),'models':MODELS,'model_order':list(PREFERRED_ORDER),
          'refit_params':c,'outer_inner_cv_evidence':e,
          'hyperparameter_policy':PARAM_POLICY,'update_policy':UPDATE_POLICY,
          'limitations':LIMITS,'status':'PREPARED_NOT_APPROVED',
          'external_target_outcomes_accessed':False,'created_utc':datetime.now(timezone.utc).isoformat()}
    write_once(out/'Stage24_Prospective_Refit_Plan.json',jbytes(plan))
    contract={'stage':STAGE,'run_id':runid,'parent_stage23_run':parent_id,
              'code_sha256':sha(Path(__file__).resolve()),
              'plan_sha256':sha(out/'Stage24_Prospective_Refit_Plan.json'),
              'source_sha256':h,'stage23_scientific_approval_sha256':sha(up['approval']),
              'stage23_manifest_sha256':sha(up['manifest']),
              'country':'NHANES','training_sample_n':N,
              'development_training_weight':'development_weight',
              'external_target_outcomes_accessed':False,
              'not_cryptographically_authenticated':True,
              'created_utc':datetime.now(timezone.utc).isoformat()}
    write_once(out/'Stage24_Execution_Contract.json',jbytes(contract))
    print('[PREPARED_NOT_APPROVED] Stage24 full-refit/update contract created; no models fitted')
    print('[RUN_ID]',runid)
    print('[RUN_DIRECTORY]',out)


def check_plan(root,run,parent_id,approved=False,verify=True):
    up,c,e,h=load_context(root,parent_id,verify=verify)
    plan=readj(run/'Stage24_Prospective_Refit_Plan.json')
    contract=readj(run/'Stage24_Execution_Contract.json')
    need(plan.get('stage')==STAGE and plan.get('run_id')==run.name and
         plan.get('parent_stage23_run')==parent_id and
         plan.get('development_n')==N and plan.get('models')==MODELS and
         plan.get('model_order')==list(PREFERRED_ORDER) and
         plan.get('refit_params')==c and plan.get('outer_inner_cv_evidence')==e and
         plan.get('hyperparameter_policy')==PARAM_POLICY and
         plan.get('update_policy')==UPDATE_POLICY and plan.get('limitations')==LIMITS and
         plan.get('status')=='PREPARED_NOT_APPROVED' and
         plan.get('external_target_outcomes_accessed') is False and
         contract.get('code_sha256')==sha(Path(__file__).resolve()) and
         contract.get('run_id')==run.name and
         contract.get('parent_stage23_run')==parent_id and
         contract.get('source_sha256')==h and
         contract.get('plan_sha256')==sha(run/'Stage24_Prospective_Refit_Plan.json') and
         contract.get('stage23_scientific_approval_sha256')==sha(up['approval']) and
         contract.get('stage23_manifest_sha256')==sha(up['manifest']) and
         contract.get('external_target_outcomes_accessed') is False,
         'Stage24 signed source, prospective plan or SHA256 changed')
    if approved:
        a=readj(run/'Stage24_Prospective_Approval.json')
        need(a.get('decision')=='yes' and a.get('run_id')==run.name and
             a.get('code_sha256')==contract['code_sha256'] and
             a.get('plan_sha256')==contract['plan_sha256'] and
             a.get('source_sha256')==contract['source_sha256'] and
             a.get('accepted_limits')==LIMITS and a.get('local_yes_no_only') is True,
             'Stage24 actual prior yes/no approval absent or invalid')
    return up,c,e,h,plan,contract


def approve(root,runid,parent_id):
    out=runpath(root,runid)
    up,c,e,h,plan,contract=check_plan(root,out,parent_id,verify=True)
    need(not (out/'Stage24_Prospective_Approval.json').exists(),
         'Stage24 approval already recorded; refuse overwrite')
    need(not (out/'Models').exists(),'Model artifacts exist before approval')
    print('Stage24 PRE-REFIT REVIEW: NHANES 2011-2014 N=8202, Y events=2593')
    print('SIGNED Stage23:',parent_id)
    for is_ in SETS:
        print(is_,'S'+is_[1:]+'_US',WINNER,'inner-CV modal grid',c[is_]['grid_index'],c[is_]['params'])
    print('MODELS:',', '.join(PREFERRED_ORDER))
    print('M0/M1/M2: ONLY prospective bridge/update contract, never target-label fitting now')
    for i,text in enumerate(LIMITS,1): print(i,text)
    if not yesno('是否接受Stage24全样本重拟合、桥接及更新合同与限制？'):
        print('[BLOCK] Answered no: Stage24 model fitting NOT authorized');return
    a={'stage':STAGE,'run_id':runid,'decision':'yes','status':'STAGE24_REFIT_PROSPECTIVELY_APPROVED_WITH_LIMITS',
       'approved_utc':datetime.now(timezone.utc).isoformat(),
       'code_sha256':contract['code_sha256'],'plan_sha256':contract['plan_sha256'],
       'source_sha256':contract['source_sha256'],'accepted_limits':LIMITS,
       'local_yes_no_only':True,'not_digital_signature':True}
    write_once(out/'Stage24_Prospective_Approval.json',jbytes(a))
    print('[PROSPECTIVE_APPROVED_WITH_LIMITS] Stage24 six full-development refits authorized')


def make_mod(up, info_set):
    info=up['info'];kr13=info['kr13'];m19=info['m19']
    need(info_set in SETS,'Unregistered information set')
    s22=up['s22']
    if info_set=='I5':
        mod=info['signed20']['s20'].make_adapter(info)
    elif info_set=='I7':
        mod=info['signed21']['s21'].adapter(info)
    else:
        mod=s22.adapter(info)
    need(mod.SETS['I5']==getattr(m19,info_set),
         'Full refit and signed Stage19 feature map differ')
    return mod


def export_spec(fit,mid,info_set,source_set,params,features):
    need(mid==WINNER and fit['trained_weight_applied'] is True and
         fit['weight_policy']=='WEIGHTED_FIT',
         'M03 final refit must use full training development weights')
    prep=fit['prep'];est=fit['model']
    need(prep.information_set==info_set and prep.mode=='linear' and
         prep.parameters and list(prep.features)==list(features),
         'Signed full fit training-only Stage19 preprocessing invalid')
    need(est.__class__.__name__=='LogisticRegression' and
         est.get_params()['penalty']=='elasticnet' and
         est.get_params()['solver']=='saga' and
         est.get_params()['l1_ratio']==params['l1_ratio'] and
         float(est.get_params()['C'])==float(params['C']) and
         list(est.classes_)==[0,1],
         'Signed Stage13 M03 estimator configuration invalid')
    transformed=prep.transform(pd.DataFrame(columns=features))
    names=transformed.columns.tolist()
    # Stage19 transform on an empty input has proper output shape but validation
    # may change; derive feature names from estimator when available instead.
    if hasattr(est,'feature_names_in_'):
        names=list(est.feature_names_in_)
    need(est.coef_.shape==(1,len(names)) and np.isfinite(est.coef_).all() and
         np.isfinite(est.intercept_).all(), 'Fitted coefficient schema invalid')
    return {
        'method_id':mid,'algorithm_name':'Elastic Net Logistic Regression',
        'information_set':info_set,'source_tuning_information_set':source_set,
        'features':list(features),'feature_columns':names,
        'stage19_preprocessor_mode':'linear',
        'stage19_preprocessor_parameters':prep.parameters,
        'trained_grid_params':params,'estimator_type':'sklearn.linear_model.LogisticRegression',
        'estimator_parameters':{'penalty':'elasticnet','solver':'saga',
                                'C':float(params['C']),'l1_ratio':float(params['l1_ratio'])},
        'coefficients':np.asarray(est.coef_,float).tolist(),
        'intercept':np.asarray(est.intercept_,float).tolist(),
        'classes':[0,1],
        'weight_policy':'DEVELOPMENT_WEIGHT_NORMALIZED_MEAN_ONE_FULL_SAMPLE',
        'calibration':'NATIVE_LOGISTIC_NO_POSTHOC_CALIBRATOR',
        'refit_training_sample_n':N,
        'not_oof_predictions':True,
        'no_target_label_access':True,
    }


def reconstruct_preprocessor(spec,m19):
    need(spec['method_id']==WINNER and spec['information_set'] in SETS and
         spec['stage19_preprocessor_mode']=='linear','Unknown/faulty refit model')
    pp=m19.FoldwisePreprocessor(spec['information_set'],'linear')
    need(list(pp.features)==spec['features'], 'Serialized Stage19 canonical features mismatch')
    pp.parameters=spec['stage19_preprocessor_parameters']
    return pp


def predict_reload(modeldir,X,m19,verify_hashes=None):
    """Public Stage24 inference function; only passed feature frame is accessed."""
    import joblib
    folder=Path(modeldir)
    model_path=folder/'Estimator.joblib';spec_path=folder/'Model_Spec.json'
    if verify_hashes is not None:
        need(verify_hashes.get('Estimator.joblib')==sha(model_path) and
             verify_hashes.get('Model_Spec.json')==sha(spec_path),
             'Model files changed from signed manifest')
    spec=readj(spec_path)
    need(all(c in X.columns for c in spec['features']), 'Prediction feature missing')
    pp=reconstruct_preprocessor(spec,m19)
    matrix=pp.transform(X[spec['features']])
    need(matrix.columns.tolist()==spec['feature_columns'],
         'Reloaded Stage19 feature column ordering changed')
    model=joblib.load(model_path)
    need(model.__class__.__name__=='LogisticRegression' and
         getattr(model,'n_features_in_',None)==len(spec['feature_columns']) and
         np.allclose(model.coef_,spec['coefficients'],rtol=0,atol=0) and
         np.allclose(model.intercept_,spec['intercept'],rtol=0,atol=0) and
         list(model.classes_)==[0,1],
         'Rehydrated model and readable coefficients inconsistent')
    p=np.asarray(model.predict_proba(matrix)[:,1],dtype=np.float64)
    need(len(p)==len(X) and np.isfinite(p).all() and (p>=0).all() and (p<=1).all(),
         'Refit model returned invalid prediction probabilities')
    return p


def fit_one(root,run,up,plan,model_id):
    import joblib
    need(model_id in MODELS,'Unregistered Stage24 model')
    folder=run/'Models'/model_id
    need(not folder.exists(), 'Model already exists; use --mode resume')
    folder.mkdir(parents=True,exist_ok=False)
    rules=MODELS[model_id]
    target=rules['target_information_set'];source=rules['source_information_set']
    params=plan['refit_params'][source]['params']
    model_adapter=make_mod(up,target)
    kr13=up['info']['kr13'];data=up['data']
    fitted=kr13.model_fit(model_adapter,WINNER,params,data,folder/'Fit_Workspace',
                          {'allow_unweighted':False,'allow_automl_exploratory':False,
                           'allow_pytabkit_wrapper':False})
    features=list(getattr(up['info']['m19'],target))
    X=data[features]
    p1=kr13.model_predict(fitted,WINNER,data,model_adapter)
    need(len(p1)==N,'Full fit prediction shape mismatch')
    spec=export_spec(fitted,WINNER,target,source,params,features)
    joblib.dump(fitted['model'],folder/'Estimator.joblib',compress=3)
    write_once(folder/'Model_Spec.json',jbytes(spec))
    digest={'Estimator.joblib':sha(folder/'Estimator.joblib'),
            'Model_Spec.json':sha(folder/'Model_Spec.json')}
    p2=predict_reload(folder,X,up['info']['m19'],verify_hashes=digest)
    diff=float(np.max(np.abs(np.asarray(p1)-np.asarray(p2))))
    need(diff<=1e-12,'Reload prediction != actual Stage13 fitted model output')
    probs=pd.DataFrame({'period':data.period.astype(str),
                        'participant_id':data.participant_id.astype(str),
                        'p_full_development_resubstitution_probe':p2})
    write_once(folder/'Reload_Probe.csv',
               probs.to_csv(index=False,float_format='%.17g').encode('utf-8-sig'))
    meta={'model_id':model_id,'role':rules['role'],'method_id':WINNER,
          'target_information_set':target,'source_tuning_information_set':source,
          'source_grid_index':plan['refit_params'][source]['grid_index'],
          'source_grid_params':params,'trained_n':N,
          'training_weight_mean_before_normalization':float(np.mean(data.development_weight)),
          'training_weight_applied':True,'training_weight_policy':fitted['weight_policy'],
          'preprocessor_fingerprint':fitted['prep'].fingerprint(),
          'training_only_no_external_outcomes':True,
          'resubstitution_not_a_valid_performance_estimate':True,
          'fit_reload_max_abs_probability_difference':diff,
          'model_input_sha256':digest,
          'resubstitution_probe_sha256':sha(folder/'Reload_Probe.csv'),
          'trained_utc':datetime.now(timezone.utc).isoformat(),
          'python_version':sys.version.split()[0],
          'sklearn_version':__import__('sklearn').__version__,
          'joblib_version':joblib.__version__,
          'numpy_version':np.__version__,
          'pandas_version':pd.__version__,
    }
    write_once(folder/'Fit_Meta.json',jbytes(meta))
    print('[REFIT_COMPLETE]',model_id,target,'params',params,'reloaded diff',format(diff,'.4g'),flush=True)


def verify_model_folder(folder,up,rule,plan,strict_probe=True):
    need(folder.is_dir() and all((folder/n).is_file() for n in
         ('Estimator.joblib','Model_Spec.json','Fit_Meta.json','Reload_Probe.csv')),
         'Incomplete frozen model artifact: '+str(folder))
    meta=readj(folder/'Fit_Meta.json');spec=readj(folder/'Model_Spec.json')
    model_id=folder.name;source=rule['source_information_set'];target=rule['target_information_set']
    need(meta.get('model_id')==model_id and meta.get('method_id')==WINNER and
         meta.get('role')==rule['role'] and meta.get('trained_n')==N and
         meta.get('training_weight_applied') is True and
         meta.get('training_only_no_external_outcomes') is True and
         meta.get('resubstitution_not_a_valid_performance_estimate') is True and
         meta.get('target_information_set')==target and
         meta.get('source_tuning_information_set')==source and
         meta.get('source_grid_params')==plan['refit_params'][source]['params'] and
         meta.get('source_grid_index')==plan['refit_params'][source]['grid_index'] and
         meta.get('model_input_sha256')=={
             'Estimator.joblib':sha(folder/'Estimator.joblib'),
             'Model_Spec.json':sha(folder/'Model_Spec.json')} and
         meta.get('resubstitution_probe_sha256')==sha(folder/'Reload_Probe.csv') and
         spec.get('information_set')==target and
         spec.get('source_tuning_information_set')==source and
         spec.get('trained_grid_params')==plan['refit_params'][source]['params'] and
         spec.get('features')==list(getattr(up['info']['m19'],target)) and
         spec.get('no_target_label_access') is True and
         spec.get('not_oof_predictions') is True,
         'Model metadata/source/sha/weights discrepant: '+model_id)
    if strict_probe:
        d=up['data']
        p=predict_reload(folder,d[spec['features']],up['info']['m19'],meta['model_input_sha256'])
        saved=pd.read_csv(folder/'Reload_Probe.csv',dtype={'period':str,'participant_id':str})
        need(len(saved)==N and not saved[['period','participant_id']].duplicated().any() and
             saved.period.astype(str).tolist()==d.period.astype(str).tolist() and
             saved.participant_id.astype(str).tolist()==d.participant_id.astype(str).tolist() and
             np.allclose(saved.p_full_development_resubstitution_probe.to_numpy(float),p,rtol=0,atol=1e-12),
             'Frozen model reloaded predictions/keys differ: '+model_id)
        need(meta['fit_reload_max_abs_probability_difference']<=1e-12,
             'Full model train/reload inconsistency')
    return meta


def seal(root,run,up,plan,contract):
    for name,rule in MODELS.items():
        verify_model_folder(run/'Models'/name,up,rule,plan,strict_probe=True)
    need(not (run/'Stage24_Manifest.json').exists(),
         'Already sealed; re-audit instead of overwriting')
    champions={key:{'method_id':WINNER,'model_relative_dir':f'Models/{key}',
                    'features':list(getattr(up['info']['m19'],info)),
                    'refit_parameter_source':info,
                    'selected_grid_index':plan['refit_params'][info]['grid_index']}
               for key,info in STRATEGY_INFO.items()}
    bridges={key:{'method_id':WINNER,'model_relative_dir':f'Models/{key}',
                  'role':'INDEPENDENT_SOURCE_PARAM_BRIDGE_REFIT',
                  'source_tuning_information_set':v['source_information_set'],
                  'target_feature_information_set':v['target_information_set'],
                  'contrast_interpretation':'FIXED_ALGORITHM_AND_SOURCE_PARAMS_NOT_CAUSAL_ALGORITHM_COMPLEXITY'}
             for key,v in MODELS.items() if v['role']=='BRIDGE'}
    write_once(run/'US_Frozen_S5_S7_S10.json',jbytes({
        'stage':STAGE,'country':'NHANES','development_n':N,
        'parent_stage23_run':up['parent_id'],
        'algorithms_selected_at_stage23':{x:WINNER for x in STRATEGY_INFO},
        'strategies':champions,'frozen_parameter_source':'SIGNED_5_FOLD_INNER_CV_MODAL_CONSENSUS',
        'development_predictions_are_not_external_validation':True,
    }))
    write_once(run/'US_Bridge_Models.json',jbytes({
        'stage':STAGE,'parent_stage23_run':up['parent_id'],
        'bridge_models':bridges,
        'five_to_ten_identity':
        'B(a5,I5)-B(a10,I10) = [B(a5,I5)-B(a5,I10)] + [B(a5,I10)-B(a10,I10)]',
        'all_winners_share_algorithm_id':True,
        'parameter_configurations_may_differ_by_source_set':True,
        'do_not_assert_algorithm_complexity_contribution':True,
        'no_bridge_performance_evaluated_in_stage24':True,
    }))
    write_once(run/'US_Transfer_Update_Contract.json',jbytes({
        'stage':STAGE,'parent_stage23_run':up['parent_id'],
        'policy':UPDATE_POLICY,'model_update_parameters_fit_in_stage24':False,
        'target_outcomes_accessed_in_stage24':False,
        'consented_development_model_freezes':list(STRATEGY_INFO),
        'do_not_change_external_target_definitions_without_stage08_review':True,
    }))
    write_once(run/'Stage24_Scientific_Gate.json',jbytes({
        'stage':STAGE,'run_id':run.name,'country':'NHANES','full_refit_models':6,
        'frozen_champions':3,'registered_bridge_models':3,
        'training_n':N,'training_positive_n':2593,
        'development_weights_used':True,'external_target_outcomes_accessed':False,
        'clinical_or_crossnational_validation_performed':False,
        'model_recalibration_M1_M2_performed':False,
        'status':'SEALED_PENDING_INDEPENDENT_AUDIT_AND_SCIENCE_FREEZE',
        'limitations':LIMITS,
    }))
    write_once(run/'Stage24_Code_Registry_Entry.json',jbytes({
        'stage_id':STAGE,'role':'ACTIVE','entry_relative_path':rel(root,Path(__file__).resolve()),
        'source_sha256':sha(Path(__file__).resolve()),
        'run_id':run.name,'parent_stage23_run':up['parent_id'],
        'history_policy':'KEEP_PREVIOUS_ACTIVE_CODE_AND_FAILED_RUNS_IMMUTABLE',
        'approval_pending':True,'limitations':LIMITS,
    }))
    outputs={rel(root,p):sha(p) for p in sorted(run.rglob('*'))
             if p.is_file() and p.name!='Stage24_Manifest.json'}
    manifest={
        'stage':STAGE,'run_id':run.name,'country':'NHANES',
        'parent_stage23_run':up['parent_id'],'parent_stage23_approval_sha256':sha(up['approval']),
        'parent_stage23_manifest_sha256':sha(up['manifest']),
        'training_data_role':'DEVELOPMENT_ONLY','development_periods':['2011_2012','2013_2014'],
        'common_n':N,'positive_n':2593,
        'training_weight':'development_weight_normalized_mean_one',
        'evaluation_weight_not_used_for_full_model_fit':True,
        'method_id':WINNER,'frozen_champions':3,'bridge_refits':3,
        'code_sha256':sha(Path(__file__).resolve()),
        'execution_contract_sha256':sha(run/'Stage24_Execution_Contract.json'),
        'prospective_approval_sha256':sha(run/'Stage24_Prospective_Approval.json'),
        'source_sha256':contract['source_sha256'],
        'outputs_sha256':outputs,
        'external_target_outcomes_accessed':False,
        'status':'SEALED_INDEPENDENT_AUDIT_AND_SCIENCE_FREEZE_PENDING',
        'created_utc':datetime.now(timezone.utc).isoformat(),
    }
    write_once(run/'Stage24_Manifest.json',jbytes(manifest))
    print('[STAGE24_RUN_COMPLETE] 3 champions + 3 registered bridge full refits; all disk-reloaded')
    print('[OUTPUT]',run)
    print('[BLOCK] Stage24 audit and scientific freeze required before downstream validation')


def execute(root,runid,parent_id):
    run=runpath(root,runid)
    need(not (run/'Stage24_Manifest.json').exists(),
         'Already sealed; cannot rerun/overwrite Stage24')
    up,c,e,h,plan,contract=check_plan(root,run,parent_id,approved=True,verify=True)
    for name,rule in MODELS.items():
        folder=run/'Models'/name
        if folder.is_dir():
            try:
                verify_model_folder(folder,up,rule,plan,strict_probe=True)
                print('[CACHED_VERIFIED]',name,flush=True)
                continue
            except Exception as exc:
                # Preserve all incomplete/mismatched outputs; never silently
                # rewrite signed paths. Make researcher inspect damaged runs.
                raise RuntimeError('Existing Stage24 model folder invalid: '+name+
                    '; preserve this run as failure and create a new run. '+str(exc)) from exc
        print('[START_REFIT]',name,flush=True)
        fit_one(root,run,up,plan,name)
    seal(root,run,up,plan,contract)


def audit(root,runid,parent_id):
    run=runpath(root,runid)
    up,c,e,h,plan,contract=check_plan(root,run,parent_id,approved=True,verify=True)
    m=readj(run/'Stage24_Manifest.json')
    need(m.get('stage')==STAGE and m.get('run_id')==runid and
         m.get('parent_stage23_run')==parent_id and
         m.get('parent_stage23_approval_sha256')==sha(up['approval']) and
         m.get('parent_stage23_manifest_sha256')==sha(up['manifest']) and
         m.get('code_sha256')==sha(Path(__file__).resolve()) and
         m.get('execution_contract_sha256')==sha(run/'Stage24_Execution_Contract.json') and
         m.get('prospective_approval_sha256')==sha(run/'Stage24_Prospective_Approval.json') and
         m.get('source_sha256')==h and
         m.get('common_n')==N and m.get('positive_n')==2593 and
         m.get('frozen_champions')==3 and m.get('bridge_refits')==3 and
         m.get('external_target_outcomes_accessed') is False and
         m.get('evaluation_weight_not_used_for_full_model_fit') is True and
         m.get('status')=='SEALED_INDEPENDENT_AUDIT_AND_SCIENCE_FREEZE_PENDING',
         'Stage24 sealed manifest/lineage invalid')
    for name,rule in MODELS.items():
        verify_model_folder(run/'Models'/name,up,rule,plan,strict_probe=True)
    out={rel(root,p):sha(p) for p in sorted(run.rglob('*'))
         if p.is_file() and p.name!='Stage24_Manifest.json'}
    need(m.get('outputs_sha256')==out,'Stage24 sealed output set/SHA changed')
    champions=readj(run/'US_Frozen_S5_S7_S10.json')
    bridges=readj(run/'US_Bridge_Models.json')
    update=readj(run/'US_Transfer_Update_Contract.json')
    gate=readj(run/'Stage24_Scientific_Gate.json')
    registry=readj(run/'Stage24_Code_Registry_Entry.json')
    need(champions.get('parent_stage23_run')==parent_id and
         set(champions.get('strategies',{}))==set(STRATEGY_INFO) and
         champions.get('algorithms_selected_at_stage23')=={x:WINNER for x in STRATEGY_INFO} and
         all(champions['strategies'][x]['model_relative_dir']==f'Models/{x}' for x in STRATEGY_INFO) and
         set(bridges.get('bridge_models',{}))=={x for x in MODELS if MODELS[x]['role']=='BRIDGE'} and
         bridges.get('no_bridge_performance_evaluated_in_stage24') is True and
         update.get('policy')==UPDATE_POLICY and
         update.get('model_update_parameters_fit_in_stage24') is False and
         gate.get('full_refit_models')==6 and gate.get('limitations')==LIMITS and
         gate.get('clinical_or_crossnational_validation_performed') is False and
         registry.get('source_sha256')==sha(Path(__file__).resolve()) and
         registry.get('entry_relative_path')==rel(root,Path(__file__).resolve()),
         'Stage24 frozen strategy/bridge/update or science gate scope invalid')
    print('[STAGE24_INDEPENDENT_AUDIT_PASS]',runid)
    print('[REAL_FULL_REFIT_RELOAD_VERIFIED] 3 champions | 3 bridges | 8202 development persons')
    print('[NO_EXTERNAL_TARGET_OUTCOMES] M0/M1/M2 contract only, no Stage24 update fitting')
    return run,m


def freeze(root,runid,parent_id):
    run,m=audit(root,runid,parent_id)
    dest=root/APPROVAL_BASE/runid/'Stage24_Scientific_Freeze_APPROVED.json'
    need(not dest.exists(),'Stage24 science declaration already exists; cannot overwrite')
    print('Stage24 full-development US models:',', '.join(PREFERRED_ORDER))
    for i,x in enumerate(LIMITS,1): print(i,x)
    if not yesno('是否接受Stage24真实重拟合、桥接及更新合同并科学冻结？'):
        print('[BLOCK] Answered no; Stage24 not scientifically frozen');return
    a={'stage':STAGE,'run_id':runid,'decision':'yes',
       'status':'STAGE24_US_3_CHAMPIONS_3_BRIDGES_FULL_REFIT_AUDITED_WITH_LIMITS_PASS',
       'approved_utc':datetime.now(timezone.utc).isoformat(),
       'parent_stage23_run':parent_id,
       'parent_stage23_approval_sha256':m['parent_stage23_approval_sha256'],
       'code_sha256':sha(Path(__file__).resolve()),
       'manifest_sha256':sha(run/'Stage24_Manifest.json'),
       'execution_contract_sha256':sha(run/'Stage24_Execution_Contract.json'),
       'accepted_limits':LIMITS,'local_yes_no_only':True,'not_digital_signature':True}
    write_once(dest,jbytes(a))
    print('[STAGE24_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]')
    print('[APPROVAL]',dest)
    print('[NEXT] --mode verify-approved')


def verify_approved(root,runid,parent_id):
    run,m=audit(root,runid,parent_id)
    approval=root/APPROVAL_BASE/runid/'Stage24_Scientific_Freeze_APPROVED.json'
    a=readj(approval)
    need(a.get('status')=='STAGE24_US_3_CHAMPIONS_3_BRIDGES_FULL_REFIT_AUDITED_WITH_LIMITS_PASS' and
         a.get('run_id')==runid and a.get('decision')=='yes' and
         a.get('parent_stage23_run')==parent_id and
         a.get('parent_stage23_approval_sha256')==m['parent_stage23_approval_sha256'] and
         a.get('code_sha256')==sha(Path(__file__).resolve()) and
         a.get('manifest_sha256')==sha(run/'Stage24_Manifest.json') and
         a.get('execution_contract_sha256')==sha(run/'Stage24_Execution_Contract.json') and
         a.get('accepted_limits')==LIMITS and a.get('local_yes_no_only') is True and
         a.get('not_digital_signature') is True,
         'Stage24 final independent frozen science approval invalid')
    print('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS] Stage24 US champions, bridges, M0/M1/M2 contract independently rechecked')
    print('[NEXT] Stage24A I9 sensitivity / Stages26-28,30,33 transport/temporal validations subject to separate approvals')


class Stage24Tests(unittest.TestCase):
    def test_locked_parent(self):
        self.assertEqual(PARENT_RUN,'Stage23_20261118T114530_223474Z')
        self.assertEqual(STAGE23_SHA,'061bb6586f29ea304f6d81609e421af9b3940245854abc20b902e90606c70cff')
    def test_three_champions(self):
        self.assertEqual([MODELS[x]['target_information_set'] for x in STRATEGY_INFO],list(SETS))
    def test_six_models(self): self.assertEqual(len(MODELS),6)
    def test_bridge_three(self): self.assertEqual(sum(v['role']=='BRIDGE' for v in MODELS.values()),3)
    def test_m0_no_update(self): self.assertIs(UPDATE_POLICY['M0']['fitted_on_update_set'],False)
    def test_m1_only_intercept(self): self.assertEqual(UPDATE_POLICY['M1']['free_parameters'],['alpha'])
    def test_m2_slope(self): self.assertEqual(UPDATE_POLICY['M2']['free_parameters'],['alpha','beta'])
    def test_future_labels_prohibited(self): self.assertTrue(UPDATE_POLICY['no_korean_or_later_us_target_outcomes_accessed_in_stage24'])
    def test_json_policy_roundtrip(self):
        c={'I5':{'votes':{'0':4,'2':1},'grid_index':0,'params':{'C':.1,'l1_ratio':.5}}}
        self.assertEqual(json.loads(jbytes(c)),c)
    def test_consensus_unanimous(self):
        self.assertEqual(consensus([{'outer_fold':i,'grid_index':2,'weighted_inner_oof_brier':.2} for i in range(5)]),2)
    def test_consensus_votes(self):
        a=[0,1,0,1,0]
        self.assertEqual(consensus([{'outer_fold':i,'grid_index':v,'weighted_inner_oof_brier':.2} for i,v in enumerate(a)]),0)
    def test_consensus_tie_by_inner_brier(self):
        a=[0,0,1,1,2];b=[.2,.2,.1,.1,.05]
        self.assertEqual(consensus([{'outer_fold':i,'grid_index':v,'weighted_inner_oof_brier':b[i]} for i,v in enumerate(a)]),1)
    def test_consensus_tie_by_grid(self):
        a=[0,0,1,1,2]
        self.assertEqual(consensus([{'outer_fold':i,'grid_index':v,'weighted_inner_oof_brier':.2} for i,v in enumerate(a)]),0)
    def test_reject_missing_folds(self):
        with self.assertRaises(RuntimeError): consensus([{'outer_fold':i,'grid_index':0} for i in range(4)])
    def test_reject_invalid_yesno(self):
        with patch('builtins.input',return_value='maybe'):
            with self.assertRaises(RuntimeError): yesno('go')
    def test_decline_yesno(self):
        with patch('builtins.input',return_value=' no '): self.assertIs(yesno('go'),False)
    def test_yesno(self):
        with patch('builtins.input',return_value=' yes '): self.assertIs(yesno('go'),True)
    def test_heredoc_eof(self):
        with patch('builtins.input',side_effect=EOFError):
            with self.assertRaises(RuntimeError): yesno('go')
    def test_no_cv_claim(self):
        self.assertTrue(PARAM_POLICY['target_outcomes_accessed'] is False)
        self.assertIn('RESUBSTITUTION', 'RESUBSTITUTION_NOT_VALID_FOR_PERFORMANCE')
    def test_path_validation(self):
        with self.assertRaises(RuntimeError):runpath(Path('/tmp'), '../bad')
    def test_model_policy(self):self.assertEqual(PARAM_POLICY['calibration'],'M03_NATIVE_LOGISTIC_PREDICT_PROBA_NO_POSTHOC_RECALIBRATION')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',required=True,choices=['selftest','preflight','prepare','approve','run','resume','audit','freeze','verify-approved'])
    parser.add_argument('--project-root',default='.')
    parser.add_argument('--stage23-run-id',default=None)
    parser.add_argument('--run-id',default=None)
    args=parser.parse_args()
    if args.mode=='selftest':
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(Stage24Tests)
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        need(result.wasSuccessful(),'Stage24 selftests failed')
        print('[PASS] Stage24',result.testsRun,'software selftests (no real model fitted)')
        return
    root=Path(args.project_root).resolve()
    need((root/CODE_BASE/NAME).is_file() and
         (root/CODE_BASE/NAME).resolve()==Path(__file__).resolve(),
         'Stage24 must run from its single ACTIVE project-relative script path')
    need(args.stage23_run_id==PARENT_RUN,
         'Explicit exactly signed --stage23-run-id mandatory')
    if args.mode=='preflight':preflight(root,args.stage23_run_id)
    elif args.mode=='prepare':prepare(root,args.stage23_run_id)
    else:
        need(args.run_id and RUN_RE.fullmatch(args.run_id),
             'Provide actual Stage24 --run-id from prepare')
        if args.mode=='approve':approve(root,args.run_id,args.stage23_run_id)
        elif args.mode in ('run','resume'):execute(root,args.run_id,args.stage23_run_id)
        elif args.mode=='audit':audit(root,args.run_id,args.stage23_run_id)
        elif args.mode=='freeze':freeze(root,args.run_id,args.stage23_run_id)
        elif args.mode=='verify-approved':verify_approved(root,args.run_id,args.stage23_run_id)


if __name__=='__main__':
    try:main()
    except Exception as ex:
        print('[STAGE24_STOP]',type(ex).__name__,str(ex),file=sys.stderr,flush=True)
        sys.exit(2)
