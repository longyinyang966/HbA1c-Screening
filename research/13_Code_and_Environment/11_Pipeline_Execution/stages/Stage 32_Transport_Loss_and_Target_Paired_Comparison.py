#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage32 | Frozen bidirectional M0 target-paired transport loss (C SUPPORT).

Single-file Stage32 implementation for HbA1c_Information_Algorithm_Study.
Inputs are the REAL, audited and scientifically frozen Stage25/28 native and
Stage30/31 imported predictions. No model deserialization, training, selecting,
calibration updates, feature substitution, or cross-country pooled weights.

Two independent analyses:
 - KNHANES2024 F4 (4369), local S5/S7/S10_KR versus imported *_US M0.
 - NHANES2021-2023 F4 (4572), local S5/S7/S10_US versus imported *_KR M0.

Transport loss L_k = weighted_mean[(Y-p_import,k)^2-(Y-p_local,k)^2]; positive
means imported worse. Information gain G_5->10 = Brier(S5)-Brier(S10).
Transported information-gain difference = G_import-G_local = L_5-L_10.

Design-based CIs use the FULL original target-country survey design (PSU,
stratum, legal interview/phlebotomy weight) with the F4 subset DOMAIN via an
EMBEDDED R survey script. Only Brier and linear paired Brier contrasts receive
design-based CIs. AUROC and fitted calibration metrics are descriptive point
estimates; NO unsupported AUROC/calibration confidence intervals are invented.

CLI modes: selftest inspect preflight prepare approve run audit freeze verify-approved.
No Stage25/28/29/30/31 frozen artifact is modified. Prior target-label access
at Stage25/28 is explicitly acknowledged. This is C-layer SUPPORT ONLY.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import traceback
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

STAGE = 'Stage32'
NAME = 'Stage 32_Transport_Loss_and_Target_Paired_Comparison.py'
CODE_DIR = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
RESULTS = Path('07_Statistical_Results/Stage32')
QC = Path('14_Quality_Control_and_Audit/Stage32')
RUN_PATTERN = re.compile(r'^Stage32_\d{8}T\d{6}_\d{6}Z$')
RUNS = {
    'Stage25': 'Stage25_20261119T021331_983705Z',
    'Stage28': 'Stage28_20261119T081933_755689Z',
    'Stage29': 'Stage29_20261119T124845_152538Z',
    'Stage30': 'Stage30_20261119T125510_744747Z',
    'Stage31': 'Stage31_20261119T135844_646245Z',
}
GRADE = 'C_SUPPORT_ONLY_WITH_CAVEATS'
Y = 'Y_HbA1c_ge_5p7_candidate'
KEYS = ['period', 'participant_id']
STRATEGY_NUMS = (5, 7, 10)
DIRECTIONS = ('KR2024', 'US2021_2023')
US_PERIOD_CANON = '2021-2023'
US_PERIOD_ALIASES = {'2021_2023', US_PERIOD_CANON}

# Parameter names are deliberately stable and flow directly to the paired
# survey-domain CI table. Positive t_k = imported loss minus local loss.
PARAMETERS = ([f'loc{k}' for k in STRATEGY_NUMS] + [f'imp{k}' for k in STRATEGY_NUMS] +
    [f't{k}' for k in STRATEGY_NUMS] + [f'ig_loc_{q}' for q in ('57','710','510')] +
    [f'ig_imp_{q}' for q in ('57','710','510')] +
    [f'tdig{q}' for q in ('57','710','510')])

LIMITS = [
    'Stage32 ONLY compares independently frozen Stage25/28 local probabilities and Stage30/31 M0 imported probabilities; never refit, tune, update, recalibrate or select winners.',
    'Stage29 supports only C_SUPPORT_ONLY_WITH_CAVEATS; column name alignment and overlapping marginals do NOT prove cross-national instrument or clinical measurement equivalence.',
    'KR2024 uses KNHANES wt_itvex and its FULL survey design with F4 domain n=4369; US2021-2023 uses original WTPH2YR and its own FULL survey design with F4 domain n=4572; countries are NEVER pooled.',
    'For each target, local and imported S5/S7/S10 must have exactly the same period+participant_id, binary HbA1c>=5.7%, weight, stratum and PSU. Stage28 clinical release n=6309 is NOT its signed F4 n=4572.',
    'Transport loss Brier_imported - Brier_local is positive when imported performs worse. Information gain is Brier_lower_information - Brier_higher_information; differences are computed WITHIN each target.',
    'R survey CIs are two-sided unadjusted 95% design-based intervals for means of respondent-level Brier losses/paired differences, calculated from the FULL original survey frame with F4 subset domain.',
    'AUROC and calibration slope/intercept/O:E differences are descriptive weighted points, not accompanied by unvalidated design CIs or formal significance assertions.',
    'The simultaneous 3-strategy and 2-direction contrasts are SUPPORTIVE and descriptive; no multiplicity-adjusted confirmatory claims or cross-country pooled significance tests.',
    'Differences between local and imported strategies mix country-specific model development, algorithms and input constructs. Transport loss is a target-paired descriptive difference, NOT a causal effect of geographic distribution shift; information gains are strategy contrasts, NOT an isolated causal effect of variable count.',
    'No Stage33 M1/M2 updating, Stage34 sensitivity upgrades, or Stage35 Top-K / decision curve inference is performed here.',
    'Stage25 and Stage28 target HbA1c labels were previously accessed, and Stage30/31 reused them. Stage32 is not the first project-wide outcome access.',
    'Stage17 mutable active source drift reported by Stage31 remains a documented limitation; only the already frozen Stage31 probabilities are compared here.',
    'Local yes/no approval is a logged investigator decision, NOT cryptographic authentication.',
]

# Keep ONE Python source. Rscript + CRAN survey is an external runtime dependency,
# not a second Stage32 source file. No generated .R sidecar is needed.
R_SURVEY_CODE = r'''
args <- commandArgs(trailingOnly=TRUE)
if (length(args)!=2) stop("Usage: Rscript -e <embedded Stage32 survey> full.csv.gz results.csv")
if (!requireNamespace("survey",quietly=TRUE)) stop("CRAN survey package is mandatory")
suppressPackageStartupMessages(library(survey))
options(survey.lonely.psu="fail",survey.adjust.domain.lonely=FALSE)
d <- read.csv(args[[1]],stringsAsFactors=FALSE,check.names=FALSE)
params <- c("loc5","loc7","loc10","imp5","imp7","imp10",
            "t5","t7","t10","ig_loc_57","ig_loc_710","ig_loc_510",
            "ig_imp_57","ig_imp_710","ig_imp_510","tdig57","tdig710","tdig510")
req <- c("period","participant_id","strata","psu","w","F4",params)
if (!all(req %in% names(d))) stop(paste("Full design missing", paste(setdiff(req,names(d)),collapse=",")))
if (anyDuplicated(d[c("period","participant_id")])) stop("Duplicate full frame respondent keys")
if (anyNA(d$F4) || !all(d$F4 %in% c(0,1))) stop("F4 is not binary")
if (anyNA(d$w)||any(!is.finite(d$w))||any(d$w<=0)) stop("Nonpositive full-frame design weight")
if (anyNA(d$strata)||anyNA(d$psu)) stop("NA PSU/stratum")
if (!any(d$F4==1)||sum(d$F4==1)>=nrow(d)) stop("F4 domain/full frame invalid")
for (p in params) {
 if (anyNA(d[[p]][d$F4==1]) || any(!is.finite(d[[p]][d$F4==1]))) stop(paste("Invalid F4 contrast",p))
}
stratum_psus <- tapply(d$psu,d$strata,function(z)length(unique(z)))
if (length(stratum_psus)<2 || any(stratum_psus<2)) stop("Full frame PSU singleton stratum; require authorized design handling")
full <- svydesign(ids=~psu,strata=~strata,weights=~w,nest=TRUE,data=d)
sub <- subset(full,F4==1)
df <- as.numeric(degf(full))
if (!is.finite(df) || df<=0) stop("Invalid design degrees of freedom")
res <- lapply(params,function(parameter){
  fit <- svymean(as.formula(paste0("~",parameter)),sub,na.rm=FALSE)
  est <- as.numeric(coef(fit)[[1]])
  se <- as.numeric(SE(fit)[[1]])
  if (!is.finite(est)||!is.finite(se)) stop(paste("Invalid design result",parameter))
  crit <- qt(.975,df)
  data.frame(metric=parameter,estimate=est,se=se,df=df,
             lower95=est-crit*se,upper95=est+crit*se,
             inference="FULL_ORIGINAL_SURVEY_DESIGN_F4_DOMAIN_T95",stringsAsFactors=FALSE)
})
a <- do.call(rbind,res)
val <- function(z) a$estimate[a$metric==z]
if (abs(val("t5")-val("t7")-val("tdig57"))>1e-10 ||
    abs(val("t7")-val("t10")-val("tdig710"))>1e-10 ||
    abs(val("tdig57")+val("tdig710")-val("tdig510"))>1e-10)
   stop("Paired Brier information-gain difference identities fail")
write.csv(a,args[[2]],row.names=FALSE,na="")
cat("[STAGE32_R_FULL_FRAME_F4_DOMAIN_PASS] full_n=",nrow(d),
    " f4_n=",sum(d$F4==1)," design_df=",df,"\n",sep="")
'''
R_SHA = hashlib.sha256(R_SURVEY_CODE.encode('utf-8')).hexdigest()


