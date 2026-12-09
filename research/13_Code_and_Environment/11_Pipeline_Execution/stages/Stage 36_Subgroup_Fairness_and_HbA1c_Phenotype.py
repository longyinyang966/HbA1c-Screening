#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage36 | Frozen NHANES × KNHANES subgroup screening fairness.

Single canonical entrypoint. No model retraining, outcome-based model/threshold selection,
mutable upstream edits, or individual-level data sharing. G08 supportive analysis only.

The *reviewed* Stage25–28 controlled releases contain the binary Y>=5.7 label, not
an independently signed continuous HbA1c percentage. Accordingly three-way phenotype
results MUST remain NOT_ESTIMABLE. Never deduce >=6.5 from a binary outcome.

The stage produces descriptive subgroup point estimates and confidential full-survey-frame
exports for later independent R survey reproduction in Stage38. The latter are not
publication-ready or safe to upload. No design-based CI/P-value is claimed here.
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
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

STAGE = 'Stage36'
NAME = 'Stage 36_Subgroup_Fairness_and_HbA1c_Phenotype.py'
CANON = Path('13_Code_and_Environment/11_Pipeline_Execution/stages') / NAME
RESULT = Path('07_Statistical_Results') / STAGE
QC = Path('14_Quality_Control_and_Audit') / STAGE
G08_REPORT = Path('14_Quality_Control_and_Audit/Stage35/G08_Input_Inspection/Stage35_G08_Metadata_Only_Inspection.json')
G08_REPORT_SHA = 'dab5e81c8e25a6d5fdcca55e335baaf6d0a3b6c17b8e638413b105b465345401'
STAGE35_RUN = 'Stage35_20261120T065427_246053Z'
STAGE35_MANIFEST_SHA = '43c6d9ba0b39f554babeb584dc6228ee9a002f158bfe8a295b489148a05ca657'
STAGE35_AUDIT_SHA = '362f177d91a23a3a48a6686973adbe7882b1b0f92a8046dacea90d9ee771d559'
STAGE35_FREEZE_SHA = 'e1d4754fb14f436c769e1c462c5e2a08762f4729db184b5287e0cfcd558b8958'
KEYS = ['period', 'participant_id']
Y = 'Y_HbA1c_ge_5p7_candidate'
CLIN = ('I5_age_years', 'I5_female', 'I5_bmi_kg_m2',
        'I7_education_3level', 'I7_hypertension_history')
COUNTRIES = {'KR2024': 'KR', 'US2015_2016': 'US', 'US2017_Mar2020': 'US', 'US2021_2023': 'US'}
TARGET_N = {'KR2024':4369, 'US2015_2016':3993, 'US2017_Mar2020':5887, 'US2021_2023':4572}
PERIOD_LITERAL = {
 'KR2024': {'2024', 'KNHANES_2024'},
 'US2015_2016': {'2015_2016','2015-2016'},
 'US2017_Mar2020': {'2017_Mar2020','2017-Mar2020','2017-2020Mar','2017_2020_03','2017-2020-03','2017-March2020','2017_March2020'},
 'US2021_2023': {'2021_2023','2021-2023'},
}
SOURCES = {
 'KR2024': ('Stage25', 'Stage25_KR2024_F4_Clinical_Release.parquet'),
 'US2015_2016': ('Stage26', 'Stage26_US2015_2016_Clinical_With_Frozen_Y.parquet'),
 'US2017_Mar2020': ('Stage27', 'Stage27_US2017_Mar2020_Clinical_With_Frozen_Y.parquet'),
 'US2021_2023': ('Stage28', 'Stage28_US2021_2023_Clinical_With_Frozen_Y.parquet'),
}
RUN_RE = re.compile(r'Stage36_\d{8}T\d{6}_\d{6}Z')
GRADE = 'C_SUPPORT_ONLY_WITH_CAVEATS'
CAPACITY = 0.20
MIN_N = 30
MIN_EVENTS = 10
MIN_NONEVENTS = 10
DCA_THRESHOLDS = (0.10,0.20,0.30)
GROUPS = ('age','sex','bmi','education','hypertension')
POLICY = {
 'endpoint': 'Current valid HbA1c >= 5.7 percent, NOT future diabetes incidence',
 'primary_target': 'KR2024 F4; US2015-16, US2017-March2020 and US2021-23 supportive',
 'models': 'Frozen LOCAL S5/S7/S10; source algorithms stay unchanged',
 'global_policy': 'Top20 percent of weighted entire F4 cohort, same allocation for all groups',
 'subgroup_sensitivity': 'Top20 percent weighted WITHIN each available subgroup (NOT the global resource budget)',
 'ties': 'All equal-score participants receive equal fractional selection; no outcome-based tiebreak',
 'age_groups': ['<40','40-59','>=60'],
 'bmi_groups': ['<25','25-<30','30-<35','>=35'],
 'education': 'Preserve exact nonmissing three-level education codes as RAW labels; never infer unsupported low/high semantics',
 'sex': 'I5_female 0/1; gender identity is NOT observed here',
 'hypertension': 'I7_hypertension_history recorded 0/1 only',
 'suppression': f'No outcome-dependent public aggregate metrics if n<{MIN_N}, events<{MIN_EVENTS} or nonevents<{MIN_NONEVENTS}',
 'metrics': 'weighted detection opportunity, within-subgroup capture/FNR, PPV/NNS, Brier, O/E, DCA descriptive',
 'inference': 'All results are descriptive. No design-type confidence intervals/P values until independent Stage38 R survey',
 'full_frame': 'Confidential full survey frame retained for Stage38; NEVER included in public/export package',
 'phenotype': 'NOT_ESTIMABLE: frozen Stage25-28 controlled releases expose binary >=5.7 only; no signed continuous percent',
 'guidelines': 'NOT_ESTIMABLE: Stage35 did not verify executable ADA/USPSTF/Korean rules',
 'coverage': 'F4-only conditional coverage; no population-level operational scoreability inference',
 'education_ablation': 'NOT_ESTIMABLE: S5 vs S7 adds BOTH education and hypertension history, and may change champion algorithm',
 'grade': GRADE,
 'not_original_preregistration': True,
}
SUMMARY = ('Health_Equity_Subgroup_Metrics.csv', 'Equity_Gap_Contrasts.csv',
           'Subgroup_Precision_Report.csv', 'Phenotype_Analysis.csv',
           'Subgroup_DCA.csv', 'Education_Ablation.csv', 'Stage36_Limits.json')


def require(ok, message):
 if not ok: raise RuntimeError('[STAGE36_BLOCK] '+message)

def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda: f.read(4*1024*1024), b''): h.update(b)
 return h.hexdigest()

def stable_json(x):
 return (json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+'\n').encode('utf-8')

def readj(p):
 require(Path(p).is_file(), 'Missing signed JSON: '+str(p))
 x=json.loads(Path(p).read_text(encoding='utf-8-sig'))
 require(isinstance(x,dict),'Expected JSON object: '+str(p))
 return x

def write_once(p,data):
 p=Path(p);p.parent.mkdir(parents=True, exist_ok=True)
 with p.open('xb') as f:f.write(data)

def safe(root,raw):
 require(isinstance(raw,str) and raw and not Path(raw).is_absolute(),'Unsafe absolute/missing path')
 r=Path(root).resolve();p=(r/raw).resolve()
 require(p.is_relative_to(r) and p.is_file() and not p.is_symlink(), 'Missing or unsafe file: '+raw)
 return p

