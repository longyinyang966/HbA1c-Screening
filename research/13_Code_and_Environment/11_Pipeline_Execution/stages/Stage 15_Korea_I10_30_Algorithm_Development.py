#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage15 | 2026-11-16 protocol | Korean I10 grouped nested CV.

Frozen Stage12 I10 feature contract: exact I5 five inputs, education and
hypertension history (I7), plus SBP, DBP and sedentary minutes per day.
Same KNHANES 2022/23 N=8243 common sample, same PSU groups and legal weights.
Stage13 I5 and Stage14 I7 are already frozen; Stage15 verifies only the
Stage14 audit/freeze provenance and approved hyperparameter plans.

Workflow: selftest -> preflight -> prepare -> approve -> run/resume -> audit -> freeze.
The prospective protocol is saved and approved BEFORE any real candidate fitting.
Only signed KNHANES 2022/2023 development I10-common participants are read.
Never read 2024 participants, holdout outcomes, or US evaluation outcomes.
No method substitution, no invented results, no silent unweighted training.
Stage16 alone selects S10 after the independent three-layer OOF audit.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import inspect
import itertools
import json
import math
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import time
import traceback
import warnings
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

STAGE = 'Stage15'
PROTO = '2026-11-16'
S10 = 'Stage10_20261116T083038_296643Z'
S11 = 'Stage11_20261116T085707_571330Z'
S12 = 'Stage12_20261116T103638_549956Z'
S12_NAME = 'Stage 12_Korea_Foldwise_Preprocessing_and_30_Algorithm_Registry.py'
S14 = 'Stage14_20261116T160727_292441Z'
S14_NAME = 'Stage 14_Korea_I7_30_Algorithm_Development.py'
ROOT_SCRIPTS = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
BASE = Path('05_Modeling_and_Validation/01_Korea_Experiments')
QC = Path('14_Quality_Control_and_Audit/Stage15/Approvals')
LABEL = 'Y_HbA1c_ge_5p7_candidate'
SEED = 20261116
N = 8243
RUN_REGEX = re.compile(r'Stage15_\d{8}T\d{6}_\d{6}Z')
ENV = {'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1',
       'VECLIB_MAXIMUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1','TOKENIZERS_PARALLELISM':'false'}
# Non-weighted paths are NOT equivalent to survey-weighted model fitting.
UNWEIGHTED = {'M19','M20','M21','M22','M23','M24','M28'}
AUTO = {'M29','M30'}
BACKEND_GROUPED = {'M22','M23','M24','M28','M29','M30'}
PARENT_STAGE14_SOURCE_SHA256 = '65924ff1fb8a8b865ecf44dee875eeaf4195afa1b5f95563531fa596a3c7ef3c'
SYNTHETIC_BACKEND_SMOKE_ZIP_SHA256 = '9e4f51afb8be50316330add0c40211109e506cc07c65faffdc8dff00d296327d'
SVM = {'M17','M18'}
# M25/26/27 official identities are the signed Stage12 identities, never pretrained TabPFN/etc.


def need(ok, why):
    if not ok:
        raise RuntimeError('STAGE15_STOP: '+str(why))


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for x in iter(lambda:f.read(1024*1024),b''):h.update(x)
    return h.hexdigest()


def digest_bytes(b): return hashlib.sha256(b).hexdigest()


def readj(path): return json.loads(Path(path).read_text(encoding='utf-8'))


def writej(path,data):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:
        json.dump(data,f,ensure_ascii=False,indent=2,sort_keys=True,default=str);f.write('\n')


def writecsv(path,rows,fields=None):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    need(bool(rows or fields),'CSV lacks schema')
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields or list(rows[0]));w.writeheader();w.writerows(rows)


def rel(root,path):
    p=Path(path).resolve(); need(p.is_relative_to(root),'Unsafe file path')
    return p.relative_to(root).as_posix()


def lib_from_path(path):
    spec=importlib.util.spec_from_file_location('stage12_signed_stage15',path)
    need(spec is not None and spec.loader is not None,'Stage12 source cannot load')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    return m


def selected(root,runid):
    need(bool(runid) and RUN_REGEX.fullmatch(runid),'Exact Stage15 --run-id required')
    p=(root/BASE/runid).resolve()
    need(p.parent==(root/BASE).resolve() and p.is_dir(),'Missing/unsafe Stage15 run')
    return p


def verified_stage14_freeze(root):
    """Only read signed Stage14 METADATA; never I7 scores or OOF results.

    The previous frozen stage is immutable; Stage15 cannot operate if its
    approved source / manifest / gate has been edited or a different run used.
    """
    s14=root/BASE/S14
    src=root/ROOT_SCRIPTS/S14_NAME
    record=root/'14_Quality_Control_and_Audit/Stage14/Approvals'/S14/'Stage14_Scientific_Freeze_APPROVED.json'
    manifest=s14/'Stage14_Manifest.json'
    gate_file=s14/'Stage14_Scientific_Gate.json'
    plan_file=s14/'Stage14_Prospective_Model_Plan.json'
    for p in (src,record,manifest,gate_file,plan_file):
        need(p.is_file(),'Signed Stage14 ancestor missing: '+str(p))
    r=readj(record)
    m=readj(manifest)
    g=readj(gate_file)
    need(r.get('stage')=='Stage14' and r.get('run_id')==S14 and
         r.get('status')=='STAGE14_I7_30_METHOD_TASKS_AUDITED_WITH_LIMITATIONS_PASS' and
         r.get('approver_declared')=='Yang Longyin' and
         r.get('real_oof_complete_count')==30 and
         r.get('eligible_method_count')==30,
         'Frozen Stage14 researcher signoff inconsistent')
    need(r.get('code_sha256')==sha(src)==PARENT_STAGE14_SOURCE_SHA256 and
         r.get('manifest_sha256')==sha(manifest),
         'Frozen Stage14 SHA-256 lineage changed')
    need(m.get('run_id')==S14 and m.get('stage')=='Stage14' and
         m.get('code_sha256')==sha(src) and
         m.get('KR2024_participant_or_outcome_access') is False and
         m.get('outputs',{}).get(rel(root,gate_file))==sha(gate_file) and
         m.get('outputs',{}).get(rel(root,plan_file))==sha(plan_file),
         'Stage14 manifest/gate integrity mismatch')
    need(g.get('run_id')==S14 and g.get('I7_champion_selected') is False and
         g.get('KR2024_participant_or_outcome_access') is False and
         g.get('accounted_method_tasks')==30 and
         g.get('eligible_i7_development_oof_methods')==30,
         'Stage14 gate/holdout policy mismatch')
    return [src,record,manifest,gate_file,plan_file]


