#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage22 | NHANES 2011-2014 I10, 30 registered algorithm development.

Single formal Stage22 entrypoint, using the Stage21 signed I7 evidence and
repaired, signed Stage20 I5 model implementation.
Workflow: selftest -> preflight -> prepare -> approve (yes/no) -> run/resume
          -> audit -> freeze (yes/no) -> verify-approved.

The exact 8,202-person I10 common cohort, frozen five outer/three inner PSU
splits, Stage19 I10 training-fold preprocessing, and Korean Stage13 model/grid
are kept. M29/M30 are not excluded solely for being AutoML; the unverified
backend weight-consumption limitation is disclosed. Stage23 alone chooses S10.
Stage21 I7 science approval AND independent verify-approved are prerequisites;
no future U.S. evaluation outcomes, KNHANES target labels or I9 model selection.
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
import shutil
import signal
import subprocess
import sys
import time
import traceback
import types
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd

STAGE = 'Stage22'
CODE_NAME = 'Stage 22_US_I10_30_Algorithm_Development.py'
STAGE21_NAME = 'Stage 21_US_I7_30_Algorithm_Development.py'
STAGE21_SHA = '867b495a36d88545e22cc81a70909bbf4138a2776663d5a05814668189d301be'
S19_RUN = 'Stage19_20261117T141341_573868Z'
S18_RUN = 'US2011_2014_FORMAL_CANDIDATE_20261117_214018'
S10_RUN = 'Stage10_20261116T083038_296643Z'
S12_RUN = 'Stage12_20261116T103638_549956Z'
DATA_SHA = '648bbf03f33454a4f4c8f6b448e59e80368c40841a00166032e028df0c2094db'
BASE = Path('05_Modeling_and_Validation/02_US_Experiments')
CODE_BASE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
APPROVAL_BASE = Path('14_Quality_Control_and_Audit/Stage22/Approvals')
FROZEN = Path('04_Analysis_Ready_Data') / S10_RUN / 'Development/NHANES_DEVELOPMENT_I10_COMMON.parquet'
Y = 'Y_HbA1c_ge_5p7_candidate'
I10_FEATURES = ['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm',
                'I5_current_smoker','I7_education_3level','I7_hypertension_history',
                'I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
N = 8202
SEED = 20261116
IDS = [f'M{i:02d}' for i in range(1,31)]
RUN_PATTERN = re.compile(r'^Stage22_\d{8}T\d{6}_\d{6}Z$')
S21_PATTERN = re.compile(r'^Stage21_\d{8}T\d{6}_\d{6}Z$')
SUCCESS = ('SUCCEEDED','SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE')
LIMITS = [
 'Only the signed US2011-2014 common development cohort N=8202 and Stage18 5x3 PSU folds are used.',
 'I10 comprises I7 plus systolic blood pressure, diastolic blood pressure and daily sedentary minutes.',
 'Stage19 I10 missingness, categorical, scaling and RCS transformations fit on training folds only.',
 'The signed Korean Stage13 model backends, fixed identities and search grids are reused; no posthoc substitution.',
 'Each fit-fold development weight is normalized to mean one; scoring uses the frozen evaluation_weight.',
 'M19-M24 and M28 explicitly perform unweighted fitting only if preapproved; never call it weighted training.',
 'M29/M30 may be selection-eligible under the same Korean Stage13 PSU-grouped completion rule; internal backend weight consumption remains unverified.',
 'Deep/AutoML internal validation uses the Korean source explicit PSU-disjoint holdout and is audited.',
 'SVM Platt calibration uses PSU-grouped folds internal to the training sample.',
 'All methods must have real five-fold OOF or a recorded failure, without invented scores.',
 'No US external evaluation or KR2024 target outcomes; no I10 champion chosen until Stage23.',
 'The corrected Stage20 I5 and signed Stage21 I7 development results predate this Stage22 protocol; no retrospective blinding claim.',
 'Local yes/no is an audit declaration, not cryptographically authenticated researcher identity.',
]

def need(value, reason):
    if not bool(value):
        raise RuntimeError('STAGE22_STOP: '+str(reason))

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for part in iter(lambda:f.read(1048576), b''): h.update(part)
    return h.hexdigest()

def ts(): return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')

def rel(root, path):
    p=Path(path).resolve()
    need(p.is_relative_to(root.resolve()), 'Outside project: '+str(path))
    return p.relative_to(root.resolve()).as_posix()

def readj(path):
    p=Path(path)
    need(p.is_file(), 'JSON not found: '+str(p))
    obj=json.loads(p.read_text(encoding='utf-8-sig'))
    need(isinstance(obj,dict), 'Invalid JSON object: '+str(p))
    return obj

def writej(path,obj):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False,default=str)
        f.write('\n')

def writecsv(path,df,compressed=False):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    need(not p.exists(),'Refuse overwrite '+str(p))
    opts=({'compression':{'method':'gzip','compresslevel':6,'mtime':0}} if compressed else {'encoding':'utf-8-sig'})
    df.to_csv(p,index=False,float_format='%.17g',**opts)

def source_mod(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    need(spec is not None and spec.loader is not None,'Cannot load code '+str(path))
    obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj)
    return obj

def getrun(root,runid):
    need(bool(runid) and RUN_PATTERN.fullmatch(runid),'Specify exact Stage22 --run-id')
    path=(root/BASE/runid).resolve()
    need(path.parent==(root/BASE).resolve() and path.is_dir(), 'Unknown Stage22 run '+str(runid))
    return path