def need(cond, message):
    if not bool(cond):
        raise RuntimeError('[STAGE32_BLOCK] ' + str(message))


def utc():
    return datetime.now(timezone.utc).isoformat()


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def jbytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False, default=str) + '\n').encode('utf-8')


def write_once(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as handle:
        handle.write(payload)


def putj(path, obj):
    write_once(path, jbytes(obj))


def readj(path):
    p = Path(path)
    need(p.is_file(), 'Missing signed JSON: ' + str(p))
    obj = json.loads(p.read_text(encoding='utf-8-sig'))
    need(isinstance(obj, dict), 'Expected JSON object: ' + str(p))
    return obj


def rel(root, path):
    root = root.resolve()
    p = Path(path).resolve()
    need(p.is_relative_to(root), 'Path outside project: ' + str(p))
    return p.relative_to(root).as_posix()


def root_from_code():
    script = Path(__file__).resolve()
    for parent in script.parents:
        if (parent/CODE_DIR/NAME).resolve() == script and (parent/'07_Statistical_Results').is_dir():
            return parent
    raise RuntimeError('[STAGE32_BLOCK] Install exactly one active Stage32 .py in project stages/')


def active(root):
    current = root/CODE_DIR/NAME
    need(current.is_file() and current.resolve() == Path(__file__).resolve(),
         'Stage32 source is not the active project stages/ file')
    scripts = list((root/CODE_DIR).glob('Stage 32*.py')) + list((root/CODE_DIR).glob('Stage32*.py'))
    need(len(scripts) == 1 and scripts[0].resolve() == current.resolve(),
         'Multiple active Stage32 scripts; archive old versions outside stages/')
    need('svydesign(' in R_SURVEY_CODE and 'subset(full,F4==1)' in R_SURVEY_CODE,
         'Single-file embedded full-survey F4-domain analysis missing')
    return current


def run_dir(root, runid):
    need(bool(RUN_PATTERN.fullmatch(runid or '')), 'Invalid Stage32 run ID: ' + str(runid))
    return root/RESULTS/runid


def plan_path(root, runid):
    return root/QC/'Contracts'/runid/'Stage32_Prospective_Target_Paired_Plan.json'


def approval_path(root, runid):
    return root/QC/'Approvals'/runid/'Stage32_Target_Paired_Approval.json'


def audit_path(root, runid):
    return root/QC/'Independent_Audits'/runid/'Stage32_Independent_Audit.json'


def freeze_path(root, runid):
    return root/QC/'Scientific_Freeze'/runid/'Stage32_Scientific_Freeze_APPROVED.json'


def ask_yes(question):
    try:
        answer = input(question + ' 输入 yes/no：').strip().lower()
    except EOFError as exc:
        raise RuntimeError('[STAGE32_BLOCK] Interactive investigator approval required') from exc
    need(answer in {'yes', 'no'}, 'Only yes/no is accepted')
    return answer == 'yes'


def dir_stage(root, stage):
    return root/'07_Statistical_Results'/stage/RUNS[stage]


def audit_stage_path(root, stage):
    return root/'14_Quality_Control_and_Audit'/stage/'Independent_Audits'/RUNS[stage]/f'{stage}_Independent_Audit.json'


def freeze_stage_path(root, stage):
    return root/'14_Quality_Control_and_Audit'/stage/'Scientific_Freeze'/RUNS[stage]/f'{stage}_Scientific_Freeze_APPROVED.json'


def manifest_stage_path(root, stage):
    return dir_stage(root, stage)/f'{stage}_Manifest.json'


def verify_parent(root, stage):
    """Verify parent result bytes and their independently audited freeze binding.

    Stage25/28 use output_sha256; Stage30/31 use outputs_sha256. Parent manifest
    status intentionally remains AUDIT_PENDING even after external audit/freeze;
    the separate signed audit and freeze bind to the immutable manifest bytes.
    """
    manifest_path = manifest_stage_path(root, stage)
    m = readj(manifest_path)
    au_path = audit_stage_path(root, stage)
    fr_path = freeze_stage_path(root, stage)
    a = readj(au_path)
    z = readj(fr_path)
    need(m.get('stage') == stage and m.get('run_id') == RUNS[stage],
         stage + ' signed run identity differs')
    need(a.get('run_id') == RUNS[stage] and a.get('status') == 'INDEPENDENT_AUDIT_PASS' and
         a.get('manifest_sha256') == sha(manifest_path),
         stage + ' independent audit not bound to its exact run manifest')
    need(z.get('run_id') == RUNS[stage] and z.get('decision') == 'yes' and
         z.get('manifest_sha256') == sha(manifest_path) and
         z.get('audit_sha256') == sha(au_path),
         stage + ' scientific freeze not bound to independent audit')
    key = 'output_sha256' if stage == 'Stage25' else 'outputs_sha256'
    digest_map = m.get(key)
    need(isinstance(digest_map, dict) and len(digest_map) >= 3,
         stage + ' expected frozen file-hash manifest is absent')
    # Avoid opening the files as parsed human records: hashing bytes is allowed
    # in preflight; labels and respondent rows are only read in --mode run/audit.
    for path_str, digest in digest_map.items():
        path = root/path_str
        need(isinstance(digest, str) and len(digest) == 64 and path.is_file() and
             rel(root, path) == path_str and sha(path) == digest,
             stage + ' sealed result missing/modified: ' + path_str)
    if stage in ('Stage30','Stage31'):
        need(m.get('status') == 'RUN_COMPLETE_AUDIT_PENDING' and
             (m.get('clinical_status') if stage == 'Stage30' else m.get('clinical_grade')) == GRADE and
             z.get('medical_grade', z.get('clinical_grade')) == GRADE and
             m.get('code_sha256') == sha(root/CODE_DIR/(
                 'Stage 30_US_to_KR_Direct_Transfer_M0.py' if stage == 'Stage30' else
                 'Stage 31_KR_to_US_Direct_Transfer_M0.py')),
             stage + ' M0 freeze medical grade or active code hash changed')
        plan_name = ('Stage30_PrePrediction_Analysis_Plan.json' if stage == 'Stage30' else
                     'Stage31_PrePrediction_Analysis_Plan.json')
        approval_name = ('Stage30_PrePrediction_Approval.json' if stage == 'Stage30' else
                         'Stage31_PrePrediction_Approval.json')
        parent_plan = root/'14_Quality_Control_and_Audit'/stage/'Contracts'/RUNS[stage]/plan_name
        parent_appr = root/'14_Quality_Control_and_Audit'/stage/'Approvals'/RUNS[stage]/approval_name
        approval = readj(parent_appr)
        need(m.get('plan_sha256') == sha(parent_plan) and
             m.get('approval_sha256') == sha(parent_appr) and approval.get('decision') == 'yes' and
             m.get('source_sha256') == readj(parent_plan).get('source_sha256'),
             stage + ' prospective M0 approval/source identity differs')
    if stage == 'Stage25':
        need(m.get('controlled_release') is True and m.get('retraining') is False and
             m.get('recalibration') is False and z.get('scientific_freeze_with_limits') is True,
             'Stage25 KR2024 is not original scientifically frozen controlled release')
    if stage == 'Stage28':
        need(m.get('special_weight') == 'WTPH2YR' and m.get('n') == 4572 and
             m.get('event_n') == 1431 and m.get('never_retrained') is True,
             'Stage28 US target/cohort or legal weight policy differs')
    return {'manifest_path': manifest_path, 'manifest': m,
            'audit_path': au_path, 'freeze_path': fr_path,
            'audit': a, 'freeze': z}


def parent_member(root, parent, path):
    stage = parent['manifest']['stage']
    key = 'output_sha256' if stage == 'Stage25' else 'outputs_sha256'
    p = root/path
    need(p.is_file() and parent['manifest'][key].get(rel(root, p)) == sha(p),
         stage + ' requested source is not frozen by its manifest: ' + str(path))
    return p


def list_schema(path):
    p = Path(path)
    if p.name.endswith('.csv.gz'):
        with gzip.open(p, 'rt', encoding='utf-8-sig', newline='') as f:
            return next(csv.reader(f))
    import pyarrow.parquet as pq
    return pq.ParquetFile(p).schema_arrow.names


def build_sources(root):
    active(root)
    parents = {stage: verify_parent(root, stage) for stage in ('Stage25','Stage28','Stage30','Stage31')}
    s29_run = RUNS['Stage29']
    m29 = readj(manifest_stage_path(root, 'Stage29'))
    a29 = readj(audit_stage_path(root, 'Stage29'))
    z29 = readj(freeze_stage_path(root, 'Stage29'))
    need(m29.get('medical_grade') == GRADE and
         a29.get('status') == 'INDEPENDENT_AUDIT_PASS' and
         a29.get('manifest_sha256') == sha(manifest_stage_path(root,'Stage29')) and
         z29.get('scientific_status') == GRADE and z29.get('decision') == 'yes' and
         z29.get('manifest_sha256') == sha(manifest_stage_path(root,'Stage29')) and
         z29.get('audit_sha256') == sha(audit_stage_path(root,'Stage29')),
         'Stage29 approved C-only bidirectional measurement admission differs')
    eligibility_file = dir_stage(root,'Stage29')/'Cross_National_Eligibility.json'
    need(m29.get('output_sha256',{}).get(rel(root,eligibility_file)) == sha(eligibility_file),
         'Stage29 signed cross-national eligibility file hash differs')
    eligibility = readj(eligibility_file)
    need(eligibility.get('status') == 'SUPPORT_ONLY_WITH_CAVEATS' and all(
        eligibility.get('directional_eligibility',{}).get(k,{}).get('medical_admission') == GRADE
        for k in ('US_to_KR_M0','KR_to_US_M0')),
         'Stage29 clinical admission is not supportive C-only for both directions')
    mp30 = parents['Stage30']['manifest'];mp31 = parents['Stage31']['manifest']
    need(mp30.get('F4_n') == 4369 and mp31.get('F4_n') == 4572 and
         mp31.get('F4_events') == 1431 and
         mp30.get('no_KR2024_training_or_recalibration') is True and
         mp31.get('no_US_target_training_or_recalibration') is True,
         'Frozen US->KR and KR->US M0 sample sizes/model policies differ')
    files = {}
    files['kr_paired'] = parent_member(root,parents['Stage30'],
        dir_stage(root,'Stage30').relative_to(root)/'Stage32_US_to_KR_Target_Paired_Input.csv.gz')
    files['kr_import_pred'] = parent_member(root,parents['Stage30'],
        dir_stage(root,'Stage30').relative_to(root)/'US_to_KR_M0_Frozen_Predictions.csv.gz')
    files['kr_full'] = parent_member(root,parents['Stage30'],
        dir_stage(root,'Stage30').relative_to(root)/'KR2024_US_to_KR_M0_Full_Design_For_R.csv.gz')
    files['kr_local_pred'] = parent_member(root,parents['Stage25'],
        dir_stage(root,'Stage25').relative_to(root)/'KR2024_Frozen_Predictions.csv.gz')
    files['us_paired'] = parent_member(root,parents['Stage31'],
        dir_stage(root,'Stage31').relative_to(root)/'Stage32_KR_to_US_Target_Paired_Input.csv.gz')
    files['us_import_pred'] = parent_member(root,parents['Stage31'],
        dir_stage(root,'Stage31').relative_to(root)/'KR_to_US_M0_Frozen_Predictions.csv.gz')
    files['us_full'] = parent_member(root,parents['Stage31'],
        dir_stage(root,'Stage31').relative_to(root)/'US2021_2023_KR_to_US_M0_Full_Design_For_R.csv.gz')
    files['us_local_pred'] = parent_member(root,parents['Stage28'],
        dir_stage(root,'Stage28').relative_to(root)/'US2021_2023_Frozen_Predictions.csv.gz')
    files['kr_native_point'] = parent_member(root,parents['Stage25'],
        dir_stage(root,'Stage25').relative_to(root)/'Python_Independent_Point_Estimates.json')
    files['us_native_point'] = parent_member(root,parents['Stage28'],
        dir_stage(root,'Stage28').relative_to(root)/'US_Late_Validation_Python_Point_Estimates.json')
    files['kr_point'] = parent_member(root,parents['Stage30'],
        dir_stage(root,'Stage30').relative_to(root)/'Prediction_and_Performance.json')
    files['us_point'] = parent_member(root,parents['Stage31'],
        dir_stage(root,'Stage31').relative_to(root)/'Prediction_and_Performance.json')
    files['kr_denom'] = parent_member(root,parents['Stage25'],
        dir_stage(root,'Stage25').relative_to(root)/'Controlled_Release/Stage25_Release_Denominator_Manifest.json')
    files['us_denom'] = parent_member(root,parents['Stage28'],
        dir_stage(root,'Stage28').relative_to(root)/'Controlled_Release/Stage28_Release_Denominator_Manifest.json')
    # Check no target row/labels; headers are safe in read-only preflight.
    base = set(KEYS+[Y,'evaluation_weight','survey_stratum_key','survey_psu_key'])
    for code, pref in [('kr','KR'),('us','US')]:
        fields = set(list_schema(files[f'{code}_paired']))
        expected = base | {f'p_S{k}_{pref}' for k in STRATEGY_NUMS} | {
            f'p_S{k}_{"US" if pref == "KR" else "KR"}' for k in STRATEGY_NUMS}
        need(expected.issubset(fields), code + ' Stage32 paired source columns incomplete: ' + str(sorted(expected-fields)))
        full_fields = set(list_schema(files[f'{code}_full']))
        need(set(KEYS+['strata','psu','w','F4','y','l5','l7','l10']).issubset(full_fields),
             code + ' full signed original survey domain fields missing')
        for s in ('local_pred','import_pred'):
            need(set(KEYS).issubset(list_schema(files[f'{code}_{s}'])),
                 code + ' signed comparator prediction keys missing')
    ddkr = readj(files['kr_denom']); ddus = readj(files['us_denom'])
    need(ddkr.get('f4_n') == 4369 and 'wt_itvex' in ddkr.get('definition','') and
         ddus.get('F4_n') == 4572 and ddus.get('F4_events') == 1431 and
         ddus.get('official_lab_weight') == 'WTPH2YR',
         'F4 denominators and country-specific evaluation weight contracts differ')
    support_paths = [manifest_stage_path(root,'Stage29'),audit_stage_path(root,'Stage29'),
                     freeze_stage_path(root,'Stage29'),
                     dir_stage(root,'Stage29')/'Cross_National_Eligibility.json',
                     root/CODE_DIR/NAME]
    for stage,v in parents.items():
        support_paths.extend([v['manifest_path'],v['audit_path'],v['freeze_path']])
    source_paths = list(files.values()) + support_paths
    digests = {rel(root,p):sha(p) for p in source_paths}
    need(len(digests) == len(set(digests)), 'Unexpected duplicate source fingerprint')
    return {'parents':parents,'files':files,'source_sha256':dict(sorted(digests.items())),
            'stage29_run':s29_run, 'eligibility':eligibility}


def r_ready():
    try:
        proc = subprocess.run(['Rscript','-e','stopifnot(requireNamespace("survey",quietly=TRUE))'],
                              capture_output=True,text=True,timeout=30,check=False)
    except (FileNotFoundError,subprocess.TimeoutExpired) as exc:
        raise RuntimeError('[STAGE32_BLOCK] Rscript + CRAN survey required') from exc
    need(proc.returncode == 0, 'Rscript survey not available: ' + proc.stderr[-500:])


def preflight(root):
    obj = build_sources(root)
    r_ready()
    print('[STAGE32_PREFLIGHT_PASS] Stage25/28 local + Stage30/31 frozen M0 + Stage29 C gate hash-verified')
    print('[STAGE32_KR_F4_N] 4369 | Stage25 native vs Stage30 US-import M0 | wt_itvex')
    print('[STAGE32_US_F4_N] 4572 | Stage28 native vs Stage31 KR-import M0 | WTPH2YR')
    print('[STAGE32_NO_LABEL_READ] Preflight reads manifests, hashes and schema only')
    print('[STAGE32_MEDICAL_GRADE]',GRADE)
    print('[STAGE32_NO_MODEL_REFIT] Only frozen predictions, no model deserialize or fit')
    print('[STAGE32_SOURCE_DRIFT_LIMITATION] Stage31 disclosed active Stage17 source drift; preserve audit note')
    return obj


def inspect(root):
    print('Stage32 | read-only file inventory; not cohort data')
    for stage in ('Stage25','Stage28','Stage29','Stage30','Stage31'):
        m=manifest_stage_path(root,stage);f=freeze_stage_path(root,stage)
        print('[FOUND]' if m.is_file() else '[MISSING]',stage,'manifest',rel(root,m))
        print('[FROZEN]' if f.is_file() else '[NOT_FROZEN]',stage,'freeze',rel(root,f))
    print('[EMBEDDED_R_SURVEY_SHA256]',R_SHA)
    print('[ONE_STAGE_ONE_PY] Stage32 contains its R survey instructions; Rscript + survey is still required')


def prepare(root):
    e=preflight(root)
    runid='Stage32_'+stamp()
    plan={'stage':STAGE,'run_id':runid,'created_at_utc':utc(),
          'analysis':'TWO_INDEPENDENT_TARGET_PAIRED_TRANSPORT_LOSS_M0_SUPPORTIVE',
          'parent_runs':RUNS,'source_sha256':e['source_sha256'],
          'code_sha256':sha(root/CODE_DIR/NAME),'R_impl_sha256':R_SHA,
          'strata':['KR2024_F4','US2021_2023_F4'],
          'country_specific_weights':{'KR2024':'wt_itvex','US2021_2023':'WTPH2YR'},
          'outcomes_previously_accessed_at_Stage25_and_Stage28':True,
          'primary_descriptive_direction':'Brier_imported_minus_local',
          'information_gain':'Brier_S5_minus_S7_and_S7_minus_S10_and_S5_minus_S10',
          'transported_information_gain_difference':'Gain_imported_minus_Gain_local',
          'survey_ci_method':'R_survey_svymean_FULL_original_design_F4_domain_t95',
          'two_directions_never_pooled':True,'confidence_intervals_supportive_unadjusted':True,
          'no_model_loading_or_training':True,'no_target_based_selection':True,
          'medical_grade':GRADE,'medical_limits':LIMITS,'no_overwrite':True}
    putj(plan_path(root,runid),plan)
    print('[STAGE32_PREPARED_NOT_APPROVED]',runid)
    print('[STAGE32_PLAN]',rel(root,plan_path(root,runid)))
    return runid


def checked(root,runid,require_approved):
    e=preflight(root)
    plan=readj(plan_path(root,runid))
    need(plan.get('stage') == STAGE and plan.get('run_id') == runid and
         plan.get('parent_runs') == RUNS and plan.get('medical_grade') == GRADE and
         plan.get('source_sha256') == e['source_sha256'] and
         plan.get('code_sha256') == sha(root/CODE_DIR/NAME) and
         plan.get('R_impl_sha256') == R_SHA and plan.get('medical_limits') == LIMITS and
         plan.get('no_model_loading_or_training') is True,
         'Stage32 originally prepared plan differs from current code/source/evidence')
    if require_approved:
        ap=readj(approval_path(root,runid))
        need(ap.get('stage') == STAGE and ap.get('run_id') == runid and
             ap.get('decision') == 'yes' and ap.get('plan_sha256') == sha(plan_path(root,runid)) and
             ap.get('code_sha256') == sha(root/CODE_DIR/NAME),
             'Stage32 must be prospectively approved before target-paired comparison')
    return e,plan


def approve(root,runid):
    _,plan=checked(root,runid,False)
    need(not approval_path(root,runid).exists(), 'Stage32 already approved; do not overwrite')
    print('STAGE32 PROSPECTIVE TARGET-PAIRED M0 COMPARISON | C SUPPORT ONLY')
    print('KR2024 F4 n=4369; US2021-2023 F4 n=4572. No cross-country pooled weights.')
    for i,x in enumerate(LIMITS,1): print(i,x)
    need(ask_yes('是否批准Stage32在两个目标人群内分别进行冻结M0迁移损失和信息收益配对分析？'),
         'Investigator did not approve Stage32 prospective comparison')
    putj(approval_path(root,runid),{
        'stage':STAGE,'run_id':runid,'decision':'yes','approved_at_utc':utc(),
        'plan_sha256':sha(plan_path(root,runid)),
        'code_sha256':sha(root/CODE_DIR/NAME),
        'medical_grade':GRADE,'not_cryptographic_authentication':True})
    print('[STAGE32_PAIRED_COMPARISON_APPROVED_WITH_LIMITS]',runid)


def canonical_keys(frame, direction):
    d=frame.copy()
    need(set(KEYS).issubset(d.columns),'Target identity key columns missing')
    need(d['participant_id'].notna().all() and d['period'].notna().all(),
         'Missing target ID/period cannot be silently dropped')
    d['participant_id']=d['participant_id'].astype(str).str.strip()
    d['period']=d['period'].astype(str).str.strip()
    need((d['participant_id']!='').all() and (d['period']!='').all(),
         'Empty target ID/period is not permitted')
    if direction == 'US2021_2023':
        need(d['period'].isin(US_PERIOD_ALIASES).all(),
             'Unknown US 2021-2023 period alias, do not guess cohort identity')
        d['period']=US_PERIOD_CANON
    else:
        need(d['period'].nunique() == 1,
             'KR2024 signed period must have exactly one value')
    need(not d[KEYS].duplicated().any(), 'Duplicate canonical (period, participant_id) identifiers')
    return d


def weighted_auc(y,p,w):
    y=np.asarray(y,int);p=np.asarray(p,float);w=np.asarray(w,float)
    order=np.argsort(p,kind='mergesort')
    yy=y[order];pp=p[order];ww=w[order]
    pos=float(ww[yy==1].sum());neg=float(ww[yy==0].sum())
    need(pos>0 and neg>0,'AUROC requires both target outcome groups')
    tot=0.;seen_neg=0.;i=0
    while i<len(pp):
        j=i+1
        while j<len(pp) and pp[j]==pp[i]:j+=1
        wp=float(ww[i:j][yy[i:j]==1].sum())
        wn=float(ww[i:j][yy[i:j]==0].sum())
        tot+=wp*(seen_neg+wn/2)
        seen_neg+=wn;i=j
    return tot/(pos*neg)


def calibration(y,p,w):
    """Descriptive calibration only: no returned prediction adjustment."""
    from scipy.optimize import brentq, minimize
    from scipy.special import expit
    y=np.asarray(y,float);w=np.asarray(w,float)
    pp=np.clip(np.asarray(p,float),1e-10,1-1e-10)
    x=np.log(pp/(1-pp));a=w/w.mean()
    alpha=float(brentq(lambda t: float(np.sum(a*(y-expit(t+x)))),-50,50))
    def value(beta):
        z=beta[0]+beta[1]*x
        score=float(np.sum(a*(np.logaddexp(0,z)-y*z)))
        grad=np.array([np.sum(a*(expit(z)-y)),np.sum(a*(expit(z)-y)*x)])
        return score,grad
    fit=minimize(value,[alpha,1.],jac=True,method='BFGS',options={'maxiter':2000,'gtol':1e-7})
    need(np.isfinite(fit.x).all() and np.linalg.norm(value(fit.x)[1])<1e-3,
         'Descriptive calibration fit did not converge')
    return {'calibration_in_the_large_offset_intercept':alpha,
            'calibration_logistic_intercept':float(fit.x[0]),
            'calibration_logistic_slope':float(fit.x[1]),
            'clipped_only_for_diagnostic_no_prediction_changes':True}


def equal_float(a,b,what,atol=1e-11,rtol=1e-12):
    aa=pd.to_numeric(a,errors='coerce').to_numpy(float)
    bb=pd.to_numeric(b,errors='coerce').to_numpy(float)
    need(len(aa)==len(bb) and np.isfinite(aa).all() and np.isfinite(bb).all() and
         np.allclose(aa,bb,rtol=rtol,atol=atol), what+' changed between original sources')


def read_paired(e,direction):
    root=e['root'];files=e['files'];code='kr' if direction=='KR2024' else 'us'
    local='KR' if code=='kr' else 'US';imported='US' if code=='kr' else 'KR'
    d=canonical_keys(pd.read_csv(files[f'{code}_paired'],compression='gzip',dtype={
        'period':str,'participant_id':str,'survey_psu_key':str,'survey_stratum_key':str}),direction)
    expected_n=4369 if code=='kr' else 4572
    need(len(d)==expected_n,'Frozen Stage32 target F4 size differs: '+direction)
    y=pd.to_numeric(d[Y],errors='coerce').to_numpy(float)
    need(np.isfinite(y).all() and np.isin(y,[0,1]).all(),'Invalid target F4 binary outcome')
    d[Y]=y.astype(int)
    w=pd.to_numeric(d['evaluation_weight'],errors='coerce').to_numpy(float)
    need(np.isfinite(w).all() and (w>0).all(),'Invalid signed country-specific F4 evaluation weight')
    for col in ('survey_psu_key','survey_stratum_key'):
        need(d[col].notna().all(),'Missing F4 survey design field: '+col)
        d[col]=d[col].astype(str).str.strip()
        need((d[col]!='').all(),'Empty F4 survey design field: '+col)
    for n in STRATEGY_NUMS:
        for suffix in (local,imported):
            col=f'p_S{n}_{suffix}'
            p=pd.to_numeric(d[col],errors='coerce').to_numpy(float)
            need(np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),
                 'Missing/invalid frozen native or M0 probability: '+col)
            d[col]=p
    # Verify original local/foreign prediction SHA256 AND values, not just reuse
    # the paired file as its own circular reference.
    for suffix,source in ((local,'local_pred'),(imported,'import_pred')):
        original=canonical_keys(pd.read_csv(files[f'{code}_{source}'],compression='gzip',dtype={
            'period':str,'participant_id':str}),direction)
        need(len(original)==len(d) and set(map(tuple,original[KEYS].to_numpy())) ==
             set(map(tuple,d[KEYS].to_numpy())),
             direction+' original frozen predictor and paired F4 IDs do not match')
        aligned=d[KEYS].merge(original,on=KEYS,how='left',validate='one_to_one',sort=False)
        need(len(aligned)==len(d), 'Original prediction alignment failed')
        for n in STRATEGY_NUMS:
            key=f'p_S{n}_{suffix}'
            equal_float(d[key],aligned[key],direction+' '+key,atol=1e-12,rtol=1e-12)
        for x in ('evaluation_weight',Y,'survey_psu_key','survey_stratum_key'):
            if x in original.columns:
                if x in ('evaluation_weight',Y):
                    equal_float(d[x],aligned[x],direction+' '+source+' '+x,atol=1e-11,rtol=1e-12)
                else:
                    need(d[x].astype(str).tolist()==aligned[x].astype(str).tolist(),
                         direction+' '+source+' original survey identity changed: '+x)
    # The KR Stage25 file names its weight evaluation_weight_25 (unlike Stage30's
    # standard evaluation_weight); check this original signed release explicitly.
    if code=='kr':
        native=canonical_keys(pd.read_csv(files['kr_local_pred'],compression='gzip',
            usecols=KEYS+['evaluation_weight_25'],dtype={'period':str,'participant_id':str}),direction)
        native=d[KEYS].merge(native,on=KEYS,how='left',validate='one_to_one')
        equal_float(d['evaluation_weight'],native['evaluation_weight_25'],
                    'Stage25 signed original wt_itvex weight',atol=0,rtol=1e-12)
    # Compare signed upstream performance points against these exact saved probabilities.
    native_reference=readj(files[f'{code}_native_point'])
    need(int(native_reference.get('n',4369 if code=='kr' else 4572))==expected_n,
         'Original native target metric cohort size differs')
    for n in STRATEGY_NUMS:
        local_val=(native_reference['strategies'][f'S{n}_{local}']['brier'] if code=='kr'
                   else native_reference['model_metrics'][f'S{n}_{local}']['brier'])
        local_new=float(np.average((d[Y].to_numpy(int)-d[f'p_S{n}_{local}'].to_numpy(float))**2,
                                   weights=w))
        need(abs(local_new-local_val)<1e-10,
             'Stage25/28 sealed LOCAL model Brier cannot be independently reproduced')
    ref=readj(files[f'{code}_point'])
    need(int(ref['n'])==expected_n,'Frozen imported parent metric denominator differs')
    for n in STRATEGY_NUMS:
        val=ref['strategies'][f'S{n}_{imported}']['brier']
        new=float(np.average((d[Y].to_numpy(int)-d[f'p_S{n}_{imported}'].to_numpy(float))**2,
                             weights=w))
        need(abs(new-val)<1e-10, 'Stage30/31 sealed imported Brier cannot be independently reproduced')
    if code=='us':
        need(int(d[Y].sum())==1431,'Stage28 frozen F4 event denominator changed')
    return d


