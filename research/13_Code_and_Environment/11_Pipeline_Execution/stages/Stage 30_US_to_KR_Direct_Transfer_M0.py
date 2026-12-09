#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage30 | NHANES->KNHANES frozen M0 direct transport (C-layer supportive).

Approved research design, 2026-11-17:
 Stage24 (US2011-14 S5/S7/S10 M03) -> Stage29 (C-only gate) ->
 Stage25 controlled KR2024 F4 (N=4369 in signed release) -> Stage30 -> 32/35/38.

CLI: selftest, inspect, preflight, prepare, approve, run, audit, freeze,
     verify-approved. NEVER fits a model or recalibrates p on KR2024.
Stage25 KR2024 labels were already released before Stage30: Stage30 approval is
prospective only to Stage30 external predictions / comparisons, NOT to the
first access to KR2024 outcomes by the research project.

Only local, signature/hash verified Stage24 joblib models are deserialized.
One Python source embeds the R survey computation; Rscript+survey still required.
The script never overrides previous freezes or artifacts.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
import re
import subprocess
import sys
import traceback
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

STAGE = 'Stage30'
NAME = 'Stage 30_US_to_KR_Direct_Transfer_M0.py'
CODE_DIR = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
# One-source-file release: R survey instructions are embedded below. Rscript and
# the CRAN survey package remain REQUIRED at runtime for complex design inference.
# They are external statistical software, not a second Stage30 source file.
R_SURVEY_CODE = r"""
#!/usr/bin/env Rscript
# Stage30 M0 KNHANES2024: F4-domain design uncertainty from FULL signed 2024 frame.
# Inputs are Stage30 audit outputs (no original SAS access and NO model fitting).
args <- commandArgs(trailingOnly=TRUE)
if (length(args)!=2) stop("Usage: Rscript -e <embedded Stage30 R> full_domain.csv.gz metrics.csv")
if (!requireNamespace("survey",quietly=TRUE)) stop("R package survey required")
suppressPackageStartupMessages(library(survey))
options(survey.lonely.psu="fail", survey.adjust.domain.lonely=FALSE)
d <- read.csv(args[[1]],stringsAsFactors=FALSE,check.names=FALSE)
required <- c("period","participant_id","strata","psu","w","F4","y",
              "l5","l7","l10","d57","d710","d510")
if (!all(required %in% names(d))) stop("Signed design domain columns missing")
if (anyDuplicated(d[c("period","participant_id")])) stop("Duplicate design respondent")
if (anyNA(d$F4) || !all(d$F4 %in% c(0,1))) stop("Invalid F4 domain")
if (!all(is.finite(d$w)) || any(d$w<=0)) stop("Nonpositive survey weight")
if (!all(is.finite(d$y[d$F4==1])) || !all(d$y[d$F4==1] %in% c(0,1))) stop("Invalid F4 outcome")
if (anyNA(d$y[d$F4==1])) stop("F4 has missing outcomes")
for (key in c("l5","l7","l10","d57","d710","d510")) {
 if (!all(is.finite(d[[key]][d$F4==1]))) stop(paste("Invalid F4 loss",key))
}
strata_n <- tapply(d$psu,d$strata,function(z)length(unique(z)))
if (length(strata_n)<2 || any(strata_n<2)) stop("Full survey frame contains singleton stratum")
full <- svydesign(ids=~psu,strata=~strata,weights=~w,nest=TRUE,data=d)
sub <- subset(full,F4==1)
if (sum(d$F4==1)==0) stop("Empty F4")
vars <- c(b5="l5",b7="l7",b10="l10",d57="d57",d710="d710",d510="d510")
rows <- list()
for (metric in names(vars)) {
 f <- as.formula(paste0("~",vars[[metric]]))
 v <- svymean(f,sub,na.rm=FALSE)
 point <- as.numeric(coef(v)[[1]])
 se <- as.numeric(SE(v)[[1]])
 df <- as.numeric(degf(full))
 if (!is.finite(point)||!is.finite(se)||!is.finite(df)||df<=0) stop(paste("Invalid R design estimate",metric))
 crit <- qt(0.975,df=df)
 rows[[metric]] <- data.frame(metric=metric,estimate=point,se=se,df=df,
                             lower95=point-crit*se,upper95=point+crit*se,
                             inference="FULL_DESIGN_DOMAIN_F4_T_CRITICAL",stringsAsFactors=FALSE)
}
res <- do.call(rbind,rows)
if (abs(res$estimate[res$metric=="d510"]-(res$estimate[res$metric=="d57"]+res$estimate[res$metric=="d710"]))>1e-11)
  stop("Same-target Brier delta additivity fails")
write.csv(res,file=args[[2]],row.names=FALSE,na="")
cat("[STAGE30_R_FULL_FRAME_F4_DOMAIN_PASS] full_n=",nrow(d)," f4_n=",sum(d$F4==1),
    " df=",degf(full),"\n",sep="")
"""
R_IMPL_SHA256 = hashlib.sha256(R_SURVEY_CODE.encode('utf-8')).hexdigest()

RESULTS = Path('07_Statistical_Results/Stage30')
QC = Path('14_Quality_Control_and_Audit/Stage30')
STAGE24_RUN = 'Stage24_20261118T121245_246704Z'
STAGE25_RUN = 'Stage25_20261119T021331_983705Z'
STAGE19_NAME = 'Stage 19_US_Foldwise_Preprocessing_30_Methods_and_Eligibility.py'
STAGE24_NAME = 'Stage 24_US_Champion_Bridge_Refit_and_Transfer_Update_Freeze.py'
RUN_RE = re.compile(r'^Stage30_\d{8}T\d{6}_\d{6}Z$')
STRATEGIES = {'S5_US':'I5','S7_US':'I7','S10_US':'I10'}
INFO_FEATURES = {
 'I5': ['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker'],
 'I7': ['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker',
        'I7_education_3level','I7_hypertension_history'],
 'I10':['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker',
        'I7_education_3level','I7_hypertension_history',
        'I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day'],
}
Y = 'Y_HbA1c_ge_5p7_candidate'
KEYS = ['period','participant_id']
GRADE = 'C_SUPPORT_ONLY_WITH_CAVEATS'
LIMITS = [
 'M0 only: Stage24 US2011-2014 S5/S7/S10 frozen M03 native logistic probabilities; no fit, tune, update, feature replacement or outcome-based selection.',
 'Stage29 signed cross-national eligibility permits C-layer SUPPORT ONLY WITH CAVEATS, not clinical measurement equivalence or unrestricted transport.',
 'KR2024 Stage25 independently audited, scientifically frozen controlled-release F4 outcomes are reused. The project previously accessed KR2024 labels at Stage25; do not claim this is first project-wide target-label access.',
 'For each strategy, Stage19 frozen US preprocessing and Stage24 frozen estimator are reused exactly; no Korean-specific scaling, imputation or coefficient changes.',
 '2024 KNHANES uses its own legally approved evaluation_weight (wt_itvex), never US weights. Full 2024 survey strata/PSU frame is retained for domain-based uncertainty estimation.',
 'Brier and AUROC describe target discrimination/accuracy, not diagnosis, incidence, prospective implementation or causal clinical benefit.',
 'Design-based uncertainty derives from R survey on FULL 2024 design with F4 domain. AUROC/calibration CIs not fabricated if independently unsupported.',
 'Do not compare native KR and imported US performance unless using same F4 participants and weights; Stage32 owns formal target-paired local-vs-import comparison.',
 'Top-K/DCA and screening-policy claims are reserved for Stage35; cross-national measurement/I9 sensitivity belongs to Stage34.',
 'No M1/M2 intercept/slope update in this stage; Stage33 uses separate KNHANES2022-2023 update records.',
 'Local yes/no is a recorded scientific declaration, not a verified digital signature.',
]