def stage21_gate(root,stage21_runid,full=False):
    """Require the signed Stage21 I7 run, and independently re-audit it when full=True.

    The Stage21 implementation itself validates the rebuilt Stage20 and Stage19/18
    chains; no legacy Stage20 run can authorize Stage22.
    """
    need(bool(stage21_runid) and S21_PATTERN.fullmatch(stage21_runid),
         'Exact --stage21-run-id is mandatory')
    code=root/CODE_BASE/STAGE21_NAME
    need(code.is_file() and sha(code)==STAGE21_SHA,
         'Unexpected/missing signed Stage21 source SHA256')
    s21=source_mod(code,'signed_stage21_for_stage22')
    run=(root/BASE/stage21_runid).resolve()
    need(run.parent==(root/BASE).resolve() and run.is_dir(),
         'Specified Stage21 run directory absent')
    approval=root/'14_Quality_Control_and_Audit/Stage21/Approvals'/stage21_runid/'Stage21_Scientific_Freeze_APPROVED.json'
    a=readj(approval)
    manpath=run/'Stage21_Manifest.json';man=readj(manpath)
    gate=readj(run/'Stage21_Scientific_Gate.json')
    contract=readj(run/'Stage21_Execution_Contract.json')
    s20run=contract.get('stage20_approved_run')
    need(bool(s20run) and s21.S20_PATTERN.fullmatch(s20run),
         'Stage21 contract does not identify a valid rebuilt Stage20 run')
    need(a.get('status')=='STAGE21_US_I7_30_TASKS_AUDITED_WITH_LIMITS_PASS' and
         a.get('decision')=='yes' and a.get('run_id')==stage21_runid and
         a.get('code_sha256')==STAGE21_SHA and a.get('manifest_sha256')==sha(manpath) and
         a.get('stage20_approved_run')==s20run and
         a.get('stage20_approval_sha256')==contract.get('stage20_approval_sha256') and
         a.get('eligible_method_count')==gate.get('eligible_i7_development_oof_methods') and
         a.get('real_oof_complete_count')==gate.get('real_oof_complete_methods') and
         a.get('accepted_limits')==s21.LIMITS and a.get('not_digital_signature') is True and
         man.get('stage')=='Stage21' and man.get('information_set')=='I7' and
         man.get('run_id')==stage21_runid and man.get('code_sha256')==STAGE21_SHA and
         man.get('stage20_scientifically_approved_run')==s20run and
         man.get('status')=='SEALED_PENDING_SCIENCE_FREEZE' and
         contract.get('code_sha256')==STAGE21_SHA and
         gate.get('accounted_method_tasks')==30 and
         gate.get('us_evaluation_labels_accessed') is False and
         gate.get('I7_champion_selected') is False and
         a.get('eligible_method_count',0)>0,
         'Stage21 approved I7 evidence, limitations or code chain invalid')
    if full:
        s21.verify_approved(root,stage21_runid,s20run)
        print('[PASS] Stage21 I7 signed freeze independently recomputed:',stage21_runid,flush=True)
    return {'code':code,'approval':approval,'manifest':manpath,'run':run,
            's21':s21,'gate':gate,'approval_record':a,'stage20_run_id':s20run}

def inputs(root,stage21_runid,full=False,with_data=True):
    signed21=stage21_gate(root,stage21_runid,full=full)
    # Reuse Stage21's upstream loader to preserve exact Stage20 -> Stage19 -> Stage18 lineage.
    info=signed21['s21'].inputs(root,signed21['stage20_run_id'],full=full,
                               with_data=with_data)
    m19=info['m19']
    need(m19.I10==I10_FEATURES,
         'Stage19 I10 ten-variable scientific definition differs')
    info=dict(info)
    info.update(signed21=signed21,stage21_run_id=stage21_runid)
    if with_data:
        d=info['data']
        new_cols=[col for col in m19.I10 if col not in d.columns]
        need(new_cols==['I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day'],
             'Stage22 must add exactly Stage19 three I10 features to signed I7')
        extra=pd.read_parquet(root/FROZEN,columns=['period','participant_id',*new_cols])
        extra['period']=extra.period.astype(str)
        extra['participant_id']=extra.participant_id.astype(str)
        need(len(extra)==N and not extra[['period','participant_id']].duplicated().any(),
             'I10 frozen participant scope invalid')
        d=d.merge(extra,on=['period','participant_id'],validate='one_to_one',how='left',indicator=True)
        need(d['_merge'].eq('both').all() and len(d)==N,
             'I10 feature and signed I7 participant key mismatch')
        d=d.drop(columns='_merge')
        need(all(feature in d.columns for feature in m19.I10),
             'Missing any of ten Stage19 I10 variables')
        info['data']=d
    info['input_paths']=list(dict.fromkeys([*info['input_paths'],
        signed21['code'],signed21['approval'],signed21['manifest'],
        signed21['run']/'Stage21_Scientific_Gate.json',
        signed21['run']/'Stage21_Prospective_Model_Plan.json',
        signed21['run']/'Stage21_Execution_Contract.json',
        signed21['run']/'US_I7_30_Method_Scores.csv']))
    return info

def adapter(info):
    """Korean Stage13 function reads mod.SETS['I5']; alias this to I10 for this run.
    The US Stage19 signed implementation performs the real preprocessing.
    """
    kr13=info['kr13'];m19=info['m19']
    def transform(mod,mid,tr):
        mode=('rcs' if mid=='M04' else 'native_nan' if mid in {'M12','M13','M14','M15'} else 'linear')
        return m19.FoldwisePreprocessor('I10',mode).fit(tr[m19.I10])
    kr13.prepare_transform=transform
    return types.SimpleNamespace(SETS={'I5':m19.I10},BINARY=m19.BINARY,
             EDU=m19.EDUCATION,WeightedShrinkageQDA=info['kr12'].WeightedShrinkageQDA)

def score(y,p,w):
    y=np.asarray(y,float);p=np.asarray(p,float);w=np.asarray(w,float)
    need(len(y)>0 and len(y)==len(p)==len(w) and np.isfinite(y).all() and
         np.isin(y,[0,1]).all() and np.isfinite(p).all() and
         (p>=0).all() and (p<=1).all() and np.isfinite(w).all() and (w>0).all(),
         'Invalid legal-weight Brier inputs')
    return float(np.average((y-p)**2,weights=w))

def model_inventory(info):
    kr13=info['kr13']
    reg=pd.read_csv(info['stage19_out']/'US_30_Model_Registry.csv',dtype=str,keep_default_na=False)
    need(reg.method_id.tolist()==IDS,'Signed Stage19 30 method identities mismatch')
    result=[]
    for mid in IDS:
        pkgs=kr13.modules_for(mid)
        result.append({'method_id':mid,
          'official_method_name':reg.loc[reg.method_id.eq(mid),'method_name'].iloc[0],
          'dependency_modules':pkgs,'detected':all(kr13.probe(x) for x in pkgs),
          'training_weight_intent':'UNWEIGHTED_EXPLICIT' if mid in kr13.UNWEIGHTED else
                                   'BACKEND_WEIGHT_API_UNVERIFIED' if mid in kr13.AUTO else 'WEIGHTED_FIT',
          'grid':info['grids'][mid]})
    return result

def preflight(root,stage21_runid):
    info=inputs(root,stage21_runid,full=True,with_data=True)
    adapter(info)
    need(len(info['data'])==N and int(info['data'][Y].sum())==2593, 'I10 8202 cohort and labels changed')
    print('[PASS] Stage18/19 signed hashes, Stage21 science freeze, US frozen I10 data and PSU folds verified')
    for r in model_inventory(info):
        print(r['method_id'],r['official_method_name'],','.join(r['dependency_modules']),
              'DETECTABLE' if r['detected'] else 'MISSING',r['training_weight_intent'])
    print('[PREFLIGHT_ONLY] No Stage22 I10 model trained; dependency detection does not certify fit/weight support')

def options_from(args):
    return dict(allow_unweighted=args.allow_unweighted,
                allow_automl_exploratory=args.allow_automl_exploratory,
                allow_pytabkit_wrapper=args.allow_pytabkit_wrapper)