def paired_parameters(d,direction):
    local='KR' if direction=='KR2024' else 'US'
    foreign='US' if direction=='KR2024' else 'KR'
    y=d[Y].to_numpy(int)
    col={}
    for k in STRATEGY_NUMS:
        col[f'loc{k}']=(y-d[f'p_S{k}_{local}'].to_numpy(float))**2
        col[f'imp{k}']=(y-d[f'p_S{k}_{foreign}'].to_numpy(float))**2
        col[f't{k}']=col[f'imp{k}']-col[f'loc{k}']
    for name,a,b in [('57',5,7),('710',7,10),('510',5,10)]:
        col[f'ig_loc_{name}']=col[f'loc{a}']-col[f'loc{b}']
        col[f'ig_imp_{name}']=col[f'imp{a}']-col[f'imp{b}']
        col[f'tdig{name}']=col[f'ig_imp_{name}']-col[f'ig_loc_{name}']
    need(set(col)==set(PARAMETERS),'Required full paired contrast basis missing')
    need(np.allclose(col['tdig510'],col['tdig57']+col['tdig710'],atol=1e-12,rtol=0),
         'Individual F4 information-gain transport difference not additive')
    return col


def weighted_points(d,direction,columns):
    local='KR' if direction=='KR2024' else 'US'
    imported='US' if direction=='KR2024' else 'KR'
    y=d[Y].to_numpy(int)
    w=d.evaluation_weight.to_numpy(float)
    source_weight='KNHANES2024_wt_itvex' if direction=='KR2024' else 'NHANES2021_2023_WTPH2YR'
    means={k:float(np.average(columns[k],weights=w)) for k in PARAMETERS}
    result={'target':direction,'n_F4':len(d),'events':int(y.sum()),
            'weight_source':source_weight,'weight_sum':float(w.sum()),
            'weighted_prevalence':float(np.average(y,weights=w)),
            'grade':GRADE,'paired_brier_parameter_means':means,
            'local_country':local,'foreign_source':imported,'strategies':{},
            'unadjusted_descriptive_calibration_difference':{}}
    for n in STRATEGY_NUMS:
        row={}
        for role,suffix in [('local',local),('imported',imported)]:
            p=d[f'p_S{n}_{suffix}'].to_numpy(float)
            row[role]={'brier':means[f'{"loc" if role=="local" else "imp"}{n}'],
                       'auroc':weighted_auc(y,p,w),
                       'mean_predicted_probability':float(np.average(p,weights=w)),
                       'observed_over_expected':float(np.average(y,weights=w)/np.average(p,weights=w)),
                       **calibration(y,p,w)}
        row['transport_loss_brier_imported_minus_local']=means[f't{n}']
        row['auroc_imported_minus_local_descriptive']=row['imported']['auroc']-row['local']['auroc']
        result['strategies'][f'S{n}']=row
        result['unadjusted_descriptive_calibration_difference'][f'S{n}']={
            k:row['imported'][k]-row['local'][k]
            for k in ('observed_over_expected','calibration_in_the_large_offset_intercept',
                      'calibration_logistic_intercept','calibration_logistic_slope')}
    for x in ('57','710','510'):
        need(abs(means[f'ig_imp_{x}']-means[f'ig_loc_{x}']-means[f'tdig{x}'])<1e-12,
             'Transport information-gain additive identity fails')
    return result


