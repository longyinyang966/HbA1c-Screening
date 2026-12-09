#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage29 | Cross-national input/medical measurement eligibility and overlap.

Design-based, descriptive, pre-transport gate, NOT an M0/M1/M2 model run.
Reads only preexisting Stage25/28 RELEASED feature columns (never lab/Y values).
No training, outcome read, score evaluation, reweighting, or model selection.
Stage08's C-grade/equivalence caveats remain, regardless of overlap.
Stage29 revision: strict Stage28 survey-period key canonicalization and F4
membership from *signed prediction IDs*, because the feature release includes
non-F4 respondents. The original failed run must remain preserved; this revised
source REQUIRES a NEW prospective prepare/approve run and is NOT compatible
with the earlier approval's code SHA256.
Modes: selftest, inspect, preflight, prepare, approve, run, audit, freeze, verify-approved.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, re, sys, unittest
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd

STAGE='Stage29'
NAME='Stage 29_Cross_National_Measurement_and_Overlap_Eligibility.py'
CODE=Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
RESULT=Path('07_Statistical_Results/Stage29')
QC=Path('14_Quality_Control_and_Audit/Stage29')
S08='Stage08_20261116T072454_674530Z'
S17='Stage17_20261117T114840580832Z'
S24='Stage24_20261118T121245_246704Z'
KR25='Stage25_20261119T021331_983705Z'
RUN_RE=re.compile(r'^Stage29_\d{8}T\d{6}_\d{6}Z$')
COUNTRIES=('KR2024','US2021_2023')
SETS={
 'I5':['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker'],
 'I7':['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker','I7_education_3level','I7_hypertension_history'],
 'I9':['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker','I7_education_3level','I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg'],
 'I10':['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker','I7_education_3level','I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
}
CATS={'I5_female','I5_current_smoker','I7_education_3level','I7_hypertension_history'}
NUMS=[x for x in SETS['I10'] if x not in CATS]
LIMITS=[
 'Stage29 is descriptive pre-transport admission for Stages30-34, not a model fitting, prediction, Brier comparison or new primary hypothesis.',
 'Only original signed Stage08 medical measurement matrix and independent Stage17/24 frozen parent models are accepted.',
 'Only the previously audited Stage25 KR2024 F4 and Stage28 US2021-2023 I10-common target FEATURE columns are read. Laboratory Y and raw HbA1c values are never read at Stage29.',
 'Stage25 Korean interview weight wt_itvex and Stage28 NHANES2021-2023 phlebotomy WTPH2YR are period- and survey-specific; they cannot be pooled, swapped or taken as equivalent.',
 'Stage08 original C-grade measurement warnings, especially HbA1c, waist circumference, blood pressure, education, and sedentary question wording, are not resolved by matching column names or common support.',
 'Stage08 cross-national transport is SUPPORT_ONLY_WITH_CAVEATS unless a separately signed measurement study establishes stronger comparability; no automatic unconditional approval.',
 'Marginal 1st-99th percentile support and joint marginal support are descriptive. They do not demonstrate high-dimensional positivity, clinical measurement interchangeability or causal transportability.',
 'U.S. and Korean percentages are independently weighted within survey; never mix absolute weights to estimate a pooled population prevalence.',
 'Stage29 does not change models, lab labels, original Stage09/10 design, prior audits, information sets, statistical hierarchy or 38 formal figures.',
 'Stage25/28 scientific freezes and independent audit evidence are prerequisites; Stage28 cannot be assumed successful from the existence of an installer ZIP.',
 'All Stage29 downstream migration must preserve input definition caveats and prospective separation of M1/M2 update data from independent target evaluation.',
 'Local yes/no is a recorded researcher approval, not cryptographically verified identity.'
]


def need(cond,msg):
 if not bool(cond):raise RuntimeError('[STAGE29_BLOCK] '+str(msg))

def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')

def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()

def rel(root,p):
 p=Path(p).resolve();need(p.is_relative_to(root.resolve()),'Path escapes project '+str(p))
 return p.relative_to(root.resolve()).as_posix()

def jbytes(x):return (json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode('utf-8')

def putj(path,obj):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('xb') as f:f.write(jbytes(obj))

def readj(path):
 path=Path(path);need(path.is_file(),'Missing '+str(path))
 r=json.loads(path.read_text(encoding='utf-8-sig'));need(isinstance(r,dict),'Expected JSON object in '+str(path));return r

def affirmative(text):
 try:r=input(text+' 输入 yes/no：').strip().lower()
 except EOFError as exc:raise RuntimeError('[STAGE29_BLOCK] Researcher approval requires an interactive terminal') from exc
 need(r in ('yes','no'),'Only explicit yes/no accepted')
 return r=='yes'

def rdir(root,run):need(RUN_RE.fullmatch(run or ''),'Invalid RUN_ID');return root/RESULT/run

def contract(root,run):return root/QC/'Contracts'/run/'Stage29_Prospective_Eligibility_Plan.json'

def approval(root,run):return root/QC/'Approvals'/run/'Stage29_Eligibility_Approval.json'

def auditfile(root,run):return root/QC/'Independent_Audits'/run/'Stage29_Independent_Audit.json'

def freeze(root,run):return root/QC/'Scientific_Freeze'/run/'Stage29_Scientific_Freeze_APPROVED.json'


def unique_stage28(root):
 base=root/'07_Statistical_Results/Stage28'
 runs=sorted(p for p in base.glob('Stage28_*') if p.is_dir() and (p/'Stage28_Manifest.json').is_file()) if base.is_dir() else []
 valid=[]
 for run in runs:
  a=root/'14_Quality_Control_and_Audit/Stage28/Independent_Audits'/run.name/'Stage28_Independent_Audit.json'
  f=root/'14_Quality_Control_and_Audit/Stage28/Scientific_Freeze'/run.name/'Stage28_Scientific_Freeze_APPROVED.json'
  if a.is_file() and f.is_file():valid.append(run)
 need(len(valid)==1,'Expected exactly one Stage28 independently audited AND scientifically frozen US2021-2023 run; found '+str([p.name for p in valid])+'. Complete Stage28 audit/freeze first; do NOT create a second run.')
 return valid[0]


def stage08_paths(root):
 base=root/'03_Joint_Data_Harmonization/08_Measurement_Equivalence/Outputs'/S08
 files={'matrix':base/'Measurement_Equivalence_Matrix.csv',
        'i9_contract':base/'I9_Sensitivity_Contract.json',
        'i9_admission':root/'03_Joint_Data_Harmonization/08_Measurement_Equivalence/Outputs/I9_Prespecified_Admission.csv'}
 for label,p in files.items():need(p.is_file(),'Stage08 signed medical evidence missing '+label+': '+str(p))
 return files


def verify_parent_frozen(root):
 s17=root/'05_Modeling_and_Validation/01_Korea_Experiments'/S17
 m17=s17/'Freeze_Manifest.json'
 approved17=sorted((root/'14_Quality_Control_and_Audit/Stage17/Approvals/Scientific_Freeze'/S17).glob('Stage17_Scientific_Freeze_APPROVED*.json'))
 need(len(approved17)==1,'Expected one signed Korean Stage17 scientific approval')
 a17=readj(approved17[0]);m=readj(m17)
 need(S17 in json.dumps(a17,ensure_ascii=False),'Stage17 approval does not bind KR champion run')
 digests=[v for k,v in a17.items() if 'manifest' in k.lower() and 'sha' in k.lower() and isinstance(v,str) and re.fullmatch('[a-f0-9]{64}',v)]
 need(digests and all(v==sha(m17) for v in digests),'Stage17 approval/manifest hash mismatch')
 reg=readj(s17/'KR_Frozen_S5_S7_S10.json')
 need(reg.get('run_id')==S17,'Stage17 champion registry mismatch')
 for s,method in [('S5_KR','M29'),('S7_KR','M24'),('S10_KR','M29')]:
  need(reg.get('frozen_winners',{}).get(s,{}).get('method_id')==method,'KR frozen strategy differs: '+s)
  need((s17/'Models'/s/'Model_Descriptor.json').is_file(),'Missing KR frozen model descriptor '+s)
 s24=root/'05_Modeling_and_Validation/02_US_Experiments'/S24
 m24=s24/'Stage24_Manifest.json'
 ap24=root/'14_Quality_Control_and_Audit/Stage24/Approvals'/S24/'Stage24_Scientific_Freeze_APPROVED.json'
 a24=readj(ap24);mm=readj(m24)
 need(a24.get('decision')=='yes' and a24.get('manifest_sha256')==sha(m24) and mm.get('run_id')==S24,
      'US Stage24 scientific approval/manifest mismatch')
 for s in ('S5_US','S7_US','S10_US'):
  meta=readj(s24/'Models'/s/'Fit_Meta.json');spec=readj(s24/'Models'/s/'Model_Spec.json')
  need(meta.get('method_id')=='M03' and spec.get('method_id')=='M03','US frozen strategy not M03 '+s)
 return {'stage17_manifest':m17,'stage17_approval':approved17[0],
         'stage17_registry':s17/'KR_Frozen_S5_S7_S10.json',
         'stage24_manifest':m24,'stage24_approval':ap24}


def verify_audited_target(root,stage,dirpath):
 run=dirpath.name
 man=dirpath/f'{stage}_Manifest.json';m=readj(man);need(m.get('run_id')==run,'Target run/manifest mismatch '+stage)
 ap=root/'14_Quality_Control_and_Audit'/stage/'Approvals'/run/f'{stage}_PreOutcome_Approval.json'
 au=root/'14_Quality_Control_and_Audit'/stage/'Independent_Audits'/run/f'{stage}_Independent_Audit.json'
 fr=root/'14_Quality_Control_and_Audit'/stage/'Scientific_Freeze'/run/f'{stage}_Scientific_Freeze_APPROVED.json'
 a=readj(ap);audit=readj(au);z=readj(fr)
 need(a.get('decision')=='yes','Original target label access not approved '+stage)
 need(audit.get('status')=='INDEPENDENT_AUDIT_PASS' and audit.get('manifest_sha256')==sha(man),
      'Independent target audit hash invalid '+stage)
 need(z.get('decision')=='yes' and z.get('manifest_sha256')==sha(man) and z.get('audit_sha256')==sha(au),
      'Target scientific freeze missing/mismatch '+stage)
 if stage=='Stage25':
  need(m.get('controlled_release') is True and m.get('retraining') is False,'Stage25 not controlled-release frozen')
  if m.get('continuation_from_original_release') is True:
   am=root/'14_Quality_Control_and_Audit/Stage25/Amendments'/run/'Stage25_PostRelease_Technical_Amendment.json'
   need(am.is_file() and m.get('post_release_amendment_sha256')==sha(am),
        'Stage25 first-release repair record absent/mismatch')
 else:
  need(m.get('special_weight')=='WTPH2YR' and m.get('never_retrained') is True,'Stage28 wrong weight/fit')
 return {'manifest':man,'approval':ap,'audit':au,'freeze':fr}


def read_schema(p):
 import pyarrow.parquet as pq
 return pq.ParquetFile(p).schema_arrow.names


def evidence(root):
 root=root.resolve()
 active=root/CODE/NAME
 need(active.resolve()==Path(__file__).resolve(),'Stage29 single ACTIVE path mismatch')
 names=list((root/CODE).glob('Stage 29*.py'))+list((root/CODE).glob('Stage29*.py'))
 need(len(names)==1 and names[0].resolve()==active.resolve(),'Multiple Stage29 ACTIVE sources')
 stage08=stage08_paths(root);parents=verify_parent_frozen(root)
 kr=root/'07_Statistical_Results/Stage25'/KR25
 us=unique_stage28(root)
 targets={**{'KR_'+k:v for k,v in verify_audited_target(root,'Stage25',kr).items()},
          **{'US_'+k:v for k,v in verify_audited_target(root,'Stage28',us).items()}}
 source_kr=kr/'Controlled_Release/Stage25_KR2024_F4_Clinical_Release.parquet'
 source_us=us/'Controlled_Release/Stage28_US2021_2023_Clinical_With_Frozen_Y.parquet'
 pred_us=us/'US2021_2023_Frozen_Predictions.csv.gz'
 krcount=kr/'Controlled_Release/Stage25_Release_Denominator_Manifest.json'
 uscount=us/'Controlled_Release/Stage28_Release_Denominator_Manifest.json'
 meas_kr=kr/'Target_Source_SHA256.json'
 meas_us=us/'Stage28_Measurement_Eligibility.json'
 for p in (source_kr,source_us,pred_us,krcount,uscount,meas_kr,meas_us):
  need(p.is_file(),'Previously approved target evidence missing '+str(p))
 mk=readj(krcount);mu=readj(uscount);ms=readj(meas_us)
 need(mk.get('definition','').find('wt_itvex')>=0 and int(mk.get('f4_n',0))>0,
      'KR2024 legal clinical weight/denominator not verified')
 need(mu.get('official_lab_weight')=='WTPH2YR' and mu.get('weight_applied_in_release_only') is True and
      int(mu.get('F4_n',0))>0 and ms.get('official_lab_weight')=='WTPH2YR',
      'US2021-2023 phlebotomy weight/denominator mismatch')
 # Verify the released source is exactly sealed by the independently signed run manifest.
 for stage,run,p in (('Stage25',kr,source_kr),('Stage28',us,source_us)):
  man=readj(run/f'{stage}_Manifest.json')
  key='output_sha256' if stage=='Stage25' else 'outputs_sha256'
  h=man.get(key,{})
  need(h.get(rel(root,p))==sha(p),'Controlled source changed from independently audited manifest: '+str(p))
 # If stage28 release manifest has source SHA, check it independently.
 need(mu.get('release_feature_sha256')==sha(source_us),'Stage28 signed release feature SHA mismatch')
 # The exact F4 prediction-ID registry must also match the independent Stage28
 # frozen MANIFEST, not merely the newly prepared Stage29 prospective plan.
 stage28_manifest=readj(us/'Stage28_Manifest.json')
 need(stage28_manifest.get('outputs_sha256',{}).get(rel(root,pred_us))==sha(pred_us),
      'Stage28 frozen F4 prediction-ID file is not sealed by Stage28 signed manifest')
 cols=('period','participant_id','evaluation_weight','survey_stratum_key','survey_psu_key',*SETS['I10'])
 for label,p in [('KR2024',source_kr),('US2021_2023',source_us)]:
  schema=set(read_schema(p));need(set(cols).issubset(schema),'Stage29 signed '+label+' feature schema incomplete: '+str(set(cols)-schema))
 need('F4' in read_schema(source_kr),'KR F4 eligibility not sealed')
 # Stage29 NEVER loads the outcome column, no raw lab/repredictions.
 inputs={'stage29_code':active,**stage08,**parents,**targets,
         'KR_release_features':source_kr,'KR_release_denominator':krcount,'KR_original_seal':meas_kr,
         'US_release_features':source_us,'US_release_denominator':uscount,'US_target_measurement':meas_us,
         'US_prediction_ids':pred_us}
 return {'kr_dir':kr,'us_dir':us,'us_run':us.name,'inputs':inputs,'source_kr':source_kr,
         'source_us':source_us,'pred_us':pred_us,'kr_n':int(mk['f4_n']),'us_n':int(mu['F4_n']),
         'source_hashes':{rel(root,p):sha(p) for p in inputs.values()}}


def medical_rows(root,c):
 mat=c['inputs']['matrix']
 with mat.open('r',encoding='utf-8-sig',newline='') as f:
  rows=list(csv.DictReader(f))
 need(len(rows)>=10,'Stage08 measurement matrix has insufficient rows')
 fields=list(rows[0]);need(len(fields)>=2,'Stage08 matrix schema invalid')
 # Preserve the matrix as signed; exact Stage08 column labels may be Korean, English or original variable codes.
 # Store only counts/schema/hash + caveats, not reinterpret source labels.
 return {'stage08_matrix_rows':len(rows),'stage08_matrix_headers':fields,
         'stage08_matrix_sha256':sha(mat),'original_source_values_not_regraded':True,
         'signed_stage08_full_equivalence_not_established':True,
         'preexisting_grade':'C_SUPPORT_ONLY_WITH_CAVEATS',
         'priority_measurement_uncertainties':['HbA1c lab methods US↔KR','waist measurement protocols',
             'blood pressure devices/aggregation','sedentary questionnaire scope','education category comparability'],
         'not_a_clinical_measurement_bridge_study':True}


def weights(x):
 w=np.asarray(x,dtype=float)
 need(np.isfinite(w).all() and (w>0).all(),'Nonpositive/nonfinite signed survey evaluation weights')
 return w


def wmean(x,w):return float(np.sum(x*w)/np.sum(w))

def wquant(x,w,q):
 x=np.asarray(x,dtype=float);w=weights(w)
 need(np.isfinite(x).all() and len(x)==len(w) and len(x)>0,'Invalid weighted quantile inputs')
 ix=np.argsort(x,kind='mergesort');v=x[ix];weightsorted=w[ix]
 return float(v[np.searchsorted(np.cumsum(weightsorted),q*np.sum(weightsorted),side='left').clip(0,len(v)-1)])


def normalize_id(s):
 q=s.astype(str).str.strip()
 need(q.ne('').all() and ~q.isin(['nan','None']).any(),'Missing IDs')
 return q


# US Stage28 release is a FULL clinically controlled source (e.g. 6309 rows),
# whereas its independently audited frozen prediction registry is the I10-common
# F4 target domain (e.g. 4572 rows). Matching MUST be done by signed F4 keys.
# The two observed signed Stage28 encodings of the SAME period differ only in
# punctuation: 2021_2023 (release) versus 2021-2023 (predictions).
# This strict, stage-specific canonicalization does not alter either source file.
US_PERIOD_CANONICAL='2021-2023'
US_PERIOD_ALIASES=frozenset(('2021_2023','2021-2023'))


def us_period_keys(s):
 q=s.astype(str).str.strip()
 need(q.isin(US_PERIOD_ALIASES).all(),
      'Unexpected Stage28 US period key: '+str(sorted(q.unique().tolist())[:10]))
 return pd.Series(US_PERIOD_CANONICAL,index=s.index,dtype='object')


def select_us_stage28_signed_f4(released_features,prediction_keys,expected_f4_n):
 """Select EXACT pre-frozen US F4 IDs; never read target Y or probabilities.

 First, canonicalize only the two documented aliases for the same survey
 period. Then require every signed F4 prediction ID to appear exactly once in
 the full, independently audited released feature frame. Extra released rows
 are retained upstream as provenance, NOT silently included in Stage29 F4.
 """
 us=released_features.copy()
 pred=prediction_keys.copy()
 need(set(('period','participant_id')).issubset(us.columns) and
      set(('period','participant_id')).issubset(pred.columns),'Stage28 ID keys missing')
 need(len(us)>=expected_f4_n,'Stage28 released feature frame smaller than signed F4 count')
 need(len(pred)==expected_f4_n,
      'Stage28 frozen F4 prediction count differs from signed denominator')
 us['period']=us_period_keys(us['period'])
 pred['period']=us_period_keys(pred['period'])
 us['participant_id']=normalize_id(us['participant_id'])
 pred['participant_id']=normalize_id(pred['participant_id'])
 keys=['period','participant_id']
 need(not us[keys].duplicated().any(),
      'Duplicate Stage28 released identifiers after strictly normalizing period')
 need(not pred[keys].duplicated().any(),
      'Duplicate frozen Stage28 F4 prediction identifiers after normalization')
 # The right side has exactly one match per F4 key or processing is BLOCKED.
 selected=pred.merge(us,on=keys,how='left',validate='one_to_one',indicator=True,sort=False)
 need(selected['_merge'].eq('both').all(),
      'Stage28 signed F4 prediction IDs absent from full released feature frame')
 need(len(selected)==expected_f4_n,
      'Stage28 normalized F4 matched count differs from signed denominator')
 return selected.drop(columns=['_merge'])


def load_feature_only(c):
 # Deliberately read only feature, legal survey-design and F4 columns.
 # Never access Y_HbA1c, raw lab observations or prediction probabilities.
 core=['period','participant_id','evaluation_weight','survey_stratum_key','survey_psu_key',*SETS['I10']]
 kr=pd.read_parquet(c['source_kr'],columns=core+['F4'])
 kr=kr.loc[pd.to_numeric(kr.F4,errors='coerce').eq(1),core].copy()
 us_full=pd.read_parquet(c['source_us'],columns=core)
 pred=pd.read_csv(c['pred_us'],usecols=['period','participant_id'],
                  dtype={'period':str,'participant_id':str})
 kr['participant_id']=normalize_id(kr['participant_id'])
 kr['period']=kr['period'].astype(str).str.strip()
 need(not kr[['period','participant_id']].duplicated().any(),
      'Duplicate Korean approved F4 participants')
 us=select_us_stage28_signed_f4(us_full,pred,c['us_n'])
 need(len(kr)==c['kr_n'] and len(us)==len(pred)==c['us_n'],
      'Audited released targets are not the original full I10-common/F4 cohorts')
 need(kr['period'].nunique()==us['period'].nunique()==1,
      'Multiple periods in signed target cohorts')
 for label,d in [('KR',kr),('US',us)]:
  weights(d.evaluation_weight)
  need(d[['survey_psu_key','survey_stratum_key']].notna().all().all(),
       'Missing original design keys '+label)
  need(d[SETS['I10']].notna().all().all(),
       'F4/I10-common cohort missing frozen predictors '+label)
  for f in NUMS:
   x=pd.to_numeric(d[f],errors='coerce').to_numpy(float)
   need(np.isfinite(x).all(),'Nonfinite numeric '+label+' '+f)
 return {'KR2024':kr,'US2021_2023':us}


def compute_overlap(frames):
 rows=[];joint={};denoms={}
 for name,df in frames.items():
  w=weights(df['evaluation_weight']);denoms[name]={'n':int(len(df)), 'sum_design_weight':float(np.sum(w)),
                  'unique_strata':int(df.survey_stratum_key.nunique()),
                  'unique_psus':int(df[['survey_stratum_key','survey_psu_key']].drop_duplicates().shape[0])}
 for fname in SETS['I10']:
  a=frames['KR2024'];b=frames['US2021_2023'];wa=weights(a.evaluation_weight);wb=weights(b.evaluation_weight)
  if fname in CATS:
   sa=a[fname].astype(str).str.strip();sb=b[fname].astype(str).str.strip()
   ca=set(sa);cb=set(sb);common=ca&cb
   mask_a=sa.isin(common).to_numpy();mask_b=sb.isin(common).to_numpy()
   stats={'feature':fname,'kind':'categorical','KR2024_categories':sorted(ca),
     'US2021_2023_categories':sorted(cb),'shared_categories':sorted(common),
     'KR_weighted_shared_category_fraction':wmean(mask_a.astype(float),wa),
     'US_weighted_shared_category_fraction':wmean(mask_b.astype(float),wb),
     'measurement_definition_equivalence':'UNPROVEN'}
  else:
   xa=pd.to_numeric(a[fname]).to_numpy(float);xb=pd.to_numeric(b[fname]).to_numpy(float)
   qak=[wquant(xa,wa,v) for v in (.01,.5,.99)];qbk=[wquant(xb,wb,v) for v in (.01,.5,.99)]
   # Joint marginal support requires BOTH population-specific [1st,99th] intervals.
   lo=max(qak[0],qbk[0]);hi=min(qak[2],qbk[2]);valid=lo<=hi
   mask_a=((xa>=lo)&(xa<=hi)) if valid else np.zeros(len(xa),dtype=bool)
   mask_b=((xb>=lo)&(xb<=hi)) if valid else np.zeros(len(xb),dtype=bool)
   stats={'feature':fname,'kind':'continuous','KR2024_weighted_q01_q50_q99':qak,
     'US2021_2023_weighted_q01_q50_q99':qbk,
     'intersect_q01_q99':([lo,hi] if valid else None),
     'KR_weighted_in_intersect_fraction':wmean(mask_a.astype(float),wa),
     'US_weighted_in_intersect_fraction':wmean(mask_b.astype(float),wb),
     'measurement_definition_equivalence':'UNPROVEN'}
  rows.append(stats);joint[fname]={'KR2024':mask_a,'US2021_2023':mask_b}
 summary={}
 for label,df in frames.items():
  w=weights(df.evaluation_weight)
  summary[label]={'n':int(len(df)),'sum_design_weight':float(np.sum(w))}
  for info,features in SETS.items():
   z=np.logical_and.reduce([joint[f][label] for f in features]);summary[label][info]={
     'all_features_in_marginal_shared_support_n':int(z.sum()),
     'all_features_in_marginal_shared_support_unweighted_fraction':float(z.mean()),
     'all_features_in_marginal_shared_support_weighted_fraction':wmean(z.astype(float),w)}
 return rows,summary,denoms


def inspect(root):
 print('Stage29 | read-only dependencies, no cohort rows or outcome values')
 for p in [root/'03_Joint_Data_Harmonization/08_Measurement_Equivalence/Outputs'/S08/'Measurement_Equivalence_Matrix.csv',
           root/'07_Statistical_Results/Stage25'/KR25/'Stage25_Manifest.json']:
  print('[SOURCE]',p.relative_to(root),'FOUND' if p.is_file() else 'MISSING')
 p=root/'07_Statistical_Results/Stage28'
 if p.is_dir():
  for x in sorted(p.glob('Stage28_*')):
   if x.is_dir():print('[STAGE28_RUN]',x.name,'MANIFEST', (x/'Stage28_Manifest.json').is_file())
 else:print('[STAGE28_PENDING] No locally executed Stage28 results; ZIP alone is insufficient')
 print('[NO_LABEL_READ] Inspect only path existence')


def preflight(root):
 c=evidence(root);m=medical_rows(root,c)
 print('[STAGE29_SIGNED_STAGE08]',m['stage08_matrix_rows'],'source measurement entries')
 print('[STAGE29_SIGNED_CHAMPIONS] Stage17 KR + Stage24 US')
 print('[STAGE29_AUDITED_TARGETS] Stage25',KR25,'Stage28',c['us_run'])
 print('[STAGE29_SAMPLING_WEIGHTS] KR wt_itvex / US WTPH2YR; no pooling')
 print('[STAGE29_MEDICAL_ADMISSION] SUPPORT_ONLY_WITH_CAVEATS; equivalence unproven')
 print('[STAGE29_PREFLIGHT_PASS] Provenance verified without reading cohort rows or HbA1c labels')
 return c,m


def prepare(root):
 c,m=preflight(root)
 run='Stage29_'+stamp();plan={
  'stage':STAGE,'run_id':run,'approval_timing':'BEFORE_STAGE29_FEATURE_OVERLAP_ANALYSIS',
  'analysis_role':'DESCRIPTIVE_SUPPORTIVE_CROSS_NATIONAL_ELIGIBILITY',
  'target_runs':{'KR':KR25,'US':c['us_run']},'country_specific_weights':{'KR':'wt_itvex','US':'WTPH2YR'},
  'frozen_information_sets':SETS,'marginal_overlap_rule':'country-specific survey-weighted 1st–99th percentile intersection; categorical observed-level intersection',
  'joint_rule':'intersection of all univariate shared-support masks per information set; NOT joint positivity proof',
  'input_sha256':c['source_hashes'],'stage08_measurement_matrix_sha256':m['stage08_matrix_sha256'],
  'labels_ever_accessed_by_stage29':False,'models_fitted_by_stage29':False,
  'medical_grade_not_promoted':'C_SUPPORT_ONLY_WITH_CAVEATS',
  'study_limits':LIMITS,'no_source_rewrite':True}
 putj(contract(root,run),plan)
 print('[STAGE29_PREPARED_NOT_APPROVED]',run)
 print('[STAGE29_CONTRACT]',rel(root,contract(root,run)))
 return run


def checked(root,run,approved):
 c,m=preflight(root);p=readj(contract(root,run))
 need(p.get('run_id')==run and p.get('stage')==STAGE and p.get('input_sha256')==c['source_hashes'],
      'Prospectively pinned Stage29 inputs changed')
 need(p.get('stage08_measurement_matrix_sha256')==m['stage08_matrix_sha256'] and
      p.get('target_runs')=={'KR':KR25,'US':c['us_run']} and
      p.get('frozen_information_sets')==SETS and p.get('study_limits')==LIMITS,
      'Medical/overlap plan changed')
 if approved:
  a=readj(approval(root,run));need(a.get('decision')=='yes' and a.get('plan_sha256')==sha(contract(root,run))
      and a.get('code_sha256')==sha(root/CODE/NAME),'Stage29 original approval/source mismatch')
 return c,m,p


def approve(root,run):
 c,m,p=checked(root,run,False)
 print('STAGE29 CROSS-NATIONAL MEDICAL/INPUT ELIGIBILITY: NO LAB LABEL ACCESS, NO RE-FIT')
 for i,t in enumerate(LIMITS,1):print(i,t)
 need(affirmative('是否接受Stage29跨国医学准入为C层支持性、并在既定数据上进行仅特征重叠分析？'),
      'Researcher declined Stage29 approval')
 putj(approval(root,run),{'stage':STAGE,'run_id':run,'decision':'yes','plan_sha256':sha(contract(root,run)),
      'code_sha256':sha(root/CODE/NAME),'recorded_utc':datetime.now(timezone.utc).isoformat(),
      'no_new_target_outcome_access':True,'local_yes_no_only':True})
 print('[STAGE29_FEATURE_ANALYSIS_APPROVED_WITH_LIMITS]',run)


def run(root,runid):
 c,m,p=checked(root,runid,True);dest=rdir(root,runid)
 need(not dest.exists(),'Stage29 result exists; do not overwrite. Run --mode audit instead.')
 dest.mkdir(parents=True,exist_ok=False)
 try:
  frames=load_feature_only(c)
  rows,summary,denoms=compute_overlap(frames)
  print('[STAGE29_TARGETS_FEATURE_ONLY] KR',len(frames['KR2024']),'US',len(frames['US2021_2023']))
  eligibility={'stage':STAGE,'run_id':runid,'status':'SUPPORT_ONLY_WITH_CAVEATS',
    'not_unconditional_cross_country_measurement_equivalence':True,
    'medical':m,'source_target_runs':p['target_runs'],
    'weight_modes':p['country_specific_weights'],
    'sample_counts':denoms,'input_constructs':SETS,
    'directional_eligibility':{
      'US_to_KR_M0':{'target':'KR2024','source':'US2011-2014','medical_admission':'C_SUPPORT_ONLY_WITH_CAVEATS','unrestricted_transport_approved':False},
      'KR_to_US_M0':{'target':'US2021-2023','source':'KR2022-2023','medical_admission':'C_SUPPORT_ONLY_WITH_CAVEATS','unrestricted_transport_approved':False}},
    'outcome_values_accessed':False,'prediction_values_accessed':False,
    'US_F4_membership_source':'Stage28 independently audited frozen prediction IDs only',
    'US_release_full_frame_is_not_F4':True,
    'US_period_keys_strict_aliases':['2021_2023','2021-2023'],
    'signed_US_F4_n':c['us_n'],
    'do_not_attribute_transport_differences_to_measurement_automatically':True,
    'limits':LIMITS}
  overlap={'stage':STAGE,'run_id':runid,'kind':'DESCRIPTIVE_MARGINAL_COMMON_SUPPORT',
    'weights_normalized_within_each_country':True,
    'quantile_rule':'Weighted percentile [0.01,0.99] intersection; category exact observed-code overlap',
    'not_a_joint_covariate_density_or_causal_positivity_test':True,
    'variable_summary':rows,'information_set_joint_marginal_support':summary,
    'unweighted_and_weighted_statistics_descriptive_only':True,
    'does_not_certify_same_variable_meaning_across_countries':True}
  putj(dest/'Cross_National_Eligibility.json',eligibility)
  putj(dest/'Overlap_Analysis.json',overlap)
  pd.DataFrame(rows).to_csv(dest/'Overlap_Variable_Summary.csv',index=False,encoding='utf-8-sig')
  outs={rel(root,x):sha(x) for x in dest.iterdir() if x.is_file()}
  putj(dest/'Stage29_Manifest.json',{'stage':STAGE,'run_id':runid,'status':'RUN_COMPLETE_AUDIT_PENDING',
    'input_sha256':p['input_sha256'],'plan_sha256':sha(contract(root,runid)),
    'approval_sha256':sha(approval(root,runid)),'code_sha256':sha(root/CODE/NAME),
    'output_sha256':outs,'zero_target_outcome_access':True,'zero_model_fitting':True,
    'medical_grade':'C_SUPPORT_ONLY_WITH_CAVEATS'})
  print('[STAGE29_REAL_CROSS_NATIONAL_ELIGIBILITY_COMPLETE] KR',c['kr_n'],'US',c['us_n'])
  for name in COUNTRIES:
   print('[OVERLAP]',name,[(k,round(summary[name][k]['all_features_in_marginal_shared_support_weighted_fraction'],4)) for k in SETS])
  print('[MEDICAL_LIMIT] C_SUPPORT_ONLY_WITH_CAVEATS; no clinical equivalence proven')
 except Exception as ex:
  if not (dest/'Stage29_Failure.json').exists():putj(dest/'Stage29_Failure.json',{'run_id':runid,'error':str(ex),'no_target_lab_access':True})
  print('[STAGE29_FAILURE_PRESERVED]',str(ex),file=sys.stderr);raise


def audit(root,runid):
 c,m,p=checked(root,runid,True);dest=rdir(root,runid);man=readj(dest/'Stage29_Manifest.json')
 need(man.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and man.get('run_id')==runid and
      man.get('code_sha256')==sha(root/CODE/NAME) and man.get('plan_sha256')==sha(contract(root,runid)) and
      man.get('approval_sha256')==sha(approval(root,runid)) and man.get('input_sha256')==p['input_sha256'],
      'Stage29 provenance/manifest mismatch')
 for f,digest in man['output_sha256'].items():need(sha(root/f)==digest,'Stage29 output SHA mismatch '+f)
 frames=load_feature_only(c)
 rows,summary,denoms=compute_overlap(frames)
 recorded=readj(dest/'Overlap_Analysis.json')
 need(recorded.get('variable_summary')==rows and recorded.get('information_set_joint_marginal_support')==summary,
      'Independent Stage29 overlap recomputation differs')
 elig=readj(dest/'Cross_National_Eligibility.json')
 need(elig.get('sample_counts')==denoms and elig.get('medical')==m and elig.get('status')=='SUPPORT_ONLY_WITH_CAVEATS'
     and elig.get('outcome_values_accessed') is False,'Independent medical/sampling audit mismatch')
 record={'stage':STAGE,'run_id':runid,'status':'INDEPENDENT_AUDIT_PASS',
         'manifest_sha256':sha(dest/'Stage29_Manifest.json'),
         'medical_source_grade_preserved':'C_SUPPORT_ONLY_WITH_CAVEATS',
         'separate_survey_weights_preserved':True,'full_feature_only_overlap_recomputed':True,
         'no_retraining_or_new_target_label_access':True}
 if auditfile(root,runid).is_file():need(readj(auditfile(root,runid))==record,'Existing Stage29 audit differs')
 else:putj(auditfile(root,runid),record)
 print('[STAGE29_INDEPENDENT_AUDIT_PASS] features, input hashes, medical limits, common support independently rechecked')
 return record


def scientific_freeze(root,runid):
 audit(root,runid);need(not freeze(root,runid).exists(),'Stage29 already scientifically frozen')
 print('STAGE29 SCIENTIFIC REVIEW | ONLY C-layer support for Stage30-34')
 print('No instrument/construct equivalence established; overlap descriptive only; no raw/label/model access')
 for i,t in enumerate(LIMITS,1):print(i,t)
 need(affirmative('是否接受Stage29医学测量限制与描述性重叠结果并科学冻结？'),'Stage29 scientific freeze declined')
 putj(freeze(root,runid),{'stage':STAGE,'run_id':runid,'decision':'yes',
      'manifest_sha256':sha(rdir(root,runid)/'Stage29_Manifest.json'),
      'audit_sha256':sha(auditfile(root,runid)),'code_sha256':sha(root/CODE/NAME),
      'time_utc':datetime.now(timezone.utc).isoformat(),
      'scientific_status':'C_SUPPORT_ONLY_WITH_CAVEATS','limits':LIMITS})
 print('[STAGE29_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]')


def verify_approved(root,runid):
 audit(root,runid);z=readj(freeze(root,runid))
 need(z.get('decision')=='yes' and z.get('run_id')==runid and z.get('limits')==LIMITS
      and z.get('manifest_sha256')==sha(rdir(root,runid)/'Stage29_Manifest.json')
      and z.get('audit_sha256')==sha(auditfile(root,runid))
      and z.get('code_sha256')==sha(root/CODE/NAME) and z.get('scientific_status')=='C_SUPPORT_ONLY_WITH_CAVEATS',
      'Stage29 scientific freeze invalid')
 print('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS] Stage29 evidence; Stage30–34 C-layer migration eligibility with caveats')


class Tests(unittest.TestCase):
 def test_sets(self):self.assertEqual([len(SETS[k]) for k in ('I5','I7','I9','I10')],[5,7,9,10])
 def test_overlap_percentile(self):
  v=np.array([1.,2.,3.,4.]);self.assertEqual(wquant(v,np.ones(4),.5),2.)
 def test_weights(self):
  with self.assertRaises(RuntimeError):weights([0.,2.])
 def test_agree(self):
  f=['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker','I7_education_3level','I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
  self.assertEqual(f,SETS['I10'])
 def test_weight_invariance(self):
  self.assertAlmostEqual(wmean(np.array([0.,1.]),np.array([2.,4.])),wmean(np.array([0.,1.]),np.array([20.,40.])))
 def test_approval_eof(self):
  from unittest.mock import patch
  with patch('builtins.input',side_effect=EOFError):
   with self.assertRaises(RuntimeError):affirmative('test')
 def test_marginal_support(self):
  def construct(z):
   d=pd.DataFrame({f:np.arange(60,dtype=float)+z for f in SETS['I10']});d['evaluation_weight']=1.;d['survey_stratum_key']='stratum';d['survey_psu_key']='psu';return d
  a=construct(0);b=construct(0)
  for name in CATS:a[name]=1;b[name]=1
  rows,summary,_=compute_overlap({'KR2024':a,'US2021_2023':b})
  self.assertEqual(len(rows),10);self.assertGreater(summary['KR2024']['I5']['all_features_in_marginal_shared_support_weighted_fraction'],.9)
 def test_stage28_period_alias_exact(self):
  p=us_period_keys(pd.Series(['2021_2023','2021-2023']))
  self.assertEqual(p.tolist(),['2021-2023','2021-2023'])
  with self.assertRaises(RuntimeError):us_period_keys(pd.Series(['2022-2024']))
 def test_stage28_full_release_to_signed_f4(self):
  full=pd.DataFrame({'period':['2021_2023']*3,'participant_id':['101','102','103'],
                     'evaluation_weight':[10.,20.,30.]})
  pred=pd.DataFrame({'period':['2021-2023']*2,'participant_id':['101','103']})
  got=select_us_stage28_signed_f4(full,pred,2)
  self.assertEqual(got.participant_id.tolist(),['101','103'])
  self.assertEqual(len(got),2)
  self.assertEqual(got.evaluation_weight.tolist(),[10.,30.])
 def test_stage28_signed_f4_missing_or_duplicate_blocks(self):
  full=pd.DataFrame({'period':['2021_2023']*2,'participant_id':['101','102']})
  for ids in [['101','999'],['101','101']]:
   pred=pd.DataFrame({'period':['2021-2023']*2,'participant_id':ids})
   with self.assertRaises(RuntimeError):
    select_us_stage28_signed_f4(full,pred,2)
 def test_readonly_mode(self):self.assertNotIn('Y_HbA1c_ge_5p7_candidate',SETS['I10'])


def selftest():
 r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
 need(r.wasSuccessful(),'Stage29 synthetic software selftests failed')
 print('[STAGE29_SELFTEST_PASS]',r.testsRun,'tests; no target records accessed')


def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--project-root',default='.')
 ap.add_argument('--mode',required=True,choices=['selftest','inspect','preflight','prepare','approve','run','audit','freeze','verify-approved'])
 ap.add_argument('--run-id')
 a=ap.parse_args();root=Path(a.project_root).resolve()
 try:
  if a.mode=='selftest':selftest();return
  if a.mode=='inspect':inspect(root);return
  if a.mode=='preflight':preflight(root);return
  if a.mode=='prepare':prepare(root);return
  need(a.run_id is not None,'--run-id required for '+a.mode)
  if a.mode=='approve':approve(root,a.run_id)
  elif a.mode=='run':run(root,a.run_id)
  elif a.mode=='audit':audit(root,a.run_id)
  elif a.mode=='freeze':scientific_freeze(root,a.run_id)
  elif a.mode=='verify-approved':verify_approved(root,a.run_id)
 except Exception as exc:
  print(str(exc),file=sys.stderr)
  raise SystemExit(2) from exc

if __name__=='__main__':main()