def prepare(root,stage21_runid,options):
    info=inputs(root,stage21_runid,full=True,with_data=True)
    need(sha(root/CODE_BASE/CODE_NAME)==sha(Path(__file__).resolve()), 'Official Stage22 program mismatch')
    need(len(list((root/CODE_BASE).glob('Stage 22*.py')))==1,'Only one official Stage22 Python file is permitted')
    r=model_inventory(info)
    planned={m['method_id']:{k:v for k,v in m.items() if k!='detected'} for m in r}
    plan={'stage':STAGE,'status':'PREPARED_NOT_APPROVED','information_set':'I10','country':'NHANES',
       'cohort':'NHANES_2011_2014_I10_COMMON_N8202',
       'stage21_scientifically_approved_run':stage21_runid,
       'stage21_signed_code_sha256':STAGE21_SHA,
       'stage20_signed_run_inherited':info['signed21']['stage20_run_id'],
       'signed_stage19_run':S19_RUN,'signed_stage18_run':S18_RUN,
       'source_stage13_grids':'STAGE20_APPROVED_KOREAN_STAGE13_GRIDS_INHERITED_VIA_STAGE21',
       'eligibility_policy':'KOREAN_STAGE13_PSU_SUCCESS_SAME_M29_M30_POLICY',
       'n':N,'outer_folds':5,'inner_folds':3,'seed':SEED,
       'scoring':'EVALUATION_WEIGHTED_OUTER_OOF_BRIER_FLOAT64',
       'training_weight':'DEVELOPMENT_WEIGHT_NORMALIZED_TO_FIT_FOLD_MEAN_ONE',
       'preprocessing':'STAGE19_FROZEN_I10_FOLDWISE_TRAIN_ONLY',
       'method_pool':'M01_TO_M30_FIXED_IDENTITIES',
       'no_future_evaluation_access':True,
       'development_results_already_observed':'Stage20 corrected I5 and Stage21 I7 development results predate this I10 preparation',
       'models':planned,'options':options,'limitations':LIMITS,
       'real_i10_model_fit_before_approval':False,'champion_selection_stage':'Stage23'}
    out=root/BASE/('Stage22_'+ts())
    need(not out.exists(),'Run ID collision')
    out.mkdir(parents=True,exist_ok=False);os.chmod(out,0o700)
    try:
        writej(out/'Stage22_Prospective_Model_Plan.json',plan)
        inhash={rel(root,p):sha(p) for p in info['input_paths']}
        contract={'stage':STAGE,'run_id':out.name,'code_sha256':sha(root/CODE_BASE/CODE_NAME),
          'stage21_approved_run':stage21_runid,
          'stage20_approved_run_inherited':info['signed21']['stage20_run_id'],
          'stage21_approval_sha256':sha(info['signed21']['approval']),
          'stage21_manifest_sha256':sha(info['signed21']['manifest']),
          'stage19_approved_run':S19_RUN,'us_development_sha256':DATA_SHA,
          'outer_psu_sha256':sha(info['outer_path']),
          'inner_psu_sha256':sha(info['inner_path']),
          'plan_sha256':sha(out/'Stage22_Prospective_Model_Plan.json'),
          'inputs_sha256':inhash,'created_utc':datetime.now(timezone.utc).isoformat(),
          'models_already_trained_in_stage22':0,'prospective_approval_required':True}
        writej(out/'Stage22_Execution_Contract.json',contract)
        writej(out/'Stage22_Code_Registry_Record.json',{
          'stage_id':'Stage22','code_role':'ACTIVE','run_id':out.name,
          'entry_relative_path':rel(root,root/CODE_BASE/CODE_NAME),
          'code_sha256':contract['code_sha256'],
          'upstream_stage21_run':stage21_runid,'upstream_stage21_scientific_approval_sha256':contract['stage21_approval_sha256'],
          'science_state':'PRETRAIN_APPROVAL_PENDING',
          'expected_downstream':'Stage23 US S5/S7/S10 candidate selection after Stage20/21/22',
          'note':'Run-scoped entry; do not silently overwrite central Stage_Code_Registry'})
    except Exception:
        shutil.rmtree(out);raise
    print('[PREPARED_NOT_APPROVED] Stage22 I10 30-model plan created; no models fitted')
    print('[RUN_ID]',out.name)
    print('[RUN_DIRECTORY]',out)
    return out

def verify_plan(root,out,s21run,approved=False,full=False):
    c=readj(out/'Stage22_Execution_Contract.json')
    p=readj(out/'Stage22_Prospective_Model_Plan.json')
    r=readj(out/'Stage22_Code_Registry_Record.json')
    need(c.get('run_id')==out.name and c.get('stage')==STAGE and
         c.get('code_sha256')==sha(Path(__file__).resolve()) and
         c.get('code_sha256')==sha(root/CODE_BASE/CODE_NAME) and
         c.get('plan_sha256')==sha(out/'Stage22_Prospective_Model_Plan.json'),
         'Code/plan/contract modified')
    need(c.get('stage21_approved_run')==s21run and
         p.get('stage21_scientifically_approved_run')==s21run and
         p.get('stage21_signed_code_sha256')==STAGE21_SHA and
         p.get('stage20_signed_run_inherited')==c.get('stage20_approved_run_inherited') and
         p.get('information_set')=='I10' and
         p.get('real_i10_model_fit_before_approval') is False and
         p.get('no_future_evaluation_access') is True and
         p.get('eligibility_policy')=='KOREAN_STAGE13_PSU_SUCCESS_SAME_M29_M30_POLICY' and
         p.get('n')==N and p.get('outer_folds')==5 and p.get('inner_folds')==3 and
         p.get('preprocessing')=='STAGE19_FROZEN_I10_FOLDWISE_TRAIN_ONLY' and
         p.get('method_pool')=='M01_TO_M30_FIXED_IDENTITIES' and
         list(p.get('models',{}))==IDS and p.get('status')=='PREPARED_NOT_APPROVED',
         'Frozen Stage22 plan or upstream run changed')
    need(r.get('code_role')=='ACTIVE' and r.get('run_id')==out.name and
         r.get('code_sha256')==c['code_sha256'], 'Stage22 entry registry record invalid')
    for pathname,digest in c['inputs_sha256'].items():
        loc=(root/pathname).resolve()
        need(loc.is_relative_to(root) and loc.is_file() and sha(loc)==digest,'Stage22 input SHA differs: '+pathname)
    s21=stage21_gate(root,s21run,full=full)
    need(c['stage21_approval_sha256']==sha(s21['approval']) and
         c['stage21_manifest_sha256']==sha(s21['manifest']) and
         c['us_development_sha256']==sha(root/FROZEN)==DATA_SHA,
         'Upstream signed Stage21/data bytes changed')
    if approved:
        a=readj(out/'Stage22_Prospective_Approval.json')
        need(a.get('status')=='STAGE22_I10_PROSPECTIVE_APPROVED_WITH_LIMITS' and
             a.get('decision')=='yes' and a.get('run_id')==out.name and
             a.get('code_sha256')==c['code_sha256'] and
             a.get('plan_sha256')==c['plan_sha256'] and
             a.get('stage21_approval_sha256')==c['stage21_approval_sha256'] and
             a.get('accepted_limits')==LIMITS and a.get('not_digital_signature') is True,
             'Actual Stage22 pretrain yes/no scientific approval required')
    return c,p

