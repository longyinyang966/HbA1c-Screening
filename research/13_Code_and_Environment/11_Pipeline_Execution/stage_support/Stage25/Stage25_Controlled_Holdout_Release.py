#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage25 controlled KR2024 label release. Called ONLY from an approved Stage25 run.

Sources are the frozen Stage10 non-lab features, signed Stage09 full design,
original (not Stage01-redacted) 2024 SAS archive, and signed Stage02 outcome rules.
No training, no early labels, no rewriting any signed upstream files.
"""
from __future__ import annotations
import io, hashlib, importlib.util, json, re, zipfile
from pathlib import Path
import numpy as np
import pandas as pd

Y = 'Y_HbA1c_ge_5p7_candidate'
STAGE02_REL = '13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 02 — HbA1c Laboratory Outcome Harmonization.py'
STAGE02_SHA = '501632d63208f2188dfdbd9cab82c744c9288f83f07c116bf398c5e22c592cd4'
SOURCE_ZIP_REL = '02_Raw_Data_READ_ONLY/KNHANES/2024/HN24_ALL(SAS).zip'
RELEASE_FILENAME='Stage25_KR2024_F4_Clinical_Release.parquet'
FRAME_FILENAME='Stage25_KR2024_Full_Survey_Design.parquet'


def need(cond, explanation):
    if not cond:
        raise RuntimeError('[STAGE25_RELEASE_BLOCK] '+str(explanation))


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def normalized_id(value):
    if isinstance(value,bytes):
        value=value.decode('utf-8',errors='strict')
    if isinstance(value,(float,np.floating)) and np.isfinite(value) and value.is_integer():
        value=str(int(value))
    if value is None or pd.isna(value):return None
    x=str(value).strip()
    return x if x else None


def ids(s,label):
    o=s.map(normalized_id).astype('string')
    need(o.notna().all() and not o.duplicated().any(),label+' missing/duplicate IDs')
    return o


def labels_from_values(raw, threshold=5.7, lower=2.0, upper=20.0):
    # Reproduce Stage02.build_labels rules. 2..20 is the *QC review band*,
    # not a second HbA1c clinical threshold. Invalid labels stay missing.
    t=raw.astype('string').str.strip()
    numeric=pd.to_numeric(t,errors='coerce')
    missing=t.isna() | t.eq('').fillna(False)
    nonnumeric=(~missing) & numeric.isna()
    nonpositive=numeric.notna() & (numeric<=0)
    extreme=numeric.notna() & ((numeric<lower)|(numeric>upper)) & (~nonpositive)
    valid=numeric.notna() & (~nonpositive) & (~extreme)
    labels=pd.Series(pd.NA,index=raw.index,dtype='Int64')
    labels.loc[valid]=(numeric.loc[valid]>=threshold).astype('int64')
    codes=pd.Series('VALID_CANDIDATE',index=raw.index,dtype='string')
    codes.loc[missing]='MISSING_SOURCE'
    codes.loc[nonnumeric]='NONNUMERIC_REVIEW'
    codes.loc[nonpositive]='NONPOSITIVE_REVIEW'
    codes.loc[extreme]='EXTREME_VALUE_REVIEW'
    need(int(valid.sum())+int(missing.sum())+int(nonnumeric.sum())+int(nonpositive.sum())+int(extreme.sum())==len(raw),
         'HbA1c QC categories do not close')
    return labels,codes


def stage02_rules(root):
    p=root/STAGE02_REL
    need(p.is_file() and sha(p)==STAGE02_SHA,'Signed Stage02 source changed: block unsealing')
    spec=importlib.util.spec_from_file_location('stage02_stage25_contract',str(p))
    need(spec is not None and spec.loader is not None,'Cannot inspect signed Stage02 outcome rule')
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    need(mod.THRESHOLD==5.7 and mod.REVIEW_LOWER==2.0 and mod.REVIEW_UPPER==20.0,
         'Stage02 HbA1c validity thresholds changed')
    return (float(mod.THRESHOLD),float(mod.REVIEW_LOWER),float(mod.REVIEW_UPPER))


def archive_stat(root):
    p=root/SOURCE_ZIP_REL
    need(p.is_file(),'Original Korean2024 SAS zip not found; never substitute Stage01 non-lab source')
    return {SOURCE_ZIP_REL:{'bytes':p.stat().st_size,'mtime_ns':p.stat().st_mtime_ns}}


def archive_member_metadata(root):
    # Zip central-directory metadata; no data payload/observations decoded.
    p=root/SOURCE_ZIP_REL
    with zipfile.ZipFile(p) as z:
        names=[x for x in z.infolist() if not x.is_dir() and x.filename.lower().endswith('.sas7bdat')]
    need(len(names)==1,'Expected exactly one SAS7BDAT in signed 2024 archive')
    m=names[0]
    need(m.file_size>0,'Empty SAS source')
    return {'member':m.filename,'uncompressed_bytes':m.file_size,'crc32':m.CRC}


def read_raw_after_approval(root):
    # No call is allowed before an approved contract. The caller enforces that
    # explicitly and starts this function only in --mode run.
    path=root/SOURCE_ZIP_REL
    m=archive_member_metadata(root)
    with zipfile.ZipFile(path) as z:
        payload=z.read(m['member'])
    # pandas' SAS reader works on BytesIO, avoiding writing an unrestricted
    # raw HbA1c SAS file into a development or temporary project directory.
    # It parses the full SAS in memory; ONLY ID/HbA1c are retained afterwards.
    raw=pd.read_sas(io.BytesIO(payload),format='sas7bdat',encoding='latin1')
    need('ID' in raw.columns and 'HE_HbA1c' in raw.columns,
         'Original 2024 SAS source lacks ID or HE_HbA1c; refuse to infer')
    result=pd.DataFrame({'participant_id':ids(raw['ID'],'Raw 2024 SAS'),
                         'hba1c_raw':raw['HE_HbA1c']})
    del raw,payload
    need(len(result)>0,'Empty 2024 SAS lab data')
    return result,m


def audited_release(root,stage10_features,stage09_design,runfolder):
    # Written once, after the user has signed a prospective, run-specific
    # yes/no approval; cannot be called by preflight/prepare/approve.
    root=Path(root).resolve();stage10_features=Path(stage10_features)
    stage09_design=Path(stage09_design);runfolder=Path(runfolder)
    threshold,lower,upper=stage02_rules(root)
    need(not (runfolder/'Controlled_Release').exists(),'Controlled release already exists; no overwrite')
    feat=pd.read_parquet(stage10_features)
    design=pd.read_csv(stage09_design,compression='gzip',dtype={'participant_id':'string',
                      'survey_stratum_key':'string','survey_psu_key':'string'},low_memory=False)
    feat['participant_id']=ids(feat.participant_id,'Stage10 KR2024 feature')
    design['participant_id']=ids(design.participant_id,'Stage09 full 2024 survey frame')
    need({'I5_scoreable','I7_scoreable','I10_scoreable','in_clinical',
          'evaluation_weight','survey_psu_key','survey_stratum_key'}.issubset(feat.columns),
         'Stage10 required scoreability/design fields missing')
    need({'in_clinical','evaluation_weight','survey_psu_key','survey_stratum_key'}.issubset(design.columns),
         'Stage09 full survey frame columns missing')
    need(set(feat.participant_id)==set(design.loc[design.in_clinical.eq(1),'participant_id']),
         'Stage10 clinical 2024 ID set differs from signed Stage09 full design')
    need(set(feat.participant_id).issubset(set(design.participant_id)),
         'Stage10 feature has ID not present in Stage09')
    feat=feat.merge(design[['participant_id','in_clinical','evaluation_weight',
                      'survey_stratum_key','survey_psu_key']],on='participant_id',
                    how='left',validate='one_to_one',suffixes=('','_full'))
    for column in ('in_clinical','evaluation_weight','survey_stratum_key','survey_psu_key'):
        a=feat[column];b=feat[column+'_full']
        if column=='evaluation_weight':
            need(np.allclose(pd.to_numeric(a).to_numpy(float),pd.to_numeric(b).to_numpy(float),
                             rtol=1e-12,atol=0,equal_nan=True),'Stage10/Stage09 weight mismatch')
        else:
            need(a.astype(str).eq(b.astype(str)).all(),'Stage10/Stage09 '+column+' mismatch')
    feat=feat.drop(columns=[x+'_full' for x in
                       ('in_clinical','evaluation_weight','survey_stratum_key','survey_psu_key')])
    raw,member=read_raw_after_approval(root)
    need(len(raw)==len(design) and set(raw.participant_id)==set(design.participant_id),
         'Raw SAS participant ID universe differs from signed 2024 survey frame')
    lab,codes=labels_from_values(raw.hba1c_raw,threshold,lower,upper)
    # Do not retain raw lab values, even in the sealed release.
    raw['lab_label_25']=lab
    raw['lab_qc_25']=codes
    raw=raw.drop(columns='hba1c_raw')
    feat=feat.merge(raw,on='participant_id',how='left',validate='one_to_one',indicator=True)
    need(feat['_merge'].eq('both').all(),'Stage10 clinical participant lacks raw SAS label record')
    feat=feat.drop(columns='_merge')
    for c in ('I5_scoreable','I7_scoreable','I10_scoreable'):
        need(feat[c].notna().all(),'Missing signed Stage07 '+c)
    x5=feat.I5_scoreable.astype(bool)
    x7=feat.I7_scoreable.astype(bool)
    x10=feat.I10_scoreable.astype(bool)
    need((~x10 | x7).all() and (~x7 | x5).all(),'Scoreability nesting violated')
    numerical=['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm',
               'I5_current_smoker','I7_education_3level','I7_hypertension_history',
               'I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
    need(feat.loc[x10,numerical].notna().all(axis=None),
         'I10 scoring flag inconsistent with nonmissing ten predictors')
    validw=pd.to_numeric(feat.evaluation_weight,errors='coerce')
    positive=np.isfinite(validw) & (validw>0)
    need(feat.in_clinical.eq(1).all(),'Stage10 holdout unexpectedly includes nonclinical participants')
    f4=x10 & feat.lab_label_25.notna() & positive
    need(int(f4.sum())>0,'Zero F4 after legal outcome release')
    # Original development-stage Stage09 requires valid weights for measured
    # common participants. If signed clinical & HbA1c & I10 exist but weight
    # invalid, abort rather than dropping to manufacture an F4 denominator.
    need(int((x10 & feat.lab_label_25.notna() & ~positive).sum())==0,
         'I10/HbA1c common participant lacks valid evaluation weight')
    feat['period']='2024';feat['F4']=f4.astype('int8')
    feat[Y]=feat.lab_label_25.where(f4).astype('Float64')
    counts={code:int((feat.lab_qc_25==code).sum()) for code in
       ('VALID_CANDIDATE','MISSING_SOURCE','NONNUMERIC_REVIEW',
        'NONPOSITIVE_REVIEW','EXTREME_VALUE_REVIEW')}
    results={'stage':'Stage25','target_period':'KNHANES_2024','clinical_n':int(len(feat)),
             'full_survey_frame_n':int(len(design)),'f4_n':int(f4.sum()),
             'f4_unweighted_cases':int(feat.loc[f4,Y].sum()),
             'f4_weight_sum':float(validw.loc[f4].sum()),
             'valid_lab_clinical_n':int(feat.lab_label_25.notna().sum()),
             'lab_qc_counts_on_clinical':counts,
             'definition':'F4=Stage03_eligible&Stage07_I10_scoreable&Stage02_valid_HbA1c&Stage09_positive_wt_itvex',
             'hbA1c_threshold':threshold,'review_band':[lower,upper],
             'full_design_includes_nonclinical':True,
             'sas_member_metadata':member,
             'raw_hba1c_values_persisted':False,
             'evaluation_set_contains_only_F4_label_values':True}
    feat=feat.drop(columns=['lab_label_25','lab_qc_25'])
    design['period']='2024'
    out=runfolder/'Controlled_Release'
    out.mkdir(parents=False,exist_ok=False)
    fpath=out/RELEASE_FILENAME;dpath=out/FRAME_FILENAME
    feat.to_parquet(fpath,index=False)
    design.to_parquet(dpath,index=False)
    (out/'Stage25_Release_Denominator_Manifest.json').write_text(
        json.dumps(results,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    return {'evaluation':fpath,'full_frame':dpath,'meta':results}


def selftest():
    import unittest
    class Cases(unittest.TestCase):
        def test_labels(self):
            values=pd.Series(['5.69','5.70','6.5','','abc','0','1.9','20.1',None])
            v,s=labels_from_values(values)
            self.assertEqual(v.iloc[0],0)
            self.assertEqual(v.iloc[1],1)
            self.assertEqual(v.iloc[2],1)
            self.assertTrue(pd.isna(v.iloc[3]))
            self.assertEqual(s.iloc[4],'NONNUMERIC_REVIEW')
            self.assertEqual(s.iloc[5],'NONPOSITIVE_REVIEW')
            self.assertEqual(s.iloc[6],'EXTREME_VALUE_REVIEW')
            self.assertEqual(s.iloc[7],'EXTREME_VALUE_REVIEW')
        def test_id(self):
            self.assertEqual(normalized_id(b' A01 '),'A01')
            self.assertEqual(normalized_id(12.),'12')
        def test_ineligible_never_zero(self):
            y,_=labels_from_values(pd.Series(['99','5.5']))
            self.assertTrue(pd.isna(y.iloc[0]));self.assertEqual(y.iloc[1],0)
    tests=unittest.defaultTestLoader.loadTestsFromTestCase(Cases)
    r=unittest.TextTestRunner(verbosity=2).run(tests)
    need(r.wasSuccessful(),'Controlled release selftest failed')
    print('[STAGE25_CONTROLLED_RELEASE_SELFTEST_PASS]',r.testsRun)