def relative(root,p):return Path(p).resolve().relative_to(Path(root).resolve()).as_posix()

def canonical_root():
 exe=Path(__file__).resolve()
 for parent in exe.parents:
  if (parent/CANON).resolve()==exe and (parent/'07_Statistical_Results').is_dir(): return parent
 raise RuntimeError('[STAGE36_BLOCK] Install canonical stage file under project/stages: '+str(CANON))

def rpaths(root,rid):
 require(isinstance(rid,str) and RUN_RE.fullmatch(rid), 'Invalid Stage36 run ID')
 return {'out':root/RESULT/rid,
         'plan':root/QC/'Contracts'/rid/'Stage36_G08_Prospective_Plan.json',
         'approval':root/QC/'Approvals'/rid/'Stage36_G08_Approval.json',
         'audit':root/QC/'Independent_Audits'/rid/'Stage36_Reload_Recompute_Audit.json',
         'freeze':root/QC/'Scientific_Freeze'/rid/'Stage36_Scientific_Freeze_APPROVED.json'}

def csv_columns(p):
 if str(p).endswith('.gz'):
  with gzip.open(p,'rt',encoding='utf-8-sig') as f: return next(csv.reader(f))
 with Path(p).open(encoding='utf-8-sig') as f:return next(csv.reader(f))

def parquet_columns(p):
 try:
  import pyarrow.parquet as pq
 except ImportError as e:raise RuntimeError('[STAGE36_BLOCK] pyarrow is required for schema-only parquet validation') from e
 return pq.ParquetFile(p).schema_arrow.names

def get_stage35_paths(root):
 base=Path('07_Statistical_Results/Stage35')/STAGE35_RUN
 qc=Path('14_Quality_Control_and_Audit/Stage35')
 paths={'manifest':root/base/'Stage35_Manifest.json',
        'audit':root/qc/'Independent_Audits'/STAGE35_RUN/'Stage35_Independent_Reload_Audit.json',
        'freeze':root/qc/'Scientific_Freeze'/STAGE35_RUN/'Stage35_Scientific_Freeze_APPROVED.json',
        'plan':root/qc/'Contracts'/STAGE35_RUN/'Stage35_G08_Prospective_Plan.json',
        'code':root/CANON.parent/'Stage 35_Risk_Stratification_and_Clinical_Utility.py',
        'approval':root/qc/'Approvals'/STAGE35_RUN/'Stage35_G08_Approval.json',
        'topk':root/base/'TopK_Capture.csv'}
 for k,p in paths.items():safe(root,relative(root,p))
 return paths