def yesno(message):
    response=input(message+' 输入 yes/no：').strip().lower()
    need(response in ('yes','no'),'Only yes or no accepted')
    return response=='yes'

def approve(root,runid,s21run):
    out=getrun(root,runid)
    c,p=verify_plan(root,out,s21run,approved=False,full=True)
    target=out/'Stage22_Prospective_Approval.json'
    need(not target.exists(),'Pretraining approval already recorded, never overwrite')
    print('Stage22 I10 PRETRAIN REVIEW: US 8202 persons, 5 outer + 3 inner PSU folds, 30 fixed methods')
    print('SIGNED STAGE21:',s21run,'; STAGE22 I10 has not yet trained')
    print('OPTIONS:',p['options'])
    for i,item in enumerate(LIMITS,1):print(i,item)
    if not yesno('是否接受Stage22 I10训练前合同及科研限制？'):
        print('[BLOCK] Answered no; real I10 model fit forbidden');return
    writej(target,{'stage':STAGE,'run_id':runid,'status':'STAGE22_I10_PROSPECTIVE_APPROVED_WITH_LIMITS',
       'decision':'yes','approved_utc':datetime.now(timezone.utc).isoformat(),
       'code_sha256':c['code_sha256'],'plan_sha256':c['plan_sha256'],
       'stage21_approval_sha256':c['stage21_approval_sha256'],
       'accepted_limits':LIMITS,'no_real_i10_fit_before_approval':True,
       'not_digital_signature':True,'reviewer_confirmation':'LOCAL_YES_NO_ONLY'})
    print('[PROSPECTIVE_APPROVED_WITH_LIMITS] Stage22 US I10 model training may begin')

def parent_train(info,outer):
    return info['signed20']['s20'].get_parent(info['data'],info['inner'],outer)

def train_method(root,runid,s21run,mid):
    need(mid in IDS,'Unregistered method ID')
    out=getrun(root,runid)
    c,plan=verify_plan(root,out,s21run,approved=True,full=False)
    info=inputs(root,s21run,full=False,with_data=True)
    kr13=info['kr13'];m19=info['m19'];mod=adapter(info)
    need(plan['models'][mid]['grid']==info['grids'][mid],'Unapproved model parameter grid')
    opts=plan['options']
    need(all(kr13.probe(pkg) for pkg in kr13.modules_for(mid)),'DEPENDENCY_MISSING')
    if mid in kr13.UNWEIGHTED:need(opts.get('allow_unweighted'),'UNWEIGHTED_NOT_APPROVED')
    if mid in kr13.AUTO:need(opts.get('allow_automl_exploratory'),'AUTOML_NOT_APPROVED')
    if mid in kr13.BACKEND_GROUPED and mid not in kr13.AUTO:
        need(opts.get('allow_pytabkit_wrapper'),'PYTABKIT_WRAPPER_NOT_APPROVED')
    workspace=out/'Method_Work'/mid
    workspace.mkdir(parents=True,exist_ok=True)
    d=info['data'];folds=[];began=time.monotonic()
    for k in range(5):
        f=workspace/f'Outer_{k}_Predictions.csv.gz'
        j=workspace/f'Outer_{k}_Meta.json'
        if f.is_file() and j.is_file():
            rec=readj(j)
            need(rec.get('oof_sha256')==sha(f) and rec.get('outer_fold')==k,
                 'Cached fold hash or ID differs')
            ff=pd.read_csv(f,dtype={'period':str,'participant_id':str})
            need(len(ff)==rec['validation_n'] and ff.information_set.eq('I10').all(),
                 'Cached I10 outer fold invalid')
            folds.append(ff)
            print(mid,'outer',k,'CACHED_VERIFIED',flush=True)
            continue
        if f.exists() or j.exists():
            dest=workspace/'_Interrupted'/('outer'+str(k)+'_'+ts());dest.mkdir(parents=True,exist_ok=False)
            for q in (f,j):
                if q.exists():q.rename(dest/q.name)
        train,inner=parent_train(info,k)
        test=d.loc[d.outer_fold.eq(k)].copy()
        need(len(test)>0 and set(train.group_key).isdisjoint(set(test.group_key)),
             'Outer PSU leakage')
        scores=[]
        for ix,params in enumerate(plan['models'][mid]['grid']):
            inner_pred,proof=kr13.candidate_oof(mod,train,mid,params,inner,
                                                 workspace/f'outer{k}_candidate{ix}',opts)
            b=score(train[Y],inner_pred,train.evaluation_weight)
            scores.append({'grid_index':ix,'params':params,'weighted_inner_oof_brier':b,
                           'inner_backend_group_evidence':proof})
        chosen=min(scores,key=lambda q:(q['weighted_inner_oof_brier'],q['grid_index']))
        since=time.monotonic()
        fit=kr13.model_fit(mod,mid,chosen['params'],train,workspace/f'outer{k}_refit',opts)
        prob=kr13.model_predict(fit,mid,test,mod)
        ff=pd.DataFrame({'period':test.period.to_numpy(str),
                         'participant_id':test.participant_id.to_numpy(str),
                         'outer_fold':k,'method_id':mid,'information_set':'I10','p_oof':prob})
        writecsv(f,ff,compressed=True)
        rec={'method_id':mid,'outer_fold':k,'train_n':len(train),'validation_n':len(test),
             'best_candidate':chosen,'all_candidates':scores,
             'oof_sha256':sha(f),'weighted_oof_brier':score(test[Y],prob,test.evaluation_weight),
             'train_weight_policy':fit['weight_policy'],
             'training_weight_applied':fit['trained_weight_applied'],
             'backend_internal_weight_consumption_verified':fit.get('backend_internal_weight_consumption_verified'),
             'internal_split':fit['internal_split'],
             'internal_validation_evidence':fit.get('internal_validation_evidence'),
             'weight_implementation_note':fit['weight_implementation_note'],
             'seconds_refit':round(time.monotonic()-since,5),
             'no_stage22_final_refit':'STAGE24_FINAL_REFIT_ONLY'}
        writej(j,rec)
        folds.append(ff)
        print(mid,'outer',k+1,'/5 weighted Brier',f'{rec["weighted_oof_brier"]:.9g}',flush=True)
    oof=pd.concat(folds,ignore_index=True)
    need(len(oof)==N and not oof[['period','participant_id']].duplicated().any(),
         'Missing outer OOF participants')
    merged=d[['period','participant_id',Y,'evaluation_weight','outer_fold']].merge(
        oof,on=['period','participant_id'],validate='one_to_one',indicator=True)
    need(merged['_merge'].eq('both').all() and merged.outer_fold_x.eq(merged.outer_fold_y).all(),
         'Outer OOF keys or fold mismatch')
    value=score(merged[Y],merged.p_oof,merged.evaluation_weight)
    out_oof=out/f'OOF_{mid}.csv.gz'
    if out_oof.exists():
        previous=pd.read_csv(out_oof,dtype={'period':str,'participant_id':str})
        a=previous.sort_values(['period','participant_id']).reset_index(drop=True)
        b=oof.sort_values(['period','participant_id']).reset_index(drop=True)
        need(a[['period','participant_id','outer_fold','method_id','information_set']].equals(
             b[['period','participant_id','outer_fold','method_id','information_set']]) and
             np.allclose(a.p_oof,b.p_oof,atol=1e-12,rtol=0),'Incomplete resume OOF differs')
    else:writecsv(out_oof,oof,compressed=True)
    foldmeta=[readj(workspace/f'Outer_{k}_Meta.json') for k in range(5)]
    eligible=info['signed20']['s20'].kr_stage13_selection_eligible(mid,foldmeta,opts,kr13)
    all_weight={q['train_weight_policy'] for q in foldmeta}
    status={'method_id':mid,'official_method_name':plan['models'][mid]['official_method_name'],
      'status':'SUCCEEDED' if eligible else 'SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE',
      'selection_eligible':bool(eligible),'I10_oof_weighted_brier':value,
      'common_n':N,'five_outer_folds':5,'oof_sha256':sha(out_oof),
      'training_weight_modes':sorted(all_weight),
      'all_folds_weight_argument_submitted':all(q['training_weight_applied'] for q in foldmeta),
      'automl_backend_internal_weight_use_verified':False if mid in kr13.AUTO else None,
      'internal_tuning_policies':sorted({q['internal_split'] for q in foldmeta}),
      'backend_group_audit':'GROUP_DISJOINT_RECORDED' if mid in kr13.BACKEND_GROUPED else 'NOT_APPLICABLE',
      'calibration':'SVM_PSU_GROUPED_PLATT' if mid in kr13.SVM else 'NONE_PREDICT_PROBA',
      'eligibility_policy':'KOREAN_STAGE13_SAME_RULE_WITH_AUTOML_LIMITATION',
      'automl_internal_weight_unverified_limitation':mid in kr13.AUTO,
      'algorithm_substitution':False,'evaluation_outcomes_accessed':False,
      'training_elapsed_seconds':round(time.monotonic()-began,3)}
    writej(out/f'Status_{mid}.json',status)
    print(mid,status['status'],'I10_WEIGHTED_OOF_BRIER',f'{value:.12g}',flush=True)