def upstream(root,need_data=True,do_full_audit=True):
    """Signed Stage12 is the ONLY live loader. Read labels from one frozen KR dev file."""
    code=root/ROOT_SCRIPTS/S12_NAME
    need(code.is_file(),'Stage12 source missing')
    m=lib_from_path(code)
    stage12=root/BASE/S12
    approval=root/'14_Quality_Control_and_Audit/Stage12/Approvals'/S12/'Stage12_Scientific_Freeze_APPROVED.json'
    a=readj(approval); man=readj(stage12/'Stage12_Manifest.json')
    need(a.get('run_id')==S12 and a.get('status')=='STAGE12_KR_METHOD_PROTOCOL_FREEZE_WITH_LIMITS_PASS',
         'Stage12 signed approval invalid')
    need(a.get('stage12_code_sha256')==sha(code) and
         a.get('stage12_manifest_sha256')==sha(stage12/'Stage12_Manifest.json') and
         a.get('stage12_output_sha256')==man.get('output_sha256'),
         'Stage12 approved code/manifest/output mismatch')
    need(a.get('stage11_signed_run')==S11 and a.get('approver_declared')=='Yang Longyin',
         'Stage12 approved scientific lineage mismatch')
    gate=readj(stage12/'Stage12_Scientific_Gate.json')
    need(gate.get('korea_2024_outcome_access') is False and
         gate.get('candidate_models_fit_on_real_data')==0 and
         gate.get('model_registry_count')==30 and
         gate.get('M27_R_reference_status')=='R_WEIGHTED_QDA_NUMERIC_REFERENCE_PASS',
         'Stage12 scientific gate invalid')
    registry=pd.read_csv(stage12/'KR_Model_Registry.csv',dtype={'method_id':str})
    need(registry.method_id.tolist()==[f'M{i:02d}' for i in range(1,31)],'Stage12 M01-30 registry changed')
    expected_i10=['I5_age_years','I5_female','I5_bmi_kg_m2',
                  'I5_waist_cm','I5_current_smoker','I7_education_3level',
                  'I7_hypertension_history','I10_sbp_mmHg',
                  'I10_dbp_mmHg','I10_sedentary_min_day']
    need(m.SETS.get('I10')==expected_i10 and m.FEATURES[:10]==expected_i10,
         'Frozen Stage12 I10 ten-input definition changed')
    names=dict(zip(registry.method_id,registry.official_method_name))
    need('LASSO' in names['M25'] and 'Gaussian' in names['M26'] and 'Shrinkage' in names['M27'],
         'Stage12 official M25-27 identities changed')
    # This is a signed input; never rewrite or import an archived legacy Stage12 source.
    stage14_lineage=verified_stage14_freeze(root)
    inputs=[*stage14_lineage,code,approval,stage12/'Stage12_Manifest.json',stage12/'Stage12_Scientific_Gate.json',
            stage12/'KR_Model_Registry.csv',stage12/'KR_Hyperparameter_Protocol.json',
            stage12/'KR_Foldwise_Preprocessing_Contract.json',
            stage12/'KR_Selection_and_Calibration_Protocol.json',
            stage12/'Train_vs_Evaluation_Weight_Eligibility.csv',
            stage12/'KR_Inner_CV_Folds_With_Parent_Outer.csv']
    for p in inputs:
        need(p.is_file(),'Missing signed contract: '+str(p))
        relative=rel(root,p)
        if relative in man.get('output_sha256',{}):
            need(man['output_sha256'][relative]==sha(p),'Signed Stage12 output changed: '+relative)
    if do_full_audit:
        m.audit(root,S12)
    if not need_data:return m,names,inputs
    data,inner,stage11_inputs,_=m.upstream(root)
    expected_i10=['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm',
                 'I5_current_smoker','I7_education_3level','I7_hypertension_history',
                 'I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
    need(m.SETS.get('I10')==expected_i10 and all(c in data.columns for c in expected_i10),
         'Frozen Stage12 I10 ten-input feature contract changed')
    source=root/'04_Analysis_Ready_Data'/S10/'Development/KNHANES_DEVELOPMENT_I10_COMMON.parquet'
    need(source.is_file(),'Frozen KR development parquet absent')
    need(man['input_sha256'][rel(root,source)]==sha(source),'Frozen Korean development hash changed')
    y=pd.read_parquet(source,columns=['period','participant_id',LABEL])
    y['period']=y['period'].astype(str)
    y['participant_id']=y['participant_id'].astype('string')
    need(len(y)==N and not y.duplicated(['period','participant_id']).any(),
         'Frozen development outcomes IDs invalid')
    data=data.merge(y,on=['period','participant_id'],how='left',validate='one_to_one',indicator=True)
    need(len(data)==N and data['_merge'].eq('both').all() and data[LABEL].isin([0,1]).all() and
         int(data[LABEL].sum())==2058,'Frozen Korean development labels invalid')
    data=data.drop(columns='_merge')
    need(len(inner)==32972 and inner.parent_outer_fold.nunique()==5,
         'Frozen parent-outer inner folds invalid')
    return m,data,inner,names,list(dict.fromkeys([*inputs,*stage11_inputs,source]))


def param_grids(stage12_hyper):
    """M04, M14, M25-27 exact values copied from frozen Stage12 search-contract.
    Remaining grids were prospectively approved at Stage13 and identically reused by Stage14, not originally at Stage12.
    """
    h=stage12_hyper
    h14=h['M14'];h27=h['M27']
    g={
      'M01':[{}],
      'M02':[{'C':v} for v in h['M01_M03_M25']['C_grid']],
      'M03':[{'C':v,'l1_ratio':.5} for v in h['M01_M03_M25']['C_grid']],
      'M04':[{'C':v} for v in h['M04']['C_grid']],
      'M05':[{'lam':v} for v in [.6,6.]],
      'M06':[{'max_leaves':v} for v in [3,5]],
      'M07':[{'max_depth':v} for v in [3,6]],
      'M08':[{'n_estimators':v} for v in [100,200]],
      'M09':[{'min_samples_leaf':v} for v in [5,10]],
      'M10':[{'min_samples_leaf':v} for v in [5,10]],
      'M11':[{'learning_rate':v} for v in [.05,.1]],
      'M12':[{'max_leaf_nodes':v} for v in [15,31]],
      'M13':[{'max_depth':v} for v in [3,5]],
      'M14':[dict(n_estimators=n,num_leaves=l,min_child_samples=mc,
                  learning_rate=h14['learning_rate'])
             for n,l,mc in itertools.product(h14['n_estimators'],h14['num_leaves'],h14['min_child_samples'])],
      'M15':[{'depth':v} for v in [4,6]],
      'M16':[{'n_estimators':v} for v in [150,250]],
      'M17':[{'C':v} for v in [.1,1.]],
      'M18':[{'C':v} for v in [.1,1.]],
      'M19':[{'n_neighbors':v} for v in [15,35]],
      'M20':[{'shrinkage':v} for v in [None,'auto']],
      'M21':[{'hidden_layer_sizes':v} for v in [[32,16],[64,32]]],
      'M22':[{'n_epochs':64}],
      'M23':[{'n_epochs':64}],
      'M24':[{'n_epochs':64}],
      'M25':[{'C':v} for v in h['M25']['C_grid']],
      'M26':[{'var_smoothing':v} for v in h['M26']['var_smoothing_grid']],
      'M27':[{'shrinkage':s,'ridge':r} for s,r in itertools.product(h27['shrinkage_grid'],h27['ridge_grid'])],
      'M28':[{'n_epochs':64}],
      'M29':[{'time_limit':120}],
      'M30':[{'time_budget':120}],
    }
    need(list(g)==[f'M{i:02d}' for i in range(1,31)] and
         len(g['M14'])==12 and len(g['M27'])==15,'Prospective search grid invalid')
    return g


def modules_for(mid):
    if mid in {'M01','M02','M03','M04','M07','M08','M09','M10','M11','M12','M17','M18','M19','M20','M21','M25','M26','M27'}:
        return ['sklearn']
    return {'M05':['pygam'],'M06':['interpret'],'M13':['xgboost'],
            'M14':['lightgbm'],'M15':['catboost'],'M16':['ngboost'],
            'M22':['pytabkit'],'M23':['pytabkit'],'M24':['pytabkit'],
            'M28':['pytabkit'],'M29':['autogluon.tabular'],'M30':['flaml']}[mid]


def probe(mod):
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError,ValueError,ModuleNotFoundError):return False


def preflight(root=None):
    reg=None
    if root:
        try:
            src=root/BASE/S12/'KR_Model_Registry.csv'
            if src.is_file():reg=pd.read_csv(src)
        except Exception:pass
    for i in range(1,31):
        mid=f'M{i:02d}';deps=modules_for(mid)
        name=reg.iloc[i-1]['official_method_name'] if reg is not None else mid
        installed=all(probe(k) for k in deps)
        print(mid,'|',name,'|',','.join(deps),'|',
              'DEPENDENCY_DETECTABLE' if installed else 'DEPENDENCY_MISSING',
              '|',('UNWEIGHTED_PATH_REVIEW_REQUIRED' if mid in UNWEIGHTED else
                   'INTERNAL_AUTOML_SPLIT_REVIEW_REQUIRED' if mid in AUTO else 'WEIGHT_API_TO_VERIFY'),
              flush=True)
    print('PREFLIGHT_COMPLETE | discovery is not proof of API, licence or real training capability')


def scoring(y,p,w):
    y=np.asarray(y,int);p=np.asarray(p,float);w=np.asarray(w,float)
    need(len(y)==len(p)==len(w) and len(y)>0 and set(np.unique(y)).issubset({0,1}) and
         np.isfinite(p).all() and np.all((p>=0)&(p<=1)) and
         np.isfinite(w).all() and np.all(w>0),'Invalid Brier arguments')
    return float(np.average((y-p)**2,weights=w))


class ProspectiveRCS:
    """Stage12 train-only 4 quantile knots, expressed in standardized coordinates.

    Stage12 exploratory transform had standardized predictor but left knots on raw
    scale. This source reuses the prospectively signed Stage13 scale-alignment fix
    protocol and does NOT modify frozen Stage12 artifacts.
    """
    def __init__(self,mod,features):self.mod=mod;self.features=features
    def transform(self,frame):
        z=self.base.transform(frame[self.features])
        for col in self.features:
            if col in self.mod.BINARY or col==self.mod.EDU:continue
            s=self.base.stats[col];sd=s['sd'];avg=s['mean']
            a=z[col].to_numpy(float)
            # Knot quantiles were computed from FIT DATA only, in .fit(), see below.
            knots=(self.knots[col]-avg)/sd
            if knots[-1]-knots[0]<=1e-10 or knots[-1]-knots[-2]<=1e-10:
                for j in range(2):z[col+f'_rcs{j+1}']=0.
                continue
            b,e=knots[-2:]
            for j in range(2):
                start=knots[j]
                fn=(np.maximum(a-start,0.)**3
                    -(e-start)/(e-b)*np.maximum(a-b,0.)**3
                    +(b-start)/(e-b)*np.maximum(a-e,0.)**3)
                z[col+f'_rcs{j+1}']=fn/(e-knots[0])**2
        return z
    def fit(self,tr):
        self.base=self.mod.FoldwiseTransform(self.features,'linear').fit(tr[self.features])
        self.knots={}
        for col in self.features:
            if col in self.mod.BINARY or col==self.mod.EDU:continue
            arr=pd.to_numeric(tr[col],errors='coerce').to_numpy(float)
            arr=arr[np.isfinite(arr)]
            need(len(arr)>0,'Missing RCS training observations')
            self.knots[col]=np.quantile(arr,[.05,.35,.65,.95])
        return self