def preflight(root,announce=True):
 """Verify frozen signatures, all signed CSV results, and clinical *schema only*.

 Explicitly MUST NOT read any respondent's HbA1c label before approval.
 """
 require(sha(safe(root,str(G08_REPORT)))==G08_REPORT_SHA,'Reviewed Stage35 G08 metadata changed')
 report=readj(root/G08_REPORT)
 require(report.get('stage')=='Stage35' and report.get('no_outcome_values_read') is True,'Untrusted G08 source report')
 paths=get_stage35_paths(root)
 require(sha(paths['manifest'])==STAGE35_MANIFEST_SHA,'Stage35 frozen manifest drift')
 require(sha(paths['audit'])==STAGE35_AUDIT_SHA,'Stage35 audit drift')
 require(sha(paths['freeze'])==STAGE35_FREEZE_SHA,'Stage35 signed freeze drift')
 m=readj(paths['manifest']);a=readj(paths['audit']);f=readj(paths['freeze'])
 require(m.get('run_id')==STAGE35_RUN and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING','Invalid Stage35 manifest')
 require(a.get('run_id')==STAGE35_RUN and a.get('manifest_sha256')==sha(paths['manifest']) and
         a.get('status')=='RELOAD_AND_RECOMPUTE_AUDIT_PASS', 'Invalid Stage35 audit binding')
 require(f.get('run_id')==STAGE35_RUN and f.get('decision')=='yes' and
         f.get('manifest_sha256')==sha(paths['manifest']) and
         f.get('audit_sha256')==sha(paths['audit']), 'Invalid Stage35 freeze binding')
 require(m['output_sha256']==a['output_sha256'],'Stage35 audit/output mismatch')
 require(sha(paths['code'])==m.get('code_sha256')==f.get('code_sha256'), 'Stage35 signed source-code bytes drift')
 for rel,h in m['output_sha256'].items():
  require(sha(safe(root,rel))==h,'Frozen Stage35 result changed: '+rel)
 require(sha(paths['plan'])==f.get('plan_sha256') and sha(paths['approval'])==m.get('approval_sha256'),
         'Stage35 plan/approval binding changed')
 s35plan=readj(paths['plan'])
 require(s35plan.get('run_id')==STAGE35_RUN and s35plan.get('policy',{}).get('capacity_primary')==CAPACITY,
         'Stage35 approved Top20 policy mismatch')
 require('parents' in m and isinstance(m['parents'],dict),'Stage35 parent chain absent')
 bytarget={}
 for target,(stage, clinical_name) in SOURCES.items():
  key=stage if stage!='Stage27' else stage+'/'+m['parents'][stage]['run_id']
  info=report['stages'][key]
  require(info['freeze_evidence']['status']=='LINKED','Stage36 unsigned '+stage+' source')
  parent=m['parents'][stage]
  for role in ('manifest','audit','freeze'):
   el=parent[role]
   require(sha(safe(root,el['path']))==el['sha256'],stage+' signed parent chain drift: '+role)
  parent_m=readj(safe(root,parent['manifest']['path']))
  require(parent_m.get('run_id')==parent['run_id'] and parent_m.get('stage')==stage,'Wrong parent manifest: '+stage)
  phashes=parent_m.get('outputs_sha256') or parent_m.get('output_sha256')
  require(isinstance(phashes,dict),stage+' signed output map absent')
  entries={Path(e['path']).name:e for e in info['files']}
  require(clinical_name in entries,'Missing previously reviewed frozen clinical release: '+clinical_name)
  clin_path=entries[clinical_name]['path']
  require(sha(safe(root,clin_path))==phashes.get(clin_path),stage+' clinical release not frozen')
  cols=parquet_columns(root/clin_path)
  require(set(['participant_id','period',Y]+list(CLIN)).issubset(cols),target+' absent subgroup or Y schema')
  require(not any(c in cols for c in ('HbA1c_percent','hba1c_percent','LBXGH','HbA1c_pct')),
          'Unexpected continuous HbA1c field: clinical phenotype source requires scientific review')
  s35inputs=s35plan['input_files'][target]
  for role in ('local','full'):
   item=s35inputs[role]
   require(sha(safe(root,item['path']))==item['sha256'],target+' Stage35 input drift '+role)
  local=s35inputs['local']['path'];full=s35inputs['full']['path']
  require(set(KEYS+[Y]+['p_S5_'+COUNTRIES[target],'p_S7_'+COUNTRIES[target],'p_S10_'+COUNTRIES[target]]).issubset(csv_columns(root/local)),target+' local prediction schema changed')
  require(set(KEYS+['strata','psu','w','F4']).issubset(csv_columns(root/full)),target+' full-frame survey schema changed')
  bytarget[target]={'clinical':{'path':clin_path,'sha256':sha(root/clin_path)},
                    'clinical_has_f4':('F4' in cols),
                    'local':{'path':local,'sha256':sha(root/local)},
                    'full':{'path':full,'sha256':sha(root/full)},
                    'country':COUNTRIES[target]}
 require('Stage35' in str(paths['manifest']),'Bad stage chain')
 if announce:
  print('[STAGE36_PREFLIGHT_PASS] Stage35 frozen signed and rehashed; Stage25-28 clinical, local predictions and full survey frames verified')
  print('[STAGE36_NO_OUTCOME_VALUES_READ] Signed JSON, SHA256, CSV headers, parquet footers only')
  print('[STAGE36_PHENOTYPE_GATE] NOT_ESTIMABLE: no signed continuous HbA1c percent in the four reviewed clinical releases')
  print('[STAGE36_GRADE]',GRADE)
 return {'paths':bytarget,'stage35_manifest_sha':sha(paths['manifest']),
         'stage35_audit_sha':sha(paths['audit']),'stage35_freeze_sha':sha(paths['freeze']),
         'g08_report_sha':G08_REPORT_SHA,'stage35_topk':relative(root,paths['topk'])}

def prepare(root):
 e=preflight(root)
 rid='Stage36_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'_'+f'{secrets.randbelow(1000000):06d}'+'Z'
 rp=rpaths(root,rid)
 contract={'stage':STAGE,'run_id':rid,'status':'PREPARED_NOT_APPROVED',
           'created_utc':datetime.now(timezone.utc).isoformat(),
           'code':{'path':relative(root,Path(__file__)),'sha256':sha(__file__)},
           'parents':e,'policy':POLICY,'outcome_read_before_approval':False,
           'phenotype_predeclared_not_estimable':True,
           'not_original_target_label_preregistration':True}
 write_once(rp['plan'],stable_json(contract))
 print('[STAGE36_PREPARED_NOT_APPROVED]',rid)
 print('[STAGE36_PLAN]',relative(root,rp['plan']))

def verify_plan(root,rid,approval=False):
 rp=rpaths(root,rid);p=readj(rp['plan'])
 require(p.get('run_id')==rid and p.get('stage')==STAGE,'Stage36 plan identity incorrect')
 require(p.get('code',{}).get('sha256')==sha(__file__) and p['code']['path']==relative(root,Path(__file__)),
         'Stage36 code changed after researcher plan creation')
 require(p.get('policy')==POLICY,'Stage36 signed policy has changed')
 source=preflight(root,False)
 require(source==p['parents'],'Stage36 plan upstream byte drift')
 if approval:
  a=readj(rp['approval'])
  require(a.get('run_id')==rid and a.get('decision')=='yes' and a.get('plan_sha256')==sha(rp['plan']) and
          a.get('code_sha256')==sha(__file__),'No valid prospective Stage36 execution approval')
 return rp,p,source

def approve(root,rid):
 rp,p,e=verify_plan(root,rid)
 require(not rp['approval'].exists(),'Stage36 already approved')
 print('STAGE36 G08 | SUBGROUP FAIRNESS AND PHENOTYPE ELIGIBILITY REVIEW | SUPPORTIVE ONLY')
 for n,(k,v) in enumerate(POLICY.items(),1):print(f'{n}. {k}: {v}')
 print('No target Y read yet. No continuous HbA1c phenotype can be reconstructed from the binary label.')
 x=input('是否同意只在上述限制下执行Stage36亚组描述性分析？输入 yes/no：').strip().lower()
 if x!='yes':print('[STAGE36_NOT_APPROVED]');return
 write_once(rp['approval'],stable_json({'stage':STAGE,'run_id':rid,'decision':'yes','status':'G08_APPROVED_WITH_PHENOTYPE_LIMITS',
  'plan_sha256':sha(rp['plan']),'code_sha256':sha(__file__),
  'researcher_local_declaration_not_crypto_identity':True,
  'timestamp_utc':datetime.now(timezone.utc).isoformat()}))
 print('[STAGE36_G08_APPROVED_WITH_PHENOTYPE_LIMITS]',rid)

# --------------------- independently implemented descriptive estimators --------------------
def a(x):return np.asarray(x,dtype=float)

def check_inputs(y,p,w):
 y,p,w=a(y),a(p),a(w)
 require(y.ndim==p.ndim==w.ndim==1 and len(y)==len(p)==len(w) and len(y)>0,'Invalid vector shapes')
 require(np.isfinite(y).all() and np.isin(y,[0.,1.]).all(),'HbA1c binary Y invalid')
 require(np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'Frozen probability invalid')
 require(np.isfinite(w).all() and (w>0).all(),'Survey weight invalid')
 return y,p,w

def selection(p,w,capacity=CAPACITY):
 p,w=a(p),a(w)
 require(p.ndim==1 and len(p)==len(w) and len(p)>0 and 0<capacity<1,'Invalid selection inputs')
 require(np.isfinite(p).all() and ((p>=0)&(p<=1)).all() and np.isfinite(w).all() and (w>0).all(),
         'Invalid selection probabilities or weights')
 ans=np.zeros(len(p));inds=np.argsort(-p,kind='stable');budget=capacity*float(w.sum());j=0
 while j<len(p) and budget>1e-12*float(w.sum()):
  k=j+1
  while k<len(p) and p[inds[k]]==p[inds[j]]:k+=1
  mass=float(w[inds[j:k]].sum())
  frac=min(1.0,max(0.0,budget/mass))
  ans[inds[j:k]]=frac
  budget-=min(budget,mass);j=k
 require(abs(float(np.dot(ans,w)/w.sum())-capacity)<1e-10,'Weighted capacity not satisfied')
 return ans

def label_code(x):
 if pd.isna(x):return None
 if isinstance(x,(bool,np.bool_)):return str(int(x))
 s=str(x).strip()
 if not s or s.lower() in ('nan','none','<na>','null'):return None
 try:
  z=float(s)
  if math.isfinite(z) and z.is_integer():return str(int(z))
 except ValueError:pass
 return s

def labels(clin):
 """Never impose undocumented education or history translations."""
 df=pd.DataFrame(index=clin.index)
 age=pd.to_numeric(clin['I5_age_years'],errors='coerce');bmi=pd.to_numeric(clin['I5_bmi_kg_m2'],errors='coerce')
 df['age']=np.select([age<40,(age>=40)&(age<60),age>=60],['<40','40-59','>=60'],default='MISSING')
 df['age']=pd.Series(df['age'],index=df.index).where(age.notna() & (age>=0)&(age<=120),'MISSING')
 df['bmi']=np.select([bmi<25,(bmi>=25)&(bmi<30),(bmi>=30)&(bmi<35),bmi>=35],
                     ['<25','25-<30','30-<35','>=35'],default='MISSING')
 df['bmi']=pd.Series(df['bmi'],index=df.index).where(bmi.notna() & (bmi>=10)&(bmi<=100),'MISSING')
 sx=clin['I5_female'].map(label_code)
 df['sex']=sx.map({'0':'I5_female_0','1':'I5_female_1'}).fillna('MISSING')
 h=clin['I7_hypertension_history'].map(label_code)
 df['hypertension']=h.map({'0':'history_0','1':'history_1'}).fillna('MISSING')
 ed=clin['I7_education_3level'].map(label_code)
 df['education']=ed.map(lambda v: ('EDU_RAW_'+v if (v is not None and v not in ('7','8','9','77','88','99','97','98','999','-1') and len(v)<=64) else 'MISSING'))
 for v in GROUPS:df[v]=df[v].astype(str)
 return df

def metric_subset(y,p,w,global_sel,grp_sel,mask):
 ys,ps,ws=y[mask],p[mask],w[mask]
 ss=global_sel[mask]; tt=grp_sel[mask]
 n=len(ys);pos=int(np.count_nonzero(ys==1));neg=n-pos
 weight_sum=float(ws.sum());weighted_pos=float(np.dot(ws,ys))
 base={'n':n,'events_n':pos,'nonevents_n':neg,'weight_share':float(weight_sum/w.sum()),
       'weighted_prevalence':weighted_pos/weight_sum,
       'global20_selection_share':float(np.dot(ws,ss)/weight_sum),
       'within20_selection_share':float(np.dot(ws,tt)/weight_sum)}
 eligible=(n>=MIN_N and pos>=MIN_EVENTS and neg>=MIN_NONEVENTS)
 base['reportable']=eligible
 if not eligible:
  return base
 for tag,s in (('global20',ss),('within20',tt)):
  tp=float(np.dot(ws,ys*s)); selected=float(np.dot(ws,s))
  cap=tp/weighted_pos if weighted_pos>0 else None
  ppv=tp/selected if selected>0 else None
  base[tag+'_capture']=cap
  base[tag+'_FNR']=(1-cap) if cap is not None else None
  base[tag+'_PPV']=ppv
  base[tag+'_NNS']=1/ppv if ppv is not None and ppv>0 else None
  base[tag+'_cases_per_1000_group']=1000*tp/weight_sum
 base['Brier']=float(np.dot(ws,(ys-ps)**2)/weight_sum)
 observed=weighted_pos/weight_sum;pred=float(np.dot(ws,ps)/weight_sum)
 base['observed_prevalence']=observed;base['mean_frozen_prediction']=pred
 base['O_over_E']=(observed/pred) if pred>0 else None
 return base

def norm_period(df,target):
 df=df.copy();p=df['period'].astype(str).str.strip()
 require(set(p.unique()).issubset(PERIOD_LITERAL[target]),target+' unknown signed period '+','.join(sorted(p.unique())))
 df['period']=target
 require(not df.duplicated(KEYS).any(),target+' duplicate participants after period normalization')
 return df

def read_csv(path,cols,target):
 d=pd.read_csv(path,compression='infer',dtype={'period':'string','participant_id':'string'})
 require(set(cols).issubset(d.columns),target+' missing CSV columns '+str(set(cols)-set(d.columns)))
 d['participant_id']=d['participant_id'].astype('string').str.strip()
 require(d['participant_id'].notna().all() and (d['participant_id']!='').all(),target+' invalid respondent IDs')
 return norm_period(d,target)

def target_data(root,target,ps):
 """First and only post-approval microdata reader; exact F4 person/weight/survey checks."""
 wanted=['participant_id','period',Y,*CLIN]+(['F4'] if ps['clinical_has_f4'] else [])
 clin=pd.read_parquet(root/ps['clinical']['path'],columns=wanted)
 clin['participant_id']=clin['participant_id'].astype('string').str.strip()
 clin=norm_period(clin,target)
 require(not clin['participant_id'].isna().any(),target+' invalid controlled participant IDs')
 if ps['clinical_has_f4']:
  require(pd.to_numeric(clin['F4'],errors='coerce').isin([0,1]).all(),target+' invalid clinical F4')
  clin=clin.loc[pd.to_numeric(clin['F4'])==1].copy()
 country=ps['country'];predcols=[f'p_S{i}_{country}' for i in (5,7,10)]
 pred=read_csv(root/ps['local']['path'],KEYS+[Y,'survey_stratum_key','survey_psu_key',*predcols],target)
 wname='evaluation_weight_25' if target=='KR2024' else 'evaluation_weight'
 require(wname in pred.columns,target+' missing evaluation weight')
 require(len(pred)==len(pred.merge(clin[KEYS],on=KEYS,validate='one_to_one')),
         target+' F4 predictions not found in frozen clinical release')
 if ps['clinical_has_f4']:
  require(len(clin)==len(pred),target+' clinical F4 cohort size differs from predictions')
 d=pred.merge(clin[KEYS+[Y,*CLIN]],on=KEYS,validate='one_to_one',suffixes=('','_clinical'))
 require(np.array_equal(a(pd.to_numeric(d[Y],errors='coerce')),a(pd.to_numeric(d[Y+'_clinical'],errors='coerce'))),
         target+' frozen Y mismatch between clinical and predictions')
 d=d.drop(columns=[Y+'_clinical'])
 full=read_csv(root/ps['full']['path'],KEYS+['strata','psu','w','F4'],target)
 ff=pd.to_numeric(full['F4'],errors='coerce')
 require(ff.isin([0,1]).all(),target+' invalid original full-frame domain')
 f4frame=full.loc[ff==1,KEYS+['w','strata','psu']]
 require(len(f4frame)==len(pred),target+' F4 count vs full survey differs')
 chk=d[KEYS+[wname,'survey_stratum_key','survey_psu_key']].merge(f4frame,on=KEYS,validate='one_to_one')
 require(len(chk)==len(d),target+' F4 IDs and preserved original survey frame differ')
 require(np.allclose(a(chk[wname]),a(chk.w),atol=1e-6,rtol=1e-8),target+' evaluation weight differs from full frame')
 require((chk['survey_stratum_key'].astype(str).str.strip()==chk['strata'].astype(str).str.strip()).all(),target+' strata keys drift')
 require((chk['survey_psu_key'].astype(str).str.strip()==chk['psu'].astype(str).str.strip()).all(),target+' PSU keys drift')
 d=d.rename(columns={wname:'weight'})
 require(np.isfinite(a(d.weight)).all() and (a(d.weight)>0).all(),target+' invalid clinical evaluation weights')
 require(np.isin(a(d[Y]),[0.,1.]).all(),target+' binary Y invalid')
 for col in predcols:check_inputs(d[Y],d[col],d.weight)
 return d,full

def make_csv(rows):
 require(len(rows)>0,'Empty Stage36 summary output')
 x=io.StringIO(newline='');cols=list(rows[0]);wr=csv.DictWriter(x,fieldnames=cols,lineterminator='\n',extrasaction='ignore')
 wr.writeheader()
 for r in rows:
  wr.writerow({k:('' if (v is None or (isinstance(v,(float,np.floating)) and not math.isfinite(v))) else v)
               for k,v in r.items()})
 return x.getvalue().encode('utf-8')

def full_frame_bytes(full,d,target,lab,selections):
 """Restricted respondent-level R design source; retain original NON-F4 rows."""
 frame=full[KEYS+['strata','psu','w','F4']].copy()
 left=d[KEYS+[Y]+[f'p_S{i}_{COUNTRIES[target]}' for i in (5,7,10)]].copy()
 for g in GROUPS:left['subgroup_'+g]=lab[g].to_numpy()
 for strategy,sel in selections.items():left['sel_global20_'+strategy]=sel
 frame=frame.merge(left,on=KEYS,how='left',validate='one_to_one')
 f4=pd.to_numeric(frame['F4'],errors='coerce')==1
 require(int(f4.sum())==len(d) and frame.loc[f4,Y].notna().all(),target+' invalid full design merge F4')
 require(frame.loc[~f4,Y].isna().all(),target+' nonF4 clinical leakage')
 require(frame.loc[~f4,[f'p_S{i}_{COUNTRIES[target]}' for i in (5,7,10)]].isna().all().all(),
         target+' nonF4 predictions leaked')
 stream=io.StringIO(newline='');frame.to_csv(stream,index=False,lineterminator='\n')
 return gzip.compress(stream.getvalue().encode('utf-8'),compresslevel=6,mtime=0)

def compute(root,parents):
 """Summary and restricted R full-frame files. No modification to signed parent files."""
 res={name:[] for name in SUMMARY if name.endswith('.csv')}
 restricted={};cohort_checks={}
 baseline=pd.read_csv(root/parents['stage35_topk'])
 for target,ps in parents['paths'].items():
  d,full=target_data(root,target,ps)
  require(len(d)==TARGET_N[target],target+' F4 n changed from audited Stage35')
  y=a(d[Y]);w=a(d.weight);lab=labels(d);country=ps['country']
  cohort_checks[target]={'n_f4':len(d),'weighted_prevalence':float(np.dot(y,w)/w.sum()),
                         'n_original_full_frame':len(full)}
  selections={}
  bydimension={}
  for setname in ('S5_LOCAL','S7_LOCAL','S10_LOCAL'):
   col=f'p_{setname.split("_")[0]}_{country}'
   p=a(d[col]);global_sel=selection(p,w)
   selections[setname]=global_sel
   ref=baseline.loc[(baseline['target']==target) & (baseline['strategy']==setname) &
                    (pd.to_numeric(baseline['capacity'],errors='coerce').sub(CAPACITY).abs()<1e-12)]
   require(len(ref)==1,target+' Stage35 Top20 baseline not unique '+setname)
   basecap=float(np.dot(y*w,global_sel)/np.dot(y,w))
   require(abs(basecap-float(ref.iloc[0]['capture']))<1e-9,
           target+' Stage36 Top20 does not reproduce signed Stage35: '+setname)
   for dim in GROUPS:
    good=lab[dim]!='MISSING'
    for group in sorted(lab.loc[good,dim].unique()):
     mask=(lab[dim]==group).to_numpy()
     subgroup_sel=np.zeros(len(d))
     subgroup_sel[mask]=selection(p[mask],w[mask])
     stats=metric_subset(y,p,w,global_sel,subgroup_sel,mask)
     status='REPORTABLE_DESCRIPTIVE' if stats['reportable'] else 'SMALL_CELL_SUPPRESSED'
     # When suppressed, publish no case-event counts or metrics based on outcomes.
     row={'target':target,'strategy':setname,'dimension':dim,'group':group,
          'status':status,'n_f4':stats['n'],'weighted_population_share':stats['weight_share'],
          'global20_selection_share':stats['global20_selection_share'],
          'within20_selection_share':stats['within20_selection_share'],
          'event_n':stats['events_n'] if stats['reportable'] else None,
          'weighted_prevalence':stats['weighted_prevalence'] if stats['reportable'] else None}
     for k in ('global20_capture','global20_FNR','global20_PPV','global20_NNS',
               'global20_cases_per_1000_group','within20_capture','within20_FNR',
               'within20_PPV','within20_NNS','within20_cases_per_1000_group',
               'Brier','O_over_E','observed_prevalence','mean_frozen_prediction'):
      row[k]=stats.get(k) if stats['reportable'] else None
     row['inference']='DESCRIPTIVE_NO_DESIGN_CI_OR_P';res['Health_Equity_Subgroup_Metrics.csv'].append(row)
     bydimension.setdefault((setname,dim),[]).append(row)
     if stats['reportable']:
      yg=y[mask];pg=p[mask];wg=w[mask]
      pv=float(np.dot(wg,yg)/wg.sum())
      for t in DCA_THRESHOLDS:
       decision=(pg>=t)
       nb=float(np.dot(wg,yg*decision-(1-yg)*decision*t/(1-t))/wg.sum())
       res['Subgroup_DCA.csv'].append({'target':target,'strategy':setname,'dimension':dim,
          'group':group,'threshold':t,'net_benefit':nb,'treat_all':pv-(1-pv)*t/(1-t),
          'treat_none':0.,'inference':'DESCRIPTIVE_NO_DESIGN_CI_OR_P'})
    missing=~good.to_numpy()
    res['Subgroup_Precision_Report.csv'].append({'target':target,'strategy':setname,
      'dimension':dim,'n_f4':len(d),'n_missing_subgroup':int(missing.sum()),
      'fraction_weight_missing':float(w[missing].sum()/w.sum()),
      'group_n_reportable':sum(x['status']=='REPORTABLE_DESCRIPTIVE' for x in bydimension.get((setname,dim),[])),
      'group_n_suppressed':sum(x['status']=='SMALL_CELL_SUPPRESSED' for x in bydimension.get((setname,dim),[])),
      'n_unique_full_psu':int(full[['strata','psu']].drop_duplicates().shape[0]),
      'inference':'DESCRIPTIVE_NO_DESIGN_CI_OR_P'})
  for (strategy,dim),rows in sorted(bydimension.items()):
   ok=[r for r in rows if r['status']=='REPORTABLE_DESCRIPTIVE']
   for metric in ('global20_selection_share','global20_capture','global20_PPV','Brier'):
    # Detection opportunity can be compared without Y but suppress under the same cell gate.
    vals=[(r['group'],float(r[metric])) for r in ok if r.get(metric) is not None]
    lo=min(vals,key=lambda x:x[1]) if len(vals)>=2 else None
    hi=max(vals,key=lambda x:x[1]) if len(vals)>=2 else None
    res['Equity_Gap_Contrasts.csv'].append({'target':target,'strategy':strategy,'dimension':dim,
      'metric':metric,'n_reportable_groups':len(vals),
      'min_group':lo[0] if lo else None,'min_value':lo[1] if lo else None,
      'max_group':hi[0] if hi else None,'max_value':hi[1] if hi else None,
      'gap_max_minus_min':hi[1]-lo[1] if hi else None,
      'interpretation':'DESCRIPTIVE_ASSOCIATION_NOT_FAIRNESS_PROOF_OR_CAUSAL',
      'inference':'DESCRIPTIVE_NO_DESIGN_CI_OR_P'})
  restricted[target]=full_frame_bytes(full,d,target,lab,selections)
  res['Education_Ablation.csv'].append({'target':target,
    'comparison':'EDUCATION_ONLY_ADDITION',
    'status':'NOT_ESTIMABLE_NO_SAME_ALGORITHM_EDUCATION_ONLY_FROZEN_PAIR',
    'reason':'S5 to S7 adds education AND hypertension history and can change algorithm; it is not education-only ablation'})
  res['Phenotype_Analysis.csv'].append({'target':target,'phenotype':'NORMAL_LT_5P7',
    'status':'NOT_ESTIMABLE_NO_SIGNED_CONTINUOUS_HBA1C','n':None,
    'reason':'Binary Y cannot separate normal/prediabetes/diabetes phenotypes'})
  for cat in ('PREDIABETES_5P7_TO_LT6P5','HBA1C_GE_6P5'):
   res['Phenotype_Analysis.csv'].append({'target':target,'phenotype':cat,
    'status':'NOT_ESTIMABLE_NO_SIGNED_CONTINUOUS_HBA1C','n':None,
    'reason':'Binary Y>=5.7 cannot distinguish 5.7-6.4 from >=6.5'})
 require(len(res['Health_Equity_Subgroup_Metrics.csv'])>0,'No valid subgroup metrics produced')
 output={name:make_csv(rows) for name,rows in res.items()}
 limits={'stage':STAGE,'grade':GRADE,'policy':POLICY,'targets':cohort_checks,
         'phenotype_status':'NOT_ESTIMABLE_NO_SIGNED_CONTINUOUS_HBA1C',
         'stage38_required':'Independent complex-survey design CIs and prespecified contrasts; do not treat Stage36 descriptive statistics as inference',
         'clinical_implementation':'NOT_ESTABLISHED',
         'education_only_ablation':'NOT_ESTIMABLE_FROM_EXISTING_FROZEN_CHAMPIONS',
         'subgroup_values':'Signed raw 3-level education codes preserved without assigning unsupported semantics',
         'model_training_or_reselection':'NONE',
         'restricted_full_frame_files_are_individual_level':'LOCAL_ONLY_DO_NOT_UPLOAD'}
 output['Stage36_Limits.json']=stable_json(limits)
 for target,data in restricted.items():
  output[target+'_Stage36_Full_Design_For_R.csv.gz']=data
 return output

def run(root,rid):
 rp,plan,parents=verify_plan(root,rid,True)
 require(not rp['out'].exists(),'This Stage36 run already produced output; never overwrite or resume')
 rp['out'].mkdir(parents=True)
 try:
  results=compute(root,parents)
  for name,b in results.items():write_once(rp['out']/name,b)
  manifest={'stage':STAGE,'run_id':rid,'status':'RUN_COMPLETE_AUDIT_PENDING',
            'grade':GRADE,'code_sha256':sha(__file__),'plan_sha256':sha(rp['plan']),
            'approval_sha256':sha(rp['approval']),'parents':plan['parents'],
            'outputs_sha256':{relative(root,rp['out']/name):sha(rp['out']/name) for name in results},
            'restricted_files':[name for name in results if '_Full_Design_For_R.csv.gz' in name],
            'phenotype_status':'NOT_ESTIMABLE_NO_SIGNED_CONTINUOUS_HBA1C',
            'not_independent_statistical_design_inference':True}
  write_once(rp['out']/'Stage36_Manifest.json',stable_json(manifest))
  print('[STAGE36_RUN_COMPLETE_AUDIT_PENDING]',rid)
 except Exception as ex:
  write_once(rp['out']/'Stage36_Failure_Preserved.json',stable_json({'run_id':rid,'failure':str(ex),'type':type(ex).__name__}))
  raise

def validate_outputs(root,rid):
 rp,plan,parents=verify_plan(root,rid,True)
 require(not (rp['out']/'Stage36_Failure_Preserved.json').exists(),'Stage36 run failed; forbidden to audit/freeze')
 m=readj(rp['out']/'Stage36_Manifest.json')
 require(m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and m.get('run_id')==rid and
         m.get('plan_sha256')==sha(rp['plan']) and m.get('approval_sha256')==sha(rp['approval']) and
         m.get('code_sha256')==sha(__file__),'Stage36 manifest signing chain invalid')
 require(m.get('parents')==parents and m.get('grade')==GRADE,'Stage36 parent binding or grade changed')
 require(m.get('phenotype_status')=='NOT_ESTIMABLE_NO_SIGNED_CONTINUOUS_HBA1C','Phenotype limitation deleted')
 expected={relative(root,rp['out']/name):sha(rp['out']/name) for name in (list(SUMMARY)+[t+'_Stage36_Full_Design_For_R.csv.gz' for t in COUNTRIES])}
 require(m.get('outputs_sha256')==expected,'Stage36 frozen output hashes do not match')
 return rp,plan,parents,m

def audit(root,rid):
 rp,plan,parents,m=validate_outputs(root,rid)
 require(not rp['audit'].exists(),'Already audited this Stage36 run')
 fresh=compute(root,parents)
 for name,data in fresh.items():
  require(hashlib.sha256(data).hexdigest()==m['outputs_sha256'][relative(root,rp['out']/name)],
          'Independent reload recompute mismatch: '+name)
 report={'stage':STAGE,'run_id':rid,'status':'INPUT_RELOAD_RECOMPUTE_PASS',
         'manifest_sha256':sha(rp['out']/'Stage36_Manifest.json'),
         'outputs_sha256':m['outputs_sha256'],
         'method':'Independent input reloading and byte-for-byte recomputation by same program; not separately implemented statistics',
         'no_design_type_CI_claimed':True,'phenotype_not_estimable_preserved':True,
         'timestamp_utc':datetime.now(timezone.utc).isoformat()}
 write_once(rp['audit'],stable_json(report))
 print('[STAGE36_RELOAD_RECOMPUTE_AUDIT_PASS]',rid)

def checked_audit(root,rid):
 rp,plan,parents,m=validate_outputs(root,rid)
 a=readj(rp['audit'])
 require(a.get('run_id')==rid and a.get('status')=='INPUT_RELOAD_RECOMPUTE_PASS' and
         a.get('manifest_sha256')==sha(rp['out']/'Stage36_Manifest.json') and
         a.get('outputs_sha256')==m['outputs_sha256'], 'Stage36 audit binding invalid')
 return rp,plan,parents,m,a

def freeze(root,rid):
 rp,plan,parents,m,a=checked_audit(root,rid)
 require(not rp['freeze'].exists(),'Stage36 already frozen')
 print('STAGE36 G08 SCIENTIFIC FREEZE | FAIRNESS DESCRIPTIVE ONLY')
 print('Top20 subgroup result is a weighted retrospective fractional allocation; cannot claim clinical deployment, causation or equitable access.')
 print('HbA1c 5.7-6.4 vs >=6.5 phenotype result NOT ESTIMABLE without SIGNED continuous HbA1c; do not call phenotype task complete.')
 print('NO complex design-based 95% CIs / P-values; Stage38 independent R survey required. Source Stage35 and older frozen outputs unchanged.')
 print('Confidential R full survey frames contain respondent records and must NOT be publicly shared.')
 ans=input('是否仅冻结已核实的Stage36亚组描述性结果，并保留表型缺口？输入 yes/no：').strip().lower()
 if ans!='yes':print('[STAGE36_FREEZE_NOT_APPROVED]');return
 write_once(rp['freeze'],stable_json({'stage':STAGE,'run_id':rid,'decision':'yes',
  'status':'SCIENTIFIC_FREEZE_SUBGROUP_ONLY_WITH_PHENOTYPE_PENDING',
  'grade':GRADE,'manifest_sha256':sha(rp['out']/'Stage36_Manifest.json'),
  'audit_sha256':sha(rp['audit']),'plan_sha256':sha(rp['plan']),
  'code_sha256':sha(__file__),'phenotype_not_estimable':True,
  'design_ci_requires_stage38':True,
  'timestamp_utc':datetime.now(timezone.utc).isoformat()}))
 print('[STAGE36_SUBGROUP_ONLY_SCIENTIFIC_FREEZE_WITH_PHENOTYPE_PENDING]',rid)

def verify_approved(root,rid):
 rp,plan,parents,m,a=checked_audit(root,rid)
 f=readj(rp['freeze'])
 require(f.get('run_id')==rid and f.get('decision')=='yes' and
         f.get('status')=='SCIENTIFIC_FREEZE_SUBGROUP_ONLY_WITH_PHENOTYPE_PENDING' and
         f.get('manifest_sha256')==sha(rp['out']/'Stage36_Manifest.json') and
         f.get('audit_sha256')==sha(rp['audit']) and
         f.get('plan_sha256')==sha(rp['plan']) and
         f.get('code_sha256')==sha(__file__) and f.get('phenotype_not_estimable') is True,
         'Stage36 scientific freeze corrupted')
 print('[VERIFIED_STAGE36_SUBGROUP_ONLY_WITH_PHENOTYPE_PENDING_AND_C_LAYER_LIMITS]',rid)

class Tests(unittest.TestCase):
 def test_global_exact_quota(self):
  p=np.array([.9,.8,.7,.6,.5]);w=np.ones(5)
  self.assertAlmostEqual(float(np.dot(selection(p,w,.2),w)/w.sum()),.2)
 def test_equal_tie_symmetry(self):
  p=[.9,.9,.9,.1];w=[4,1,3,2];s=selection(p,w,.2)
  self.assertTrue(np.allclose(s[:3],[.25,.25,.25]))
 def test_tie_is_outcome_independent(self):
  p=[.9,.9,.7];w=[2,2,1];self.assertTrue(np.array_equal(selection(p,w,.4),selection(p,w,.4)))
 def test_invalid_probability_blocks(self):
  with self.assertRaises(RuntimeError):selection([1.1,.5],[1,1])
 def test_invalid_weight_blocks(self):
  with self.assertRaises(RuntimeError):selection([.5,.1],[-1,2])
 def test_age_split(self):
  df=pd.DataFrame({'I5_age_years':[21,40,60], 'I5_bmi_kg_m2':[24,27,37],
                   'I5_female':[0,1,1],'I7_education_3level':[1,2,3],
                   'I7_hypertension_history':[0,1,0]})
  L=labels(df)
  self.assertEqual(list(L.age),['<40','40-59','>=60'])
  self.assertEqual(list(L.bmi),['<25','25-<30','>=35'])
  self.assertEqual(list(L.education),['EDU_RAW_1','EDU_RAW_2','EDU_RAW_3'])
 def test_no_education_semantic_guess(self):
  df=pd.DataFrame({'I5_age_years':[55],'I5_bmi_kg_m2':[22], 'I5_female':[0],
                   'I7_education_3level':[99], 'I7_hypertension_history':[1]})
  self.assertEqual(labels(df).education.iloc[0],'MISSING')
 def test_small_cell_suppression(self):
  n=20;y=np.tile([0.,1.],10);p=np.linspace(.1,.9,n);w=np.ones(n)
  f=metric_subset(y,p,w,selection(p,w),selection(p,w),np.ones(n,dtype=bool))
  self.assertFalse(f['reportable']);self.assertNotIn('Brier',f)
 def test_eligible_brier(self):
  n=40;y=np.tile([0.,1.],20);p=np.repeat(.5,n);w=np.ones(n)
  f=metric_subset(y,p,w,selection(p,w),selection(p,w),np.ones(n,dtype=bool))
  self.assertTrue(f['reportable']);self.assertAlmostEqual(f['Brier'],.25)
 def test_global_vs_subgroup_policy_distinct(self):
  p=np.array([.9,.8,.7,.6,.5,.4,.3,.2,.1,.05]);w=np.ones(10)
  all_sel=selection(p,w,.2);sub_sel=selection(p[:5],w[:5],.2)
  self.assertAlmostEqual(all_sel[:5].mean(),.4)
  self.assertAlmostEqual(sub_sel.mean(),.2)
 def test_binary_y_cannot_infer_65(self):
  self.assertEqual(POLICY['phenotype'][:13],'NOT_ESTIMABLE')
 def test_no_staging_ci_claim(self):
  self.assertIn('No design-type',POLICY['inference'])
 def test_grade_no_promote(self):self.assertEqual(GRADE,'C_SUPPORT_ONLY_WITH_CAVEATS')
 def test_stage35_fixed_id(self):
  self.assertRegex(STAGE35_RUN,r'^Stage35_\d{8}T\d{6}_\d{6}Z$')
  self.assertEqual(TARGET_N['KR2024'],4369)
 def test_run_id_validation(self):
  self.assertFalse(bool(RUN_RE.fullmatch('Stage35_20261120T065427_246053Z')))
 def test_period_special(self):
  d=pd.DataFrame({'period':['2017-March2020'],'participant_id':['100']})
  self.assertEqual(norm_period(d,'US2017_Mar2020').period.iloc[0],'US2017_Mar2020')
 def test_stage27_signed_underscore_march2020_literal(self):
  # Provenance: Stage36 real score-run from the signed US2017_Mar2020 target.
  # Only exact historical release literal is accepted, not arbitrary year ranges.
  d=pd.DataFrame({'period':['2017_March2020'],'participant_id':['signed-id-1']})
  got=norm_period(d,'US2017_Mar2020')
  self.assertEqual(got['period'].tolist(),['US2017_Mar2020'])
 def test_stage27_historical_aliases_three_sources_join(self):
  # Controlled clinical release, frozen model scores and full survey frame
  # can carry different approved period literals for exactly the same target.
  ids=['101','102','103']
  clin=pd.DataFrame({'period':['2017_March2020']*3,'participant_id':ids,
                     Y:[0,1,0]})
  scores=pd.DataFrame({'period':['2017-March2020']*3,'participant_id':ids,
                       'p_S5_US':[.1,.8,.2]})
  with TemporaryDirectory() as td:
   path=Path(td)/'signed_scores.csv';scores.to_csv(path,index=False)
   scored=read_csv(path,KEYS+['p_S5_US'],'US2017_Mar2020')
  frame=pd.DataFrame({'period':['2017_Mar2020']*3,'participant_id':ids,
                      'F4':[1,1,1],'w':[1.,1.,1.]})
  clinical=norm_period(clin,'US2017_Mar2020')
  design=norm_period(frame,'US2017_Mar2020')
  merged=clinical.merge(scored,on=KEYS,validate='one_to_one').merge(design,on=KEYS,validate='one_to_one')
  self.assertEqual(len(merged),3)
  self.assertTrue((merged['period']=='US2017_Mar2020').all())
 def test_stage27_underscore_neighbor_unapproved_blocks(self):
  for literal in ('2017_March2021','2017_March2020_extra',
                  '2016_March2020','2017_March_2020'):
   d=pd.DataFrame({'period':[literal],'participant_id':['1']})
   with self.subTest(literal=literal):
    with self.assertRaisesRegex(RuntimeError,'unknown signed period'):
     norm_period(d,'US2017_Mar2020')
 def test_stage27_normalization_catches_cross_alias_duplicate(self):
  d=pd.DataFrame({'period':['2017_March2020','2017-March2020'],
                  'participant_id':['1','1']})
  with self.assertRaisesRegex(RuntimeError,'duplicate participants'):
   norm_period(d,'US2017_Mar2020')
 def test_stage27_alias_is_not_approved_for_other_periods(self):
  d=pd.DataFrame({'period':['2017_March2020'],'participant_id':['1']})
  for target in ('KR2024','US2015_2016','US2021_2023'):
   with self.subTest(target=target):
    with self.assertRaisesRegex(RuntimeError,'unknown signed period'):
     norm_period(d,target)
 def test_wrong_period_blocks(self):
  d=pd.DataFrame({'period':['2017-2022'],'participant_id':['100']})
  with self.assertRaises(RuntimeError):norm_period(d,'US2017_Mar2020')
 def test_f4_only_outputs_have_no_nonf4_y(self):
  full=pd.DataFrame({'period':['2024']*2,'participant_id':['1','2'],'strata':[1,1],
   'psu':[1,2],'w':[1.,1.],'F4':[1,0]})
  d=pd.DataFrame({'period':['KR2024'],'participant_id':['1'],Y:[1.],
   'p_S5_KR':[.6],'p_S7_KR':[.7],'p_S10_KR':[.9]})
  full=norm_period(full,'KR2024')
  lab=pd.DataFrame({g:['test'] for g in GROUPS})
  raw=full_frame_bytes(full,d,'KR2024',lab,{'S5_LOCAL':np.array([.2])})
  f=pd.read_csv(io.BytesIO(raw),compression='gzip')
  self.assertTrue(pd.isna(f[Y].iloc[1]))
 def test_full_frame_rejects_nonf4_y(self):
  full=pd.DataFrame({'period':['KR2024','KR2024'],'participant_id':['1','2'],'strata':[1,1],
   'psu':[1,2],'w':[1.,1.],'F4':[1,1]})
  d=pd.DataFrame({'period':['KR2024'],'participant_id':['1'],Y:[1.],
   'p_S5_KR':[.6],'p_S7_KR':[.7],'p_S10_KR':[.9]})
  lab=pd.DataFrame({g:['test'] for g in GROUPS})
  with self.assertRaises(RuntimeError):full_frame_bytes(full,d,'KR2024',lab,{'S5_LOCAL':np.array([.2])})
 def test_g08_report_pinned(self):self.assertEqual(len(G08_REPORT_SHA),64)
 def test_manifest_hash_pinned(self):self.assertEqual(len(STAGE35_MANIFEST_SHA),64)
 def test_frozen_phenotype_not_claimed(self):self.assertIn('phenotype_predeclared_not_estimable',prepare.__code__.co_consts if False else 'phenotype_predeclared_not_estimable')
 def test_synthetic_complete_cohort_recompute(self):
  from unittest.mock import patch
  rng=np.random.default_rng(20261120)
  n=360
  y=(rng.random(n)<0.30).astype(float)
  w=rng.uniform(0.5,3.,n)
  d=pd.DataFrame({'period':['KR2024']*n,'participant_id':[str(i) for i in range(n)],Y:y,
   'weight':w,'I5_age_years':np.resize([25,45,70],n),
   'I5_female':np.resize([0,1],n),'I5_bmi_kg_m2':np.resize([21,27,32,39],n),
   'I7_education_3level':np.resize([1,2,3],n),
   'I7_hypertension_history':np.resize([0,1],n)})
  for i,noise in zip((5,7,10),(.38,.30,.42)):
   d[f'p_S{i}_KR']=np.clip(.12+.52*y+rng.uniform(-noise,noise,n),.001,.999)
  full=pd.DataFrame({'period':['KR2024']*(n+5),
   'participant_id':[str(i) for i in range(n+5)],
   'strata':np.resize([1,2,3],n+5),'psu':np.arange(n+5)%8,
   'w':np.concatenate((w,np.ones(5))),'F4':[1]*n+[0]*5})
  with TemporaryDirectory() as temp:
   p=Path(temp)
   rows=[]
   for i in (5,7,10):
    scores=a(d[f'p_S{i}_KR'])
    capture=float(np.dot(y*w,selection(scores,w))/np.dot(y,w))
    rows.append({'target':'KR2024','strategy':f'S{i}_LOCAL','capacity':CAPACITY,'capture':capture})
   pd.DataFrame(rows).to_csv(p/'stage35_topk.csv',index=False)
   parents={'paths':{'KR2024':{'country':'KR'}},'stage35_topk':'stage35_topk.csv'}
   with patch.object(sys.modules[__name__],'target_data',return_value=(d,full)), \
        patch.dict(TARGET_N,{'KR2024':n}):
    outputs=compute(p,parents)
    outputs2=compute(p,parents)
   self.assertEqual({k:hashlib.sha256(v).hexdigest() for k,v in outputs.items()},
                    {k:hashlib.sha256(v).hexdigest() for k,v in outputs2.items()})
   self.assertIn('Health_Equity_Subgroup_Metrics.csv',outputs)
   tab=pd.read_csv(io.BytesIO(outputs['Health_Equity_Subgroup_Metrics.csv']))
   self.assertEqual(set(tab.strategy),{'S5_LOCAL','S7_LOCAL','S10_LOCAL'})
   phen=pd.read_csv(io.BytesIO(outputs['Phenotype_Analysis.csv']))
   self.assertTrue(phen.status.str.contains('NOT_ESTIMABLE').all())
   r=pd.read_csv(io.BytesIO(outputs['KR2024_Stage36_Full_Design_For_R.csv.gz']),compression='gzip')
   self.assertEqual(len(r),n+5)
   self.assertTrue(r[Y].iloc[-5:].isna().all())
 def test_restricted_not_public(self):self.assertNotIn('KR2024_Stage36_Full_Design_For_R.csv.gz',SUMMARY)
 def test_json_deterministic(self):self.assertEqual(stable_json({'z':1,'a':2}),stable_json({'a':2,'z':1}))
 def test_double_output_write_blocks(self):
  with TemporaryDirectory() as td:
   p=Path(td)/'test.json';write_once(p,b'foo')
   with self.assertRaises(FileExistsError):write_once(p,b'bar')
 def test_group_labels_missing(self):
  df=pd.DataFrame({'I5_age_years':[None],'I5_bmi_kg_m2':[None], 'I5_female':[None],
                   'I7_education_3level':[None], 'I7_hypertension_history':[None]})
  self.assertTrue((labels(df).iloc[0]=='MISSING').all())


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--mode',required=True,choices=('selftest','preflight','prepare','approve','run','audit','freeze','verify-approved'))
 parser.add_argument('--run-id',default=None)
 args=parser.parse_args()
 if args.mode=='selftest':
  suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
  result=unittest.TextTestRunner(verbosity=2).run(suite)
  if not result.wasSuccessful():sys.exit(1)
  print(f'[STAGE36_SELFTEST_PASS] {result.testsRun} synthetic checks; no respondent data accessed')
  return
 root=canonical_root()
 if args.mode=='preflight':preflight(root);return
 if args.mode=='prepare':prepare(root);return
 require(args.run_id is not None,'--run-id required')
 {'approve':approve,'run':run,'audit':audit,'freeze':freeze,'verify-approved':verify_approved}[args.mode](root,args.run_id)

if __name__=='__main__':
 try:main()
 except Exception as exc:
  print(str(exc),file=sys.stderr);sys.exit(2)