def process_method(root,out,s21run,mid,timeout):
    status=out/f'Status_{mid}.json'
    if status.exists():
        row=readj(status)
        if row.get('status') in SUCCESS:
            file=out/f'OOF_{mid}.csv.gz'
            need(file.is_file() and sha(file)==row.get('oof_sha256'),
                 'Cached successful OOF differs: '+mid)
            print(mid,'VERIFIED_CACHED',flush=True)
        else:print(mid,'RECORDED_FAILURE_PRESERVED',flush=True)
        return
    log=out/f'Worker_{mid}.log'
    cmd=[sys.executable,str(root/CODE_BASE/CODE_NAME),'--mode','worker',
         '--project-root',str(root),'--run-id',out.name,
         '--stage21-run-id',s21run,'--method-id',mid]
    env=os.environ.copy()
    env.update({'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1',
                'VECLIB_MAXIMUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1',
                'TOKENIZERS_PARALLELISM':'false'})
    begun=time.monotonic();print(mid,'START',flush=True)
    with log.open('a',encoding='utf-8') as f:
        proc=subprocess.Popen(cmd,cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT,
                              start_new_session=(os.name=='posix'))
        try:rc=proc.wait(timeout=timeout);timed=False
        except subprocess.TimeoutExpired:
            if os.name=='posix':os.killpg(proc.pid,signal.SIGKILL)
            else:proc.kill()
            proc.wait();rc=None;timed=True
    if rc==0 and status.exists():
        print(mid,readj(status)['status'],flush=True);return
    tail=''
    try:tail='\n'.join(log.read_text(encoding='utf-8')[-6000:].splitlines()[-18:])[-2200:]
    except OSError:pass
    failure='TIMEOUT' if timed else 'WORKER_FAILED'
    for key in ('DEPENDENCY_MISSING','UNWEIGHTED_NOT_APPROVED','AUTOML_NOT_APPROVED',
                'PYTABKIT_WRAPPER_NOT_APPROVED'):
        if key in tail:failure=key;break
    p=readj(out/'Stage22_Prospective_Model_Plan.json')
    writej(status,{'method_id':mid,'official_method_name':p['models'][mid]['official_method_name'],
      'status':failure,'selection_eligible':False,'I10_oof_weighted_brier':None,
      'reason':tail,'worker_return_code':rc,'elapsed_seconds':round(time.monotonic()-begun,2),
      'evaluation_outcomes_accessed':False})
    print(mid,failure,'inspect',log,flush=True)