def prepare_transform(mod,mid,tr):
    cols=mod.SETS['I10']
    if mid=='M04':return ProspectiveRCS(mod,cols).fit(tr)
    mode='native_nan' if mid in {'M12','M13','M14','M15'} else 'linear'
    return mod.FoldwiseTransform(cols,mode).fit(tr[cols])


def make_estimator(mod,mid,params):
    from sklearn.linear_model import LogisticRegression
    from sklearn.tree import DecisionTreeClassifier
    from sklearn.ensemble import (BaggingClassifier, RandomForestClassifier, ExtraTreesClassifier,
                                  AdaBoostClassifier, HistGradientBoostingClassifier)
    from sklearn.svm import SVC
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
    from sklearn.neural_network import MLPClassifier
    if mid=='M01':return LogisticRegression(penalty=None,max_iter=3000,random_state=SEED)
    if mid=='M02':return LogisticRegression(C=params['C'],max_iter=3000,random_state=SEED)
    if mid=='M03':return LogisticRegression(C=params['C'],penalty='elasticnet',
        l1_ratio=params['l1_ratio'],solver='saga',max_iter=4000,random_state=SEED,n_jobs=1)
    if mid=='M04':return LogisticRegression(C=params['C'],max_iter=3000,random_state=SEED)
    if mid=='M05':
        from pygam import LogisticGAM
        return LogisticGAM(lam=params['lam'],max_iter=150,verbose=False)
    if mid=='M06':
        from interpret.glassbox import ExplainableBoostingClassifier
        return ExplainableBoostingClassifier(max_leaves=params['max_leaves'],interactions=0,n_jobs=1,random_state=SEED)
    if mid=='M07':return DecisionTreeClassifier(max_depth=params['max_depth'],min_samples_leaf=25,random_state=SEED)
    if mid=='M08':return BaggingClassifier(estimator=DecisionTreeClassifier(max_depth=5,random_state=SEED),
          n_estimators=params['n_estimators'],n_jobs=1,random_state=SEED)
    if mid=='M09':return RandomForestClassifier(n_estimators=200,min_samples_leaf=params['min_samples_leaf'],
          n_jobs=1,random_state=SEED)
    if mid=='M10':return ExtraTreesClassifier(n_estimators=200,min_samples_leaf=params['min_samples_leaf'],
          n_jobs=1,random_state=SEED)
    if mid=='M11':return AdaBoostClassifier(n_estimators=150,learning_rate=params['learning_rate'],random_state=SEED)
    if mid=='M12':return HistGradientBoostingClassifier(max_iter=200,max_leaf_nodes=params['max_leaf_nodes'],
          random_state=SEED)
    if mid=='M13':
        from xgboost import XGBClassifier
        return XGBClassifier(n_estimators=200,max_depth=params['max_depth'],learning_rate=.05,n_jobs=1,
            random_state=SEED,tree_method='hist',eval_metric='logloss')
    if mid=='M14':
        from lightgbm import LGBMClassifier
        return LGBMClassifier(objective='binary',verbosity=-1,n_jobs=1,random_state=SEED,**params)
    if mid=='M15':
        from catboost import CatBoostClassifier
        return CatBoostClassifier(iterations=200,depth=params['depth'],learning_rate=.05,verbose=False,
                                  thread_count=1,random_seed=SEED,allow_writing_files=False)
    if mid=='M16':
        from ngboost import NGBClassifier
        return NGBClassifier(n_estimators=params['n_estimators'],learning_rate=.04,verbose=False,random_state=SEED)
    if mid in SVM:return SVC(kernel='linear' if mid=='M17' else 'rbf',C=params['C'],
                             probability=False,random_state=SEED)
    if mid=='M19':return KNeighborsClassifier(n_neighbors=params['n_neighbors'],weights='distance',n_jobs=1)
    if mid=='M20':return LinearDiscriminantAnalysis(solver='svd' if params['shrinkage'] is None else 'lsqr',
                                                   shrinkage=params['shrinkage'])
    if mid=='M21':return MLPClassifier(hidden_layer_sizes=tuple(params['hidden_layer_sizes']),
                                      max_iter=300,early_stopping=False,random_state=SEED)
    if mid in {'M22','M23','M24','M28'}:
        import pytabkit
        cl={'M22':'RealMLP_TD_Classifier','M23':'TabM_D_Classifier',
            'M24':'FTT_D_Classifier','M28':'TabR_S_D_Classifier'}[mid]
        cls=getattr(pytabkit,cl)
        kw={'device':'cpu','random_state':SEED,'n_cv':1,'n_refit':0,'verbosity':0}
        if mid=='M24':kw['max_epochs']=params['n_epochs']
        else:kw['n_epochs']=params['n_epochs']
        return cls(**kw)
    if mid=='M25':return LogisticRegression(penalty='l1',solver='liblinear',
              C=params['C'],max_iter=3000,random_state=SEED)
    if mid=='M26':
        from sklearn.naive_bayes import GaussianNB
        return GaussianNB(var_smoothing=params['var_smoothing'])
    if mid=='M27':return mod.WeightedShrinkageQDA(shrinkage=params['shrinkage'],ridge=params['ridge'])
    if mid in AUTO:return None
    raise RuntimeError('No implementation for '+mid)


def validate_prob(p,n):
    p=np.asarray(p,float)
    if p.ndim==2:
        need(p.shape==(n,2),'Expected 2-class probability matrix')
        p=p[:,1]
    p=p.reshape(-1)
    need(len(p)==n and np.isfinite(p).all() and (p>=0).all() and (p<=1).all(),
         'Invalid probability array')
    return p


def prospective_backend_psu_holdout(tr):
    """Prospective label-independent group-disjoint validation split in current fit fold.

    Returns positional indices relative to the passed current fit fold; never uses
    parent-inner/outer evaluation participants to tune an estimator.
    """
    from sklearn.model_selection import GroupShuffleSplit
    groups=tr.group_key.astype(str).to_numpy()
    need(len(groups)==len(tr) and len(set(groups))>=5,
         'Insufficient PSU groups for backend internal validation')
    i_train,i_val=next(GroupShuffleSplit(n_splits=1,test_size=.2,
        random_state=SEED+122).split(np.arange(len(tr)),groups=groups))
    a=set(groups[i_train]);b=set(groups[i_val]);overlap=len(a.intersection(b))
    need(len(i_train)>0 and len(i_val)>0 and overlap==0,
         'Backend internal validation PSU leakage')
    y=tr[LABEL].to_numpy(int)
    need(len(set(y[i_train]))==2 and len(set(y[i_val]))==2,
         'Backend train/internal validation contains one outcome class')
    evidence={'policy':'EXPLICIT_PSU_GROUP_DISJOINT_HOLDOUT',
              'train_n':len(i_train),'validation_n':len(i_val),
              'train_psu_n':len(a),'validation_psu_n':len(b),
              'overlap_psu_count':overlap,
              'train_group_sha256':digest_bytes(('\n'.join(sorted(a))+'\n').encode('utf-8')),
              'validation_group_sha256':digest_bytes(('\n'.join(sorted(b))+'\n').encode('utf-8'))}
    return i_train,i_val,evidence


