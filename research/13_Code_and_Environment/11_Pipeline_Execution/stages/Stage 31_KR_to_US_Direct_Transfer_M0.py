#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage31 | Korea -> US direct M0 transport, C-layer supportive only.

Single-source executable for the existing HbA1c project. No re-training,
parameter tuning, target-based model selection or recalibration. Frozen Stage17
S5_KR(M29 AutoGluon), S7_KR(M24 pytabkit), S10_KR(M29 AutoGluon) are applied
to the EXACT Stage28 NHANES2021-23 independently audited 4,572-person cohort.

CLI: --mode selftest|inspect|preflight|prepare|approve|run|audit|freeze|verify-approved

Unlike Stage17, this script DOES NOT execute the mutable active Stage17 source.
It reads signed descriptor/fit metadata and loads audited model bundles only.
It uses the original Stage12 preprocessing class (for the serialized objects).

Survey CIs: embedded R survey module, full positive-WTPH2YR original design
frame and 4,572-person F4 subset; never iid-resample domain in isolation.

Read-only until prepare. The project already accessed 2021-23 target outcomes
at Stage28; the Stage31 approval precedes only Stage31's new target predictions.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import traceback
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

STAGE = 'Stage31'
NAME = 'Stage 31_KR_to_US_Direct_Transfer_M0.py'
CODE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
RESULTS = Path('07_Statistical_Results/Stage31')
QC = Path('14_Quality_Control_and_Audit/Stage31')
S17 = 'Stage17_20261117T114840580832Z'
S28 = 'Stage28_20261119T081933_755689Z'
S29 = 'Stage29_20261119T124845_152538Z'
S17_BASE = Path('05_Modeling_and_Validation/01_Korea_Experiments') / S17
S28_BASE = Path('07_Statistical_Results/Stage28') / S28
S29_BASE = Path('07_Statistical_Results/Stage29') / S29
GRADE = 'C_SUPPORT_ONLY_WITH_CAVEATS'
Y = 'Y_HbA1c_ge_5p7_candidate'
KEYS = ['period', 'participant_id']
PERIOD = '2021-2023'  # Canonical representation in Stage28 signed prediction file
ALIASES = {'2021-2023', '2021_2023'}  # ONLY two explicitly signed Stage29 aliases
RUN_PATTERN = re.compile(r'^Stage31_\d{8}T\d{6}_\d{6}Z$')
STRATEGIES = {'S5_KR':('I5','M29'), 'S7_KR':('I7','M24'), 'S10_KR':('I10','M29')}
FEATURES = ['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm',
            'I5_current_smoker','I7_education_3level','I7_hypertension_history',
            'I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
INFO_FEATURES = {'I5':FEATURES[:5],'I7':FEATURES[:7],'I10':FEATURES[:10]}
STAGE12_CODE = 'Stage 12_Korea_Foldwise_Preprocessing_and_30_Algorithm_Registry.py'
STAGE28_CODE = 'Stage 28_US2021_2023_Temporal_Validation.py'
STAGE29_CODE = 'Stage 29_Cross_National_Measurement_and_Overlap_Eligibility.py'
# This is a measured fingerprint of Stage12 shipped in the actual interface ZIP.
# It pins executable transformer source used to deserialize Stage17 joblib objects.
STAGE12_SOURCE_SHA256 = '03ffad69d8dc437ee227b22a51eaa8fdf186d742d0584245e77af819d965dc76'
LIMITS = [
 'M0 only. Use exactly the signed Stage17 S5_KR(M29), S7_KR(M24), S10_KR(M29) native probabilities; no fitting, tuning, updates, recalibration or winner re-selection.',
 'Stage29 permits KR->US transport ONLY as C_SUPPORT_ONLY_WITH_CAVEATS. Shared column names/overlap do not prove clinical measurement equivalence.',
 'Stage28 US2021-2023 target labels were already accessed upstream. Stage31 approval is prospective to its own predictions, not first project-wide label access.',
 'M29 AutoGluon and M24 pytabkit are deserialized using frozen model/preprocessor bytes; do not substitute US-specific or Korean-target-fitted transformations.',
 'Stage17 M29 passed sample weights to heterogeneous backends but internal consumption was not fully verified; NeuralNetTorch can ignore weights. Stage17 M24 was unweighted.',
 'Use Stage28 WTPH2YR laboratory/phlebotomy weights, survey strata and PSU; never use Korean interview weights or pool absolute US/KR weights.',
 'US2021-2023 released 6309-row clinical frame is NOT F4. F4 is exactly the 4572 unique Stage28 frozen prediction IDs, with 2021_2023 / 2021-2023 strict alias reconciliation.',
 'Use the original Stage28 full positive-weight survey frame and its F4 domain for design-based uncertainty. Do not invent AUROC/calibration confidence intervals.',
 'Stage28 2021-2023 HbA1c instrument and pandemic-period limitations remain. Imported predictions are descriptive, not diagnostic, causal or confirmatory.',
 'Only Stage32 can formally compare local US and imported KR models on exactly the same F4 participants and weights; Stage35 handles Top-K/DCA.',
 'No M1/M2 updating: Stage33 must use separate approved update cohorts; never train/update on this Stage28 evaluation cohort.',
 'Local yes/no is a logged researcher declaration, not cryptographic identity authentication.',
]

R_SURVEY_CODE = r'''
args <- commandArgs(trailingOnly=TRUE)
if (length(args)!=2) stop("Expected <full_survey_domain.csv.gz> <metrics.csv>")
if (!requireNamespace("survey",quietly=TRUE)) stop("R survey package missing")
suppressPackageStartupMessages(library(survey))
options(survey.lonely.psu="fail",survey.adjust.domain.lonely=FALSE)
d <- read.csv(args[[1]],stringsAsFactors=FALSE,check.names=FALSE)
required <- c("period","participant_id","strata","psu","w","F4","y", "l5","l7","l10","d57","d710","d510")
if (!all(required %in% names(d))) stop("Survey domain missing required fields")
if (anyDuplicated(d[c("period","participant_id")])) stop("Duplicate original design ID")
if (anyNA(d$F4) || !all(d$F4 %in% c(0,1))) stop("Bad F4")
if (anyNA(d$w) || any(!is.finite(d$w)) || any(d$w<=0)) stop("Bad WTPH2YR weights")
if (sum(d$F4==1)!=4572) stop("Stage28 frozen F4 n is not 4572")
if (anyNA(d$y[d$F4==1]) || !all(d$y[d$F4==1] %in% c(0,1))) stop("Invalid US F4 outcome")
for (k in c("l5","l7","l10","d57","d710","d510")) {
 if (anyNA(d[[k]][d$F4==1]) || !all(is.finite(d[[k]][d$F4==1]))) stop(paste("Bad domain loss",k))
}
stratum.psu <- tapply(d$psu,d$strata,function(z)length(unique(z)))
if (length(stratum.psu)<2 || any(stratum.psu<2)) stop("Singleton PSU stratum in FULL frame")
full <- svydesign(ids=~psu,strata=~strata,weights=~w,nest=TRUE,data=d)
sub <- subset(full,F4==1)
df <- as.numeric(degf(full))
if (!is.finite(df) || df<=0) stop("Invalid full-survey design degrees of freedom")
names.list <- c(b5="l5",b7="l7",b10="l10",d57="d57",d710="d710",d510="d510")
rows <- list()
for (key in names(names.list)) {
 est <- svymean(as.formula(paste0("~",names.list[[key]])),sub,na.rm=FALSE)
 v <- as.numeric(coef(est)[[1]])
 se <- as.numeric(SE(est)[[1]])
 if (!is.finite(v) || !is.finite(se)) stop(paste("Nonfinite estimate/SE",key))
 crit <- qt(.975,df)
 rows[[key]] <- data.frame(metric=key,estimate=v,se=se,df=df,
                          lower95=v-crit*se,upper95=v+crit*se,
                          inference="FULL_2021_2023_DESIGN_F4_DOMAIN_T_CRITICAL")
}
ans <- do.call(rbind,rows)
if (abs(ans$estimate[ans$metric=="d510"]-(ans$estimate[ans$metric=="d57"]+ans$estimate[ans$metric=="d710"]))>1e-11) stop("Brier delta not additive")
write.csv(ans,args[[2]],row.names=FALSE,na="")
cat("[STAGE31_R_FULL_FRAME_F4_DOMAIN_PASS] full_n=",nrow(d)," f4=",sum(d$F4==1)," df=",df,"\n",sep="")
'''
R_SHA = hashlib.sha256(R_SURVEY_CODE.encode('utf-8')).hexdigest()


def need(cond,message):
    if not bool(cond):
        raise RuntimeError('[STAGE31_BLOCK] '+str(message))


def stamp(): return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def now(): return datetime.now(timezone.utc).isoformat()


def sha(file):
    h=hashlib.sha256()
    with Path(file).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()


def jbytes(data):
    return (json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False,default=str)+'\n').encode('utf-8')