def seal(root,out,s21run):
    need(not (out/'Stage22_Manifest.json').exists(),'Run already sealed; audit instead')
    rows=[readj(out/f'Status_{mid}.json') for mid in IDS]
    saved_cols=['method_id','official_method_name','status','selection_eligible',
                'I10_oof_weighted_brier','reason','worker_return_code','elapsed_seconds']
    writecsv(out/'US_I10_Thirty_Model_Status.csv',pd.DataFrame([{k:r.get(k) for k in saved_cols} for r in rows]))
    eligible=[r for r in rows if r.get('selection_eligible')]
    if eligible:
        writecsv(out/'US_I10_Eligible_Development_OOF_Scores_FOR_STAGE23_ONLY.csv',
          pd.DataFrame([{'method_id':r['method_id'],'I10_oof_weighted_brier':r['I10_oof_weighted_brier'],
                         'not_champion_selection':True} for r in eligible]))
    passed=[r for r in rows if r.get('status') in SUCCESS]
    fields=['period','participant_id','outer_fold','method_id','information_set','p_oof']
    combined=pd.concat([pd.read_csv(out/f"OOF_{r['method_id']}.csv.gz",
                         dtype={'period':str,'participant_id':str}) for r in passed],ignore_index=True) if passed else pd.DataFrame(columns=fields)
    need(len(combined)==N*len(passed) and list(combined.columns)==fields,'Combined I10 OOF invalid')
    writecsv(out/'US_I10_30_OOF.csv.gz',combined,compressed=True)
    writecsv(out/'US_I10_30_Method_Scores.csv',pd.DataFrame([
       {'method_id':r['method_id'],'official_method_name':r['official_method_name'],
        'status':r['status'],'selection_eligible':bool(r.get('selection_eligible',False)),
        'weighted_oof_brier':r.get('I10_oof_weighted_brier'),'is_champion_decision':False} for r in rows]))
    gate={'stage':STAGE,'run_id':out.name,'registered_methods':30,'accounted_method_tasks':30,
      'real_oof_complete_methods':len(passed),'eligible_i10_development_oof_methods':len(eligible),
      'failed_tasks':30-len(passed),'status_counts':dict(Counter(r['status'] for r in rows)),
      'I10_champion_selected':False,'S10_selection_stage':'Stage23',
      'us_evaluation_labels_accessed':False,'science_state':'I10_AUDIT_AND_APPROVAL_PENDING',
      'upstream_stage21_run':s21run,'eligibility_policy':'KOREAN_STAGE13_SAME_SUCCESS_AND_GROUPING_RULE',
      'limitations':LIMITS}
    writej(out/'Stage22_Scientific_Gate.json',gate)
    c=readj(out/'Stage22_Execution_Contract.json')
    output_sha={rel(root,f):sha(f) for f in sorted(out.rglob('*')) if f.is_file() and f.name!='Stage22_Manifest.json'}
    manifest={'stage':STAGE,'run_id':out.name,'country':'NHANES','information_set':'I10',
       'stage21_scientifically_approved_run':s21run,
       'stage21_approval_sha256':c['stage21_approval_sha256'],
       'stage21_manifest_sha256':c['stage21_manifest_sha256'],
       'stage19_signed_run':S19_RUN,'code_sha256':sha(root/CODE_BASE/CODE_NAME),
       'execution_contract_sha256':sha(out/'Stage22_Execution_Contract.json'),
       'plan_sha256':c['plan_sha256'],'inputs_sha256':c['inputs_sha256'],
       'outputs_sha256':output_sha,'frozen_n':N,
       'created_utc':datetime.now(timezone.utc).isoformat(),
       'us_external_evaluation_access':False,'status':'SEALED_PENDING_SCIENCE_FREEZE'}
    writej(out/'Stage22_Manifest.json',manifest)
    print('[STAGE22_RUN_COMPLETE] 30/30 tasks | success:',len(passed),
          '| eligible:',len(eligible),'| failed:',30-len(passed),flush=True)
    print('[OUTPUT]',out,flush=True)
    print('[BLOCK] Stage22 audit and science freeze required before Stage23 I10 selection')

def execute(root,runid,s21run,timeout,max_new):
    need(60<=timeout<=172800,'--per-method-timeout range is 60..172800 seconds')
    out=getrun(root,runid)
    verify_plan(root,out,s21run,approved=True,full=True)
    need(not (out/'Stage22_Manifest.json').exists(),'Stage22 run sealed; use audit')
    n=0
    for mid in IDS:
        if not (out/f'Status_{mid}.json').exists():
            if max_new is not None and n>=max_new:
                print('[PAUSED] New method count:',n,'; resume the same run-id');return
            n+=1
        process_method(root,out,s21run,mid,timeout)
    seal(root,out,s21run)