def model_fit(mod,mid,params,tr,workspace,options):
    cols=mod.SETS['I10']
    # Deep and AutoML implementations reserve some PSU groups for explicitly
    # declared backend internal tuning, and train their transforms ONLY on
    # the remaining groups. This prevents even internal-tuning transform leakage.
    internal_train=None;internal_val=None;group_audit=None
    if mid in BACKEND_GROUPED:
        internal_train,internal_val,group_audit=prospective_backend_psu_holdout(tr)
        prep=prepare_transform(mod,mid,tr.iloc[internal_train])
    else:
        prep=prepare_transform(mod,mid,tr)
    X=prep.transform(tr[cols])
    y=tr[LABEL].to_numpy(int)
    w=tr.development_weight.to_numpy(float)
    need(np.isfinite(w).all() and np.all(w>0),'Invalid development training weights')
    w=w/np.mean(w)
    policy=('UNWEIGHTED_EXPLICIT' if mid in UNWEIGHTED else
            'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED' if mid in AUTO else 'WEIGHTED_FIT')
    if mid in UNWEIGHTED:need(options.get('allow_unweighted') is True,
                               'Unweighted method not pre-approved')
    if mid in AUTO:
        need(options.get('allow_automl_exploratory') is True,
             'AutoML internal PSU tuning not pre-approved')
    if mid in {'M22','M23','M24','M28'}:
        need(options.get('allow_pytabkit_wrapper') is True,
             'Third-party pytabkit wrapper not pre-approved')
    estimator=make_estimator(mod,mid,params)
    state={'model':estimator,'prep':prep,'weight_policy':policy,
           'trained_weight_applied':False,
           'backend_internal_weight_consumption_verified':False if mid in AUTO else None,
           'internal_split':'NONE',
           'backend':'sklearn/custom',
           'internal_validation_evidence':group_audit,
           'weight_implementation_note':'Weight is passed to supported fit API only; backend-specific consumption must be verified.'}
    if mid=='M29':
        from autogluon.tabular import TabularPredictor
        workspace.mkdir(parents=True,exist_ok=True)
        # A disjoint tuning_data argument prevents the default RANDOM
        # internal validation split; no hidden bagging/dynamic stacking.
        frame=X.copy();frame['_target_']=y;frame['_weight_']=w
        sub_train=frame.iloc[internal_train].copy()
        sub_val=frame.iloc[internal_val].copy()
        need(set(tr.iloc[internal_train].group_key).isdisjoint(
             set(tr.iloc[internal_val].group_key)),
             'AutoGluon tuning_data PSU leakage')
        estimator=TabularPredictor(label='_target_',problem_type='binary',
                    eval_metric='log_loss',sample_weight='_weight_',
                    weight_evaluation=True,path=str(workspace/'autogluon'),
                    verbosity=0)
        estimator.fit(sub_train,tuning_data=sub_val,
                      time_limit=params['time_limit'],presets='medium_quality',
                      num_cpus=1,num_gpus=0,num_bag_folds=0,
                      dynamic_stacking=False,calibrate_decision_threshold=False,
                      fit_weighted_ensemble=False)
        state.update(model=estimator,backend='AutoGluon',
                     trained_weight_applied=True,
                     internal_split='GROUPED_PSU_EXPLICIT_TUNING_DATA')
    elif mid=='M30':
        from flaml import AutoML
        estimator=AutoML()
        # Use a fully explicit group-disjoint holdout; requesting grouped CV
        # without verifying the backend's internal fold logs is insufficient.
        estimator.fit(X_train=X.iloc[internal_train],
                      y_train=y[internal_train],
                      X_val=X.iloc[internal_val],y_val=y[internal_val],
                      task='classification',time_budget=params['time_budget'],
                      sample_weight=w[internal_train],
                      sample_weight_val=w[internal_val],
                      metric='log_loss',eval_method='holdout',n_jobs=1,
                      verbose=0,seed=SEED)
        state.update(model=estimator,backend='FLAML',
                     trained_weight_applied=True,
                     internal_split='GROUPED_PSU_EXPLICIT_HOLDOUT')
    elif mid in SVM:
        # Explicit PSU-only probability calibration INSIDE training fold.
        from sklearn.model_selection import GroupKFold
        from sklearn.linear_model import LogisticRegression
        groups=tr.group_key.astype(str).to_numpy()
        count=len(set(groups));need(count>=3,'Too few groups for SVM calibration')
        fold=GroupKFold(n_splits=3)
        decision=np.full(len(tr),np.nan)
        for ti,vi in fold.split(X,y,groups):
            # Calibration OOF transforms MUST be fitted on calibration-training
            # PSU groups alone; no scaler or imputer can see calibration holdout.
            cal_train=tr.iloc[ti]
            cal_valid=tr.iloc[vi]
            need(set(cal_train.group_key).isdisjoint(set(cal_valid.group_key)),
                 'SVM calibration PSU fold leakage')
            fold_transform=prepare_transform(mod,mid,cal_train)
            x_ti=fold_transform.transform(cal_train[cols])
            x_vi=fold_transform.transform(cal_valid[cols])
            base=make_estimator(mod,mid,params)
            base.fit(x_ti,y[ti],sample_weight=w[ti])
            decision[vi]=base.decision_function(x_vi)
        need(np.isfinite(decision).all(),'SVM grouped calibration OOF incomplete')
        cal=LogisticRegression(C=1e6,solver='lbfgs',max_iter=2000,random_state=SEED)
        cal.fit(decision.reshape(-1,1),y,sample_weight=w)
        estimator.fit(X,y,sample_weight=w)
        state.update(model=estimator,platt=cal,trained_weight_applied=True,
                     backend='SVC_GroupKFold_Platt',internal_split='GROUPED_PSU_ONLY')
    elif mid=='M05':
        estimator.fit(X.to_numpy(float),y,weights=w)
        state['trained_weight_applied']=True
    elif mid=='M27':
        estimator.fit(X.to_numpy(float),y,sample_weight=w)
        state['trained_weight_applied']=True
    elif mid in {'M22','M23','M24','M28'}:
        # pytabkit's documented fit accepts val_idxs but no sample_weight.
        # Validation groups never enter training fit, with their indices
        # relative to the current outer/inner training fold's X.
        estimator.fit(X.reset_index(drop=True),y,
                      val_idxs=np.asarray(internal_val,dtype=int))
        state.update(backend='pytabkit',trained_weight_applied=False,
                     internal_split='GROUPED_PSU_EXPLICIT_VAL_IDXS')
    elif mid in UNWEIGHTED:
        estimator.fit(X,y)
        state['trained_weight_applied']=False
    else:
        try:param=inspect.signature(estimator.fit).parameters
        except (ValueError,TypeError):param={}
        need('sample_weight' in param,mid+' sample_weight API not verified')
        estimator.fit(X,y,sample_weight=w)
        state['trained_weight_applied']=True
    return state


def model_predict(state,mid,frame,mod):
    X=state['prep'].transform(frame[mod.SETS['I10']])
    if mid in SVM:
        raw=state['model'].decision_function(X)
        return validate_prob(state['platt'].predict_proba(np.asarray(raw).reshape(-1,1)),len(frame))
    if mid=='M29':return validate_prob(state['model'].predict_proba(X,as_multiclass=False),len(frame))
    m=state['model'];xs=X.to_numpy(float) if mid in {'M05','M27'} else X
    need(hasattr(m,'predict_proba'),'Not a probability estimator '+mid)
    return validate_prob(m.predict_proba(xs),len(frame))


def parent_inner(data,inner,parent):
    tr=data.loc[data.outer_fold.ne(parent)].copy()
    j=inner.loc[inner.parent_outer_fold.eq(parent),['period','participant_id','inner_fold']]
    need(len(j)==len(tr) and not j.duplicated(['period','participant_id']).any(),
         'Frozen inner parent membership mismatch')
    map_fold=j.set_index(['period','participant_id'])['inner_fold']
    key=pd.MultiIndex.from_frame(tr[['period','participant_id']])
    need(key.isin(map_fold.index).all(),'Missing inner fold identity')
    fold=map_fold.reindex(key).to_numpy(int)
    need(set(fold)=={0,1,2},'Expected three inner folds')
    return tr,fold


def candidate_oof(mod,data,mid,params,inner,work,options):
    pred=np.full(len(data),np.nan)
    backend_evidence=[]
    for k in range(3):
        tr=data.iloc[np.flatnonzero(inner!=k)];val=data.iloc[np.flatnonzero(inner==k)]
        need(set(tr.group_key).isdisjoint(set(val.group_key)),'Inner PSU leakage')
        state=model_fit(mod,mid,params,tr,work/f'inner{k}',options)
        pred[inner==k]=model_predict(state,mid,val,mod)
        backend_evidence.append({'inner_validation_fold':k,
             'backend_group_evidence':state['internal_validation_evidence']})
    need(np.isfinite(pred).all(),'Inner OOF missing')
    return pred,backend_evidence