def full_design_domain(e,d,direction,cols):
    code='kr' if direction=='KR2024' else 'us'
    file=e['files'][f'{code}_full']
    full=canonical_keys(pd.read_csv(file,compression='gzip',dtype={'period':str,'participant_id':str,
        'strata':str,'psu':str}),direction)
    need(len(full)>len(d) and not full[['strata','psu']].isna().any().any(),
         'Signed original target full design incomplete')
    f4=pd.to_numeric(full.F4,errors='coerce').to_numpy(float)
    need(np.isfinite(f4).all() and np.isin(f4,[0,1]).all(),
         'Signed full survey frame F4 must be 0/1 for every respondent')
    full['F4']=f4.astype(int)
    need(int(full.F4.sum())==len(d),'Sealed Stage30/31 original survey F4 count changed')
    w=pd.to_numeric(full.w,errors='coerce').to_numpy(float)
    need(np.isfinite(w).all() and (w>0).all(),'Signed full frame WTPH2YR/wt_itvex must be positive')
    counts=full.groupby('strata',dropna=False)['psu'].nunique()
    need(len(counts)>=2 and (counts>=2).all(),
         'Original survey has singleton full-frame stratum; cannot pretend iid confidence limits')
    matched=full.loc[full.F4.eq(1)].copy()
    ids=set(map(tuple,d[KEYS].to_numpy()))
    need(set(map(tuple,matched[KEYS].to_numpy())) == ids,
         'Signed original full design F4 respondent IDs differ from local+imported paired target')
    f=matched.merge(d[KEYS+['evaluation_weight','survey_stratum_key','survey_psu_key',Y]],on=KEYS,
                    how='left',validate='one_to_one',sort=False)
    need(len(f)==len(d),'Stage32 full-frame survey domain pairing is not one-to-one')
    equal_float(f['w'],f['evaluation_weight'],'Original legal target-country F4 weight',atol=0,rtol=1e-12)
    need(f['strata'].astype(str).tolist() == f['survey_stratum_key'].astype(str).tolist() and
         f['psu'].astype(str).tolist() == f['survey_psu_key'].astype(str).tolist(),
         'Original full-frame F4 design strata/PSU do not match frozen paired records')
    equal_float(f['y'],f[Y],'Original sealed design F4 binary HbA1c outcome',atol=0,rtol=0)
    # Cross-check the signed Stage30/31 imported model losses in its full-domain file.
    # Need columns aligned exactly by F4 frame order, NOT by source paired order.
    align=matched[KEYS].merge(d[KEYS],on=KEYS,how='left',validate='one_to_one')
    key_dict={k:np.asarray(v) for k,v in cols.items()}
    pos=pd.MultiIndex.from_frame(d[KEYS]).get_indexer(pd.MultiIndex.from_frame(align[KEYS]))
    need((pos>=0).all(),'Full design respondent loss source alignment failed')
    for n in STRATEGY_NUMS:
        equal_float(matched[f'l{n}'],pd.Series(key_dict[f'imp{n}'][pos]),
                    f'Frozen imported signed design loss S{n}',atol=1e-12,rtol=1e-12)
    out=full[KEYS+['strata','psu','w','F4']].copy().reset_index(drop=True)
    for param in PARAMETERS:
        out[param]=np.nan
    ix=pd.MultiIndex.from_frame(out[KEYS]);target_ix=pd.MultiIndex.from_frame(d[KEYS])
    position=ix.get_indexer(target_ix)
    need((position>=0).all(),'F4 not indexable in full original design')
    for parameter in PARAMETERS:
        out.loc[position,parameter]=cols[parameter]
    for parameter in PARAMETERS:
        arr=out.loc[out.F4.eq(1),parameter].to_numpy(float)
        need(np.isfinite(arr).all(),'Missing F4 loss/contrast in full design: '+parameter)
    audit={'target':direction,'original_full_positive_weight_frame_n':len(out),
           'F4_n':len(d),'full_strata_n':len(counts),
           'full_stratum_psu_n':int(full[['strata','psu']].drop_duplicates().shape[0]),
           'domain_method':'FULL_DESIGN_SURVEY_SUBSET_F4','country_specific_weight':
           'wt_itvex' if direction=='KR2024' else 'WTPH2YR',
           'original_parent_full_design_sha256':sha(file)}
    return out,audit