def audit(root,runid,s21run):
    out=getrun(root,runid)
    c,plan=verify_plan(root,out,s21run,approved=True,full=True)
    man=readj(out/'Stage22_Manifest.json');gate=readj(out/'Stage22_Scientific_Gate.json')
    need(man.get('run_id')==runid and man.get('stage')==STAGE and
         man.get('information_set')=='I10' and man.get('code_sha256')==sha(Path(__file__).resolve()) and
         man.get('execution_contract_sha256')==sha(out/'Stage22_Execution_Contract.json') and
         man.get('plan_sha256')==c['plan_sha256'] and
         man.get('inputs_sha256')==c['inputs_sha256'] and
         man.get('stage21_scientifically_approved_run')==s21run and
         man.get('stage21_manifest_sha256')==c['stage21_manifest_sha256'] and
         man.get('stage21_approval_sha256')==c['stage21_approval_sha256'] and
         man.get('us_external_evaluation_access') is False,
         'Stage22 sealed manifest/upstream science lineage changed')
    for path,digest in man['outputs_sha256'].items():
        p=(root/path).resolve()
        need(p.is_relative_to(root) and p.is_file() and sha(p)==digest,
             'Stage22 sealed artifact hash changed: '+path)
    observed={rel(root,f) for f in out.rglob('*') if f.is_file() and f.name!='Stage22_Manifest.json'}
    need(observed==set(man['outputs_sha256']),'Extra/missing files after Stage22 seal')
    info=inputs(root,s21run,full=False,with_data=True)
    d=info['data'];kr13=info['kr13'];s20=info['signed20']['s20']
    statuses=[readj(out/f'Status_{m}.json') for m in IDS]
    combined=pd.read_csv(out/'US_I10_30_OOF.csv.gz',dtype={'period':str,'participant_id':str})
    scoreboard=pd.read_csv(out/'US_I10_30_Method_Scores.csv',dtype={'method_id':str})
    need(scoreboard.method_id.tolist()==IDS and
         combined.columns.tolist()==['period','participant_id','outer_fold','method_id','information_set','p_oof'],
         'Official I10 scores or OOF schema changed')
    keys=set(zip(d.period,d.participant_id))
    nsuccess=neligible=0
    for mid,r in zip(IDS,statuses):
        need(r.get('method_id')==mid and
             r.get('official_method_name')==plan['models'][mid]['official_method_name'],
             'Signed method identity changed: '+mid)
        if r.get('status') not in SUCCESS:
            need(r.get('selection_eligible') is False and r.get('I10_oof_weighted_brier') is None,
                 'Failed method has fabricated score')
            rec=scoreboard.loc[scoreboard.method_id.eq(mid)]
            need(len(rec)==1 and pd.isna(rec.weighted_oof_brier.iloc[0]) and
                 not bool(rec.selection_eligible.iloc[0]), 'Failed method scoreboard fabricated '+mid)
            continue
        nsuccess+=1;neligible+=int(bool(r.get('selection_eligible')))
        q=out/f'OOF_{mid}.csv.gz';need(q.is_file() and sha(q)==r['oof_sha256'],'OOF changed '+mid)
        frame=pd.read_csv(q,dtype={'period':str,'participant_id':str})
        need(len(frame)==N and not frame[['period','participant_id']].duplicated().any() and
             set(zip(frame.period,frame.participant_id))==keys and
             frame.method_id.eq(mid).all() and frame.information_set.eq('I10').all(),
             'I10 participant coverage/identity invalid '+mid)
        merge=d[['period','participant_id',Y,'evaluation_weight','outer_fold']].merge(
            frame,on=['period','participant_id'],validate='one_to_one',indicator=True)
        need(merge['_merge'].eq('both').all() and merge.outer_fold_x.eq(merge.outer_fold_y).all(),
             'OOF outer fold mismatch '+mid)
        computed=score(merge[Y],merge.p_oof,merge.evaluation_weight)
        need(abs(computed-r['I10_oof_weighted_brier'])<=1e-12,'Weighted I10 Brier not reproduced '+mid)
        row=scoreboard.loc[scoreboard.method_id.eq(mid)]
        need(len(row)==1 and abs(float(row.weighted_oof_brier.iloc[0])-computed)<=1e-12 and
             bool(row.selection_eligible.iloc[0])==bool(r['selection_eligible']),
             'All-method I10 score differs '+mid)
        long=combined.loc[combined.method_id.eq(mid)].sort_values(['period','participant_id']).reset_index(drop=True)
        single=frame.sort_values(['period','participant_id']).reset_index(drop=True)
        need(len(long)==N and long[['period','participant_id','outer_fold','method_id','information_set']].equals(
             single[['period','participant_id','outer_fold','method_id','information_set']]) and
             np.allclose(long.p_oof,single.p_oof,rtol=0,atol=1e-12),
             'Combined OOF differs from single method '+mid)
        meta=[readj(out/'Method_Work'/mid/f'Outer_{k}_Meta.json') for k in range(5)]
        expected=s20.kr_stage13_selection_eligible(mid,meta,plan['options'],kr13)
        need(bool(r.get('selection_eligible'))==expected and
             r.get('status')==('SUCCEEDED' if expected else 'SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE') and
             r.get('automl_internal_weight_unverified_limitation')==(mid in kr13.AUTO),
             'Korean parity eligibility/AutoML limitation violated '+mid)
        for k,m in enumerate(meta):
            partial=out/'Method_Work'/mid/f'Outer_{k}_Predictions.csv.gz'
            need(sha(partial)==m['oof_sha256'] and m['outer_fold']==k and
                 m['train_n']+m['validation_n']==N and
                 len(m['all_candidates'])==len(plan['models'][mid]['grid']),
                 'Outer audit missing/bad metadata '+mid)
            train,inner=parent_train(info,k)
            for ix,candidate in enumerate(m['all_candidates']):
                need(candidate.get('grid_index')==ix and
                     candidate.get('params')==plan['models'][mid]['grid'][ix] and
                     math.isfinite(candidate.get('weighted_inner_oof_brier',math.nan)),
                     'Changed inner grid/score '+mid)
            best=min(m['all_candidates'],key=lambda r:(r['weighted_inner_oof_brier'],r['grid_index']))
            need(best==m['best_candidate'],'Inner best hyperparameters changed '+mid)
            check=pd.read_csv(partial,dtype={'period':str,'participant_id':str})
            part=frame.loc[frame.outer_fold.eq(k)]
            check=check.sort_values(['period','participant_id']).reset_index(drop=True)
            part=part.sort_values(['period','participant_id']).reset_index(drop=True)
            need(len(check)==len(part)==m['validation_n'] and
                 check[['period','participant_id','outer_fold','method_id','information_set']].equals(
                 part[['period','participant_id','outer_fold','method_id','information_set']]) and
                 np.allclose(check.p_oof,part.p_oof,rtol=0,atol=1e-12),
                 'I10 outer fold artifact mismatch '+mid)
            if mid in kr13.BACKEND_GROUPED:
                proof=m['internal_validation_evidence']
                need(proof and proof.get('overlap_psu_count')==0,'Internal backend PSU overlap '+mid)
                _,_,independent=kr13.prospective_backend_psu_holdout(train)
                need(proof==independent,'Backend PSU proof re-computation differs '+mid)
                for candidate in m['all_candidates']:
                    evidences=candidate['inner_backend_group_evidence']
                    need(len(evidences)==3,'Missing three inner backend audit proofs '+mid)
                    for j,item in enumerate(evidences):
                        sub=train.iloc[np.flatnonzero(inner!=j)]
                        _,_,expected_inner=kr13.prospective_backend_psu_holdout(sub)
                        need(item.get('inner_validation_fold')==j and
                             item.get('backend_group_evidence')==expected_inner,
                             'Nested backend PSU audit differs '+mid)
    need(len(combined)==nsuccess*N and
         set(combined.method_id)=={r['method_id'] for r in statuses if r['status'] in SUCCESS},
         'Combined I10 OOF incomplete')
    need(gate.get('accounted_method_tasks')==30 and
         gate.get('real_oof_complete_methods')==nsuccess and
         gate.get('eligible_i10_development_oof_methods')==neligible and
         gate.get('failed_tasks')==30-nsuccess and gate.get('I10_champion_selected') is False and
         gate.get('us_evaluation_labels_accessed') is False and
         gate.get('upstream_stage21_run')==s21run,
         'Stage22 scientific gate counts/scope changed')
    print('[STAGE22_INDEPENDENT_AUDIT_PASS]',runid)
    print('[REAL_5FOLD_COMPLETE]',nsuccess,'| ELIGIBLE_FOR_STAGE23:',neligible,'| FAILED:',30-nsuccess)
    return out,man,gate

def freeze(root,runid,s21run):
    out,man,gate=audit(root,runid,s21run)
    need(gate['eligible_i10_development_oof_methods']>0,
         'No eligible I10 method can be scientifically frozen')
    dest=root/APPROVAL_BASE/runid/'Stage22_Scientific_Freeze_APPROVED.json'
    need(not dest.exists(),'Stage22 approval already exists; refuse overwrite')
    print('Stage22 I10 run:',runid,'success:',gate['real_oof_complete_methods'],
          'eligible:',gate['eligible_i10_development_oof_methods'])
    for idx,item in enumerate(LIMITS,1):print(idx,item)
    if not yesno('是否接受Stage22 I10全部结果及限制并科学冻结？'):
        print('[BLOCK] Answered no; Stage22 remains unsigned');return
    c=readj(out/'Stage22_Execution_Contract.json')
    writej(dest,{'stage':STAGE,'run_id':runid,
      'status':'STAGE22_US_I10_30_TASKS_AUDITED_WITH_LIMITS_PASS',
      'decision':'yes','approved_utc':datetime.now(timezone.utc).isoformat(),
      'code_sha256':sha(Path(__file__).resolve()),
      'manifest_sha256':sha(out/'Stage22_Manifest.json'),
      'stage21_approved_run':s21run,'stage21_approval_sha256':c['stage21_approval_sha256'],
      'eligible_method_count':gate['eligible_i10_development_oof_methods'],
      'real_oof_complete_count':gate['real_oof_complete_methods'],
      'accepted_limits':LIMITS,'not_digital_signature':True,
      'confirmation_method':'LOCAL_YES_NO_ONLY'})
    print('[STAGE22_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]')
    print('[APPROVAL]',dest)
    print('[NEXT] --mode verify-approved')

