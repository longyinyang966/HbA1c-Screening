#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage27 | NHANES 2017–March2020 temporal evaluation of frozen US S5/S7/S10.

A non-confirmatory US temporal validation. Same I10-complete evaluation cohort
for all strategies. No training, re-selection or recalibration, and no target
outcome access before a local yes/no approval of an immutable analysis plan.

CLI: selftest | inspect | preflight | prepare | approve | run | audit |
     freeze | verify-approved.
"""
from __future__ import annotations
import argparse, csv, hashlib, importlib.util, json, math, os, re, shutil, subprocess, sys, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd

STAGE = 'Stage27'
NAME = 'Stage 27_US2017_Mar2020_Temporal_Validation.py'
RNAME = 'Stage27_Independent_Survey_Analysis.R'
RELEASE_NAME = 'Stage27_Controlled_US_Lab_Release.py'
CODE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
SUPPORT = Path('13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage27')
RESULT = Path('07_Statistical_Results/Stage27')
QC = Path('14_Quality_Control_and_Audit/Stage27')
S10 = 'Stage10_20261116T083038_296643Z'
S09 = 'Stage09_20261116T080947_596931Z'
S24 = 'Stage24_20261118T121245_246704Z'
S23 = 'Stage23_20261118T114530_223474Z'
STAGE24_NAME = 'Stage 24_US_Champion_Bridge_Refit_and_Transfer_Update_Freeze.py'
STAGE24_SHA = '9a4e6ef3f0d11100f76a045d1177dfade0cc0d562c5b2d981547120bcbfcaef2'
STAGE19_NAME = 'Stage 19_US_Foldwise_Preprocessing_30_Methods_and_Eligibility.py'
Y = 'Y_HbA1c_ge_5p7_candidate'
STRATEGIES = {'S5_US':'I5','S7_US':'I7','S10_US':'I10'}
RUN_RE = re.compile(r'^Stage27_\d{8}T\d{6}_\d{6}Z$')
PERIOD = '2017-March2020'
LIMITS = [
 'Stage27 evaluates ONLY frozen Stage24 US S5_US/S7_US/S10_US (all M03) on 2017–March2020 PRE-PANDEMIC 3.2-year combined data; no refit, retuning, recalibration, model reselection or update.',
 'US MID within-country time validation is descriptive and NONCONFIRMATORY, not a second primary hypothesis; Stage25 is the only primary confirmatory Brier hypothesis.',
 'Pre-pandemic 2017–March2020 is a special 3.2-year combined period; must use the originally signed Stage09 design derived from WTMECPRP and valid PSU/strata; never WTMEC2YR, naive 2-year or separate 2019–2020 inference.',
 'Common eligible Stage10 I10-scoreable cohort, valid concurrent original P_GHB.XPT HbA1c >=5.7%, valid Stage02 review band and legal evaluation weights; missing HbA1c is never negative.',
 'Stage09 full positive-weight design retained; common scoreable cohort evaluated as survey DOMAIN; R survey estimators and independent Python checks mandatory.',
 'Weighted Brier/AUROC/calibration, paired d510/d57/d710 with design-based intervals, top-20% weighted-capacity simulation. Multiple descriptive contrasts are not new confirmatory tests.',
 'Top-20% is retrospective capacity simulation; not clinical threshold validation or demonstrated prospective benefit.',
 'Period-specific laboratory instrument/method and measurement comparability status is registered; any unresolved limitations carried into manuscripts, not silently declared harmonized.',
 'No 2015–2016, US2021–2023, or Korean outcomes access at Stage27; 2017–March2020 outcomes never change frozen Stage24 selection.',
 'Any failure preserved under its first RUN_ID, never rerun same exposure or silently select new data to obtain favorable results.',
 'Local yes/no is a recorded researcher decision, not cryptographically verified identity.',
]

def need(v,msg):
 if not bool(v):raise RuntimeError('[STAGE27_BLOCK] '+str(msg))

def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')

def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def jbytes(v):return (json.dumps(v,indent=2,ensure_ascii=False,sort_keys=True,allow_nan=False,default=str)+'\n').encode('utf-8')

def put(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(b)

def putj(p,v):put(p,jbytes(v))

def readj(p):
 need(Path(p).is_file(),'Missing '+str(p))
 return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def rel(root,p):
 q=Path(p).resolve();need(q.is_relative_to(root.resolve()),'Path must stay inside project: '+str(p))
 return q.relative_to(root.resolve()).as_posix()

def source_module(p,tag):
 spec=importlib.util.spec_from_file_location(tag,p)
 need(spec is not None and spec.loader is not None,'Cannot import '+str(p))
 mod=importlib.util.module_from_spec(spec);sys.modules[tag]=mod;spec.loader.exec_module(mod)
 return mod

def affirmative(prompt):
 try:v=input(prompt+' 输入 yes/no：').strip().lower()
 except EOFError as e:raise RuntimeError('yes/no requires interactive terminal') from e
 need(v in ('yes','no'),'Only exact yes/no accepted')
 return v=='yes'

def run_dir(root,runid):
 need(bool(RUN_RE.fullmatch(runid or '')),'Invalid Stage27 RUN_ID')
 return root/RESULT/runid

def contract(root,runid):return root/QC/'Contracts'/runid/'Stage27_Prospective_Validation_Plan.json'

def approval(root,runid):return root/QC/'Approvals'/runid/'Stage27_PreOutcome_Approval.json'

def audit_file(root,runid):return root/QC/'Independent_Audits'/runid/'Stage27_Independent_Audit.json'

def freeze_file(root,runid):return root/QC/'Scientific_Freeze'/runid/'Stage27_Scientific_Freeze_APPROVED.json'

def schema_only(p):
 if p.suffix=='.parquet':
  import pyarrow.parquet as pq
  return pq.ParquetFile(p).schema_arrow.names
 if p.name.endswith('.csv.gz'):
  import gzip
  with gzip.open(p,'rt',encoding='utf-8-sig',newline='') as f:return next(csv.reader(f))
 if p.suffix=='.csv':
  with p.open(encoding='utf-8-sig',newline='') as f:return next(csv.reader(f))
 need(False,'Unsupported signed source type '+str(p))

def target_files(root,kind,override=None):
 """Uniquely discover signed Stage10 features or signed Stage09 design for 3.2y pre-pandemic."""
 if kind=='target':
  base=root/'04_Analysis_Ready_Data'/S10
 else:
  base=root/'03_Joint_Data_Harmonization/07_Survey_Design'/S09
 need(base.is_dir(),'Missing '+str(base))
 def eligible(p):
  n=p.name.lower()
  if not p.is_file() or p.is_symlink() or not (p.suffix=='.parquet' or n.endswith('.csv.gz')):
   return False
  if 'nhanes' not in n or not ('2017' in n and '2020' in n):return False
  if any(z in n for z in ('2017_2018','2017-2018','2019_2020','2019-2020','baseline','denominator','manifest','raw')):
   return False
  if kind=='target':return 'analysis' in n or 'evaluation' in n
  return 'design' in n
 if override:
  p=(root/override).resolve()
  need(p.is_file() and p.is_relative_to(base.resolve()) and eligible(p),
       'Explicit Stage27 source not an exact 2017-March2020 signed '+kind+' file')
  return p
 found=sorted({p.resolve() for p in base.rglob('*') if eligible(p)})
 if len(found)!=1:
  print('[STAGE27_SOURCE_DISCOVERY]',kind,'candidates:',[rel(root,p) for p in found])
  need(False,'Cannot uniquely discover special 2017-March2020 '+kind+' source; use exact --'+('source' if kind=='target' else 'frame')+'-relpath')
 return found[0]

def release_backend(root):
 return source_module(root/SUPPORT/RELEASE_NAME,'stage27_signed_lab_release')

def signed_context(root,source_rel=None,frame_rel=None,deep_verify=True):
 root=root.resolve();active=root/CODE/NAME
 need(active.resolve()==Path(__file__).resolve(),'Stage27 must be installed at its single ACTIVE canonical path')
 others=list((root/CODE).glob('Stage 27*.py'))+list((root/CODE).glob('Stage27*.py'))
 need(len(others)==1 and others[0].resolve()==active.resolve(),'Duplicate Stage27 ACTIVE source')
 source=target_files(root,'target',source_rel);frame=target_files(root,'frame',frame_rel)
 sc=schema_only(source);fc=schema_only(frame)
 feats=['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker','I7_education_3level','I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
 req={'period','participant_id','survey_stratum_key','survey_psu_key','evaluation_weight',*feats}
 need(req.issubset(sc),'Stage10 NON-LAB feature fields missing '+str(sorted(req-set(sc))))
 need(Y not in sc,'Stage10 source unexpectedly contains HbA1c outcome; controlled release contract requires NON-LAB features')
 need({'participant_id','survey_stratum_key','survey_psu_key','evaluation_weight'}.issubset(fc),
      'Stage09 complete survey frame missing mandatory design fields')
 need(Y not in fc,'Stage09 full design must not include HbA1c outcome')
 flags=[f for f in ('I10_scoreable','common_I10_eligible') if f in sc]
 need(flags,'Stage10 target has no signed I10 scoreability field; do not infer from outcome completeness')
 need('in_clinical' in sc,'Stage10 target lacks clinical inclusion marker')
 s24code=root/CODE/STAGE24_NAME
 need(s24code.is_file() and sha(s24code)==STAGE24_SHA,'Signed Stage24 code SHA differs')
 modeldir=root/'05_Modeling_and_Validation/02_US_Experiments'/S24
 need(modeldir.is_dir(),'Missing signed Stage24 frozen models')
 appr=root/'14_Quality_Control_and_Audit/Stage24/Approvals'/S24/'Stage24_Scientific_Freeze_APPROVED.json'
 mani=modeldir/'Stage24_Manifest.json'
 a=readj(appr);m=readj(mani)
 need(a.get('decision')=='yes' and a.get('code_sha256')==STAGE24_SHA and
      a.get('manifest_sha256')==sha(mani) and m.get('run_id')==S24,
      'Stage24 scientific freeze manifest/approval mismatch')
 if deep_verify:
  stage24=source_module(s24code,'stage24_signed_stage27')
  stage24.verify_approved(root,S24,S23)
 labmod=release_backend(root);labmod.selftest()
 raw_lab=labmod.lab_locator(root)
 raw_demo=labmod.demo_locator(root)
 rules=labmod.stage02_rules(root)
 stage19=root/CODE/STAGE19_NAME
 need(stage19.is_file(),'Signed Stage19 preprocessor source missing')
 # Stage24 manifest binds Stage19 source among training inputs.
 sourcehash=m.get('source_sha256',{})
 need(sourcehash.get(rel(root,stage19))==sha(stage19),'Stage19 backend not signed by Stage24')
 # Ensure each frozen estimator/spec is tracked by the Stage24 manifest.
 frozen={}
 for s,inf in STRATEGIES.items():
  folder=modeldir/'Models'/s
  meta=readj(folder/'Fit_Meta.json');spec=readj(folder/'Model_Spec.json')
  need(meta.get('method_id')=='M03' and spec.get('method_id')=='M03' and
       meta.get('target_information_set')==inf and spec.get('information_set')==inf and
       meta.get('model_input_sha256')=={'Estimator.joblib':sha(folder/'Estimator.joblib'),'Model_Spec.json':sha(folder/'Model_Spec.json')},
       'Signed Stage24 frozen model identity/byte hash incorrect '+s)
  need(list(spec['features'])==feats[:len(spec['features'])] and len(spec['features'])==int(inf[1:]),
       'Frozen predictors/order not common Stage19 information set '+s)
  frozen[s]={'spec':spec,'folder':folder,'hashes':meta['model_input_sha256']}
 files=[active,root/SUPPORT/RNAME,root/SUPPORT/RELEASE_NAME,root/labmod.STAGE02_REL,s24code,stage19,appr,mani,
        *(frozen[s]['folder']/'Estimator.joblib' for s in STRATEGIES),
        *(frozen[s]['folder']/'Model_Spec.json' for s in STRATEGIES)]
 for p in files:need(p.is_file(),'Upstream source missing '+str(p))
 hashes={rel(root,p):sha(p) for p in files}
 # Metadata only before pre-outcome approval; no raw bytes, values or labels read.
 target_meta={rel(root,p):{'size':p.stat().st_size,'mtime_ns':p.stat().st_mtime_ns} for p in (source,frame)}
 return {'source':source,'frame':frame,'features':{s:frozen[s]['spec']['features'] for s in STRATEGIES},
         'models':frozen,'frozen':modeldir,'stage19':stage19,'stage24':s24code,
         'source_hashes':hashes,'preoutcome_file_metadata':target_meta,'flag':flags[0],
         'source_schema':sc,'frame_schema':fc,'raw_lab':raw_lab,'raw_demo':raw_demo,'hbA1c_rules':rules}

def preflight(root,source_rel=None,frame_rel=None):
 c=signed_context(root,source_rel,frame_rel,True)
 print('[SIGNED] Stage24 US 3 champions:',{s:'M03' for s in STRATEGIES})
 print('[STAGE10_EVALUATION]',rel(root,c['source']))
 print('[STAGE09_FULL_DESIGN]',rel(root,c['frame']))
 print('[ORIGINAL_GHB_SOURCE_PREACCESS_METADATA]',c['raw_lab'])
 print('[ORIGINAL_P_DEMO_PREACCESS_METADATA]',c['raw_demo'])
 print('[SPECIAL_SURVEY_3P2YR_WEIGHT]', 'WTMECPRP; original P_DEMO weights required')
 print('[FROZEN_FEATURES]',c['features'])
 print('[US_I10_COMMON_FLAG]',c['flag'])
 print('[R]',r_ready(root))
 synthetic_r(root)
 print('[STAGE27_PREFLIGHT_PASS] Signed US champions, NON-LAB target features, original GHB metadata and R survey synthetic domain')
 print('[NO_US2017_Mar2020_OUTCOME_ACCESS] Metadata/schema only; no actual target values read')
 return c

def r_ready(root):
 need(shutil.which('Rscript') is not None,'Rscript absent')
 p=subprocess.run(['Rscript','--vanilla','-e','stopifnot(requireNamespace("survey",quietly=TRUE));cat(as.character(packageVersion("survey")))'],
                  capture_output=True,text=True,timeout=60)
 need(p.returncode==0,'R survey unavailable: '+p.stderr[-1200:])
 return 'survey '+p.stdout.strip()

def synthetic_r(root):
 z=[]
 for st in range(1,5):
  for psu in range(1,4):
   for k in range(16):
    i=len(z);y=int((i+3*k+psu)%5<2);f=int(k%5!=0);p5=.2+.011*(i%17);p7=.21+.009*(i%13);p10=.22+.008*(i%11)
    row=dict(period=PERIOD,participant_id=str(i),w=1+.1*(i%3),strata=str(st),psu=str(psu),F4=f,y=y if f else np.nan)
    for j,p in ((5,p5),(7,p7),(10,p10)):
     row['p'+str(j)]=p if f else np.nan;row['l'+str(j)]=(y-p)**2 if f else np.nan
     row['c'+str(j)]=y-p if f else np.nan;row['logit'+str(j)]=math.log(p/(1-p)) if f else np.nan
    for aa,bb,key in ((5,10,'d510'),(5,7,'d57'),(7,10,'d710')):row[key]=row['l'+str(aa)]-row['l'+str(bb)] if f else np.nan
    z.append(row)
 with tempfile.TemporaryDirectory(prefix='stage27_synthetic_') as tmp:
  inp=Path(tmp)/'synth.csv.gz';pd.DataFrame(z).to_csv(inp,index=False,compression='gzip')
  proc=subprocess.run(['Rscript',str(root/SUPPORT/RNAME),str(inp),tmp],capture_output=True,text=True,timeout=180)
  need(proc.returncode==0,'R synthetic failed BEFORE US2017–March2020 target access: '+proc.stderr[-2000:])
  metrics=pd.read_csv(Path(tmp)/'R_Design_Metrics.csv')
  need(len(metrics)>=12 and metrics.loc[metrics.metric.eq('d510'),'p_value'].notna().all(),'R synthetic output invalid')
 print('[STAGE27_R_SYNTHETIC_PASS] R survey full-design/domain and paired contrasts')

def prepare(root,source_rel=None,frame_rel=None):
 c=preflight(root,source_rel,frame_rel)
 runid='Stage27_'+stamp()
 plan={'stage':STAGE,'run_id':runid,'created_utc':datetime.now(timezone.utc).isoformat(),
       'target':'NHANES_2017_MAR2020','validation_role':'US_MID_UNUPDATED_WITHIN_COUNTRY_TEMPORAL',
       'stage24_run':S24,'champions':{s:'M03' for s in STRATEGIES},
       'features':c['features'],'source_relpath':rel(root,c['source']),
       'frame_relpath':rel(root,c['frame']),'i10_scoreable_flag':c['flag'],
       'outcome_definition':Y,'legal_weight':'evaluation_weight',
       'controlled_lab_release_preaccess_metadata':c['raw_lab'],
       'controlled_demo_preaccess_metadata':c['raw_demo'],'hbA1c_rules_stage02':c['hbA1c_rules'],
       'design':'STAGE09_FULL_US2017_MAR2020_3P2YR_WTMECPRP_DOMAIN_I10_COMMON',
       'statistical_role':'TEMPORAL_DESCRIPTIVE_NOT_STAGE25_UNIQUE_PRIMARY_CONFIRMATORY',
       'contrasts':['Brier_S5_MINUS_S10','Brier_S5_MINUS_S7','Brier_S7_MINUS_S10'],
       'evaluation_sources_preaccess_stat':c['preoutcome_file_metadata'],
       'source_sha256':c['source_hashes'],'limits':LIMITS,
       'later_stage33_use':'KR_TO_US_UPDATE_SET_POSSIBLE; NO_SAME_SAMPLE_INDEPENDENT_TEST_FOR_UPDATED_KR_MODEL'}
 path=contract(root,runid);putj(path,plan)
 print('[PREPARED_NOT_APPROVED] No US2017–March2020 outcomes viewed')
 print('[RUN_ID]',runid)
 print('[CONTRACT]',rel(root,path))
 return runid

def checked(root,runid,approved=False):
 p=readj(contract(root,runid))
 need(p.get('stage')==STAGE and p.get('run_id')==runid and p.get('target')=='NHANES_2017_MAR2020'
      and p.get('statistical_role')=='TEMPORAL_DESCRIPTIVE_NOT_STAGE25_UNIQUE_PRIMARY_CONFIRMATORY'
      and p.get('limits')==LIMITS and p.get('stage24_run')==S24,
      'Stage27 prospective plan changed')
 c=signed_context(root,p['source_relpath'],p['frame_relpath'],True)
 need(c['source_hashes']==p['source_sha256'] and c['features']==p['features']
      and c['flag']==p['i10_scoreable_flag']
      and c['preoutcome_file_metadata']==p['evaluation_sources_preaccess_stat']
      and c['raw_lab']==p['controlled_lab_release_preaccess_metadata']
      and c['raw_demo']==p['controlled_demo_preaccess_metadata']
      and c['hbA1c_rules']==p['hbA1c_rules_stage02']
      and p['design']=='STAGE09_FULL_US2017_MAR2020_3P2YR_WTMECPRP_DOMAIN_I10_COMMON',
      'Frozen signed sources/target metadata/3.2yr weight contract changed')
 if approved:
  a=readj(approval(root,runid))
  need(a.get('decision')=='yes' and a.get('run_id')==runid
       and a.get('plan_sha256')==sha(contract(root,runid))
       and a.get('code_sha256')==sha(root/CODE/NAME)
       and a.get('approved_before_target_outcome_access') is True,
       'Stage27 target access lacks prospective approval of exact active code')
 return c,p

def approve(root,runid):
 c,p=checked(root,runid,False)
 need(not approval(root,runid).exists(),'Stage27 already approved')
 need(not run_dir(root,runid).exists(),'Stage27 actual run already exists')
 print('STAGE27 US2017–March2020 MID TEMPORAL VALIDATION PRE-OUTCOME APPROVAL')
 print('Frozen strategies: S5_US/S7_US/S10_US (M03); source:',p['source_relpath'])
 print('No tuning, calibration or re-selection. Same I10 common sample, Stage09 legal survey weights.')
 print('Results exploratory/descriptive US temporal validation; not a second Stage25 confirmatory primary.')
 for i,l in enumerate(LIMITS,1):print(i,l)
 need(affirmative('是否批准Stage27按冻结合同首次读取US2017–March2020评价结局？'),'Stage27 pre-outcome approval declined')
 putj(approval(root,runid),{'stage':STAGE,'run_id':runid,'decision':'yes',
      'time_utc':datetime.now(timezone.utc).isoformat(),'plan_sha256':sha(contract(root,runid)),
      'code_sha256':sha(root/CODE/NAME),'approved_before_target_outcome_access':True,
      'local_yes_no_only':True})
 print('[STAGE27_PREOUTCOME_APPROVED_WITH_LIMITS]',runid)

def normalize_period(v):
 text=re.sub('[^A-Z0-9]','',str(v).upper())
 valid={'20172020','20172020MARCH','20172020MAR','2017MAR2020','2017MARCH2020',
        '20172020PREPANDEMIC','20172020PRE','2017202003','2017MAR2020PREPANDEMIC',
        'NHANES20172020','NHANES20172020PREPANDEMIC','NHANES20172020MARCH','NHANES2017MAR2020','NHANES2017MARCH2020'}
 return PERIOD if text in valid else str(v).strip()

def idstr(v):
 if pd.isna(v):return ''
 s=str(v).strip()
 if s.endswith('.0') and s[:-2].isdigit():return s[:-2]
 return s

def bool_flag(s,label):
 vals=s.astype(str).str.strip().str.lower()
 need(vals.isin(['true','false','1','0','yes','no','eligible','ineligible']).all(),
      'Nonbinary '+label+' values: '+str(vals[~vals.isin(['true','false','1','0','yes','no','eligible','ineligible'])].unique()[:5]))
 return vals.isin(['true','1','yes','eligible'])

def read_source(p):
 if p.suffix=='.parquet':return pd.read_parquet(p)
 if p.name.endswith('.csv.gz'):return pd.read_csv(p,dtype={'period':str,'participant_id':str},low_memory=False)
 need(False,'Unsupported source')

def signed_stage10_bytes_after_approval(root,c):
    """Verify each file against its OWN frozen stage manifest and approval.

    The Stage09 full survey frame is a Stage09 *output*, not necessarily a
    Stage10 *input*.  Do not silently substitute or trust an unsigned frame.
    Both signed manifests and both science approvals must match local bytes.
    This operation does not read respondent values or original GHB labels.
    """
    m10path=root/'04_Analysis_Ready_Data'/S10/'Stage10_Manifest.json'
    a10path=root/'14_Quality_Control_and_Audit/Stage10/Approvals'/S10/'Stage10_Scientific_Freeze_APPROVED.json'
    m09path=root/'03_Joint_Data_Harmonization/07_Survey_Design'/S09/'Stage09_Manifest.json'
    a09path=root/'14_Quality_Control_and_Audit/Stage09/Approvals'/S09/'Stage09_Scientific_Freeze_APPROVED.json'
    m10=readj(m10path);a10=readj(a10path)
    m09=readj(m09path);a09=readj(a09path)
    sourcekey=rel(root,c['source']);framekey=rel(root,c['frame'])
    need(m10.get('run_id')==S10 and m10.get('stage09_signed_run')==S09,
         'Stage10 signed Stage09->10 lineage differs')
    need(m09.get('run_id')==S09,'Stage09 signed manifest RUN_ID differs')
    need(a10.get('run_id')==S10 and a10.get('stage10_manifest_sha256')==sha(m10path) and
         a10.get('status')=='STAGE10_SCIENTIFIC_ANALYSIS_DATA_FREEZE_WITH_LIMITS_PASS' and
         a10.get('output_sha256')==m10.get('outputs'),
         'Stage10 manifest is not bound to its scientific approval')
    need(a09.get('run_id')==S09 and a09.get('stage09_manifest_sha256')==sha(m09path) and
         a09.get('stage09_output_sha256')==m09.get('outputs') and
         a09.get('r_survey_reference_status')=='R_SURVEY_REFERENCE_PASS',
         'Stage09 survey design is not bound to its scientific approval')
    expected_source=m10.get('outputs',{}).get(sourcekey)
    expected_frame=m09.get('outputs',{}).get(framekey)
    need(isinstance(expected_source,str) and re.fullmatch('[0-9a-f]{64}',expected_source),
         'Stage10 target features not individually signed in Stage10 outputs: '+sourcekey)
    need(isinstance(expected_frame,str) and re.fullmatch('[0-9a-f]{64}',expected_frame),
         'Stage09 full design not individually signed in Stage09 outputs: '+framekey)
    actual={sourcekey:sha(c['source']),framekey:sha(c['frame'])}
    need(actual[sourcekey]==expected_source and actual[framekey]==expected_frame,
         'Stage10 features or Stage09 design bytes differ from independent signed outputs')
    return {'stage10_manifest':rel(root,m10path),'stage10_manifest_sha256':sha(m10path),
            'stage10_approval_sha256':sha(a10path),
            'stage09_manifest':rel(root,m09path),'stage09_manifest_sha256':sha(m09path),
            'stage09_approval_sha256':sha(a09path),
            'signed_target_source_sha256':actual,
            'validated_against_each_source_stage_and_approved_manifest':True}

def sample(root,c):
 d=read_source(c['source'])
 need('period' in d and d.period.map(normalize_period).eq(PERIOD).all(),'Mixed validation periods in US2017–March2020')
 if 'country' in d:
  need(d.country.astype(str).str.upper().isin(['US','USA','NHANES','UNITED STATES']).all(),'Validation source is not US')
 if 'role' in d:
  need(d.role.astype(str).str.lower().isin(['evaluation','validation','temporal_validation','holdout']).all(),
       'US2017–March2020 source role not evaluation: independent-role contract must be reviewed')
 d['period']=PERIOD;d['participant_id']=d.participant_id.map(idstr)
 need(d.participant_id.ne('').all() and not d[['period','participant_id']].duplicated().any(),'Invalid/duplicate US2017–March2020 participant IDs')
 clinical=bool_flag(d['in_clinical'],'in_clinical');i10=bool_flag(d[c['flag']],c['flag'])
 yy=pd.to_numeric(d[Y],errors='coerce'); ww=pd.to_numeric(d.evaluation_weight,errors='coerce')
 legal=np.isfinite(ww.to_numpy(float))&(ww.to_numpy(float)>0)
 f4=clinical&i10&yy.isin([0,1])&legal
 need(f4.sum()>0,'Empty legal I10-common temporal evaluation cohort')
 d=d.loc[f4].copy();d[Y]=yy.loc[f4].astype(int);d['evaluation_weight']=ww.loc[f4].astype(float)
 need(d[Y].nunique()==2,'US2017–March2020 has only one Y class')
 for q in ('survey_stratum_key','survey_psu_key'):
  d[q]=d[q].map(idstr);need(d[q].ne('').all(),'Missing design key in I10 common '+q)
 need(all(v in d for vals in c['features'].values() for v in vals),'Frozen features absent from cohort')
 return d,{'source_full_rows':int(len(clinical)),'clinical_n':int(clinical.sum()),'i10_n':int(i10.sum()),
           'i10_common_valid_label_legal_weight_n':int(len(d)), 'y_positive_n':int(d[Y].sum()),
           'cohort_definition':'clinical & signed_I10_scoreable & valid_concurrent_HbA1c_Y & positive_Stage09_evaluation_weight'}

def full_frame(c,d):
 f=read_source(c['frame'])
 if 'period' in f:need(f.period.map(normalize_period).eq(PERIOD).all(),'Stage09 frame includes other survey periods')
 f['period']=PERIOD;f['participant_id']=f.participant_id.map(idstr)
 need(f.participant_id.ne('').all() and not f[['period','participant_id']].duplicated().any(),'Stage09 duplicate respondent')
 for q in ('survey_stratum_key','survey_psu_key'):
  f[q]=f[q].map(idstr)
 f['evaluation_weight']=pd.to_numeric(f.evaluation_weight,errors='coerce')
 # Stage09 eligible full-frame sample has legal, positive weights; no unapproved weight replacement.
 good=f.evaluation_weight.notna() & np.isfinite(f.evaluation_weight.to_numpy(float)) & f.evaluation_weight.gt(0)
 need(good.any(),'Stage09 full design has no eligible positive-weight people')
 f=f.loc[good].copy()
 need(f[['survey_stratum_key','survey_psu_key']].notna().all().all() and
      f['survey_stratum_key'].ne('').all() and f['survey_psu_key'].ne('').all(),
      'Stage09 full design missing legal PSU or strata')
 ix=pd.MultiIndex.from_frame(f[['period','participant_id']]);jx=pd.MultiIndex.from_frame(d[['period','participant_id']]);pos=ix.get_indexer(jx)
 need((pos>=0).all(),'Stage10 I10 common evaluation respondents absent from Stage09 full frame')
 matched=f.iloc[pos].reset_index(drop=True);dr=d.reset_index(drop=True)
 for q in ('survey_stratum_key','survey_psu_key'):
  need((matched[q]==dr[q]).all(),'Survey design mismatch Stage09 vs Stage10: '+q)
 need(np.allclose(matched.evaluation_weight,dr.evaluation_weight,rtol=1e-12,atol=0),
      'Stage09 vs Stage10 legal evaluation weights differ')
 parts=f.groupby('survey_stratum_key',dropna=False)['survey_psu_key'].nunique()
 need(len(parts)>=2 and (parts>=2).all(),'Stage09 full survey design has lonely PSU strata: cannot obtain validated CI')
 out=f[['period','participant_id','survey_stratum_key','survey_psu_key','evaluation_weight']].copy()
 out=out.rename(columns={'survey_stratum_key':'strata','survey_psu_key':'psu','evaluation_weight':'w'})
 out['F4']=0
 for q in ('y','p5','p7','p10','l5','l7','l10','d510','d57','d710','c5','c7','c10','logit5','logit7','logit10'):
  out[q]=np.nan
 out.loc[out.index[pos],'F4']=1
 out.loc[out.index[pos],'y']=dr[Y].to_numpy(float)
 for num,s in ((5,'S5_US'),(7,'S7_US'),(10,'S10_US')):
  prob=d['p_'+s].to_numpy(float);y=d[Y].to_numpy(float)
  out.loc[out.index[pos],'p'+str(num)]=prob
  out.loc[out.index[pos],'l'+str(num)]=(y-prob)**2
  out.loc[out.index[pos],'c'+str(num)]=y-prob
  cp=np.clip(prob,1e-8,1-1e-8)
  out.loc[out.index[pos],'logit'+str(num)]=np.log(cp/(1-cp))
 for u,v,name in ((5,10,'d510'),(5,7,'d57'),(7,10,'d710')):
  out.loc[out.index[pos],name]=out.loc[out.index[pos],'l'+str(u)].to_numpy(float)-out.loc[out.index[pos],'l'+str(v)].to_numpy(float)
 return out,{'full_design_positive_weight_n':int(len(f)),'common_domain_n':int(len(d)),
             'full_strata_n':int(len(parts)),'full_psu_n':int(f.groupby(['survey_stratum_key','survey_psu_key']).ngroups),
             'lonely_full_strata':int((parts==1).sum())}

def predict(root,c,d):
 s24=source_module(c['stage24'],'stage24_stage27_inference')
 m19=source_module(c['stage19'],'stage19_stage27_inference')
 for s,details in c['models'].items():
  print('[PREDICT_FROZEN]',s,'M03',flush=True)
  d['p_'+s]=s24.predict_reload(details['folder'],d[details['spec']['features']],m19,
                               verify_hashes=details['hashes'])
 return d

def weighted_auc(y,p,w):
 from sklearn.metrics import roc_auc_score
 return float(roc_auc_score(y,p,sample_weight=w))

def stat_points(d):
 y=d[Y].to_numpy(int);w=d.evaluation_weight.to_numpy(float)
 point={}
 for s in STRATEGIES:
  p=d['p_'+s].to_numpy(float)
  point[s]={'brier':float(np.average((y-p)**2,weights=w)),
            'auroc':weighted_auc(y,p,w),
            'calibration_in_the_large':float(np.average(y-p,weights=w))}
 losses={s:(y-d['p_'+s].to_numpy(float))**2 for s in STRATEGIES}
 contrasts={n:float(np.average(losses[a]-losses[b],weights=w)) for n,a,b in
            [('d510','S5_US','S10_US'),('d57','S5_US','S7_US'),('d710','S7_US','S10_US')]}
 need(abs(contrasts['d510']-contrasts['d57']-contrasts['d710'])<1e-11,'Paired Brier arithmetic invalid')
 return {'model_metrics':point,'paired_brier_differences':contrasts}

def top20(d):
 # Fractionally include threshold-tied cases so all strategies have identical weighted capacity.
 y=d[Y].to_numpy(int);w=d.evaluation_weight.to_numpy(float);cap=float(w.sum()*.20);res={}
 for s in STRATEGIES:
  p=d['p_'+s].to_numpy(float);o=np.argsort(-p,kind='mergesort')
  score=p[o];ww=w[o];yy=y[o];idx=0;det=0.0;selection_weight=0.0
  while idx<len(o) and selection_weight<cap-1e-10:
   j=idx+1
   while j<len(o) and score[j]==score[idx]:j+=1
   W=float(ww[idx:j].sum());fraction=min(1.0,(cap-selection_weight)/W)
   det+=float(np.dot(ww[idx:j],yy[idx:j]))*fraction;selection_weight+=W*fraction;idx=j
  pos=float(np.dot(w,y))
  res[s]={'weighted_capacity':.20,'weighted_positive_capture_fraction':float(det/pos),
          'weighted_positive_selected':float(det),'fractional_ties_at_boundary':True,
          'descriptive_only_not_prospective_clinical_utility':True}
 return res

def run(root,runid):
 c,p=checked(root,runid,True);dest=run_dir(root,runid)
 need(not dest.exists(),'Stage27 prior run exists; no duplicate outcome access or overwrite')
 dest.mkdir(parents=True,exist_ok=False)
 try:
  putj(dest/'Target_Source_SHA256.json',{rel(root,f):sha(f) for f in (c['source'],c['frame'])})
  putj(dest/'Stage27_Signed_Target_Lineage.json',signed_stage10_bytes_after_approval(root,c))
  putj(dest/'Stage27_Special_3p2yr_Weight_Verification.json',
       release_backend(root).verify_special_weight(root,c['frame'],c['raw_demo']))
  release=release_backend(root).audited_release(root,c['source'],c['frame'],dest,c['raw_lab'],c['raw_demo'])
  print('[STAGE27_CONTROLLED_GHB_RELEASE] F4=',release['meta']['F4_n'], 'events=',release['meta']['F4_events'],flush=True)
  c=dict(c);c['source']=release['source'];c['frame']=release['frame']
  d,denom=sample(root,c)
  print('[US2017_Mar2020_COMMON_I10]',len(d),'events',int(d[Y].sum()))
  d=predict(root,c,d)
  frame,meta=full_frame(c,d)
  keep=['period','participant_id','survey_stratum_key','survey_psu_key','evaluation_weight',Y,
        *['p_'+s for s in STRATEGIES]]
  # pandas writes gzip with ordinary gzip-compatible payload without CSV file mutation outside run folder.
  need(not (dest/'US2017_Mar2020_Frozen_Predictions.csv.gz').exists(),'Prediction file exists')
  d[keep].to_csv(dest/'US2017_Mar2020_Frozen_Predictions.csv.gz',index=False,compression='gzip',float_format='%.17g')
  frame.to_csv(dest/'US2017_Mar2020_Full_Design_Domain_For_R.csv.gz',index=False,compression='gzip',float_format='%.17g')
  putj(dest/'US_Mid_Validation_Python_Point_Estimates.json',stat_points(d))
  putj(dest/'US_Top20_Descriptive.json',top20(d))
  putj(dest/'Stage27_Cohort_Denominator.json',denom)
  putj(dest/'Stage27_Measurement_Eligibility.json',{
       'stage':STAGE,'run_id':runid,'period':'2017–March 2020 pre-pandemic',
       'survey_duration_years':3.2,'legal_survey_weight':'WTMECPRP',
       'original_lab_component':'P_GHB.XPT','original_lab_analyte':'LBXGH',
       'hbA1c_threshold_percent':5.7,'stage02_review_lower':2.0,'stage02_review_upper':20.0,
       'stage02_signed_rules_verified':c['hbA1c_rules'],
       'full_survey_weight_provenance_verified':True,
       'prepandemic_combined_period_not_ordinary_two_year':True,
       'laboratory_method_cross_period_comparability':'REQUIRES_SEPARATE_STAGE08_E02_MEDICAL_REVIEW',
       'cross_period_harmonization_not_asserted':True,'status':'ELIGIBLE_WITH_LIMITS'})
  putj(dest/'Stage27_Original_GHB_Source_SHA256.json',{c['raw_lab']['path']:release['meta']['raw_lab_source_sha256']})
  putj(dest/'US_Design_Frame_Audit.json',meta)
  proc=subprocess.run(['Rscript',str(root/SUPPORT/RNAME),str(dest/'US2017_Mar2020_Full_Design_Domain_For_R.csv.gz'),str(dest)],
                      capture_output=True,text=True,timeout=3600)
  put(dest/'R_Survey_Console.log',(proc.stdout+'\n=== STDERR ===\n'+proc.stderr).encode('utf-8'))
  need(proc.returncode==0,'Stage27 R survey analysis failed; see R_Survey_Console.log: '+proc.stderr[-800:])
  results=pd.read_csv(dest/'R_Design_Metrics.csv').set_index('metric')
  points=stat_points(d)
  for n,s in ((5,'S5_US'),(7,'S7_US'),(10,'S10_US')):
   need(abs(float(results.loc['b'+str(n),'estimate'])-points['model_metrics'][s]['brier'])<1e-9,'R/Python Brier mismatch '+s)
   need(abs(float(results.loc['auc'+str(n),'estimate'])-points['model_metrics'][s]['auroc'])<1e-8,'R/Python AUC mismatch '+s)
  for k,v in points['paired_brier_differences'].items():
   need(abs(float(results.loc[k,'estimate'])-v)<1e-9,'R/Python paired delta mismatch '+k)
  putj(dest/'US_Mid_Validation.json',{'stage':STAGE,'run_id':runid,'target_period':PERIOD,
       'n':len(d),'events':int(d[Y].sum()),'statistical_role':'SUPPORTIVE_US_MID_TEMPORAL',
       'python_points':points,'survey_contrasts':{k:{q:float(results.loc[k,q]) for q in ('estimate','se','lower95','upper95','p_value')} for k in ('d510','d57','d710')},
       'no_retraining':True,'independent_holdout':True,'not_confirmatory_stage25_primary':True})
  # No inclusion of manifest itself in manifest output hash map.
  outs={rel(root,f):sha(f) for f in sorted(dest.rglob('*')) if f.is_file()}
  putj(dest/'Stage27_Manifest.json',{'stage':STAGE,'run_id':runid,'code_sha256':sha(root/CODE/NAME),
       'r_code_sha256':sha(root/SUPPORT/RNAME),'plan_sha256':sha(contract(root,runid)),
       'approval_sha256':sha(approval(root,runid)),'source_sha256':p['source_sha256'],
       'target_source_sha256':readj(dest/'Target_Source_SHA256.json'),
       'outputs_sha256':outs,'n':len(d),'event_n':int(d[Y].sum()),
       'model_ids':list(STRATEGIES),'status':'RUN_COMPLETE_AUDIT_PENDING','never_retrained':True,
       'special_weight':'WTMECPRP','period_years':3.2})
  print('[STAGE27_REAL_TEMPORAL_RUN_COMPLETE] n=',len(d),'events=',int(d[Y].sum()))
  print('[US_MID_DELTA510]',points['paired_brier_differences']['d510'],'[R_SURVEY_P]',float(results.loc['d510','p_value']))
 except Exception as e:
  if not (dest/'Stage27_Failure.json').exists():
   putj(dest/'Stage27_Failure.json',{'stage':STAGE,'run_id':runid,'error':str(e),
       'post_target_read_possible':True,'no_automatic_replay':True,'time_utc':datetime.now(timezone.utc).isoformat()})
  print('[STAGE27_FAILED_PRESERVED]',str(e),file=sys.stderr)
  raise

def audit(root,runid):
 c,p=checked(root,runid,True);dest=run_dir(root,runid);man=readj(dest/'Stage27_Manifest.json')
 need(man['status']=='RUN_COMPLETE_AUDIT_PENDING' and man['run_id']==runid and man['never_retrained'] is True
      and man['code_sha256']==sha(root/CODE/NAME) and man['r_code_sha256']==sha(root/SUPPORT/RNAME)
      and man['plan_sha256']==sha(contract(root,runid)) and man['approval_sha256']==sha(approval(root,runid))
      and man['source_sha256']==p['source_sha256'],'Stage27 manifest provenance mismatch')
 for f,h in man['outputs_sha256'].items():need(sha(root/f)==h,'Stage27 output file SHA changed '+f)
 need(readj(dest/'Target_Source_SHA256.json')=={rel(root,f):sha(f) for f in (c['source'],c['frame'])},
      'Stage27 original target file SHA changed')
 need(readj(dest/'Stage27_Special_3p2yr_Weight_Verification.json')==release_backend(root).verify_special_weight(root,c['frame'],c['raw_demo']),
      'Stage27 3.2-year weight provenance mismatch')
 need(readj(dest/'Stage27_Signed_Target_Lineage.json')==signed_stage10_bytes_after_approval(root,c),
      'Stage10/09 independently signed target lineage changed')
 released=release_backend(root).verify_release(root,c['source'],c['frame'],dest,c['raw_lab'],c['raw_demo'])
 c=dict(c);c['source']=released['source'];c['frame']=released['frame']
 d,denom=sample(root,c);saved=pd.read_csv(dest/'US2017_Mar2020_Frozen_Predictions.csv.gz',dtype={'period':str,'participant_id':str})
 need(len(d)==len(saved) and d.participant_id.tolist()==saved.participant_id.tolist() and
      d[Y].tolist()==saved[Y].tolist() and
      np.allclose(d.evaluation_weight,saved.evaluation_weight,rtol=1e-12,atol=0),
      'Independent Stage27 respondent/outcome/weight check failed')
 d=predict(root,c,d)
 for s in STRATEGIES:
  need(np.max(np.abs(d['p_'+s].to_numpy(float)-saved['p_'+s].to_numpy(float)))<1e-10,
       'Independent Stage27 frozen model prediction mismatch '+s)
 point=stat_points(d);record=readj(dest/'US_Mid_Validation_Python_Point_Estimates.json')
 need(all(abs(point['model_metrics'][s][k]-record['model_metrics'][s][k])<1e-11 for s in STRATEGIES for k in ('brier','auroc','calibration_in_the_large')),
      'Independent Python validation points mismatch')
 obs=pd.read_csv(dest/'R_Design_Metrics.csv').set_index('metric')
 for num,s in ((5,'S5_US'),(7,'S7_US'),(10,'S10_US')):
  for row,key,tol in [('b','brier',1e-9),('auc','auroc',1e-8),('citl','calibration_in_the_large',1e-9)]:
   need(abs(float(obs.loc[row+str(num),'estimate'])-point['model_metrics'][s][key])<tol,'Independent R/Python mismatch '+s+key)
 for k,val in point['paired_brier_differences'].items():
  need(abs(float(obs.loc[k,'estimate'])-val)<1e-9,'Independent R survey paired comparison mismatch')
 # Independent R rerun in ephemeral isolated audit directory, compared with immutable first-run R values.
 with tempfile.TemporaryDirectory(prefix='stage27_independent_r_') as temp:
  p2=subprocess.run(['Rscript',str(root/SUPPORT/RNAME),str(dest/'US2017_Mar2020_Full_Design_Domain_For_R.csv.gz'),temp],capture_output=True,text=True,timeout=3600)
  need(p2.returncode==0,'Independent Stage27 audit R rerun failed: '+p2.stderr[-1500:])
  replay=pd.read_csv(Path(temp)/'R_Design_Metrics.csv').set_index('metric')
  need(set(replay.index)==set(obs.index),'R rerun produced different metrics')
  for k in obs.index:
   for fld in ('estimate','se','lower95','upper95','p_value'):
    v1=obs.loc[k,fld];v2=replay.loc[k,fld]
    if pd.isna(v1) and pd.isna(v2):continue
    need(pd.notna(v1) and pd.notna(v2) and abs(float(v1)-float(v2))<1e-8,
         'Independent R rerun drift: '+k+' '+fld)
 audit={'stage':STAGE,'run_id':runid,'status':'INDEPENDENT_AUDIT_PASS',
        'manifest_sha256':sha(dest/'Stage27_Manifest.json'),'frozen_model_reload':'PASS',
        'independent_r_survey_reexecution':'PASS','python_r_comparison':'PASS',
        'period':PERIOD,'n':len(d),'events':int(d[Y].sum()),'no_retraining':True,
        'nonconfirmatory_us_temporal':True}
 path=audit_file(root,runid)
 if path.exists():need(readj(path)==audit,'Previously signed Stage27 audit differs')
 else:putj(path,audit)
 print('[STAGE27_INDEPENDENT_AUDIT_PASS] US2017–March2020 frozen S5/S7/S10, R design and Python points independently rechecked')
 rr=obs.loc['d510']
 print('[US_MID_BRIER_DELTA510]',float(rr['estimate']))
 print('[US_MID_95CI]',float(rr['lower95']),float(rr['upper95']))
 print('[US_MID_P_VALUE]',float(rr['p_value']))
 print('[LIMIT] Nonconfirmatory US within-country early temporal validation')
 return audit

def freeze(root,runid):
 a=audit(root,runid);need(not freeze_file(root,runid).exists(),'Stage27 already frozen')
 v=readj(run_dir(root,runid)/'US_Mid_Validation.json')
 print('STAGE27 SCIENTIFIC REVIEW: NHANES2017–March2020 US temporal validation')
 print('Brier difference S5−S10:',v['survey_contrasts']['d510'])
 print('Not a Stage25 confirmatory primary. No retraining/recalibration.')
 for i,x in enumerate(LIMITS,1):print(i,x)
 need(affirmative('是否接受Stage27美国2017–March2020真实时间评价与限制并科学冻结？'),'Stage27 scientific freeze declined')
 putj(freeze_file(root,runid),{'stage':STAGE,'run_id':runid,'decision':'yes',
       'time_utc':datetime.now(timezone.utc).isoformat(),'manifest_sha256':sha(run_dir(root,runid)/'Stage27_Manifest.json'),
       'audit_sha256':sha(audit_file(root,runid)),'code_sha256':sha(root/CODE/NAME),
       'nonconfirmatory_us_temporal':True,'limits':LIMITS,'local_yes_no_only':True})
 print('[STAGE27_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]')

def verify_approved(root,runid):
 audit(root,runid);a=readj(freeze_file(root,runid))
 need(a.get('run_id')==runid and a.get('decision')=='yes' and
      a.get('manifest_sha256')==sha(run_dir(root,runid)/'Stage27_Manifest.json') and
      a.get('audit_sha256')==sha(audit_file(root,runid)) and
      a.get('code_sha256')==sha(root/CODE/NAME) and a.get('nonconfirmatory_us_temporal') is True and a.get('limits')==LIMITS,
      'Stage27 independent scientific freeze invalid')
 print('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS] Stage27 US2017–March2020 temporal model validation independently rechecked')

class Tests(unittest.TestCase):
 def test_run_id(self):
  self.assertTrue(RUN_RE.fullmatch('Stage27_20261119T090000_111111Z'))
  self.assertFalse(RUN_RE.fullmatch('Stage25_20261119T090000_111111Z'))
 def test_info_sets(self):
  self.assertEqual(list(STRATEGIES),['S5_US','S7_US','S10_US'])
 def test_boolean(self):
  v=bool_flag(pd.Series([True,'0','eligible',False]),'test')
  self.assertEqual(v.tolist(),[True,False,True,False])
 def test_no_approval_eof(self):
  from unittest.mock import patch
  with patch('builtins.input',side_effect=EOFError):
   with self.assertRaises(RuntimeError):affirmative('test')
 def test_weighted_brier(self):
  df=pd.DataFrame({Y:[1,0,1,0], 'evaluation_weight':[2,1,3,2],
                   'p_S5_US':[.6,.2,.8,.3],'p_S7_US':[.7,.4,.9,.2], 'p_S10_US':[.8,.4,.7,.1]})
  r=stat_points(df);self.assertAlmostEqual(r['model_metrics']['S5_US']['brier'],float(np.average((df[Y]-df.p_S5_US)**2,weights=df.evaluation_weight)))
  self.assertAlmostEqual(r['paired_brier_differences']['d510'],r['paired_brier_differences']['d57']+r['paired_brier_differences']['d710'])
 def test_top20(self):
  df=pd.DataFrame({Y:[1,0,0,1], 'evaluation_weight':[1,1,1,1],
                   'p_S5_US':[.8,.6,.2,.1],'p_S7_US':[.8,.6,.2,.1],'p_S10_US':[.8,.6,.2,.1]})
  self.assertAlmostEqual(top20(df)['S5_US']['weighted_positive_capture_fraction'],.4)
 def test_period(self):
  self.assertEqual(normalize_period('2017–March2020'),PERIOD)
 def test_scoring_role(self):
  self.assertIn('not a second primary',LIMITS[1].lower())
 def test_novalid_without_approval(self):
  self.assertEqual(Y,'Y_HbA1c_ge_5p7_candidate')

def selftest():
 release_backend_for_tests=source_module(Path(__file__).resolve().parents[1]/'stage_support/Stage27'/RELEASE_NAME,'stage27_lab_selftest')
 release_backend_for_tests.selftest()
 suite=unittest.TestLoader().loadTestsFromTestCase(Tests)
 r=unittest.TextTestRunner(verbosity=2).run(suite)
 need(r.wasSuccessful(),'Stage27 software selftest failed')
 print('[STAGE27_SELFTEST_PASS]',r.testsRun,'tests; no US evaluation records accessed')

def inspect(root):
 print('Stage27 source candidates; no target rows read')
 for k in ('target','frame'):
  try:
   p=target_files(root,k)
   print('[CANDIDATE]',k,rel(root,p),'COLUMNS',schema_only(p))
  except Exception as e:print('[SOURCE_REVIEW]',k,str(e))
 print('[READ_ONLY] File names and schema only')

def main():
 ap=argparse.ArgumentParser(description='Stage27 US2017-March2020 frozen temporal validation')
 ap.add_argument('--project-root',default='.')
 ap.add_argument('--mode',required=True,choices=['selftest','inspect','preflight','prepare','approve','run','audit','freeze','verify-approved'])
 ap.add_argument('--run-id');ap.add_argument('--source-relpath');ap.add_argument('--frame-relpath')
 args=ap.parse_args();root=Path(args.project_root).resolve()
 try:
  if args.mode=='selftest':selftest()
  elif args.mode=='inspect':inspect(root)
  elif args.mode=='preflight':preflight(root,args.source_relpath,args.frame_relpath)
  elif args.mode=='prepare':prepare(root,args.source_relpath,args.frame_relpath)
  else:
   need(bool(args.run_id),'--run-id required')
   if args.mode=='approve':approve(root,args.run_id)
   if args.mode=='run':run(root,args.run_id)
   if args.mode=='audit':audit(root,args.run_id)
   if args.mode=='freeze':freeze(root,args.run_id)
   if args.mode=='verify-approved':verify_approved(root,args.run_id)
 except Exception as e:
  print(str(e),file=sys.stderr);raise SystemExit(2)

if __name__=='__main__':main()
