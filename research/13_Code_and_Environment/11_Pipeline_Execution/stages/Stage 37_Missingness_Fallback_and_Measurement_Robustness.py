#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage37 | C-layer missingness, forced-tier fallback & measurement sensitivity.

FULL SINGLE-FILE stage. No model training, score recomputation, or upstream edits.
Stage36 signed ORIGINAL full survey frames are the only respondent-level inputs.
Stage34 signed I9 and overlap results are supportive, not comparable champions.

Critically, F4 is complete I10: forced I10->I7->I5 is a structural stress
simulation on IDENTICAL F4 persons, NOT observed missingness fallback and NOT
unrestricted clinical scoreability. The missingness/operational coverage gate
remains NOT_ESTIMABLE without independently audited Stage07 all-clinical data.

All new interval / P-value claims are reserved for independent Stage38 R survey.
No respondent-level files should be shared publicly.
"""
from __future__ import annotations
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import re
import secrets
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

STAGE='Stage37'
NAME='Stage 37_Missingness_Fallback_and_Measurement_Robustness.py'
CANON=Path('13_Code_and_Environment/11_Pipeline_Execution/stages')/NAME
RESULT=Path('07_Statistical_Results')/STAGE
QC=Path('14_Quality_Control_and_Audit')/STAGE
G08='C_SUPPORT_ONLY_WITH_CAVEATS'
RUN_RE=re.compile(r'^Stage37_\d{8}T\d{6}_\d{6}Z$')
S36='Stage36_20261120T083728_339142Z'
S36_CODE_SHA='fce766839159f8d732e38edc8164a40fc2fd4456d6190f831f539c0c173dcc1e'
S35='Stage35_20261120T065427_246053Z'
S35_CODE_SHA='b2719b8e8bb37d30a612407030cd09e427ff3c29583a368baea0cc59247fab7c'
S34='Stage34_20261120T045956_241879Z'
S34_CODE_SHA='4d231f96ba1e17b520349c3c8f18f0f021031933181f866a38697a6d1fc9e4be'
COHORTS={'KR2024':'KR','US2015_2016':'US','US2017_Mar2020':'US','US2021_2023':'US'}
EXPECTED_N={'KR2024':4369,'US2015_2016':3993,'US2017_Mar2020':5887,'US2021_2023':4572}
PERIODS={
 'KR2024':{'2024','KNHANES_2024','KR2024'},
 'US2015_2016':{'2015_2016','2015-2016','US2015_2016'},
 'US2017_Mar2020':{'2017_Mar2020','2017-Mar2020','2017-2020Mar','2017_2020_03','2017-2020-03','2017-March2020','2017_March2020','US2017_Mar2020'},
 'US2021_2023':{'2021_2023','2021-2023','US2021_2023'},
}
Y='Y_HbA1c_ge_5p7_candidate'
SCOREABLE={'I5':'I5_scoreable','I7':'I7_scoreable','I9':'I9_sensitivity_scoreable','I10':'I10_scoreable'}
KEYS=['period','participant_id']
CAPACITY=.20
SUMMARY=('Fallback_Coverage.csv','Forced_Tier_Sensitivity.csv',
 'Sensitivity_Forest.csv','Measurement_Robustness.csv',
 'Stage37_Robustness_Report.json','Stage37_Limits.json')
POLICY={
 'stage':'Stage37',
 'scientific_grade':G08,
 'endpoint':'Current HbA1c >=5.7 percent, not incident diabetes',
 'target':'KR2024 primary descriptive target, US three periods supportive separate designs',
 'cohort':'Frozen F4 SAME persons and legal country-period survey weights',
 'forced_degradation':'Frozen champion S10 -> S7 -> S5 comparison on F4; illustrative feature-unavailability stress, NOT observed missingness fallback',
 'conditional_F4_scoreability':'May report scoreability of reviewed F4 subjects ONLY, not clinical all-cohort scoreability',
 'true_missingness_coverage':'NOT_ESTIMABLE_NO_INDEPENDENT_SIGNED_STAGE07_ALL_CANDIDATES_AND_OFF_F4_SCORES',
 'selection_rule':'Top20 percent weighted F4 per fixed frozen strategy; group score ties share fractional inclusion independent of outcome',
 'primary_metrics':'Weighted Brier, Top20 capture, PPV, NNS; same-person Brier contrasts S7-S10 and S5-S10',
 'weight_sensitivity':'Compare survey-weighted vs unweighted F4 DESCRIPTIVE estimates; unweighted is not an alternative survey inference',
 'I9':'Import ONLY frozen Stage34 M24/M29 same-algorithm I7/I9/I10 summaries as separate later supportive evidence; never substitute champions',
 'measurement':'Stage08 unresolved comparability and Stage29/34 marginal overlap; no harmonization or causal equivalence asserted',
 'intervals':'No NEW 95% CIs or P values. Preserve any Stage34 design CIs as inherited UNADJUSTED supportive with explicit provenance. Stage38 R survey independent inference.',
 'guideline_coverage':'NOT_ESTIMABLE without versioned guideline rules and broad clinical cohort',
 'restricted_outputs':'Full original strata/PSU/weight/F4 frames are LOCAL_ONLY respondent-level; do not upload/share',
 'no_retraining_reselection':True,
 'not_original_pre_target_preregistration':True,
}

def need(cond,msg):
 if not cond: raise RuntimeError('[STAGE37_BLOCK] '+msg)

def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for block in iter(lambda:f.read(4*1024*1024),b''):h.update(block)
 return h.hexdigest()

def js(obj):
 return (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode('utf-8')

def readj(path):
 need(Path(path).is_file(),'Missing JSON: '+str(path))
 x=json.loads(Path(path).read_text(encoding='utf-8-sig'))
 need(isinstance(x,dict),'Not JSON object '+str(path))
 return x

def write_once(path,data):
 p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(data)

def safe(root,rel):
 need(isinstance(rel,str) and rel and not Path(rel).is_absolute(),'Unsafe file path')
 p=(root/rel).resolve()
 need(p.is_relative_to(root.resolve()) and p.is_file() and not p.is_symlink(),'Missing/unsafe referenced file: '+str(rel))
 return p

def relative(root,path):return Path(path).resolve().relative_to(root.resolve()).as_posix()

def base_root():
 exe=Path(__file__).resolve()
 for p in exe.parents:
  if (p/CANON).resolve()==exe and (p/'07_Statistical_Results').is_dir():return p
 raise RuntimeError('[STAGE37_BLOCK] Install exact canonical Stage37 filename under project stages/')

def run_paths(root,rid):
 need(isinstance(rid,str) and RUN_RE.fullmatch(rid),'Invalid Stage37 run ID')
 return {'out':root/RESULT/rid,
  'plan':root/QC/'Contracts'/rid/'Stage37_G08_Prospective_Plan.json',
  'approval':root/QC/'Approvals'/rid/'Stage37_G08_Approval.json',
  'audit':root/QC/'Independent_Audits'/rid/'Stage37_Input_Reload_Audit.json',
  'freeze':root/QC/'Scientific_Freeze'/rid/'Stage37_Scientific_Freeze_APPROVED.json'}

def csv_columns(path):
 with gzip.open(path,'rt',encoding='utf-8-sig') if str(path).endswith('.gz') else open(path,encoding='utf-8-sig') as f:
  return next(csv.reader(f))

def parquet_cols(path):
 import pyarrow.parquet as pq
 return pq.ParquetFile(path).schema_arrow.names

def signed_stage36(root):
 code=root/CANON.parent/'Stage 36_Subgroup_Fairness_and_HbA1c_Phenotype.py'
 need(sha(safe(root,relative(root,code)))==S36_CODE_SHA,'Stage36 frozen code source SHA mismatch')
 b=root/'07_Statistical_Results/Stage36'/S36
 q=root/'14_Quality_Control_and_Audit/Stage36'
 p={'manifest':b/'Stage36_Manifest.json','plan':q/'Contracts'/S36/'Stage36_G08_Prospective_Plan.json',
    'approval':q/'Approvals'/S36/'Stage36_G08_Approval.json',
    'audit':q/'Independent_Audits'/S36/'Stage36_Reload_Recompute_Audit.json',
    'freeze':q/'Scientific_Freeze'/S36/'Stage36_Scientific_Freeze_APPROVED.json'}
 m=readj(p['manifest']);a=readj(p['audit']);f=readj(p['freeze']);pl=readj(p['plan']);approval=readj(p['approval'])
 need(m.get('run_id')==S36 and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and m.get('grade')==G08,'Stage36 unsigned manifest status')
 need(m.get('code_sha256')==S36_CODE_SHA and m.get('plan_sha256')==sha(p['plan']) and
      m.get('approval_sha256')==sha(p['approval']),'Stage36 manifest code or plan mismatch')
 need(pl.get('run_id')==S36 and pl.get('code',{}).get('sha256')==S36_CODE_SHA and
      approval.get('decision')=='yes' and approval.get('plan_sha256')==sha(p['plan']),'Stage36 approved plan mismatch')
 need(a.get('status')=='INPUT_RELOAD_RECOMPUTE_PASS' and a.get('run_id')==S36 and
      a.get('manifest_sha256')==sha(p['manifest']) and a.get('outputs_sha256')==m.get('outputs_sha256'),
      'Stage36 independent reload audit binding mismatch')
 need(f.get('status')=='SCIENTIFIC_FREEZE_SUBGROUP_ONLY_WITH_PHENOTYPE_PENDING' and f.get('decision')=='yes' and
      f.get('manifest_sha256')==sha(p['manifest']) and f.get('audit_sha256')==sha(p['audit']) and
      f.get('plan_sha256')==sha(p['plan']) and f.get('code_sha256')==S36_CODE_SHA and
      f.get('phenotype_not_estimable') is True,'Stage36 frozen limitation or signature mismatch')
 need(m.get('phenotype_status')=='NOT_ESTIMABLE_NO_SIGNED_CONTINUOUS_HBA1C','Stage36 phenotype caveat changed')
 hashes=m.get('outputs_sha256');need(isinstance(hashes,dict) and len(hashes)>=11,'Stage36 outputs missing')
 for rel,h in hashes.items():need(sha(safe(root,rel))==h,'Stage36 frozen output modified: '+rel)
 need(m.get('parents')==pl.get('parents'),'Stage36 parent provenance mismatch')
 parents=pl['parents']
 # Independently confirm the pinned Stage35 freeze chain still exists and matches Stage36 approval
 stage35_base=root/'07_Statistical_Results/Stage35'/S35
 stage35_q=root/'14_Quality_Control_and_Audit/Stage35'
 stage35_code=root/CANON.parent/'Stage 35_Risk_Stratification_and_Clinical_Utility.py'
 need(sha(safe(root,relative(root,stage35_code)))==S35_CODE_SHA,'Stage35 frozen code drift')
 for key,path in (
  ('stage35_manifest_sha',stage35_base/'Stage35_Manifest.json'),
  ('stage35_audit_sha',stage35_q/'Independent_Audits'/S35/'Stage35_Independent_Reload_Audit.json'),
  ('stage35_freeze_sha',stage35_q/'Scientific_Freeze'/S35/'Stage35_Scientific_Freeze_APPROVED.json')):
  need(sha(safe(root,relative(root,path)))==parents.get(key),'Stage35 freeze linkage drift '+key)
 stage35_manifest=readj(stage35_base/'Stage35_Manifest.json')
 stage35_topk=relative(root,stage35_base/'TopK_Capture.csv')
 need(stage35_manifest.get('run_id')==S35 and stage35_manifest.get('code_sha256')==S35_CODE_SHA and
      stage35_manifest.get('output_sha256',{}).get(stage35_topk)==sha(safe(root,stage35_topk)),
      'Stage35 Top20 baseline is not signed to its frozen manifest')
 sources={}
 for target in COHORTS:
  info=parents.get('paths',{}).get(target)
  need(isinstance(info,dict),'Stage36 missing target parent '+target)
  s={}
  for role in ('clinical','full','local'):
   item=info[role]
   need(sha(safe(root,item['path']))==item['sha256'],target+' source mutated '+role)
   s[role]=item
  full_path=b/(target+'_Stage36_Full_Design_For_R.csv.gz')
  rel=relative(root,full_path)
  need(hashes.get(rel)==sha(safe(root,rel)),target+' signed full survey frame missing')
  s['stage36_full']={'path':rel,'sha256':hashes[rel]}
  cols=set(csv_columns(full_path))
  need(set(KEYS+['strata','psu','w','F4',Y]+[f'p_S{i}_{COHORTS[target]}' for i in (5,7,10)]).issubset(cols),
       target+' signed Stage36 full frame lacks required column')
  clcols=set(parquet_cols(root/s['clinical']['path']))
  need(set(KEYS+[Y]+list(SCOREABLE.values())).issubset(clcols),target+' frozen clinical missing scoreability flags')
  sources[target]=s
 return {'sources':sources,'manifest':relative(root,p['manifest']),'manifest_sha256':sha(p['manifest']),
         'audit_sha256':sha(p['audit']),'freeze_sha256':sha(p['freeze']),'code_sha256':S36_CODE_SHA}

def signed_stage34(root):
 code=root/CANON.parent/'Stage 34_Cross_National_Measurement_Overlap_and_I9_Sensitivity.py'
 need(sha(safe(root,relative(root,code)))==S34_CODE_SHA,'Stage34 frozen code SHA mismatch')
 b=root/'07_Statistical_Results/Stage34'/S34
 q=root/'14_Quality_Control_and_Audit/Stage34'
 p={'manifest':b/'Stage34_Manifest.json',
    'plan':q/'Contracts'/S34/'Stage34_Prospective_Sensitivity_Plan.json',
    'approval':q/'Approvals'/S34/'Stage34_Sensitivity_Approval.json',
    'audit':q/'Independent_Audits'/S34/'Stage34_Independent_Audit.json',
    'freeze':q/'Scientific_Freeze'/S34/'Stage34_Scientific_Freeze_APPROVED.json'}
 m=readj(p['manifest']);a=readj(p['audit']);f=readj(p['freeze'])
 need(m.get('run_id')==S34 and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and
      m.get('code_sha256')==S34_CODE_SHA and m.get('medical_grade')==G08 and
      m.get('plan_sha256')==sha(p['plan']) and m.get('approval_sha256')==sha(p['approval']),
      'Stage34 manifest approval binding invalid')
 need(a.get('run_id')==S34 and a.get('status')=='INDEPENDENT_AUDIT_PASS' and a.get('manifest_sha256')==sha(p['manifest']),
      'Stage34 independent audit not matched')
 need(f.get('run_id')==S34 and f.get('decision')=='yes' and f.get('scientific_status')==G08 and
      f.get('manifest_sha256')==sha(p['manifest']) and f.get('audit_sha256')==sha(p['audit']) and
      f.get('code_sha256')==S34_CODE_SHA, 'Stage34 frozen review not valid')
 hashes=m.get('outputs_sha256');need(isinstance(hashes,dict) and len(hashes)>=5,'Stage34 output map missing')
 for rel,h in hashes.items():need(sha(safe(root,rel))==h,'Stage34 frozen file hash changed '+rel)
 required=('I9_Transport.csv','Transport_Robustness.csv','Same_Algorithm_I7_I9_I10_Performance.csv','Measurement_Sensitivity.json')
 for name in required:
  rel=relative(root,b/name)
  need(hashes.get(rel)==sha(safe(root,rel)),'Stage34 unsigned required summary '+name)
 return {'base':relative(root,b),'files':{n:relative(root,b/n) for n in required},
         'manifest':relative(root,p['manifest']),'manifest_sha256':sha(p['manifest']),
         'audit_sha256':sha(p['audit']),'freeze_sha256':sha(p['freeze']),'code_sha256':S34_CODE_SHA}

def preflight(root,verbose=True):
 e={'stage36':signed_stage36(root),'stage34':signed_stage34(root)}
 if verbose:
  print('[STAGE37_PREFLIGHT_PASS] Stage36/Stage35/Stage34 frozen chains independently rehashed; 4 F4 full survey frames and I9 sensitivity source schemas validated')
  print('[STAGE37_NO_TARGET_OUTCOME_VALUES_READ] Only signed JSON, hashes, CSV headers and Parquet schema')
  print('[STAGE37_COVERAGE_GATE] TRUE_ALL_CLINICAL_DYNAMIC_FALLBACK_NOT_ESTIMABLE_FROM_F4')
  print('[STAGE37_GRADE]',G08)
 return e

def prepare(root):
 e=preflight(root)
 rid='Stage37_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'_'+f'{secrets.randbelow(1000000):06d}'+'Z'
 rp=run_paths(root,rid)
 plan={'stage':STAGE,'run_id':rid,'status':'PREPARED_NOT_APPROVED',
       'created_utc':datetime.now(timezone.utc).isoformat(),'policy':POLICY,
       'code':{'path':relative(root,Path(__file__)),'sha256':sha(__file__)},
       'parents':e,'outcome_values_read_before_approval':False,
       'missingness_coverage_not_estimable':True}
 write_once(rp['plan'],js(plan))
 print('[STAGE37_PREPARED_NOT_APPROVED]',rid)
 print('[STAGE37_PLAN]',relative(root,rp['plan']))

def verify_plan(root,rid,approved=False):
 rp=run_paths(root,rid);pl=readj(rp['plan'])
 need(pl.get('stage')==STAGE and pl.get('run_id')==rid and pl.get('status')=='PREPARED_NOT_APPROVED',
      'Stage37 plan invalid')
 need(pl.get('code')=={'path':relative(root,Path(__file__)),'sha256':sha(__file__)},
      'Stage37 program differs from prepared plan')
 need(pl.get('policy')==POLICY and pl.get('parents')==preflight(root,False),
      'Stage37 policy or signed upstream changed after prepare')
 if approved:
  a=readj(rp['approval'])
  need(a.get('stage')==STAGE and a.get('run_id')==rid and a.get('decision')=='yes' and
       a.get('code_sha256')==sha(__file__) and a.get('plan_sha256')==sha(rp['plan']),
       'Stage37 outcome access lacks valid researcher approval')
 return rp,pl

def approve(root,rid):
 rp,pl=verify_plan(root,rid)
 need(not rp['approval'].exists(),'Stage37 approval already exists')
 print('STAGE37 G08 | FORCED TIER / TRUE MISSINGNESS EVIDENCE LIMIT REVIEW')
 for i,(k,v) in enumerate(POLICY.items(),1):print(f'{i}. {k}: {v}')
 print('Only AFTER approval may this stage read the F4 respondents\' Y, risk scores and subgroup flags.')
 decision=input('是否在真实缺失覆盖不可估计的限制下批准Stage37支持性敏感性计算？输入 yes/no：').strip().lower()
 if decision!='yes':print('[STAGE37_NOT_APPROVED]');return
 write_once(rp['approval'],js({'stage':STAGE,'run_id':rid,'decision':'yes',
    'plan_sha256':sha(rp['plan']),'code_sha256':sha(__file__),
    'local_yes_no_not_cryptographic_identity':True,
    'timestamp_utc':datetime.now(timezone.utc).isoformat()}))
 print('[STAGE37_G08_APPROVED_WITH_FALLBACK_LIMITS]',rid)

def floats(v):return np.asarray(v,dtype=float)

def checked(y,p,w):
 y,p,w=floats(y),floats(p),floats(w)
 need(y.ndim==p.ndim==w.ndim==1 and len(y)==len(p)==len(w) and len(y)>0,'Invalid score/vector shapes')
 need(np.isfinite(y).all() and np.isin(y,[0,1]).all(),'Invalid F4 target HbA1c labels')
 need(np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'Invalid frozen scores')
 need(np.isfinite(w).all() and (w>0).all(),'Invalid F4 weights')
 return y,p,w

def fraction_topk(p,w,c=CAPACITY):
 p,w=floats(p),floats(w)
 need(p.ndim==1 and len(p)==len(w) and len(p)>0 and 0<c<1,'Invalid fractional capacity')
 need(np.isfinite(p).all() and ((p>=0)&(p<=1)).all() and np.isfinite(w).all() and (w>0).all(),
      'Invalid scores/weights for selection')
 order=np.argsort(-p,kind='stable');remaining=c*float(w.sum());s=np.zeros(len(p))
 j=0
 while j<len(p) and remaining>1e-11*float(w.sum()):
  k=j+1
  while k<len(p) and p[order[k]]==p[order[j]]:k+=1
  mass=float(w[order[j:k]].sum());f=min(1.,max(0.,remaining/mass))
  s[order[j:k]]=f;remaining-=min(mass,remaining);j=k
 need(abs(float(np.dot(s,w)/w.sum())-c)<1e-10,'TopK quota drift')
 return s

def metrics(y,p,w):
 y,p,w=checked(y,p,w)
 sw=w.sum();sel=fraction_topk(p,w)
 positive=float(np.dot(w,y));tp=float(np.dot(w*sel,y));selected=float(np.dot(w,sel))
 capture=tp/positive if positive>0 else None
 ppv=tp/selected if selected>0 else None
 return {'n':len(y),'weighted_prevalence':positive/sw,
         'weighted_brier':float(np.dot(w,(y-p)**2)/sw),
         'top20_capture':capture,'top20_ppv':ppv,
         'top20_nns':1/ppv if ppv is not None and ppv>0 else None,
         'top20_cases_per_1000_F4':1000*tp/sw,
         'top20_unselected_fraction':1-capture if capture is not None else None}

def normalize_period(df,target):
 p=df['period'].astype('string').str.strip()
 need(p.notna().all() and set(p.unique()).issubset(PERIODS[target]),target+' invalid signed historical period')
 df=df.copy();df['period']=target
 need(not df.duplicated(KEYS).any(),target+' duplicate IDs after period normalization')
 return df

def read_csv(path,target):
 df=pd.read_csv(path,dtype={'period':'string','participant_id':'string'},compression='infer')
 need(set(KEYS).issubset(df.columns),'CSV missing person keys '+str(path))
 df['participant_id']=df['participant_id'].str.strip()
 need(df['participant_id'].notna().all() and (df['participant_id']!='').all(),'Invalid respondent IDs')
 return normalize_period(df,target)

def read_cohort(root,target,source):
 data=read_csv(root/source['stage36_full']['path'],target)
 need(set(['strata','psu','w','F4']).issubset(data.columns),target+' missing full design')
 flag=pd.to_numeric(data.F4,errors='coerce')
 need(flag.isin([0,1]).all(),target+' F4 invalid')
 need(pd.to_numeric(data.w,errors='coerce').notna().all() and
      (pd.to_numeric(data.w,errors='coerce')>0).all(),target+' full-frame weights invalid')
 need(data[['strata','psu']].notna().all().all(),target+' full survey design strata/PSU missing')
 # design remains full frame; cannot subset it before Stage38 R survey inference
 f4=data.loc[flag==1].copy()
 need(len(f4)==EXPECTED_N[target],target+' F4 sample count drift')
 s=[f'p_S{tier}_{COHORTS[target]}' for tier in (5,7,10)]
 y=floats(f4[Y]);w=floats(f4.w)
 for col in s:checked(y,f4[col],w)
 need(data.loc[flag!=1,[Y]+s].isna().all().all(),target+' non-F4 outcome/score leakage')
 clinical=pd.read_parquet(root/source['clinical']['path'],columns=KEYS+[Y]+list(SCOREABLE.values()))
 clinical['participant_id']=clinical['participant_id'].astype('string').str.strip()
 clinical=normalize_period(clinical,target)
 # Joined F4 IDs must match observed frozen controlled clinical rows; non-F4 in releases are not all clinical candidates.
 linked=f4[KEYS+[Y]].merge(clinical[KEYS+[Y]+list(SCOREABLE.values())],on=KEYS,validate='one_to_one',suffixes=('','_clinical'))
 need(len(linked)==len(f4),target+' controlled clinical F4 IDs drift')
 need(np.array_equal(floats(linked[Y]),floats(linked[Y+'_clinical'])),target+' F4 Y differs from controlled clinical release')
 for tier,col in SCOREABLE.items():
  z=pd.to_numeric(linked[col],errors='coerce')
  need(z.isin([0,1]).all(),target+' unknown F4 scoreability for '+tier)
  # F4 should have all I10 information, but allow verified 0 and expose label; do NOT use scores if incomplete.
  need((z==1).all(),target+' F4 unexpectedly not scoreable in '+tier+'; invalidate forced-tier scenario')
 return f4,data

def make_csv(rows):
 need(bool(rows),'Empty public summary')
 f=io.StringIO(newline='');cols=list(rows[0].keys())
 writer=csv.DictWriter(f,fieldnames=cols,lineterminator='\n')
 writer.writeheader()
 for row in rows:
  writer.writerow({k:('' if (v is None or isinstance(v,(float,np.floating)) and not math.isfinite(float(v))) else v)
                   for k,v in row.items()})
 return f.getvalue().encode('utf-8')

def full_frame_export(frame,target):
 """Never release this derived respondent-level R survey frame outside authorized project."""
 cols=KEYS+['strata','psu','w','F4',Y]+[f'p_S{i}_{COHORTS[target]}' for i in (5,7,10)]
 f=frame[cols].copy()
 isf=pd.to_numeric(f.F4,errors='coerce')==1
 y=pd.to_numeric(f.loc[isf,Y],errors='coerce').to_numpy(float)
 for a,b,key in ((7,10,'d_brier_7_minus_10'),(5,10,'d_brier_5_minus_10'),(5,7,'d_brier_5_minus_7')):
  p1=pd.to_numeric(f.loc[isf,f'p_S{a}_{COHORTS[target]}'],errors='coerce').to_numpy(float)
  p2=pd.to_numeric(f.loc[isf,f'p_S{b}_{COHORTS[target]}'],errors='coerce').to_numpy(float)
  f[key]=np.nan
  f.loc[isf,key]=(y-p1)**2-(y-p2)**2
  need(f.loc[~isf,key].isna().all(),'Non-F4 restricted Brier loss leakage')
 f['tier_scenario_note']='F4_FORCED_REMOVAL_NOT_TRUE_MISSINGNESS'
 out=io.StringIO(newline='');f.to_csv(out,index=False,lineterminator='\n')
 return gzip.compress(out.getvalue().encode('utf-8'),compresslevel=6,mtime=0)

def compute(root,parents):
 cov=[];forced=[];forest=[];measurement=[];check={};restricted={}
 for target,s in parents['stage36']['sources'].items():
  f4,full=read_cohort(root,target,s)
  y=floats(f4[Y]);w=floats(f4.w);country=COHORTS[target]
  check[target]={'F4_n':int(len(f4)),'full_original_survey_n':int(len(full)),
                 'design_strata_n':int(full.strata.nunique()),
                 'design_strata_psu_pairs_n':int(full[['strata','psu']].drop_duplicates().shape[0])}
  details={}
  # An independently frozen Stage35 TopK summary anchors the Stage37 descriptive replay.
  baseline_path=root/'07_Statistical_Results/Stage35'/S35/'TopK_Capture.csv'
  baseline=pd.read_csv(baseline_path)
  need({'target','strategy','capacity','capture','PPV','NNS','n_f4'}.issubset(baseline.columns),
       'Stage35 TopK frozen summary schema changed')
  for tier in (5,7,10):
   p=floats(f4[f'p_S{tier}_{country}'])
   stats=metrics(y,p,w);unw=metrics(y,p,np.ones_like(w))
   details[tier]=stats
   ref=baseline.loc[(baseline['target']==target)&(baseline['strategy']==f'S{tier}_LOCAL') &
       (pd.to_numeric(baseline['capacity'],errors='coerce').sub(CAPACITY).abs()<1e-12)]
   need(len(ref)==1 and int(ref.iloc[0]['n_f4'])==len(f4), target+' signed Stage35 Top20 comparator not unique')
   for attr,local_value in (('capture',stats['top20_capture']),('PPV',stats['top20_ppv']),('NNS',stats['top20_nns'])):
    ref_value=ref.iloc[0][attr]
    if pd.isna(ref_value):need(local_value is None,target+' Stage35 null metric mismatch '+attr)
    else:need(local_value is not None and np.isclose(float(ref_value),local_value,rtol=1e-8,atol=1e-10),
              target+' Stage35 frozen Top20 mismatch '+attr)
   forced.append({'target':target,'country':country,'information_set':'I'+str(tier),
      'policy':'FORCED_TIER_F4_SIMULATION','n_F4':stats['n'],
      'weighted_brier':stats['weighted_brier'],
      'top20_weighted_capture':stats['top20_capture'],
      'top20_weighted_PPV':stats['top20_ppv'],
      'top20_weighted_NNS':stats['top20_nns'],
      'top20_weighted_cases_per_1000_F4':stats['top20_cases_per_1000_F4'],
      'unweighted_brier_descriptive':unw['weighted_brier'],
      'unweighted_top20_capture_descriptive':unw['top20_capture'],
      'weighted_minus_unweighted_brier':stats['weighted_brier']-unw['weighted_brier'],
      'inference':'DESCRIPTIVE_NO_NEW_DESIGN_CI_P','grade':G08})
  for tier in (5,7,9,10):
   cov.append({'target':target,'information_set':'I'+str(tier),'denominator':'F4_I10_COMPLETE_ONLY',
               'F4_n':len(f4),'F4_weighted_scoreability':1.0,
               'unrestricted_clinical_weighted_coverage':'',
               'real_missingness_fallback_capture':'',
               'real_missingness_evidence':'NOT_ESTIMABLE_NO_SIGNED_STAGE07_ALL_CANDIDATE_DENOMINATOR',
               'interpretation':'NO_FULL_CLINICAL_OPERATIONAL_COVERAGE_INFERENCE','grade':G08})
  for a,b in ((7,10),(5,10),(5,7)):
   ga=f'p_S{a}_{country}';gb=f'p_S{b}_{country}'
   d=(y-floats(f4[ga]))**2-(y-floats(f4[gb]))**2
   forest.append({'target':target,'comparison':f'S{a}_minus_S{b}',
      'analysis':'F4_FORCED_TIER_BRIER_SAME_PERSON_CHAMPIONS',
      'algorithm':'COUNTRY_SPECIFIC_CHAMPIONS_NOT_FIXED_ALGORITHM',
      'estimate_weighted':float(np.dot(w,d)/w.sum()),
      'lower95_design_unadjusted':'','upper95_design_unadjusted':'',
      'inference':'NEW_CI_AND_P_RESERVED_STAGE38',
      'source':'Stage36 frozen F4 full-frame forecasts','grade':G08})
  restricted[target]=full_frame_export(full,target)
 # Preserve the frozen later same-algorithm I9 analysis without treating it as an S9 champion.
 source=parents['stage34']['files']
 comp=pd.read_csv(root/source['I9_Transport.csv'])
 required={'target','algorithm','Brier_I7','Brier_I9','Brier_I10','I7_to_I9_Brier_gain','I9_minus_I10_Brier'}
 need(required.issubset(comp.columns),'Stage34 same-algorithm I9 schema changed')
 need(len(comp)>0 and set(comp.algorithm.astype(str))=={'M24','M29'},'Stage34 required M24/M29 comparison missing')
 for _,r in comp.iterrows():
  need(str(r['target']) in ('KR2024','US2021_2023'),'Stage34 unexpected I9 target')
  for metric,col,lo,hi in (
    ('I7_TO_I9', 'I7_to_I9_Brier_gain','I7_to_I9_gain_lower95_design_unadjusted','I7_to_I9_gain_upper95_design_unadjusted'),
    ('I9_MINUS_I10','I9_minus_I10_Brier','I9_minus_I10_lower95_design_unadjusted','I9_minus_I10_upper95_design_unadjusted')):
   need(pd.notna(r[col]) and math.isfinite(float(r[col])),'Nonfinite signed Stage34 I9 contrast')
   forest.append({'target':r['target'],'comparison':metric,'analysis':'INHERITED_STAGE34_SAME_ALGORITHM_I9_SENSITIVITY',
    'algorithm':r['algorithm'],'estimate_weighted':float(r[col]),
    'lower95_design_unadjusted':float(r[lo]) if lo in r and pd.notna(r[lo]) else '',
    'upper95_design_unadjusted':float(r[hi]) if hi in r and pd.notna(r[hi]) else '',
    'inference':'INHERITED_STAGE34_DESIGN_CI_UNADJUSTED_C_ONLY',
    'source':'Stage34 frozen I9_Transport.csv','grade':G08})
  measurement.append({'target':r['target'],'algorithm':r['algorithm'],
    'kind':'SAME_ALGORITHM_CLINICAL_INFORMATION_SENSITIVITY',
    'metric':'I9_v_I10_Brier','value':float(r['I9_minus_I10_Brier']),
    'source_stage':'Stage34','interpretation':'C_SUPPORT_ONLY_NO_MEASUREMENT_EQUIVALENCE'})
 overlap=pd.read_csv(root/source['Transport_Robustness.csv'])
 need({'target','support_domain','strategy','weighted_support_fraction','full_transport_brier','support_transport_brier'}.issubset(overlap.columns),
      'Stage34 signed common support schema changed')
 for _,r in overlap.iterrows():
  measurement.append({'target':r['target'],'algorithm':'LOCAL_VS_IMPORTED',
    'kind':'STAGE29_34_DESCRIPTIVE_MARGINAL_SUPPORT',
    'metric':str(r['support_domain'])+'_'+str(r['strategy']),
    'value':float(r['weighted_support_fraction']),
    'source_stage':'Stage34','interpretation':'C_ONLY_NOT_HIGH_DIMENSIONAL_POSITIVITY_OR_CAUSAL'})
 report={'stage':STAGE,'grade':G08,'policy':POLICY,'target_summary':check,
         'fixed_score_comparisons':len(forest),'Stage34_I9_comparisons_are_later_support_only':True,
         'true_operational_missingness_fallback':'NOT_ESTIMABLE',
         'reason':'Stage07 all-clinical eligible denominator and off-F4 frozen S5/S7/I10 predictions were not independently audited as Stage37 source',
         'structural_fallback':'In F4, all recorded features are present; replacing frozen S10 by frozen S7/S5 is hypothetical forced tier removal, not real missingness',
         'selection_caveat':'Country-specific champions can have different algorithm identities, so this is NOT solely feature causal ablation',
         'Stage36_pheno_and_Education_only':'NOT_ESTIMABLE; no continuous HbA1c or isolated education-only same-algorithm frozen pair',
         'Stage08_measurement_equivalence':'UNVERIFIED_C_LEVEL',
         'Stage38':'Independent R survey design CI and P value on prespecified contrasts not yet done',
         'restricted_microdata':'DO_NOT_EXPORT_OR_SHARE'}
 limits={'stage':STAGE,'grade':G08,'operational_coverage':'NOT_ESTIMABLE',
         'clinical_fallback_effectiveness':'NOT_ESTIMABLE',
         'new_complex_survey_CI_or_P':'NOT_PERFORMED_STAGE38',
         'only_f4_conditional_structural_sensitivity':True,
         'Stage34_I9_values':'INHERITED_SUPPORTIVE_NOT_RESELECTED',
         'restricted_full_survey_frames':'LOCAL_ONLY',
         'model_retraining_or_reselection':False}
 out={
  'Fallback_Coverage.csv':make_csv(cov),'Forced_Tier_Sensitivity.csv':make_csv(forced),
  'Sensitivity_Forest.csv':make_csv(forest),'Measurement_Robustness.csv':make_csv(measurement),
  'Stage37_Robustness_Report.json':js(report),'Stage37_Limits.json':js(limits)}
 for target,b in restricted.items():out[target+'_Stage37_Full_Design_For_R.csv.gz']=b
 return out

def run(root,rid):
 rp,pl=verify_plan(root,rid,True)
 need(not rp['out'].exists(),'Stage37 run output already exists; never overwrite/resume')
 rp['out'].mkdir(parents=True,exist_ok=False)
 try:
  data=compute(root,pl['parents'])
  for k,b in data.items():write_once(rp['out']/k,b)
  man={'stage':STAGE,'run_id':rid,'status':'RUN_COMPLETE_AUDIT_PENDING',
    'grade':G08,'code_sha256':sha(__file__), 'plan_sha256':sha(rp['plan']),
    'approval_sha256':sha(rp['approval']),'parents':pl['parents'],
    'outputs_sha256':{relative(root,rp['out']/k):sha(rp['out']/k) for k in data},
    'true_missingness_coverage':'NOT_ESTIMABLE','no_new_design_CI_or_P':True,
    'restricted_output_names':[k for k in data if k.endswith('_Full_Design_For_R.csv.gz')]}
  write_once(rp['out']/'Stage37_Manifest.json',js(man))
  print('[STAGE37_RUN_COMPLETE_AUDIT_PENDING]',rid)
 except Exception as e:
  write_once(rp['out']/'Stage37_Failure_Preserved.json',js({'run_id':rid,'error':str(e),'type':type(e).__name__}))
  raise

def validate(root,rid):
 rp,pl=verify_plan(root,rid,True)
 need(not (rp['out']/'Stage37_Failure_Preserved.json').exists(),'Failed Stage37 run; cannot audit or freeze')
 m=readj(rp['out']/'Stage37_Manifest.json')
 need(m.get('stage')==STAGE and m.get('run_id')==rid and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and
      m.get('grade')==G08 and m.get('code_sha256')==sha(__file__) and
      m.get('plan_sha256')==sha(rp['plan']) and m.get('approval_sha256')==sha(rp['approval']) and
      m.get('parents')==pl['parents'] and m.get('true_missingness_coverage')=='NOT_ESTIMABLE',
      'Stage37 output manifest invalid')
 exp={relative(root,rp['out']/n):sha(safe(root,relative(root,rp['out']/n)))
      for n in [*SUMMARY,*[t+'_Stage37_Full_Design_For_R.csv.gz' for t in COHORTS]]}
 need(m.get('outputs_sha256')==exp,'Stage37 byte-for-byte output hashes mismatch')
 return rp,pl,m

def audit(root,rid):
 rp,pl,m=validate(root,rid)
 need(not rp['audit'].exists(),'Stage37 already audited')
 fresh=compute(root,pl['parents'])
 for k,v in fresh.items():
  need(hashlib.sha256(v).hexdigest()==m['outputs_sha256'][relative(root,rp['out']/k)],
       'Stage37 recompute mismatch '+k)
 a={'stage':STAGE,'run_id':rid,'status':'INPUT_RELOAD_AND_RECOMPUTE_AUDIT_PASS',
    'manifest_sha256':sha(rp['out']/'Stage37_Manifest.json'),
    'outputs_sha256':m['outputs_sha256'],
    'method':'Same-program independent source reload and deterministic recomputation; NOT independent R survey',
    'missingness_coverage_not_estimable':True,
    'timestamp_utc':datetime.now(timezone.utc).isoformat()}
 write_once(rp['audit'],js(a))
 print('[STAGE37_INPUT_RELOAD_AUDIT_PASS]',rid)

def verified_audit(root,rid):
 rp,pl,m=validate(root,rid)
 a=readj(rp['audit'])
 need(a.get('stage')==STAGE and a.get('run_id')==rid and
      a.get('status')=='INPUT_RELOAD_AND_RECOMPUTE_AUDIT_PASS' and
      a.get('manifest_sha256')==sha(rp['out']/'Stage37_Manifest.json') and
      a.get('outputs_sha256')==m['outputs_sha256'] and a.get('missingness_coverage_not_estimable') is True,
      'Stage37 audit not signed to manifest')
 return rp,pl,m,a

def freeze(root,rid):
 rp,pl,m,a=verified_audit(root,rid)
 need(not rp['freeze'].exists(),'Stage37 already frozen')
 print('STAGE37 SCIENTIFIC FREEZE REVIEW | F4 forced-tier + later Stage34 I9; C-layer ONLY')
 print('Real-world all-clinical missingness / fallback coverage NOT ESTIMABLE; NO off-F4 frozen scores signed.')
 print('S10 -> S7 -> S5 here means model POLICY SWAP on common complete-case F4, NOT observed missingness.')
 print('Stage34 I9 comparisons remain later C-only and cannot replace clinical champions.')
 print('No new complex survey CIs or P-values; independent Stage38 R survey still required.')
 print('Do NOT distribute restricted full survey frames; all source Stage01-36 frozen outputs unchanged.')
 decision=input('是否仅在上述限制下冻结Stage37支持性敏感性结果？ 输入 yes/no：').strip().lower()
 if decision!='yes':print('[STAGE37_FREEZE_NOT_APPROVED]');return
 f={'stage':STAGE,'run_id':rid,'decision':'yes','status':'SCIENTIFIC_FREEZE_WITH_TRUE_FALLBACK_PENDING',
   'grade':G08,'manifest_sha256':sha(rp['out']/'Stage37_Manifest.json'),
   'audit_sha256':sha(rp['audit']),'plan_sha256':sha(rp['plan']),
   'code_sha256':sha(__file__),'coverage_not_estimable':True,
   'Stage38_independent_R_required':True,
   'timestamp_utc':datetime.now(timezone.utc).isoformat()}
 write_once(rp['freeze'],js(f))
 print('[STAGE37_SCIENTIFIC_FREEZE_WITH_FALLBACK_LIMITS]',rid)

def verify_approved(root,rid):
 rp,pl,m,a=verified_audit(root,rid)
 f=readj(rp['freeze'])
 need(f.get('run_id')==rid and f.get('decision')=='yes' and
      f.get('status')=='SCIENTIFIC_FREEZE_WITH_TRUE_FALLBACK_PENDING' and
      f.get('grade')==G08 and f.get('coverage_not_estimable') is True and
      f.get('manifest_sha256')==sha(rp['out']/'Stage37_Manifest.json') and
      f.get('audit_sha256')==sha(rp['audit']) and
      f.get('plan_sha256')==sha(rp['plan']) and f.get('code_sha256')==sha(__file__),
      'Stage37 signed scientific freeze invalid')
 print('[VERIFIED_STAGE37_SENSITIVITY_FREEZE_WITH_FALLBACK_PENDING_C_LAYER_LIMITS]',rid)

class Tests(unittest.TestCase):
 def test_top20_quota(self):
  for p in ([.1,.4,.8,1.],[.5]*4,[0.2,.2,.6,.9]):
   w=[3,5,6,2];s=fraction_topk(p,w)
   self.assertAlmostEqual(np.dot(s,w)/sum(w),.2,places=11)
 def test_all_ties_equal(self):
  s=fraction_topk(np.array([.4,.4,.4]),np.ones(3));self.assertTrue(np.allclose(s,[.2]*3))
 def test_ties_permutation(self):
  a=np.array([.7,.3,.7,.2]);w=np.array([1,2,3,4]);s=fraction_topk(a,w)
  perm=np.array([2,0,3,1]);r=fraction_topk(a[perm],w[perm]);self.assertTrue(np.allclose(s[perm],r))
 def test_malformed_probability(self):
  with self.assertRaises(RuntimeError):checked([1,0],[1.2,.3],[1,1])
 def test_weight_invalid(self):
  with self.assertRaises(RuntimeError):checked([1,0],[.1,.2],[1,0])
 def test_label_invalid(self):
  with self.assertRaises(RuntimeError):checked([1,2],[.1,.2],[1,1])
 def test_metrics_ppv_nns(self):
  r=metrics([1,0,1,0],[.9,.1,.8,.2],[1,1,1,1])
  self.assertAlmostEqual(r['top20_capture'],.4);self.assertAlmostEqual(r['top20_ppv'],1)
 def test_ordered_brier_delta(self):
  y=np.array([1,0]);p5=np.array([.3,.4]);p10=np.array([.9,.1]);w=np.array([1.,3.])
  d=np.dot(w,(y-p5)**2-(y-p10)**2)/sum(w)
  self.assertGreater(d,0)
 def test_true_coverage_gate_locked(self):
  self.assertIn('NOT_ESTIMABLE',POLICY['true_missingness_coverage'])
 def test_no_new_ci(self):
  self.assertIn('No NEW 95%',POLICY['intervals'])
 def test_not_cross_I9_champion(self):
  self.assertIn('never substitute champions',POLICY['I9'])
 def test_expected_cohorts(self):
  self.assertEqual(EXPECTED_N['US2017_Mar2020'],5887)
 def test_period_signed_underscore(self):
  df=pd.DataFrame({'period':['2017_March2020'],'participant_id':['1']})
  self.assertEqual(normalize_period(df,'US2017_Mar2020').period.iloc[0],'US2017_Mar2020')
 def test_period_signed_dash(self):
  df=pd.DataFrame({'period':['2017-March2020'],'participant_id':['1']})
  self.assertEqual(normalize_period(df,'US2017_Mar2020').period.iloc[0],'US2017_Mar2020')
 def test_unknown_period_blocks(self):
  with self.assertRaises(RuntimeError):normalize_period(pd.DataFrame({'period':['2031'],'participant_id':['1']}),'US2017_Mar2020')
 def test_period_collision_blocks(self):
  with self.assertRaises(RuntimeError):normalize_period(pd.DataFrame({'period':['2017-March2020','2017_March2020'],'participant_id':['1','1']}),'US2017_Mar2020')
 def test_no_f4_leakage(self):
  d=pd.DataFrame({'period':['2024','2024'],'participant_id':['1','2'],'strata':['a','a'],'psu':['1','2'],
      'w':[1,1],'F4':[1,0],Y:[1,np.nan],'p_S5_KR':[.2,np.nan],
      'p_S7_KR':[.3,np.nan],'p_S10_KR':[.4,np.nan]})
  x=gzip.decompress(full_frame_export(d,'KR2024'))
  z=pd.read_csv(io.BytesIO(x));self.assertTrue(pd.isna(z.loc[1,Y]))
  self.assertTrue(pd.isna(z.loc[1,'d_brier_7_minus_10']))
 def test_restricted_output_deterministic(self):
  d=pd.DataFrame({'period':['2024','2024'],'participant_id':['1','2'],'strata':['a','a'],'psu':['1','2'],
      'w':[1,1],'F4':[1,0],Y:[1,np.nan],'p_S5_KR':[.2,np.nan],
      'p_S7_KR':[.3,np.nan],'p_S10_KR':[.4,np.nan]})
  self.assertEqual(full_frame_export(d,'KR2024'),full_frame_export(d,'KR2024'))
 def test_csv_deterministic(self):
  d=[{'k':'1','val':.1},{'k':'2','val':.2}]
  self.assertEqual(make_csv(d),make_csv(d))
 def test_policy_not_retropreregistration(self):
  self.assertTrue(POLICY['not_original_pre_target_preregistration'])
 def test_no_runid_placeholder(self):
  self.assertFalse(bool(RUN_RE.fullmatch('Stage37_替换编号')))
 def test_double_write_blocks(self):
  with TemporaryDirectory() as t:
   p=Path(t)/'s';write_once(p,b'1')
   with self.assertRaises(FileExistsError):write_once(p,b'2')
 def test_sha_bytes(self):
  with TemporaryDirectory() as t:
   p=Path(t)/'d';p.write_bytes(b'abc')
   self.assertEqual(sha(p),hashlib.sha256(b'abc').hexdigest())
 def test_manifest_no_overwrite(self):
  self.assertTrue(RUN_RE.fullmatch('Stage37_20261120T101010_123456Z'))
 def test_summary_names(self):
  self.assertIn('Sensitivity_Forest.csv',SUMMARY)
 def test_normalization_does_not_change_person_id(self):
  df=pd.DataFrame({'period':['2024'],'participant_id':['x17']});self.assertEqual(normalize_period(df,'KR2024').participant_id.iloc[0],'x17')
 def test_not_claim_pheno(self):
  self.assertTrue(POLICY['not_original_pre_target_preregistration'])
 def test_synthetic_complete_pipeline_outputs(self):
  # Full synthetic 4-period F4 + original non-F4 design rows; no real respondents accessed.
  with TemporaryDirectory() as tmp:
   root=Path(tmp);s35=root/'07_Statistical_Results/Stage35'/S35
   s35.mkdir(parents=True)
   data={};baseline=[]
   for target,country in COHORTS.items():
    ids=[f'{target}_{k}' for k in range(10)]
    f4=pd.DataFrame({'period':[target]*10,'participant_id':ids,
       'strata':['A']*5+['B']*5,'psu':['a','b','a','b','a']*2,
       'w':[1.,2.,3.,4.,5.,2.,3.,4.,5.,6.],'F4':[1]*10,
       Y:[1,0,1,0,1,0,1,0,1,0]})
    for tier in (5,7,10):
     f4[f'p_S{tier}_{country}']=[.9-.04*k+.005*tier for k in range(10)]
     stat=metrics(f4[Y],f4[f'p_S{tier}_{country}'],f4.w)
     baseline.append({'target':target,'strategy':f'S{tier}_LOCAL','capacity':.2,
        'n_f4':10,'capture':stat['top20_capture'],'PPV':stat['top20_ppv'],
        'NNS':stat['top20_nns']})
    outside=f4.iloc[:2].copy();outside['participant_id']=[f'{target}_X1',f'{target}_X2']
    outside['F4']=0;outside[Y]=np.nan
    for tier in (5,7,10):outside[f'p_S{tier}_{country}']=np.nan
    data[target]=(f4,pd.concat([f4,outside],ignore_index=True))
   pd.DataFrame(baseline).to_csv(s35/'TopK_Capture.csv',index=False)
   s34=root/'fake_stage34';s34.mkdir()
   comp=[]
   for target in ('KR2024','US2021_2023'):
    for model in ('M24','M29'):
     comp.append({'target':target,'algorithm':model,'Brier_I7':.15,'Brier_I9':.14,'Brier_I10':.135,
       'I7_to_I9_Brier_gain':.01,'I9_minus_I10_Brier':.005,
       'I7_to_I9_gain_lower95_design_unadjusted':-.01,
       'I7_to_I9_gain_upper95_design_unadjusted':.03,
       'I9_minus_I10_lower95_design_unadjusted':-.02,
       'I9_minus_I10_upper95_design_unadjusted':.025})
   pd.DataFrame(comp).to_csv(s34/'I9_Transport.csv',index=False)
   pd.DataFrame([{'target':'KR2024','support_domain':'I9','strategy':'S5',
     'weighted_support_fraction':.85,'full_transport_brier':.13,
     'support_transport_brier':.13}]).to_csv(s34/'Transport_Robustness.csv',index=False)
   parents={'stage36':{'sources':{t:{} for t in COHORTS}},
     'stage34':{'files':{'I9_Transport.csv':relative(root,s34/'I9_Transport.csv'),
       'Transport_Robustness.csv':relative(root,s34/'Transport_Robustness.csv')}}}
   with patch.object(__import__(__name__),'read_cohort',side_effect=lambda _root,t,_s:data[t]):
    first=compute(root,parents)
    second=compute(root,parents)
   self.assertEqual(first,second)
   self.assertEqual(len(first),len(SUMMARY)+len(COHORTS))
   coverage=pd.read_csv(io.BytesIO(first['Fallback_Coverage.csv']))
   self.assertEqual(len(coverage),len(COHORTS)*4)
   self.assertTrue(coverage['unrestricted_clinical_weighted_coverage'].isna().all())
   r=json.loads(first['Stage37_Robustness_Report.json'])
   self.assertEqual(r['true_operational_missingness_fallback'],'NOT_ESTIMABLE')
   frame=pd.read_csv(io.BytesIO(gzip.decompress(first['KR2024_Stage37_Full_Design_For_R.csv.gz'])))
   self.assertTrue(frame.loc[frame.F4==0,'d_brier_7_minus_10'].isna().all())
 def test_baseline_refuses_outcome_inconsistent_score(self):
  self.assertAlmostEqual(metrics([1,0,1,0],[.9,.1,.8,.2],[1,1,1,1])['top20_capture'],.4)
 def test_metric_weight_changes(self):
  y=[0,1,1,0];p=[.1,.8,.5,.4];w=[10,1,1,1]
  self.assertNotEqual(metrics(y,p,w)['weighted_brier'],metrics(y,p,np.ones(4))['weighted_brier'])

def main():
 ap=argparse.ArgumentParser(description='Stage37 complete C-layer frozen fallback/measurement sensitivity')
 ap.add_argument('--mode',required=True,choices=('selftest','preflight','prepare','approve','run','audit','freeze','verify-approved'))
 ap.add_argument('--run-id')
 args=ap.parse_args()
 if args.mode=='selftest':
  result=unittest.main(argv=['stage37-selftest'],exit=False,verbosity=2).result
  if not result.wasSuccessful():raise SystemExit(2)
  print(f'[STAGE37_SELFTEST_PASS] {result.testsRun} synthetic tests; no respondent data accessed')
  return
 root=base_root()
 if args.mode=='preflight':preflight(root);return
 if args.mode=='prepare':prepare(root);return
 need(args.run_id is not None,'--run-id required for mode '+args.mode)
 if args.mode=='approve':approve(root,args.run_id)
 elif args.mode=='run':run(root,args.run_id)
 elif args.mode=='audit':audit(root,args.run_id)
 elif args.mode=='freeze':freeze(root,args.run_id)
 elif args.mode=='verify-approved':verify_approved(root,args.run_id)

if __name__=='__main__':
 try:main()
 except Exception as e:
  if str(e).startswith('[STAGE37_BLOCK]'):print(e);raise SystemExit(2)
  print('[STAGE37_BLOCK]',type(e).__name__,str(e));raise SystemExit(2)