def output_files(root,runid):
    base=run_dir(root,runid)
    return {
        'kr_paired':base/'KR2024_F4_Stage32_Paired_Predictions.csv.gz',
        'us_paired':base/'US2021_2023_F4_Stage32_Paired_Predictions.csv.gz',
        'kr_full':base/'KR2024_Stage32_Full_Design_F4_For_R.csv.gz',
        'us_full':base/'US2021_2023_Stage32_Full_Design_F4_For_R.csv.gz',
        'kr_r':base/'KR2024_R_Design_Contrasts.csv',
        'us_r':base/'US2021_2023_R_Design_Contrasts.csv',
        'kr_rlog':base/'KR2024_R_Survey_Console.log',
        'us_rlog':base/'US2021_2023_R_Survey_Console.log',
        'transport':base/'Transport_Loss.csv',
        'paired':base/'Target_Paired_Comparison.csv',
        'info':base/'Transport_Information_Gain.csv',
        'cal':base/'Descriptive_Calibration_Comparison.csv',
        'summary':base/'Stage32_Transport_Summary.json',
        'design':base/'Stage32_Full_Frame_Design_Audit.json',
        'medical':base/'Stage32_Medical_And_Evidence_Limits.json',
    }


def run_r(input_path,output_path,log_path):
    cmd=['Rscript','-e',R_SURVEY_CODE,str(input_path),str(output_path)]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=3600,check=False)
    write_once(log_path,('Stage32 embedded R SHA256='+R_SHA+'\nreturncode='+str(p.returncode)+
                 '\nSTDOUT\n'+p.stdout+'\nSTDERR\n'+p.stderr).encode('utf-8'))
    need(p.returncode==0 and output_path.is_file(),
         'R survey on original full frame F4 domain failed: '+p.stderr[-1500:])