def put(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(data)


def putj(path,data):put(path,jbytes(data))


def readj(path):
    path=Path(path);need(path.is_file(),'Required JSON not found: '+str(path))
    x=json.loads(path.read_text(encoding='utf-8-sig'))
    need(isinstance(x,dict),'Expected JSON dictionary: '+str(path))
    return x


def rel(root,path):
    path=Path(path).resolve();root=root.resolve()
    need(path.is_relative_to(root),'Unexpected path outside project: '+str(path))
    return path.relative_to(root).as_posix()


def root_from_code():
    p=Path(__file__).resolve()
    for d in p.parents:
        if (d/CODE/NAME).resolve()==p and (d/'07_Statistical_Results').is_dir():return d
    raise RuntimeError('[STAGE31_BLOCK] Place single file in project stages/ with exact filename')


def active(root):
    p=root/CODE/NAME
    need(p.resolve()==Path(__file__).resolve(),'Must run active stages/ Stage31 source')
    scripts=list((root/CODE).glob('Stage 31*.py'))+list((root/CODE).glob('Stage31*.py'))
    need(len(scripts)==1 and scripts[0].resolve()==p.resolve(),'Multiple Stage31 scripts in active stages/')
    return p


def run_dir(root,runid):
    need(bool(RUN_PATTERN.fullmatch(runid or '')),'Invalid Stage31 RUN_ID')
    return root/RESULTS/runid

def plan_path(root,runid):return root/QC/'Contracts'/runid/'Stage31_PrePrediction_Analysis_Plan.json'
def approval_path(root,runid):return root/QC/'Approvals'/runid/'Stage31_PrePrediction_Approval.json'
def audit_path(root,runid):return root/QC/'Independent_Audits'/runid/'Stage31_Independent_Audit.json'
def freeze_path(root,runid):return root/QC/'Scientific_Freeze'/runid/'Stage31_Scientific_Freeze_APPROVED.json'


def prompt_yes(text):
    try:a=input(text+' 输入 yes/no：').strip().lower()
    except EOFError as e:raise RuntimeError('[STAGE31_BLOCK] Interactive approval required') from e
    need(a in ('yes','no'),'Only yes/no permitted')
    return a=='yes'


def manifest_file(root,manifest,filename,key='outputs_sha256'):
    expected=manifest.get(key,{}).get(rel(root,filename))
    need(isinstance(expected,str) and len(expected)==64 and filename.is_file(),
         'Missing frozen output / signed hash: '+str(filename))
    need(sha(filename)==expected,'Frozen output SHA-256 mismatch: '+str(filename))


def freeze_stage17(root):
    base=root/S17_BASE
    mfile=base/'Freeze_Manifest.json'
    m=readj(mfile)
    approved_dir=root/'14_Quality_Control_and_Audit/Stage17/Approvals/Scientific_Freeze'/S17
    approvals=list(approved_dir.glob('Stage17_Scientific_Freeze_APPROVED_*.json'))
    need(len(approvals)==1,'Stage17 unique scientific freeze missing')
    af=approvals[0];a=readj(af)
    need(m.get('run_id')==a.get('run_id')==S17 and
         m.get('status')=='RESULT_BYTES_SEALED_AWAIT_INDEPENDENT_AUDIT_AND_SCIENTIFIC_FREEZE' and
         m.get('KR2024_accessed') is False and a.get('KR2024_accessed') is False and
         a.get('status')=='STAGE17_SCIENTIFIC_FREEZE_APPROVED_WITH_LIMITATIONS' and
         a.get('run_manifest_sha256')==sha(mfile) and
         m.get('source_code_sha256')==a.get('stage17_code_sha256') and
         set(a.get('frozen_champion_models',[]))==set(STRATEGIES) and
         a.get('known_weight_limitations_retained') is True,
         'Stage17 frozen model scientific chain incorrect')
    audit_base=root/'14_Quality_Control_and_Audit/Stage17/Independent_Audits'/S17
    matched=[p for p in audit_base.glob('Audit_*/Stage17_Independent_Audit_Result.json')
             if sha(p)==a.get('independent_audit_sha256')]
    need(len(matched)==1,'Signed Stage17 independent audit cannot be located')
    audit=matched[0]
    av=readj(audit)
    need(av.get('run_id')==S17 and av.get('status')=='STAGE17_INDEPENDENT_SIX_MODEL_RELOAD_AUDIT_PASS' and
         av.get('stage17_run_manifest_sha256')==sha(mfile) and av.get('n_models')==6,
         'Stage17 independent audit is not the signed six-model replay')
    integrity=audit.parent/'Stage17_Independent_Audit_Integrity.json'
    integrity_obj=readj(integrity)
    need(integrity_obj.get('result_sha256')==sha(audit) and
         integrity_obj.get('stage17_run_manifest_sha256')==sha(mfile),
         'Stage17 independent audit integrity missing')
    registry=base/'KR_Frozen_S5_S7_S10.json'
    manifest_file(root,m,registry,'files_sha256')
    reg=readj(registry)
    need(reg.get('run_id')==S17 and reg.get('probability_calibration')=='NONE_AS_PREDECLARED' and
         set(reg.get('frozen_winners',{}))==set(STRATEGIES),'Stage17 champion registry differs')
    models={}
    for sid,(information,method) in STRATEGIES.items():
        meta=base/'Models'/sid
        sig=reg['frozen_winners'][sid]
        need(sig.get('method_id')==method and sig.get('information_set')==information and
             sig.get('model_dir')=='Models/'+sid,'Frozen Stage17 champion mismatch: '+sid)
        for f in ('Model_Descriptor.json','Fit_Complete.json','fitted_preprocessor.joblib'):
            manifest_file(root,m,meta/f,'files_sha256')
        descriptor=readj(meta/'Model_Descriptor.json')
        fit=readj(meta/'Fit_Complete.json')
        need(descriptor.get('algorithm')==fit.get('method_id')==method and
             fit.get('information_set')==information and fit.get('role')=='CHAMPION' and
             fit.get('task_id')==sid and fit.get('calibration')=='NONE_PREDICT_PROBA' and
             fit.get('development_pool_n')==8243 and fit.get('event_n')==2058 and
             fit.get('holdout_KR2024_accessed') is False,
             'Stage17 model method/source cohort is inconsistent: '+sid)
        need(descriptor.get('prediction_contract')=='RAW_PROBABILITY_NO_EXTRA_STAGE17_CALIBRATION',
             'Stage17 model native probability contract altered: '+sid)
        if method=='M29':
            need(descriptor.get('kind')=='autogluon' and descriptor.get('predictor_path')=='autogluon',
                 'M29 AutoGluon descriptor changed')
            need(fit.get('backend_versions',{}).get('autogluon.tabular')=='1.6.3' and
                 fit.get('weight_policy')=='WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED',
                 'M29 backend and unverified weight limitation must remain')
        else:
            need(descriptor.get('kind')=='pytabkit' and descriptor.get('estimator_path')=='fitted_estimator.joblib' and
                 fit.get('weight_policy')=='UNWEIGHTED_EXPLICIT',
                 'M24 pytabkit backend / training weight policy changed')
        # Verify all model-bundle bytes for the active frozen champions, not just a directory name.
        prefix=rel(root,meta)+'/'
        expected={k:v for k,v in m['files_sha256'].items() if k.startswith(prefix)}
        actual={rel(root,p) for p in meta.rglob('*') if p.is_file()}
        need(set(expected)==actual,'Added/missing file in signed champion bundle: '+sid)
        for item,digest in expected.items():
            need(sha(root/item)==digest,'Stage17 frozen champion model file altered: '+item)
        models[sid]={'folder':meta,'descriptor':descriptor,'fit':fit,
                     'asset_hashes':dict(sorted(expected.items()))}
    # Source drift is DISCLOSED, not misrepresented: this script does not execute it.
    live=root/CODE/'Stage 17_Korea_Champion_and_Bridge_Full_Refit.py'
    code_drift=(not live.is_file() or sha(live)!=m.get('source_code_sha256'))
    stage12=root/CODE/STAGE12_CODE
    need(stage12.is_file() and sha(stage12)==STAGE12_SOURCE_SHA256,
         'Stage12 transformer source changed from reviewed Stage31 interface snapshot')
    for sid,(info,method) in STRATEGIES.items():
        code_file=root/CODE/f'Stage { {"I5":13,"I7":14,"I10":15}[info]}_Korea_{info}_30_Algorithm_Development.py'
        need(code_file.is_file() and sha(code_file)==models[sid]['fit'].get('model_source_sha256'),
             'Stage17 fit method original source no longer matches: '+sid)
    return {'base':base,'manifest':mfile,'freeze':af,'audit':audit,'integrity':integrity,
            'registry':registry,'models':models,'stage12':stage12,
            'active_stage17_source_sha256_drift':code_drift,
            'freeze_source_sha256':m.get('source_code_sha256')}


def freeze_stage28(root):
    base=root/S28_BASE
    mf=base/'Stage28_Manifest.json';m=readj(mf)
    ap=root/'14_Quality_Control_and_Audit/Stage28/Approvals'/S28/'Stage28_PreOutcome_Approval.json'
    au=root/'14_Quality_Control_and_Audit/Stage28/Independent_Audits'/S28/'Stage28_Independent_Audit.json'
    fr=root/'14_Quality_Control_and_Audit/Stage28/Scientific_Freeze'/S28/'Stage28_Scientific_Freeze_APPROVED.json'
    plan=root/'14_Quality_Control_and_Audit/Stage28/Contracts'/S28/'Stage28_Prospective_Validation_Plan.json'
    a=readj(ap);u=readj(au);z=readj(fr);p=readj(plan)
    need(m.get('run_id')==S28 and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and
         m.get('n')==4572 and m.get('event_n')==1431 and m.get('special_weight')=='WTPH2YR' and
         m.get('never_retrained') is True and
         a.get('decision')=='yes' and m.get('approval_sha256')==sha(ap) and
         m.get('plan_sha256')==sha(plan) and z.get('decision')=='yes' and
         z.get('manifest_sha256')==sha(mf) and z.get('audit_sha256')==sha(au) and
         z.get('code_sha256')==m.get('code_sha256') and
         p.get('later_stage31_use','').startswith('KR_TO_US_INDEPENDENT_M0_TARGET_ONLY'),
         'Stage28 audited, independent target or science freeze invalid')
    need(u.get('status')=='INDEPENDENT_AUDIT_PASS' and u.get('manifest_sha256')==sha(mf),
         'Stage28 independent audit not bound to signed results')
    code=root/CODE/STAGE28_CODE
    need(sha(code)==m.get('code_sha256'),'Stage28 active code changed after frozen results')
    clinical=base/'Controlled_Release/Stage28_US2021_2023_Clinical_With_Frozen_Y.parquet'
    full=base/'Controlled_Release/Stage28_US2021_2023_Original_Design_Frame.parquet'
    pred=base/'US2021_2023_Frozen_Predictions.csv.gz'
    denom=base/'Controlled_Release/Stage28_Release_Denominator_Manifest.json'
    source_info=base/'Stage28_Measurement_Eligibility.json'
    for file in (clinical,full,pred,denom,source_info):manifest_file(root,m,file)
    d=readj(denom);me=readj(source_info)
    need(d.get('F4_n')==4572 and d.get('F4_events')==1431 and
         d.get('official_lab_weight')=='WTPH2YR' and
         me.get('status')=='ELIGIBLE_WITH_MEASUREMENT_AND_WEIGHT_LIMITS' and
         me.get('evaluation_only_weight_source')=='GHB_L.xpt',
         'Stage28 signed denominators or evaluation weight differ')
    return {'folder':base,'manifest':mf,'approval':ap,'audit':au,'freeze':fr,'plan':plan,
            'clinical':clinical,'full':full,'predictions':pred,'denominator':denom,
            'measurement':source_info,'denom_obj':d,'manifest_obj':m}


def freeze_stage29(root,us_n):
    base=root/S29_BASE
    mf=base/'Stage29_Manifest.json';m=readj(mf)
    ap=root/'14_Quality_Control_and_Audit/Stage29/Approvals'/S29/'Stage29_Eligibility_Approval.json'
    au=root/'14_Quality_Control_and_Audit/Stage29/Independent_Audits'/S29/'Stage29_Independent_Audit.json'
    fr=root/'14_Quality_Control_and_Audit/Stage29/Scientific_Freeze'/S29/'Stage29_Scientific_Freeze_APPROVED.json'
    plan=root/'14_Quality_Control_and_Audit/Stage29/Contracts'/S29/'Stage29_Prospective_Eligibility_Plan.json'
    el=base/'Cross_National_Eligibility.json'
    ov=base/'Overlap_Analysis.json'
    a=readj(ap);u=readj(au);z=readj(fr);p=readj(plan);e=readj(el)
    need(m.get('run_id')==S29 and m.get('medical_grade')==GRADE and
         m.get('zero_model_fitting') is True and m.get('zero_target_outcome_access') is True and
         m.get('plan_sha256')==sha(plan) and a.get('decision')=='yes' and a.get('plan_sha256')==sha(plan) and
         u.get('status')=='INDEPENDENT_AUDIT_PASS' and u.get('manifest_sha256')==sha(mf) and
         z.get('decision')=='yes' and z.get('manifest_sha256')==sha(mf) and z.get('audit_sha256')==sha(au) and
         z.get('scientific_status')==GRADE and m.get('code_sha256')==sha(root/CODE/STAGE29_CODE),
         'Stage29 scientific approval, audit, C-grade or code lock invalid')
    need(m.get('input_sha256')==p.get('input_sha256'),
         'Stage29 prospectively frozen original input snapshot changed')
    for path,digest in m.get('output_sha256',{}).items():
        need((root/path).is_file() and sha(root/path)==digest,'Stage29 frozen output changed: '+path)
    direction=e.get('directional_eligibility',{}).get('KR_to_US_M0',{})
    need(e.get('status')=='SUPPORT_ONLY_WITH_CAVEATS' and
         direction.get('medical_admission')==GRADE and direction.get('unrestricted_transport_approved') is False and
         e.get('US_release_full_frame_is_not_F4') is True and
         set(e.get('US_period_keys_strict_aliases',[]))==ALIASES and
         int(e.get('sample_counts',{}).get('US2021_2023',{}).get('n',-1))==us_n,
         'KR->US Stage29 medical C gate or US cohort size incompatible')
    return {'manifest':mf,'approval':ap,'audit':au,'freeze':fr,'plan':plan,
            'eligibility':el,'overlap':ov,'eligibility_obj':e}


def schema(path):
    import pyarrow.parquet as pq
    return set(pq.ParquetFile(path).schema_arrow.names)


def stage28_original_design_columns(path):
    """Stage28's signed original design contract: survey period can be implicit.

    In the frozen Stage28.full_frame source, an absent period is explicitly
    assigned to PERIOD, while person ID, survey design and original legal
    evaluation weights are mandatory. Never infer any other missing field.
    """
    columns=schema(path)
    required={'participant_id','evaluation_weight','survey_stratum_key','survey_psu_key'}
    missing=required-columns
    need(not missing,
         'Stage28 original design frame is missing required signed fields '
         +str(sorted(missing))+'; available='+str(sorted(columns)))
    return columns


def load_stage28_original_design(path):
    """Read only signed design fields; preserve full frame, with fixed US cycle.

    Adds only the Stage28-authorized period constant when it was not stored;
    hashes and F4 survey weight/PSU/stratum concordance remain mandatory.
    """
    columns=stage28_original_design_columns(path)
    needed=['participant_id','evaluation_weight','survey_stratum_key','survey_psu_key']
    if 'period' in columns:needed=['period']+needed
    frame=pd.read_parquet(path,columns=needed)
    inferred='period' not in columns
    if inferred:
        frame.insert(0,'period',PERIOD)
    return canonical_keys(frame),inferred


def evidence(root):
    active(root)
    s17=freeze_stage17(root)
    s28=freeze_stage28(root)
    s29=freeze_stage29(root,int(s28['denom_obj']['F4_n']))
    expected=set(KEYS+FEATURES+['evaluation_weight','survey_stratum_key','survey_psu_key','I10_scoreable','in_clinical',Y])
    need(expected.issubset(schema(s28['clinical'])),'Stage28 controlled clinical release lacks required variables')
    full_design_columns=stage28_original_design_columns(s28['full'])
    if 'period' not in full_design_columns:
        print('[STAGE31_STAGE28_FULL_FRAME_PERIOD] Original signed Stage28 design has no period column; fixed US 2021-2023 cycle will be assigned exactly as in Stage28')
    # Stable signature for EVERYTHING the prospective contract relies on.
    source={'code':root/CODE/NAME,'stage17_manifest':s17['manifest'],
            'stage17_freeze':s17['freeze'],'stage17_audit':s17['audit'],
            'stage17_audit_integrity':s17['integrity'],'stage17_registry':s17['registry'],
            'stage12_source':s17['stage12'],
            'stage28_manifest':s28['manifest'],'stage28_approval':s28['approval'],
            'stage28_audit':s28['audit'],'stage28_freeze':s28['freeze'],
            'stage28_plan':s28['plan'],'stage28_clinical':s28['clinical'],
            'stage28_full_design':s28['full'],'stage28_predictions':s28['predictions'],
            'stage28_denominator':s28['denominator'],'stage28_measurement':s28['measurement'],
            'stage29_manifest':s29['manifest'],'stage29_approval':s29['approval'],
            'stage29_audit':s29['audit'],'stage29_freeze':s29['freeze'],
            'stage29_plan':s29['plan'],'stage29_eligibility':s29['eligibility'],
            'stage29_overlap':s29['overlap']}
    for sid,v in s17['models'].items():
        source['stage17_'+sid+'_descriptor']=v['folder']/'Model_Descriptor.json'
        source['stage17_'+sid+'_fit']=v['folder']/'Fit_Complete.json'
        # Detailed asset hashes live in signed Stage17 Freeze_Manifest itself.
    for num in ('I5','I7','I10'):
        number={'I5':13,'I7':14,'I10':15}[num]
        source['stage17_frozen_'+num+'_method_source']=root/CODE/f'Stage {number}_Korea_{num}_30_Algorithm_Development.py'
    sources={rel(root,p):sha(p) for p in source.values()}
    return {'stage17':s17,'stage28':s28,'stage29':s29,
            'source_sha256':dict(sorted(sources.items()))}


def r_ready():
    try:
        p=subprocess.run(['Rscript','-e','stopifnot(requireNamespace("survey",quietly=TRUE))'],
                         capture_output=True,text=True,timeout=30,check=False)
    except (FileNotFoundError,subprocess.TimeoutExpired) as e:
        raise RuntimeError('[STAGE31_BLOCK] Rscript + R survey required') from e
    need(p.returncode==0,'R survey package missing / broken: '+p.stderr[-500:])


def preflight(root):
    x=evidence(root)
    r_ready()
    # Test model package presence WITHOUT opening pickles or target records.
    import importlib.metadata as im
    model_meta={}
    for sid,m in x['stage17']['models'].items():
        for package in ('numpy','pandas','joblib','scikit-learn','autogluon.tabular','pytabkit'):
            try:v=im.version(package)
            except im.PackageNotFoundError as e:raise RuntimeError('[STAGE31_BLOCK] Frozen backend package missing: '+package) from e
            trained=m['fit']['backend_versions'][package]
            need(v==trained,f'{sid} backend version mismatch {package}: present {v}, trained {trained}')
            model_meta[package]=v
    print('[STAGE31_PREFLIGHT_PASS] Stage17/28/29 signed, Stage12 transformer, packages, survey verified')
    print('[STAGE31_STAGE17_MODELS] S5=M29 AutoGluon; S7=M24 pytabkit; S10=M29 AutoGluon')
    print('[STAGE31_STAGE28_F4_N]',x['stage28']['denom_obj']['F4_n'])
    print('[STAGE31_STAGE29_GRADE]',GRADE)
    if x['stage17']['active_stage17_source_sha256_drift']:
        print('[STAGE31_DISCLOSED_SOURCE_DRIFT] Active Stage17 source != original freeze hash; NOT executed, signed model bundles audited individually')
    print('[STAGE31_NO_LABEL_READ] Only signed manifests, schemas, hashes and package versions checked')
    print('[STAGE31_TARGET_LABEL_PRIOR_ACCESS] Stage28 already accessed target HbA1c labels')
    return x


def inspect(root):
    print('Stage31 | READ ONLY file scan, no respondent rows or target labels')
    items={
      'Stage17 frozen model manifest':root/S17_BASE/'Freeze_Manifest.json',
      'Stage17 model scientific freeze':root/'14_Quality_Control_and_Audit/Stage17/Approvals/Scientific_Freeze'/S17,
      'Stage12 frozen transformer code':root/CODE/STAGE12_CODE,
      'Stage28 full clinical target':root/S28_BASE/'Controlled_Release/Stage28_US2021_2023_Clinical_With_Frozen_Y.parquet',
      'Stage28 full survey frame':root/S28_BASE/'Controlled_Release/Stage28_US2021_2023_Original_Design_Frame.parquet',
      'Stage28 4572 signed predictions':root/S28_BASE/'US2021_2023_Frozen_Predictions.csv.gz',
      'Stage29 C medical freeze':root/'14_Quality_Control_and_Audit/Stage29/Scientific_Freeze'/S29/'Stage29_Scientific_Freeze_APPROVED.json',
    }
    for label,f in items.items():
        print('[FOUND]' if f.exists() else '[MISSING]',label,rel(root,f))
    print('[EMBEDDED_R_SURVEY_SHA256]',R_SHA)
    print('[NO_SECOND_STAGE31_SOURCE] Single integrated .py; Rscript+survey external runtime')


def prepare(root):
    e=preflight(root)
    runid='Stage31_'+stamp()
    p={'stage':STAGE,'run_id':runid,'created_utc':now(),
       'analysis':'KR_TO_US_DIRECT_M0_C_SUPPORT_ONLY',
       'stage17_run':S17,'stage28_run':S28,'stage29_run':S29,
       'strategies':{s:{'information_set':i,'method_id':m} for s,(i,m) in STRATEGIES.items()},
       'feature_contract':INFO_FEATURES,'target':'US2021_2023_STAGE28_F4_4572',
       'target_n':4572,'target_weight':'WTPH2YR',
       'full_survey_design_required':True,'period_strict_aliases':sorted(ALIASES),
       'R_impl_sha256':R_SHA,'code_sha256':sha(root/CODE/NAME),
       'source_sha256':e['source_sha256'],
       'stage17_active_source_drift_disclosed':e['stage17']['active_stage17_source_sha256_drift'],
       'medical_grade':GRADE,'limits':LIMITS,
       'not_first_project_wide_access_to_target_outcome':True,
       'no_fit_no_recalibration':True,'no_overwrite':True}
    putj(plan_path(root,runid),p)
    print('[STAGE31_PREPARED_NOT_APPROVED]',runid)
    print('[STAGE31_PLAN]',rel(root,plan_path(root,runid)))
    return runid


def checked(root,runid,approved=False):
    e=preflight(root);p=readj(plan_path(root,runid))
    need(p.get('stage')==STAGE and p.get('run_id')==runid and
         p.get('source_sha256')==e['source_sha256'] and
         p.get('code_sha256')==sha(root/CODE/NAME) and
         p.get('R_impl_sha256')==R_SHA and
         p.get('stage17_run')==S17 and p.get('stage28_run')==S28 and p.get('stage29_run')==S29 and
         p.get('target_n')==4572 and p.get('feature_contract')==INFO_FEATURES and
         p.get('period_strict_aliases')==sorted(ALIASES) and
         p.get('limits')==LIMITS and p.get('medical_grade')==GRADE,
         'Stage31 plan does not match current signed original sources')
    if approved:
        a=readj(approval_path(root,runid))
        need(a.get('run_id')==runid and a.get('decision')=='yes' and
             a.get('plan_sha256')==sha(plan_path(root,runid)) and
             a.get('code_sha256')==sha(root/CODE/NAME),
             'Stage31 original prospective approval invalid/missing')
    return e,p


def approve(root,runid):
    checked(root,runid)
    need(not approval_path(root,runid).exists(),'Stage31 already approved; no overwrite')
    need(not run_dir(root,runid).exists(),'Stage31 results already exist')
    print('STAGE31 SCIENTIFIC APPROVAL | KR->US direct M0; only C-layer support')
    for i,s in enumerate(LIMITS,1):print(i,s)
    need(prompt_yes('是否批准按上述冻结的M0与调查设计规则进行美国目标集的预测？'),
         'Researcher declined Stage31 prospective analysis')
    putj(approval_path(root,runid),{'stage':STAGE,'run_id':runid,'decision':'yes',
       'approval_utc':now(),'plan_sha256':sha(plan_path(root,runid)),
       'code_sha256':sha(root/CODE/NAME),'local_yes_no_only':True,
       'prior_target_labels_accessed_in_stage28':True,'approved_before_stage31_predictions':True})
    print('[STAGE31_PREPREDICTION_APPROVED_WITH_C_LIMITS]',runid)


def normalize_period(series):
    v=series.astype(str).str.strip()
    need(v.isin(ALIASES).all(),'Unapproved US period alias encountered: '+str(v[~v.isin(ALIASES)].unique()[:5]))
    return pd.Series(PERIOD,index=series.index)


def clean_id(series):
    x=series.astype(str).str.strip()
    # Stage28 signed ID parser strips trailing .0 only for integer-valued identifiers.
    x=x.str.replace(r'(?<=\d)\.0$', '',regex=True)
    need(x.ne('').all() and not x.isin(['nan','None','<NA>','NaN']).any(),
         'Invalid respondent ID')
    return x


def canonical_keys(df):
    out=df.copy()
    need(set(KEYS).issubset(out.columns),'Missing period/participant_id keys')
    out['period']=normalize_period(out['period'])
    out['participant_id']=clean_id(out['participant_id'])
    need(not out[KEYS].duplicated().any(),'Duplicate signed target keys')
    return out


def numeric_positive(s):
    a=pd.to_numeric(s,errors='coerce').to_numpy(float)
    need(np.isfinite(a).all() and np.all(a>0),'Invalid WTPH2YR evaluation weights')
    return a


def load_features(e):
    """Stage31 predicts BEFORE reading any target outcomes or probabilities."""
    s=e['stage28']
    cols=KEYS+FEATURES+['evaluation_weight','survey_stratum_key','survey_psu_key','I10_scoreable','in_clinical']
    full=canonical_keys(pd.read_parquet(s['clinical'],columns=cols))
    need(len(full)==int(s['denom_obj']['clinical_feature_n']),
         'Stage28 released clinical frame number changed')
    # Read ONLY frozen F4 membership keys from Stage28 predictions; not Y or p_S*_US.
    key=pd.read_csv(s['predictions'],usecols=KEYS,compression='gzip',dtype=str)
    key=canonical_keys(key)
    need(len(key)==4572,'Signed Stage28 prediction F4 identity count differs from 4572')
    d=key.merge(full,on=KEYS,how='left',validate='one_to_one',indicator=True)
    need(d['_merge'].eq('both').all() and len(d)==4572,
         'Stage28 signed F4 predictions do not uniquely join to full clinical release')
    d=d.drop(columns='_merge')
    legal_flags=lambda s: s.astype(str).str.strip().str.lower().isin(['true','1','yes','eligible'])
    need(legal_flags(d['I10_scoreable']).all() and legal_flags(d['in_clinical']).all(),
         'Stage28 signed F4 identities are not clinical I10-scoreable')
    numeric_positive(d['evaluation_weight'])
    for t in ('survey_stratum_key','survey_psu_key'):
        d[t]=clean_id(d[t])
    for x in FEATURES:
        n=pd.to_numeric(d[x],errors='coerce').to_numpy(float)
        need(np.isfinite(n).all(),'US Stage28 F4 has nonfinite frozen model feature: '+x)
        d[x]=n
    for x in ('I5_female','I5_current_smoker','I7_hypertension_history'):
        need(set(d[x].unique()).issubset({0,1}),'Stage28 binary feature coding changed: '+x)
    need(set(d['I7_education_3level'].unique()).issubset({1,2,3}),
         'Stage28 education coding changed')
    return d


def import_module(path,alias):
    sp=importlib.util.spec_from_file_location(alias,str(path))
    need(sp is not None and sp.loader is not None,'Cannot load signed preprocess source')
    module=importlib.util.module_from_spec(sp)
    sys.modules[alias]=module
    sp.loader.exec_module(module)
    return module


def probabilities(e,d):
    import joblib
    # Exact serialization alias that Stage17 used when fitting FoldwiseTransform.
    m12=import_module(e['stage17']['stage12'],'stage12_frozen_for_stage17')
    need({k:list(v) for k,v in m12.SETS.items()}==INFO_FEATURES,
         'Stage12 original model input feature order changed')
    out={};replay={}
    for sid,(info,method) in STRATEGIES.items():
        frozen=e['stage17']['models'][sid]
        model_dir=frozen['folder'];meta=frozen['descriptor']
        prep=joblib.load(model_dir/'fitted_preprocessor.joblib')
        need(getattr(prep,'columns',None)==INFO_FEATURES[info],
             'Stage17 frozen preprocessing variable order differs')
        X=prep.transform(d[INFO_FEATURES[info]])
        need(len(X)==len(d) and np.isfinite(X.select_dtypes(include=[np.number]).to_numpy(dtype=float)).all(),
             'Stage17 preprocessing produced unexpected nonfinite inputs')
        if method=='M29':
            from autogluon.tabular import TabularPredictor
            model=TabularPredictor.load(str(model_dir/meta['predictor_path']))
            raw=model.predict_proba(X,as_multiclass=False)
        else:
            model=joblib.load(model_dir/meta['estimator_path'])
            raw=model.predict_proba(X)
        if isinstance(raw,pd.Series):raw=raw.to_numpy()
        proba=np.asarray(raw,dtype=float)
        if proba.ndim==2:
            need(proba.shape==(len(d),2),'Binary estimator probability columns incorrect')
            proba=proba[:,1]
        proba=proba.reshape(-1)
        need(len(proba)==len(d) and np.isfinite(proba).all() and
             np.all((proba>=0)&(proba<=1)),'Frozen KR estimator invalid probabilities: '+sid)
        out[sid]=proba
        replay[sid]={'method_id':method,'information_set':info,'n':len(d),
                     'preprocessor_sha256':sha(model_dir/'fitted_preprocessor.joblib'),
                     'descriptor_sha256':sha(model_dir/'Model_Descriptor.json'),
                     'full_champion_bundle_hash_verified':True,
                     'native_probability':True,'no_fit_no_update_no_calibration':True,
                     'training_weight_limitation':frozen['fit']['weight_policy']}
    return out,replay


def labels_after_predictions(e,d):
    s=e['stage28']
    observed=canonical_keys(pd.read_parquet(s['clinical'],columns=KEYS+[Y]))
    need(not observed[KEYS].duplicated().any(),'Stage28 outcome record IDs duplicated')
    d=d.merge(observed,on=KEYS,how='left',validate='one_to_one')
    y=pd.to_numeric(d[Y],errors='coerce').to_numpy(float)
    need(np.isfinite(y).all() and np.isin(y,[0,1]).all(),
         'Stage28 F4 HbA1c outcome not valid observed 0/1')
    d[Y]=y.astype(int)
    reference=pd.read_csv(s['predictions'],compression='gzip',dtype={'period':str,'participant_id':str, 'survey_psu_key':str,'survey_stratum_key':str})
    reference=canonical_keys(reference)
    need(len(reference)==len(d)==4572,'Stage28 reference 4572 cohort no longer matches')
    need(d[KEYS].reset_index(drop=True).equals(reference[KEYS].reset_index(drop=True)),
         'Stage28 evaluation cohort order differs from its own approved prediction file')
    need(np.array_equal(d[Y].to_numpy(int),reference[Y].to_numpy(int)),
         'Stage28 release target HbA1c differs from prior independent US evaluation')
    need(np.allclose(d.evaluation_weight.to_numpy(float),
            reference.evaluation_weight.to_numpy(float),atol=0,rtol=1e-12),
         'Stage28 WTPH2YR person weights changed')
    for t in ('survey_psu_key','survey_stratum_key'):
        need(d[t].astype(str).equals(reference[t].astype(str)),
             'Stage28 target survey PSU/stratum changed: '+t)
    keep=KEYS+['p_S5_US','p_S7_US','p_S10_US']
    d=d.merge(reference[keep],on=KEYS,how='left',validate='one_to_one')
    for sid in ('S5_US','S7_US','S10_US'):
        a=d['p_'+sid].to_numpy(float)
        need(np.isfinite(a).all() and np.all((a>=0)&(a<=1)),
             'Stage28 prior US native comparator not valid: '+sid)
    need(int(d[Y].sum())==1431,'Stage28 frozen F4 cases changed')
    return d


def weighted_auc(y,p,w):
    y=np.asarray(y,int);p=np.asarray(p,float);w=np.asarray(w,float)
    order=np.argsort(p,kind='mergesort')
    py=y[order];pp=p[order];pw=w[order]
    wp=float(pw[py==1].sum());wn=float(pw[py==0].sum())
    need(wp>0 and wn>0,'AUROC requires both outcome categories')
    ans=0.;neg=0.;i=0
    while i<len(pp):
        j=i+1
        while j<len(pp) and pp[j]==pp[i]:j+=1
        pos_j=float(pw[i:j][py[i:j]==1].sum())
        neg_j=float(pw[i:j][py[i:j]==0].sum())
        ans+=pos_j*(neg+neg_j/2)
        neg+=neg_j;i=j
    return ans/(wp*wn)


def calibration(y,p,w):
    """Descriptive fitted calibration diagnostics; never modifies original probabilities."""
    from scipy.optimize import brentq,minimize
    from scipy.special import expit
    y=np.asarray(y,float);w=np.asarray(w,float)
    p=np.clip(np.asarray(p,float),1e-10,1-1e-10)
    x=np.log(p/(1-p));a=w/w.mean()
    alpha=float(brentq(lambda t:float(np.sum(a*(y-expit(t+x)))),-50,50))
    def value(beta):
        z=beta[0]+beta[1]*x
        f=float(np.sum(a*(np.logaddexp(0,z)-y*z)))
        g=np.array([np.sum(a*(expit(z)-y)),np.sum(a*(expit(z)-y)*x)])
        return f,g
    fit=minimize(value,[alpha,1.],jac=True,method='BFGS',options={'maxiter':2000,'gtol':1e-7})
    need(np.isfinite(fit.x).all() and np.linalg.norm(value(fit.x)[1])<1e-3,
         'Weighted calibration diagnostics fail to converge')
    return {'CITL_offset_intercept':alpha,
            'calibration_logistic_intercept':float(fit.x[0]),
            'calibration_logistic_slope':float(fit.x[1]),
            'clip_is_diagnostics_only_no_prediction_change':True}


def metric_points(d):
    y=d[Y].to_numpy(int);w=numeric_positive(d.evaluation_weight)
    points={'stage':STAGE,'analysis':'KR_TO_US_DIRECT_M0_C_SUPPORT_ONLY',
            'n':len(d),'events':int(y.sum()),'sum_WTPH2YR':float(w.sum()),
            'weighted_prevalence':float(np.average(y,weights=w)),
            'strategies':{},'paired_KR_strategy_contrasts':{}}
    losses={}
    for sid in STRATEGIES:
        p=d['p_'+sid].to_numpy(float)
        need(np.isfinite(p).all() and np.all((p>=0)&(p<=1)),'Nonprobabilistic KR model')
        losses[sid]=(y-p)**2
        points['strategies'][sid]={
            'brier':float(np.average(losses[sid],weights=w)),
            'auroc':weighted_auc(y,p,w),
            'weighted_expected_risk':float(np.average(p,weights=w)),
            'weighted_O_over_E':float(np.average(y,weights=w)/np.average(p,weights=w)),
            **calibration(y,p,w)}
    for key,a,b in [('delta5_to_7','S5_KR','S7_KR'),
                    ('delta7_to_10','S7_KR','S10_KR'),
                    ('delta5_to_10','S5_KR','S10_KR')]:
        points['paired_KR_strategy_contrasts'][key]=float(np.average(losses[a]-losses[b],weights=w))
    delta=points['paired_KR_strategy_contrasts']
    need(abs(delta['delta5_to_10']-delta['delta5_to_7']-delta['delta7_to_10'])<1e-12,
         'Same-target paired Brier contrasts must be additive')
    return points


def build_domain(e,d):
    s=e['stage28']
    f,period_fixed_from_stage28=load_stage28_original_design(s['full'])
    for t in ('survey_stratum_key','survey_psu_key'):f[t]=clean_id(f[t])
    f['w']=pd.to_numeric(f.evaluation_weight,errors='coerce')
    f=f.loc[np.isfinite(f.w.to_numpy(float))&(f.w>0)].copy()
    need(len(f)>len(d),'Stage28 full WTPH2YR survey frame smaller than F4 domain')
    joined=f.merge(d[KEYS+['evaluation_weight','survey_stratum_key','survey_psu_key']],
                   on=KEYS,how='left',validate='one_to_one',indicator=True,suffixes=('_full','_f4'))
    subset=joined['_merge'].eq('both')
    need(int(subset.sum())==len(d),'Stage28 F4 respondents missing from full WTPH2YR design frame')
    need(np.allclose(joined.loc[subset,'w'],joined.loc[subset,'evaluation_weight_f4'],rtol=1e-12,atol=0),
         'Stage28 F4 weight is not original full-frame WTPH2YR')
    for t in ('survey_stratum_key','survey_psu_key'):
        need((joined.loc[subset,t+'_full']==joined.loc[subset,t+'_f4']).all(),
             'Stage28 F4 PSU/stratum differs from original frame: '+t)
    counts=f.groupby('survey_stratum_key')['survey_psu_key'].nunique()
    need(len(counts)>=2 and (counts>=2).all(),
         'Cannot calculate Stage31 design CI with singleton full-frame strata')
    frame=f[KEYS+['survey_stratum_key','survey_psu_key','w']].copy().reset_index(drop=True)
    frame=frame.rename(columns={'survey_stratum_key':'strata','survey_psu_key':'psu'})
    frame['F4']=0
    for t in ('y','l5','l7','l10','d57','d710','d510'):frame[t]=np.nan
    ix=pd.MultiIndex.from_frame(frame[KEYS]);ids=pd.MultiIndex.from_frame(d[KEYS]);pos=ix.get_indexer(ids)
    need((pos>=0).all(),'Stage28 F4 unable to align to full original frame')
    y=d[Y].to_numpy(int)
    frame.loc[pos,'F4']=1;frame.loc[pos,'y']=y
    for n in (5,7,10):
        frame.loc[pos,'l'+str(n)]=(y-d[f'p_S{n}_KR'].to_numpy(float))**2
    for key,a,b in (('d57',5,7),('d710',7,10),('d510',5,10)):
        frame.loc[pos,key]=((y-d[f'p_S{a}_KR'].to_numpy(float))**2-
                            (y-d[f'p_S{b}_KR'].to_numpy(float))**2)
    meta={'n_full_WTPH2YR_positive':len(frame),'n_F4':int(frame.F4.sum()),
          'n_full_strata':int(len(counts)),
          'n_full_stratum_PSU':int(f[['survey_stratum_key','survey_psu_key']].drop_duplicates().shape[0]),
          'stage28_signed_full_frame_period_was_implicit':bool(period_fixed_from_stage28),
          'CI_design':'FULL_2021_2023_WTPH2YR_SURVEY_DOMAIN_F4'}
    return frame,meta


def paths(root,runid):
    base=run_dir(root,runid)
    return {'predictions':base/'KR_to_US_M0_Frozen_Predictions.csv.gz',
            'paired':base/'Stage32_KR_to_US_Target_Paired_Input.csv.gz',
            'full':base/'US2021_2023_KR_to_US_M0_Full_Design_For_R.csv.gz',
            'point':base/'Prediction_and_Performance.json',
            'model':base/'Stage17_Model_Reload_Checks.json',
            'design':base/'Design_Frame_Audit.json',
            'medical':base/'Stage31_Medical_Eligibility.json',
            'rmetrics':base/'R_Design_Metrics.csv',
            'rlog':base/'R_Survey_Console.log'}


def check_r(point,filename):
    x=pd.read_csv(filename)
    need({'metric','estimate','se','df','lower95','upper95','inference'}.issubset(x.columns),
         'R output missing required CI fields')
    need(set(x.metric)=={'b5','b7','b10','d57','d710','d510'} and len(x)==6,
         'R survey must report exactly three Brier means and three paired deltas')
    z=x.set_index('metric')
    for n in (5,7,10):
        need(np.isfinite(z.loc[f'b{n}',['estimate','se','lower95','upper95']].to_numpy(float)).all(),
             'Nonfinite R Brier confidence interval')
        need(abs(float(z.loc[f'b{n}','estimate'])-point['strategies'][f'S{n}_KR']['brier'])<1e-9,
             'R/Python independent weighted Brier disagreement')
    for name,key in [('delta5_to_7','d57'),('delta7_to_10','d710'),('delta5_to_10','d510')]:
        need(abs(float(z.loc[key,'estimate'])-point['paired_KR_strategy_contrasts'][name])<1e-9,
             'R/Python paired Brier difference disagreement')
    return z


def run(root,runid):
    e,plan=checked(root,runid,True)
    out=run_dir(root,runid)
    need(not out.exists(),'Stage31 result directory exists; never overwrite/restart without documented independent recovery')
    out.mkdir(parents=True,exist_ok=False)
    try:
        d=load_features(e)
        print('[STAGE31_LABEL_FREE_STAGE28_F4_FEATURES]',len(d),flush=True)
        imported,log=probabilities(e,d)
        for sid,v in imported.items():d['p_'+sid]=v
        print('[STAGE31_FROZEN_KR_M0_PREDICTIONS_BEFORE_Y_ACCESS]',flush=True)
        d=labels_after_predictions(e,d)
        points=metric_points(d)
        frame,design_info=build_domain(e,d)
        files=paths(root,runid)
        base=KEYS+['survey_stratum_key','survey_psu_key','evaluation_weight',Y]
        kr_cols=['p_'+s for s in STRATEGIES]
        us_cols=['p_S5_US','p_S7_US','p_S10_US']
        d[base+kr_cols].to_csv(files['predictions'],index=False,compression='gzip',float_format='%.17g')
        d[base+kr_cols+us_cols].to_csv(files['paired'],index=False,compression='gzip',float_format='%.17g')
        frame.to_csv(files['full'],index=False,compression='gzip',float_format='%.17g')
        putj(files['point'],points)
        putj(files['model'],log)
        putj(files['design'],design_info)
        putj(files['medical'],{'stage':STAGE,'run_id':runid,
            'admission':GRADE,'direction':'KR_to_US_M0','stage29_run':S29,
            'stage17_source_drift_disclosed':e['stage17']['active_stage17_source_sha256_drift'],
            'stage28_target_labels_already_released':True,
            'not_measurement_equivalence':True,'no_update_or_fit':True,
            'stage32_local_comparison_not_done_here':True,'limitations':LIMITS})
        cmd=['Rscript','-e',R_SURVEY_CODE,str(files['full']),str(files['rmetrics'])]
        process=subprocess.run(cmd,capture_output=True,text=True,timeout=3600,check=False)
        put(files['rlog'],('Embedded R survey SHA256='+R_SHA+'\nreturncode='+str(process.returncode)+
           '\nSTDOUT\n'+process.stdout+'\nSTDERR\n'+process.stderr).encode('utf-8'))
        need(process.returncode==0 and files['rmetrics'].is_file(),
             'R survey full frame design failed: '+process.stderr[-1000:])
        check_r(points,files['rmetrics'])
        # Confirm that model material remained frozen after possible backend loading.
        for sid,meta in e['stage17']['models'].items():
            for name,digest in meta['asset_hashes'].items():
                need(sha(root/name)==digest,'Model bytes changed after prediction: '+sid+' '+name)
        result_hashes={rel(root,p):sha(p) for p in files.values()}
        putj(out/'Stage31_Manifest.json',{'stage':STAGE,'run_id':runid,
            'status':'RUN_COMPLETE_AUDIT_PENDING','clinical_grade':GRADE,
            'code_sha256':sha(root/CODE/NAME),'R_impl_sha256':R_SHA,
            'plan_sha256':sha(plan_path(root,runid)),
            'approval_sha256':sha(approval_path(root,runid)),
            'source_sha256':plan['source_sha256'],'outputs_sha256':result_hashes,
            'F4_n':len(d),'F4_events':int(d[Y].sum()),
            'source_models':list(STRATEGIES),
            'no_US_target_training_or_recalibration':True,
            'prior_Stage28_target_outcome_release_acknowledged':True,
            'ready_for_stage32_after_audit_and_scientific_freeze':False})
        print('[STAGE31_KR_TO_US_M0_RUN_COMPLETE_AUDIT_PENDING]',runid)
        print('[STAGE31_WEIGHTED_BRIER]',{s:points['strategies'][s]['brier'] for s in STRATEGIES})
        print('[STAGE31_R_SURVEY_FULL_FRAME_F4_DOMAIN_PASS]')
    except Exception as exc:
        failure=out/'Stage31_Failure.json'
        if not failure.exists():
            putj(failure,{'stage':STAGE,'run_id':runid,'error':repr(exc),
                'traceback':traceback.format_exc(),'target_labels_may_have_been_accessed':True,
                'no_automatic_replay_or_overwrite':True,'created_utc':now()})
        print('[STAGE31_FAILURE_PRESERVED]',exc,file=sys.stderr)
        raise


def audit(root,runid):
    e,plan=checked(root,runid,True)
    output=run_dir(root,runid);mfile=output/'Stage31_Manifest.json';m=readj(mfile)
    need(m.get('run_id')==runid and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and
         m.get('clinical_grade')==GRADE and m.get('F4_n')==4572 and m.get('F4_events')==1431 and
         m.get('code_sha256')==sha(root/CODE/NAME) and m.get('R_impl_sha256')==R_SHA and
         m.get('source_sha256')==plan['source_sha256'] and
         m.get('plan_sha256')==sha(plan_path(root,runid)) and
         m.get('approval_sha256')==sha(approval_path(root,runid)) and
         m.get('no_US_target_training_or_recalibration') is True,
         'Stage31 signed result manifest or provenance invalid')
    files=paths(root,runid)
    need(set(m.get('outputs_sha256',{}))=={rel(root,p) for p in files.values()},
         'Stage31 result output manifest inventory differs')
    for p,h in m['outputs_sha256'].items():
        need((root/p).is_file() and sha(root/p)==h,'Stage31 result tampered: '+p)
    pred=pd.read_csv(files['predictions'],compression='gzip',dtype={'period':str,'participant_id':str})
    paired=pd.read_csv(files['paired'],compression='gzip',dtype={'period':str,'participant_id':str})
    need(len(pred)==len(paired)==4572 and not pred[KEYS].duplicated().any() and
         pred[KEYS].equals(paired[KEYS]),'Stage31 / Stage32 paired target identity differs')
    for sid in STRATEGIES:
        need(np.array_equal(pred['p_'+sid].to_numpy(),paired['p_'+sid].to_numpy()),
             'Stage32 imported KR probability differs: '+sid)
    # Replay all original frozen model in a fresh function call; no fit, no tuning.
    d=load_features(e)
    pp,_=probabilities(e,d)
    d=labels_after_predictions(e,d)
    need(d[KEYS].reset_index(drop=True).equals(pred[KEYS].reset_index(drop=True)),
         'Stage31 model replay F4 order differs from originally saved records')
    for sid,p in pp.items():
        need(np.max(np.abs(p-pred['p_'+sid].to_numpy(float)))<1e-12,
             'Independent frozen KR model reload probabilities changed: '+sid)
        d['p_'+sid]=p
    for sid in ('S5_US','S7_US','S10_US'):
        need(np.max(np.abs(d['p_'+sid].to_numpy(float)-paired['p_'+sid].to_numpy(float)))<1e-12,
             'Stage28 local US comparator changed: '+sid)
    original=readj(files['point']);again=metric_points(d)
    need(np.isclose(original['weighted_prevalence'],again['weighted_prevalence'],atol=1e-12,rtol=0),
         'Stage31 US target weighted prevalence changed')
    for sid in STRATEGIES:
        for metric in ('brier','auroc','weighted_O_over_E'):
            need(abs(original['strategies'][sid][metric]-again['strategies'][sid][metric])<1e-10,
                 'Independent Stage31 metric replay changed: '+sid+' '+metric)
    check_r(again,files['rmetrics'])
    frame,_=build_domain(e,d)
    old=pd.read_csv(files['full'],compression='gzip',dtype={'period':str,'participant_id':str})
    need(len(frame)==len(old) and np.array_equal(frame.F4.to_numpy(int),old.F4.to_numpy(int)) and
         frame[KEYS].equals(old[KEYS]),'Stage31 full-frame F4-domain identity differs')
    for col in ('w','y','l5','l7','l10','d57','d710','d510'):
        need(np.allclose(frame[col].to_numpy(float),old[col].to_numpy(float),
                         atol=1e-12,rtol=1e-12,equal_nan=True),
             'Stage31 full-design weighted loss replay differs: '+col)
    result={'stage':STAGE,'run_id':runid,'status':'INDEPENDENT_AUDIT_PASS',
            'manifest_sha256':sha(mfile),'medical_grade':GRADE,
            'stage17_frozen_M29_M24_model_reload_replay':True,
            'stage28_same_F4_target_labels_weights_local_comparators':True,
            'stage29_C_only_admission_preserved':True,
            'full_WTPH2YR_survey_frame_F4_domain_replay':True,
            'R_python_weighted_Brier_crosscheck':True,
            'stage17_active_code_drift_disclosed':e['stage17']['active_stage17_source_sha256_drift'],
            'no_refit_no_recalibration':True}
    target=audit_path(root,runid)
    if target.exists():need(readj(target)==result,'Stage31 audit already exists with different bytes')
    else:putj(target,result)
    print('[STAGE31_INDEPENDENT_AUDIT_PASS] KR frozen models, US WTPH2YR full design/F4, C-support')
    return result


def freeze(root,runid):
    audit(root,runid)
    need(not freeze_path(root,runid).exists(),'Stage31 already scientifically frozen')
    points=readj(paths(root,runid)['point'])
    print('STAGE31 SCIENTIFIC REVIEW | KR->US direct M0, only C-layer supportive')
    print('NHANES2021–2023 F4 n:',points['n'],'events:',points['events'],
          'weighted prevalence:',points['weighted_prevalence'])
    for sid in STRATEGIES:
        print(sid,'Brier=',points['strategies'][sid]['brier'],
              'AUROC=',points['strategies'][sid]['auroc'])
    for n,s in enumerate(LIMITS,1):print(n,s)
    need(prompt_yes('是否接受Stage31实际结果及全部限制，并声明仅C层支持性科研冻结？'),
         'Researcher declined Stage31 science freeze')
    putj(freeze_path(root,runid),{'stage':STAGE,'run_id':runid,'decision':'yes',
        'time_utc':now(),'clinical_grade':GRADE,
        'manifest_sha256':sha(run_dir(root,runid)/'Stage31_Manifest.json'),
        'audit_sha256':sha(audit_path(root,runid)),
        'code_sha256':sha(root/CODE/NAME),'limitations':LIMITS,
        'local_yes_no_not_cryptographic':True,'ready_for_stage32_with_C_grade':True})
    print('[STAGE31_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]',runid)


def verify_approved(root,runid):
    audit(root,runid)
    p=readj(freeze_path(root,runid))
    need(p.get('run_id')==runid and p.get('decision')=='yes' and p.get('clinical_grade')==GRADE and
         p.get('manifest_sha256')==sha(run_dir(root,runid)/'Stage31_Manifest.json') and
         p.get('audit_sha256')==sha(audit_path(root,runid)) and
         p.get('code_sha256')==sha(root/CODE/NAME) and p.get('limitations')==LIMITS,
         'Stage31 scientific freeze does not bind to independently audited results')
    print('[VERIFIED_STAGE31_SCIENTIFIC_FREEZE_WITH_C_LAYER_LIMITS]',runid)


class Stage31Tests(unittest.TestCase):
    def test_frozen_methods(self):
        self.assertEqual(STRATEGIES,{'S5_KR':('I5','M29'),'S7_KR':('I7','M24'),'S10_KR':('I10','M29')})
    def test_information_levels(self):
        self.assertEqual([len(INFO_FEATURES[x]) for x in ('I5','I7','I10')],[5,7,10])
    def test_period_alias_positive(self):
        self.assertEqual(normalize_period(pd.Series(['2021_2023','2021-2023'])).tolist(),[PERIOD,PERIOD])
    def test_period_alias_unknown_blocks(self):
        with self.assertRaises(RuntimeError):normalize_period(pd.Series(['2021-2022']))
    def test_period_ID_keys_unique(self):
        with self.assertRaises(RuntimeError):canonical_keys(pd.DataFrame({'period':['2021_2023','2021-2023'],'participant_id':['42','42']}))
    def test_stage28_6309_to_signed_4572(self):
        # Synthetic-only reproduction of the precise Stage29 failure pattern.
        n=6309
        clinical=pd.DataFrame({'period':['2021_2023']*n,
                               'participant_id':[str(i+1) for i in range(n)],
                               'evaluation_weight':[1.0]*n,
                               'survey_stratum_key':['a']*n,
                               'survey_psu_key':['b']*n,
                               'I10_scoreable':[1]*n,'in_clinical':[1]*n})
        for name in FEATURES:
            clinical[name] = 2 if name=='I7_education_3level' else (
                 0 if name in ('I5_female','I5_current_smoker','I7_hypertension_history') else 50.)
        keys=pd.DataFrame({'period':['2021-2023']*4572,
                          'participant_id':[str(i+1) for i in range(4572)]})
        ctx={'stage28':{'clinical':'fake_file','predictions':'fake_prediction',
                        'denom_obj':{'clinical_feature_n':6309}}}
        with patch.object(pd,'read_parquet',side_effect=lambda *args,**kw:clinical[kw['columns']].copy()), \
             patch.object(pd,'read_csv',return_value=keys):
            result=load_features(ctx)
        self.assertEqual(len(result),4572)
        self.assertEqual(set(result['period']),{PERIOD})
        self.assertEqual(result.participant_id.iloc[0],'1')
        self.assertEqual(result.participant_id.iloc[-1],'4572')

    def test_stage28_F4_unknown_member_fails(self):
        n=6309
        clinical=pd.DataFrame({'period':['2021_2023']*n,
                               'participant_id':[str(i+1) for i in range(n)],
                               'evaluation_weight':[1.0]*n,
                               'survey_stratum_key':['a']*n,
                               'survey_psu_key':['b']*n,
                               'I10_scoreable':[1]*n,'in_clinical':[1]*n})
        for name in FEATURES:
            clinical[name]=2 if name=='I7_education_3level' else (
                0 if name in ('I5_female','I5_current_smoker','I7_hypertension_history') else 50.)
        keys=pd.DataFrame({'period':['2021-2023']*4572,
                          'participant_id':[str(i+1) for i in range(4571)]+['99999']})
        ctx={'stage28':{'clinical':'fake_file','predictions':'fake_prediction',
                        'denom_obj':{'clinical_feature_n':6309}}}
        with patch.object(pd,'read_parquet',side_effect=lambda *args,**kw:clinical[kw['columns']].copy()), \
             patch.object(pd,'read_csv',return_value=keys):
            with self.assertRaises(RuntimeError):load_features(ctx)

    def test_full_survey_frame_F4_domain(self):
        # All 7,199 full-frame respondents remain for R variance; only 4,572 are F4.
        n=7199
        f=pd.DataFrame({'period':['2021_2023']*n,
                        'participant_id':[str(i+1) for i in range(n)],
                        'evaluation_weight':[1.5]*n,
                        'survey_stratum_key':[f's{i%15}' for i in range(n)],
                        'survey_psu_key':[f'p{i%30}' for i in range(n)]})
        d=canonical_keys(f.iloc[:4572].copy())
        d[Y]=np.asarray([int(i%3==0) for i in range(4572)],dtype=int)
        for k in (5,7,10):d[f'p_S{k}_KR']=.2+.01*k
        e={'stage28':{'full':'synthetic_full_frame'}}
        with patch.object(pd,'read_parquet',side_effect=lambda *args,**kw:f[kw['columns']].copy()), \
             patch.object(sys.modules[__name__],'schema',return_value=set(f.columns)):
            frame,meta=build_domain(e,d)
        self.assertEqual(len(frame),7199)
        self.assertEqual(meta['n_F4'],4572)
        self.assertEqual(int(frame.F4.sum()),4572)
        self.assertTrue(frame.loc[frame.F4==0,'l5'].isna().all())
        self.assertEqual(meta['n_full_strata'],15)
        self.assertEqual(meta['n_full_stratum_PSU'],30)

    def test_stage28_original_design_period_optional(self):
        columns={'participant_id','evaluation_weight','survey_stratum_key','survey_psu_key'}
        frame=pd.DataFrame({'participant_id':['1','2'],
                            'evaluation_weight':[2.,3.],
                            'survey_stratum_key':['A','A'],
                            'survey_psu_key':['P1','P2']})
        with patch.object(sys.modules[__name__],'schema',return_value=columns), \
             patch.object(pd,'read_parquet',side_effect=lambda *args,**kw:frame[kw['columns']].copy()):
            found,implicit=load_stage28_original_design('synthetic_stage28_design')
        self.assertTrue(implicit)
        self.assertEqual(found.period.tolist(),[PERIOD,PERIOD])
        self.assertEqual(found.participant_id.tolist(),['1','2'])
        self.assertEqual(found.evaluation_weight.tolist(),[2.,3.])

    def test_stage28_original_design_period_present(self):
        columns={'period','participant_id','evaluation_weight','survey_stratum_key','survey_psu_key'}
        frame=pd.DataFrame({'period':['2021_2023','2021-2023'],
                            'participant_id':['1','2'],
                            'evaluation_weight':[2.,3.],
                            'survey_stratum_key':['A','A'],
                            'survey_psu_key':['P1','P2']})
        with patch.object(sys.modules[__name__],'schema',return_value=columns), \
             patch.object(pd,'read_parquet',side_effect=lambda *args,**kw:frame[kw['columns']].copy()):
            found,implicit=load_stage28_original_design('synthetic_stage28_design')
        self.assertFalse(implicit)
        self.assertEqual(found.period.tolist(),[PERIOD,PERIOD])

    def test_stage28_original_design_mandatory_fields_block(self):
        columns={'participant_id','evaluation_weight','survey_stratum_key'}
        with patch.object(sys.modules[__name__],'schema',return_value=columns):
            with self.assertRaisesRegex(RuntimeError,'survey_psu_key'):
                stage28_original_design_columns('synthetic_incomplete_design')

    def test_full_survey_frame_implicit_period_F4_domain(self):
        # Stage28's legally released design can omit period: its fixed US cycle
        # is supplied before exact respondent/PSU/stratum/weight comparison.
        n=12
        frame_data=pd.DataFrame({
            'participant_id':[str(i+1) for i in range(n)],
            'evaluation_weight':[2.0]*n,
            'survey_stratum_key':[f's{i%2}' for i in range(n)],
            'survey_psu_key':[f'p{i%4}' for i in range(n)]})
        d=frame_data.iloc[:6].copy()
        d.insert(0,'period',PERIOD)
        d=canonical_keys(d)
        d[Y]=np.array([0,1,0,1,0,1])
        for m in (5,7,10):d[f'p_S{m}_KR']=0.3
        e={'stage28':{'full':'synthetic_implicit_period'}}
        with patch.object(sys.modules[__name__],'schema',return_value=set(frame_data.columns)), \
             patch.object(pd,'read_parquet',side_effect=lambda *args,**kw:frame_data[kw['columns']].copy()):
            full,meta=build_domain(e,d)
        self.assertEqual(len(full),12)
        self.assertEqual(int(full.F4.sum()),6)
        self.assertEqual(meta['n_full_strata'],2)
        self.assertTrue(meta['stage28_signed_full_frame_period_was_implicit'])
        self.assertEqual(set(full.period),{PERIOD})
        self.assertTrue(full.loc[full.F4==0,'l5'].isna().all())

    def test_stage28_original_design_wrong_period_blocks(self):
        columns={'period','participant_id','evaluation_weight','survey_stratum_key','survey_psu_key'}
        frame=pd.DataFrame({'period':['2015_2016'],'participant_id':['1'],
                            'evaluation_weight':[2.], 'survey_stratum_key':['A'], 'survey_psu_key':['P1']})
        with patch.object(sys.modules[__name__],'schema',return_value=columns), \
             patch.object(pd,'read_parquet',side_effect=lambda *args,**kw:frame[kw['columns']].copy()):
            with self.assertRaisesRegex(RuntimeError,'Unapproved US period alias'):
                load_stage28_original_design('synthetic_wrong_period')

    def test_weighted_auc_ties(self):
        self.assertAlmostEqual(weighted_auc([0,1],[.2,.2],[1,1]),.5)
        self.assertAlmostEqual(weighted_auc([0,1],[.2,.8],[1,1]),1.)
    def test_survey_weight_scale_invariance(self):
        y=np.array([0,1,0,1]);p=np.array([.2,.8,.3,.7]);w=np.array([2,4,1,3])
        self.assertAlmostEqual(np.average((y-p)**2,weights=w),np.average((y-p)**2,weights=11*w))
    def test_R_full_frame_domain(self):
        self.assertIn('svydesign(ids=~psu',R_SURVEY_CODE)
        self.assertIn('subset(full,F4==1)',R_SURVEY_CODE)
        self.assertEqual(len(R_SHA),64)
    def test_grade_does_not_promote(self):
        self.assertEqual(GRADE,'C_SUPPORT_ONLY_WITH_CAVEATS')
        self.assertTrue(any('not prove clinical measurement equivalence' in s for s in LIMITS))
    def test_approval_interactive(self):
        with patch('builtins.input',side_effect=EOFError):
            with self.assertRaises(RuntimeError):prompt_yes('test')
    def test_model_prob_dimension_guard(self):
        p=np.array([[.9,.1],[.3,.7]])
        self.assertTrue(np.all((p[:,1]>=0)&(p[:,1]<=1)))


def selftest():
    runner=unittest.TextTestRunner(verbosity=2)
    result=runner.run(unittest.defaultTestLoader.loadTestsFromTestCase(Stage31Tests))
    need(result.wasSuccessful(),'Stage31 synthetic tests failed')
    print('[STAGE31_SELFTEST_PASS] No model pickles, target records, US HbA1c or Korean data read')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',required=True,
        choices=['selftest','inspect','preflight','prepare','approve','run','audit','freeze','verify-approved'])
    p.add_argument('--run-id',default=None)
    args=p.parse_args()
    if args.mode=='selftest':selftest();return
    root=root_from_code()
    if args.mode=='inspect':inspect(root);return
    if args.mode=='preflight':preflight(root);return
    if args.mode=='prepare':prepare(root);return
    need(args.run_id,'--run-id is required for this mode')
    run_dir(root,args.run_id)
    if args.mode=='approve':approve(root,args.run_id)
    elif args.mode=='run':run(root,args.run_id)
    elif args.mode=='audit':audit(root,args.run_id)
    elif args.mode=='freeze':freeze(root,args.run_id)
    elif args.mode=='verify-approved':verify_approved(root,args.run_id)

if __name__=='__main__':
    try:main()
    except Exception as e:
        print(str(e),file=sys.stderr)
        sys.exit(1)
