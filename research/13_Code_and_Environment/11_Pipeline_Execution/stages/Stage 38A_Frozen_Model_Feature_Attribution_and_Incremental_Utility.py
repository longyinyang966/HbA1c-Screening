#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage38A | Frozen model attribution and incremental-utility evidence (post-hoc C layer).

One-file research implementation; NEVER trains, tunes, recalibrates, re-selects, or
modifies the frozen Stage01-38 results. Validates signed source lineage, replays six
frozen final-probability pipelines, computes stratified joint-group permutation
stress sensitivity, and (after approval) permutation-SHAP on complete predictors.
Stage34 same-algorithm I7/I9/I10 comparisons are cited, not re-trained.

Modes: selftest / preflight / prepare / approve / run / audit / freeze / verify-approved.

2026-11-21 Stage38A in-stage replacement: all target F4 participants (KR4369 / US4572)
are explained using an identical country-level development reference and chunked
PermutationSHAP. Older 24-person SHAP result must be superseded via the separate
source-verified promotion tool after the new Stage38A freeze passes.
Only local, signed input and patient-level data are accessed; only AGGREGATES are
released. Approval is a recorded researcher's declaration, not a digital signature.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
import math
import random
from pathlib import Path
import re
import sys
import tempfile
import traceback
import unittest

import numpy as np
import pandas as pd

STAGE='Stage38A'
NAME='Stage 38A_Frozen_Model_Feature_Attribution_and_Incremental_Utility.py'
CODE=Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
RESULT=Path('07_Statistical_Results/Stage38A')
QC=Path('14_Quality_Control_and_Audit/Stage38A')
STAGE10='Stage10_20261116T083038_296643Z'
STAGE34='Stage34_20261120T045956_241879Z'
STAGE38='Stage38_20261120T102330_872824Z'
GRADE='C_SUPPORT_ONLY_WITH_CAVEATS'
RUN_RE=re.compile(r'^Stage38A_\d{8}T\d{6}_\d{6}Z$')
SEED=20261120
PERMUTATIONS=8
TOP_CAPACITY=.20
SHAP_BACKGROUND_N=100
SHAP_EVAL_N="ALL_F4"
SHAP_MAX_EVALS=63
SHAP_CHUNK_N=32
REPLAY_TOL=1e-8
RECOMPUTE_TOL=1e-7
Y='Y_HbA1c_ge_5p7_candidate'
KEYS=['period','participant_id']
FEATURES=['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker',
          'I7_education_3level','I7_hypertension_history','I10_sbp_mmHg',
          'I10_dbp_mmHg','I10_sedentary_min_day']
INFO={'S5':FEATURES[:5],'S7':FEATURES[:7],'S10':FEATURES[:10]}
GROUPS={
 'age':['I5_age_years'], 'sex':['I5_female'],
 'adiposity_BMI_waist':['I5_bmi_kg_m2','I5_waist_cm'],
 'smoking':['I5_current_smoker'],
 'education':['I7_education_3level'],
 'hypertension_history':['I7_hypertension_history'],
 'measured_BP_SBP_DBP':['I10_sbp_mmHg','I10_dbp_mmHg'],
 'sedentary':['I10_sedentary_min_day']}
TARGETS=(('KR2024','KR',4369),('US2021_2023','US',4572))
LIMITS=[
 'This is a post-Stage38 post-hoc exploratory C-layer analysis, NOT the original prospective A/B contract.',
 'SHAP describes final frozen model probabilities with an independent development-background masker; not causation or independent information gain.',
 'Marginal grouped within-stratum permutations break feature-outcome dependence and possibly other cross-group correlations. Importance is a perturbation stress test, NOT removal-and-refit or causal contribution.',
 'Joint BMI+waist and SBP+DBP permutations preserve correlations within the group, not with variables outside that group.',
 'The permutation variation across seeds is Monte Carlo variation, not design-based confidence intervals, inferential P values, or cross-national clinical measurement equivalence.',
 'SHAP uses every respondent in each frozen F4 evaluation frame (Korea 4369, US 4572); design-weighted full-F4 descriptive attribution is not a design-based confidence interval and does not generalize automatically to missing-data candidates.',
 'The same within-country Stage10 development-background sample and target F4 rows are used for S5/S7/S10 to improve fairness of strategy comparison.',
 'Shapley attribution uses a finite, seeded permutation-approximation budget; full F4 coverage does not establish numerical approximation convergence.',
 'Permutation SHAP internal feature-order randomness is seeded separately per frozen strategy; re-runs must reproduce global summaries before freezing.',
 'Stage34 I7/I9/I10 same-algorithm results are inherited signed evidence, not computed by this feature-attribution script and I9 is not a newly selected champion.',
 'No predictor is fitted/updated on target outcomes, and target outcomes are read only after researcher approval.',
 'KR Stage17 AutoGluon has mixed/unverified internal training-weight handling; KR M24 is explicitly unweighted in development.',
 'Current HbA1c >=5.7% is concurrent; not incident diabetes, diagnosis, or demonstrated clinical program impact.',
 'No real all-clinical fallback coverage, three-level HbA1c phenotype, formal guideline policy implementation or unqualified deployment inference.',
 'Only aggregate results may be exported. Full model directories, development data, patient-level predictions, survey PSU/strata and individual SHAP values stay locally restricted.',
]

class Gate(RuntimeError):pass

def need(cond, reason):
 if not bool(cond): raise Gate('[STAGE38A_BLOCK] '+str(reason))

def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(4<<20),b''):h.update(b)
 return h.hexdigest()

