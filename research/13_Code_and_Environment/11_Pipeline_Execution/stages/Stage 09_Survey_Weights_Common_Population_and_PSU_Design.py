#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage09 — Survey weights, target populations, and PSU design objects.

Official SINGLE ENTRY. Commands: install, run, audit, freeze. This module:
* Requires the exact signed, hash-verified, caveated Stage08 contract.
* Reads Stage01 controlled CSV.GZ design columns and Stage07 signed eligibility flags.
* Never accesses the raw source ZIP/SAS/XPT nor any outcome value or model score.
* Special NHANES: 2017–March2020 WTMECPRP, 2021–23 GHB WTPH2YR.
* Restricted Korea 2024: only ID, kstrata, psu, wt_itvex from a previously
  controlled Stage01 file; no HbA1c, no published holdout design distribution.
* Creates seven full-sampling-frame design inputs, including out-of-domain rows
  for valid domain/subpopulation variance estimation. No imputation/trimming.
* R 'survey' checks run automatically if Rscript and survey are installed.
* No stage is declared scientifically frozen without independent R checks and
  explicit protocol acceptance; technical QC and inferential QC are distinct.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
except ImportError as exc:
    raise SystemExit('STAGE09_DEPENDENCY_MISSING: pip install pandas numpy pyarrow') from exc

NAME = 'Stage 09_Survey_Weights_Common_Population_and_PSU_Design.py'
STAGE = 'Stage09'
PERIODS = [
 ('NHANES','2011_2012','WTMEC2YR','WTMEC2YR','SDMVSTRA','SDMVPSU',2.0,'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2011/DataFiles/DEMO_G.htm'),
 ('NHANES','2013_2014','WTMEC2YR','WTMEC2YR','SDMVSTRA','SDMVPSU',2.0,'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2013/DataFiles/DEMO_H.htm'),
 ('NHANES','2015_2016','WTMEC2YR','WTMEC2YR','SDMVSTRA','SDMVPSU',2.0,'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2015/DataFiles/DEMO_I.htm'),
 ('NHANES','2017_March2020','WTMECPRP','WTMECPRP','SDMVSTRA','SDMVPSU',3.2,'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/P_DEMO.htm'),
 ('NHANES','2021_2023','WTMEC2YR','WTPH2YR','SDMVSTRA','SDMVPSU',2.0,'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/GHB_L.htm'),
 ('KNHANES','2022','wt_itvex','wt_itvex','kstrata','psu',1.0,'KDCA_PUBLISHED_2022_2024_RAW_DATA_GUIDE'),
 ('KNHANES','2023','wt_itvex','wt_itvex','kstrata','psu',1.0,'KDCA_PUBLISHED_2022_2024_RAW_DATA_GUIDE'),
 ('KNHANES','2024','wt_itvex','wt_itvex','kstrata','psu',1.0,'KDCA_PUBLISHED_2022_2024_RAW_DATA_GUIDE'),
]
ROOT_DATA = Path('03_Joint_Data_Harmonization/07_Survey_Design')
ROOT_QC = Path('14_Quality_Control_and_Audit/Stage09')
ST08_OUT = Path('03_Joint_Data_Harmonization/08_Measurement_Equivalence/Outputs')
ST08_APPROVAL = Path('14_Quality_Control_and_Audit/Stage08/Approvals')
ST07_OUT = Path('03_Joint_Data_Harmonization/05_Missingness_and_Scoreability')
ST07_QC = Path('14_Quality_Control_and_Audit/02_Harmonization_QC/Stage07')
SOURCE = Path('03_Joint_Data_Harmonization/00_Stage01_Linked_Source')
ST01_AUDIT = Path('14_Quality_Control_and_Audit/01_Data_QC/Stage01/period_output_audit.csv')
EXPECTED_COUNTS = {
 ('NHANES','2011_2012'):(4712,4296,3942),
 ('NHANES','2013_2014'):(4891,4614,4260),
 ('NHANES','2015_2016'):(4716,4327,3993),
 ('NHANES','2017_March2020'):(7550,6713,5887),
 ('NHANES','2021_2023'):(6309,4890,4572),
 ('KNHANES','2022'):(4614,4473,3874),
 ('KNHANES','2023'):(5118,4947,4369),
}


def stop(msg): raise RuntimeError('STAGE09_STOP: ' + str(msg))
def require(cond, msg):
    if not cond: stop(msg)