def train_one(root,run,mid):
    method_started=time.monotonic()
    run_contract=readj(run/'Stage15_Execution_Contract.json')
    plan=readj(run/'Stage15_Prospective_Model_Plan.json')
    approval=readj(run/'Stage15_Prospective_Approval.json')
    verify_plan(root,run,run_contract,plan,approval)
    mod,data,inner,names,inputs=upstream(root,do_full_audit=False)
    need(plan['models'][mid]['name']==names[mid],'Official algorithm identity mismatch '+mid)
    options=plan['options']
    if not all(probe(d) for d in modules_for(mid)):
        raise RuntimeError('DEPENDENCY_MISSING: '+','.join(modules_for(mid)))
    if mid in UNWEIGHTED and not options['allow_unweighted']:
        raise RuntimeError('UNWEIGHTED_NOT_APPROVED')
    if mid in AUTO and not options['allow_automl_exploratory']:
        raise RuntimeError('AUTOML_INTERNAL_SPLIT_NOT_APPROVED')
    if mid in {'M22','M23','M24','M28'} and not options['allow_pytabkit_wrapper']:
        raise RuntimeError('PYTABKIT_WRAPPER_NOT_REVIEWED')
    workspace=run/'Method_Work'/mid
    workspace.mkdir(parents=True,exist_ok=True)
    folds=[]
    for outer in range(5):
        part=workspace/f'Outer_{outer}_Predictions.csv.gz'
        meta=workspace/f'Outer_{outer}_Meta.json'
        if part.is_file() and meta.is_file():
            details=readj(meta)
            need(details['oof_sha256']==sha(part),'Cached prediction hash invalid')
            folds.append(pd.read_csv(part,dtype={'period':str,'participant_id':str}))
            print(mid,'outer',outer,'CACHED_PASS',flush=True)
            continue
        if part.exists() or meta.exists():
            archived=workspace/'_Interrupted'/('outer'+str(outer)+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'))
            archived.mkdir(parents=True,exist_ok=False)
            for old in [part,meta]:
                if old.exists():old.rename(archived/old.name)
            print(mid,'archived partial fold',outer,'to',archived,flush=True)
        tr,inner_folds=parent_inner(data,inner,outer)
        va=data.loc[data.outer_fold.eq(outer)].copy()
        need(len(va)>0 and set(tr.group_key).isdisjoint(set(va.group_key)),'Outer PSU leakage')
        grid=plan['models'][mid]['grid'];scores=[]
        for ix,params in enumerate(grid):
            cand,backend_evidence=candidate_oof(mod,tr,mid,params,inner_folds,
                               workspace/f'outer{outer}_candidate{ix}',options)
            score=scoring(tr[LABEL],cand,tr.development_weight)
            scores.append({'grid_index':ix,'params':params,'weighted_inner_oof_brier':score,
                           'inner_backend_group_evidence':backend_evidence})
        choice=min(scores,key=lambda r:(r['weighted_inner_oof_brier'],r['grid_index']))
        t0=time.monotonic()
        fitted=model_fit(mod,mid,choice['params'],tr,workspace/f'outer{outer}_refit',options)
        probs=model_predict(fitted,mid,va,mod)
        fold=pd.DataFrame({'period':va.period.astype(str).to_numpy(),
            'participant_id':va.participant_id.astype(str).to_numpy(),
            'outer_fold':outer,'method_id':mid,'information_set':'I10',
            'p_oof':probs})
        writecsv_gz(part,fold)
        record={'method_id':mid,'outer_fold':outer,'train_n':len(tr),'validation_n':len(va),
            'best_candidate':choice,'all_candidates':scores,
            'oof_sha256':sha(part),'weighted_oof_brier':scoring(va[LABEL],probs,va.development_weight),
            'train_weight_policy':fitted['weight_policy'],
            'training_weight_applied':fitted['trained_weight_applied'],
            'backend_internal_weight_consumption_verified':fitted['backend_internal_weight_consumption_verified'],
            'internal_split':fitted['internal_split'],
            'internal_validation_evidence':fitted['internal_validation_evidence'],
            'weight_implementation_note':fitted['weight_implementation_note'],
            'seconds_refit':time.monotonic()-t0,
            'models_saved':'NO_STAGE15_FINAL_FIT; Stage17 final refit required'}
        writej(meta,record)
        folds.append(fold)
        print(mid,'outer',outer+1,'of 5 Brier',round(record['weighted_oof_brier'],8),flush=True)
    oof=pd.concat(folds,ignore_index=True)
    need(len(oof)==N and not oof.duplicated(['period','participant_id']).any(),
         'Incomplete candidate 8243 outer OOF')
    merged=data[['period','participant_id',LABEL,'development_weight','outer_fold']].merge(
        oof,on=['period','participant_id'],validate='one_to_one',indicator=True)
    need(len(merged)==N and merged['_merge'].eq('both').all() and
         merged['outer_fold_x'].eq(merged['outer_fold_y']).all(),
         'Candidate OOF participant/fold mismatch')
    b=scoring(merged[LABEL],merged.p_oof,merged.development_weight)
    file=run/f'OOF_{mid}.csv.gz'
    if file.exists():
        # Recovery after a worker interruption between completed OOF and status.
        # Never overwrite an already generated artifact; compare exact content.
        recovered=pd.read_csv(file,dtype={'period':str,'participant_id':str})
        need(len(recovered)==N and not recovered.duplicated(['period','participant_id']).any(),
             'Interrupted OOF has invalid row count or duplicate keys')
        original=oof.sort_values(['period','participant_id']).reset_index(drop=True)
        recovered=recovered.sort_values(['period','participant_id']).reset_index(drop=True)
        need(list(recovered.columns)==list(original.columns) and
             recovered[['period','participant_id','outer_fold','method_id','information_set']].equals(
             original[['period','participant_id','outer_fold','method_id','information_set']]) and
             np.allclose(recovered.p_oof.to_numpy(float),original.p_oof.to_numpy(float),
                         rtol=0,atol=1e-12),
             'Interrupted OOF differs from recovered fold predictions')
        print(mid,'RECOVERED_COMPLETE_OOF_CHECKED',flush=True)
    else:
        writecsv_gz(file,oof)
    foldmeta=[readj(workspace/f'Outer_{k}_Meta.json') for k in range(5)]
    actual_modes=set(r['train_weight_policy'] for r in foldmeta)
    internal=set(r['internal_split'] for r in foldmeta)
    eligible=internal.isdisjoint({'UNVERIFIED_PSU_GROUPING'}) and (
        'UNWEIGHTED_EXPLICIT' not in actual_modes or options['allow_unweighted']) and (
        mid not in BACKEND_GROUPED or all(
            meta['internal_validation_evidence'] is not None and
            meta['internal_validation_evidence']['overlap_psu_count']==0
            for meta in foldmeta))
    status={'method_id':mid,'official_method_name':names[mid],
        'status':'SUCCEEDED' if eligible else 'SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE',
        'selection_eligible':bool(eligible),
        'I10_oof_weighted_brier':b,'common_n':N,'five_outer_folds':5,
        'oof_sha256':sha(file),'training_weight_modes':sorted(actual_modes),
        'all_5_folds_weight_argument_submitted':all(q['training_weight_applied'] for q in foldmeta),
        'automl_backend_internal_weight_use_verified':False if mid in AUTO else None,
        'internal_tuning_policies':sorted(internal),
        'calibration':'SVM_PSU_GROUPED_PLATT' if mid in SVM else 'NONE_PREDICT_PROBA',
        'backend_internal_group_audit': 'GROUP_DISJOINT_RECORDED' if mid in BACKEND_GROUPED else 'NOT_APPLICABLE',
        'weight_interpretation':'API_FORWARDING_NOT_INTERNAL_VERIFICATION' if mid in AUTO else
                               'EXPLICIT_UNWEIGHTED_FIT' if mid in UNWEIGHTED else 'SAMPLE_WEIGHT_FIT_ARGUMENT',
        'algorithm_substitution':False,'KR2024_accessed':False,
        'method_walltime_seconds':round(time.monotonic()-method_started,3)}
    writej(run/f'Status_{mid}.json',status)
    print(mid,status['status'],'I10_OOF_BRIER',b,flush=True)


def writecsv_gz(path,frame):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    need(not p.exists(),'Refuse overwrite of existing OOF')
    frame.to_csv(p,index=False,compression='gzip')


def build_plan(root,allow_unweighted,allow_automl_exploratory,allow_pytabkit_wrapper):
    mod,names,inputs=upstream(root,need_data=False,do_full_audit=True)
    hyper=readj(root/BASE/S12/'KR_Hyperparameter_Protocol.json')
    grid=param_grids(hyper)
    previous_plan=readj(root/BASE/S14/'Stage14_Prospective_Model_Plan.json')
    need(previous_plan.get('information_set')=='I7' and
         previous_plan.get('signed_stage12_run')==S12 and
         all(previous_plan['models'][mid]['grid']==grid[mid] for mid in grid),
         'Stage15 must reuse the exact approved Stage14 hyperparameter grids')
    modes={}
    for mid in names:
        modes[mid]={
          'name':names[mid], 'grid':grid[mid], 'dependency_modules':modules_for(mid),
          'train_weight_policy':'UNWEIGHTED_EXPLICIT' if mid in UNWEIGHTED else 'WEIGHTED_FIT',
          'licence_and_impl':'REQUIRES_ACTUAL_RESEARCHER_PRETRAIN_REVIEW',
          'wrapper_used':'pytabkit' if mid in {'M22','M23','M24','M28'} else None,
          'internal_automl_grouping':'EXPLICIT_PSU_DISJOINT_VALIDATION_WITH_BACKEND_INTERNAL_CAVEAT' if mid in AUTO else 'NOT_APPLICABLE'
        }
    return {'protocol':PROTO,'stage':'Stage15','information_set':'I10',
       'signed_stage12_run':S12,'signed_stage11_run':S11,'signed_stage10_run':S10,
       'signed_stage14_run':S14,'stage14_frozen_signoff_required':True,
       'i10_added_fields':['I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day'],
       'sample':'KNHANES_2022_2023_I10_COMMON_N8243',
       'eligible_method_pool':'M01-M30 only if pretraining eligibility and full fivefold OOF pass',
       'primary_selection':'Stage16 selects S10 by eligible design-weighted OOF Brier, not Stage15',
       'same_5_outer_3_inner_psu_groups':True,
       'same_evaluation_and_development_weight_as_stage14':True,
       'model_grids_identical_to_signed_stage14':True,
       'frozen_stage14_approval_sha256':'68da71fc81941f3020d6162c7784654c8c0fb6ce08f3a2e7ceb72e0770c9c333',
       'scoring_weight':'SIGNED_STAGE10_KNHANES_DEVELOPMENT_DESIGN_WEIGHT_UNNORMALIZED',
       'training_weight':'DEVELOPMENT_WEIGHT_NORMALIZED_MEAN_ONE_WITHIN_FIT_FOLD',
       'automl_weight_caveat':'AutoML fit accepts weight arguments, actual internal estimator consumption is not independently established',
       'missing_and_scaling':'SIGNED_STAGE12_FOLDWISE_WITH_TRAINING_ONLY_STATS',
       'rcs_knots_note':'Reuse Stage13-approved RCS scale alignment unchanged; knots recomputed on each I10 training fold; frozen Stage12-14 unchanged.',
       'SVM_calibration':'3_GROUPED_PSU_FOLDS_WITHIN_CURRENT_TRAINING_FOLD; NO_SVC_INTERNAL_UNGROUPED_PROBABILITY_CV',
       'other_calibration':'NONE (predeclared), every prediction is bona fide probability',
       'parameters_provenance':'Reuses Stage14-approved exact M01-M30 grids unchanged; M04/M14/M25-M27 originate Stage12, others Stage13; no adaptation using Stage14 I7 scores',
       'method_amendment_record':'CARRY_FORWARD_SIGNED_STAGE13_STAGE14_PSU_GROUPED_BACKEND_AND_RCS_BASIS; I10_ADDS_THREE_FROZEN_FEATURES',
       'frozen_stage14_source_sha256':PARENT_STAGE14_SOURCE_SHA256,
       'inherited_stage13_synthetic_backend_smoke_zip_sha256':SYNTHETIC_BACKEND_SMOKE_ZIP_SHA256,
       'backend_validation_protocol':{
         'M22_M23_M24_M28':'PSU_GROUP_SHUFFLE_SPLIT_EXPLICIT_VAL_IDXS_UNWEIGHTED',
         'M29':'PSU_GROUP_DISJOINT_EXPLICIT_TUNING_DATA_NO_BAGGING_WEIGHT_API',
         'M30':'PSU_GROUP_DISJOINT_EXPLICIT_X_VAL_Y_VAL_HOLDOUT_WEIGHT_API',
         'PSU_overlap_allowed':0,
         'backend_internal_implementation_verified':'NO_ONLY_INTERFACE_AND_EXPLICIT_SPLIT',
         'validation_transform_fit':'INTERNAL_TRAINING_PSU_ONLY'},
       'no_2024_access':True,'no_I9_as_fourth_strategy':True,
       'status_when_dependency_fails':'FAILED_RECORDED_NOT_SUBSTITUTED',
       'legacy_prior_information_disclosure':
           'Stage13 I5 and Stage14 I7 results were available before Stage15 I10 training; the exact prospectively approved grids are carried forward unchanged without post-score adjustment. This is not a blinded Stage12 preregistration.',
       'official_stage16_tie_rule':'If weighted Brier ties within 1e-12, compare smaller absolute calibration-in-the-large, then model ID; Stage15 does not choose champion',
       'options':{'allow_unweighted':bool(allow_unweighted),
                  'allow_automl_exploratory':bool(allow_automl_exploratory),
                  'allow_pytabkit_wrapper':bool(allow_pytabkit_wrapper)},
       'models':modes}


def prepare(root,options):
    plan=build_plan(root,options.allow_unweighted,options.allow_automl_exploratory,
                    options.allow_pytabkit_wrapper)
    run=root/BASE/datetime.now(timezone.utc).strftime('Stage15_%Y%m%dT%H%M%S_%fZ')
    run.mkdir(parents=True,exist_ok=False)
    os.chmod(run,0o700)
    writej(run/'Stage15_Prospective_Model_Plan.json',plan)
    manifest={'stage':'Stage15','run_id':run.name,'stage12_signed_run':S12,'stage14_signed_run':S14,
       'code_sha256':sha(Path(__file__).resolve()),
       'stage12_approval_sha256':sha(root/'14_Quality_Control_and_Audit/Stage12/Approvals'/S12/'Stage12_Scientific_Freeze_APPROVED.json'),
       'stage14_approval_sha256':sha(root/'14_Quality_Control_and_Audit/Stage14/Approvals'/S14/'Stage14_Scientific_Freeze_APPROVED.json'),
       'plan_sha256':sha(run/'Stage15_Prospective_Model_Plan.json'),
       'created_utc':datetime.now(timezone.utc).isoformat(),
       'input_sha256':{rel(root,p):sha(p) for p in upstream(root,need_data=False,do_full_audit=False)[2]},
       'method_ids':[f'M{i:02d}' for i in range(1,31)]}
    writej(run/'Stage15_Execution_Contract.json',manifest)
    print('STAGE15_PROSPECTIVE_PLAN_PREPARED | NO REAL MODEL TRAINING')
    print('PSU-grouped backend tuning and RCS correction recorded; approval required before real fit')
    print('RUN_ID:',run.name)
    print('RUN_DIRECTORY:',run)
    return run


def verify_plan(root,run,contract=None,plan=None,approved=None):
    contract=contract or readj(run/'Stage15_Execution_Contract.json')
    plan=plan or readj(run/'Stage15_Prospective_Model_Plan.json')
    need(contract['run_id']==run.name and contract['code_sha256']==sha(Path(__file__).resolve()),
         'Stage15 code/run hash mismatch')
    need(contract['plan_sha256']==sha(run/'Stage15_Prospective_Model_Plan.json'),
         'Prospective model plan has changed')
    for path,digest in contract['input_sha256'].items():
        p=(root/path).resolve();need(p.is_relative_to(root) and p.is_file() and sha(p)==digest,
             'Input SHA changed: '+path)
    if approved is None:approved=readj(run/'Stage15_Prospective_Approval.json')
    need(approved.get('status')=='STAGE15_PROSPECTIVE_METHOD_PLAN_APPROVED_WITH_LIMITS' and
         approved.get('plan_sha256')==contract['plan_sha256'] and
         approved.get('code_sha256')==contract['code_sha256'] and
         approved.get('run_id')==run.name,
         'Missing/mismatched approval before fit')
    return contract


def approve(root,runid,approver,confirm):
    need(confirm and len(approver.strip())>=2,
         'Actual researcher approval required')
    run=selected(root,runid)
    contract=readj(run/'Stage15_Execution_Contract.json')
    plan=readj(run/'Stage15_Prospective_Model_Plan.json')
    need(contract['plan_sha256']==sha(run/'Stage15_Prospective_Model_Plan.json') and
         contract['code_sha256']==sha(Path(__file__).resolve()),'Code/plan changed')
    path=run/'Stage15_Prospective_Approval.json'
    need(not path.exists(),'Approval already exists; never overwrite')
    writej(path,{'status':'STAGE15_PROSPECTIVE_METHOD_PLAN_APPROVED_WITH_LIMITS',
       'run_id':run.name,'approver_declared':approver,
       'approved_utc':datetime.now(timezone.utc).isoformat(),
       'plan_sha256':contract['plan_sha256'],'code_sha256':contract['code_sha256'],
       'record_not_digital_signature':True,
       'accepted_limits':['I10 uses the identical frozen Stage14 candidate grids; their original provenance is Stage12 (M04/M14/M25-M27) and prospective Stage13 amendments (others)',
         'RCS basis scale alignment correction remains documented and needs scientific acceptance',
         'M22/23/24/28 use explicit group-disjoint val_idxs and unweighted fit; backend execution may still fail and must be logged',
         'Stage13 I5 and Stage14 I7 development scores were already observed before Stage15 approval; this is a sequential prospective I10 contract, not original Stage12 blind preregistration',
         'Absent dependencies, licenses or incompatible weight APIs never counted as success',
         'Unweighted training is explicitly labeled and scientific acceptance of weighted OOF comparison is needed',
         'M29/M30 have explicit PSU-disjoint tuning holdouts; third-party estimator internals are not fully independently verified',
         'No Korea2024 participant or outcome read']})
    print('STAGE15_PROSPECTIVE_METHOD_PLAN_APPROVED_WITH_LIMITS')
    print('RUN_ID:',run.name)


def worker(root,runid,mid):
    need(mid in {f'M{i:02d}' for i in range(1,31)},'Method ID invalid')
    run=selected(root,runid)
    train_one(root,run,mid)


def subprocess_worker(cmd,root,timeout,log):
    env=os.environ.copy();env.update(ENV)
    with open(log,'a',encoding='utf-8') as f:
        proc=subprocess.Popen(cmd,cwd=root,stdout=f,stderr=subprocess.STDOUT,
             env=env,start_new_session=(os.name=='posix'))
        try:
            return proc.wait(timeout=timeout),'RETURNED'
        except subprocess.TimeoutExpired:
            if os.name=='posix':os.killpg(proc.pid,signal.SIGKILL)
            else:proc.kill()
            proc.wait()
            return None,'TIMEOUT'


def run_all(root,runid,timeout):
    need(60<=timeout<=172800,'per-method timeout must be 60--172800 seconds')
    run=selected(root,runid)
    verify_plan(root,run)
    need(not (run/'Stage15_Manifest.json').exists(),'Run already sealed, use audit')
    for i in range(1,31):
        mid=f'M{i:02d}';status=run/f'Status_{mid}.json'
        if status.is_file():
            old=readj(status)
            if old['status'] in ('SUCCEEDED','SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE'):
                need(sha(run/f'OOF_{mid}.csv.gz')==old['oof_sha256'],'Cached success OOF changed')
                print(mid,'VERIFIED_CACHED',flush=True);continue
            print(mid,'previous recorded failure preserved, will not silently rerun',flush=True)
            continue
        log=run/f'Worker_{mid}.log'
        cmd=[sys.executable,str(Path(__file__).resolve()),'worker','--project-root',str(root),
             '--run-id',runid,'--method-id',mid]
        print(mid,'START',flush=True)
        started=time.monotonic();rc,typ=subprocess_worker(cmd,root,timeout,log)
        if rc==0 and status.is_file():
            print(mid,readj(status)['status'],flush=True)
            continue
        # Distinguish an actual worker failure from algorithm failure; no fake scores.
        msg='TIMEOUT' if typ=='TIMEOUT' else 'WORKER_FAILED'
        tail=''
        try:tail=''.join(log.read_text(encoding='utf-8').splitlines(True)[-12:])[-1800:]
        except Exception:pass
        if typ != 'TIMEOUT':
            for reason in ('DEPENDENCY_MISSING','UNWEIGHTED_NOT_APPROVED',
                           'AUTOML_INTERNAL_SPLIT_NOT_APPROVED',
                           'PYTABKIT_WRAPPER_NOT_REVIEWED'):
                if reason in tail:msg=reason;break
        names=pd.read_csv(root/BASE/S12/'KR_Model_Registry.csv',dtype={'method_id':str})
        name=names.loc[names.method_id.eq(mid),'official_method_name'].iloc[0]
        writej(status,{'method_id':mid,'official_method_name':name,'status':msg,
            'selection_eligible':False,'I10_oof_weighted_brier':None,'reason':tail,
            'worker_return_code':rc,'duration_sec':round(time.monotonic()-started,2),
            'KR2024_accessed':False})
        print(mid,msg,'inspect',log,flush=True)
    seal(root,run)


def seal(root,run):
    verify_plan(root,run)
    all_status=[readj(run/f'Status_M{i:02d}.json') for i in range(1,31)]
    need(len(all_status)==30,'30 task status records required')
    fields=['method_id','official_method_name','status','selection_eligible',
            'I10_oof_weighted_brier','reason','worker_return_code','duration_sec','KR2024_accessed']
    writecsv(run/'KR_I10_Thirty_Model_Status.csv',
             [{k:r.get(k) for k in fields} for r in all_status],fields)
    eligible=[r for r in all_status if r['selection_eligible']]
    completed=[r for r in all_status if r['status'] in
               ('SUCCEEDED','SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE')]
    if eligible:
        writecsv(run/'KR_I10_Eligible_Development_OOF_Scores_FOR_STAGE16_ONLY.csv',
            [{'method_id':r['method_id'],
              'I10_oof_weighted_brier':r['I10_oof_weighted_brier'],
              'score_not_a_champion_decision':True}
             for r in sorted(eligible,key=lambda x:x['method_id'])])
    gate={'stage':'Stage15','protocol_date':PROTO,'run_id':run.name,
         'registered_methods':30,'accounted_method_tasks':30,
         'real_oof_complete_methods':len(completed),
         'eligible_i10_development_oof_methods':len(eligible),
         'unsuccessful_methods':30-len(completed),
         'statuses':dict(Counter(r['status'] for r in all_status)),
         'KR2024_participant_or_outcome_access':False,
         'I10_champion_selected':False,'S10_selection_stage':'Stage16',
         'scientific_state':'I10_EXECUTION_AUDIT_PENDING_RESEARCHER_REVIEW',
         'restrictions':['M29/M30 use explicit group-disjoint validation; backend estimator internals not fully audited',
           'Some third-party algorithms have unverified estimator-internal weight consumption; API forwarding and status logged',
           'Unweighted fits are not weighted training',
           'Each failed/missing method retained and no surrogate substitution']}
    writej(run/'Stage15_Scientific_Gate.json',gate)
    # Keep logs/work files hashed for independent provenance audit.
    all_outputs={rel(root,p):sha(p) for p in sorted(run.rglob('*'))
                 if p.is_file() and p.name!='Stage15_Manifest.json'}
    contract=readj(run/'Stage15_Execution_Contract.json')
    writej(run/'Stage15_Manifest.json',{'stage':'Stage15','protocol_date':PROTO,
       'run_id':run.name,'stage12_signed_run':S12,'stage14_signed_run':S14,
       'code_sha256':sha(Path(__file__).resolve()),
       'execution_contract_sha256':sha(run/'Stage15_Execution_Contract.json'),
       'plan_sha256':contract['plan_sha256'],
       'inputs':contract['input_sha256'],'outputs':all_outputs,
       'created_utc':datetime.now(timezone.utc).isoformat(),
       'python':sys.version,'numpy':np.__version__,'pandas':pd.__version__,
       'platform':platform.platform(),
       'KR2024_participant_or_outcome_access':False})
    print('STAGE15_RUN_COMPLETE | 30/30 TASKS ACCOUNTED | SUCCESS:',len(completed),
          '| ELIGIBLE:',len(eligible),'| FAILED:',30-len(completed),flush=True)
    print('RUN_DIRECTORY:',run,flush=True)


def audit(root,runid):
    run=selected(root,runid)
    manifest=readj(run/'Stage15_Manifest.json')
    gate=readj(run/'Stage15_Scientific_Gate.json')
    verify_plan(root,run)
    need(manifest['run_id']==gate['run_id']==runid and
         manifest['code_sha256']==sha(Path(__file__).resolve()) and
         manifest['execution_contract_sha256']==sha(run/'Stage15_Execution_Contract.json'),
         'Stage15 lineage mismatch')
    for grp in ['inputs','outputs']:
        for path,digest in manifest[grp].items():
            p=(root/path).resolve()
            need(p.is_relative_to(root) and p.is_file() and sha(p)==digest,
                 'Stage15 '+grp+' SHA mismatch: '+path)
    actual={rel(root,p) for p in run.rglob('*') if p.is_file() and p.name!='Stage15_Manifest.json'}
    need(actual==set(manifest['outputs']),'Omitted/extra file after sealing')
    mod,data,inner,names,inputs=upstream(root,do_full_audit=True)
    statuses=[readj(run/f'Status_M{i:02d}.json') for i in range(1,31)]
    successes=0;eligible=0
    expected_keys=set(zip(data.period.astype(str),data.participant_id.astype(str)))
    for i,rec in enumerate(statuses,1):
        mid=f'M{i:02d}'
        need(rec['method_id']==mid and rec['official_method_name']==names[mid],
             'Status record identity mismatch '+mid)
        if rec['status'] not in ('SUCCEEDED','SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE'):
            need(rec.get('I10_oof_weighted_brier') is None and rec.get('selection_eligible') is False,
                 'Failed method fabricated metrics '+mid)
            continue
        successes+=1;eligible+=int(rec['selection_eligible'])
        p=run/f'OOF_{mid}.csv.gz'
        need(p.is_file() and sha(p)==rec['oof_sha256'],'Missing/changed OOF '+mid)
        df=pd.read_csv(p,dtype={'period':str,'participant_id':str})
        need(len(df)==N and not df.duplicated(['period','participant_id']).any() and
             set(zip(df.period.astype(str),df.participant_id.astype(str)))==expected_keys and
             df.method_id.eq(mid).all() and df.information_set.eq('I10').all(),
             'Incomplete outer OOF '+mid)
        merged=data[['period','participant_id',LABEL,'development_weight','outer_fold']].merge(
            df,on=['period','participant_id'],validate='one_to_one',indicator=True)
        need(len(merged)==N and merged['_merge'].eq('both').all() and
             merged['outer_fold_x'].eq(merged['outer_fold_y']).all(),
             'Outer fold changed '+mid)
        value=scoring(merged[LABEL],merged.p_oof,merged.development_weight)
        need(abs(value-rec['I10_oof_weighted_brier'])<1e-12,'Recalculated Brier mismatch '+mid)
        for k in range(5):
            fold=run/'Method_Work'/mid/f'Outer_{k}_Predictions.csv.gz'
            meta=readj(run/'Method_Work'/mid/f'Outer_{k}_Meta.json')
            need(sha(fold)==meta['oof_sha256'],'Inner/outer fold artifact changed '+mid)
            need(meta['train_n']+meta['validation_n']==N and
                 (meta['train_weight_policy'] in ('WEIGHTED_FIT',
                 'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED'))==meta['training_weight_applied'],
                 'Weight policy evidence not consistent '+mid)
            evidence=meta.get('internal_validation_evidence')
            if mid in BACKEND_GROUPED:
                need(isinstance(evidence,dict) and
                     evidence.get('policy')=='EXPLICIT_PSU_GROUP_DISJOINT_HOLDOUT' and
                     evidence.get('overlap_psu_count')==0 and
                     evidence.get('train_psu_n',0)>0 and
                     evidence.get('validation_psu_n',0)>0 and
                     evidence.get('train_n',0)+evidence.get('validation_n',0)==meta['train_n'],
                     'Internal backend PSU split not recorded '+mid)
                expected={'M22':'GROUPED_PSU_EXPLICIT_VAL_IDXS',
                          'M23':'GROUPED_PSU_EXPLICIT_VAL_IDXS',
                          'M24':'GROUPED_PSU_EXPLICIT_VAL_IDXS',
                          'M28':'GROUPED_PSU_EXPLICIT_VAL_IDXS',
                          'M29':'GROUPED_PSU_EXPLICIT_TUNING_DATA',
                          'M30':'GROUPED_PSU_EXPLICIT_HOLDOUT'}[mid]
                need(meta.get('internal_split')==expected,
                     'Backend-specific grouped validation not used '+mid)
                expected_refit_data=data.loc[data.outer_fold.ne(k)].copy()
                _,_,recomputed=prospective_backend_psu_holdout(expected_refit_data)
                need(evidence==recomputed,
                     'Recomputed backend PSU split provenance mismatch '+mid)
                # Independent recomputation of all inner training backend holdouts.
                outer_train,inner_fold_labels=parent_inner(data,inner,k)
                for candidate in meta['all_candidates']:
                    proofs=candidate.get('inner_backend_group_evidence')
                    need(isinstance(proofs,list) and len(proofs)==3,
                         'Missing inner backend provenance '+mid)
                    for inner_k,proof in enumerate(proofs):
                        sub=outer_train.iloc[np.flatnonzero(inner_fold_labels!=inner_k)]
                        _,_,expect=prospective_backend_psu_holdout(sub)
                        need(proof.get('inner_validation_fold')==inner_k and
                             proof.get('backend_group_evidence')==expect,
                             'Inner backend group hash/PSU mismatch '+mid)
            else:
                need(evidence is None,'Unexpected backend internal PSU split '+mid)
    need(successes==gate['real_oof_complete_methods'] and
         eligible==gate['eligible_i10_development_oof_methods'] and
         gate['accounted_method_tasks']==30 and
         gate['KR2024_participant_or_outcome_access'] is False,
         'Science gate counts or holdout contract inconsistent')
    print('STAGE15_INDEPENDENT_AUDIT_PASS:',runid)
    print('REAL_5FOLD_COMPLETE:',successes,'| ELIGIBLE_FOR_STAGE16:',eligible,'| FAILED:',30-successes)
    return run,manifest,gate


def freeze(root,runid,approver,accept):
    need(accept and len(approver.strip())>=2,'Actual scientific reviewer approval required')
    run,manifest,gate=audit(root,runid)
    need(gate['eligible_i10_development_oof_methods'] > 0,
         'No eligible successfully evaluated I10 candidate; do not freeze')
    dest=root/QC/runid/'Stage15_Scientific_Freeze_APPROVED.json'
    need(not dest.exists(),'Stage15 already approved; never overwrite')
    writej(dest,{'stage':'Stage15','run_id':runid,
        'status':'STAGE15_I10_30_METHOD_TASKS_AUDITED_WITH_LIMITATIONS_PASS',
        'approver_declared':approver,'approved_utc':datetime.now(timezone.utc).isoformat(),
        'manifest_sha256':sha(run/'Stage15_Manifest.json'),
        'code_sha256':sha(Path(__file__).resolve()),
        'eligible_method_count':gate['eligible_i10_development_oof_methods'],
        'real_oof_complete_count':gate['real_oof_complete_methods'],
        'accepted_limitations':gate['restrictions'],
        'digital_signature_verified':False})
    print('STAGE15_I10_30_METHOD_TASKS_AUDITED_WITH_LIMITATIONS_PASS')
    print('APPROVAL_RECORD:',dest)


def selftest():
    # Pure numerical checks; NEVER uses frozen human subjects.
    from sklearn.linear_model import LogisticRegression
    from sklearn.naive_bayes import GaussianNB
    import types
    class TempTransform:
        def __init__(self,cols,mode):self.cols=cols
        def fit(self,x):return self
        def transform(self,x):return pd.DataFrame({c:pd.to_numeric(x[c]) for c in self.cols},index=x.index)
    cols=['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm',
          'I5_current_smoker','I7_education_3level','I7_hypertension_history',
          'I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
    m=types.SimpleNamespace(FEATURES=cols,SETS={'I10':cols},
          BINARY={'I5_female','I5_current_smoker','I7_hypertension_history'},
          EDU='I7_education_3level',FoldwiseTransform=TempTransform)
    rng=np.random.default_rng(SEED)
    x=rng.normal(size=(36,10))
    x[:,1]=(x[:,1]>0).astype(float)
    x[:,4]=(x[:,4]>0).astype(float)
    x[:,5]=rng.integers(1,4,36)
    x[:,6]=(x[:,6]>0).astype(float)
    x[:,7]=125+10*x[:,7]
    x[:,8]=80+8*x[:,8]
    x[:,9]=np.clip(240+90*x[:,9],0,1200)
    need(len(m.SETS['I10'])==10 and m.SETS['I10'][7:]==
         ['I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day'],
         'I10 source feature contract invalid')
    y=(x[:,0]+.4*x[:,2]>0).astype(int)
    w=np.random.default_rng(SEED+1).uniform(.4,1.9,size=36)
    need(scoring(y,np.clip(.5+.1*x[:,0],0,1),w)>0,'Brier selftest failed')
    data=pd.DataFrame(x,columns=m.SETS['I10']);data[LABEL]=y
    data['development_weight']=w;data['group_key']=['group_'+str(i//3) for i in range(36)]
    data['period']='2022';data['participant_id']=list(map(str,range(36)))
    est=model_fit(m,'M25',{'C':.1},data,Path('/tmp/stage15_selftest_not_written'),
                  {'allow_unweighted':False,'allow_automl_exploratory':False,'allow_pytabkit_wrapper':False})
    pp=model_predict(est,'M25',data,m)
    need(len(pp)==36 and np.isfinite(pp).all() and est['trained_weight_applied'],
         'M25 actual synthetic weighted fit not verified')
    g=model_fit(m,'M26',{'var_smoothing':1e-9},data,Path('/tmp/stage15_selftest_not_written'),
                  {'allow_unweighted':False,'allow_automl_exploratory':False,'allow_pytabkit_wrapper':False})
    need(np.isfinite(model_predict(g,'M26',data,m)).all(),'M26 numeric selftest failed')
    # Stage12 custom QDA is imported only when the installed signed code is present.
    code=Path.cwd()/ROOT_SCRIPTS/S12_NAME
    if code.is_file():
        signed=lib_from_path(code)
        need(signed.SETS['I10']==m.SETS['I10'], 'Signed Stage12 I10 identity mismatch')
        z=signed.FoldwiseTransform(signed.SETS['I10'],'linear').fit(data[signed.SETS['I10']]).transform(data[signed.SETS['I10']])
        need(all(('I7_education_3level_level'+str(j)) in z for j in (1,2,3)) and
             np.isfinite(z.to_numpy(dtype=float)).all(),
             'Stage12 I10 training-only education encoding synthetic test failed')
        need(all(('I10_'+name in z) for name in ['sbp_mmHg','dbp_mmHg','sedentary_min_day']) and
             np.isfinite(z.to_numpy(dtype=float)).all(),
             'Stage12 I10 BP/sedentary encoding synthetic test failed')
        spline=ProspectiveRCS(signed,signed.SETS['I10']).fit(data)
        rcs=spline.transform(data)
        need(all(('I7_education_3level_level'+str(j)) in rcs for j in (1,2,3)) and
             np.isfinite(rcs.to_numpy(dtype=float)).all(),
             'Stage15 I10 RCS transform synthetic test failed')
        print('STAGE15_I10_FOLDWISE_TEN_INPUT_RCS_TEST_PASS')
        q=signed.WeightedShrinkageQDA(shrinkage=.25,ridge=.001)
        q.fit(data[m.SETS['I10']].to_numpy(float),y,sample_weight=w)
        prob=q.predict_proba(data[m.SETS['I10']].to_numpy(float))
        need(np.isfinite(prob).all() and prob.shape==(36,2),
             'M27 signed weighted QDA synthetic numeric test failed')
        print('STAGE15_M27_SIGNED_IMPLEMENTATION_SYNTHETIC_PASS')
    print('STAGE15_SYNTHETIC_SELFTEST_PASS | M25 weighted L1 | M26 weighted GNB')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['selftest','preflight','prepare','approve','run','resume','worker','audit','freeze'])
    ap.add_argument('--project-root',default='.')
    ap.add_argument('--run-id')
    ap.add_argument('--method-id')
    ap.add_argument('--approver',default='')
    ap.add_argument('--accept-with-limits',action='store_true')
    ap.add_argument('--allow-unweighted',action='store_true')
    ap.add_argument('--allow-automl-exploratory',action='store_true')
    ap.add_argument('--allow-pytabkit-wrapper',action='store_true')
    ap.add_argument('--per-method-timeout',type=int,default=14400)
    a=ap.parse_args()
    if a.action=='selftest':return selftest()
    root=Path(a.project_root).expanduser().resolve()
    need((root/ROOT_SCRIPTS).is_dir(),'Call from research root')
    if a.action=='preflight':return preflight(root)
    if a.action=='prepare':return prepare(root,a)
    need(a.run_id,'Exact --run-id required')
    if a.action=='approve':return approve(root,a.run_id,a.approver,a.accept_with_limits)
    if a.action in ('run','resume'):return run_all(root,a.run_id,a.per_method_timeout)
    if a.action=='worker':return worker(root,a.run_id,a.method_id)
    if a.action=='audit':return audit(root,a.run_id)
    return freeze(root,a.run_id,a.approver,a.accept_with_limits)


if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('STAGE15_FAILED | '+type(exc).__name__+': '+str(exc),file=sys.stderr,flush=True)
        traceback.print_exc(limit=8)
        sys.exit(2)