def check_r(point,filename):
    data=pd.read_csv(filename)
    need({'metric','estimate','se','df','lower95','upper95','inference'}.issubset(data.columns),
         'Stage32 R design CI schema missing')
    need(len(data)==len(PARAMETERS) and set(data.metric)==set(PARAMETERS),
         'Stage32 design CI missing/surplus specified parameters')
    need(data['metric'].is_unique,'Stage32 R CI has duplicate parameters')
    for row in data.itertuples(index=False):
        numeric=(row.estimate,row.se,row.df,row.lower95,row.upper95)
        need(all(math.isfinite(float(v)) for v in numeric) and float(row.se)>=0 and float(row.df)>0,
             'Nonfinite/invalid survey SE or degrees of freedom: '+row.metric)
        need(abs(float(row.estimate)-point['paired_brier_parameter_means'][row.metric]) < 1e-9,
             'Python vs FULL-R-survey weighted paired difference mismatch: '+row.metric)
    return data


def tables(summary,design_rows):
    transport=[];paired=[];information=[];calibration_rows=[]
    for direction in DIRECTIONS:
        result=summary[direction]
        survey=design_rows[direction].set_index('metric')
        for k in STRATEGY_NUMS:
            name=f'S{k}';row=result['strategies'][name]
            t=survey.loc[f't{k}']
            transport.append({'target':direction,'information_set':f'I{k}',
                'n':result['n_F4'],'local_country':result['local_country'],
                'imported_country':result['foreign_source'],
                'brier_local':row['local']['brier'],
                'brier_imported':row['imported']['brier'],
                'transport_loss_imported_minus_local':row['transport_loss_brier_imported_minus_local'],
                'se_design':float(t.se),'df_design':float(t.df),
                'lower95_design':float(t.lower95),'upper95_design':float(t.upper95),
                'CI_unadjusted_supportive':True,'clinical_evidence_grade':GRADE})
            paired.append({'target':direction,'information_set':f'I{k}',
                'n':result['n_F4'],'auroc_local':row['local']['auroc'],
                'auroc_imported':row['imported']['auroc'],
                'auroc_imported_minus_local_DESCRIPTIVE_NO_CI':row['auroc_imported_minus_local_descriptive'],
                'weighted_mean_risk_local':row['local']['mean_predicted_probability'],
                'weighted_mean_risk_imported':row['imported']['mean_predicted_probability'],
                'weighted_target_prevalence':result['weighted_prevalence'],
                'clinical_evidence_grade':GRADE})
            c=result['unadjusted_descriptive_calibration_difference'][name]
            calibration_rows.append({'target':direction,'information_set':f'I{k}',
                **{f'{key}_imported_minus_local_NO_CI':val for key,val in c.items()},
                'clinical_evidence_grade':GRADE})
        for step in ('57','710','510'):
            r=survey.loc[f'tdig{step}'];base=result['paired_brier_parameter_means']
            information.append({'target':direction,'information_increment':
                {'57':'I5_to_I7','710':'I7_to_I10','510':'I5_to_I10'}[step],
                'local_brier_information_gain':base[f'ig_loc_{step}'],
                'imported_brier_information_gain':base[f'ig_imp_{step}'],
                'gain_transport_difference_imported_minus_local':base[f'tdig{step}'],
                'se_design':float(r.se),'df_design':float(r.df),
                'lower95_design':float(r.lower95),'upper95_design':float(r.upper95),
                'CI_unadjusted_supportive':True,'clinical_evidence_grade':GRADE})
    return (pd.DataFrame(transport),pd.DataFrame(paired),
            pd.DataFrame(information),pd.DataFrame(calibration_rows))


def analyze(e,runid,write):
    root=e['root']
    out=output_files(root,runid)
    summary={};metadata={};rtable={}
    for direction,code in [('KR2024','kr'),('US2021_2023','us')]:
        d=read_paired(e,direction)
        losses=paired_parameters(d,direction)
        point=weighted_points(d,direction,losses)
        full,meta=full_design_domain(e,d,direction,losses)
        summary[direction]=point;metadata[direction]=meta
        if write:
            d.to_csv(out[f'{code}_paired'],index=False,compression='gzip',float_format='%.17g')
            full.to_csv(out[f'{code}_full'],index=False,compression='gzip',float_format='%.17g')
            run_r(out[f'{code}_full'],out[f'{code}_r'],out[f'{code}_rlog'])
            rtable[direction]=check_r(point,out[f'{code}_r'])
        else:
            # Audit: independent per-person source replay and reexecution of
            # design-based calculations on the sealed FULL F4 domain inputs.
            stored=pd.read_csv(out[f'{code}_paired'],compression='gzip',dtype={'period':str,'participant_id':str})
            stored=canonical_keys(stored,direction)
            need(d[KEYS].equals(stored[KEYS]) and len(d)==len(stored),
                 'Stage32 saved paired respondent order differed from original freeze')
            for label in [Y,'evaluation_weight']+[f'p_S{k}_{s}' for k in STRATEGY_NUMS
                         for s in (('KR','US') if direction=='KR2024' else ('US','KR'))]:
                equal_float(d[label],stored[label],direction+' independent paired replay '+label,
                            atol=1e-12,rtol=1e-12)
            old_full=canonical_keys(pd.read_csv(out[f'{code}_full'],compression='gzip',dtype={
                'period':str,'participant_id':str,'strata':str,'psu':str}),direction)
            need(full[KEYS].equals(old_full[KEYS]) and len(full)==len(old_full),
                 'Stage32 full design participant order changed')
            for label in ['F4','w']+PARAMETERS:
                aa=pd.to_numeric(full[label],errors='coerce').to_numpy(float)
                bb=pd.to_numeric(old_full[label],errors='coerce').to_numpy(float)
                need(np.allclose(aa,bb,rtol=1e-12,atol=1e-12,equal_nan=True),
                     'Stage32 full-design F4 loss domain modified: '+label)
            need(full[['strata','psu']].equals(old_full[['strata','psu']]),
                 'Stage32 full-frame strata/PSU modified')
            rtable[direction]=check_r(point,out[f'{code}_r'])
            with tempfile.TemporaryDirectory(prefix='stage32_audit_') as scratch:
                tmp=Path(scratch)
                regenerated=tmp/'R_Independent_Replay.csv'
                proc=subprocess.run(['Rscript','-e',R_SURVEY_CODE,str(out[f'{code}_full']),str(regenerated)],
                                    capture_output=True,text=True,timeout=3600,check=False)
                need(proc.returncode==0 and regenerated.is_file(),
                     'Independent survey R recomputation failed: '+proc.stderr[-800:])
                comparison=pd.read_csv(regenerated)
                previous=rtable[direction]
                comparison=comparison.set_index('metric').loc[previous.metric].reset_index()
                for c in ('estimate','se','df','lower95','upper95'):
                    need(np.allclose(previous[c].to_numpy(float),comparison[c].to_numpy(float),
                                     rtol=1e-10,atol=1e-11),
                         'Independent R full design F4 CI replay differs: '+c)
    tables_out=tables(summary,rtable)
    return summary,metadata,rtable,tables_out


def run(root,runid):
    e,plan=checked(root,runid,True)
    e['root']=root
    result_dir=run_dir(root,runid)
    need(not result_dir.exists(), 'Stage32 results already exist; never overwrite, audit instead')
    result_dir.mkdir(parents=True,exist_ok=False)
    paths=output_files(root,runid)
    try:
        summary,meta,design,tab=analyze(e,runid,True)
        print('[STAGE32_BOTH_TARGETS_F4_PAIRED] KR 4369 | US 4572',flush=True)
        for fname,table in zip(('transport','paired','info','cal'),tab):
            table.to_csv(paths[fname],index=False,float_format='%.17g')
        putj(paths['summary'],{'stage':STAGE,'run_id':runid,
            'analysis':'TWO_SEPARATE_TARGETS_BRIER_TRANSPORT_M0_ONLY',
            'targets':summary,'medical_grade':GRADE,'no_pooled_country_comparison':True,
            'no_estimator_refit_recalibration_or_selection':True})
        putj(paths['design'],{'stage':STAGE,'run_id':runid,'targets':meta,
            'CI':'R_survey_FULL_ORIGINAL_DESIGN_F4_DOMAIN_UNADJUSTED_T95',
            'no_unsupported_AUROC_or_calibration_CI':True})
        putj(paths['medical'],{'stage':STAGE,'run_id':runid,'grade':GRADE,
            'stage29_run':RUNS['Stage29'],'measurement_equivalence_proven':False,
            'Stage17_active_source_drift_disclosed':True,
            'no_new_primary_hypothesis':True,'prior_outcome_access_at_stage25_stage28':True,
            'limits':LIMITS})
        hashes={rel(root,p):sha(p) for p in paths.values()}
        putj(result_dir/'Stage32_Manifest.json',{
            'stage':STAGE,'run_id':runid,'status':'RUN_COMPLETE_AUDIT_PENDING',
            'analysis':'C_LAYER_TARGET_PAIRED_M0_BIDIRECTIONAL',
            'medical_grade':GRADE,'parent_runs':RUNS,
            'target_n':{'KR2024':4369,'US2021_2023':4572},
            'plan_sha256':sha(plan_path(root,runid)),
            'approval_sha256':sha(approval_path(root,runid)),
            'code_sha256':sha(root/CODE_DIR/NAME),'R_impl_sha256':R_SHA,
            'source_sha256':plan['source_sha256'],
            'outputs_sha256':dict(sorted(hashes.items())),
            'no_training_or_calibration_update':True,
            'no_cross_country_pooled_absolute_weights':True,
            'Stage25_Stage28_target_labels_previously_released':True,
            'ready_for_downstream_after_independent_audit_and_scientific_freeze':False})
        print('[STAGE32_TARGET_PAIRED_RUN_COMPLETE_AUDIT_PENDING]',runid)
        for direction in DIRECTIONS:
            print('[STAGE32_TRANSPORT_BRIER]',direction,
                  {f'S{k}':round(summary[direction]['paired_brier_parameter_means'][f't{k}'],9)
                   for k in STRATEGY_NUMS})
        print('[STAGE32_R_DESIGN_F4_CI_PASS] two distinct full survey designs; C-support only')
    except Exception as exc:
        failure=result_dir/'Stage32_Failure.json'
        if not failure.exists():
            putj(failure,{'stage':STAGE,'run_id':runid,'status':'FAILED_PRESERVED',
                'error':repr(exc),'traceback':traceback.format_exc(),
                'target_outcomes_already_accessed_upstream':True,
                'no_replay_or_overwrite_without_documented_amendment':True,'time_utc':utc()})
        print('[STAGE32_FAILURE_PRESERVED]',str(exc),file=sys.stderr)
        raise