def need(condition, message):
    if not bool(condition):
        raise RuntimeError('[STAGE30_BLOCK] '+str(message))


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):
            h.update(chunk)
    return h.hexdigest()


def jbytes(value):
    return (json.dumps(value,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode('utf-8')


def write_once(path, blob):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as out:
        out.write(blob)


def putj(path,value):
    write_once(path,jbytes(value))


def readj(path):
    p=Path(path)
    need(p.is_file(),f'Missing signed JSON: {p}')
    result=json.loads(p.read_text(encoding='utf-8-sig'))
    need(isinstance(result,dict),f'Expected JSON object: {p}')
    return result


def rel(root,path):
    absolute=Path(path).resolve()
    need(absolute.is_relative_to(root.resolve()),f'Path outside project: {absolute}')
    return absolute.relative_to(root.resolve()).as_posix()


def run_dir(root,runid):
    need(bool(RUN_RE.fullmatch(runid or '')),f'Bad Stage30 run ID: {runid}')
    return root/RESULTS/runid


def plan_path(root,runid):
    return root/QC/'Contracts'/runid/'Stage30_PrePrediction_Analysis_Plan.json'


def approval_path(root,runid):
    return root/QC/'Approvals'/runid/'Stage30_PrePrediction_Approval.json'


def audit_path(root,runid):
    return root/QC/'Independent_Audits'/runid/'Stage30_Independent_Audit.json'


def freeze_path(root,runid):
    return root/QC/'Scientific_Freeze'/runid/'Stage30_Scientific_Freeze_APPROVED.json'


def ask_yes(question):
    try:
        response=input(question+' 输入 yes/no：').strip().lower()
    except EOFError as e:
        raise RuntimeError('[STAGE30_BLOCK] Approval must be recorded in interactive VS Code terminal') from e
    need(response in {'yes','no'},'Only yes/no supported')
    return response=='yes'


def code_active(root):
    src=root/CODE_DIR/NAME
    need(src.is_file() and src.resolve()==Path(__file__).resolve(),
         'Stage30 must run from single ACTIVE stages/ directory with its exact name')
    matches=list((root/CODE_DIR).glob('Stage 30*.py'))+list((root/CODE_DIR).glob('Stage30*.py'))
    need(len(matches)==1 and matches[0].resolve()==src.resolve(),
         'Multiple ACTIVE Stage30 scripts; archive old versions outside stages/')
    need('svydesign(' in R_SURVEY_CODE and 'subset(full,F4==1)' in R_SURVEY_CODE,
         'Embedded full-design F4-domain survey analysis missing')
    return src


def verify_manifest_hash(root, manifest, file_path, key='output_sha256'):
    hashes=manifest.get(key, {})
    found=hashes.get(rel(root,file_path))
    need(isinstance(found,str) and len(found)==64 and file_path.is_file() and sha(file_path)==found,
         'Signed manifest hash mismatch: '+str(file_path))
    return found


def check_stage24(root):
    folder=root/'05_Modeling_and_Validation/02_US_Experiments'/STAGE24_RUN
    manifest_file=folder/'Stage24_Manifest.json'
    approval_file=root/'14_Quality_Control_and_Audit/Stage24/Approvals'/STAGE24_RUN/'Stage24_Scientific_Freeze_APPROVED.json'
    m=readj(manifest_file);a=readj(approval_file)
    need(m.get('run_id')==STAGE24_RUN and m.get('frozen_champions')==3 and
         m.get('external_target_outcomes_accessed') is False,
         'Stage24 US frozen champion manifest or source cohort differs')
    need(a.get('decision')=='yes' and a.get('manifest_sha256')==sha(manifest_file),
         'Stage24 research science approval not signed/bound to manifest')
    code24=root/CODE_DIR/STAGE24_NAME
    code19=root/CODE_DIR/STAGE19_NAME
    need(code24.is_file() and sha(code24)==m.get('code_sha256'),
         'Stage24 signed active source changed')
    need(code19.is_file() and sha(code19)==m.get('source_sha256',{}).get(rel(root,code19)),
         'Stage19 preprocessing source changed vs signed Stage24 source')
    contract=folder/'US_Transfer_Update_Contract.json'
    verify_manifest_hash(root,m,contract,'outputs_sha256')
    policy=readj(contract).get('policy',{})
    need(policy.get('M0_direct_uses_frozen_US_model') is True and
         policy.get('US_to_KR_M0_target')=='KNHANES_2024' and
         policy.get('M0',{}).get('fitted_on_update_set') is False,
         'Stage24 official M0 policy changed')
    registry=folder/'US_Frozen_S5_S7_S10.json'
    verify_manifest_hash(root,m,registry,'outputs_sha256')
    reg=readj(registry)
    need(reg.get('stage')=='Stage24' and reg.get('country')=='NHANES' and
         reg.get('parent_stage23_run')==m.get('parent_stage23_run') and
         reg.get('algorithms_selected_at_stage23')==dict.fromkeys(STRATEGIES,'M03') and
         set(reg.get('strategies',{}))==set(STRATEGIES),
         'Stage24 signed champion registry identity differs')
    # The specific schema is checked from signed Model_Spec rather than assumptions.
    models={}
    for sid,info in STRATEGIES.items():
        p=folder/'Models'/sid
        files={k:p/k for k in ('Estimator.joblib','Model_Spec.json','Fit_Meta.json')}
        for filename,file in files.items():
            verify_manifest_hash(root,m,file,'outputs_sha256')
        spec=readj(files['Model_Spec.json']);meta=readj(files['Fit_Meta.json'])
        need(spec.get('method_id')==meta.get('method_id')=='M03' and
             spec.get('information_set')==info and spec.get('features')==INFO_FEATURES[info] and
             spec.get('stage19_preprocessor_mode')=='linear' and
             spec.get('calibration')=='NATIVE_LOGISTIC_NO_POSTHOC_CALIBRATOR' and
             spec.get('classes')==[0,1] and
             spec.get('estimator_type')=='sklearn.linear_model.LogisticRegression' and
             spec.get('weight_policy')=='DEVELOPMENT_WEIGHT_NORMALIZED_MEAN_ONE_FULL_SAMPLE' and
             len(spec.get('feature_columns',[]))==len(spec['coefficients'][0]),
             'Signed Stage24 model identity, features or preprocessing changed: '+sid)
        need(reg['strategies'][sid].get('method_id')=='M03' and
             reg['strategies'][sid].get('features')==INFO_FEATURES[info] and
             reg['strategies'][sid].get('model_relative_dir')=='Models/'+sid,
             'Stage24 champion registry and frozen Model_Spec disagree: '+sid)
        models[sid]={'dir':p,'files':files,'spec':spec,'metadata':meta}
    return {'base':folder,'manifest':manifest_file,'approval':approval_file,
            'manifest_obj':m,'models':models,'code24':code24,'code19':code19,'registry':registry,
            'contract':contract}


def check_stage25(root):
    folder=root/'07_Statistical_Results/Stage25'/STAGE25_RUN
    manifest_file=folder/'Stage25_Manifest.json'
    appr=root/'14_Quality_Control_and_Audit/Stage25/Approvals'/STAGE25_RUN/'Stage25_PreOutcome_Approval.json'
    aud=root/'14_Quality_Control_and_Audit/Stage25/Independent_Audits'/STAGE25_RUN/'Stage25_Independent_Audit.json'
    fr=root/'14_Quality_Control_and_Audit/Stage25/Scientific_Freeze'/STAGE25_RUN/'Stage25_Scientific_Freeze_APPROVED.json'
    m=readj(manifest_file);a=readj(appr);v=readj(aud);z=readj(fr)
    need(m.get('run_id')==STAGE25_RUN and m.get('controlled_release') is True and
         m.get('retraining') is False and m.get('recalibration') is False,
         'Stage25 source is not finished controlled release')
    need(a.get('decision')=='yes' and v.get('status')=='INDEPENDENT_AUDIT_PASS' and
         v.get('manifest_sha256')==sha(manifest_file) and
         z.get('decision')=='yes' and z.get('manifest_sha256')==sha(manifest_file) and
         z.get('audit_sha256')==sha(aud),
         'Stage25 approved independent audit/scientific freeze missing or invalid')
    if m.get('continuation_from_original_release'):
        amendment=root/'14_Quality_Control_and_Audit/Stage25/Amendments'/STAGE25_RUN/'Stage25_PostRelease_Technical_Amendment.json'
        fail=folder/'Stage25_Failure.json'
        recovery=folder/'Stage25_PostRelease_Recovery.json'
        need(sha(amendment)==m.get('post_release_amendment_sha256') and
             sha(fail)==m.get('original_failure_sha256') and recovery.is_file(),
             'Stage25 historical failed release/recovery provenance missing')
        verify_manifest_hash(root,m,recovery)
    clinical=folder/'Controlled_Release/Stage25_KR2024_F4_Clinical_Release.parquet'
    full=folder/'Controlled_Release/Stage25_KR2024_Full_Survey_Design.parquet'
    predictions=folder/'KR2024_Frozen_Predictions.csv.gz'
    denom=folder/'Controlled_Release/Stage25_Release_Denominator_Manifest.json'
    design_domain=folder/'KR2024_Full_Design_Domain_For_R.csv.gz'
    for p in (clinical,full,predictions,denom,design_domain):verify_manifest_hash(root,m,p)
    dd=readj(denom)
    need('wt_itvex' in dd.get('definition','') and int(dd.get('f4_n',0))>0 and
         dd.get('evaluation_set_contains_only_F4_label_values') is True,
         'KR2024 approved F4 definition/legal survey weight differs')
    return {'folder':folder,'manifest':manifest_file,'manifest_obj':m,
            'approval':appr,'audit':aud,'freeze':fr,'clinical':clinical,
            'full':full,'predictions':predictions,'denominator':denom,'denom_obj':dd,
            'full_domain':design_domain}


def check_stage29(root, kr_n):
    base=root/'07_Statistical_Results/Stage29'
    good=[]
    if base.is_dir():
        for x in sorted(base.glob('Stage29_*')):
            if not x.is_dir() or not (x/'Stage29_Manifest.json').is_file():continue
            fr=root/'14_Quality_Control_and_Audit/Stage29/Scientific_Freeze'/x.name/'Stage29_Scientific_Freeze_APPROVED.json'
            au=root/'14_Quality_Control_and_Audit/Stage29/Independent_Audits'/x.name/'Stage29_Independent_Audit.json'
            if fr.is_file() and au.is_file():good.append(x)
    need(len(good)==1,
         'Stage29 must have EXACTLY ONE audited and scientifically frozen run. Found '+str([p.name for p in good])+'. First complete Stage29 --mode audit/freeze.')
    folder=good[0];run=folder.name
    man=folder/'Stage29_Manifest.json';m=readj(man)
    elig=folder/'Cross_National_Eligibility.json'
    overlap=folder/'Overlap_Analysis.json'
    aud=root/'14_Quality_Control_and_Audit/Stage29/Independent_Audits'/run/'Stage29_Independent_Audit.json'
    fr=root/'14_Quality_Control_and_Audit/Stage29/Scientific_Freeze'/run/'Stage29_Scientific_Freeze_APPROVED.json'
    ap=root/'14_Quality_Control_and_Audit/Stage29/Approvals'/run/'Stage29_Eligibility_Approval.json'
    plan=root/'14_Quality_Control_and_Audit/Stage29/Contracts'/run/'Stage29_Prospective_Eligibility_Plan.json'
    a=readj(ap);v=readj(aud);z=readj(fr);p=readj(plan)
    need(m.get('run_id')==run and m.get('medical_grade')==GRADE and
         m.get('zero_target_outcome_access') is True and m.get('zero_model_fitting') is True,
         'Stage29 eligibility scientific grade is not C-level')
    need(a.get('decision')=='yes' and a.get('plan_sha256')==sha(plan) and
         m.get('plan_sha256')==sha(plan) and
         v.get('status')=='INDEPENDENT_AUDIT_PASS' and v.get('manifest_sha256')==sha(man) and
         z.get('decision')=='yes' and z.get('manifest_sha256')==sha(man) and
         z.get('audit_sha256')==sha(aud) and z.get('scientific_status')==GRADE,
         'Stage29 signed approval, audit or scientific freeze fails')
    need(m.get('input_sha256')==p.get('input_sha256') and
         m.get('code_sha256')==sha(root/CODE_DIR/'Stage 29_Cross_National_Measurement_and_Overlap_Eligibility.py'),
         'Stage29 original source or input snapshots differ from signed plan')
    for filename,digest in m.get('output_sha256',{}).items():
        path=root/filename
        need(path.is_file() and sha(path)==digest,'Stage29 sealed output modified: '+filename)
    x=readj(elig)
    need(x.get('status')=='SUPPORT_ONLY_WITH_CAVEATS' and
         x.get('directional_eligibility',{}).get('US_to_KR_M0',{}).get('medical_admission')==GRADE and
         x.get('directional_eligibility',{}).get('US_to_KR_M0',{}).get('unrestricted_transport_approved') is False and
         int(x.get('sample_counts',{}).get('KR2024',{}).get('n',-1))==kr_n,
         'Signed Stage29 C-layer US->KR eligibility or F4 denominator mismatch')
    return {'folder':folder,'manifest':man,'approval':ap,'audit':aud,'freeze':fr,'plan':plan,
            'eligibility':elig,'overlap':overlap,'eligibility_obj':x}


def schema_only(path):
    import pyarrow.parquet as pq
    return pq.ParquetFile(path).schema_arrow.names


def base_evidence(root):
    code_active(root)
    s24=check_stage24(root)
    s25=check_stage25(root)
    s29=check_stage29(root, int(s25['denom_obj']['f4_n']))
    expected={'period','participant_id','F4',Y,'evaluation_weight','survey_psu_key','survey_stratum_key',*INFO_FEATURES['I10']}
    need(expected.issubset(schema_only(s25['clinical'])),
         'Stage25 released KR2024 target schema incomplete')
    expected_full={'period','participant_id','evaluation_weight','survey_psu_key','survey_stratum_key'}
    need(expected_full.issubset(schema_only(s25['full'])),
         'Stage25 signed full survey frame fields missing')
    source={'stage30_code':root/CODE_DIR/NAME,
            'stage24_manifest':s24['manifest'],'stage24_approval':s24['approval'],
            'stage24_registry':s24['registry'],'stage24_contract':s24['contract'],
            'stage24_code':s24['code24'],'stage19_code':s24['code19'],
            'stage25_manifest':s25['manifest'],'stage25_approval':s25['approval'],
            'stage25_audit':s25['audit'],'stage25_freeze':s25['freeze'],
            'stage25_release':s25['clinical'],'stage25_full_design':s25['full'],
            'stage25_denominator':s25['denominator'],'stage25_predictions':s25['predictions'],
            'stage29_manifest':s29['manifest'],'stage29_approval':s29['approval'],
            'stage29_audit':s29['audit'],'stage29_freeze':s29['freeze'],
            'stage29_eligibility':s29['eligibility'],'stage29_overlap':s29['overlap']}
    for sid,model in s24['models'].items():
        for n,f in model['files'].items():source['stage24_'+sid+'_'+n]=f
    hashes={rel(root,p):sha(p) for p in source.values()}
    return {'stage24':s24,'stage25':s25,'stage29':s29,'source_sha256':dict(sorted(hashes.items()))}


def preflight(root):
    data=base_evidence(root)
    rscript=subprocess.run(['Rscript','-e','stopifnot(requireNamespace("survey",quietly=TRUE))'],
                           capture_output=True,text=True,check=False)
    need(rscript.returncode==0,
         'Rscript with survey package required for full-frame design CI. '+rscript.stderr[-400:])
    print('[STAGE30_PREFLIGHT_PASS] Stage24/25/29 approved & hash-verified; M0 C-support only')
    print('[STAGE30_STAGE29]',data['stage29']['folder'].name)
    print('[STAGE30_TARGET_F4_N]',data['stage25']['denom_obj']['f4_n'])
    print('[STAGE30_NO_LABEL_READ] only paths/manifests/schemas read by preflight')
    print('[STAGE30_LOCAL_TARGET_PRIORLY_RELEASED] Stage25 already accessed 2024 labels; do not claim otherwise')
    return data


def inspect(root):
    print('Stage30 | READ-ONLY dependency scan (no patient data read)')
    paths={
      'Stage24 US model manifest':root/'05_Modeling_and_Validation/02_US_Experiments'/STAGE24_RUN/'Stage24_Manifest.json',
      'Stage24 science freeze':root/'14_Quality_Control_and_Audit/Stage24/Approvals'/STAGE24_RUN/'Stage24_Scientific_Freeze_APPROVED.json',
      'Stage25 F4 controlled release':root/'07_Statistical_Results/Stage25'/STAGE25_RUN/'Controlled_Release/Stage25_KR2024_F4_Clinical_Release.parquet',
      'Stage25 science freeze':root/'14_Quality_Control_and_Audit/Stage25/Scientific_Freeze'/STAGE25_RUN/'Stage25_Scientific_Freeze_APPROVED.json',
      'Stage19 frozen preprocessor source':root/CODE_DIR/STAGE19_NAME,
    }
    for label,p in paths.items():print('[FOUND]' if p.is_file() else '[MISSING]',label,rel(root,p))
    base=root/'07_Statistical_Results/Stage29'
    runs=sorted(base.glob('Stage29_*')) if base.is_dir() else []
    for p in runs:
        if p.is_dir():
            f=root/'14_Quality_Control_and_Audit/Stage29/Scientific_Freeze'/p.name/'Stage29_Scientific_Freeze_APPROVED.json'
            print('[STAGE29]',p.name,'FROZEN' if f.is_file() else 'NOT_FROZEN')
    if not runs:print('[MISSING_STAGE29] Stage29 has not produced a local run; complete Stage29 first')
    print('[EMBEDDED_R_SURVEY] self-contained Stage30 Python source; Rscript + survey required for design CI')
    print('[EMBEDDED_R_SHA256]',R_IMPL_SHA256)


def prepare(root):
    c=preflight(root)
    run='Stage30_'+stamp()
    plan={'stage':STAGE,'run_id':run,'created_utc':utc(),
          'analysis':'SUPPORTIVE_US_TO_KR_M0_ONLY','grade':GRADE,'predictor_sets':INFO_FEATURES,
          'models':list(STRATEGIES),'stage24_run':STAGE24_RUN,'stage25_run':STAGE25_RUN,
          'stage29_run':c['stage29']['folder'].name,
          'target':'KNHANES_2024_AUDITED_STAGE25_F4',
          'weight':'evaluation_weight_SIGNED_KR_wt_itvex',
          'full_frame_domain_variance':True,
          'preprediction_approval_not_project_first_label_access':True,
          'original_f4_n':int(c['stage25']['denom_obj']['f4_n']),
          'source_sha256':c['source_sha256'],
          'code_sha256':sha(root/CODE_DIR/NAME),'R_impl_sha256':R_IMPL_SHA256,
          'limits':LIMITS,'no_overwrite':True,'no_training_or_model_change':True}
    putj(plan_path(root,run),plan)
    print('[STAGE30_PREPARED_NO_PREDICTIONS]',run)
    print('[STAGE30_PLAN]',rel(root,plan_path(root,run)))
    return run


def checked(root,runid,approved):
    c=preflight(root)
    p=readj(plan_path(root,runid))
    need(p.get('run_id')==runid and p.get('stage')==STAGE and
         p.get('source_sha256')==c['source_sha256'] and
         p.get('code_sha256')==sha(root/CODE_DIR/NAME) and
         p.get('R_impl_sha256')==R_IMPL_SHA256 and
         p.get('stage29_run')==c['stage29']['folder'].name and
         p.get('original_f4_n')==int(c['stage25']['denom_obj']['f4_n']) and
         p.get('predictor_sets')==INFO_FEATURES and p.get('limits')==LIMITS,
         'Stage30 preprediction contract differs from current sources')
    if approved:
        a=readj(approval_path(root,runid))
        need(a.get('decision')=='yes' and a.get('run_id')==runid and
             a.get('plan_sha256')==sha(plan_path(root,runid)) and
             a.get('code_sha256')==sha(root/CODE_DIR/NAME),
             'Stage30 preprediction researcher approval absent/invalid')
    return c,p


def approve(root,runid):
    checked(root,runid,False)
    print('STAGE30 | US->KR frozen M0, support-only C layer, target labels already released in Stage25')
    for i,t in enumerate(LIMITS,1):print(i,t)
    need(ask_yes('是否在不改动美国模型、且严格保留C级医学限制下执行 Stage30 直接迁移？'),
         'Researcher declined Stage30 M0')
    putj(approval_path(root,runid),{'stage':STAGE,'run_id':runid,'decision':'yes',
         'approved_utc':utc(),'plan_sha256':sha(plan_path(root,runid)),
         'code_sha256':sha(root/CODE_DIR/NAME),'local_yes_no_only':True,
         'approved_before_stage30_model_predictions':True,
         'not_before_stage25_project_label_access':True,'medical_grade':GRADE})
    print('[STAGE30_M0_APPROVED_BEFORE_STAGE30_PREDICTIONS]',runid)


def import_source(path,alias):
    sp=importlib.util.spec_from_file_location(alias,path)
    need(sp is not None and sp.loader is not None,'Unable to import signed US source '+str(path))
    m=importlib.util.module_from_spec(sp);sys.modules[alias]=m;sp.loader.exec_module(m)
    return m


def clean_ids(s):
    v=s.astype(str).str.strip()
    need(v.ne('').all() and not v.isin(['nan','None','<NA>']).any(),'Missing/invalid individual IDs')
    return v


def positive_weights(s):
    w=pd.to_numeric(s,errors='coerce').to_numpy(float)
    need(len(w)>0 and np.isfinite(w).all() and np.all(w>0),'Invalid KR2024 official design weights')
    return w


def load_features(c):
    """NO LABEL COLUMNS accessed in this function; predictions always precede target labels."""
    feat=INFO_FEATURES['I10']
    required=['period','participant_id','survey_stratum_key','survey_psu_key','evaluation_weight','F4']+feat
    d=pd.read_parquet(c['stage25']['clinical'],columns=required)
    d=d.loc[pd.to_numeric(d['F4'],errors='coerce').eq(1),:].copy()
    need(len(d)==int(c['stage25']['denom_obj']['f4_n']),
         'F4 selection size does not match signed Stage25 controlled-release denominator')
    d['period']=clean_ids(d.period);d['participant_id']=clean_ids(d.participant_id)
    need(d.period.str.contains('2024',regex=False).all() and d.period.nunique()==1,
         'Unexpected Korea target survey period')
    for f in ('survey_stratum_key','survey_psu_key'):
        need(d[f].notna().all(),'Missing KR2024 design labels '+f)
        d[f]=clean_ids(d[f])
    need(not d[KEYS].duplicated().any(),'Duplicated F4 participant identifiers')
    positive_weights(d.evaluation_weight)
    need(d[feat].notna().all().all(),'Signed F4 I10 common cohort cannot have missing inputs')
    for f in feat:
        x=pd.to_numeric(d[f],errors='coerce').to_numpy(float)
        need(np.isfinite(x).all(),'Non-numeric or infinite frozen Korean input: '+f)
    for f in ('I5_female','I5_current_smoker','I7_hypertension_history'):
        need(set(d[f].astype(int).unique()).issubset({0,1}),'Binary code changed: '+f)
    need(set(d['I7_education_3level'].astype(int).unique()).issubset({1,2,3}),
         'Education 3-level code changed; Stage08/29 bridge needed')
    return d


def frozen_model_predictions(c, d):
    """Calls the ACTUAL signed Stage24.predict_reload with EXACT original Stage19 preprocessing."""
    m19=import_source(c['stage24']['code19'],'stage19_frozen_for_stage30')
    m24=import_source(c['stage24']['code24'],'stage24_frozen_for_stage30')
    probs={};replay={}
    for sid,info in STRATEGIES.items():
        md=c['stage24']['models'][sid];spec=md['spec']
        cols=INFO_FEATURES[info]
        passed=d[cols].copy()  # Do NOT provide Y, identifiers or evaluation weights to estimator
        p=m24.predict_reload(md['dir'],passed,m19,
          verify_hashes={k:sha(v) for k,v in md['files'].items() if k in ('Estimator.joblib','Model_Spec.json')})
        # Independent second calculation from a human-readable sealed coefficient record.
        pp=m24.reconstruct_preprocessor(spec,m19)
        z=pp.transform(passed)
        need(z.columns.tolist()==spec['feature_columns'],
             'Frozen transformed feature order differs from signed Model_Spec')
        mat=z.to_numpy(float)
        coef=np.asarray(spec['coefficients'],float).reshape(-1)
        intercept=float(spec['intercept'][0])
        logits=mat @ coef + intercept
        signed=1/(1+np.exp(-np.clip(logits,-700,700)))
        maxdiff=float(np.max(np.abs(np.asarray(p)-signed)))
        need(maxdiff<5e-12,'Stage24 joblib and signed coefficient predictions disagree '+sid+' '+str(maxdiff))
        probs[sid]=np.asarray(p,float)
        replay[sid]={'method_id':'M03','n':len(p),'model_sha256':sha(md['files']['Estimator.joblib']),
                     'spec_sha256':sha(md['files']['Model_Spec.json']),
                     'independent_spec_replay_max_abs_difference':maxdiff,
                     'no_retraining':True,'no_recalibration':True}
    return probs,replay


def labels_after_prediction(c,d):
    """Called ONLY after frozen US probabilities are produced (no model fitting)."""
    f=pd.read_parquet(c['stage25']['clinical'],columns=KEYS+[Y])
    f['period']=clean_ids(f.period);f['participant_id']=clean_ids(f.participant_id)
    need(not f[KEYS].duplicated().any(),'Duplicate Stage25 release outcomes')
    d=d.merge(f,on=KEYS,how='left',validate='one_to_one')
    y=pd.to_numeric(d[Y],errors='coerce').to_numpy(float)
    need(np.isfinite(y).all() and np.isin(y,[0,1]).all(),
         'Stage25 F4 observed outcome must be 0/1; NA cannot become zero')
    # Original Korean frozen predictions are an audited target identity/label reference.
    kr=pd.read_csv(c['stage25']['predictions'],compression='gzip',dtype={'period':str,'participant_id':str})
    kr['period']=clean_ids(kr.period);kr['participant_id']=clean_ids(kr.participant_id)
    need(not kr[KEYS].duplicated().any() and len(d)==len(kr),
         'Stage25 reference prediction count/IDs differ')
    need(set(map(tuple,d[KEYS].to_numpy()))==set(map(tuple,kr[KEYS].to_numpy())),
         'US->KR prediction evaluation F4 cohort differs from approved KR local strategy cohort')
    keep=KEYS+['evaluation_weight_25',Y,'p_S5_KR','p_S7_KR','p_S10_KR']
    kr=kr[keep]
    d=d.merge(kr,on=KEYS,how='left',validate='one_to_one',suffixes=('','_stage25'))
    need(np.array_equal(d[Y].to_numpy(int),d[Y+'_stage25'].to_numpy(int)),
         'F4 HbA1c labels changed vs independently audited Stage25 reference')
    d=d.drop(columns=[Y+'_stage25'])
    need(np.allclose(d.evaluation_weight.to_numpy(float),
       d.evaluation_weight_25.to_numpy(float),rtol=1e-12,atol=0),
       'F4 legal target weight changed from signed Stage25 local evaluation')
    for sid in ('S5_KR','S7_KR','S10_KR'):
        p=d['p_'+sid].to_numpy(float)
        need(np.isfinite(p).all() and np.all((p>=0)&(p<=1)),
             'Signed Korean local comparator probability changed: '+sid)
    return d


def weighted_auc(y,p,w):
    y=np.asarray(y,dtype=int);p=np.asarray(p,float);w=np.asarray(w,float)
    order=np.argsort(p,kind='mergesort')
    ys=y[order];ps=p[order];ws=w[order]
    pos=float(ws[ys==1].sum());neg=float(ws[ys==0].sum())
    need(pos>0 and neg>0,'AUROC requires both outcome classes')
    numerator=0.0;past_negative=0.0;i=0
    while i<len(ps):
        j=i+1
        while j<len(ps) and ps[j]==ps[i]:j+=1
        group_pos=float(ws[i:j][ys[i:j]==1].sum())
        group_neg=float(ws[i:j][ys[i:j]==0].sum())
        numerator+=group_pos*(past_negative+0.5*group_neg)
        past_negative+=group_neg;i=j
    return float(numerator/(pos*neg))


def calibration(y,p,w):
    """Weighted descriptive CITL offset and logistic recalibration slope; does NOT modify p."""
    from scipy.optimize import brentq, minimize
    from scipy.special import expit
    y=np.asarray(y,float);w=np.asarray(w,float)
    p=np.clip(np.asarray(p,float),1e-10,1-1e-10)
    x=np.log(p/(1-p));ww=w/w.mean()
    alpha=float(brentq(lambda a: float(np.sum(ww*(y-expit(a+x)))), -50,50))
    def nll_grad(b):
        zz=b[0]+b[1]*x
        value=np.sum(ww*(np.logaddexp(0,zz)-y*zz))
        grad=np.array([np.sum(ww*(expit(zz)-y)),
                       np.sum(ww*(expit(zz)-y)*x)])
        return float(value),grad
    fit=minimize(nll_grad,np.array([alpha,1.]),jac=True,method='BFGS',
                 options={'gtol':1e-7,'maxiter':2000})
    need(np.all(np.isfinite(fit.x)) and np.linalg.norm(nll_grad(fit.x)[1])<1e-3,
         'Unable to estimate weighted descriptive calibration intercept/slope')
    return {'calibration_in_the_large_offset_intercept':alpha,
            'calibration_logistic_intercept':float(fit.x[0]),
            'calibration_logistic_slope':float(fit.x[1]),
            'probability_clipped_only_for_calibration_diagnostics':True}


def metric_points(d):
    y=d[Y].to_numpy(int);w=positive_weights(d.evaluation_weight)
    summary={'stage':STAGE,'analysis':'US_TO_KR_M0_C_SUPPORT_ONLY',
             'n':int(len(d)),'cases':int(y.sum()),
             'weight_sum':float(w.sum()),'weighted_prevalence':float(np.average(y,weights=w)),
             'strategies':{},'paired_US_strategy_contrasts':{}}
    loss={}
    for sid in STRATEGIES:
        p=d['p_'+sid].to_numpy(float)
        need(np.isfinite(p).all() and np.all((p>=0)&(p<=1)),
             'Invalid or nonprobability Stage24 model prediction: '+sid)
        loss[sid]=(y-p)**2
        summary['strategies'][sid]={
           'brier':float(np.average(loss[sid],weights=w)),
           'auroc':weighted_auc(y,p,w),
           'weighted_observed_over_expected':float(np.average(y,weights=w)/np.average(p,weights=w)),
           'weighted_prediction_mean':float(np.average(p,weights=w)),
           **calibration(y,p,w)}
    for name,a,b in [('delta5_to_7','S5_US','S7_US'),('delta7_to_10','S7_US','S10_US'),
                     ('delta5_to_10','S5_US','S10_US')]:
        summary['paired_US_strategy_contrasts'][name]=float(np.average(loss[a]-loss[b],weights=w))
    total=summary['paired_US_strategy_contrasts']
    need(np.isclose(total['delta5_to_10'],total['delta5_to_7']+total['delta7_to_10'],rtol=0,atol=1e-12),
         'Same-target US three-strategy paired Brier difference is not additive')
    return summary


def full_design_domain(c,d):
    """Full legal survey frame + F4 domain, not iid-only F4 resampling."""
    f=pd.read_parquet(c['stage25']['full'],columns=KEYS+[
        'survey_stratum_key','survey_psu_key','evaluation_weight'])
    for key in KEYS:f[key]=clean_ids(f[key])
    need(not f[KEYS].duplicated().any(),'Stage25 full survey design has duplicate IDs')
    for key in ('survey_stratum_key','survey_psu_key'):
        need(f[key].notna().all(),'Stage25 full survey frame design key missing')
        f[key]=clean_ids(f[key])
    f['w']=pd.to_numeric(f.evaluation_weight,errors='coerce')
    f=f.loc[np.isfinite(f.w)&(f.w>0)].copy()
    need(len(f)>len(d),'Full valid design cannot equal F4 domain')
    merged=f.merge(d[KEYS+['evaluation_weight','survey_stratum_key','survey_psu_key']],
                   on=KEYS,how='left',validate='one_to_one',indicator=True,suffixes=('_full','_f4'))
    in_f4=merged['_merge'].eq('both')
    need(int(in_f4.sum())==len(d),'Some approved 2024 F4 respondents absent in full design')
    need(np.allclose(merged.loc[in_f4,'w'],merged.loc[in_f4,'evaluation_weight_f4'],rtol=1e-12,atol=0),
         'Full-frame vs F4 legal weights differ')
    for col in ('survey_stratum_key','survey_psu_key'):
        need((merged.loc[in_f4,col+'_full']==merged.loc[in_f4,col+'_f4']).all(),
             'Stage25 survey design label changed in Stage30: '+col)
    strata=f.groupby('survey_stratum_key',dropna=False)['survey_psu_key'].nunique()
    need((strata>=2).all() and len(strata)>1,'Full frame has singleton survey strata; use Stage09-authorized policy')
    out=f[KEYS+['survey_stratum_key','survey_psu_key','w']].copy()
    out=out.rename(columns={'survey_stratum_key':'strata','survey_psu_key':'psu'})
    out['F4']=0
    for col in ('y','p5','p7','p10','l5','l7','l10','d57','d710','d510'):
        out[col]=np.nan
    keys=pd.MultiIndex.from_frame(out[KEYS]);ix=pd.MultiIndex.from_frame(d[KEYS]);pos=keys.get_indexer(ix)
    need(np.all(pos>=0),'F4 respondent not alignable to full design')
    rows=out.index[pos]
    y=d[Y].to_numpy(int)
    out.loc[rows,'F4']=1;out.loc[rows,'y']=y
    for n in (5,7,10):
        p=d[f'p_S{n}_US'].to_numpy(float)
        out.loc[rows,'p'+str(n)]=p
        out.loc[rows,'l'+str(n)]=(y-p)**2
    for name,a,b in (('d57',5,7),('d710',7,10),('d510',5,10)):
        out.loc[rows,name]=((y-d[f'p_S{a}_US'].to_numpy(float))**2-
                             (y-d[f'p_S{b}_US'].to_numpy(float))**2)
    return out,{'full_positive_weight_frame_n':len(out),
                'f4_n':len(d),'full_strata_n':int(len(strata)),
                'full_psu_n':int(f[['survey_stratum_key','survey_psu_key']].drop_duplicates().shape[0]),
                'F4_domain_variance':'FULL_2024_DESIGN_SURVEY_SUBSET_F4',
                'kr_weight':'evaluation_weight / KNHANES2024 wt_itvex'}


def output_files(root,runid):
    d=run_dir(root,runid)
    return {
       'predictions':d/'US_to_KR_M0_Frozen_Predictions.csv.gz',
       'paired':d/'Stage32_US_to_KR_Target_Paired_Input.csv.gz',
       'full':d/'KR2024_US_to_KR_M0_Full_Design_For_R.csv.gz',
       'point':d/'Prediction_and_Performance.json',
       'rmetrics':d/'R_Design_Metrics.csv',
       'rlog':d/'R_Survey_Console.log',
       'replay':d/'Stage24_Model_Reload_Checks.json',
       'frame':d/'Design_Frame_Audit.json',
       'medical':d/'Stage30_Medical_Eligibility.json',
    }


def run(root,runid):
    c,plan=checked(root,runid,True)
    out=run_dir(root,runid)
    need(not out.exists(),'Stage30 result directory exists: never overwrite/re-run, audit or create new prospective run instead')
    out.mkdir(parents=True,exist_ok=False)
    try:
        d=load_features(c)
        print('[STAGE30_LABEL_FREE_FEATURES_LOADED]',len(d),flush=True)
        predictions,replay=frozen_model_predictions(c,d)
        for sid,p in predictions.items():d['p_'+sid]=p
        print('[STAGE30_US_FROZEN_MODELS_PREDICTED_NO_LABEL_ACCESS]',flush=True)
        d=labels_after_prediction(c,d)
        print('[STAGE30_CONTROLLED_STAGE25_LABEL_EVALUATION]',flush=True)
        point=metric_points(d)
        frame,frame_audit=full_design_domain(c,d)
        path=output_files(root,runid)
        base=['period','participant_id','survey_stratum_key','survey_psu_key','evaluation_weight',Y]
        us_cols=['p_'+x for x in STRATEGIES]
        kr_cols=['p_S5_KR','p_S7_KR','p_S10_KR']
        need(not d[base+us_cols+kr_cols].isna().any().any(),'Incomplete output predictions')
        d[base+us_cols].to_csv(path['predictions'],index=False,compression='gzip',float_format='%.17g')
        d[base+us_cols+kr_cols].to_csv(path['paired'],index=False,compression='gzip',float_format='%.17g')
        frame.to_csv(path['full'],index=False,compression='gzip',float_format='%.17g')
        putj(path['point'],point)
        putj(path['replay'],replay)
        putj(path['frame'],frame_audit)
        putj(path['medical'],{
            'stage':STAGE,'run_id':runid,'source_stage29':c['stage29']['folder'].name,
            'grade':GRADE,'admission':'SUPPORT_ONLY_WITH_CAVEATS',
            'no_cross_country_measurement_equivalence_certification':True,
            'not_confirmatory':True,'M0_only':True,'M1_M2_not_fitted':True,'limitations':LIMITS})
        cmd=['Rscript','-e',R_SURVEY_CODE,str(path['full']),str(path['rmetrics'])]
        r=subprocess.run(cmd,capture_output=True,text=True,check=False)
        write_once(path['rlog'],('COMMAND: Rscript -e <embedded Stage30 design survey> <signed_input> <metric_output>\n'
            'EMBEDDED_R_SHA256='+R_IMPL_SHA256+'\n'
            'returncode='+str(r.returncode)+'\nSTDOUT\n'+r.stdout+'\nSTDERR\n'+r.stderr).encode('utf8'))
        need(r.returncode==0 and path['rmetrics'].is_file(),
             'R survey failed; full-frame design CI is mandatory. '+r.stderr[-1200:])
        check_r_metrics(point,path['rmetrics'])
        files={rel(root,p):sha(p) for p in path.values()}
        putj(out/'Stage30_Manifest.json',{
            'stage':STAGE,'run_id':runid,'status':'RUN_COMPLETE_AUDIT_PENDING',
            'clinical_status':GRADE,'source_sha256':plan['source_sha256'],
            'plan_sha256':sha(plan_path(root,runid)),
            'approval_sha256':sha(approval_path(root,runid)),
            'code_sha256':sha(root/CODE_DIR/NAME),'R_impl_sha256':R_IMPL_SHA256,
            'outputs_sha256':files,'stage24_models_unchanged':True,
            'no_KR2024_training_or_recalibration':True,
            'KR2024_outcome_already_accessed_upstream_in_stage25':True,
            'source_models':list(STRATEGIES),'F4_n':len(d),
            'ready_for_stage32_35_38_after_independent_audit':False})
        print('[STAGE30_US_TO_KR_M0_RUN_COMPLETE_AUDIT_PENDING]',runid)
        print('[STAGE30_WEIGHTED_BRIER]',{s:point['strategies'][s]['brier'] for s in STRATEGIES})
        print('[STAGE30_DESIGN_R_SURVEY_PASS] Full design F4-domain CI; C-layer only')
    except Exception as e:
        f=out/'Stage30_Failure.json'
        if not f.exists():
            putj(f,{'stage':STAGE,'run_id':runid,'status':'FAILED_PRESERVED',
                    'error':repr(e),'traceback':traceback.format_exc(),
                    'target_labels_may_have_been_accessed':True,
                    'no_replay_or_overwrite_without_documented_amendment':True})
        print('[STAGE30_FAILURE_PRESERVED]',str(e),file=sys.stderr)
        raise


def check_r_metrics(point,path):
    data=pd.read_csv(path)
    need({'metric','estimate','se','df','lower95','upper95'}.issubset(data.columns),
         'R survey output missing required columns')
    m={str(r.metric):r for r in data.itertuples(index=False)}
    for n in (5,7,10):
        key='b'+str(n)
        need(key in m and math.isfinite(float(m[key].estimate)) and
             math.isfinite(float(m[key].se)) and
             math.isfinite(float(m[key].lower95)) and
             math.isfinite(float(m[key].upper95)) and
             abs(float(m[key].estimate)-point['strategies'][f'S{n}_US']['brier'])<1e-9,
             'R design Brier and Python point disagree: '+key)
    for name,key in [('delta5_to_7','d57'),('delta7_to_10','d710'),('delta5_to_10','d510')]:
        need(key in m and math.isfinite(float(m[key].estimate)) and
             math.isfinite(float(m[key].se)) and
             abs(float(m[key].estimate)-point['paired_US_strategy_contrasts'][name])<1e-9,
             'R design contrast and Python point disagree: '+key)
    return m


def audit(root,runid):
    c,p=checked(root,runid,True)
    out=run_dir(root,runid)
    mfile=out/'Stage30_Manifest.json';m=readj(mfile)
    need(m.get('run_id')==runid and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and
         m.get('source_sha256')==p['source_sha256'] and
         m.get('code_sha256')==sha(root/CODE_DIR/NAME) and
         m.get('R_impl_sha256')==R_IMPL_SHA256 and
         m.get('plan_sha256')==sha(plan_path(root,runid)) and
         m.get('approval_sha256')==sha(approval_path(root,runid)),
         'Stage30 result manifest provenance differs from signed original plan')
    for filename,digest in m.get('outputs_sha256',{}).items():
        f=root/filename
        need(f.is_file() and sha(f)==digest,'Stage30 output changed since run: '+filename)
    paths=output_files(root,runid)
    predictions=pd.read_csv(paths['predictions'],compression='gzip',dtype={'period':str,'participant_id':str})
    paired=pd.read_csv(paths['paired'],compression='gzip',dtype={'period':str,'participant_id':str})
    need(not predictions[KEYS].duplicated().any() and len(predictions)==len(paired)==int(m['F4_n']),
         'Saved F4 target prediction rows/identifiers invalid')
    need(predictions[KEYS].equals(paired[KEYS]),'Stage32 paired record order changed')
    for sid in STRATEGIES:
        col='p_'+sid
        need(np.array_equal(predictions[col].to_numpy(),paired[col].to_numpy()),
             'Stage32 companion model prediction changed '+sid)
    # Completely independent source reload & prediction replay, without retraining.
    d=load_features(c);new,_=frozen_model_predictions(c,d)
    d=labels_after_prediction(c,d)
    need(len(d)==len(predictions) and d[KEYS].reset_index(drop=True).equals(predictions[KEYS]),
         'Stage30 stored target order differs from independent source replay')
    for sid in STRATEGIES:
        need(np.max(np.abs(new[sid]-predictions['p_'+sid].to_numpy(float)))<1e-12,
             'Independently reloaded US frozen estimator disagrees with Stage30 saved probability '+sid)
        d['p_'+sid]=new[sid]
    point=metric_points(d)
    need(abs(float(point['weighted_prevalence'])-float(readj(paths['point'])['weighted_prevalence']))<1e-12,
         'KR weighted target prevalence differs')
    for sid in STRATEGIES:
        recorded=readj(paths['point'])['strategies'][sid]
        need(abs(point['strategies'][sid]['brier']-recorded['brier'])<1e-12 and
             abs(point['strategies'][sid]['auroc']-recorded['auroc'])<1e-12,
             'Independent Stage30 probability metrics differ '+sid)
    check_r_metrics(point,paths['rmetrics'])
    # Verify domain frame can be recreated exactly in its numerical metric columns.
    frame,a=full_design_domain(c,d)
    stored=pd.read_csv(paths['full'],compression='gzip',dtype={'period':str,'participant_id':str})
    need(len(frame)==len(stored) and np.array_equal(frame.F4.to_numpy(int),stored.F4.to_numpy(int)),
         'Stage30 full frame F4 domain flags changed')
    for col in ('w','y','p5','p7','p10','l5','l7','l10','d57','d710','d510'):
        need(np.allclose(frame[col].to_numpy(float),stored[col].to_numpy(float),
             atol=1e-12,rtol=1e-12,equal_nan=True),
             'Independent full-frame survey domain replay differs '+col)
    payload={'stage':STAGE,'run_id':runid,'status':'INDEPENDENT_AUDIT_PASS',
             'manifest_sha256':sha(mfile),'medical_status':GRADE,
             'original_stage29_admission_preserved':True,
             'frozen_US_model_reload_all_three':'PASS',
             'model_spec_independent_probability_replay':'PASS',
             'same_KR2024_F4_people_labels_weights_as_stage25':'PASS',
             'full_survey_frame_F4_design_replay':'PASS',
             'R_python_Brier_crosscheck':'PASS',
             'no_recalibration_or_retraining':True}
    ap=audit_path(root,runid)
    if ap.exists():need(readj(ap)==payload,'Existing independent audit differs: refuse rewrite')
    else:putj(ap,payload)
    print('[STAGE30_INDEPENDENT_AUDIT_PASS] original US frozen M0; KR 2024 survey F4; C-support')
    return payload


def freeze(root,runid):
    aud=audit(root,runid)
    need(not freeze_path(root,runid).exists(),'Stage30 already scientifically frozen')
    point=readj(output_files(root,runid)['point'])
    print('Stage30 SCIENTIFIC REVIEW | US->KR direct M0, C SUPPORT ONLY')
    print('KR2024 F4 n:',point['n'],'weighted prevalence:',point['weighted_prevalence'])
    for s in STRATEGIES:
        print(s,'Brier',point['strategies'][s]['brier'],'AUROC',point['strategies'][s]['auroc'])
    print('Stage25 prior outcome release and Stage29 measurement uncertainties remain.')
    for i,text in enumerate(LIMITS,1):print(i,text)
    need(ask_yes('是否接受Stage30实际跨国M0结果，仅作为C层支持性分析，并科研冻结？'),
         'Researcher rejected Stage30 scientific freeze')
    putj(freeze_path(root,runid),{'stage':STAGE,'run_id':runid,'decision':'yes',
         'approved_at_utc':utc(),'medical_grade':GRADE,
         'manifest_sha256':sha(run_dir(root,runid)/'Stage30_Manifest.json'),
         'audit_sha256':sha(audit_path(root,runid)),
         'code_sha256':sha(root/CODE_DIR/NAME),
         'local_yes_no_not_cryptographic':True,'limitations':LIMITS,
         'stage32_35_38_ready_with_C_layer_limits':True})
    print('[STAGE30_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]',runid)


def verify_approved(root,runid):
    audit(root,runid)
    z=readj(freeze_path(root,runid))
    need(z.get('decision')=='yes' and z.get('run_id')==runid and z.get('medical_grade')==GRADE and
         z.get('manifest_sha256')==sha(run_dir(root,runid)/'Stage30_Manifest.json') and
         z.get('audit_sha256')==sha(audit_path(root,runid)) and
         z.get('code_sha256')==sha(root/CODE_DIR/NAME) and z.get('limitations')==LIMITS,
         'Stage30 approval did not bind to independently audited results')
    print('[VERIFIED_STAGE30_SCIENTIFIC_FREEZE_WITH_C_LAYER_LIMITS]',runid)


class Stage30Tests(unittest.TestCase):
    def test_weighted_auc(self):
        self.assertAlmostEqual(weighted_auc([0,1],[.1,.9],[1,1]),1.)
        self.assertAlmostEqual(weighted_auc([0,1],[.3,.3],[1,1]),.5)
        self.assertAlmostEqual(weighted_auc([0,1],[.9,.1],[1,1]),0.)

    def test_survey_weight_scale_invariance(self):
        y=np.array([0,0,1,1],float);p=np.array([.1,.2,.8,.9],float)
        w=np.array([2.,1.,3.,4.]);
        self.assertAlmostEqual(float(np.average((y-p)**2,weights=w)),
                               float(np.average((y-p)**2,weights=w*100)))

    def test_calibration_identity(self):
        p=np.array([.2,.3,.4,.6,.7,.8]);y=np.array([0,0,0,1,1,1]);w=np.ones(6)
        result=calibration(y,p,w)
        self.assertTrue(np.isfinite(result['calibration_logistic_slope']))

    def test_stage30_frozen_levels(self):
        self.assertEqual([len(INFO_FEATURES[v]) for v in STRATEGIES.values()],[5,7,10])
        self.assertEqual(set(STRATEGIES),{'S5_US','S7_US','S10_US'})

    def test_gate_does_not_promote(self):
        self.assertEqual(GRADE,'C_SUPPORT_ONLY_WITH_CAVEATS')
        self.assertIn('M0',LIMITS[0])

    def test_embedded_r_survey_preserves_full_design_domain(self):
        self.assertIn('svydesign(ids=~psu',R_SURVEY_CODE)
        self.assertIn('subset(full,F4==1)',R_SURVEY_CODE)
        self.assertEqual(len(R_IMPL_SHA256),64)

    def test_approval_requires_interactive_input(self):
        from unittest.mock import patch
        with patch('builtins.input',side_effect=EOFError):
            with self.assertRaises(RuntimeError):ask_yes('test')


def selftest():
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Stage30Tests))
    need(result.wasSuccessful(),'Stage30 synthetic tests failed')
    print('[STAGE30_SELFTEST_PASS] No real KR2024 or US data/model accessed')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project-root',default='.',help='Existing HbA1c_Information_Algorithm_Study root')
    ap.add_argument('--mode',required=True,choices=[
        'selftest','inspect','preflight','prepare','approve','run','audit','freeze','verify-approved'])
    ap.add_argument('--run-id',help='Exact Stage30_YYYYMMDDTHHMMSS_xxxxxxZ from --mode prepare')
    args=ap.parse_args();root=Path(args.project_root).resolve()
    try:
        if args.mode=='selftest':return selftest()
        if args.mode=='inspect':return inspect(root)
        if args.mode=='preflight':return preflight(root)
        if args.mode=='prepare':return prepare(root)
        need(args.run_id is not None,'--run-id required in '+args.mode)
        if args.mode=='approve':approve(root,args.run_id)
        elif args.mode=='run':run(root,args.run_id)
        elif args.mode=='audit':audit(root,args.run_id)
        elif args.mode=='freeze':freeze(root,args.run_id)
        elif args.mode=='verify-approved':verify_approved(root,args.run_id)
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        raise SystemExit(2) from exc


if __name__=='__main__':main()