def sha(path:Path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def read_json(path):
    require(path.is_file(),f'File not found: {path}')
    return json.loads(path.read_text(encoding='utf-8'))
def safe_path(root,p):
    p=Path(p)
    p=p if p.is_absolute() else root/p
    candidate=p.resolve()
    require(candidate.is_relative_to(root.resolve()),f'Out-of-project path: {p}')
    return candidate

def rel(root,p): return safe_path(root,p).relative_to(root.resolve()).as_posix()
def dump_json(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False,sort_keys=True,indent=2);f.write('\n')
def dump_csv(path,records,columns):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore');w.writeheader();w.writerows(records)
def load_csv(path):
    require(path.is_file(),f'File not found: {path}')
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def signed_stage08(root, requested_run_id):
    """Resolve an exact approved Stage08 run; never guess among archived approvals."""
    require(isinstance(requested_run_id,str) and requested_run_id.startswith('Stage08_')
            and '/' not in requested_run_id and '\\' not in requested_run_id
            and requested_run_id not in ('.','..'),
            'Specify exact approved Stage08 run with --stage08-run; no automatic latest/old selection')
    p=root/ST08_APPROVAL/requested_run_id/'Stage08_Scientific_Freeze_APPROVED.json'
    require(p.is_file(),f'Exact Stage08 signed approval missing: {p}')
    a=read_json(p);run=p.parent.name
    require(a.get('run_id')==run and a.get('status')=='SCIENTIFIC_METHOD_FREEZE_WITH_LIMITS_PASS', 'Stage08 caveated freeze missing/invalid')
    manifest_path=root/ST08_OUT/run/'Stage08_Manifest.json'
    gate_path=root/ST08_OUT/run/'Stage08_Scientific_Gate.json'
    contract_path=root/ST08_OUT/run/'I9_Sensitivity_Contract.json'
    require(sha(manifest_path)==a.get('stage08_manifest_sha256'),'Stage08 manifest changed since signed')
    require(sha(gate_path)==a.get('stage08_scientific_gate_sha256'),'Stage08 gate changed since signed')
    require(sha(contract_path)==a.get('stage08_i9_contract_sha256'),'Stage08 I9 contract changed since signed')
    canonical=root/'13_Code_and_Environment/11_Pipeline_Execution/stages/stage08.py'
    require(canonical.is_file() and sha(canonical)==a.get('stage08_script_sha256'),'Signed Stage08 code changed')
    m=read_json(manifest_path);gate=read_json(gate_path);contract=read_json(contract_path)
    require(contract.get('role')=='SENSITIVITY_ONLY' and contract.get('not_routine_fallback') is True, 'Stage08 I9 policy not preserved')
    require(contract.get('i9_protocol_version')=='2026-11-16' and contract.get('algorithm_identity_rule')=='COUNTRY_SPECIFIC_I10_OOF_CHAMPION' and contract.get('holdout_outcome_training_allowed') is False, 'Stage08 locked 2026-11-16 I9 registration not preserved')
    require(gate.get('confirmed_source_fields')==88 and gate.get('cdc_pages_readable')==35 and gate.get('documented_lab_methods')==8,'Stage08 evidence completeness not proven')
    require(gate.get('decision_summary')=={'PERMITTED_WITH_CAVEAT':24,'SENSITIVITY_ONLY':24,'SUPPORT_ONLY':16},'Unexpected Stage08 caveated gates')
    for f,digest in m.get('outputs',{}).items():
        pth=safe_path(root,f)
        require(pth.is_file() and sha(pth)==digest,f'Stage08 output hash changed: {f}')
    for f,digest in m.get('inputs',{}).items():
        pth=safe_path(root,f)
        require(pth.is_file() and sha(pth)==digest, f'Stage08 input hash changed: {f}')
    require(m.get('stage08_code_sha256')==sha(canonical) and m.get('no_2024_outcome_read') is True,'Stage08 code/source protection mismatch')
    for stage,h in m.get('upstream_approval_hashes',{}).items():
        require(stage in {'Stage04','Stage05','Stage06','Stage07'}, 'Unknown upstream stage in Stage08 manifest')
        found=list((root/'14_Quality_Control_and_Audit/02_Harmonization_QC'/stage).glob(f'{stage}_*/{stage}_Scientific_Freeze_APPROVED.json'))
        require(sum(sha(x)==h for x in found)==1,f'{stage} approval hash not found')
    require(len(m.get('upstream_approval_hashes',{}))==4,'Stage08 must have 4 signed upstream stages')
    return {'approval':a,'approval_path':rel(root,p),'approval_sha':sha(p), 'run_id':run,
            'manifest':m,'gate':gate,'i9':contract,'manifest_sha':sha(manifest_path)}

def signed_stage07(root,st08):
    base=root/ST07_QC
    found=[]
    for p in base.glob('Stage07_*/Stage07_Scientific_Freeze_APPROVED.json'):
        if sha(p)==st08['manifest']['upstream_approval_hashes']['Stage07']:found.append(p)
    require(len(found)==1,'Stage07 approved source ambiguous or missing')
    ap=found[0];a=read_json(ap);run=ap.parent.name
    require(a.get('run_id')==run and a.get('status','').startswith('SCIENTIFIC_') and a.get('status','').endswith('_PASS'),'Stage07 signed status invalid')
    vpath=ap.parent/'Stage07_Verification.json';v=read_json(vpath)
    require(a.get('stage07_verification_sha256')==sha(vpath),'Stage07 technical verification changed')
    require(v.get('run_id')==run and v.get('KR2024_outcome_accessed') is False,'Stage07 link/holdout invalid')
    require(v.get('clinical_candidates_7periods')==37910 and v.get('lab_measured_7periods')==34260 and v.get('lab_measured_I10_complete_7periods')==30897,'Stage07 totals mismatch')
    baseout=root/ST07_OUT/run
    for name,digest in v.get('output_sha256',{}).items():
        p=safe_path(baseout,name)
        require(p.is_file() and sha(p)==digest,f'Stage07 output changed {name}')
    return {'run_id':run,'verification':v,'approval_sha':sha(ap),'base':baseout}

def source_path(country,period):
    if country=='NHANES':return SOURCE/f'NHANES_{period}_linked.csv.gz'
    if period=='2024':return SOURCE/'KNHANES_2024_ID_DESIGN_ONLY_HOLDOUT.csv.gz'
    return SOURCE/f'KNHANES_{period}_source_bytes.csv.gz'

def source_hash_manifest(root):
    rows=load_csv(root/ST01_AUDIT)
    byname={}
    for r in rows:
        p=r.get('output_path','');d=r.get('output_sha256','').lower()
        require(p not in byname and len(d)==64,'Stage01 source inventory duplicate or malformed')
        byname[p]=d
    require(len(byname)==8, 'Stage01 source inventory requires eight source files')
    # The Stage05 signed input hashes are the independent record of the Stage01
    # controlled sources used for downstream predictor harmonization.
    return byname

def verify_frozen_source_lineage(root, st08, registered):
    candidates=[x for x in st08['manifest'].get('inputs',{}) if x.endswith('/Stage05_Verification.json')]
    require(len(candidates)==1,'Expected one signed Stage05 verification in Stage08 input manifest')
    upstream=read_json(safe_path(root,candidates[0]))
    known=upstream.get('source_sha256',{})
    require(len(known)==8,'Stage05 historical source hash ledger incomplete')
    for name,digest in registered.items():
        require(known.get(name)==digest,'Stage01 data source differs from Stage05 frozen lineage: '+name)
    return True

def assert_official_documentation(root,st08):
    # Use ONLY official files already checksum verified by Stage08.
    cache=root/'14_Quality_Control_and_Audit/Stage08/Official_CDC_Codebook_Cache'
    registered=st08['manifest'].get('source_statuses',{})
    def document(url, required):
        r=registered.get(url)
        require(r and r.get('source_status')=='SOURCE_READABLE_CACHED_OFFICIAL_URL','Missing official CDC doc in signed Stage08 manifest '+url)
        path=cache/(hashlib.sha256(url.encode()).hexdigest()[:22]+'.html')
        require(path.is_file() and sha(path)==r['cached_sha256'],'CDC cached document hash invalid: '+url)
        data=path.read_bytes().decode('utf-8','replace').upper()
        require(all(term.upper() in data for term in required), 'CDC codebook required terms not found: '+url)
        return r['cached_sha256']
    evidence={}
    for country,period,base_w,out_w,strata,psu,span,url in PERIODS:
        if country=='NHANES':
            targets=[base_w, strata,psu] if period!='2021_2023' else ['WTPH2YR','LBXGH']
            evidence[(country,period)]=document(url,targets)
            if period=='2021_2023':
                demo='https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/DEMO_L.htm'
                document(demo,['WTMEC2YR','SDMVSTRA','SDMVPSU'])
    # PDF and text are frozen by Stage08 input manifest; text must actually mention design fields.
    guide=root/'13_Code_and_Environment/11_Pipeline_Execution/stages/stage08_assets/KDCA_2022_2024_Guide_pdftotext.txt'
    require(guide.is_file(),'KDCA 2022–24 guide missing')
    s=guide.read_text(encoding='utf-8',errors='replace').lower()
    require(all(x in s for x in ['wt_itvex','kstrata','psu']),'KDCA official guide does not document weight and design fields')
    evidence.update({('KNHANES',y):sha(guide) for y in ('2022','2023','2024')})
    return evidence

def source_header(path):
    return list(pd.read_csv(path, compression='gzip', encoding='latin1',nrows=0).columns)

def audited_weights(s, label, require_positive=False):
    # No silent repair of missing, negative, infinite weights.
    vals=pd.to_numeric(s,errors='coerce')
    invalid=vals.notna() & (~np.isfinite(vals) | (vals<0))
    require(not invalid.any(),f'{label}: negative/nonfinite weights detected')
    if require_positive:
        require(vals.notna().all() and (vals>0).all(),f'{label}: missing or zero weight in required domain')
    return vals.astype('float64')

def normalize_psu_codes(series,country,period):
    """Return stable nonmissing PSU IDs; preserve valid alpha-numeric KNHANES IDs.

    KNHANES source SAS has character psu (e.g. YA01). Stage01 may have
    serialized its SAS bytes representation as the literal text b'YA01'.
    Only that exact supported serialization is decoded, without recoding
    PSU identity. US released design codes must remain positive integers.
    """
    if country=='NHANES':
        numeric=pd.to_numeric(series,errors='coerce')
        require(numeric.notna().all(),f'{country}/{period}: missing or nonnumeric PSU')
        require(np.isfinite(numeric).all() and (numeric>0).all() and
                np.equal(numeric,np.floor(numeric)).all(),
                f'{country}/{period}: invalid numeric PSU')
        return numeric.astype('int64').astype('string')
    text_codes=series.astype('string').str.strip()
    # Pandas read_sas -> Stage01 CSV preserves bytes via repr() in many files.
    text_codes=text_codes.str.replace(r"^b'([A-Za-z0-9_-]+)'$",r"\1",regex=True)
    text_codes=text_codes.str.replace(r'^b"([A-Za-z0-9_-]+)"$',r"\1",regex=True)
    valid=text_codes.notna() & text_codes.str.fullmatch(r'[A-Za-z0-9_-]+').fillna(False)
    require(valid.all(),f'{country}/{period}: missing/invalid character PSU code; do not impute clusters')
    return text_codes.astype('string')

def source_design_frame(root,country,period,base_w,out_w,stratum,psu,stage07,source_hashes):
    p=root/source_path(country,period)
    require(p.is_file(),f'Stage01 missing source {p}')
    relative=rel(root,p)
    require(sha(p)==source_hashes.get(relative),f'Stage01 source digest does not match audited original: {relative}')
    holdout=(country,period)==('KNHANES','2024')
    fields={'SEQN' if country=='NHANES' else 'ID',base_w,out_w,stratum,psu}
    header=source_header(p)
    require(fields.issubset(header),f'{country}/{period}: missing design fields: {sorted(fields-set(header))}')
    if holdout:
        require('HE_HbA1c' not in header and 'LBXGH' not in header,'2024 controlled Stage01 source contains an outcome column')
        # In this stage, restricted design records are explicitly authorized;
        # never access HbA1c, other clinical or model fields.
    raw=pd.read_csv(p,compression='gzip',encoding='latin1',usecols=list(fields),
                    dtype={'SEQN':'string','ID':'string'},low_memory=False)
    idcol='SEQN' if country=='NHANES' else 'ID'
    ids=raw[idcol].astype('string')
    require(len(raw)>0 and not ids.isna().any() and not ids.duplicated().any(),f'{country}/{period} Stage01 ID invalid')
    raw=raw.rename(columns={idcol:'participant_id',base_w:'base_weight',stratum:'stratum_raw',psu:'psu_raw'})
    if out_w==base_w:
        raw['evaluation_weight']=raw['base_weight']
    else: raw=raw.rename(columns={out_w:'evaluation_weight'})
    raw['base_weight']=audited_weights(raw['base_weight'],f'{country}/{period} base')
    raw['evaluation_weight']=audited_weights(raw['evaluation_weight'],f'{country}/{period} outcome')
    # Design strata and PSUs are IDENTIFIERS, not model measurements.
    # US public-use SDMVPSU is numeric; KNHANES psu is a character cluster
    # identifier (e.g. YA01). Stage01 pandas SAS import may serialize bytes
    # into text such as b'YA01'. Never pd.to_numeric() Korean cluster IDs.
    strv=pd.to_numeric(raw['stratum_raw'],errors='coerce')
    require(strv.notna().all(),f'{country}/{period}: stratum missing or nonnumeric')
    require(np.isfinite(strv).all() and (strv>0).all() and np.equal(strv,np.floor(strv)).all(),
            f'{country}/{period}: invalid stratum identifier')
    raw['stratum_raw']=strv.astype('int64').astype('string')
    raw['psu_raw']=normalize_psu_codes(raw['psu_raw'],country,period)
    # A true PSU must not be assigned to more than one stratum within a
    # survey period. This check does not change any source identifiers.
    if country=='KNHANES':
        cross=raw.groupby('psu_raw',dropna=False)['stratum_raw'].nunique(dropna=False)
        require(not (cross>1).any(),f'{country}/{period}: a PSU maps to multiple strata; verify official design')
    raw['participant_id']=raw['participant_id'].astype('string')
    raw['survey_stratum_key']=(country+'|'+period+'|'+raw['stratum_raw']).astype('string')
    raw['survey_psu_key']=(raw['survey_stratum_key']+'|'+raw['psu_raw']).astype('string')
    f07=stage07['base']/('HOLDOUT_2024_RESTRICTED/Stage07_KNHANES_2024.parquet' if holdout else f'Stage07_{country}_{period}.parquet')
    required=['participant_id'] if holdout else ['participant_id','hba1c_lab_observed','I5_scoreable','I7_scoreable','I10_scoreable','is_common_I10_measured']
    p07=pd.read_parquet(f07,columns=required)
    p07['participant_id']=p07['participant_id'].astype('string')
    require(not p07.participant_id.isna().any() and not p07.participant_id.duplicated().any(),f'{country}/{period} Stage07 participant IDs invalid')
    merged=raw.merge(p07,on='participant_id',how='left',validate='one_to_one',indicator='stage07_link',sort=False)
    require(len(merged)==len(raw) and int(merged.stage07_link.eq('both').sum())==len(p07),f'{country}/{period}: signed clinical cohort ID linkage changed')
    merged['in_clinical']=merged.stage07_link.eq('both').astype('int8')
    merged=merged.drop(columns='stage07_link')
    if holdout:
        # Do not compute or publish 2024 weight distributions, PSU counts,
        # scoreability rates, or any outcome-related indicator.
        merged=merged[['participant_id','stratum_raw','psu_raw','survey_stratum_key','survey_psu_key','base_weight','evaluation_weight','in_clinical']]
        return merged,{'country':country,'period':period,'holdout':'YES','source_path':relative,
                       'source_sha256':source_hashes[relative],'source_verified':'PASS','review':'RESTRICTED_DESIGN_ONLY_NO_AGGREGATES'}
    for col in required[1:]:
        # Missing only if not clinical, not a negative diagnosis.
        require(merged.loc[merged.in_clinical.eq(1),col].notna().all(),f'{country}/{period} Stage07 missing {col}')
    for col,flag in [('hba1c_lab_observed','in_lab'),('I5_scoreable','in_I5'),('I7_scoreable','in_I7'),('I10_scoreable','in_I10'),('is_common_I10_measured','in_common')]:
        merged[flag]=merged[col].astype('boolean').fillna(False).astype('int8')
    require(((merged.in_lab==1)&(merged.in_clinical!=1)).sum()==0,'Lab denominator not within clinical candidates')
    require(((merged.in_common==1)&(merged.in_clinical!=1)).sum()==0,'Common I10 denominator not within clinical candidates')
    require(((merged.in_common==1)&(merged.in_I10!=1)).sum()==0,'Common I10 inconsistent')
    require(((merged.in_common==1)&(merged.in_lab!=1)).sum()==0,'Common I10 not measured')
    require(((merged.in_I10==1)&(merged.in_I7!=1)).sum()==0 and ((merged.in_I7==1)&(merged.in_I5!=1)).sum()==0,'Information nesting invalid')
    clinical=int(merged.in_clinical.sum());measured=int(merged.in_lab.sum());common=int(merged.in_common.sum())
    require((clinical,measured,common)==EXPECTED_COUNTS[(country,period)],f'{country}/{period}: Stage07 clinical/measured/common numbers changed')
    require(((merged.in_common==1)& (~(merged.evaluation_weight>0))).sum()==0,f'{country}/{period}: outcome evaluation weight invalid for I10 measured sample')
    require(((merged.in_clinical==1)& (~(merged.base_weight>0))).sum()==0,f'{country}/{period}: base examination weight invalid for clinical candidates')
    # Domain flags are preserved for design-based variance; NEVER simply drop all out-of-domain rows.
    merged=merged[['participant_id','stratum_raw','psu_raw','survey_stratum_key','survey_psu_key',
                   'base_weight','evaluation_weight','in_clinical','in_lab','in_I5','in_I7','in_I10','in_common']]
    base=merged.loc[merged.base_weight>0]
    evalw=merged.loc[merged.evaluation_weight>0]
    psu_by_strata=evalw.groupby('survey_stratum_key',sort=False)['survey_psu_key'].nunique()
    base_den=base.loc[base.in_clinical==1,'base_weight'].sum()
    base_measured=base.loc[base.in_lab==1,'base_weight'].sum()
    base_common=base.loc[base.in_common==1,'base_weight'].sum()
    eval_lab=evalw.loc[evalw.in_lab==1,'evaluation_weight'].sum()
    eval_common=evalw.loc[evalw.in_common==1,'evaluation_weight'].sum()
    summary={'country':country,'period':period,'holdout':'NO','source_path':relative,
             'source_sha256':source_hashes[relative], 'source_verified':'PASS',
             'survey_frame_rows':len(merged), 'clinical_candidate_n':clinical,
             'lab_measured_n':measured,'common_I10_measured_n':common,
             'base_weight_positive_n':len(base),'eval_weight_positive_n':len(evalw),
             'eval_weight_zero_or_missing_n':int((~(merged.evaluation_weight>0)).sum()),
             'positive_eval_strata':len(psu_by_strata),'positive_eval_psus':int(psu_by_strata.sum()),
             'positive_eval_design_df':int(psu_by_strata.sum()-len(psu_by_strata)),
             'positive_eval_lonely_strata':int((psu_by_strata==1).sum()),
             'weighted_base_clinical_total_UNCALIBRATED':float(base_den),
             'weighted_eval_lab_total_UNCALIBRATED':float(eval_lab),
             'weighted_eval_common_I10_total_UNCALIBRATED':float(eval_common),
             'weighted_lab_share_among_clinical_BASE_WEIGHTS':float(base_measured/base_den),
             'weighted_common_share_among_clinical_BASE_WEIGHTS':float(base_common/base_den),
             'weighted_common_share_within_eval_positive_frame':float(evalw.loc[evalw.in_common==1,'evaluation_weight'].sum()/evalw.evaluation_weight.sum()),
             'analysis_domain_weight_n':int(((merged.in_common==1)&(merged.evaluation_weight>0)).sum()),
             'review':'DESIGN_DIAGNOSTIC_NOT_FINAL_INFERENCE'}
    require(summary['positive_eval_design_df']>0,f'{country}/{period}: no survey design degrees of freedom')
    return merged,summary

# The R script lives under the Stage09 run folder (not a second Stage09 entry point).
R_CODE = r'''#!/usr/bin/env Rscript
args <- commandArgs(trailingOnly=TRUE)
if (length(args)!=2) stop('Require input manifest and output CSV')
if (!requireNamespace('survey', quietly=TRUE)) stop('R survey package missing')
options(survey.lonely.psu='adjust',survey.adjust.domain.lonely=TRUE)
meta <- read.csv(args[1],stringsAsFactors=FALSE)
records <- list()
for (i in seq_len(nrow(meta))) {
   r <- meta[i,]
   d <- read.csv(gzfile(r$design_file),stringsAsFactors=FALSE)
   d$in_clinical <- as.integer(d$in_clinical)
   d$in_lab <- as.integer(d$in_lab)
   d$in_common <- as.integer(d$in_common)
   d$base_weight <- as.numeric(d$base_weight)
   d$evaluation_weight <- as.numeric(d$evaluation_weight)
   common_ok <- !is.na(d$survey_stratum_key)&!is.na(d$survey_psu_key)
   b <- d[common_ok & is.finite(d$base_weight) & d$base_weight>0,,drop=FALSE]
   e <- d[common_ok & is.finite(d$evaluation_weight) & d$evaluation_weight>0,,drop=FALSE]
   if(nrow(b)==0 || nrow(e)==0) stop('No positive-weight full frame ',r$period)
   # Full survey design created BEFORE any domain restriction.
   design_a <- survey::svydesign(ids=~survey_psu_key,strata=~survey_stratum_key,
       weights=~base_weight,data=b,nest=TRUE)
   design_bc <- survey::svydesign(ids=~survey_psu_key,strata=~survey_stratum_key,
       weights=~evaluation_weight,data=e,nest=TRUE)
   clinical <- subset(design_a,in_clinical==1L)
   lab <- subset(design_bc,in_lab==1L)
   paired <- subset(design_bc,in_common==1L)
   a_total <- as.numeric(coef(survey::svytotal(~in_clinical,design_a,na.rm=TRUE)))
   b_total <- as.numeric(coef(survey::svytotal(~in_lab,design_bc,na.rm=TRUE)))
   c_total <- as.numeric(coef(survey::svytotal(~in_common,design_bc,na.rm=TRUE)))
   c_mean <- survey::svymean(~in_common,design_bc,na.rm=TRUE)
   records[[length(records)+1]] <- data.frame(
     country=r$country,period=r$period,status='R_SURVEY_REFERENCE_PASS',
     weighted_common_share=as.numeric(coef(c_mean)),
     reference_se=as.numeric(survey::SE(c_mean)),
     full_design_df=survey::degf(design_bc),domain_design_df=survey::degf(paired),
     domain_n=sum(e$in_common==1L),
     a_weighted_clinical_total=a_total,
     b_weighted_lab_total=b_total,
     c_weighted_common_total=c_total,
     a_domain_n=sum(b$in_clinical==1L),
     b_domain_n=sum(e$in_lab==1L),
     a_domain_df=survey::degf(clinical),
     b_domain_df=survey::degf(lab),
     stringsAsFactors=FALSE)
}
out <- do.call(rbind,records)
write.csv(out,args[2],row.names=FALSE,fileEncoding='UTF-8')
'''

def r_reference_run(root,out,records):
    manifest=out/'R_reference_input_manifest.csv'
    lst=[{'country':r['country'],'period':r['period'],
          'design_file':str((out/'Design_Inputs'/f"Design_{r['country']}_{r['period']}.csv.gz").resolve())} for r in records]
    dump_csv(manifest,lst,['country','period','design_file'])
    rscript=out/'Stage09_R_survey_reference.R'
    with rscript.open('x',encoding='utf-8') as f:f.write(R_CODE)
    dest=out/'R_survey_reference_checks.csv'
    executable=shutil.which('Rscript')
    if not executable:
        dump_csv(dest,[{'country':r['country'],'period':r['period'],
             'status':'R_NOT_INSTALLED','weighted_common_share':'','reference_se':'',
             'full_design_df':'','domain_design_df':'','domain_n':'',
             'a_weighted_clinical_total':'','b_weighted_lab_total':'','c_weighted_common_total':'',
             'a_domain_n':'','b_domain_n':'','a_domain_df':'','b_domain_df':''} for r in records],
             ['country','period','status','weighted_common_share','reference_se','full_design_df','domain_design_df','domain_n',
              'a_weighted_clinical_total','b_weighted_lab_total','c_weighted_common_total','a_domain_n','b_domain_n','a_domain_df','b_domain_df'])
        return 'R_REFERENCE_PENDING_NO_RSCRIPT'
    check=subprocess.run([executable,'--vanilla','-e','cat(requireNamespace("survey",quietly=TRUE))'],capture_output=True,text=True,timeout=60)
    if check.returncode!=0 or 'TRUE' not in check.stdout:
        dump_csv(dest,[{'country':r['country'],'period':r['period'],
             'status':'R_SURVEY_PACKAGE_MISSING','weighted_common_share':'','reference_se':'',
             'full_design_df':'','domain_design_df':'','domain_n':'',
             'a_weighted_clinical_total':'','b_weighted_lab_total':'','c_weighted_common_total':'',
             'a_domain_n':'','b_domain_n':'','a_domain_df':'','b_domain_df':''} for r in records],
             ['country','period','status','weighted_common_share','reference_se','full_design_df','domain_design_df','domain_n',
              'a_weighted_clinical_total','b_weighted_lab_total','c_weighted_common_total','a_domain_n','b_domain_n','a_domain_df','b_domain_df'])
        return 'R_REFERENCE_PENDING_SURVEY_PACKAGE_MISSING'
    try:
        p=subprocess.run([executable,'--vanilla',str(rscript),str(manifest),str(dest)],capture_output=True,text=True,timeout=240)
    except Exception as e:
        dump_csv(dest,[{'country':r['country'],'period':r['period'],
             'status':'R_RUN_FAILED','weighted_common_share':'','reference_se':'',
             'full_design_df':'','domain_design_df':'','domain_n':'',
             'a_weighted_clinical_total':'','b_weighted_lab_total':'','c_weighted_common_total':'',
             'a_domain_n':'','b_domain_n':'','a_domain_df':'','b_domain_df':''} for r in records],
             ['country','period','status','weighted_common_share','reference_se','full_design_df','domain_design_df','domain_n',
              'a_weighted_clinical_total','b_weighted_lab_total','c_weighted_common_total','a_domain_n','b_domain_n','a_domain_df','b_domain_df'])
        (out/'R_survey_failure.txt').write_text(str(e)[:1000],encoding='utf-8')
        return 'R_REFERENCE_ERROR'
    if p.returncode!=0 or not dest.is_file():
        dump_csv(dest,[{'country':r['country'],'period':r['period'],
             'status':'R_RUN_FAILED','weighted_common_share':'','reference_se':'',
             'full_design_df':'','domain_design_df':'','domain_n':'',
             'a_weighted_clinical_total':'','b_weighted_lab_total':'','c_weighted_common_total':'',
             'a_domain_n':'','b_domain_n':'','a_domain_df':'','b_domain_df':''} for r in records],
             ['country','period','status','weighted_common_share','reference_se','full_design_df','domain_design_df','domain_n',
              'a_weighted_clinical_total','b_weighted_lab_total','c_weighted_common_total','a_domain_n','b_domain_n','a_domain_df','b_domain_df'])
        (out/'R_survey_failure.txt').write_text((p.stderr+'\n'+p.stdout)[:6000],encoding='utf-8')
        return 'R_REFERENCE_ERROR'
    values=load_csv(dest)
    require(len(values)==7 and all(x['status']=='R_SURVEY_REFERENCE_PASS' for x in values),'R survey reference row mismatch')
    byperiod={(r['country'],r['period']):r for r in records}
    for r in values:
        m=byperiod[(r['country'],r['period'])]
        require(abs(float(r['weighted_common_share'])-m['weighted_common_share_within_eval_positive_frame'])<1e-8, 'R-Python weighted mean discrepancy')
        require(int(float(r['full_design_df']))==m['positive_eval_design_df'], 'R survey design degrees-of-freedom discrepancy')
        require(int(float(r['domain_n']))==m['common_I10_measured_n'], 'R survey domain population changed')
        for rk,mk in [('a_weighted_clinical_total','weighted_base_clinical_total_UNCALIBRATED'),
                       ('b_weighted_lab_total','weighted_eval_lab_total_UNCALIBRATED'),
                       ('c_weighted_common_total','weighted_eval_common_I10_total_UNCALIBRATED')]:
            require(math.isclose(float(r[rk]),float(m[mk]),rel_tol=1e-10,abs_tol=1e-6),
                    'R-Python A/B/C weighted denominator mismatch: '+rk)
        require(int(float(r['a_domain_n']))==m['clinical_candidate_n'] and
                int(float(r['b_domain_n']))==m['lab_measured_n'],
                'R-Python A/B sample count mismatch')
    return 'R_SURVEY_REFERENCE_PASS'

def run(root, stage08_run):
    root=root.resolve()
    st08=signed_stage08(root,stage08_run)
    st07=signed_stage07(root,st08)
    official=assert_official_documentation(root,st08)
    sources=source_hash_manifest(root)
    verify_frozen_source_lineage(root,st08,sources)
    timestamp=datetime.now(timezone.utc).strftime('Stage09_%Y%m%dT%H%M%S_%fZ')
    out=root/ROOT_DATA/timestamp
    qc=root/ROOT_QC/'runs'/timestamp
    require(not out.exists() and not qc.exists(),'Run output already exists')
    out.mkdir(parents=True);qc.mkdir(parents=True)
    summaries=[];contract=[];source_hashes={}
    for country,period,base_w,out_w,stratum,psu,span,url in PERIODS:
        holdout=country=='KNHANES' and period=='2024'
        frame,diag=source_design_frame(root,country,period,base_w,out_w,stratum,psu,st07,sources)
        path=out/('HOLDOUT_2024_RESTRICTED' if holdout else 'Design_Inputs')/f'Design_{country}_{period}.csv.gz'
        path.parent.mkdir(parents=True,exist_ok=True)
        frame.to_csv(path,index=False,encoding='utf-8',compression={'method':'gzip','compresslevel':6,'mtime':0})
        if holdout:
            os.chmod(path.parent,0o700)
            os.chmod(path,0o600)
            dump_json(path.parent/'Stage09_KR2024_Design_Access.json',{
                'stage':'Stage09','access_utc':datetime.now(timezone.utc).isoformat(),
                'access_mode':'STAGE01_CONTROLLED_DESIGN_COLUMNS_ONLY',
                'input_source':diag['source_path'],'source_sha256':diag['source_sha256'],
                'columns_accessed':['ID','kstrata','psu','wt_itvex'],
                'stage07_restricted_id_linkage_only':True,
                'outcome_accessed':False,'model_prediction_accessed':False,
                'outcome_distribution_computed':False,
                'holdout_design_distribution_published':False,
                'no_holdout_based_selection_or_parameter_tuning':True})
            os.chmod(path.parent/'Stage09_KR2024_Design_Access.json',0o600)
        source_hashes[diag['source_path']]=diag['source_sha256']
        period_type=('PREPANDEMIC_3_POINT_2_YEARS' if period=='2017_March2020' else
                     'PHLEBOTOMY_SPECIFIC_WEIGHT' if period=='2021_2023' else 'ANNUAL_KDCA' if country=='KNHANES' else 'STANDARD_2_YEAR_MEC')
        contract.append({'country':country,'period':period,'period_span_years':span,
           'period_type':period_type,'hba1c_component':'GHB_L / BLOOD' if period=='2021_2023' else 'GHB_PREPANDEMIC' if period=='2017_March2020' else 'ANNUAL_HE_HbA1c' if country=='KNHANES' else 'GHB',
           'clinical_base_weight':base_w,'hba1c_evaluation_weight':out_w,
           'stratum_field':stratum,'psu_field':psu,'stratum_key':'country|period|stratum',
           'psu_key':'country|period|stratum|psu','psu_storage_type':'CHARACTER_CLUSTER_ID' if country=='KNHANES' else 'NUMERIC_PUBLIC_PSU',
           'official_source':url,'official_document_sha256':official[(country,period)],
           'stage01_source':diag['source_path'],'stage01_sha256':diag['source_sha256'],
           'same_target_for_S5_S7_S10_predictions':'REQUIRED_FUTURE_STAGE25_PLUS',
           'single_period_weight_multiplier':1.0,
           'pooling_rule':'NO_AUTOMATIC_TEMPORAL_POOLING' if country=='NHANES' and period not in ('2011_2012','2013_2014') else 'DEVELOPMENT_POOL_1_OVER_2' if (period in ('2011_2012','2013_2014','2022','2023')) else 'NOT_WITHIN_DEVELOPMENT_POOL',
           'domain_rule':'FULL_FRAME_FIRST_THEN_SUBSET; NEVER_DROP_OUT_OF_DOMAIN_FOR_VARIANCE',
           'lonely_psu_rule':'R_SURVEY_ADJUST_WITH_EXPLICIT_DOMAIN_CHECK',
           '2024_access':'RESTRICTED_NONLAB_DESIGN_ONLY_NO_AGGREGATE' if holdout else 'NONHOLDOUT_DESIGN_ONLY',
           'stage08_measurement_limits':'INHERITED_WITHOUT_UPGRADING',
           'contract_status':'SCHEMA_AND_RESTRICTED_DESIGN_VALIDATED' if holdout else 'DESIGN_SOURCE_VERIFIED'})
        if not holdout:summaries.append(diag)
        else: # Only print metadata status; no 2024 distributions or row counts.
            pass
        print(f'{country} {period}: '+('RESTRICTED_ID_DESIGN_ONLY' if holdout else f"clinical={diag['clinical_candidate_n']} lab={diag['lab_measured_n']} common_I10={diag['common_I10_measured_n']}"),flush=True)
        del frame
    require(sum(r['clinical_candidate_n'] for r in summaries)==37910,'Clinical totals mismatch')
    require(sum(r['lab_measured_n'] for r in summaries)==34260,'Lab measurement totals mismatch')
    require(sum(r['common_I10_measured_n'] for r in summaries)==30897,'Common complete totals mismatch')
    dump_csv(out/'Eight_Period_Survey_Contract.csv',contract,list(contract[0]))
    dump_csv(out/'Seven_Period_Design_QC.csv',summaries,list(summaries[0]))
    pool=[{'country':'NHANES','development_periods':'2011_2012;2013_2014','per_cycle_multiplier':0.5,
           'raw_weight':'WTMEC2YR','pooled_weight':'WTMEC2YR/2','strata_nesting':'country|period|stratum','psu_nesting':'country|period|stratum|psu',
           'usage':'ONLY_PRESPECIFIED_US_DEV; NOT_TEMPORAL_VALIDATION'},
          {'country':'KNHANES','development_periods':'2022;2023','per_cycle_multiplier':0.5,
           'raw_weight':'wt_itvex','pooled_weight':'wt_itvex/2','strata_nesting':'country|period|stratum','psu_nesting':'country|period|stratum|psu',
           'usage':'ONLY_PRESPECIFIED_KR_DEV; KR2024 EXCLUDED'}]
    dump_csv(out/'Pooled_Development_Design_Contract.csv',pool,list(pool[0]))
    # Three protocol populations are distinct: clinical candidates A use the
    # clinical examination weight; labelled B / I10 paired C use the
    # legitimate HbA1c evaluation weight. KR2024 is schema-only here.
    targets=[]
    for s in summaries:
        for population,nkey,wkey,weight_field in (
            ('A_CLINICAL_CANDIDATE','clinical_candidate_n','weighted_base_clinical_total_UNCALIBRATED',
             next(x[2] for x in PERIODS if x[:2]==(s['country'],s['period']))),
            ('B_HBA1C_LAB_VALID','lab_measured_n','weighted_eval_lab_total_UNCALIBRATED',
             next(x[3] for x in PERIODS if x[:2]==(s['country'],s['period']))),
            ('C_I10_COMMON_PAIRED','common_I10_measured_n','weighted_eval_common_I10_total_UNCALIBRATED',
             next(x[3] for x in PERIODS if x[:2]==(s['country'],s['period'])))):
            targets.append({'country':s['country'],'period':s['period'],
                            'population':population,'unweighted_n':s[nkey],
                            'weighted_total_UNCALIBRATED':s[wkey],
                            'survey_weight':weight_field,
                            'domain_variance_rule':'FULL_SURVEY_FRAME_FIRST_SUBPOPULATION_SECOND',
                            'status':'DESIGN_DENOMINATOR_NOT_DISEASE_PREVALENCE'})
    for pop in ('A_CLINICAL_CANDIDATE','B_HBA1C_LAB_VALID','C_I10_COMMON_PAIRED'):
        targets.append({'country':'KNHANES','period':'2024','population':pop,
                        'unweighted_n':'','weighted_total_UNCALIBRATED':'',
                        'survey_weight':'wt_itvex',
                        'domain_variance_rule':'RESTRICTED_DESIGN_ONLY',
                        'status':'HOLDOUT_DENOMINATOR_NOT_RELEASED_AT_STAGE09'})
    dump_csv(out/'Target_Population_Weight_Denominators.csv',targets,list(targets[0]))
    rstatus=r_reference_run(root,out,summaries)
    issues=[]
    for r in summaries:
        if r['positive_eval_lonely_strata']:
            issues.append(f"{r['country']}/{r['period']}: {r['positive_eval_lonely_strata']} lonely stratum/strata; design variance needs disclosed handling")
    if rstatus!='R_SURVEY_REFERENCE_PASS':issues.append('R survey design-based reference is NOT verified: '+rstatus)
    gate={'stage':'Stage09','run_id':timestamp,
         'stage08_signed_run':st08['run_id'],'stage08_approval_sha256':st08['approval_sha'],
         'stage07_signed_run':st07['run_id'],'stage07_approval_sha256':st07['approval_sha'],
         'eight_period_design_contracts':len(contract),'nonholdout_design_inputs':len(summaries),
         'clinical_candidates_7periods':37910,'lab_measured_7periods':34260,'common_I10_measured_7periods':30897,
         'special_us_prepandemic_weight':'WTMECPRP','us_2021_2023_hba1c_weight':'WTPH2YR',
         'korea_examination_weight':'wt_itvex', 'knhanes_psu_format':'CHARACTER_PSU_YA01_EXAMPLE;_STAGE01_SAS_BYTES_REPR_DECODED', 'kr2024_outcome_accessed':False,
         'kr2024_design_only_column_restriction':True,'kr2024_design_distributions_reported':False,
         'stage08_restrictions_preserved':True,'i9_sensitivity_only':True,
         'r_reference_status':rstatus,'warnings':issues,
         'scientific_status':'DESIGN_AUTOMATED_AND_R_REFERENCE_PASS_PENDING_EXPLICIT_FREEZE' if rstatus=='R_SURVEY_REFERENCE_PASS' else 'TECHNICAL_DESIGN_QC_PASS_R_REFERENCE_PENDING',
         'interpretation':'No HbA1c labels loaded or national prevalence/CIs computed; R reference checks weight/design and domain only. Stage10 still freezes analysis eligibility.'}
    dump_json(out/'Stage09_Scientific_Gate.json',gate)
    outputs={rel(root,p):sha(p) for p in out.rglob('*') if p.is_file()}
    manifest={'stage':'Stage09','run_id':timestamp,'generated_utc':datetime.now(timezone.utc).isoformat(),
         'script_sha256':sha(Path(__file__).resolve()),'stage08_signed_run':st08['run_id'],
         'stage08_approval_path':st08['approval_path'],'stage08_approval_sha256':st08['approval_sha'],
         'stage08_manifest_sha256':st08['manifest_sha'],'stage07_run':st07['run_id'],
         'stage07_approval_sha256':st07['approval_sha'],
         'source_sha256':source_hashes,'outputs':outputs,
         'holds_2024_design_only':True,'2024_outcome_read':False,'2024_numeric_design_aggregates_published':False,
         'r_reference_status':rstatus,'python_version':sys.version,'pandas_version':pd.__version__,
         'platform':platform.platform()}
    dump_json(out/'Stage09_Manifest.json',manifest)
    dump_json(qc/'Stage09_Verification.json',{
        'stage':'Stage09','run_id':timestamp,'manifest_sha256':sha(out/'Stage09_Manifest.json'),
        'gate_sha256':sha(out/'Stage09_Scientific_Gate.json'),
        'status':'TECHNICAL_QC_PASS_NOT_SCIENTIFIC_FREEZE',
        'r_reference_status':rstatus,'kr2024_outcome_accessed':False})
    print('\n========== Stage09 自动科学设计审计 ==========')
    print('Stage08 signed freeze: PASS | run:',st08['run_id'])
    print('Seven-period sample: 37910 / 34260 / 30897: PASS')
    print('Eight survey contracts:',len(contract),'| seven nonholdout design input files:',len(summaries))
    print('US 2017–Mar2020: WTMECPRP | US 2021–23 blood: WTPH2YR')
    print('KNHANES 2024: design-only controlled columns; no outcome/aggregates')
    print('R survey reference:',rstatus)
    print('Scientific status:',gate['scientific_status'])
    print('Run directory:',out)
    return 0

def validate_run(root,run_id=None):
    root=root.resolve()
    if run_id:chosen=root/ROOT_DATA/run_id
    else:
        allruns=sorted((root/ROOT_DATA).glob('Stage09_*/Stage09_Manifest.json'))
        require(len(allruns)>0,'No Stage09 output found');chosen=allruns[-1].parent
    require(chosen.is_dir() and chosen.parent.resolve()==(root/ROOT_DATA).resolve(),'Invalid Stage09 output dir')
    m=read_json(chosen/'Stage09_Manifest.json');g=read_json(chosen/'Stage09_Scientific_Gate.json')
    st08=signed_stage08(root,m.get('stage08_signed_run'))
    st07=signed_stage07(root,st08)
    require(m.get('run_id')==chosen.name and g.get('run_id')==chosen.name,'Run ID mismatch')
    require(m.get('script_sha256')==sha(Path(__file__).resolve()),'Stage09 code changed; re-run')
    require(m.get('stage08_approval_sha256')==st08['approval_sha'] and m.get('stage07_approval_sha256')==st07['approval_sha'],'Upstream signed hash changed')
    require(m.get('stage08_manifest_sha256')==st08['manifest_sha'],'Stage08 signed manifest changed')
    require(m.get('2024_outcome_read') is False and m.get('2024_numeric_design_aggregates_published') is False,'Holdout isolation invalid')
    for filename,digest in m['outputs'].items():
        f=safe_path(root,filename)
        require(f.is_file() and sha(f)==digest,'Stage09 output changed: '+filename)
    hashes=source_hash_manifest(root)
    verify_frozen_source_lineage(root,st08,hashes)
    require(len(m.get('source_sha256',{}))==8,'Stage09 input source hashes incomplete')
    for filename,digest in m['source_sha256'].items():
        f=safe_path(root,filename)
        require(hashes.get(filename)==digest and f.is_file() and sha(f)==digest,'Stage01 source changed: '+filename)
    contracts=load_csv(chosen/'Eight_Period_Survey_Contract.csv')
    summaries=load_csv(chosen/'Seven_Period_Design_QC.csv')
    require(len(contracts)==8 and len(summaries)==7,'Incomplete Stage09 survey contracts')
    target_rows=load_csv(chosen/'Target_Population_Weight_Denominators.csv')
    require(len(target_rows)==24,'A/B/C denominator crosswalk must have eight periods x three populations')
    require(len({(r['country'],r['period'],r['population']) for r in target_rows})==24,
            'Repeated denominator population row')
    for tr in target_rows:
        if (tr['country'],tr['period'])==('KNHANES','2024'):
            require(not tr['unweighted_n'] and not tr['weighted_total_UNCALIBRATED'],
                    'KR2024 holdout population counts must remain restricted')
            continue
        related=next((x for x in summaries if (x['country'],x['period'])==(tr['country'],tr['period'])),None)
        require(related is not None,'Unknown period in population crosswalk')
        key={'A_CLINICAL_CANDIDATE':('clinical_candidate_n','weighted_base_clinical_total_UNCALIBRATED'),
             'B_HBA1C_LAB_VALID':('lab_measured_n','weighted_eval_lab_total_UNCALIBRATED'),
             'C_I10_COMMON_PAIRED':('common_I10_measured_n','weighted_eval_common_I10_total_UNCALIBRATED')}[tr['population']]
        require(int(tr['unweighted_n'])==int(related[key[0]]) and
                math.isclose(float(tr['weighted_total_UNCALIBRATED']),float(related[key[1]]),rel_tol=1e-11),
                'A/B/C denominator values do not reconcile')
    require(len({(r['country'],r['period']) for r in contracts})==8,'Duplicate Stage09 survey contract')
    require(int(sum(int(r['clinical_candidate_n']) for r in summaries))==37910 and int(sum(int(r['lab_measured_n']) for r in summaries))==34260 and int(sum(int(r['common_I10_measured_n']) for r in summaries))==30897,'Signed Stage07 numbers do not reconcile')
    official=assert_official_documentation(root,st08)
    for r in contracts:
        pair=(r['country'],r['period'])
        s=next((x for x in PERIODS if (x[0],x[1])==pair),None)
        require(s is not None and r['clinical_base_weight']==s[2] and r['hba1c_evaluation_weight']==s[3] and r['stratum_field']==s[4] and r['psu_field']==s[5] and r['official_document_sha256']==official[pair], 'Survey contract/source mismatch: '+str(pair))
    require(g.get('stage08_restrictions_preserved') is True and g.get('i9_sensitivity_only') is True,'Measurement limits/I9 downgraded or overridden')
    rrows=load_csv(chosen/'R_survey_reference_checks.csv')
    if g.get('r_reference_status')=='R_SURVEY_REFERENCE_PASS':
        require(len(rrows)==7 and all(x['status']=='R_SURVEY_REFERENCE_PASS' for x in rrows),'R reference cannot be accepted')
        byperiod={(x['country'],x['period']):x for x in summaries}
        for x in rrows:
            y=byperiod[x['country'],x['period']]
            require(abs(float(x['weighted_common_share'])-float(y['weighted_common_share_within_eval_positive_frame']))<1e-8,'R audit mismatch')
            require(int(float(x['full_design_df']))==int(y['positive_eval_design_df']),'R audit DF mismatch')
            for rk,mk in [('a_weighted_clinical_total','weighted_base_clinical_total_UNCALIBRATED'),
                           ('b_weighted_lab_total','weighted_eval_lab_total_UNCALIBRATED'),
                           ('c_weighted_common_total','weighted_eval_common_I10_total_UNCALIBRATED')]:
                require(math.isclose(float(x[rk]),float(y[mk]),rel_tol=1e-10,abs_tol=1e-6),
                        'R audit A/B/C denominator mismatch: '+rk)
    return chosen,m,g

def audit(root,run_id):
    chosen,m,g=validate_run(root,run_id)
    print('STAGE09_INDEPENDENT_REAUDIT_PASS',chosen.name)
    print('R survey reference:',g['r_reference_status'])
    print('Scientific status:',g['scientific_status'])
    return 0

def freeze(root,run_id,approver,accept_limits):
    require(approver and approver.strip() and len(approver.strip())>=2,'Actual responsible approver identity must be declared')
    require(accept_limits,'Explicit acceptance of Stage08 caveats and Stage09 design limitations is required')
    chosen,m,g=validate_run(root,run_id)
    require(g.get('r_reference_status')=='R_SURVEY_REFERENCE_PASS','Stage09 needs actual R survey package verification before scientific freeze')
    require(g.get('scientific_status')=='DESIGN_AUTOMATED_AND_R_REFERENCE_PASS_PENDING_EXPLICIT_FREEZE','Stage09 scientific gate is not ready')
    q=root/ROOT_QC/'Approvals'/chosen.name
    q.mkdir(parents=True,exist_ok=True)
    dest=q/'Stage09_Scientific_Freeze_APPROVED.json'
    require(not dest.exists(),'Stage09 signed approval exists; never overwrite')
    approval={'stage':'Stage09','run_id':chosen.name,
      'status':'SCIENTIFIC_SURVEY_DESIGN_FREEZE_WITH_LIMITS_PASS',
      'approved_utc':datetime.now(timezone.utc).isoformat(),'approver_declared':approver.strip(),
      'not_cryptographic_signature':True,
      'limits_accepted':[
       'Stage08 B/C equivalence limitations fully inherited',
       'Study is repeated cross-sectional, not prospective participant follow-up',
       'US 2017–March 2020 special WTMECPRP not ordinary 2-year',
       'US 2021–2023 WTPH2YR for blood HbA1c; WTMEC2YR for clinical prelab base',
       '2024 design-only access no outcome and no published holdout distribution',
       'Stage10 must finalize domain, positivity, paired population and full R survey statistical analyses',
       'Lonely PSU adjust is a predeclared variance handling choice and must be sensitivity examined',
       'No Stage09 output purports to provide national disease rates or model CI'],
      'stage09_manifest_sha256':sha(chosen/'Stage09_Manifest.json'),
      'stage09_gate_sha256':sha(chosen/'Stage09_Scientific_Gate.json'),
      'stage09_code_sha256':sha(Path(__file__).resolve()),
      'stage08_approval_sha256':m['stage08_approval_sha256'],
      'stage07_approval_sha256':m['stage07_approval_sha256'],
      'stage09_output_sha256':m['outputs'],
      'r_survey_reference_status':'R_SURVEY_REFERENCE_PASS'}
    dump_json(dest,approval)
    print('STAGE09_SCIENTIFIC_SURVEY_DESIGN_FREEZE_WITH_LIMITS_PASS')
    print('Signed run:',chosen.name)
    print('Approval record:',dest)
    return 0

def install(root):
    require((root/'02_Raw_Data_READ_ONLY').is_dir() and (root/'13_Code_and_Environment').is_dir(),'Project root not found')
    here=Path(__file__).resolve()
    target=root/'13_Code_and_Environment/11_Pipeline_Execution/stages'/NAME
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists() and sha(target)==sha(here):
        print('STAGE09_SINGLE_ENTRY_INSTALL_PASS (already identical)');return 0
    if target.exists():
        archive=root/'13_Code_and_Environment/11_Pipeline_Execution/_Stage09_Legacy_Archive'/datetime.now(timezone.utc).strftime('archive_%Y%m%dT%H%M%S_%fZ')
        archive.mkdir(parents=True,exist_ok=False)
        shutil.move(str(target),str(archive/NAME))
        print('ARCHIVED_PREVIOUS_STAGE09:',archive/NAME)
    shutil.copy2(here,target)
    print('STAGE09_SINGLE_ENTRY_INSTALL_PASS')
    print('Active script:',target)
    return 0

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',nargs='?',choices=['install','run','audit','freeze'],default='run')
    ap.add_argument('--project-root',default='.')
    ap.add_argument('--run-id',default=None)
    ap.add_argument('--stage08-run',default=None,help='Exact approved Stage08 run ID for Stage09 run; audit/freeze use the pinned ID in the Stage09 manifest')
    ap.add_argument('--approver',default='')
    ap.add_argument('--accept-with-limits',action='store_true')
    args=ap.parse_args()
    root=Path(args.project_root).expanduser().resolve()
    if args.action=='install':return install(root)
    require((root/'03_Joint_Data_Harmonization').is_dir() and (root/'14_Quality_Control_and_Audit').is_dir(),'Project directory invalid')
    if args.action=='run':return run(root,args.stage08_run)
    if args.action=='audit':return audit(root,args.run_id)
    return freeze(root,args.run_id,args.approver,args.accept_with_limits)

if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:
        print('STAGE09_FAILED | '+str(e),file=sys.stderr,flush=True)
        sys.exit(1)