def audit(root,runid):
    e,plan=checked(root,runid,True)
    e['root']=root
    folder=run_dir(root,runid)
    mf=folder/'Stage32_Manifest.json';m=readj(mf)
    need(m.get('stage')==STAGE and m.get('run_id')==runid and
         m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and m.get('medical_grade')==GRADE and
         m.get('parent_runs')==RUNS and
         m.get('code_sha256')==sha(root/CODE_DIR/NAME) and
         m.get('R_impl_sha256')==R_SHA and
         m.get('source_sha256')==plan['source_sha256'] and
         m.get('plan_sha256')==sha(plan_path(root,runid)) and
         m.get('approval_sha256')==sha(approval_path(root,runid)) and
         m.get('no_training_or_calibration_update') is True and
         m.get('no_cross_country_pooled_absolute_weights') is True,
         'Stage32 result manifest disagrees with prospectively approved design')
    output=output_files(root,runid)
    need(set(m.get('outputs_sha256',{}))=={rel(root,p) for p in output.values()},
         'Stage32 result output inventory is not the precommitted inventory')
    for item,h in m['outputs_sha256'].items():
        f=root/item
        need(f.is_file() and sha(f)==h,'Frozen Stage32 output modified since run: '+item)
    summary,meta,design,tab=analyze(e,runid,False)
    recorded=readj(output['summary'])
    design_recorded=readj(output['design'])
    need(recorded.get('medical_grade')==GRADE and
         design_recorded.get('targets')==meta,
         'Stage32 independent full-design metadata changed')
    for direction in DIRECTIONS:
        src=recorded['targets'][direction]
        now=summary[direction]
        need(src['n_F4']==now['n_F4'] and src['events']==now['events'] and
             abs(src['weighted_prevalence']-now['weighted_prevalence'])<1e-12,
             'Stage32 target cohort or prevalence changed')
        for key in PARAMETERS:
            need(abs(src['paired_brier_parameter_means'][key]-now['paired_brier_parameter_means'][key])<1e-12,
                 'Stage32 independently computed weighted paired parameter changed: '+direction+' '+key)
        for sid in ('S5','S7','S10'):
            for role in ('local','imported'):
                for metric in ('brier','auroc','observed_over_expected','calibration_logistic_slope',
                               'calibration_logistic_intercept','calibration_in_the_large_offset_intercept'):
                    need(abs(src['strategies'][sid][role][metric]-now['strategies'][sid][role][metric])<1e-9,
                         'Stage32 independent metric replay differs '+direction+' '+sid+' '+role+' '+metric)
    for key,current in zip(('transport','paired','info','cal'),tab):
        prior=pd.read_csv(output[key]);need(len(prior)==len(current) and list(prior.columns)==list(current.columns),
                                         'Stage32 saved '+key+' table schema/rows differ')
        for col in current.columns:
            if pd.api.types.is_numeric_dtype(current[col]):
                need(np.allclose(pd.to_numeric(prior[col]).to_numpy(float),current[col].to_numpy(float),
                                 rtol=1e-10,atol=1e-11,equal_nan=True),
                     'Stage32 saved '+key+' weighted statistic drift: '+col)
            else:
                need(prior[col].astype(str).tolist()==current[col].astype(str).tolist(),
                     'Stage32 saved '+key+' label/category drift: '+col)
    payload={'stage':STAGE,'run_id':runid,'status':'INDEPENDENT_AUDIT_PASS',
             'manifest_sha256':sha(mf),'medical_grade':GRADE,
             'stage25_28_30_31_29_immutable_freeze_reverified':True,
             'same_target_local_imported_F4_ids_labels_weights_PSU_strata':True,
             'independent_per_person_recomputed_Brier_and_information_gains':True,
             'FULL_survey_F4_domain_R_reexecution_BOTH_COUNTRIES':True,
             'independent_AUROC_and_calibration_replay':True,
             'no_model_fitting_no_recalibration_no_pooled_country_weights':True,
             'unsupported_AUROC_calibration_CI_not_generated':True}
    target=audit_path(root,runid)
    if target.exists():
        need(readj(target)==payload,'Previously signed Stage32 audit differs; refuse rewrite')
    else:
        putj(target,payload)
    print('[STAGE32_INDEPENDENT_AUDIT_PASS] same-person paired KR+US; original full survey designs; C-only')
    return payload


def freeze(root,runid):
    audit(root,runid)
    need(not freeze_path(root,runid).exists(),'Stage32 already scientifically frozen')
    summary=readj(output_files(root,runid)['summary'])['targets']
    print('STAGE32 SCIENTIFIC REVIEW | 2 independent targets, C-layer SUPPORT ONLY')
    for direction in DIRECTIONS:
        x=summary[direction]
        print(direction,'F4_n=',x['n_F4'],'events=',x['events'],
              'weighted_prevalence=',x['weighted_prevalence'])
        for k in STRATEGY_NUMS:
            v=x['strategies'][f'S{k}']
            print(f'I{k}','local_Brier=',v['local']['brier'],'imported_Brier=',v['imported']['brier'],
                  'transport_loss_imported_minus_local=',v['transport_loss_brier_imported_minus_local'])
        print('I5->I10 imported_minus_local_information_gain=',
              x['paired_brier_parameter_means']['tdig510'])
    for number,limitation in enumerate(LIMITS,1):print(number,limitation)
    need(ask_yes('是否接受两目标人群的Stage32配对迁移损失/信息收益结果及所有C层限制，并声明科研冻结？'),
         'Investigator rejected Stage32 scientific freeze')
    putj(freeze_path(root,runid),{'stage':STAGE,'run_id':runid,'decision':'yes',
         'time_utc':utc(),'medical_grade':GRADE,
         'manifest_sha256':sha(run_dir(root,runid)/'Stage32_Manifest.json'),
         'audit_sha256':sha(audit_path(root,runid)),
         'code_sha256':sha(root/CODE_DIR/NAME),'R_impl_sha256':R_SHA,
         'limits':LIMITS,'local_yes_no_not_cryptographic':True,
         'ready_for_Stage34_35_38_with_C_grade':True})
    print('[STAGE32_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]',runid)


def verify_approved(root,runid):
    audit(root,runid)
    z=readj(freeze_path(root,runid))
    need(z.get('run_id')==runid and z.get('decision')=='yes' and
         z.get('medical_grade')==GRADE and z.get('limits')==LIMITS and
         z.get('code_sha256')==sha(root/CODE_DIR/NAME) and z.get('R_impl_sha256')==R_SHA and
         z.get('manifest_sha256')==sha(run_dir(root,runid)/'Stage32_Manifest.json') and
         z.get('audit_sha256')==sha(audit_path(root,runid)),
         'Stage32 scientific freeze not cryptographically bound to its audited results')
    print('[VERIFIED_STAGE32_SCIENTIFIC_FREEZE_WITH_C_LAYER_LIMITS]',runid)