def verify_approved(root,runid,s21run):
    out,man,gate=audit(root,runid,s21run)
    a=readj(root/APPROVAL_BASE/runid/'Stage22_Scientific_Freeze_APPROVED.json')
    c=readj(out/'Stage22_Execution_Contract.json')
    need(a.get('status')=='STAGE22_US_I10_30_TASKS_AUDITED_WITH_LIMITS_PASS' and
         a.get('run_id')==runid and a.get('decision')=='yes' and
         a.get('code_sha256')==sha(Path(__file__).resolve()) and
         a.get('manifest_sha256')==sha(out/'Stage22_Manifest.json') and
         a.get('stage21_approved_run')==s21run and
         a.get('stage21_approval_sha256')==c['stage21_approval_sha256'] and
         a.get('eligible_method_count')==gate['eligible_i10_development_oof_methods'] and
         a.get('real_oof_complete_count')==gate['real_oof_complete_methods'] and
         a.get('accepted_limits')==LIMITS and a.get('not_digital_signature') is True,
         'Stage22 post-freeze approval chain mismatch')
    print('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS] Stage22 US I10 frozen and independently rechecked')
    print('[NEXT] Stage23 independently selects S5_US/S7_US/S10_US from Stage20/21/22 eligible OOF')

class Stage22Tests(unittest.TestCase):
    def test_identity_and_scope(self):
        self.assertEqual((STAGE,N,SEED),('Stage22',8202,20261116))
        self.assertEqual(len(IDS),30)
    def test_only_real_stage21_gate(self):
        with self.assertRaises(RuntimeError):stage21_gate(Path('/tmp'),'Stage21_bad')
    def test_stage21_unfrozen_run_blocks(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            with self.assertRaises(RuntimeError):
                stage21_gate(Path(temp),'Stage21_20261118T010101_123456Z',full=False)
    def test_empty_approval_blocks(self):
        with self.assertRaises(RuntimeError):stage21_gate(Path('/tmp'),'')
    def test_reject_wrong_run(self):
        with self.assertRaises(RuntimeError):getrun(Path('/tmp'),'Stage21_20261118T000000_000001Z')
    def test_i10_definition_contract(self):
        self.assertEqual(len(I10_FEATURES),10)
        self.assertEqual(I10_FEATURES[:7],
           ['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm',
            'I5_current_smoker','I7_education_3level','I7_hypertension_history'])
        self.assertEqual(I10_FEATURES[-3:],
           ['I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day'])
    def test_yes(self):
        with patch('builtins.input',return_value='yes'):self.assertTrue(yesno('test'))
    def test_no(self):
        with patch('builtins.input',return_value='no'):self.assertFalse(yesno('test'))
    def test_yes_with_spaces(self):
        with patch('builtins.input',return_value='yes  '):self.assertTrue(yesno('test'))
    def test_invalid_answer(self):
        with patch('builtins.input',return_value='maybe'):
            with self.assertRaises(RuntimeError):yesno('test')
    def test_weighted_brier(self):
        self.assertAlmostEqual(score([0,1],[.2,.8],[1,3]),.04,12)
    def test_reject_invalid_probability(self):
        with self.assertRaises(RuntimeError):score([0,1],[.2,2],[1,1])
    def test_reject_invalid_weight(self):
        with self.assertRaises(RuntimeError):score([0,1],[.2,.8],[0,1])
    def test_hash_tampering(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            f=Path(temp)/'test.json';writej(f,{'x':1});first=sha(f)
            f.write_text('changed',encoding='utf-8')
            self.assertNotEqual(first,sha(f))
    def test_identity_order(self):
        self.assertEqual((IDS[0],IDS[-1]),('M01','M30'))
    def test_automl_candidate_not_excluded_by_default(self):
        import types as t
        kr=t.SimpleNamespace(BACKEND_GROUPED={'M29','M30'},AUTO={'M29','M30'})
        meta=[{'train_weight_policy':'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED',
          'internal_split':'GROUPED_PSU_EXPLICIT_HOLDOUT',
          'internal_validation_evidence':{'overlap_psu_count':0,'train_psu_n':9,'validation_psu_n':3}}
          for _ in range(5)]
        from pathlib import Path
        source=Path(__file__).resolve().parent/'Stage 20_US_I5_30_Algorithm_Development.py'
        if source.exists():
            m=source_mod(source,'stage20_test_eligibility')
            self.assertTrue(m.kr_stage13_selection_eligible('M29',meta,{'allow_unweighted':True},kr))
    def test_psu_group_negative_proof(self):
        self.assertFalse(bool({'overlap_psu_count':1}.get('overlap_psu_count')==0))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--mode',required=True,choices=['selftest','preflight','prepare','approve','run',
           'resume','worker','audit','freeze','verify-approved'])
    ap.add_argument('--project-root',type=Path,default=Path('.'))
    ap.add_argument('--stage21-run-id')
    ap.add_argument('--run-id')
    ap.add_argument('--method-id')
    ap.add_argument('--allow-unweighted',action='store_true')
    ap.add_argument('--allow-automl-exploratory',action='store_true')
    ap.add_argument('--allow-pytabkit-wrapper',action='store_true')
    ap.add_argument('--per-method-timeout',type=int,default=14400)
    ap.add_argument('--max-new-methods',type=int)
    args=ap.parse_args()
    if args.mode=='selftest':
        tests=unittest.defaultTestLoader.loadTestsFromTestCase(Stage22Tests)
        res=unittest.TextTestRunner(verbosity=2).run(tests)
        if res.wasSuccessful():
            print('[PASS] Stage22',res.testsRun,'software tests (no real model trained)');return 0
        return 2
    root=args.project_root.expanduser().resolve()
    need((root/CODE_BASE).is_dir() and (root/'02_Raw_Data_READ_ONLY').is_dir(),
         'Start from the real NHANES/KNHANES project root')
    need(bool(args.stage21_run_id) and S21_PATTERN.fullmatch(args.stage21_run_id),
         'Provide exact science-frozen Stage21 --stage21-run-id; no implicit or legacy fallback')
    if args.mode=='preflight':preflight(root,args.stage21_run_id);return 0
    if args.mode=='prepare':prepare(root,args.stage21_run_id,options_from(args));return 0
    need(args.run_id,'Exact Stage22 --run-id required after prepare')
    if args.mode=='approve':approve(root,args.run_id,args.stage21_run_id);return 0
    if args.mode=='worker':train_method(root,args.run_id,args.stage21_run_id,args.method_id);return 0
    if args.mode in ('run','resume'):
        need(args.max_new_methods is None or 1<=args.max_new_methods<=30,
             '--max-new-methods must be 1..30')
        execute(root,args.run_id,args.stage21_run_id,args.per_method_timeout,args.max_new_methods)
        return 0
    if args.mode=='audit':audit(root,args.run_id,args.stage21_run_id);return 0
    if args.mode=='freeze':freeze(root,args.run_id,args.stage21_run_id);return 0
    verify_approved(root,args.run_id,args.stage21_run_id)
    return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (RuntimeError,ValueError,KeyError,TypeError,ImportError,FileNotFoundError,
            PermissionError,json.JSONDecodeError,OSError) as exc:
        print('[FAIL] Stage22:',exc,file=sys.stderr,flush=True)
        sys.exit(2)