def utc():return datetime.now(timezone.utc).isoformat()
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def jb(obj):return (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode('utf-8')
def jload(path):
 p=Path(path);need(p.is_file(),'Missing JSON '+str(p))
 obj=json.loads(p.read_text(encoding='utf-8-sig'))
 need(isinstance(obj,dict),'Invalid JSON object '+str(p))
 return obj

def write_once(path, payload):
 p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(payload)

def in_root(root,relative_path):
 p=Path(relative_path)
 need(not p.is_absolute() and '..' not in p.parts,'Absolute/unsafe relative input')
 q=(root/p).resolve()
 need(q.is_relative_to(root.resolve()) and q.is_file() and not (root/p).is_symlink(), 'Missing/unsafe input '+str(relative_path))
 return q

def rel(root,p):
 x=Path(p).resolve();need(x.is_relative_to(root.resolve()),'Outside project root')
 return x.relative_to(root.resolve()).as_posix()

def own_root():
 src=Path(__file__).resolve()
 for root in src.parents:
  if (root/CODE/NAME).resolve()==src and (root/'07_Statistical_Results').is_dir():return root
 raise Gate('[STAGE38A_BLOCK] Install official single script in project stages folder')

def stagepaths(root,rid):
 need(isinstance(rid,str) and bool(RUN_RE.fullmatch(rid)),'Invalid Stage38A run ID')
 return {'out':root/RESULT/rid,
 'plan':root/QC/'Contracts'/rid/'Stage38A_Exploratory_Analysis_Contract.json',
 'approval':root/QC/'Approvals'/rid/'Stage38A_Investigator_Approval.json',
 'audit':root/QC/'Independent_Audits'/rid/'Stage38A_Independent_Recompute_Audit.json',
 'freeze':root/QC/'Scientific_Freeze'/rid/'Stage38A_Scientific_Freeze_APPROVED.json'}

def import_source(path,alias):
 spec=importlib.util.spec_from_file_location(alias,str(path));need(spec and spec.loader,'Cannot load original source '+str(path))
 mod=importlib.util.module_from_spec(spec);sys.modules[alias]=mod;spec.loader.exec_module(mod)
 return mod

def source_modules(root):
 a=root/CODE/'Stage 30_US_to_KR_Direct_Transfer_M0.py'
 b=root/CODE/'Stage 31_KR_to_US_Direct_Transfer_M0.py'
 need(a.is_file() and b.is_file(),'Stage30/31 prediction-replay source files missing')
 m30=import_source(a,'s38a_stage30_exact')
 m31=import_source(b,'s38a_stage31_exact')
 return m30,m31

def verify_one_freeze(root,stage,rid,manifest_name,audit_name,freeze_name,output_key):
 base=root/'07_Statistical_Results'/stage/rid
 qc=root/'14_Quality_Control_and_Audit'/stage
 man=base/manifest_name;au=qc/'Independent_Audits'/rid/audit_name;fr=qc/'Scientific_Freeze'/rid/freeze_name
 m=jload(man);a=jload(au);f=jload(fr)
 need(m.get('run_id')==rid and a.get('run_id')==rid and f.get('run_id')==rid,'Frozen run identity mismatch '+stage)
 need(f.get('decision')=='yes' and f.get('manifest_sha256')==sha(man) and f.get('audit_sha256')==sha(au),stage+' freeze chain invalid')
 need(a.get('manifest_sha256')==sha(man) and 'PASS' in str(a.get('status','')),stage+' independent audit invalid')
 outputs=m.get(output_key)
 need(isinstance(outputs,dict) and len(outputs)>3,stage+' signed output mapping missing')
 for r,h in outputs.items():need(sha(in_root(root,r))==h,stage+' signed output hash mismatch: '+r)
 return {'manifest_path':man,'manifest':m,'manifest_sha256':sha(man),'audit_sha256':sha(au),'freeze_sha256':sha(fr),'outputs':outputs}

def source_file(root,src,name):
 paths=[in_root(root,r) for r in src['outputs'] if Path(r).name==name]
 need(len(paths)==1,'Missing or ambiguous signed output '+name)
 return paths[0]

def signed_background(root):
 mpath=root/'04_Analysis_Ready_Data'/STAGE10/'Stage10_Manifest.json'
 m=jload(mpath);need(m.get('run_id')==STAGE10 and m.get('holdout_outcome_read') is False,'Stage10 original development-only gate failed')
 names={'KR':'KNHANES_DEVELOPMENT_I10_COMMON.parquet',
        'US':'NHANES_DEVELOPMENT_I10_COMMON.parquet'}
 out={}
 for k,n in names.items():
  paths=[r for r in m.get('outputs',{}) if Path(r).name==n]
  need(len(paths)==1,'No unique signed development background '+n)
  p=in_root(root,paths[0]);need(sha(p)==m['outputs'][paths[0]],'Development source hash changed '+n)
  import pyarrow.parquet as pq
  need(set(FEATURES).issubset(set(pq.ParquetFile(p).schema_arrow.names)),'Development background feature schema incomplete '+n)
  out[k]=p
 return mpath,out

def source_snapshot(root,verbose=True):
 src=root/CODE/NAME
 need(src.is_file() and src.resolve()==Path(__file__).resolve(),'Active Stage38A source/filename mismatch')
 m30,m31=source_modules(root)
 e30=m30.base_evidence(root)
 e31=m31.evidence(root)
 s34=verify_one_freeze(root,'Stage34',STAGE34,'Stage34_Manifest.json','Stage34_Independent_Audit.json','Stage34_Scientific_Freeze_APPROVED.json','outputs_sha256')
 s38=verify_one_freeze(root,'Stage38',STAGE38,'Stage38_Manifest.json','Stage38_Independent_R_Rerun_Audit.json','Stage38_Scientific_Freeze_APPROVED.json','outputs_sha256')
 need(s38['manifest'].get('A_layer_exact_independent_replication')=='PASS' and s38['manifest'].get('reconciliation_status')=='PASS','Stage38 A primary or reconciliation not passed')
 need(s34['manifest'].get('medical_grade')==GRADE and s34['manifest'].get('same_algorithm_M24_M29_I7_I9_I10') is True,'Stage34 I9 same-algorithm support invalid')
 sm,jbg=signed_background(root)
 paths={'stage17_manifest':e31['stage17']['manifest'], 'stage24_manifest':e30['stage24']['manifest'],
        'stage25_manifest':e30['stage25']['manifest'],'stage28_manifest':e31['stage28']['manifest'],
        'stage34_manifest':s34['manifest_path'],'stage38_manifest':s38['manifest_path'],
        'stage10_manifest':sm,'stage30_source':root/CODE/'Stage 30_US_to_KR_Direct_Transfer_M0.py',
        'stage31_source':root/CODE/'Stage 31_KR_to_US_Direct_Transfer_M0.py',
        'kr_background':jbg['KR'],'us_background':jbg['US'],
        'kr_frozen_predictions':e30['stage25']['predictions'],
        'us_frozen_predictions':e31['stage28']['predictions']}
 snap={k:{'path':rel(root,p),'sha256':sha(p)} for k,p in paths.items()}
 stage34_compare=source_file(root,s34,'Same_Algorithm_I7_I9_I10_Performance.csv')
 stage38_compare=source_file(root,s38,'Independent_Replication.csv')
 snap['stage34_same_algorithm']={'path':rel(root,stage34_compare),'sha256':sha(stage34_compare)}
 snap['stage38_independent_replication']={'path':rel(root,stage38_compare),'sha256':sha(stage38_compare)}
 # Signed champion bundles are verified byte-by-byte in e30/e31 (Stage17 and Stage24).
 if verbose:
  print('[STAGE38A_PREFLIGHT_PASS] 82 signed six-champion assets via Stage30/31, Stage34/38 audits, Stage10 development backgrounds verified',flush=True)
  print('[STAGE38A_FROZEN_REPLAY_INPUTS] KR2024 n=4369; US2021_2023 n=4572; no outputs or Y read',flush=True)
  print('[STAGE38A_GRADE] '+GRADE+'; POST_HOC_NOT_ORIGINALLY_PREREGISTERED',flush=True)
  print('[STAGE38A_NO_RESPONDENT_OUTCOME_VALUES_READ] Models and Parquet schema/hashes only',flush=True)
 return {'sources':snap,'m30':m30,'m31':m31,'e30':e30,'e31':e31,'background':jbg,
         'stage34':s34,'stage38':s38}

def policy():
 return {'stage':STAGE,'grade':GRADE,'not_original_preregistration':True,
         'targets':['KR2024','US2021_2023'],'champions':['S5','S7','S10'],
         'same_person_F4':True,'method':'WHOLE_FROZEN_MODEL_GROUP_PERMUTATION_AND_PROBABILITY_SHAP',
         'group_map':GROUPS,'seed':SEED,'permutation_repeats':PERMUTATIONS,
         'permutation_within':'SURVEY_STRATUM_JOINT_ROW_PERMUTATION',
         'weighted_metrics':['brier','top20_capture'],'topk_capacity':TOP_CAPACITY,
         'ties':'SYMMETRIC_FRACTIONAL_WEIGHTED_EXACT_CAPACITY',
         'shap_background':'SIGNED_STAGE10_DEVELOPMENT_I10_COMMON_FEATURES_ONLY',
         'shap_background_sample_n':SHAP_BACKGROUND_N,'shap_target_sample_n':SHAP_EVAL_N,
         'shap_target_sample':'ALL_F4_COMPLETE_CASES_SAME_ROWS_WITHIN_COUNTRY',
         'shap_chunk_n':SHAP_CHUNK_N,
         'shap_background_sampling':'ONE_SHARED_PER_COUNTRY_STAGE10_DEVELOPMENT_RANDOM_SUBSET_SAME_ACROSS_STRATEGIES',
         'shap_output':'FULL_FINAL_PREDICTED_PROBABILITY',
         'shap_algorithm':'PERMUTATION_INDEPENDENT_DEVELOPMENT_MASKER',
         'shap_max_evals':SHAP_MAX_EVALS,
         'shap_internal_randomness':'PER_STRATEGY_EXPLICIT_SEED_ISOLATED_NUMPY_AND_PYTHON_RANDOM_STATE',
         'shap_additivity_tolerance':1e-5,
         'stage34_I9':'ONLY_IMPORT_SIGNED_SAME_ALGORITHM_METRICS_I9_MODEL_RELOAD_NOT_CLAIMED',
         'design_CI_for_new_importance':'NOT_ESTIMATED_MC_SENSITIVITY_ONLY',
         'original_Stage25_38_untouched':True,'no_training_no_selection':True,
         'patient_level_output':'FORBIDDEN', 'limits':LIMITS}

def plan_file(root,rid):return stagepaths(root,rid)['plan']

def ready_plan(root,rid):
 p=stagepaths(root,rid);c=jload(p['plan'])
 need(c.get('run_id')==rid and c.get('stage')==STAGE,'Contract run mismatch')
 need(c.get('code_sha256')==sha(__file__) and c.get('policy')==policy(),'Prepared program/statistical policy drift')
 # Reverify EVERY source in the signed snapshot rather than accepting stale paths.
 for key,v in c['source_snapshot'].items():
  need(sha(in_root(root,v['path']))==v['sha256'],'Prepared input drift '+key)
 return p,c

def prepare(root):
 e=source_snapshot(root)
 rid=STAGE+'_'+stamp();p=stagepaths(root,rid)
 c={'stage':STAGE,'run_id':rid,'created_utc':utc(),
    'code_sha256':sha(__file__),'source_snapshot':e['sources'],'policy':policy(),
    'decision':'PENDING','status':'PREPARED_NOT_APPROVED'}
 write_once(p['plan'],jb(c))
 print('[STAGE38A_PREPARED_NOT_APPROVED]',rid)
 print('[STAGE38A_PLAN]',rel(root,p['plan']))

def approve(root,rid):
 p,c=ready_plan(root,rid)
 need(not p['approval'].exists(),'Approval already exists; do not reapprove or rewrite')
 print('STAGE38A | POST-HOC C-LAYER EXPLANATION CONTRACT')
 print('Six frozen champions, zero retraining; weighted within-stratum grouped permutation + probability SHAP.')
 print('SHAP background consists of 100 signed Stage10 development participants per country, shared by three strategies; SHAP explains ALL F4 evaluation participants.')
 print('Stage34 I9 data will ONLY be imported; not a fourth champion, no I9 SHAP claim.')
 print('Not original preregistration; no new confirmatory P-values or design-based CI for variable attribution.')
 print('Signed source files stay local. Patient-level outcomes, feature rows, per-person scores and SHAP values are NEVER exported.')
 for i,lim in enumerate(LIMITS,1):print(f'{i}. {lim}')
 ans=input('是否在上述限制下批准 Stage38A 探索性解释计算？输入 yes/no：').strip().lower()
 need(ans in {'yes','no'},'Interactive yes/no required')
 if ans=='no':print('[STAGE38A_NOT_APPROVED]');return
 write_once(p['approval'],jb({'stage':STAGE,'run_id':rid,'decision':'yes',
   'status':'EXPLORATORY_C_LAYER_APPROVED','plan_sha256':sha(p['plan']),
   'code_sha256':sha(__file__),'timestamp_utc':utc()}))
 print('[STAGE38A_EXPLORATORY_APPROVED]',rid)

def approved(root,rid):
 p,c=ready_plan(root,rid)
 a=jload(p['approval'])
 need(a.get('decision')=='yes' and a.get('run_id')==rid and a.get('plan_sha256')==sha(p['plan']) and a.get('code_sha256')==sha(__file__), 'Stage38A approval missing/drifted')
 return p,c

def weighted_brier(y,p,w):
 y=np.asarray(y,float);p=np.asarray(p,float);w=np.asarray(w,float)
 need(len(y)==len(p)==len(w) and len(y)>1,'Metric array shape mismatch')
 need(np.isfinite(y).all() and np.isin(y,[0,1]).all(),'Y invalid')
 need(np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'Prediction invalid')
 need(np.isfinite(w).all() and (w>0).all(),'Weights invalid')
 return float(np.dot(w,(y-p)**2)/w.sum())

def fractional_top(p,w,capacity=.2):
 p=np.asarray(p,float);w=np.asarray(w,float)
 need(len(p)>0 and np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'TopK score invalid')
 need(len(p)==len(w) and np.isfinite(w).all() and (w>0).all() and 0<capacity<1,'TopK weights/capacity invalid')
 # Stable sorting; all equal-risk patients share the same fractional capacity.
 unique=np.unique(p)[::-1]
 order=np.searchsorted(-unique,-p)
 weight_g=np.bincount(order,weights=w,minlength=len(unique))
 cum=np.cumsum(weight_g);prev=cum-weight_g
 fraction=np.clip((capacity*w.sum()-prev)/weight_g,0.,1.)
 return fraction[order]

def capture(y,p,w):
 flags=fractional_top(p,w,TOP_CAPACITY)
 return float(np.dot(w*flags,y)/np.dot(w,y))

def permuted_frame(df,cols,seed):
 rng=np.random.default_rng(seed)
 x=df.copy()
 labels=x['survey_stratum_key'].astype(str).to_numpy()
 # joint-row permutation WITHIN every original survey stratum; keep bundle intact.
 for label in np.unique(labels):
  ix=np.flatnonzero(labels==label)
  if len(ix)<2:continue
  ix2=rng.permutation(ix)
  x.iloc[ix,x.columns.get_indexer(cols)]=df.iloc[ix2,df.columns.get_indexer(cols)].to_numpy()
 return x

def validate_f4(d,country,n):
 need(len(d)==n,'Frozen F4 sample n mismatched '+country)
 need('participant_id' in d.columns and not d['participant_id'].astype(str).duplicated().any(),'F4 ID duplicated')
 need(all(c in d.columns for c in FEATURES+['evaluation_weight','survey_stratum_key','survey_psu_key',Y]),'Signed F4 predictors/design/labels incomplete')
 for f in FEATURES:
  z=pd.to_numeric(d[f],errors='coerce').to_numpy(float)
  need(np.isfinite(z).all(),'Nonfinite feature '+f)
 need(d['survey_stratum_key'].notna().all() and d['survey_psu_key'].notna().all(),'Survey design labels missing')
 for f in ('I5_female','I5_current_smoker','I7_hypertension_history'):
  need(set(d[f].astype(int).unique()).issubset({0,1}),'Binary encoding altered '+f)
 need(set(d['I7_education_3level'].astype(int).unique()).issubset({1,2,3}),'Education coding altered')
 w=pd.to_numeric(d['evaluation_weight'],errors='coerce').to_numpy(float)
 y=pd.to_numeric(d[Y],errors='coerce').to_numpy(float)
 need(np.isfinite(w).all() and (w>0).all() and np.isfinite(y).all() and np.isin(y,[0,1]).all(),'Invalid official weights/F4 outcomes')
 return y,w

class FrozenPipeline:
 def __init__(self,sid,features,predict_func):self.sid,self.features,self._predict=sid,features,predict_func
 def predict(self,values):
  if isinstance(values,pd.DataFrame):
   x=values[self.features].copy()
  else:
   ar=np.asarray(values,float)
   need(ar.ndim==2 and ar.shape[1]==len(self.features),'SHAP masked input column mismatch '+self.sid)
   x=pd.DataFrame(ar,columns=self.features)
  need(np.isfinite(x.to_numpy(dtype=float)).all(),'Nonfinite perturbation input '+self.sid)
  arr=np.asarray(self._predict(x),dtype=float)
  if arr.ndim==2:
   need(arr.shape==(len(x),2),'Estimator probability matrix shape mismatch')
   arr=arr[:,1]
  arr=arr.reshape(-1)
  need(len(arr)==len(x) and np.isfinite(arr).all() and ((arr>=0)&(arr<=1)).all(),'Invalid model output '+self.sid)
  return arr

def build_frozen_pipelines(root,e, m30,m31):
 import joblib
 m19=m30.import_source(e['e30']['stage24']['code19'],'s38a_original_stage19')
 m24=m30.import_source(e['e30']['stage24']['code24'],'s38a_original_stage24')
 m31.import_module(e['e31']['stage17']['stage12'],'stage12_frozen_for_stage17')
 us={};kr={}
 for s,cols in INFO.items():
  sid=s+'_US';record=e['e30']['stage24']['models'][sid]
  spec=record['spec'];folder=record['dir']
  pp=m24.reconstruct_preprocessor(spec,m19)
  mdl=joblib.load(folder/'Estimator.joblib')
  def usfun(z,pp=pp,mdl=mdl):return mdl.predict_proba(pp.transform(z))
  us[sid]=FrozenPipeline(sid,cols,usfun)
  sid=s+'_KR';data=e['e31']['stage17']['models'][sid];meta=data['descriptor'];folder=data['folder']
  pp=joblib.load(folder/'fitted_preprocessor.joblib')
  need(getattr(pp,'columns',None)==cols,'KR preprocessor column mismatch '+sid)
  if meta['kind']=='autogluon':
   from autogluon.tabular import TabularPredictor
   mdl=TabularPredictor.load(str(folder/meta['predictor_path']))
   def krfun(z,pp=pp,mdl=mdl):return mdl.predict_proba(pp.transform(z),as_multiclass=False)
  else:
   mdl=joblib.load(folder/meta['estimator_path'])
   def krfun(z,pp=pp,mdl=mdl):return mdl.predict_proba(pp.transform(z))
  kr[sid]=FrozenPipeline(sid,cols,krfun)
 return kr,us

def f4_and_replay(root,e,kr,us):
 m30=e['m30'];m31=e['m31']
 dkr=m30.load_features(e['e30']);dus=m31.load_features(e['e31'])
 # Independent model outputs BEFORE any Y is touched.
 refkr,_,=m31.probabilities(e['e31'],dkr)
 refus,_=m30.frozen_model_predictions(e['e30'],dus)
 summary=[];prepared={}
 for name,country,n in TARGETS:
  d,ref,models=(dkr,refkr,kr) if country=='KR' else (dus,refus,us)
  for s in INFO:
   sid=s+'_'+country
   actual=models[sid].predict(d[INFO[s]])
   x=np.asarray(ref[sid],float)
   maxdiff=float(np.max(np.abs(actual-x)))
   need(maxdiff<=REPLAY_TOL,f'{name} {sid} independently loaded model diverged from original Stage30/31 prediction routine {maxdiff}')
   summary.append({'target':name,'strategy':sid,'n_f4':n,'comparison':'SAME_FROZEN_ESTIMATOR_SECOND_LOAD','max_abs_difference':format(maxdiff,'.17g'),'status':'PASS'})
  # Only after the six independent model replay checks have passed, read outcome labels.
  labeled=m30.labels_after_prediction(e['e30'],d) if country=='KR' else m31.labels_after_predictions(e['e31'],d)
  y,w=validate_f4(labeled,country,n)
  for s in INFO:
   sid=s+'_'+country
   signed=labeled['p_'+sid].to_numpy(float)
   got=models[sid].predict(d[INFO[s]])
   dif=float(np.max(np.abs(signed-got)))
   need(dif<=REPLAY_TOL,f'{name} {sid} original local frozen predictions diverge: {dif}')
   summary.append({'target':name,'strategy':sid,'n_f4':n,'comparison':'ORIGINAL_SIGNED_LOCAL_F4_PREDICTIONS','max_abs_difference':format(dif,'.17g'),'status':'PASS'})
  prepared[country]={'data':d,'y':y,'w':w,'models':models,'target':name}
  print('[STAGE38A_FROZEN_PREDICTION_REPLAY_PASS]',name,'n=',n,flush=True)
 return prepared,summary

def safe_frame(d,features):
 return d[features].copy().astype(float)

def read_background(path):
 # Never open development outcome columns.
 b=pd.read_parquet(path,columns=FEATURES)
 need(len(b)>=SHAP_BACKGROUND_N,'Not enough signed development background records')
 arr=b[FEATURES].apply(pd.to_numeric,errors='coerce')
 b=arr.loc[np.isfinite(arr.to_numpy(dtype=float)).all(axis=1)].copy()
 need(len(b)>=SHAP_BACKGROUND_N,'Development I10 common features incomplete')
 return b

def perm_importance(p,features,record,sid,seed_offset):
 d=record['data'];y=record['y'];w=record['w']
 x=d[features].copy();baseline=p.predict(x)
 bb=weighted_brier(y,baseline,w);bc=capture(y,baseline,w)
 output=[]
 for idx,(group,cols) in enumerate(GROUPS.items()):
  cols=[c for c in cols if c in features]
  if not cols:continue
  db=[];dc=[];changed=[]
  for rep in range(PERMUTATIONS):
   pert=permuted_frame(d,cols,seed_offset+idx*10007+rep*1009)
   new=p.predict(pert[features])
   db.append(weighted_brier(y,new,w)-bb)
   dc.append(capture(y,new,w)-bc)
   changed.append(float(np.mean(np.any(d[cols].to_numpy()!=pert[cols].to_numpy(),axis=1))))
  output.append({'target':record['target'],'strategy':sid,'construct':group,'feature_columns':'|'.join(cols),
   'n_F4':len(d),'permutations':PERMUTATIONS,'baseline_weighted_brier':bb,'baseline_top20_capture':bc,
   'mean_delta_weighted_brier':float(np.mean(db)),'sd_delta_brier_MC':float(np.std(db,ddof=1)),
   'min_delta_brier_MC':min(db),'max_delta_brier_MC':max(db),
   'mean_delta_top20_capture':float(np.mean(dc)),'sd_delta_top20_MC':float(np.std(dc,ddof=1)),
   'mean_fraction_perturbed_rows':float(np.mean(changed)),
   'variance_status':'SEED_MONTE_CARLO_ONLY_NOT_DESIGN_95CI',
   'scientific_grade':GRADE})
  print('[STAGE38A_PERM]',record['target'],sid,group,'delta_brier=',round(float(np.mean(db)),8),flush=True)
 return output

def shap_global(p,record,source_background,sid,seed_offset):
 """Calculate FULL F4 SHAP for each frozen strategy, with bounded-memory batches.

 Same-country S5/S7/S10 receive identical FULL target F4 rows and identical
 Stage10 development background *participants* (same seed and I10 row universe).
 Only six sets of global, weighted aggregate feature contributions are exported.
 """
 import shap
 d=record['data'];w=np.asarray(record['w'],float);cols=p.features
 bg_all=source_background[cols]
 rng=np.random.default_rng(seed_offset)
 n_bg=min(SHAP_BACKGROUND_N,len(bg_all))
 need(n_bg>=2,'Insufficient complete-development background for SHAP')
 bi=np.sort(rng.choice(len(bg_all),size=n_bg,replace=False))
 bg=bg_all.iloc[bi].to_numpy(float)
 n_target=len(d)
 if record['target']!='SYNTH':
  required=dict((name,n) for name,_,n in TARGETS).get(record['target'])
  need(required==n_target, 'Official SHAP must explain entire signed F4 '+record['target'])
 need(len(w)==n_target and np.isfinite(w).all() and (w>0).all(),'SHAP F4 survey weights invalid')
 need(np.isfinite(bg).all(),'SHAP development background contains nonfinite values')
 norm=float(w.sum())
 abs_sum=np.zeros(len(cols),float)
 signed_sum=np.zeros(len(cols),float)
 max_residual=0.
 # Seeded, chunked execution avoids materializing all participant-level SHAP.
 # A chunk is never written: only global sums and the final 44-row CSV survive.
 np_state=np.random.get_state()
 py_state=random.getstate()
 try:
  internal_seed=int(seed_offset)%(2**32)
  np.random.seed(internal_seed);random.seed(internal_seed)
  masker=shap.maskers.Independent(bg,max_samples=n_bg)
  explainer=shap.Explainer(p.predict,masker,algorithm='permutation',feature_names=cols,seed=internal_seed)
  for k,start in enumerate(range(0,n_target,SHAP_CHUNK_N)):
   stop=min(start+SHAP_CHUNK_N,n_target)
   evalx=d[cols].iloc[start:stop].to_numpy(float)
   need(np.isfinite(evalx).all(),'SHAP F4 predictor contains nonfinite values '+sid)
   chunk_seed=(internal_seed+1009*k)%(2**32)
   np.random.seed(chunk_seed);random.seed(chunk_seed)
   exp=explainer(evalx,max_evals=SHAP_MAX_EVALS,batch_size=8,silent=True)
   values=np.asarray(exp.values,float)
   base=np.asarray(exp.base_values,float).reshape(-1)
   need(values.shape==(stop-start,len(cols)) and base.shape==(stop-start,),
        'SHAP chunk output shape invalid '+sid)
   pred=p.predict(evalx)
   residual=float(np.max(np.abs(base+values.sum(axis=1)-pred)))
   max_residual=max(max_residual,residual)
   need(residual<=1e-5, 'SHAP probability additivity mismatch '+sid+': '+str(residual))
   abs_sum+=np.abs(values).T@w[start:stop]
   signed_sum+=values.T@w[start:stop]
   if stop==n_target or stop%512==0:
    print('[STAGE38A_FULL_F4_SHAP_PROGRESS]',record['target'],sid,
          f'{stop}/{n_target}',flush=True)
 finally:
  np.random.set_state(np_state)
  random.setstate(py_state)
 rows=[]
 for j,feat in enumerate(cols):
  rows.append({'target':record['target'],'strategy':sid,'feature':feat,
   'n_target_F4':n_target,'n_signed_development_background':n_bg,
   'mean_abs_SHAP_probability_weighted_F4':float(abs_sum[j]/norm),
   'mean_signed_SHAP_probability_weighted_F4':float(signed_sum[j]/norm),
   'max_full_probability_additivity_error':max_residual,
   'interpretation':'FULL_F4_DESCRIPTIVE_SURVEY_WEIGHTED_SHAP_NO_DESIGN_CI',
   'scale':'FINAL_FROZEN_POSITIVE_CLASS_PROBABILITY',
   'scientific_grade':GRADE})
 print('[STAGE38A_SHAP_FULL_F4_PASS]',record['target'],sid,'n=',n_target,
       'n_bg=',n_bg,'max_additivity=',max_residual,flush=True)
 return rows

def aggregate_source_rows(root,e):
 a=pd.read_csv(source_file(root,e['stage34'],'Same_Algorithm_I7_I9_I10_Performance.csv'))
 b=pd.read_csv(source_file(root,e['stage38'],'Independent_Replication.csv'))
 need({'target','algorithm','information_set','weighted_brier'}.issubset(a.columns),'Signed Stage34 I9 columns missing')
 need({'target','strategy','family','metric','estimate','lower95','upper95','status'}.issubset(b.columns),'Signed Stage38 columns missing')
 need(set(a['target'].astype(str).unique()).issubset({'KR2024','US2021_2023'}),'Unexpected Stage34 target')
 # Include only the C-layer comparison relevant to interpretability, not the full R output.
 b=b[(b['target'].isin(['KR2024','US2021_2023'])) &
     (b['strategy'].isin(['S5_LOCAL','S7_LOCAL','S10_LOCAL'])) &
     (b['metric'].eq('brier') | b['metric'].str.contains('top20_capture',regex=False))].copy()
 return a,b

def csv_bytes(rows,columns):
 buff=io.StringIO();wr=csv.DictWriter(buff,fieldnames=columns,extrasaction='ignore',lineterminator='\n')
 wr.writeheader()
 for row in rows:
  safe={key:(format(val,'.17g') if isinstance(val,(float,np.floating)) and math.isfinite(float(val)) else val) for key,val in row.items()}
  wr.writerow(safe)
 return buff.getvalue().encode('utf-8-sig')

def dataframe_bytes(df):
 return csv_bytes(df.to_dict('records'),list(df.columns))

def execute_analysis(root,e):
 kr,us=build_frozen_pipelines(root,e,e['m30'],e['m31'])
 prepared,replay=f4_and_replay(root,e,kr,us)
 bgs={'KR':read_background(e['background']['KR']), 'US':read_background(e['background']['US'])}
 perm=[];shaps=[]
 for country,(name,_,n) in zip(('KR','US'),TARGETS):
  record=prepared[country]
  for j,s in enumerate(INFO):
   sid=s+'_'+country;pipe=record['models'][sid]
   salt=SEED+(0 if country=='KR' else 100000)+j*1000000
   perm+=perm_importance(pipe,pipe.features,record,sid,salt+11000)
   shaps+=shap_global(pipe,record,bgs[country],sid,SEED+(0 if country=='KR' else 100000)+22000)
 stage34,stage38=aggregate_source_rows(root,e)
 return {'Model_Replay_Gates.csv':csv_bytes(replay,list(replay[0])),
         'Grouped_Permutation_Importance.csv':csv_bytes(perm,list(perm[0])),
         'SHAP_Global_Probability_Contribution.csv':csv_bytes(shaps,list(shaps[0])),
         'Stage34_Signed_Same_Algorithm_I9_Evidence.csv':dataframe_bytes(stage34),
         'Stage38_Signed_Clinical_Evidence_Reference.csv':dataframe_bytes(stage38),
         'Stage38A_Interpretation_Limits.json':jb({'stage':STAGE,'grade':GRADE,
            'model_replay_pass':6,'permutation_rows':len(perm),'shap_rows':len(shaps),
            'shap_F4_target_counts':{'KR2024':4369,'US2021_2023':4572},
            'shap_evaluation_frame':'ALL_F4_EVALUATION_PARTICIPANTS',
            'shap_shared_country_background_n':SHAP_BACKGROUND_N,
            'stage34_inherited_I9':'IMPORTED_ONLY','design_based_importance_intervals':'NOT_CALCULATED',
            'limits':LIMITS,'cannot_attribute_S5_S10_difference_to_features_only':True})}

def run(root,rid):
 p,c=approved(root,rid)
 need(not p['out'].exists(),'Stage38A output exists; no overwrite/re-run with same ID')
 e=source_snapshot(root)
 need(e['sources']==c['source_snapshot'],'Stage38A frozen input snapshot drift')
 print('[STAGE38A_RUN_START] Six full frozen pipelines, grouped perturbations and SHAP; no raw respondent outputs',flush=True)
 outputs=execute_analysis(root,e)
 p['out'].mkdir(parents=True,exist_ok=False)
 out_hash={}
 for name,content in outputs.items():
  q=p['out']/name;write_once(q,content);out_hash[rel(root,q)]=sha(q)
 manifest={'stage':STAGE,'run_id':rid,'status':'RUN_COMPLETE_AUDIT_PENDING','grade':GRADE,
  'code_sha256':sha(__file__),'plan_sha256':sha(p['plan']),
  'approval_sha256':sha(p['approval']),'source_snapshot':c['source_snapshot'],
  'policy_sha256':hashlib.sha256(jb(policy())).hexdigest(),
  'output_sha256':out_hash,'no_model_refit':True,'post_hoc_exploratory_only':True,
  'respondent_level_output':False,'created_utc':utc()}
 write_once(p['out']/'Stage38A_Manifest.json',jb(manifest))
 print('[STAGE38A_RUN_COMPLETE_AUDIT_PENDING]',rid,flush=True)
 print('[STAGE38A_AGGREGATE_OUTPUTS]',len(outputs),flush=True)

def run_ready(root,rid):
 p,c=approved(root,rid)
 m=jload(p['out']/'Stage38A_Manifest.json')
 need(m.get('run_id')==rid and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and m.get('code_sha256')==sha(__file__),'Run manifest/code mismatch')
 need(m.get('plan_sha256')==sha(p['plan']) and m.get('approval_sha256')==sha(p['approval']) and m.get('source_snapshot')==c['source_snapshot'] and
      m.get('policy_sha256')==hashlib.sha256(jb(policy())).hexdigest(),'Signed program/input/policy drift')
 for name,h in m['output_sha256'].items():need(sha(in_root(root,name))==h,'Output hash changed '+name)
 return p,c,m

def audit(root,rid):
 p,c,m=run_ready(root,rid)
 need(not p['audit'].exists(),'Stage38A audit already exists')
 e=source_snapshot(root)
 need(e['sources']==c['source_snapshot'],'Stage38A audit upstream drift')
 print('[STAGE38A_AUDIT_INDEPENDENT_RERUN_START] Re-loading and re-explaining all frozen models; output aggregates only',flush=True)
 independently=execute_analysis(root,e)
 need(set(independently)==set(Path(s).name for s in m['output_sha256']),'Independent output roster differs')
 stats=[]
 for name,b in independently.items():
  original=p['out']/name;old=original.read_bytes()
  if name.endswith('.json'):
   need(old==b,'Interpretation limitations did not reproduce')
   count=1;worst=0.
  else:
   a=pd.read_csv(io.BytesIO(old));v=pd.read_csv(io.BytesIO(b))
   need(list(a.columns)==list(v.columns) and len(a)==len(v),'Independent aggregate schema/count differs '+name)
   num=a.select_dtypes(include='number').columns
   worst=0.
   for col in num:
    aa=a[col].to_numpy(float);vv=v[col].to_numpy(float)
    need(np.array_equal(np.isnan(aa),np.isnan(vv)),'Missingness in audit changed '+name+':'+col)
    if len(aa):
     worst=max(worst,float(np.nanmax(np.abs(aa-vv))))
    need(np.allclose(aa,vv,rtol=RECOMPUTE_TOL,atol=RECOMPUTE_TOL,equal_nan=True),'Independent numeric mismatch '+name+':'+col)
   for col in a.columns.difference(num):
    need(a[col].fillna('').astype(str).equals(v[col].fillna('').astype(str)),'Independent text mismatch '+name+':'+col)
   count=len(a)
  stats.append({'output':name,'rows':count,'max_absolute_numeric_diff':worst,'status':'PASS'})
 write_once(p['audit'],jb({'stage':STAGE,'run_id':rid,'status':'INDEPENDENT_RELOAD_AND_FULL_RECOMPUTE_PASS',
  'manifest_sha256':sha(p['out']/'Stage38A_Manifest.json'),
  'plan_sha256':sha(p['plan']),'approval_sha256':sha(p['approval']),
  'output_checks':stats,'output_sha256':m['output_sha256'],'timestamp_utc':utc()}))
 print('[STAGE38A_INDEPENDENT_RECOMPUTE_AUDIT_PASS]',rid,flush=True)

def freeze(root,rid):
 p,c,m=run_ready(root,rid)
 a=jload(p['audit'])
 need(a.get('status')=='INDEPENDENT_RELOAD_AND_FULL_RECOMPUTE_PASS' and a.get('manifest_sha256')==sha(p['out']/'Stage38A_Manifest.json') and a.get('output_sha256')==m['output_sha256'],'Stage38A audit not passed')
 need(not p['freeze'].exists(),'Already frozen')
 print('STAGE38A SCIENTIFIC FREEZE | POST-HOC C LAYER ONLY')
 print('All group permutations are marginal stress tests; MC variation is NOT a design-based CI or statistical significance.')
 print('SHAP explains all F4 participant predictions using 100 development-background participants per country; attribution has no design-based CI and is not causal.')
 print('Stage34 I9 results are inherited; no I9 predictor SHAP and no new champion; Stage25/38 A-layer unchanged.')
 print('No three-level HbA1c phenotype, guideline evaluation or all-clinical true fallback coverage.')
 ans=input('是否仅冻结上述 C层探索性汇总结果，并保留全部限制？输入 yes/no：').strip().lower()
 need(ans in {'yes','no'},'Interactive yes/no only')
 if ans=='no':print('[STAGE38A_FREEZE_NOT_APPROVED]');return
 write_once(p['freeze'],jb({'stage':STAGE,'run_id':rid,'decision':'yes',
  'status':'SCIENTIFIC_FREEZE_POST_HOC_C_LAYER_WITH_LIMITS',
  'manifest_sha256':sha(p['out']/'Stage38A_Manifest.json'),
  'audit_sha256':sha(p['audit']),'code_sha256':sha(__file__),
  'no_A_layer_reinterpretation':True,'no_retraining':True,
  'no_inferential_CI_for_attributions':True,'timestamp_utc':utc()}))
 print('[STAGE38A_SCIENTIFIC_FREEZE_C_LAYER_WITH_LIMITS]',rid)

def verify_approved(root,rid):
 p,c,m=run_ready(root,rid);a=jload(p['audit']);f=jload(p['freeze'])
 need(a.get('status')=='INDEPENDENT_RELOAD_AND_FULL_RECOMPUTE_PASS' and a.get('manifest_sha256')==sha(p['out']/'Stage38A_Manifest.json') and a.get('output_sha256')==m['output_sha256'],'Audit invalid')
 need(f.get('status')=='SCIENTIFIC_FREEZE_POST_HOC_C_LAYER_WITH_LIMITS' and f.get('decision')=='yes' and
      f.get('manifest_sha256')==sha(p['out']/'Stage38A_Manifest.json') and f.get('audit_sha256')==sha(p['audit']) and
      f.get('code_sha256')==sha(__file__) and f.get('no_A_layer_reinterpretation') is True,'Scientific freeze invalid')
 print('[VERIFIED_STAGE38A_POST_HOC_C_LAYER_FROZEN_WITH_LIMITS]',rid)

class SyntheticTests(unittest.TestCase):
 def test_weighted_brier(self):self.assertAlmostEqual(weighted_brier([0,1],[.1,.8],[1,2]),(.01+.08)/3)
 def test_top_exact_quota(self):
  p=[.2,.7,.3,.8];w=[2,1,3,4];a=fractional_top(p,w,.2)
  self.assertAlmostEqual(float(np.dot(a,w)/sum(w)),.2)
 def test_tied_symmetry(self):
  a=fractional_top([.5,.5,.5],[1,2,3],.2)
  self.assertTrue(np.allclose(a,a[0]))
 def test_tied_end_of_vector(self):
  self.assertTrue(np.allclose(fractional_top(np.ones(4)*.4,np.ones(4),.2),.2))
 def test_tie_order_invariance(self):
  a=fractional_top([.5,.5,.8],[2,4,1],.2)
  b=fractional_top([.5,.8,.5],[4,1,2],.2)
  self.assertAlmostEqual(a[0],b[2]);self.assertAlmostEqual(a[1],b[0])
 def test_group_joint_permutation_preserves_relationship(self):
  d=pd.DataFrame({'survey_stratum_key':['a']*10+['b']*10,'x':list(range(20)),'y':[v*2 for v in range(20)]})
  x=permuted_frame(d,['x','y'],33)
  self.assertTrue(np.array_equal(x['y'].to_numpy(),x['x'].to_numpy()*2))
  self.assertEqual(set(x['x'][:10]),set(d['x'][:10]));self.assertEqual(set(x['x'][10:]),set(d['x'][10:]))
 def test_zero_rows_no_perturb(self):
  d=pd.DataFrame({'survey_stratum_key':['a','b'],'v':[1,2]})
  self.assertTrue(permuted_frame(d,['v'],55).equals(d))
 def test_group_catalog(self):
  self.assertEqual(GROUPS['adiposity_BMI_waist'],['I5_bmi_kg_m2','I5_waist_cm'])
  self.assertEqual(GROUPS['measured_BP_SBP_DBP'],['I10_sbp_mmHg','I10_dbp_mmHg'])
 def test_no_target_labels_in_features(self):self.assertNotIn(Y,FEATURES)
 def test_new_stage_is_post_hoc(self):
  self.assertTrue(policy()['not_original_preregistration'])
  self.assertEqual(policy()['design_CI_for_new_importance'],'NOT_ESTIMATED_MC_SENSITIVITY_ONLY')
 def test_background_source_is_dev_only(self):self.assertIn('DEVELOPMENT',policy()['shap_background'])
 def test_replay_tol(self):self.assertLessEqual(REPLAY_TOL,1e-8)
 def test_relative_path_guard(self):
  with self.assertRaises(Gate):in_root(Path('/tmp'),'/etc/passwd')
 def test_runid_contract(self):
  self.assertTrue(RUN_RE.fullmatch('Stage38A_20261120T202020_123456Z'))
  self.assertIsNone(RUN_RE.fullmatch('Stage38_20261120T202020_123456Z'))
 def test_write_once(self):
  with tempfile.TemporaryDirectory() as td:
   f=Path(td)/'x';write_once(f,b'abc')
   with self.assertRaises(FileExistsError):write_once(f,b'def')
 def test_integer_probability_invalid(self):
  with self.assertRaises(Gate):fractional_top([-.1,.2],[1,1])
 def test_good_shap_budget(self):self.assertGreaterEqual(SHAP_MAX_EVALS,2*len(FEATURES)+1)
 def test_not_new_i9_champion(self):self.assertIn('ONLY_IMPORT_SIGNED',policy()['stage34_I9'])
 def test_csv_byte_determinism(self):
  row=[{'a':1.2,'b':'test'}]
  self.assertEqual(csv_bytes(row,['a','b']),csv_bytes(row,['a','b']))
 def test_pipeline_probability_api(self):
  p=FrozenPipeline('TEST',['x'],lambda z:z['x'].to_numpy())
  self.assertTrue(np.allclose(p.predict([[.1],[.8]]),[.1,.8]))
 def test_model_can_not_return_illegal_probability(self):
  p=FrozenPipeline('TEST',['x'],lambda z:np.ones(len(z))*1.7)
  with self.assertRaises(Gate):p.predict([[.1],[.2]])
 def test_no_export_single_records(self):
  self.assertNotIn('individual',policy()['weighted_metrics']);self.assertEqual(policy()['patient_level_output'],'FORBIDDEN')
 def test_synthetic_full_pipeline_group_and_shap(self):
  rng=np.random.default_rng(42);n=40
  raw=rng.uniform(0.01,.99,(n,10))
  d=pd.DataFrame(raw,columns=FEATURES)
  d['survey_stratum_key']=np.repeat(['a','b'],20)
  w=np.ones(n);y=np.array([0,1]*20)
  d['evaluation_weight']=w
  pipeline=FrozenPipeline('S5_SYNTH',FEATURES[:5],
    lambda z:1/(1+np.exp(-(z.to_numpy(float)[:,0]+z.to_numpy(float)[:,2]-1))))
  record={'data':d,'y':y,'w':w,'target':'SYNTH'}
  r=perm_importance(pipeline,FEATURES[:5],record,'S5_SYNTH',73)
  self.assertEqual(len(r),4)
  self.assertTrue(all(np.isfinite(k['mean_delta_weighted_brier']) for k in r))
  b=pd.DataFrame(raw,columns=FEATURES)
  g=shap_global(pipeline,record,b,'S5_SYNTH',88)
  self.assertEqual(len(g),5)
  self.assertTrue(all(q['n_target_F4']==40 for q in g))
  self.assertLess(g[0]['max_full_probability_additivity_error'],1e-5)
 def test_shap_permutation_rerun_deterministic_after_unrelated_rng(self):
  # Nonlinear interactions make randomized permutation orders observably affect
  # finite-budget SHAP estimates; repeat must reproduce all aggregate values.
  rng=np.random.default_rng(38)
  x=rng.normal(size=(40,5))
  d=pd.DataFrame(x,columns=FEATURES[:5]);d['survey_stratum_key']='A'
  def nonlinear(z):
   q=z.to_numpy(float)
   return 1/(1+np.exp(-(q[:,0]*q[:,2]+.3*q[:,1]**2-.2*q[:,3])))
  pipe=FrozenPipeline('SYNTH_NONLINEAR',FEATURES[:5],nonlinear)
  record={'data':d,'y':np.array([0,1]*20),'w':np.linspace(1,2,len(d)),'target':'SYNTH'}
  first=shap_global(pipe,record,d,'SYNTH_NONLINEAR',81238)
  np.random.rand(999);random.random()
  second=shap_global(pipe,record,d,'SYNTH_NONLINEAR',81238)
  for left,right in zip(first,second):
   self.assertEqual(left['feature'],right['feature'])
   self.assertAlmostEqual(left['mean_abs_SHAP_probability_weighted_F4'],
                          right['mean_abs_SHAP_probability_weighted_F4'],places=14)
   self.assertAlmostEqual(left['mean_signed_SHAP_probability_weighted_F4'],
                          right['mean_signed_SHAP_probability_weighted_F4'],places=14)
 def test_shap_attribution_preserves_external_rng_states(self):
  rng=np.random.default_rng(39);raw=rng.uniform(size=(30,5))
  d=pd.DataFrame(raw,columns=FEATURES[:5]);d['survey_stratum_key']='a'
  pipe=FrozenPipeline('SYNTH_LINEAR',FEATURES[:5],
    lambda z:np.clip(.2+.1*z.iloc[:,0].to_numpy()-.05*z.iloc[:,1].to_numpy(),0,1))
  record={'data':d,'w':np.ones(len(d)),'target':'SYNTH'}
  np.random.seed(9876);random.seed(5432)
  state_np=np.random.get_state();state_py=random.getstate()
  shap_global(pipe,record,d,'SYNTH_LINEAR',94823)
  new_np=np.random.get_state();new_py=random.getstate()
  self.assertEqual(state_np[0],new_np[0])
  self.assertTrue(np.array_equal(state_np[1],new_np[1]))
  self.assertEqual(state_np[2:],new_np[2:])
  self.assertEqual(state_py,new_py)
 def test_shap_aggregate_csv_exact_reproduction_ten_predictors(self):
  # The actual Stage38A audit compares regenerated CSV columns, not SHAP
  # reconstruction alone. Test a full ten-predictor model, too.
  rng=np.random.default_rng(3810)
  d=pd.DataFrame(rng.uniform(-1,1,(40,10)),columns=FEATURES)
  d['survey_stratum_key']='A'
  def nonlinear(z):
   q=z.to_numpy(dtype=float)
   return 1/(1+np.exp(-(.8*q[:,0]*q[:,4]+.6*q[:,2]*q[:,3]+.15*q[:,6]*q[:,7]+q[:,9])))
  pipe=FrozenPipeline('S10_SYNTH',FEATURES,nonlinear)
  rec={'data':d,'w':np.linspace(1,2,40),'target':'SYNTH'}
  rows1=shap_global(pipe,rec,d,'S10_SYNTH',100810)
  np.random.rand(128);random.random()
  rows2=shap_global(pipe,rec,d,'S10_SYNTH',100810)
  self.assertEqual(csv_bytes(rows1,list(rows1[0])),csv_bytes(rows2,list(rows2[0])))
 def test_shap_full_f4_contract(self):
  self.assertEqual(SHAP_EVAL_N,'ALL_F4')
  self.assertEqual(policy()['shap_target_sample'],'ALL_F4_COMPLETE_CASES_SAME_ROWS_WITHIN_COUNTRY')
  self.assertGreaterEqual(SHAP_BACKGROUND_N,100)
 def test_shap_rng_lock_is_in_preapproved_policy(self):
  self.assertEqual(policy()['shap_internal_randomness'],
    'PER_STRATEGY_EXPLICIT_SEED_ISOLATED_NUMPY_AND_PYTHON_RANDOM_STATE')
 def test_stage38_primary_unchanged(self):
  self.assertTrue(policy()['original_Stage25_38_untouched'])
 def test_six_groups_coverage(self):self.assertEqual(len(INFO),3)

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--mode',required=True,choices=['selftest','preflight','prepare','approve','run','audit','freeze','verify-approved'])
 ap.add_argument('--run-id')
 a=ap.parse_args()
 if a.mode=='selftest':
  suite=unittest.defaultTestLoader.loadTestsFromTestCase(SyntheticTests)
  result=unittest.TextTestRunner(verbosity=2).run(suite)
  need(result.wasSuccessful(),'Synthetic selftest not passed')
  print('[STAGE38A_SELFTEST_PASS]',result.testsRun,'synthetic tests, no respondent data')
  return
 root=own_root()
 if a.mode=='preflight':source_snapshot(root);return
 if a.mode=='prepare':prepare(root);return
 need(a.run_id,'--run-id required for '+a.mode)
 if a.mode=='approve':approve(root,a.run_id)
 elif a.mode=='run':run(root,a.run_id)
 elif a.mode=='audit':audit(root,a.run_id)
 elif a.mode=='freeze':freeze(root,a.run_id)
 elif a.mode=='verify-approved':verify_approved(root,a.run_id)

if __name__=='__main__':
 try:main()
 except Exception as exc:
  print('[STAGE38A_BLOCK]',str(exc),file=sys.stderr,flush=True)
  if not isinstance(exc,Gate):traceback.print_exc()
  sys.exit(2)