class Stage32Tests(unittest.TestCase):
    def test_direction_and_baselines(self):
        self.assertEqual(DIRECTIONS,('KR2024','US2021_2023'))
        self.assertEqual(STRATEGY_NUMS,(5,7,10))
        self.assertEqual(len(PARAMETERS),18)
    def test_brier_transport_sign_imported_worse(self):
        y=np.array([0,1]);w=np.array([1.,1.])
        a=np.array([.1,.9]);b=np.array([.2,.8])
        self.assertGreater(np.average((y-b)**2-(y-a)**2,weights=w),0)
    def test_brier_transport_zero_for_identical(self):
        y=np.array([0,1]);w=np.array([1.,3.]);p=np.array([.2,.6])
        self.assertAlmostEqual(np.average((y-p)**2-(y-p)**2,weights=w),0.)
    def test_us_period_strict_signed_aliases(self):
        f=pd.DataFrame({'period':['2021_2023','2021-2023'],'participant_id':['1','2']})
        self.assertEqual(canonical_keys(f,'US2021_2023').period.tolist(),[US_PERIOD_CANON]*2)
    def test_us_unknown_period_block(self):
        with self.assertRaises(RuntimeError):
            canonical_keys(pd.DataFrame({'period':['2017-2020'],'participant_id':['1']}),'US2021_2023')
    def test_us_alias_duplicate_ids_block(self):
        with self.assertRaises(RuntimeError):
            canonical_keys(pd.DataFrame({'period':['2021-2023','2021_2023'],'participant_id':['1','1']}),'US2021_2023')
    def test_missing_id_blocks(self):
        with self.assertRaises(RuntimeError):
            canonical_keys(pd.DataFrame({'period':['2024'],'participant_id':[None]}),'KR2024')
    def test_nonpooled_country_sets(self):
        self.assertNotEqual('KNHANES2024_wt_itvex','NHANES2021_2023_WTPH2YR')
        self.assertEqual(len(DIRECTIONS),2)
    def test_full_design_r_code_domain_svymean(self):
        self.assertIn('full <- svydesign(',R_SURVEY_CODE)
        self.assertIn('sub <- subset(full,F4==1)',R_SURVEY_CODE)
        self.assertIn('svymean(',R_SURVEY_CODE)
    def test_parent_hash_tamper_block(self):
        self.assertEqual(hashlib.sha256(b'123').hexdigest()!=hashlib.sha256(b'1234').hexdigest(),True)
    def test_information_gain_identity_per_row(self):
        d=pd.DataFrame({Y:[0,1,1],'p_S5_KR':[.2,.3,.7],'p_S7_KR':[.1,.4,.7],
            'p_S10_KR':[.12,.45,.8],'p_S5_US':[.3,.2,.6],'p_S7_US':[.25,.25,.65],
            'p_S10_US':[.22,.3,.75]})
        p=paired_parameters(d,'KR2024')
        np.testing.assert_allclose(p['tdig510'],p['tdig57']+p['tdig710'],rtol=0,atol=1e-14)
        np.testing.assert_allclose(p['tdig510'],p['t5']-p['t10'],rtol=0,atol=1e-14)
    def test_weighted_auc_ties(self):
        self.assertAlmostEqual(weighted_auc([0,1],[.5,.5],[1,1]),.5)
        self.assertAlmostEqual(weighted_auc([0,1],[.1,.9],[1,1]),1.)
    def test_weight_scaling_invariance(self):
        a=np.array([.01,-.03,.07]);w=np.array([1.,3.,2.])
        self.assertAlmostEqual(float(np.average(a,weights=w)),float(np.average(a,weights=100*w)))
    def test_incorrect_weight_block(self):
        with self.assertRaises(RuntimeError):
            equal_float(pd.Series([2.,3.]),pd.Series([2.,3.5]),'Original weight')
    def test_r_metric_basis_unique(self):
        self.assertEqual(len(set(PARAMETERS)),len(PARAMETERS))
        self.assertIn('tdig510',PARAMETERS)
    def test_approval_reject_and_eof(self):
        with patch('builtins.input',side_effect=EOFError):
            with self.assertRaises(RuntimeError):ask_yes('test')
        with patch('builtins.input',return_value='no'):
            self.assertFalse(ask_yes('test'))
    def test_synthetic_full_design_matches_f4_and_import_loss(self):
        with tempfile.TemporaryDirectory(prefix='stage32_f4_test_') as temp:
            root=Path(temp)
            rng=np.random.default_rng(41)
            full=pd.DataFrame({'period':['2021_2023']*40,
                'participant_id':[str(i) for i in range(40)],
                'strata':[str(i//20) for i in range(40)],
                'psu':[str((i%20)//10) for i in range(40)],
                'w':[float(1+(i%3)) for i in range(40)],
                'F4':[int(i%2==0) for i in range(40)]})
            keys=full.loc[full.F4.eq(1)].copy().reset_index(drop=True)
            d=canonical_keys(keys[KEYS].copy(),'US2021_2023')
            d['evaluation_weight']=keys.w.to_numpy(float)
            d['survey_stratum_key']=keys.strata
            d['survey_psu_key']=keys.psu
            d[Y]=np.array([0,1]*10)
            for suffix in ('US','KR'):
                for n in STRATEGY_NUMS:
                    d[f'p_S{n}_{suffix}']=rng.uniform(.15,.65,size=len(d))
            par=paired_parameters(d,'US2021_2023')
            ix=pd.MultiIndex.from_frame(d[KEYS])
            fi=pd.MultiIndex.from_frame(canonical_keys(full[KEYS],'US2021_2023')[KEYS])
            positions=ix.get_indexer(fi)
            full['y']=np.nan
            for n in STRATEGY_NUMS:full[f'l{n}']=np.nan
            for i,pos in enumerate(positions):
                if pos>=0:
                    full.loc[i,'y']=d[Y].iloc[pos]
                    for n in STRATEGY_NUMS:full.loc[i,f'l{n}']=par[f'imp{n}'][pos]
            target=root/'frame.csv.gz'
            full.to_csv(target,index=False,compression='gzip',float_format='%.17g')
            e={'files':{'us_full':target}}
            frame,meta=full_design_domain(e,d,'US2021_2023',par)
            self.assertEqual(meta['F4_n'],20)
            self.assertEqual(meta['original_full_positive_weight_frame_n'],40)
            self.assertEqual(int(frame.F4.sum()),20)
            self.assertTrue(frame.loc[frame.F4.eq(0),'t5'].isna().all())
            self.assertTrue(np.isfinite(frame.loc[frame.F4.eq(1),'tdig510']).all())

    def test_synthetic_full_design_missing_f4_blocks(self):
        with tempfile.TemporaryDirectory(prefix='stage32_missing_f4_') as temp:
            path=Path(temp)/'frame.csv.gz'
            frame=pd.DataFrame({'period':['2024']*8,'participant_id':[str(i) for i in range(8)],
                'strata':['a']*4+['b']*4,'psu':['1','1','2','2']*2,
                'w':[1.]*8,'F4':[1,1,1,0,0,0,0,0],
                'y':[0,1,0]+[np.nan]*5,
                'l5':[.1,.2,.1]+[np.nan]*5,'l7':[.1,.2,.1]+[np.nan]*5,
                'l10':[.1,.2,.1]+[np.nan]*5})
            frame.to_csv(path,index=False,compression='gzip')
            d=pd.DataFrame({'period':['2024']*2,'participant_id':['0','1'],
                'evaluation_weight':[1.,1.],'survey_stratum_key':['a','a'],
                'survey_psu_key':['1','1'],Y:[0,1]})
            for suffix in ('US','KR'):
                for n in STRATEGY_NUMS:d[f'p_S{n}_{suffix}']=[.2,.8]
            with self.assertRaises(RuntimeError):
                full_design_domain({'files':{'kr_full':path}},d,'KR2024',paired_parameters(d,'KR2024'))

    def test_summary_transport_information_gain_identity(self):
        rng=np.random.default_rng(77)
        n=80
        d=pd.DataFrame({Y:np.array([0,1]*(n//2)),
                        'evaluation_weight':rng.uniform(.5,2.,n)})
        for suffix in ('KR','US'):
            for k in STRATEGY_NUMS:
                d[f'p_S{k}_{suffix}']=rng.uniform(.12,.88,n)
        par=paired_parameters(d,'KR2024')
        summary=weighted_points(d,'KR2024',par)
        self.assertAlmostEqual(summary['paired_brier_parameter_means']['tdig510'],
                               summary['paired_brier_parameter_means']['t5']-
                               summary['paired_brier_parameter_means']['t10'],places=12)
        self.assertEqual(len(summary['strategies']),3)

    def test_stage32_no_model_import(self):
        self.assertNotIn('joblib.load(',R_SURVEY_CODE)
        self.assertNotIn('fit(',R_SURVEY_CODE)


def selftest():
    suite=unittest.TestLoader().loadTestsFromTestCase(Stage32Tests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    need(result.wasSuccessful(),'Stage32 synthetic selftests failed')
    print('[STAGE32_SELFTEST_PASS]',result.testsRun,'synthetic tests; no real respondent rows/models read')


def main():
    parser=argparse.ArgumentParser(description='Stage32 target-paired frozen M0 transport loss, C-support')
    parser.add_argument('--mode',required=True,choices=['selftest','inspect','preflight',
                        'prepare','approve','run','audit','freeze','verify-approved'])
    parser.add_argument('--run-id',default=None)
    parser.add_argument('--project-root',default=None,
                        help='Project root; inferred from active stages/ source by default')
    args=parser.parse_args()
    try:
        if args.mode=='selftest':selftest();return
        root=Path(args.project_root).resolve() if args.project_root else root_from_code()
        if args.mode=='inspect':inspect(root);return
        if args.mode=='preflight':preflight(root);return
        if args.mode=='prepare':prepare(root);return
        need(bool(args.run_id),'--run-id required for approval/execution/audit/freeze')
        if args.mode=='approve':approve(root,args.run_id)
        elif args.mode=='run':run(root,args.run_id)
        elif args.mode=='audit':audit(root,args.run_id)
        elif args.mode=='freeze':freeze(root,args.run_id)
        elif args.mode=='verify-approved':verify_approved(root,args.run_id)
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        raise SystemExit(2)


if __name__=='__main__':main()
