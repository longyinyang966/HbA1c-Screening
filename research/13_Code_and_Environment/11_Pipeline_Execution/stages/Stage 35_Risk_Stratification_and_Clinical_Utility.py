#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage35 G08 | Frozen HbA1c screening policy simulation, signed workflow.

NO new training, selection, calibration or changes to upstream results.
Execution from canonical project stages directory. No respondent outcomes read
before researcher approval. Stage35 is retrospective strategy simulation.
Top-K/DCA design CIs are NOT provided here; independent survey review is required.
"""
from __future__ import annotations
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import os
import re
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

STAGE = 'Stage35'
NAME = 'Stage 35_Risk_Stratification_and_Clinical_Utility.py'
CANON = Path('13_Code_and_Environment/11_Pipeline_Execution/stages') / NAME
RESULT = Path('07_Statistical_Results') / STAGE
QC = Path('14_Quality_Control_and_Audit') / STAGE
REPORT = QC / 'G08_Input_Inspection/Stage35_G08_Metadata_Only_Inspection.json'
REPORT_HASH = 'dab5e81c8e25a6d5fdcca55e335baaf6d0a3b6c17b8e638413b105b465345401'
Y = 'Y_HbA1c_ge_5p7_candidate'
KEYS = ['period','participant_id']
CAPACITIES = (0.10,0.20,0.30,0.40)
DCA_THRESHOLDS = tuple(round(i/100,2) for i in range(5,81,5))
LEVELS = (5,7,10)
GRADE = 'C_SUPPORT_ONLY_WITH_CAVEATS'
RERUN = re.compile(r'Stage35_\d{8}T\d{6}_\d{6}Z')
RUNS = {
    'Stage25':'Stage25_20261119T021331_983705Z',
    'Stage26':'Stage26_20261119T043231_137829Z',
    'Stage27':'Stage27_20261119T070147_720747Z',
    'Stage28':'Stage28_20261119T081933_755689Z',
    'Stage29':'Stage29_20261119T124845_152538Z',
    'Stage30':'Stage30_20261119T125510_744747Z',
    'Stage31':'Stage31_20261119T135844_646245Z',
    'Stage32':'Stage32_20261119T142131_210357Z',
    'Stage33':'Stage33_20261119T160045_419235Z',
    'Stage34':'Stage34_20261120T045956_241879Z',
}
TARGETS = {
 'KR2024': ('Stage25','KR2024_Frozen_Predictions.csv.gz','KR2024_Full_Design_Domain_For_R.csv.gz','KR'),
 'US2015_2016': ('Stage26','US2015_2016_Frozen_Predictions.csv.gz','US2015_2016_Full_Design_Domain_For_R.csv.gz','US'),
 'US2017_Mar2020': ('Stage27','US2017_Mar2020_Frozen_Predictions.csv.gz','US2017_Mar2020_Full_Design_Domain_For_R.csv.gz','US'),
 'US2021_2023': ('Stage28','US2021_2023_Frozen_Predictions.csv.gz','US2021_2023_Full_Design_Domain_For_R.csv.gz','US'),
}
EXTRA = {
 'KR2024': ('Stage32','KR2024_F4_Stage32_Paired_Predictions.csv.gz','Stage33','KR2024_M0_M1_M2_Updated_Predictions.csv.gz'),
 'US2021_2023': ('Stage32','US2021_2023_F4_Stage32_Paired_Predictions.csv.gz','Stage33','US2021_2023_M0_M1_M2_Updated_Predictions.csv.gz'),
}
FILES = ('Risk_Stratification.csv','Clinical_Utility.csv','TopK_Capture.csv',
         'DCA_Data.csv','Guideline_Comparison.csv','Coverage_and_Burden.csv',
         'Screening_Comparisons.csv','Stage35_Limits.json')
POLICY = {
 'endpoint':'Concurrent valid HbA1c >=5.7%; not future diabetes risk',
 'capacity_primary':0.20,'capacity_sensitivity':[0.10,0.30,0.40],
 'topk':'exact weighted budget; equal-score entire tie group receives a common fractional inclusion weight; no outcome-based tie breaking',
 'topk_interpretation':'fractional policy mixture, NOT an implementable unique-patient scheduling rule',
 'risk_bins':'weighted deciles, fractional shared ties at bin boundaries',
 'dca_pt':list(DCA_THRESHOLDS),
 'dca':'fixed risk threshold rule; distinct from Top-K capacity; treat-all and treat-none reference',
 'guidelines':'NOT_ESTIMABLE pending versioned implementable ADA, USPSTF and Korean eligibility contract; never simulate invented variables',
 'variance':'All Top-K and DCA tables are DESIGN-DESCRIPTIVE point estimates only; NO CI or P value; Stage38 independent R survey mandatory for publication-grade design inference',
 'grade':GRADE,
 'model_selection':'frozen country-specific champions; no target-based strategy choice',
 'updates':'Stage33 updated predictions in independent target periods only, never update cohorts',
 'primary_analysis_domain':'F4 complete-case sampled HbA1c measured evaluable target; NOT full-clinical coverage',
 'source_period':'US 2017-March2020 special survey cycle evaluated separately',
 'created_after_target_labels_previously_available':True,
}


def need(cond,msg):
 if not cond: raise RuntimeError('[STAGE35_BLOCK] '+msg)
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
 return h.hexdigest()
def jbytes(obj): return (json.dumps(obj,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+'\n').encode('utf-8')
def write_once(p,data):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(data)
def readj(p):
 need(Path(p).is_file(),'Missing JSON '+str(p))
 d=json.loads(Path(p).read_text(encoding='utf-8-sig'))
 need(isinstance(d,dict),'Expected JSON dictionary')
 return d
def safe(root,path):
 root=root.resolve();p=(root/path).resolve()
 need(p.is_relative_to(root),'Unsafe relative source path '+str(path))
 need(p.is_file() and not p.is_symlink(),'Missing/unsafe source '+str(path))
 return p
def rel(root,path):return Path(path).resolve().relative_to(root.resolve()).as_posix()
def root_canonical():
 exe=Path(__file__).resolve()
 for root in exe.parents:
  if (root/CANON).resolve()==exe and (root/'07_Statistical_Results').is_dir(): return root
 raise RuntimeError('[STAGE35_BLOCK] Install and execute only canonical '+str(CANON))
def runpaths(root,rid):
 need(bool(RERUN.fullmatch(rid or '')),'Invalid main run identifier')
 return {'out':root/RESULT/rid,'plan':root/QC/'Contracts'/rid/'Stage35_G08_Prospective_Plan.json',
         'approval':root/QC/'Approvals'/rid/'Stage35_G08_Approval.json',
         'audit':root/QC/'Independent_Audits'/rid/'Stage35_Independent_Reload_Audit.json',
         'freeze':root/QC/'Scientific_Freeze'/rid/'Stage35_Scientific_Freeze_APPROVED.json'}

def load_metadata(root):
 p=safe(root,REPORT)
 need(sha(p)==REPORT_HASH,'G08 inspected metadata bytes differ from reviewed upload; rerun and review inspection')
 d=readj(p)
 need(d.get('no_outcome_values_read') is True and d.get('stage')=='Stage35','Invalid G08 report provenance')
 need(set(RUNS)=={k.split('/')[0] for k in d['stages']},'G08 stage set mismatch')
 for s,rid in RUNS.items():
  k=s if s!='Stage27' else s+'/'+rid
  need(d['stages'][k]['run_id']==rid,'G08 unexpected '+s+' run')
  need(d['stages'][k]['freeze_evidence']['status']=='LINKED','G08 unsigned '+s)
 return d

def frozen_sources(root,meta):
 """Read signed JSON and *rehash every output*; no respondent rows accessed."""
 inventory={};signed={}; checks={}
 for stage,rid in RUNS.items():
  k=stage if stage!='Stage27' else stage+'/'+rid
  info=meta['stages'][k];ev=info['freeze_evidence']
  mm=safe(root,ev['manifest']);aa=safe(root,ev['audit']);ff=safe(root,ev['freeze'])
  need(sha(mm)==ev['manifest_sha256'] and sha(aa)==ev['audit_sha256'] and sha(ff)==ev['freeze_sha256'], stage+' signed chain bytes drift')
  m=readj(mm);a=readj(aa);f=readj(ff)
  need(m.get('run_id')==rid and m.get('stage')==stage,stage+' manifest identity')
  need(str(m.get('status','')).endswith('AUDIT_PENDING'),stage+' manifest status')
  need(a.get('run_id')==rid and a.get('manifest_sha256')==sha(mm),stage+' audit binding')
  need(f.get('run_id')==rid and f.get('decision')=='yes' and f.get('manifest_sha256')==sha(mm) and f.get('audit_sha256')==sha(aa),stage+' freeze binding')
  dig=m.get('outputs_sha256') or m.get('output_sha256')
  need(isinstance(dig,dict) and len(dig)>0,stage+' absent signed output hashes')
  for r,h in dig.items():
   p=safe(root,r)
   need(re.fullmatch('[a-f0-9]{64}',str(h)) is not None and sha(p)==h,stage+' changed signed output: '+r)
  for obj in info['files']:
   need(obj['schema_status']=='OK',stage+' unknown data schema')
   path=obj['path'];p=safe(root,path)
   need(path in dig and sha(p)==dig[path],stage+' source not in frozen manifest: '+path)
   need(p.stat().st_size==obj['bytes'],stage+' data file changed size: '+path)
  signed[stage]=dig
  checks[stage]={'run_id':rid,'manifest':{'path':rel(root,mm),'sha256':sha(mm)},
                 'audit':{'path':rel(root,aa),'sha256':sha(aa)},
                 'freeze':{'path':rel(root,ff),'sha256':sha(ff)},'n_signed_outputs':len(dig)}
  inventory[stage]={x['path'].split('/')[-1]:x for x in info['files']}
 for key in ('score_contract','score_freeze_candidate'):
  x=meta['stage34_scoring'][key];need(x['exists'] and sha(safe(root,x['path']))==x['sha256'],key+' changed')
 return {'signed':signed,'inventory':inventory,'parents':checks}

def member(root,source,stage,name):
 entry=source['inventory'][stage].get(name)
 need(entry is not None,stage+' missing '+name)
 p=safe(root,entry['path'])
 need(source['signed'][stage].get(entry['path'])==sha(p),stage+' unsigned member '+name)
 return p

def headers(path):
 if path.name.endswith('.csv.gz'):
  with gzip.open(path,'rt',encoding='utf-8-sig') as f:return next(csv.reader(f))
 if path.name.endswith('.csv'):
  with path.open('r',encoding='utf-8-sig') as f:return next(csv.reader(f))
 import pyarrow.parquet as pq
 return pq.ParquetFile(path).schema_arrow.names

def source_paths(root,source):
 paths={}
 for target,(stage,pred,frame,country) in TARGETS.items():
  pp=member(root,source,stage,pred);fr=member(root,source,stage,frame)
  pc=set(headers(pp));fc=set(headers(fr))
  need(set(KEYS+[Y,'survey_stratum_key','survey_psu_key']).issubset(pc),target+' local prediction columns')
  need({f'p_S{i}_{country}' for i in LEVELS}.issubset(pc),target+' local probability columns')
  need(set(KEYS+['strata','psu','w','F4']).issubset(fc),target+' full frame columns')
  paths[target]={'local':rel(root,pp),'full':rel(root,fr),'country':country}
 for target,(s,other,ss,updated) in EXTRA.items():
  p=member(root,source,s,other);q=member(root,source,ss,updated)
  need(set(KEYS+[Y,'evaluation_weight']+[f'p_S{i}_'+('US' if target=='KR2024' else 'KR') for i in LEVELS]).issubset(headers(p)),target+' M0 columns')
  need(set(KEYS+[Y,'evaluation_weight']+[f'p_S{i}_{z}' for i in LEVELS for z in ('M0','M1','M2')]).issubset(headers(q)),target+' M1/M2 columns')
  paths[target]['foreign']=rel(root,p);paths[target]['updated']=rel(root,q)
 return paths

def preflight(root,announce=True):
 meta=load_metadata(root);src=frozen_sources(root,meta);paths=source_paths(root,src)
 if announce:
  print('[STAGE35_PREFLIGHT_PASS] 10 signed source stages; 4 local cohorts; 2 M0/M1/M2 cross-country target cohorts; all referenced outputs SHA-256 rehashed')
  print('[STAGE35_NO_OUTCOME_VALUES_READ] JSON, hashes and file headers only')
  print('[STAGE35_GRADE]',GRADE)
  print('[STAGE35_WARNING] Guideline rules and full clinical coverage are NOT independently verified; nonlinear CIs reserved for Stage38')
 return {'parents':src['parents'],'paths':paths,'meta_sha256':REPORT_HASH,'source':src}

def prepare(root):
 e=preflight(root)
 import secrets
 rid='Stage35_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'_'+f'{secrets.randbelow(1_000_000):06d}'+'Z'
 p=runpaths(root,rid)
 plan={'stage':STAGE,'run_id':rid,'status':'PREPARED_NOT_APPROVED','created_utc':datetime.now(timezone.utc).isoformat(),
       'code':{'path':rel(root,Path(__file__)),'sha256':sha(__file__)},
       'inspection_report_sha256':REPORT_HASH,'policy':POLICY,
       'parents':e['parents'],'input_files':{target:{role:{'path':path,'sha256':sha(root/path)} for role,path in ps.items() if role!='country'} for target,ps in e['paths'].items()},
       'target_roles':{t:('PRIMARY_KR2024' if t=='KR2024' else 'SUPPORTIVE_TEMPORAL_US') for t in TARGETS},
       'not_pre_target_label_preregistration':True,'no_target_outcome_values_read_before_approval':True}
 write_once(p['plan'],jbytes(plan))
 print('[STAGE35_PREPARED_NOT_APPROVED]',rid)
 print('[STAGE35_PLAN]',rel(root,p['plan']))

def verify_plan(root,rid,require_approval=False):
 p=runpaths(root,rid);pl=readj(p['plan'])
 need(pl.get('run_id')==rid and pl.get('stage')==STAGE,'Plan identity')
 need(pl.get('code',{}).get('sha256')==sha(__file__) and pl['code']['path']==rel(root,Path(__file__)),'Stage35 code changed after prepare')
 need(pl.get('policy')==POLICY,'Frozen G08 policy not matched')
 e=preflight(root,False)
 need(pl['parents']==e['parents'],'Parent source audit/freeze drift')
 for target,roles in pl['input_files'].items():
  for role,obj in roles.items():
   need(obj['path']==e['paths'][target][role] and sha(safe(root,obj['path']))==obj['sha256'],'Prepared file drift '+target+'/'+role)
 if require_approval:
  a=readj(p['approval'])
  need(a.get('decision')=='yes' and a.get('run_id')==rid and a.get('plan_sha256')==sha(p['plan']) and a.get('code_sha256')==sha(__file__),'Not prospectively approved G08 plan')
 return p,pl,e

def approve(root,rid):
 p,pl,e=verify_plan(root,rid)
 need(not p['approval'].exists(),'Already approved: do not approve again')
 print('STAGE35 G08 | CONCURRENT HbA1c SCREENING STRATEGY | PROSPECTIVE EXECUTION CONTRACT')
 for i,(k,v) in enumerate(POLICY.items(),1):print(f'{i}. {k}: {v}')
 print('Source: 4 local cohorts; 2 paired M0 target cohorts; Stage33 target-only M1/M2; Stage34 context only.')
 print('Main KR2024 target outcome previously exposed in Stage25; no claim of original preregistration.')
 x=input('审批当前预设容量/阈值/统计限制后，才允许读取目标Y。输入 yes/no：').strip().lower()
 if x!='yes':
  print('[STAGE35_NOT_APPROVED]');return
 write_once(p['approval'],jbytes({'stage':STAGE,'run_id':rid,'decision':'yes','status':'G08_APPROVED_WITH_DESCRIPTIVE_LIMITS',
 'plan_sha256':sha(p['plan']),'code_sha256':sha(__file__),'timestamp_utc':datetime.now(timezone.utc).isoformat(),
 'researcher_local_declaration_not_crypto_identity':True}))
 print('[STAGE35_G08_APPROVED_WITH_LIMITS]',rid)

# ---------------------------- Statistical functions ---------------------------
def arr(a):return np.asarray(a,dtype=float)
def wavg(a,w):
 ww=arr(w);v=arr(a);need(np.all(np.isfinite(v)) and np.all(np.isfinite(ww)) and np.all(ww>0),'Bad weighted values');return float(np.dot(v,ww)/ww.sum())
def check_arrays(y,p,w):
 y,p,w=arr(y),arr(p),arr(w)
 need(y.size==p.size==w.size and y.size>0,'Empty/mismatched analysis data')
 need(np.isfinite(y).all() and np.isin(y,[0.,1.]).all(),'Target Y must be observed binary')
 need(np.isfinite(p).all() and np.all((p>=0)&(p<=1)),'Frozen probabilities invalid')
 need(np.isfinite(w).all() and np.all(w>0),'Survey weights invalid')
 return y,p,w

def weighted_capacity(p,w,q):
 """Equal-score ties are treated symmetrically; fractional exactly fills weighted budget."""
 p,w=arr(p),arr(w)
 need(0<q<1 and p.size==w.size and p.size>0,'Invalid capacity inputs')
 need(np.isfinite(p).all() and np.isfinite(w).all() and np.all(w>0),'Invalid score/weight')
 order=np.argsort(-p,kind='stable'); ps=p[order];ws=w[order]
 out=np.zeros(len(p)); budget=float(q*ws.sum());i=0
 while i<len(ps) and budget>1e-12*ws.sum():
  j=i+1
  while j<len(ps) and ps[j]==ps[i]:j+=1
  group=float(ws[i:j].sum());frac=min(1.,max(0.,budget/group))
  out[order[i:j]]=frac;budget-=min(budget,group);i=j
 need(abs(np.dot(out,w)/w.sum()-q)<1e-10,'Capacity quota not exact')
 return out

def weighted_deciles(p,w,n=10):
 # deterministic fractional allocations to bins with symmetric score ties
 return [(np.ones(len(p)) if i==n-1 else weighted_capacity(p,w,(i+1)/n)) - (weighted_capacity(p,w,i/n) if i>0 else np.zeros(len(p))) for i in range(n)]

def topk(y,p,w,q):
 y,p,w=check_arrays(y,p,w);sel=weighted_capacity(p,w,q)
 pos=float(np.dot(w,y));selected=float(np.dot(w,sel));tp=float(np.dot(w,sel*y))
 capture=tp/pos if pos>0 else None
 ppv=tp/selected if selected>0 else None
 return {'capacity':q,'actual_fraction':selected/w.sum(),'capture':capture,'missed':1-capture if capture is not None else None,
         'PPV':ppv,'NNS':1/ppv if ppv is not None and ppv>0 else None,
         'prevalence':pos/w.sum(),'cases_per_1000':1000*tp/w.sum(),
         'weighted_event_fraction':pos/w.sum()}

def dca(y,p,w,threshold):
 y,p,w=check_arrays(y,p,w)
 need(0<threshold<1,'DCA threshold invalid')
 included=(p>=threshold).astype(float)
 return float(np.dot(w,(y*included-(1-y)*included*threshold/(1-threshold)))/w.sum())

def read_prediction(path,cols):
 d=pd.read_csv(path,compression='infer',dtype={'period':'string','participant_id':'string'})
 need(set(cols).issubset(d.columns),'Missing expected data columns '+str(path))
 for k in KEYS:
  need(d[k].notna().all(),'Missing key '+k)
  d[k]=d[k].astype('string').str.strip()
 need(not d.duplicated(KEYS).any(),'Duplicate participant ID/period '+str(path))
 return d

def canonical_period(d, target):
 d=d.copy();raw=d['period'].astype(str).str.strip()
 allowed={
  'KR2024':{'2024','KNHANES_2024'},
  'US2015_2016':{'2015_2016','2015-2016'},
  'US2017_Mar2020':{'2017_Mar2020','2017-Mar2020','2017-2020Mar','2017_2020_03','2017-2020-03','2017-March2020'},
  'US2021_2023':{'2021_2023','2021-2023'},
 }[target]
 need(set(raw.unique()).issubset(allowed),f'Period unknown for {target}: '+','.join(sorted(set(raw.unique()))))
 d['period']=target
 need(not d.duplicated(KEYS).any(),target+' duplicate IDs after historical period normalization')
 return d

def target_data(root,target,ps):
 """Read frozen clinical values ONLY after validated approval."""
 country=ps['country'];d=canonical_period(read_prediction(root/ps['local'],KEYS+[Y]),target)
 wname='evaluation_weight_25' if target=='KR2024' else 'evaluation_weight'
 need(wname in d.columns,'Frozen evaluation weight absent '+target)
 d=d.rename(columns={wname:'w_eval'})
 need('survey_stratum_key' in d and 'survey_psu_key' in d,'Missing survey design codes')
 need(np.isfinite(pd.to_numeric(d['w_eval'],errors='coerce')).all(),'Nonfinite evaluation weights')
 d['w_eval']=pd.to_numeric(d['w_eval'])
 if target in ('KR2024','US2021_2023'):
  imported=canonical_period(read_prediction(root/ps['foreign'],KEYS+[Y]),target)
  usecols=KEYS+[f'p_S{i}_{"US" if country=="KR" else "KR"}' for i in LEVELS]
  need(set(imported[KEYS].itertuples(index=False,name=None))==set(d[KEYS].itertuples(index=False,name=None)),target+' foreign/local people mismatch')
  compare=imported.merge(d[KEYS+[Y,'w_eval']],on=KEYS,validate='one_to_one')
  need(np.allclose(arr(compare[Y+'_x']),arr(compare[Y+'_y']),rtol=0,atol=0),target+' foreign/local Y differs')
  need(np.allclose(arr(compare['evaluation_weight']),arr(compare['w_eval']),rtol=1e-9,atol=1e-8),target+' foreign/local weight differs')
  d=d.merge(imported[usecols],on=KEYS,validate='one_to_one')
  u=canonical_period(read_prediction(root/ps['updated'],KEYS+[Y]),target)
  need(set(u[KEYS].itertuples(index=False,name=None))==set(d[KEYS].itertuples(index=False,name=None)),target+' update target people mismatch')
  compare=u.merge(d[KEYS+[Y,'w_eval']],on=KEYS,validate='one_to_one')
  need(np.allclose(arr(compare[Y+'_x']),arr(compare[Y+'_y']),rtol=0,atol=0),target+' updated Y mismatch')
  need(np.allclose(arr(compare['evaluation_weight']),arr(compare['w_eval']),rtol=1e-9,atol=1e-8),target+' updated weight differs')
  updates=KEYS+[f'p_S{i}_{k}' for i in LEVELS for k in ('M0','M1','M2')]
  d=d.merge(u[updates],on=KEYS,validate='one_to_one')
  for i in LEVELS:
   foreign=f'p_S{i}_{"US" if country=="KR" else "KR"}'
   need(np.allclose(arr(d[foreign]),arr(d[f'p_S{i}_M0']),atol=1e-10,rtol=1e-10),target+' M0 Stage32 / Stage33 mismatch')
 if target=='KR2024':need(len(d)==4369,'KR2024 F4 sample count changed')
 if target=='US2021_2023':need(len(d)==4572,'US2021-2023 F4 sample count changed')
 need(np.isin(pd.to_numeric(d[Y],errors='coerce'),[0,1]).all(),target+' invalid HbA1c label')
 # Verify the legally preserved full survey frame, rather than treating the
 # F4 prediction export as a complete survey design or a population denominator.
 full=canonical_period(read_prediction(root/ps['full'],KEYS+['strata','psu','w','F4']),target)
 f4=pd.to_numeric(full['F4'],errors='coerce')
 need(f4.notna().all() and f4.isin([0,1]).all(),target+' invalid full-frame F4 definition')
 ff=full.loc[f4==1,KEYS+['strata','psu','w']].copy()
 need(len(ff)==len(d),target+' F4 full-frame/sample count disagreement')
 check=d[KEYS+['w_eval','survey_stratum_key','survey_psu_key']].merge(ff,on=KEYS,validate='one_to_one')
 need(len(check)==len(d),target+' F4 full-frame keys disagree')
 need(np.allclose(arr(check.w_eval),arr(check.w),rtol=1e-8,atol=1e-6),target+' evaluation weights differ from frozen full survey frame')
 need((check['survey_stratum_key'].astype(str).str.strip()==check['strata'].astype(str).str.strip()).all(),target+' full-frame stratum disagreement')
 need((check['survey_psu_key'].astype(str).str.strip()==check['psu'].astype(str).str.strip()).all(),target+' full-frame PSU disagreement')
 return d

def computed_tables(root,e):
 results={k:[] for k in FILES if k.endswith('.csv')}
 checks={};target_d={}
 for target,ps in e['paths'].items():
  d=target_data(root,target,ps);target_d[target]=d
  y=arr(d[Y]);w=arr(d.w_eval);country=ps['country']
  need(np.all(np.isfinite(w)) and np.all(w>0),target+' weights invalid')
  checks[target]={'n':len(d),'weighted_prevalence':wavg(y,w),'weight_sum':float(w.sum())}
  score_roles={f'S{i}_LOCAL':f'p_S{i}_{country}' for i in LEVELS}
  if 'foreign' in ps:
   score_roles.update({f'S{i}_FOREIGN_M0':f'p_S{i}_{"US" if country=="KR" else "KR"}' for i in LEVELS})
   for method in ('M1','M2'):
    score_roles.update({f'S{i}_FOREIGN_{method}':f'p_S{i}_{method}' for i in LEVELS})
  top={}
  for strategy,column in score_roles.items():
   prob=arr(d[column]);check_arrays(y,prob,w)
   for b,sel in enumerate(weighted_deciles(prob,w)):
    mass=float(np.dot(w,sel));events=float(np.dot(w,sel*y));risk=float(np.dot(w,sel*prob))
    results['Risk_Stratification.csv'].append({'target':target,'strategy':strategy,'risk_decile_high_to_low':b+1,
      'weighted_fraction':mass/w.sum(),'mean_prediction':risk/mass if mass>0 else None,
      'observed_event_fraction':events/mass if mass>0 else None,'n_f4':len(d),'evidence':'DESCRIPTIVE_NO_CI'})
   for q in CAPACITIES:
    t=topk(y,prob,w,q);top[(strategy,q)]=t
    results['TopK_Capture.csv'].append({'target':target,'strategy':strategy,'n_f4':len(d),**t,
      'baseline_random_expected_capture':q,'delta_capture_vs_random':t['capture']-q if t['capture'] is not None else None,
      'evidence':'DESCRIPTIVE_NO_CI_FRACTIONAL_TIES'})
   for pt in DCA_THRESHOLDS:
    results['DCA_Data.csv'].append({'target':target,'strategy':strategy,'threshold':pt,'net_benefit':dca(y,prob,w,pt),
      'treat_all':wavg(y,w)-(1-wavg(y,w))*pt/(1-pt),'treat_none':0.,'n_f4':len(d),
      'evidence':'DESCRIPTIVE_NO_CI_FIXED_RISK_THRESHOLD'})
  for q in CAPACITIES:
   for i in LEVELS:
    reference=top[(f'S5_LOCAL',q)]
    for role in ('LOCAL','FOREIGN_M0','FOREIGN_M1','FOREIGN_M2'):
     name=f'S{i}_{role}'
     if (name,q) not in top:continue
     t=top[(name,q)]
     delta=(t['capture']-reference['capture']) if t['capture'] is not None and reference['capture'] is not None else None
     results['Screening_Comparisons.csv'].append({'target':target,'strategy':name,'reference':'S5_LOCAL',
       'capacity':q,'delta_capture':delta,'extra_cases_per_1000':(1000*t['prevalence']*delta if delta is not None else None),
       'evidence':'DESCRIPTIVE_PAIRED_NO_CI'})
  results['Clinical_Utility.csv'].append({'target':target,'n_f4':len(d),'weighted_event_prevalence':wavg(y,w),
    'n_local_strategies':3,'n_frozen_foreign_strategies':9 if target in EXTRA else 0,
    'primary_capacity':0.20,'main_scope':'F4_SCORED_EVALUATION_DOMAIN_ONLY',
    'country_specific_design_not_pooled':True,'evidence':'DESCRIPTIVE_NO_CI'})
  # Coverage is not inferred by dividing by available F4-only clinical exports.
  for i,predictors in [(5,5),(7,7),(10,10)]:
   results['Coverage_and_Burden.csv'].append({'target':target,'information_set':'I'+str(i),'n_f4':len(d),
      'required_predictors':predictors,'conditional_f4_scoring_fraction':1.,
      'all_clinical_candidates_scoreable_fraction':None,
      'full_population_denominator_status':'NOT_ESTIMABLE_FROM_G08_METADATA_ONLY',
      'measurement_time_or_cost':'NOT_MEASURED','evidence':'DESCRIPTIVE_WITH_COVERAGE_LIMITS'})
  for guideline in ('USPSTF','ADA','KOREAN_NATIONAL'):
   results['Guideline_Comparison.csv'].append({'target':target,'guideline':guideline,
     'implementation_status':'NOT_EVALUABLE_VERSIONED_RULE_AND_REQUIRED_FIELDS_NOT_VERIFIED',
     'coverage':None,'capture':None,'PPV':None,'NNS':None,'evidence':'NO_GUIDELINE_EFFECT_ESTIMATE'})
 return results,checks

def table_bytes(rows):
 need(rows,'Empty output table')
 buf=io.StringIO(newline='');names=list(rows[0]);cw=csv.DictWriter(buf,fieldnames=names,lineterminator='\n')
 cw.writeheader()
 for row in rows:
  fixed={k:('' if v is None or (isinstance(v,(np.floating,float)) and not math.isfinite(float(v))) else v) for k,v in row.items()}
  cw.writerow(fixed)
 return buf.getvalue().encode('utf-8')

def output_bytes(root,e):
 data,checks=computed_tables(root,e)
 data['Stage35_Limits.json']={'grade':GRADE,'limitations':[
  'No clinical deployment or cost-effectiveness causal inference',
  'TopK fractional tie policy may not correspond to an implementable individual schedule',
  'TopK and DCA design-type confidence intervals deliberately NOT claimed',
  'All-cohort eligibility/scoreability not verified; F4 100% is conditional only',
  'ADA, USPSTF and Korean guideline rules not reconstructed without version and fields',
  'Stage27 special partial period reported independently, not merged with conventional NHANES',
  'Stage33 M1/M2 updates fit on independent update cohorts only; no update cohort validation',
  'Stage34 later I9 is exploratory C-only, not S5/S7/S10 replacement',
  'Not original preregistration before prior Stage25/28 label release'],
  'policy':POLICY,'target_checks':checks}
 return {k:(jbytes(v) if k.endswith('.json') else table_bytes(v)) for k,v in data.items()}

def run(root,rid):
 p,pl,e=verify_plan(root,rid,True)
 need(not p['out'].exists(),'Run output exists; never overwrite or resume as a fresh approval')
 p['out'].mkdir(parents=True)
 try:
  output=output_bytes(root,e)
  for name,b in output.items():write_once(p['out']/name,b)
  manifest={'stage':STAGE,'run_id':rid,'status':'RUN_COMPLETE_AUDIT_PENDING',
            'grade':GRADE,'plan_sha256':sha(p['plan']),'approval_sha256':sha(p['approval']),
            'code_sha256':sha(__file__),'parents':pl['parents'],
            'output_sha256':{rel(root,p['out']/name):sha(p['out']/name) for name in FILES},
            'read_outcome_only_after_approval':True,'no_model_retraining':True}
  write_once(p['out']/'Stage35_Manifest.json',jbytes(manifest))
  print('[STAGE35_RUN_COMPLETE_AUDIT_PENDING]',rid)
 except Exception as ex:
  write_once(p['out']/'Stage35_Failure_Preserved.json',jbytes({'run_id':rid,'failure':str(ex),'type':type(ex).__name__}))
  raise

def audit(root,rid):
 p,pl,e=verify_plan(root,rid,True)
 need(not p['audit'].exists(),'Audit already exists')
 m=readj(p['out']/'Stage35_Manifest.json')
 need(m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and m.get('plan_sha256')==sha(p['plan']) and m.get('approval_sha256')==sha(p['approval']),'Manifest chain broken')
 need(not (p['out']/'Stage35_Failure_Preserved.json').exists(),'Prior run failed')
 expected={rel(root,p['out']/n):sha(p['out']/n) for n in FILES}
 need(m['output_sha256']==expected,'Manifest output tampered')
 independently_reloaded=output_bytes(root,e)
 for name,b in independently_reloaded.items():
  need(hashlib.sha256(b).hexdigest()==expected[rel(root,p['out']/name)],'Reload + recompute mismatch '+name)
 report={'stage':STAGE,'run_id':rid,'status':'RELOAD_AND_RECOMPUTE_AUDIT_PASS',
         'manifest_sha256':sha(p['out']/'Stage35_Manifest.json'),'output_sha256':expected,
         'method':'same-program independent input reload and recomputation, NOT independently written statistical code',
         'limitations':POLICY['variance'],'timestamp_utc':datetime.now(timezone.utc).isoformat()}
 write_once(p['audit'],jbytes(report))
 print('[STAGE35_INDEPENDENT_INPUT_RELOAD_AUDIT_PASS]',rid)

def validate_audit(root,rid):
 p,pl,e=verify_plan(root,rid,True)
 m=readj(p['out']/'Stage35_Manifest.json');a=readj(p['audit'])
 need(m['run_id']==rid and m['status']=='RUN_COMPLETE_AUDIT_PENDING' and m['code_sha256']==sha(__file__),'Manifest identity')
 need(a['status']=='RELOAD_AND_RECOMPUTE_AUDIT_PASS' and a['run_id']==rid and a['manifest_sha256']==sha(p['out']/'Stage35_Manifest.json'),'Audit binding')
 for r,h in m['output_sha256'].items():need(sha(safe(root,r))==h,'Output changed '+r)
 need(a['output_sha256']==m['output_sha256'],'Audited output binding')
 return p,pl,e,m,a

def freeze(root,rid):
 p,pl,e,m,a=validate_audit(root,rid)
 need(not p['freeze'].exists(),'Already frozen')
 print('Stage35 G08 SCIENTIFIC FREEZE | screened F4 target only; design-descriptive outputs')
 print('Validated: local four temporal targets, two independent transfer targets, updated M1/M2 only in independent target populations.')
 print('NO design-type Top-K/DCA confidence intervals; NO implemented ADA/USPSTF/Korean guidelines; coverage beyond F4 unresolved.')
 print('DO NOT publish as operational clinical screening benefit, causal effectiveness or definitive policy superiority.')
 print('Grade '+GRADE+'; original Stage25 main confirmatory analysis unchanged.')
 x=input('是否仅在上述限制下批准Stage35当前描述性结果冻结？ 输入 yes/no：').strip().lower()
 if x!='yes':print('[STAGE35_FREEZE_NOT_APPROVED]');return
 write_once(p['freeze'],jbytes({'stage':STAGE,'run_id':rid,'decision':'yes','status':'STAGE35_SCIENTIFIC_FREEZE_WITH_DESCRIPTIVE_LIMITS',
      'manifest_sha256':sha(p['out']/'Stage35_Manifest.json'),'audit_sha256':sha(p['audit']),
      'plan_sha256':sha(p['plan']),'code_sha256':sha(__file__),'grade':GRADE,
      'not_full_guideline_or_design_ci_completion':True,'timestamp_utc':datetime.now(timezone.utc).isoformat()}))
 print('[STAGE35_SCIENTIFIC_FREEZE_DECLARED_WITH_DESCRIPTIVE_LIMITS]',rid)

def verify_approved(root,rid):
 p,pl,e,m,a=validate_audit(root,rid);f=readj(p['freeze'])
 need(f['status']=='STAGE35_SCIENTIFIC_FREEZE_WITH_DESCRIPTIVE_LIMITS' and f['decision']=='yes' and
      f['run_id']==rid and f['manifest_sha256']==sha(p['out']/'Stage35_Manifest.json') and
      f['audit_sha256']==sha(p['audit']) and f['plan_sha256']==sha(p['plan']) and f['code_sha256']==sha(__file__),
      'Freeze signature mismatch')
 print('[VERIFIED_STAGE35_SCIENTIFIC_FREEZE_WITH_DESCRIPTIVE_LIMITS]',rid)

class Tests(unittest.TestCase):
 def test_fraction_exact(self):
  p=np.array([.9,.9,.8,.6]);w=np.array([4.,1.,2.,3.]);f=weighted_capacity(p,w,.2)
  self.assertAlmostEqual(float(np.dot(f,w)),2);self.assertAlmostEqual(f[0],.4);self.assertAlmostEqual(f[1],.4)
 def test_tie_permutation(self):
  p=np.array([.3,.3,.3,.1]);w=np.array([2,1,3,4.]);x=weighted_capacity(p,w,.3);self.assertTrue(np.allclose(x[:3],[.5]*3))
 def test_outcome_independent_policy(self):
  p=[.9,.3,.5,.1];w=[1,2,3,4];a=weighted_capacity(p,w,.2)
  self.assertTrue(np.array_equal(a,weighted_capacity(p,w,.2)))
 def test_topk_random_reference(self):
  x=topk([1,0,1,0],[.9,.8,.3,.1],[1,1,1,1],.5)
  self.assertAlmostEqual(x['capture'],.5)
 def test_invalid_probs_block(self):
  with self.assertRaises(RuntimeError):topk([1,0],[1.2,.5],[1,1],.5)
 def test_missing_label_blocks(self):
  with self.assertRaises(RuntimeError):topk([1,float('nan')],[.9,.3],[1,1],.5)
 def test_weight_bad_blocks(self):
  with self.assertRaises(RuntimeError):topk([1,0],[.9,.3],[1,-1],.5)
 def test_all_positive(self):
  t=topk([1,1,1,1],[.9,.8,.7,.6],[1]*4,.25)
  self.assertAlmostEqual(t['PPV'],1.0);self.assertAlmostEqual(t['NNS'],1.0)
 def test_all_negative_no_claim(self):
  t=topk([0,0],[.9,.3],[1,1],.5);self.assertIsNone(t['capture']);self.assertIsNone(t['NNS'])
 def test_dca_all(self):
  self.assertAlmostEqual(dca([1,0],[.99,.99],[1,1],.5),0.)
 def test_dca_none(self):
  self.assertAlmostEqual(dca([1,0],[0,0],[1,1],.5),0.)
 def test_risk_bins_sum(self):
  p=np.array([.8,.8,.4,.2]);w=np.array([1,2,3,4.]);bins=weighted_deciles(p,w)
  self.assertEqual(len(bins),10);self.assertTrue(np.allclose(sum(bins),np.ones(4)))
 def test_no_main_preflight_y(self):
  import inspect
  s=inspect.getsource(preflight)+inspect.getsource(frozen_sources)+inspect.getsource(source_paths)
  self.assertNotIn('pd.read_csv(',s)
 def test_policies_prelocked(self):
  self.assertEqual(CAPACITIES,(.1,.2,.3,.4));self.assertEqual(DCA_THRESHOLDS[0],.05)
 def test_report_hash_fixed(self): self.assertEqual(len(REPORT_HASH),64)
 def test_period_alias_collision_blocks(self):
  df=pd.DataFrame({'period':['2024','KNHANES_2024'],'participant_id':['a','a']})
  with self.assertRaises(RuntimeError):canonical_period(df,'KR2024')
 def test_stage27_signed_historical_period_literal(self):
  # Stage27 frozen file uses the literal 2017-March2020; map its period only,
  # never coerce a different US survey cycle into the special partial period.
  d=pd.DataFrame({'period':['2017-March2020','2017-March2020'],
                  'participant_id':['001','002']})
  got=canonical_period(d,'US2017_Mar2020')
  self.assertEqual(got['period'].tolist(),['US2017_Mar2020']*2)
  self.assertEqual(got['participant_id'].tolist(),['001','002'])
 def test_stage27_nearby_unapproved_period_blocks(self):
  for name in ('2017-March2021','2017-March2020-extra','2017-2021','2017_2020'):
   d=pd.DataFrame({'period':[name],'participant_id':['x']})
   with self.subTest(name=name),self.assertRaises(RuntimeError):
    canonical_period(d,'US2017_Mar2020')
 def test_stage27_local_and_full_frame_same_alias(self):
  # End-to-end Stage27 cohort reader with SYNTHETIC predictions, Y, design.
  # This test does not access any real NHANES patient record.
  with TemporaryDirectory() as td:
   root=Path(td)
   local='US2017_Mar2020_Frozen_Predictions.csv.gz'
   full='US2017_Mar2020_Full_Design_Domain_For_R.csv.gz'
   ids=['001','002','003','004']
   pred=pd.DataFrame({'period':['2017-March2020']*4,'participant_id':ids,
      'survey_stratum_key':['stratum_A','stratum_A','stratum_B','stratum_B'],
      'survey_psu_key':['psu1','psu2','psu3','psu4'],
      'evaluation_weight':[1.,2.,3.,4.],Y:[0,1,0,1],
      'p_S5_US':[.1,.3,.6,.7], 'p_S7_US':[.2,.3,.5,.8],
      'p_S10_US':[.2,.4,.6,.9]})
   frame=pd.DataFrame({'period':['2017-March2020']*5,
      'participant_id':ids+['005'],
      'strata':['stratum_A','stratum_A','stratum_B','stratum_B','stratum_C'],
      'psu':['psu1','psu2','psu3','psu4','psu5'],
      'w':[1.,2.,3.,4.,5.],'F4':[1,1,1,1,0]})
   pred.to_csv(root/local,index=False,compression='gzip')
   frame.to_csv(root/full,index=False,compression='gzip')
   scored=target_data(root,'US2017_Mar2020',
      {'country':'US','local':local,'full':full})
   self.assertEqual(len(scored),4)
   self.assertEqual(set(scored['period']),{'US2017_Mar2020'})
   self.assertEqual(float(scored['w_eval'].sum()),10.)
   self.assertEqual(scored[Y].tolist(),[0,1,0,1])
   self.assertEqual(scored['p_S10_US'].tolist(),[.2,.4,.6,.9])
 def test_full_frame_design_gate(self):
  import inspect
  s=inspect.getsource(target_data)
  self.assertIn('F4 full-frame keys disagree',s)
  self.assertIn('full-frame PSU disagreement',s)
 def test_grade_locked(self): self.assertEqual(GRADE,'C_SUPPORT_ONLY_WITH_CAVEATS')
 def test_run_id_validation(self): self.assertTrue(RERUN.fullmatch('Stage35_20261120T050000_000001Z'))
 def test_output_is_deterministic(self):
  x=table_bytes([{'a':1,'b':2.}]);self.assertEqual(x,table_bytes([{'a':1,'b':2.}]))
 def test_same_tie_outcome_invariant(self):
  a=weighted_capacity([.6,.6,.2],[1,1,1],.33);self.assertEqual(a[0],a[1])
 def test_dca_not_topk(self):self.assertTrue('distinct from Top-K' in POLICY['dca'])
 def test_no_target_rescore(self):
  import inspect
  source=inspect.getsource(computed_tables)
  self.assertNotIn('.fit(',source)
 def test_no_ci_claims(self):self.assertIn('NO CI',POLICY['variance'])

def main():
 ap=argparse.ArgumentParser(description='Stage35 G08 frozen screening policy evaluation')
 ap.add_argument('--mode',required=True,choices=['selftest','inspect','preflight','prepare','approve','run','audit','freeze','verify-approved'])
 ap.add_argument('--run-id',default='')
 args=ap.parse_args()
 if args.mode=='selftest':
  suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests);r=unittest.TextTestRunner(verbosity=2).run(suite)
  need(r.wasSuccessful(),'Stage35 synthetic selftest failed');print('[STAGE35_SELFTEST_PASS]',r.testsRun,'synthetic checks');return
 root=root_canonical()
 if args.mode in ('inspect','preflight'):preflight(root);return
 if args.mode=='prepare':prepare(root);return
 need(bool(RERUN.fullmatch(args.run_id or '')),'Missing/invalid run identifier')
 if args.mode=='approve':approve(root,args.run_id)
 elif args.mode=='run':run(root,args.run_id)
 elif args.mode=='audit':audit(root,args.run_id)
 elif args.mode=='freeze':freeze(root,args.run_id)
 elif args.mode=='verify-approved':verify_approved(root,args.run_id)

if __name__=='__main__':
 try:main()
 except Exception as e:
  print(str(e),file=sys.stderr)
  sys.exit(2)
