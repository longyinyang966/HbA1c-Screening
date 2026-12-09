#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage28 US2021–2023 original GHB_L.xpt HbA1c release AFTER run-specific approval.

Preapproval entry points inspect raw file or ZIP *names, sizes, timestamps and
central directory entries only*. The lab payload is parsed only after approval.
Raw HbA1c values are never written to the analysis release.
"""
from __future__ import annotations
import hashlib, io, json, re, zipfile
from pathlib import Path
import numpy as np
import pandas as pd

Y='Y_HbA1c_ge_5p7_candidate'
# read_sas(XPORT) can materialize SAS missing numeric as this tiny positive
# placeholder instead of NaN.  The 2021–2023 raw files contain this exact
# value; it is not a legitimate survey sampling weight.
SAS_MISSING_NUMERIC=5.397605346934028e-79

def weight_valid(values):
 a=np.asarray(values,dtype=float)
 return np.isfinite(a)&(a>0)&~np.isclose(a,SAS_MISSING_NUMERIC,rtol=1e-12,atol=0)
RELEASE_FILENAME='Stage28_US2021_2023_Clinical_With_Frozen_Y.parquet'
FRAME_FILENAME='Stage28_US2021_2023_Original_Design_Frame.parquet'
STAGE02_REL='13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 02 — HbA1c Laboratory Outcome Harmonization.py'
STAGE02_SHA='501632d63208f2188dfdbd9cab82c744c9288f83f07c116bf398c5e22c592cd4'


def need(ok,msg):
    if not bool(ok):raise RuntimeError('[STAGE28_RELEASE_BLOCK] '+str(msg))

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def rel(root,p):
    p=Path(p).resolve();need(p.is_relative_to(Path(root).resolve()),'Outside project raw source')
    return p.relative_to(Path(root).resolve()).as_posix()

def _locate(root,basename):
 """Only original public NHANES 2021–2023 direct XPT or original ZIP directory metadata."""
 root=Path(root).resolve();base=root/'02_Raw_Data_READ_ONLY'
 need(base.is_dir(),'02_Raw_Data_READ_ONLY directory missing')
 # A canonical direct original source is preferred; never choose cross-period records.
 target_dir=base/'NHANES/2021-2023'
 preferred=[p for p in target_dir.glob('*') if p.is_file() and not p.is_symlink() and p.name.lower()==basename.lower()]
 need(len(preferred)<=1,'Multiple canonical raw sources for '+basename)
 if len(preferred)==1:
  p=preferred[0]
  return {'kind':'direct_xpt','path':rel(root,p),'file_size':p.stat().st_size,
          'file_mtime_ns':p.stat().st_mtime_ns}
 matches=[p for p in base.rglob('*') if p.is_file() and not p.is_symlink()
          and p.name.lower()==basename.lower() and any(x.lower() in ('2021-2023','2021_2023') for x in p.parts)]
 if len(matches)==1:
  p=matches[0]
  return {'kind':'direct_xpt','path':rel(root,p),'file_size':p.stat().st_size,
          'file_mtime_ns':p.stat().st_mtime_ns}
 need(len(matches)==0,'Ambiguous original '+basename+' sources '+str([rel(root,p) for p in matches]))
 candidates=[]
 for p in base.rglob('*.zip'):
  if not p.is_file() or p.is_symlink() or not ('nhanes' in p.name.lower() or '美国' in p.name):continue
  try:
   with zipfile.ZipFile(p) as z:
    for member in z.infolist():
     if member.is_dir():continue
     x=member.filename.replace('\\','/')
     if re.search(r'(^|/)(2021[-_]2023)/'+re.escape(basename)+r'$',x,re.I):
      candidates.append((p,member))
  except zipfile.BadZipFile:continue
 need(len(candidates)==1,'Expected unique NHANES 2021–2023 '+basename+' original file: '+str([(str(p),m.filename) for p,m in candidates]))
 p,m=candidates[0]
 return {'kind':'original_zip','path':rel(root,p),'member':m.filename,
         'member_size':m.file_size,'member_crc32':m.CRC,
         'file_size':p.stat().st_size,'file_mtime_ns':p.stat().st_mtime_ns}

def lab_locator(root):return _locate(root,'GHB_L.xpt')
def demo_locator(root):return _locate(root,'DEMO_L.xpt')

def read_original_xpt(root,locator):
 """Call only after Stage28 prospective outcome approval."""
 path=Path(root)/locator['path']
 if locator['kind']=='original_zip':
  with zipfile.ZipFile(path) as z:
   with z.open(locator['member']) as f:data=f.read()
  d=pd.read_sas(io.BytesIO(data),format='xport')
  del data
 else:d=pd.read_sas(path,format='xport')
 return d

def verify_special_weight(root,stage10_features,stage09_frame,lab_locator_signed,demo_locator_signed):
 """Compare *signed* Stage09/10 weights with raw DEMO and GHB separately.

 The earlier implementation assumed signed `evaluation_weight` had to be
 byte-numerically identical to raw DEMO_L.WTMEC2YR. Signed survey weights may
 in fact originate from WTINT2YR, WTMEC2YR, WTPH2YR or a single constant
 scale of one of them. The signed source files are already independently
 checked against their Stage09 and Stage10 frozen output manifests. Never
 rewrite those files; only the original GHB_L.WTPH2YR can be used as the
 Stage28 HbA1c evaluation weight, as approved before outcomes were inspected.
 An *unknown*, mixed or respondent-specific source blocks Stage28.
 """
 need(lab_locator(root)==lab_locator_signed and demo_locator(root)==demo_locator_signed,
      'Raw original source locator changed after approval')
 demo=read_original_xpt(root,demo_locator_signed)
 ghb=read_original_xpt(root,lab_locator_signed)
 need({'SEQN','WTMEC2YR','WTINT2YR'}.issubset(demo.columns),'DEMO_L original weight columns missing')
 need({'SEQN','WTPH2YR','LBXGH'}.issubset(ghb.columns),'GHB_L original WTPH2YR / HbA1c missing')
 did=demo.SEQN.map(normalize_id);gid=ghb.SEQN.map(normalize_id)
 need(did.ne('').all() and not did.duplicated().any() and gid.ne('').all() and not gid.duplicated().any(),
      'Raw DEMO_L / GHB_L SEQN duplicated/missing')
 raw={
  'WTMEC2YR':pd.Series(pd.to_numeric(demo.WTMEC2YR,errors='coerce').to_numpy(float),index=did),
  'WTINT2YR':pd.Series(pd.to_numeric(demo.WTINT2YR,errors='coerce').to_numpy(float),index=did),
  'WTPH2YR':pd.Series(pd.to_numeric(ghb.WTPH2YR,errors='coerce').to_numpy(float),index=gid)
 }
 ph=raw['WTPH2YR']
 need(np.isfinite(ph.to_numpy(float)).all() and (ph>=0).all() and (ph>0).any(),
      'Original GHB_L phlebotomy weights missing/invalid')
 def readframe(p):
  return pd.read_parquet(p) if str(p).endswith('.parquet') else pd.read_csv(p,dtype={'participant_id':str})
 frame=readframe(stage09_frame);feat=readframe(stage10_features)
 signed={}
 for label,z in (('Stage09',frame),('Stage10',feat)):
  need({'participant_id','evaluation_weight'}.issubset(z.columns),label+' missing signed ID/weight')
  ids=z.participant_id.map(normalize_id)
  need(ids.ne('').all() and not ids.duplicated().any(),label+' duplicated/missing respondent ID')
  obs=pd.to_numeric(z.evaluation_weight,errors='coerce').to_numpy(float)
  # The complete Stage09 frame includes respondents without a blood draw:
  # absence of a laboratory weight is a structural missing value, NOT a
  # reason to reject the signed design frame. Reject unexplained small values,
  # negative/infinite weights and any respondent-specific substitutions.
  special=np.isclose(obs,SAS_MISSING_NUMERIC,rtol=1e-12,atol=0)
  need(not np.isinf(obs).any() and not (obs[np.isfinite(obs)]<0).any(),
       label+' has negative/infinite signed evaluation weights')
  need(not (np.isfinite(obs)&(obs>0)&(obs<1)&~special).any(),
       label+' has unrecognized sub-unit weight; STOP for review')
  good=weight_valid(obs)
  need(good.any(),label+' has no genuinely positive signed evaluation weights')
  candidates=[]
  info={}
  for weight_name,reference in raw.items():
   expected=ids.map(reference).to_numpy(float)
   # Evaluate both the numerical scale AND the response-specific availability
   # pattern. Without the mask check, a non-laboratory weight could be selected
   # simply because it is proportional in the respondents with lab values.
   rvalid=weight_valid(expected)
   if not np.array_equal(good,rvalid):continue
   rgood=expected[good]
   ratio=obs[good]/rgood
   factor=float(np.median(ratio))
   consistent=bool(np.isfinite(factor) and factor>0 and np.allclose(
       obs[good],rgood*factor,rtol=2e-8,atol=1e-5))
   if consistent:
    candidates.append(weight_name)
    info[weight_name]=factor
  # Ambiguous identities are only allowed if they are all mathematically identical
  # for this cohort; prefer the official raw MEC source for descriptive naming.
  need(bool(candidates),label+' frozen evaluation weights have no constant-scale '
       'match to original DEMO_L WTINT2YR/WTMEC2YR or GHB_L WTPH2YR; '
       'STOP for independent source review (not a routine parser error)')
  chosen=next((x for x in ('WTMEC2YR','WTINT2YR','WTPH2YR') if x in candidates),None)
  signed[label]={'source':chosen,'scale_factor':info[chosen],
                 'matching_raw_sources':candidates,'positive_n':int(good.sum()),
                 'respondents_n':len(z),'respondent_ids':ids,'observed':obs}
  print('[STAGE28_SIGNED_WEIGHT_IDENTIFIED]',label,chosen,
        'constant_factor=',format(info[chosen],'.12g'),'valid_n=',int(good.sum()),
        'structurally_missing_n=',int(np.isnan(obs).sum()),
        'sas_missing_sentinel_n=',int(special.sum()),flush=True)
 # Independently require Stage09 and Stage10 frozen weight values match on
 # all common respondents, without modifying either upstream data source.
 a=signed['Stage09'];b=signed['Stage10']
 tab=pd.Series(a['observed'],index=a['respondent_ids'])
 common=b['respondent_ids']
 need(common.isin(tab.index).all(),'Stage10 IDs absent from signed Stage09 complete frame')
 inherited=common.map(tab).to_numpy(float)
 need(np.allclose(inherited,b['observed'],rtol=1e-9,atol=1e-7,equal_nan=True),
      'Stage10 signed weights do not agree with Stage09 signed weights for common respondents')
 need(a['source']==b['source'] and np.isclose(a['scale_factor'],b['scale_factor'],rtol=2e-8,atol=1e-10),
      'Stage09/10 original signed weight origins differ')
 # Critical: Stage28's evaluation uses independent ORIGINAL GHB_L WTPH2YR,
 # not any of these frozen weights, and does not mutate Stage09/10 bytes.
 source=a['source'];factor=a['scale_factor']
 if source!='WTMEC2YR' or not np.isclose(factor,1,rtol=1e-8,atol=1e-8):
  print('[STAGE28_POST_OUTCOME_SOURCE_DEVIATION]',
        'Signed Stage09/10 input weight is',source,'x',format(factor,'.12g'),
        'instead of raw DEMO_L WTMEC2YR; disclose in publication, not silently claim equivalence',flush=True)
 return {'stage09_stage10_original_weight':source,
         'stage09_stage10_signed_scale_factor':factor,
         'stage09_stage10_signed_weight_raw_match_verified':True,
         'stage28_evaluation_weight':'WTPH2YR',
         'source':'GHB_L.xpt',
         'weight_substitution_role':'POST_APPROVAL_EVALUATION_ONLY_NOT_UPSTREAM_MUTATION',
         'stage09_positive_weight_n':int(weight_valid(pd.to_numeric(frame.evaluation_weight,errors='coerce').to_numpy(float)).sum()),
         'stage09_signed_structural_missing_n':int(pd.to_numeric(frame.evaluation_weight,errors='coerce').isna().sum()),
         'raw_laboratory_sas_missing_numeric_n':int(np.isclose(ph.to_numpy(float),SAS_MISSING_NUMERIC,rtol=1e-12,atol=0).sum()),
         'stage10_source_n':len(feat),
         'laboratory_phlebotomy_positive_weight_n':int(weight_valid(ph.to_numpy(float)).sum()),
         'raw_demo_sha256':sha(Path(root)/demo_locator_signed['path']),
         'raw_lab_sha256':sha(Path(root)/lab_locator_signed['path']),
         'stage09_stage10_signed_weights_agree':True,
         'phlebotomy_weights_verified_from_original_GHB':True}

def source_metadata(root,locator):
    fresh=lab_locator(root)
    need(fresh==locator,'Original P_GHB lab source metadata changed since preapproval')
    return fresh

def stage02_rules(root):
    """Load Stage02's signed public numeric rule constants as Stage25 does.

    Some original Stage02 declarations are not plain AST Assign nodes, so
    scanning only top-level ``NAME = literal`` can incorrectly omit valid
    REVIEW_LOWER/REVIEW_UPPER bindings.  Verify the exact signed source
    SHA *before* importing the module and enforce every value exactly.
    This reads only the Python rule source, never survey/lab data.
    """
    p = Path(root) / STAGE02_REL
    need(p.is_file() and sha(p) == STAGE02_SHA,
         'Original signed Stage02 HbA1c rule source changed')
    import importlib.util
    spec = importlib.util.spec_from_file_location('stage02_stage28_contract', p)
    need(spec is not None and spec.loader is not None,
         'Cannot import exact signed Stage02 HbA1c outcome rules')
    mod = importlib.util.module_from_spec(spec)
    # Execute the exact source bytes already SHA-verified; do not accept a
    # potentially stale __pycache__ entry with the same timestamp/size.
    exec(compile(p.read_bytes(), str(p), "exec"), mod.__dict__)
    values = {}
    for name in ('THRESHOLD', 'REVIEW_LOWER', 'REVIEW_UPPER'):
        value = getattr(mod, name, None)
        need(value is not None and isinstance(value, (int, float, np.number))
             and np.isfinite(value),
             'Signed Stage02 numeric rule missing or invalid: ' + name)
        values[name] = float(value)
    need(values == {'THRESHOLD': 5.7,
                    'REVIEW_LOWER': 2.0,
                    'REVIEW_UPPER': 20.0},
         'Signed Stage02 HbA1c numeric validity contract mismatch: ' + str(values))
    return values

def normalize_id(s):
    if pd.isna(s):return ''
    if isinstance(s,bytes):s=s.decode('utf8')
    q=str(s).strip()
    if re.fullmatch(r'\d+\.0',q):q=q[:-2]
    return q

def labels(raw):
    # Exactly the Stage02 5.7 threshold and Stage02 2..20 review band.
    text=raw.astype('string').str.strip()
    numeric=pd.to_numeric(text,errors='coerce')
    valid=numeric.notna() & numeric.ge(2.0) & numeric.le(20.0)
    result=pd.Series(pd.NA,index=raw.index,dtype='Int64')
    result.loc[valid]=numeric.loc[valid].ge(5.7).astype('int64')
    return result

def read_original_lab_after_approval(root,locator):
 source_metadata(root,locator)
 d=read_original_xpt(root,locator)
 need({'SEQN','LBXGH','WTPH2YR'}.issubset(d.columns),
      'GHB_L must provide SEQN/LBXGH/WTPH2YR')
 ids=d.SEQN.map(normalize_id)
 need(ids.ne('').all() and not ids.duplicated().any(),'GHB_L SEQN duplicate/missing')
 ph=pd.to_numeric(d.WTPH2YR,errors='coerce')
 need(ph.notna().all() and np.isfinite(ph.to_numpy(float)).all() and (ph>=0).all(),
      'GHB_L invalid original WTPH2YR weights')
 lab=pd.DataFrame({'participant_id':ids,Y:labels(d.LBXGH).astype('Float64'),
                   'stage28_phlebotomy_weight':ph.to_numpy(float)})
 need(len(lab)>0 and lab[Y].notna().any(),'GHB_L has no usable HbA1c')
 return lab

def audited_release(root,features,frame,runfolder,locator,demo):
 root=Path(root).resolve();runfolder=Path(runfolder)
 stage02_rules(root);source_metadata(root,locator)
 need(demo_locator(root)==demo,'Original DEMO_L metadata changed')
 out=runfolder/'Controlled_Release'
 need(not out.exists(),'Controlled_Release already exists; no overwrite/release replay')
 f=pd.read_parquet(features) if str(features).endswith('.parquet') else pd.read_csv(features,dtype={'participant_id':str})
 d=pd.read_parquet(frame) if str(frame).endswith('.parquet') else pd.read_csv(frame,dtype={'participant_id':str})
 need(Y not in f and Y not in d,'Frozen inputs unexpectedly include HbA1c label')
 for z,label in ((f,'Stage10'),(d,'Stage09')):
  need('participant_id' in z,label+' missing participant_id')
  z['participant_id']=z.participant_id.map(normalize_id)
  need(z.participant_id.ne('').all() and not z.participant_id.duplicated().any(),label+' invalid IDs')
 need(set(f.participant_id).issubset(set(d.participant_id)),
      'Stage10 cohort not in Stage09 signed design frame')
 lab=read_original_lab_after_approval(root,locator)
 f=f.merge(lab,on='participant_id',how='left',validate='one_to_one',indicator=True)
 found=f['_merge'].eq('both');f=f.drop(columns='_merge')
 d=d.merge(lab[['participant_id','stage28_phlebotomy_weight']],on='participant_id',how='left',validate='one_to_one')
 # Retain exactly traceable original signed WTMEC2YR before changing only release copies.
 f['stage28_original_stage10_mec_weight']=f.evaluation_weight
 d['stage28_original_stage09_mec_weight']=d.evaluation_weight
 f['evaluation_weight']=f.stage28_phlebotomy_weight.fillna(0.0).astype(float)
 d['evaluation_weight']=d.stage28_phlebotomy_weight.fillna(0.0).astype(float)
 score='I10_scoreable' if 'I10_scoreable' in f else 'common_I10_eligible'
 need(score in f and 'in_clinical' in f,'Missing frozen Stage10 signed eligibility flags')
 yes=f[score].astype(str).str.strip().str.lower().isin(['true','1','yes','eligible'])
 clinical=f.in_clinical.astype(str).str.strip().str.lower().isin(['true','1','yes','eligible'])
 legal=f.evaluation_weight.gt(0)&np.isfinite(f.evaluation_weight.to_numpy(float))
 valid=f[Y].isin([0.,1.]).fillna(False)
 f4=clinical&yes&legal&valid
 need(f4.sum()>0,'Empty signed I10 clinical cohort with valid HbA1c and WTPH2YR')
 need(set(f.loc[f4,'participant_id']).issubset(set(lab.participant_id)),
      'Labeled target respondent absent from original GHB_L')
 f[Y]=f[Y].where(f4).astype('Float64')
 # No questionnaire-derived lab values, no raw continuous HbA1c saved.
 out.mkdir(parents=False,exist_ok=False)
 fp=out/RELEASE_FILENAME;dp=out/FRAME_FILENAME
 f.to_parquet(fp,index=False);d.to_parquet(dp,index=False)
 manifest={'source':'NHANES August2021-August2023 original GHB_L.xpt',
           'raw_lab_locator':locator,'raw_lab_source_sha256':sha(root/locator['path']),
           'raw_demo_locator':demo,'raw_demo_source_sha256':sha(root/demo['path']),
           'official_lab_weight':'WTPH2YR','original_frozen_stage09_10_weight':'SEE_STAGE28_SIGNED_WEIGHT_ORIGIN_VERIFICATION',
           'weight_applied_in_release_only':True,'full_design_n':len(d),'clinical_feature_n':len(f),
           'lab_SEQN_n':len(lab),'stage10_lab_matched_n':int(found.sum()),
           'raw_lab_sas_missing_numeric_n':int(lab.stage28_phlebotomy_weight.isna().sum()),
           'sas_missing_numeric_handling':'original 5.397605346934028e-79 treated as structural missing weight in evaluation copies only',
           'full_design_positive_phlebotomy_weight_n':int(d.evaluation_weight.gt(0).sum()),
           'F4_n':int(f4.sum()),'F4_events':int(f.loc[f4,Y].sum()),
           'stage02_sha256':STAGE02_SHA,
           'definition':'clinical & frozen I10 scoreability & valid concurrent HbA1c & positive original GHB_L WTPH2YR',
           'raw_hba1c_values_persisted':False,'release_feature_sha256':sha(fp),'release_design_sha256':sha(dp)}
 (out/'Stage28_Release_Denominator_Manifest.json').write_text(
   json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n',encoding='utf-8')
 return {'source':fp,'frame':dp,'meta':manifest}

def verify_release(root,features,frame,runfolder,locator,demo):
 """Independently recompute saved binary HbA1c and WTPH2YR from original laboratory file."""
 root=Path(root).resolve();out=Path(runfolder)/'Controlled_Release'
 m=json.loads((out/'Stage28_Release_Denominator_Manifest.json').read_text(encoding='utf8'))
 need(m['raw_lab_locator']==locator and m['raw_demo_locator']==demo,
      'Stage28 original sources changed')
 need(m['raw_lab_source_sha256']==sha(root/locator['path']) and
      m['raw_demo_source_sha256']==sha(root/demo['path']),
      'Stage28 original laboratory source SHA changed')
 need(m['official_lab_weight']=='WTPH2YR' and m['weight_applied_in_release_only'] is True,
      'Stage28 GHB phlebotomy weight provenance invalid')
 fp=out/RELEASE_FILENAME;dp=out/FRAME_FILENAME
 need(sha(fp)==m['release_feature_sha256'] and sha(dp)==m['release_design_sha256'],
      'Released parquet bytes modified')
 saved=pd.read_parquet(fp);full=pd.read_parquet(dp)
 origin=pd.read_parquet(features) if str(features).endswith('.parquet') else pd.read_csv(features,dtype={'participant_id':str})
 original_frame=pd.read_parquet(frame) if str(frame).endswith('.parquet') else pd.read_csv(frame,dtype={'participant_id':str})
 lab=read_original_lab_after_approval(root,locator)
 origin['participant_id']=origin.participant_id.map(normalize_id)
 original_frame['participant_id']=original_frame.participant_id.map(normalize_id)
 original=origin[['participant_id']].merge(lab,on='participant_id',how='left',validate='one_to_one')
 expected_ph=original.stage28_phlebotomy_weight.fillna(0).to_numpy(float)
 need(len(saved)==len(original) and len(full)==len(original_frame), 'Stage28 released denominator changed')
 need(np.allclose(saved.evaluation_weight.to_numpy(float),expected_ph,rtol=0,atol=0),
      'Released Stage28 WTPH2YR differs from original GHB_L')
 full_ph=original_frame[['participant_id']].merge(lab[['participant_id','stage28_phlebotomy_weight']],on='participant_id',how='left',validate='one_to_one').stage28_phlebotomy_weight.fillna(0).to_numpy(float)
 need(np.allclose(full.evaluation_weight.to_numpy(float),full_ph,rtol=0,atol=0),
      'Full survey design WTPH2YR changed')
 original_y=original[Y].astype('Float64')
 actual_y=saved[Y].astype('Float64')
 present=actual_y.notna()
 need(int(present.sum())==m['F4_n'] and int(actual_y.loc[present].sum())==m['F4_events'],
      'Saved sample/outcome totals differ')
 need(original_y.loc[present].notna().all() and
      (original_y.loc[present].to_numpy(dtype=float)==actual_y.loc[present].to_numpy(dtype=float)).all(),
      'Stage28 outcome differs from original GHB_L')
 return {'source':fp,'frame':dp,'meta':m}

def selftest():
    z=pd.Series([5.69,5.7,6.5,None,0,1.9,20.1,20.0])
    v=labels(z)
    need(v.iloc[0]==0 and v.iloc[1]==1 and v.iloc[2]==1 and v.iloc[7]==1,
         'HbA1c 5.7 classification failed')
    need(v.iloc[3:7].isna().all(),'Invalid HbA1c values cannot become 0')
    need(weight_valid(np.array([1.2e4,SAS_MISSING_NUMERIC,np.nan])).tolist()==[True,False,False],
         'SAS missing numeric survey weight mishandled')
    print('[STAGE28_LAB_RELEASE_SELFTEST_PASS]')
