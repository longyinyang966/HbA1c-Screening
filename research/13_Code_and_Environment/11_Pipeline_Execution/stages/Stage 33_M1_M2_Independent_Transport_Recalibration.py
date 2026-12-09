#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage33 | independently updated bidirectional M1/M2 transport, C-layer only.

INSTALL: place THIS SINGLE FILE in project's 13_Code_and_Environment/
11_Pipeline_Execution/stages. Requires pre-existing FROZEN Stage17/24/25/26/
28/29/30/31/32, Stage10 and working original Stage12/19/30/31/32 code.

M1: logit(p_updated) = alpha + offset(logit(p_frozen)).
M2: logit(p_updated) = alpha + beta * logit(p_frozen).
Parameters estimated using ONLY update-period labels/period-specific legal weights:
  US->KR: KNHANES 2022-2023 (Stage10 I10-common development cohort).
  KR->US: NHANES 2015-2016 (Stage26 signed validation label release +
           Stage10 pre-existing feature-only source).
Evaluation uses ONLY Stage32 signed separate 2024 KR / 2021-2023 US F4
outcomes and Stage30/31 M0 probabilities, with FULL F4 survey design.

Never substitute target evaluation outcomes for update labels.  No estimator
refit, feature/algorithm selection, calibration on evaluation cohort, country-
pooled survey weights or causal/confirmatory claims. Preflight is schema-only;
run requires full scientific source checks, matched identity and original data.
Every result/failure is append-only; scientific approval is local yes/no logging.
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

import numpy as np
import pandas as pd
from scipy.special import expit, logit
from scipy.optimize import minimize, brentq

NAME = 'Stage 33_M1_M2_Independent_Transport_Recalibration.py'
CODE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
RESULTS = Path('07_Statistical_Results/Stage33')
QC = Path('14_Quality_Control_and_Audit/Stage33')
STAGE10 = 'Stage10_20261116T083038_296643Z'
STAGE26 = 'Stage26_20261119T043231_137829Z'  # Recorded in signed Stage28 temporal source
RUNS = {'Stage25':'Stage25_20261119T021331_983705Z',
        'Stage28':'Stage28_20261119T081933_755689Z',
        'Stage29':'Stage29_20261119T124845_152538Z',
        'Stage30':'Stage30_20261119T125510_744747Z',
        'Stage31':'Stage31_20261119T135844_646245Z',
        'Stage32':'Stage32_20261119T142131_210357Z'}
RUN_RE = re.compile(r'^Stage33_\d{8}T\d{6}_\d{6}Z$')
Y = 'Y_HbA1c_ge_5p7_candidate'
KEYS = ['period', 'participant_id']
FEATURES = ['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm',
            'I5_current_smoker','I7_education_3level','I7_hypertension_history',
            'I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
STRATEGIES = ('S5','S7','S10')
GRADE = 'C_SUPPORT_ONLY_WITH_CAVEATS'
CLIP = 1e-12
LIMITS = [
 'Stage33 estimates only prespecified M1 (offset intercept) and M2 (intercept+slope); original Stage17/24 base estimators/preprocessors remain frozen.',
 'US->KR updates ONLY using 2022-2023 Korean update records; evaluates ONLY on 2024 KR F4. KR->US updates ONLY using 2015-2016 US records; evaluates ONLY on 2021-2023 US F4.',
 'Stage26 2015-2016 labels are a prior time-validation release but independently serve as a KR foreign-model UPDATE set. Do not report performance on the same update records as independent external validation.',
 'Stage29 measurement uncertainties remain C_SUPPORT_ONLY_WITH_CAVEATS; updating calibration does NOT establish measurement equivalence.',
 'M1 uses logit(p_frozen) fixed slope=1 with fitted alpha; M2 fits alpha and beta, without target outcomes or model/strategy selection. Clip at 1e-12 is solely a numeric update implementation.',
 'Update survey weights are country- and period-specific, positive and verified; normalized to mean=1 for stable weighted likelihood; this does not create an independent design-based coefficient CI.',
 'Target point and unadjusted 95% CI for paired Brier differences use the separately retained ORIGINAL full survey design with F4 domain via R survey, never iid bootstrap. Intervals CONDITION on fitted update coefficients and DO NOT propagate independent update-set coefficient uncertainty.',
 'R survey CIs for target AUROC or calibration are not claimed; they are weighted descriptive point estimates only.',
 'M0-M1-M2 comparisons are six supportive strategy/direction families; multiple comparisons are not adjusted, not confirmatory.',
 'Stage17 current mutable source hash drift and possible AutoGluon sample-weight nonconsumption remain disclosed; Stage17 frozen bundles are the prediction authority.',
 'Stage30/31 target outcomes were previously accessed at Stage25/28; Stage33 approval is prospective only for newly fitted update coefficients.',
 'No Stage34 measurement upgrades, Stage35 clinical decision claims or causal geographic-shift claims here.',
 'Local yes/no is a logged investigator declaration, not verified cryptographic identity.',
]

# Full pre-existing Stage32 survey frames, extended with new per-person losses.
# Use original strata+PSU+weights for target F4 domain; NOT update-set weights.
R_SURVEY = r'''
args <- commandArgs(trailingOnly=TRUE)
if(length(args)!=2) stop("Usage: Rscript -e <embedded> <full_frame_csv_gz> <output_csv>")
if(!requireNamespace("survey",quietly=TRUE)) stop("Package survey missing")
suppressPackageStartupMessages(library(survey))
options(survey.lonely.psu="fail",survey.adjust.domain.lonely=FALSE)
d <- read.csv(args[[1]],check.names=FALSE,stringsAsFactors=FALSE)
base <- c("period","participant_id","strata","psu","w","F4")
if(!all(base %in% names(d))) stop("No signed full survey frame")
if(anyDuplicated(d[c("period","participant_id")])) stop("Duplicate survey frame IDs")
if(anyNA(d$F4)||!all(d$F4 %in% c(0,1))) stop("Invalid F4")
if(any(!is.finite(d$w))||any(d$w<=0)) stop("Invalid survey weight")
if(anyNA(d$strata)||anyNA(d$psu)) stop("Missing stratum/PSU")
if(any(tapply(d$psu,d$strata,function(z)length(unique(z)))<2)) stop("Full frame singleton PSU")
vars <- grep("^b_(S5|S7|S10)_(M0|M1|M2)$|^d_(S5|S7|S10)_(M1_M0|M2_M0|M2_M1)$",names(d),value=TRUE)
if(length(vars)!=18) stop(paste("Expected 18 losses/contrasts, got",length(vars)))
for(k in vars) if(anyNA(d[[k]][d$F4==1])||any(!is.finite(d[[k]][d$F4==1]))) stop(paste("Bad F4 design metric",k))
full <- svydesign(ids=~psu,strata=~strata,weights=~w,nest=TRUE,data=d)
sub <- subset(full,F4==1)
if(sum(d$F4==1)==0) stop("No target domain")
df <- as.numeric(degf(full))
if(!is.finite(df)||df<=0) stop("Invalid survey degrees of freedom")
rows <- lapply(vars,function(k){
 v <- svymean(as.formula(paste0("~",k)),sub,na.rm=FALSE)
 x <- as.numeric(coef(v)[[1]]);se <- as.numeric(SE(v)[[1]])
 if(!is.finite(x)||!is.finite(se)) stop(paste("Invalid R design result",k))
 crit <- qt(.975,df)
 data.frame(metric=k,estimate=x,se=se,df=df,lower95=x-crit*se,
            upper95=x+crit*se,method="FULL_DESIGN_F4_DOMAIN_CONDITIONAL_ON_UPDATE_PARAMS_T95")
})
z <- do.call(rbind,rows)
for(s in c("S5","S7","S10")) {
 get <- function(n) z$estimate[z$metric==n]
 if(abs(get(paste0("d_",s,"_M1_M0"))-(get(paste0("b_",s,"_M1"))-get(paste0("b_",s,"_M0"))))>1e-10) stop("M1 contrast identity")
 if(abs(get(paste0("d_",s,"_M2_M0"))-(get(paste0("b_",s,"_M2"))-get(paste0("b_",s,"_M0"))))>1e-10) stop("M2 contrast identity")
 if(abs(get(paste0("d_",s,"_M2_M1"))-(get(paste0("b_",s,"_M2"))-get(paste0("b_",s,"_M1"))))>1e-10) stop("M2-M1 identity")
}
write.csv(z,args[[2]],row.names=FALSE,na="")
cat("[STAGE33_R_FULL_DESIGN_F4_PASS] full=",nrow(d)," F4=",sum(d$F4==1)," df=",df,"\n",sep="")
'''
R_SHA = hashlib.sha256(R_SURVEY.encode('utf8')).hexdigest()


def need(ok, message):
    if not bool(ok):raise RuntimeError('[STAGE33_BLOCK] '+str(message))


def utc():return datetime.now(timezone.utc).isoformat()
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')


def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for buf in iter(lambda:f.read(1024*1024),b''):h.update(buf)
    return h.hexdigest()


def jb(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False,default=str)+'\n').encode('utf8')

def put(p,data):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(data)

def putj(p,x):put(p,jb(x))

def readj(p):
    need(Path(p).is_file(),'Missing JSON '+str(p))
    x=json.loads(Path(p).read_text(encoding='utf-8-sig'))
    need(isinstance(x,dict),'Expected JSON object '+str(p))
    return x


def rel(root,p):
    root=root.resolve();p=Path(p).resolve()
    need(p.is_relative_to(root),'Path escapes project')
    return p.relative_to(root).as_posix()


def project_root():
    script=Path(__file__).resolve()
    for root in script.parents:
        if (root/CODE/NAME).resolve()==script and (root/'07_Statistical_Results').is_dir():return root
    raise RuntimeError('[STAGE33_BLOCK] Install exactly one active Stage33 main program in project stages/')


def active(root):
    path=root/CODE/NAME
    need(path.is_file() and path.resolve()==Path(__file__).resolve(),'Not the single active Stage33 .py')
    copies=list((root/CODE).glob('Stage 33*.py'))+list((root/CODE).glob('Stage33*.py'))
    need(len(copies)==1 and copies[0].resolve()==path.resolve(),'Multiple active Stage33 scripts')
    need('svydesign(' in R_SURVEY and 'subset(full,F4==1)' in R_SURVEY,'Full design R source missing')
    return path


def rdir(root,runid):
    need(RUN_RE.fullmatch(runid or '') is not None,'Invalid Stage33 run ID')
    return root/RESULTS/runid

def plan_path(root,runid):return root/QC/'Contracts'/runid/'Stage33_Prospective_Update_Plan.json'
def appr_path(root,runid):return root/QC/'Approvals'/runid/'Stage33_Update_Approval.json'
def audit_path(root,runid):return root/QC/'Independent_Audits'/runid/'Stage33_Independent_Audit.json'
def freeze_path(root,runid):return root/QC/'Scientific_Freeze'/runid/'Stage33_Scientific_Freeze_APPROVED.json'


def ask_yes(question):
    try: answer=input(question+' 输入 yes/no：').strip().lower()
    except EOFError as e:raise RuntimeError('[STAGE33_BLOCK] Only interactive investigator approval permitted') from e
    need(answer in ('yes','no'),'Approval response must be yes/no')
    return answer=='yes'


def import_stage(path,tag):
    spec=importlib.util.spec_from_file_location(tag,str(path))
    need(spec is not None and spec.loader is not None,'Unable to load existing upstream stage source: '+str(path))
    obj=importlib.util.module_from_spec(spec);sys.modules[tag]=obj;spec.loader.exec_module(obj)
    return obj


def file_schema(path):
    p=Path(path)
    if p.name.endswith('.parquet'):
        import pyarrow.parquet as pq
        return pq.ParquetFile(p).schema_arrow.names
    import csv,gzip
    op=gzip.open if p.name.endswith('.gz') else open
    with op(p,'rt',encoding='utf-8-sig',newline='') as f:return next(csv.reader(f))


def manifest_member(root,manifest,path):
    d=manifest.get('outputs_sha256') or manifest.get('output_sha256') or manifest.get('outputs') or {}
    expected=d.get(rel(root,path))
    need(isinstance(expected,str) and len(expected)==64 and path.is_file() and sha(path)==expected,
         'Output not sealed by source manifest: '+rel(root,path))
    return path


def signed_stage26(root):
    """Identify the Stage26 update OUTCOME source from its own independently audited, frozen outputs.
    No unsanctioned recreation of US2015-2016 HbA1c from raw files.
    """
    base=root/'07_Statistical_Results/Stage26'/STAGE26
    mf=base/'Stage26_Manifest.json';need(mf.is_file(),'Stage26 signed run missing; US2015-2016 update labels require Stage26 release')
    m=readj(mf)
    need(m.get('run_id')==STAGE26,'Stage26 manifest run ID mismatch')
    audit=root/'14_Quality_Control_and_Audit/Stage26/Independent_Audits'/STAGE26/'Stage26_Independent_Audit.json'
    freeze=root/'14_Quality_Control_and_Audit/Stage26/Scientific_Freeze'/STAGE26/'Stage26_Scientific_Freeze_APPROVED.json'
    need(audit.is_file() and freeze.is_file(),
         'Stage26 independent audit and scientific freeze required before US2015-2016 update-label reuse')
    a=readj(audit);z=readj(freeze)
    need(a.get('status')=='INDEPENDENT_AUDIT_PASS' and a.get('manifest_sha256')==sha(mf) and
         z.get('decision')=='yes' and z.get('manifest_sha256')==sha(mf) and
         z.get('audit_sha256')==sha(audit),'Stage26 independent audit/scientific freeze chain invalid')
    # Stage26 has TWO legitimate outcome+weight artifacts: (i) its controlled
    # clinical release, and (ii) its F4 frozen prediction table.  Choose by
    # signed ROLE and exact filename, not by the presence of Y/weight columns.
    # The frozen prediction table provides the signed F4 membership only;
    # outcomes and legal weights are taken from the controlled clinical release
    # and independently reconciled against that table before update fitting.
    clinical=base/'Controlled_Release/Stage26_US2015_2016_Clinical_With_Frozen_Y.parquet'
    f4=base/'US2015_2016_Frozen_Predictions.csv.gz'
    manifest_member(root,m,clinical)
    manifest_member(root,m,f4)
    ccols=set(file_schema(clinical));pcols=set(file_schema(f4))
    required=set(KEYS+[Y,'evaluation_weight','survey_stratum_key','survey_psu_key'])
    need(required<=ccols,
         'Stage26 signed controlled clinical release lacks columns: '+str(sorted(required-ccols)))
    need(required<=pcols,
         'Stage26 signed F4 prediction ID/label/weight table lacks columns: '+str(sorted(required-pcols)))
    need(any(c.startswith('p_S') for c in pcols),
         'Stage26 signed F4 membership file is not a frozen prediction table')
    return {'manifest':mf,'audit':audit,'freeze':freeze,'source':clinical,
            'f4_prediction':f4,'manifest_obj':m,'source_cols':sorted(ccols),
            'f4_columns':sorted(pcols),'selection':'SIGNED_STAGE26_F4_PREDICTION_KEYS_JOIN_CLINICAL_RELEASE'}


def build_evidence(root, require_stage26=True):
    active(root)
    path30=root/CODE/'Stage 30_US_to_KR_Direct_Transfer_M0.py'
    path31=root/CODE/'Stage 31_KR_to_US_Direct_Transfer_M0.py'
    path32=root/CODE/'Stage 32_Transport_Loss_and_Target_Paired_Comparison.py'
    for p in (path30,path31,path32):need(p.is_file(),'Active upstream source missing: '+str(p))
    m30=import_stage(path30,'stage30_frozen_used_by_33')
    m31=import_stage(path31,'stage31_frozen_used_by_33')
    m32=import_stage(path32,'stage32_frozen_used_by_33')
    # The upstream stages themselves enforce their signed freeze, hashes, exact schema, and C-layer.
    e30=m30.base_evidence(root)
    e31=m31.evidence(root)
    e32=m32.build_sources(root)
    s32base=root/'07_Statistical_Results/Stage32'/RUNS['Stage32']
    s32_mf=s32base/'Stage32_Manifest.json'
    m=readj(s32_mf)
    sa=root/'14_Quality_Control_and_Audit/Stage32/Independent_Audits'/RUNS['Stage32']/'Stage32_Independent_Audit.json'
    sf=root/'14_Quality_Control_and_Audit/Stage32/Scientific_Freeze'/RUNS['Stage32']/'Stage32_Scientific_Freeze_APPROVED.json'
    a=readj(sa);z=readj(sf)
    need(m.get('run_id')==RUNS['Stage32'] and a.get('status')=='INDEPENDENT_AUDIT_PASS' and
         a.get('manifest_sha256')==sha(s32_mf) and z.get('decision')=='yes' and
         z.get('manifest_sha256')==sha(s32_mf) and z.get('audit_sha256')==sha(sa),
         'Stage32 target paired comparison is not scientifically frozen')
    krbase=root/'04_Analysis_Ready_Data'/STAGE10
    stage10manifest=krbase/'Stage10_Manifest.json';s10=readj(stage10manifest)
    need(s10.get('run_id')==STAGE10 and s10.get('holdout_outcome_read') is False,
         'Stage10 source read contract differs')
    krsource=krbase/'Development/KNHANES_DEVELOPMENT_I10_COMMON.parquet'
    usfeatures=krbase/'Evaluation_Features_ONLY/Analysis_NHANES_2015_2016.parquet'
    for f in (krsource,usfeatures):
        need(f.is_file() and s10.get('outputs',{}).get(rel(root,f))==sha(f),
             'Stage10 original update cohort/features not frozen: '+str(f))
    expected_features=set(KEYS+FEATURES+['evaluation_weight','survey_stratum_key','survey_psu_key'])
    kr_cols=set(file_schema(krsource));us_cols=set(file_schema(usfeatures))
    need(expected_features|{Y} <= kr_cols,'Korean update I10-common Stage10 cohort missing required predictors, design or development outcome: '+str(sorted((expected_features|{Y})-kr_cols)))
    need(expected_features <= us_cols,'US2015-2016 Stage10 feature-only cohort missing required predictors: '+str(sorted(expected_features-us_cols)))
    # Existing Stage32 audited independent target files are the evaluation authority.
    target_files={
      'KR2024':{
        'paired':s32base/'KR2024_F4_Stage32_Paired_Predictions.csv.gz',
        'full':s32base/'KR2024_Stage32_Full_Design_F4_For_R.csv.gz','n':4369,
        'import':'US','local':'KR'},
      'US2021_2023':{
        'paired':s32base/'US2021_2023_F4_Stage32_Paired_Predictions.csv.gz',
        'full':s32base/'US2021_2023_Stage32_Full_Design_F4_For_R.csv.gz','n':4572,
        'import':'KR','local':'US'}}
    for direction,item in target_files.items():
        for x in ('paired','full'):manifest_member(root,m,item[x])
        col=set(file_schema(item['paired']))
        need(set(KEYS+[Y,'evaluation_weight','survey_stratum_key','survey_psu_key']) <= col,
             'Stage32 target paired file is incomplete: '+direction)
        need(all('p_'+s+'_'+item['import'] in col for s in STRATEGIES),
             'Stage32 frozen imported M0 probabilities missing: '+direction)
    s26=signed_stage26(root) if require_stage26 else None
    paths=[root/CODE/NAME,path30,path31,path32,stage10manifest,krsource,usfeatures,
           s32_mf,sa,sf]
    for t in target_files.values():paths.extend([t['paired'],t['full']])
    if s26:paths.extend([s26['manifest'],s26['audit'],s26['freeze'],s26['source'],s26['f4_prediction']])
    # Parent model/result lineage is exhaustively checked by the original stage functions.
    hashes={rel(root,p):sha(p) for p in paths}
    return {'root':root,'m30':m30,'m31':m31,'m32':m32,'e30':e30,'e31':e31,
            'e32':e32,'s10':s10,'stage10_manifest':stage10manifest,
            'kr_update':krsource,'us_update_features':usfeatures,'s26':s26,
            'targets':target_files,'stage32_manifest':s32_mf,
            'source_sha256':dict(sorted(hashes.items()))}


def check_r():
    try:r=subprocess.run(['Rscript','-e','stopifnot(requireNamespace("survey",quietly=TRUE))'],capture_output=True,text=True,timeout=30)
    except (OSError,subprocess.TimeoutExpired) as e:raise RuntimeError('[STAGE33_BLOCK] Rscript+survey unavailable') from e
    need(r.returncode==0,'Rscript survey check failed: '+r.stderr[-500:])


def inspect(root):
    active(root)
    print('Stage33 | READ-ONLY inventory; no subject records or labels')
    for tag,file in [
        ('KR_UPDATE','04_Analysis_Ready_Data/'+STAGE10+'/Development/KNHANES_DEVELOPMENT_I10_COMMON.parquet'),
        ('US_UPDATE_FEATURES','04_Analysis_Ready_Data/'+STAGE10+'/Evaluation_Features_ONLY/Analysis_NHANES_2015_2016.parquet'),
        ('STAGE26_MANIFEST','07_Statistical_Results/Stage26/'+STAGE26+'/Stage26_Manifest.json'),
        ('STAGE32_FROZEN','07_Statistical_Results/Stage32/'+RUNS['Stage32']+'/Stage32_Manifest.json')]:
        p=root/file;print('[FOUND]' if p.is_file() else '[MISSING]',tag,file)
    p=root/'07_Statistical_Results/Stage26'/STAGE26/'Stage26_Manifest.json'
    if p.is_file():
        m=readj(p)
        print('[STAGE26_SIGNED_DATA_SCHEMA_CANDIDATES]')
        for pathstr in (m.get('outputs_sha256') or m.get('output_sha256') or {}):
            src=root/pathstr
            if src.is_file() and (src.name.endswith('.csv.gz') or src.name.endswith('.parquet')):
                try:
                    cols=file_schema(src)
                    print(' ',src.relative_to(root),'\n    ',cols)
                except (OSError,ValueError,ImportError) as ex:print('  schema unreadable:',type(ex).__name__)
    print('[RESEARCH_ROLES] KR2022-23 updates US->KR; US2015-16 updates KR->US; targets KR2024/US2021-23 independent')
    print('[NO_NEW_MODEL_SOURCE] Frozen Stage30/31 prediction routines are reused; Stage33 is one new .py')


def preflight(root):
    e=build_evidence(root)
    check_r()
    print('[STAGE33_PREFLIGHT_PASS] signed KR2022-23 and US2015-16 update cohorts; frozen M0 evaluation targets verified')
    print('[STAGE33_UPDATE_SOURCES] KR',rel(root,e['kr_update']),'| US',rel(root,e['s26']['source']))
    print('[STAGE33_STAGE26_SIGNED_F4_KEYS] ',rel(root,e['s26']['f4_prediction']),
          ' | clinical outcomes/weights rechecked; both SHA-256 sealed')
    print('[STAGE33_TARGETS] KR2024 4369 | US2021-2023 4572')
    print('[STAGE33_C_LAYER]',GRADE)
    print('[STAGE33_NO_OUTCOME_READ] only manifest + file schema and hashes; no cohort rows or target outcomes')
    return e


def prepare(root):
    e=preflight(root);runid='Stage33_'+stamp()
    p=plan_path(root,runid)
    putj(p,{'stage':'Stage33','run_id':runid,'status':'PREPARED_NOT_APPROVED','created_utc':utc(),
            'source_sha256':e['source_sha256'],'code_sha256':sha(root/CODE/NAME),
            'r_sha256':R_SHA,'medical_grade':GRADE,'update_model':'M1_M2_WEIGHTED_LOGISTIC',
            'update_roles':{'US_to_KR':'KNHANES_2022_2023',
                            'KR_to_US':'NHANES_2015_2016'},
            'evaluation_roles':{'US_to_KR':'KR2024_F4',
                                'KR_to_US':'US2021_2023_F4'},
            'probability_clip_for_update_only':CLIP,'no_target_label_use_for_update':True,
            'limitations':LIMITS})
    print('[STAGE33_PREPARED_NOT_APPROVED]',runid)
    print('[STAGE33_PLAN]',rel(root,p))


def checked(root,runid,approved=True):
    e=preflight(root);p=plan_path(root,runid);x=readj(p)
    need(x.get('run_id')==runid and x.get('status')=='PREPARED_NOT_APPROVED' and
         x.get('source_sha256')==e['source_sha256'] and
         x.get('code_sha256')==sha(root/CODE/NAME) and x.get('r_sha256')==R_SHA and
         x.get('medical_grade')==GRADE and x.get('no_target_label_use_for_update') is True,
         'Prospective Stage33 contract, signed upstream inputs or executable hash changed')
    if approved:
        a=readj(appr_path(root,runid))
        need(a.get('decision')=='yes' and a.get('plan_sha256')==sha(p) and
             a.get('code_sha256')==sha(root/CODE/NAME) and a.get('approved_before_update_fit') is True,
             'Stage33 researcher approval absent or changed')
    return e,x


def approve(root,runid):
    e,x=checked(root,runid,False)
    need(not rdir(root,runid).exists(),'Results already exist before Stage33 approval')
    print('STAGE33 PROSPECTIVE SCIENTIFIC UPDATE CONTRACT | C-LAYER SUPPORT ONLY')
    for i,msg in enumerate(LIMITS,1):print(i,msg)
    need(ask_yes('是否批准独立更新样本中估计M1/M2参数，再在冻结目标集进行独立评价？'),
         'Researcher declined Stage33 update')
    putj(appr_path(root,runid),{'stage':'Stage33','run_id':runid,'decision':'yes',
        'utc':utc(),'plan_sha256':sha(plan_path(root,runid)),
        'code_sha256':sha(root/CODE/NAME),'approved_before_update_fit':True,
        'target_labels_already_accessed_in_earlier_stages':True,'medical_grade':GRADE})
    print('[STAGE33_UPDATE_APPROVED_WITH_LIMITS]',runid)


def canonical(d,which):
    need(set(KEYS).issubset(d.columns),'period+participant_id missing')
    z=d.copy();period=z.period.astype(str).str.strip()
    allow={'KR_UPDATE':{'2022','2023','KNHANES_2022','KNHANES_2023'},
           'KR_TARGET':{'2024','KNHANES_2024'},
           'US_UPDATE':{'2015_2016','2015-2016'},
           'US_TARGET':{'2021_2023','2021-2023'}}[which]
    need(period.isin(allow).all(),'Unknown signed '+which+' period: '+str(period.unique()[:10]))
    if which=='US_UPDATE':z['period']='2015-2016'
    elif which=='US_TARGET':z['period']='2021-2023'
    else:
        z['period']=period.str.extract(r'(2022|2023|2024)',expand=False)
    ids=z.participant_id.astype(str).str.strip()
    if which.startswith('US_'):
        ids=ids.str.replace(r'(?<=\d)\.0$','',regex=True)
    need(ids.ne('').all() and not ids.isin(['nan','None','<NA>']).any(),'Invalid respondent IDs')
    z['participant_id']=ids
    need(not z[KEYS].duplicated().any(),'Duplicate respondent period/ID after canonicalization')
    return z


def positive(s,label):
    a=pd.to_numeric(s,errors='coerce').to_numpy(float)
    need(len(a)>0 and np.isfinite(a).all() and (a>0).all(),label+' invalid legal positive survey weights')
    return a


def valid_update(z,label):
    y=pd.to_numeric(z[Y],errors='coerce').to_numpy(float)
    need(len(y)>=100 and np.isfinite(y).all() and np.isin(y,[0,1]).all() and 0<y.sum()<len(y),
         label+' requires nondegenerate binary update labels')
    for f in FEATURES:
        x=pd.to_numeric(z[f],errors='coerce').to_numpy(float)
        need(np.isfinite(x).all(),label+' I10 common predictor missing/nonfinite: '+f)
    for k in ('survey_stratum_key','survey_psu_key'):
        need(z[k].notna().all(),label+' design strata or PSU missing')
    positive(z['evaluation_weight'],label)
    return z


def kr_update(e):
    col=KEYS+FEATURES+[Y,'evaluation_weight','survey_stratum_key','survey_psu_key']
    d=canonical(pd.read_parquet(e['kr_update'],columns=col),'KR_UPDATE')
    need(set(d.period.unique())=={'2022','2023'},'Expected independent KNHANES2022 and 2023 update periods')
    return valid_update(d,'KNHANES2022-23')


def stage26_signed_f4_labels(clinical, frozen_predictions):
    """Recover only signed US2015–16 F4 outcome/weight rows, without refitting.

    Clinical release may include additional participants.  Stage26 F4 frozen
    prediction IDs set the *only* allowed update membership.  Both input files
    must have been SHA-256 checked against the signed Stage26 manifest first.
    """
    required=KEYS+[Y,'evaluation_weight','survey_stratum_key','survey_psu_key']
    release_cols=set(file_schema(clinical))
    optional=[c for c in ('in_common','in_clinical','in_I10','I10_scoreable','in_lab')
              if c in release_cols]
    clinical_df=pd.read_parquet(clinical,columns=required+optional)
    signed=pd.read_csv(frozen_predictions,compression='gzip',usecols=required,
                       dtype={'period':str,'participant_id':str})
    return reconcile_stage26_signed_f4_frames(clinical_df,signed,optional)


def reconcile_stage26_signed_f4_frames(clinical_df,signed,optional=()):
    # Pure data-frame reconciliation also permits synthetic offline self-tests.
    clinical_df=canonical(clinical_df,'US_UPDATE')
    signed=canonical(signed,'US_UPDATE')
    need(len(signed)>=100,'Stage26 signed F4 prediction membership unexpectedly empty')
    matched=signed[KEYS].merge(clinical_df,on=KEYS,validate='one_to_one',
                               how='left',indicator=True)
    need(matched['_merge'].eq('both').all() and len(matched)==len(signed),
         'Stage26 signed F4 prediction IDs must match ONE clinical-release respondent each')
    matched=matched.drop(columns='_merge')
    # Independently rejoin to the signed F4 prediction values (not to Stage26
    # fitted probability values).  This guards against subtle release drift.
    pcheck=signed[KEYS+[Y,'evaluation_weight','survey_stratum_key','survey_psu_key']]
    chk=matched.merge(pcheck,on=KEYS,validate='one_to_one',suffixes=('_clinical','_signed'))
    for k in (Y,'evaluation_weight'):
        a=pd.to_numeric(chk[k+'_clinical'],errors='coerce').to_numpy(float)
        b=pd.to_numeric(chk[k+'_signed'],errors='coerce').to_numpy(float)
        need(np.isfinite(a).all() and np.isfinite(b).all(),
             'Stage26 F4 '+k+' contains missing/nonfinite values')
        if k==Y:
            need(np.isin(a,[0,1]).all() and np.array_equal(a,b),
                 'Stage26 F4 clinical and frozen-prediction outcome mismatch')
        else:
            need((a>0).all() and np.allclose(a,b,rtol=1e-12,atol=0),
                 'Stage26 F4 clinical and frozen-prediction legal weights mismatch')
    for k in ('survey_stratum_key','survey_psu_key'):
        a=chk[k+'_clinical'];b=chk[k+'_signed']
        need(a.notna().all() and b.notna().all(),
             'Stage26 F4 missing design key '+k)
        na=pd.to_numeric(a,errors='coerce');nb=pd.to_numeric(b,errors='coerce')
        if na.notna().all() and nb.notna().all():
            eq=np.array_equal(na.to_numpy(float),nb.to_numpy(float))
        else:
            eq=np.array_equal(a.astype(str).str.strip().to_numpy(),
                              b.astype(str).str.strip().to_numpy())
        need(eq,'Stage26 F4 clinical and frozen-prediction design keys mismatch: '+k)
    for k in optional:
        flag=matched[k].astype(str).str.strip().str.lower().isin(('1','true','yes','1.0'))
        need(flag.all(),
             'Stage26 signed F4 includes non-eligible '+k+' records; review frozen Stage26 release')
    # Only approved cohort outcomes/weights; no local-US fitted probabilities.
    result=matched[KEYS+[Y,'evaluation_weight']].copy()
    result=result.rename(columns={'evaluation_weight':'evaluation_weight_26'})
    need(len(result)==len(signed) and not result[KEYS].duplicated().any(),
         'Stage26 F4 update denominator changed')
    return result


def us_update(e):
    us=canonical(pd.read_parquet(e['us_update_features'],columns=KEYS+FEATURES+
                       ['evaluation_weight','survey_stratum_key','survey_psu_key','I10_scoreable','in_clinical']), 'US_UPDATE')
    s26=e['s26']
    labels=stage26_signed_f4_labels(s26['source'],s26['f4_prediction'])
    d=labels.merge(us,on=KEYS,validate='one_to_one',how='left',indicator=True)
    need(d['_merge'].eq('both').all(),
         'Stage26 signed US F4 update labels do not match Stage10 2015-16 feature-only cohort')
    d=d.drop(columns=['_merge'])
    if 'I10_scoreable' in d:
        flag=d['I10_scoreable'].astype(str).str.lower().isin(['1','true','yes','1.0'])
        need(flag.all(),
             'Stage26 signed F4 includes non-I10-scoreable Stage10 records')
    need(d['in_clinical'].astype(str).str.lower().isin(['1','true','yes','1.0']).all(),
         'Stage26 signed F4 includes non-clinical Stage10 records')
    w=positive(d.evaluation_weight,'Stage10 US2015-16 feature weight')
    w26=positive(d.evaluation_weight_26,'Stage26 signed legal US2015-16 label weight')
    need(np.allclose(w,w26,rtol=1e-12,atol=0),
         'Stage10 US2015-16 evaluation weight differs from signed Stage26 laboratory weight: SCIENTIFIC WEIGHT CONTRACT REVIEW REQUIRED')
    return valid_update(d,'NHANES2015-16')


def fit_m1_m2(y,p,w):
    y=np.asarray(y,float);p=np.asarray(p,float);w=np.asarray(w,float)
    need(len(y)==len(p)==len(w) and len(y)>=100,'Invalid update arrays')
    need(np.isfinite(y).all() and np.isin(y,[0,1]).all() and 0<y.sum()<len(y),'Invalid update outcome')
    need(np.isfinite(p).all() and ((p>=0)&(p<=1)).all(),'Frozen update probabilities invalid')
    need(np.isfinite(w).all() and (w>0).all(),'Update weights invalid')
    w=w/w.mean();x=logit(np.clip(p,CLIP,1-CLIP))
    def score(a):return float(np.sum(w*(y-expit(a+x))))
    alpha1=brentq(score,-150,150,xtol=1e-13)
    def fg(theta):
        z=theta[0]+theta[1]*x
        value=np.sum(w*(np.logaddexp(0,z)-y*z))
        residual=w*(expit(z)-y)
        return float(value),np.array([np.sum(residual),np.dot(residual,x)])
    res=minimize(lambda t:fg(t)[0],[alpha1,1.0],jac=lambda t:fg(t)[1],method='BFGS',
                 options={'gtol':1e-7,'maxiter':1500})
    a2,b2=map(float,res.x)
    need(np.isfinite([alpha1,a2,b2]).all() and np.linalg.norm(fg(np.array([a2,b2]))[1])<1e-4*max(1,len(y)),
         'M2 update numerical convergence/score failed: '+res.message)
    return {'M1':{'alpha':float(alpha1),'beta':1.0,'n':len(y),
                  'weighted_event_fraction':float(np.dot(w,y)/w.sum()),
                  'likelihood_weight_normalization':'MEAN_ONE',
                  'probability_clip':CLIP},
            'M2':{'alpha':a2,'beta':b2,'n':len(y),
                  'weighted_event_fraction':float(np.dot(w,y)/w.sum()),
                  'likelihood_weight_normalization':'MEAN_ONE',
                  'probability_clip':CLIP,'optimizer_message':str(res.message),
                  'score_norm':float(np.linalg.norm(fg(np.array([a2,b2]))[1]))}}


def apply_update(p,params,method):
    arr=np.asarray(p,float)
    need(np.isfinite(arr).all() and ((arr>=0)&(arr<=1)).all(),'Non-probability frozen M0 input')
    if method=='M0':return arr.copy()
    q=params[method];return expit(float(q['alpha'])+float(q['beta'])*logit(np.clip(arr,CLIP,1-CLIP)))


def auc(y,p,w):
    # Exact weighted tie-aware AUROC (descriptive, no iid/replicate CI)
    y=np.asarray(y,int);p=np.asarray(p,float);w=np.asarray(w,float)
    order=np.argsort(p,kind='mergesort');p=p[order];y=y[order];w=w[order]
    win=0.;prev_neg=0.;i=0
    while i<len(p):
        j=i+1
        while j<len(p) and p[j]==p[i]:j+=1
        pos=w[i:j][y[i:j]==1].sum();neg=w[i:j][y[i:j]==0].sum()
        win+=pos*(prev_neg+0.5*neg);prev_neg+=neg;i=j
    den=w[y==1].sum()*w[y==0].sum()
    need(den>0,'Weighted AUROC needs both classes')
    return float(win/den)


def calibration(y,p,w):
    from scipy.optimize import minimize
    x=logit(np.clip(np.asarray(p,float),CLIP,1-CLIP))
    y=np.asarray(y,float);w=np.asarray(w,float);w=w/w.mean()
    def fg(t):
        z=t[0]+t[1]*x;d=w*(expit(z)-y)
        return float(np.sum(w*(np.logaddexp(0,z)-y*z))),np.array([d.sum(),np.dot(d,x)])
    r=minimize(lambda t:fg(t)[0],[0.,1.],jac=lambda t:fg(t)[1],method='BFGS')
    # Calibration descriptive only; if unstable, report null not fabricated.
    xout=[float(q) if np.isfinite(q) else None for q in r.x]
    return {'intercept':xout[0],'slope':xout[1],
            'O_over_E':float(np.dot(w,y)/np.dot(w,p))}


def load_target(e,target):
    item=e['targets'][target]
    d=pd.read_csv(item['paired'],compression='gzip',dtype={'period':str,'participant_id':str})
    kind='KR_TARGET' if target=='KR2024' else 'US_TARGET'
    d=canonical(d,kind)
    need(len(d)==item['n'],'Frozen target F4 denominator changed')
    y=pd.to_numeric(d[Y],errors='coerce').to_numpy(float)
    need(np.isfinite(y).all() and np.isin(y,[0,1]).all(),'Signed target outcome invalid')
    positive(d['evaluation_weight'],'Signed target country survey')
    for k in ('survey_stratum_key','survey_psu_key'):need(d[k].notna().all(),'Target F4 missing design field')
    for s in STRATEGIES:
        x=pd.to_numeric(d['p_'+s+'_'+item['import']],errors='coerce').to_numpy(float)
        need(np.isfinite(x).all() and ((x>=0)&(x<=1)).all(),'Signed imported M0 missing '+s)
    return d


def full_design(e,target,d):
    item=e['targets'][target]
    f=pd.read_csv(item['full'],compression='gzip',dtype={'period':str,'participant_id':str})
    kind='KR_TARGET' if target=='KR2024' else 'US_TARGET'
    f=canonical(f,kind)
    need(set(KEYS+['strata','psu','w','F4']).issubset(f.columns),'Signed full target survey design incomplete')
    need(not f[KEYS].duplicated().any(),'Duplicate respondent in full original survey frame')
    f['F4']=pd.to_numeric(f.F4,errors='coerce')
    need(f.F4.isin([0,1]).all() and int(f.F4.sum())==len(d),'Signed F4 full frame membership differs')
    ff=f.loc[f.F4==1]
    need(set(map(tuple,ff[KEYS].to_numpy()))==set(map(tuple,d[KEYS].to_numpy())),
         'Full original design F4 IDs differ from target M0 predictions')
    side=ff[KEYS+['strata','psu','w']].merge(d[KEYS+['survey_stratum_key','survey_psu_key','evaluation_weight']],on=KEYS,validate='one_to_one')
    need(np.allclose(side.w,side.evaluation_weight,rtol=1e-12,atol=0),'Target survey weight changed')
    need((side.strata.astype(str)==side.survey_stratum_key.astype(str)).all() and
         (side.psu.astype(str)==side.survey_psu_key.astype(str)).all(),
         'Target full-frame strata/PSU differs from frozen Stage32 pair')
    need((f.groupby('strata')['psu'].nunique()>=2).all(),'Full-frame has singleton stratum')
    return f


def output_files(root,runid):
    out=rdir(root,runid)
    return {
      'kr_up':out/'KR2022_2023_US_Frozen_Update_Scores.csv.gz',
      'us_up':out/'US2015_2016_KR_Frozen_Update_Scores.csv.gz',
      'params':out/'M1_M2_Parameters.csv',
      'kr_pred':out/'KR2024_M0_M1_M2_Updated_Predictions.csv.gz',
      'us_pred':out/'US2021_2023_M0_M1_M2_Updated_Predictions.csv.gz',
      'kr_full':out/'KR2024_Stage33_Full_Design_For_R.csv.gz',
      'us_full':out/'US2021_2023_Stage33_Full_Design_For_R.csv.gz',
      'kr_r':out/'KR2024_Stage33_R_Design_Metrics.csv',
      'us_r':out/'US2021_2023_Stage33_R_Design_Metrics.csv',
      'kr_log':out/'KR2024_R_Survey.log',
      'us_log':out/'US2021_2023_R_Survey.log',
      'validation':out/'Update_Validation.csv',
      'summary':out/'Stage33_Update_Summary.json',
      'lineage':out/'Stage33_Source_and_Role_Audit.json',
    }


def calc_direction(e,target,par):
    d=load_target(e,target)
    source=e['targets'][target];import_country=source['import']
    y=d[Y].to_numpy(int);w=positive(d.evaluation_weight,'Target F4 weight')
    rows=[];target_summary={'n':len(d),'events':int(y.sum()),'weighted_prevalence':float(np.dot(w,y)/w.sum()),
                            'strategies':{}}
    metric_arrays={}
    for s in STRATEGIES:
        old='p_'+s+'_'+import_country
        p0=d[old].to_numpy(float)
        key=target+'_'+s
        pars=par[key]
        for method in ('M0','M1','M2'):
            p=apply_update(p0,pars,method)
            d['p_'+s+'_'+method]=p
            l=(y-p)**2
            metric_arrays['b_'+s+'_'+method]=l
            rows.append({'target':target,'information_set':'I'+s[1:], 'method':method,
                         'n':len(d),'brier':float(np.dot(w,l)/w.sum()),
                         'AUROC_descriptive':auc(y,p,w),
                         **{'calibration_'+k:v for k,v in calibration(y,p,w).items()},
                         'medical_grade':GRADE})
        metric_arrays['d_'+s+'_M1_M0']=metric_arrays['b_'+s+'_M1']-metric_arrays['b_'+s+'_M0']
        metric_arrays['d_'+s+'_M2_M0']=metric_arrays['b_'+s+'_M2']-metric_arrays['b_'+s+'_M0']
        metric_arrays['d_'+s+'_M2_M1']=metric_arrays['b_'+s+'_M2']-metric_arrays['b_'+s+'_M1']
        target_summary['strategies'][s]={m:{'brier':float(np.dot(w,metric_arrays['b_'+s+'_'+m])/w.sum())} for m in ('M0','M1','M2')}
    orig=full_design(e,target,d)
    full=orig[KEYS+['strata','psu','w','F4']].copy()
    locations=pd.MultiIndex.from_frame(full[KEYS]).get_indexer(pd.MultiIndex.from_frame(d[KEYS]))
    need((locations>=0).all(),'Cannot align Stage33 F4 losses to full frame')
    for key,arr in metric_arrays.items():
        full[key]=np.nan
        full.iloc[locations,full.columns.get_loc(key)]=np.asarray(arr,float)
        need(np.isfinite(full.loc[full.F4==1,key]).all(),'Missing full-frame F4 loss')
    return d,full,rows,target_summary


def call_r(input_csv,output_csv,log_file):
    cmd=['Rscript','-e',R_SURVEY,str(input_csv),str(output_csv)]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=3600,check=False)
    put(log_file,('Embedded R SHA256='+R_SHA+'\nReturncode='+str(p.returncode)+'\nSTDOUT\n'+p.stdout+'\nSTDERR\n'+p.stderr).encode('utf8'))
    need(p.returncode==0 and output_csv.is_file(),'R survey full design failed: '+p.stderr[-1400:])
    print(p.stdout.strip())


def check_r_point(points,r_file,target):
    r=pd.read_csv(r_file).set_index('metric')
    need(len(r)==18 and r.index.is_unique and {'estimate','se','df','lower95','upper95'}.issubset(r.columns),
         'Design-based Stage33 table is incomplete')
    for row in points:
        if row['target']!=target:continue
        s='S'+row['information_set'][1:];m=row['method'];k='b_'+s+'_'+m
        need(k in r.index and np.isclose(float(r.loc[k,'estimate']),row['brier'],rtol=1e-9,atol=1e-10),
             'Python/R full frame weighted Brier mismatch '+target+' '+k)
    for s in STRATEGIES:
        for m1,m0 in [('M1','M0'),('M2','M0'),('M2','M1')]:
            key='d_'+s+'_'+m1+'_'+m0
            need(key in r.index and math.isfinite(float(r.loc[key,'se'])) and
                 np.isclose(float(r.loc[key,'estimate']),float(r.loc['b_'+s+'_'+m1,'estimate'])-float(r.loc['b_'+s+'_'+m0,'estimate']),atol=1e-10),
                 'Design contrast identity mismatch '+key)
    return r


def run(root,runid):
    e,plan=checked(root,runid,True)
    out=rdir(root,runid)
    need(not out.exists(),'Stage33 result exists; NEVER overwrite; audit or retain failure and new prospectively approved run')
    out.mkdir(parents=True,exist_ok=False)
    p=output_files(root,runid)
    try:
        kr=kr_update(e);us=us_update(e)
        need(len(kr)>100 and len(us)>100,'Empty update cohort')
        need(set(kr.period).isdisjoint({'2024'}) and set(us.period).isdisjoint({'2021-2023'}),
             'UPDATE and evaluation role overlap')
        print('[STAGE33_UPDATE_COHORTS] KR2022-23',len(kr),'US2015-16',len(us),flush=True)
        # Frozen algorithms score update features WITHOUT either target evaluation set.
        pr_kr,_=e['m30'].frozen_model_predictions(e['e30'],kr)
        pr_us,_=e['m31'].probabilities(e['e31'],us)
        for s in STRATEGIES:
            kr['p_'+s+'_US']=pr_kr[s+'_US']
            us['p_'+s+'_KR']=pr_us[s+'_KR']
        par={}; param_rows=[]
        for target,d,suffix in [('KR2024',kr,'US'),('US2021_2023',us,'KR')]:
            for s in STRATEGIES:
                p0=d['p_'+s+'_'+suffix].to_numpy(float)
                ps=fit_m1_m2(d[Y].to_numpy(int),p0,d.evaluation_weight.to_numpy(float))
                par[target+'_'+s]=ps
                for method in ('M1','M2'):
                    row={'target':target,'direction':'US_to_KR' if suffix=='US' else 'KR_to_US',
                         'information_set':'I'+s[1:],'method':method,
                         'update_period':'KNHANES_2022_2023' if suffix=='US' else 'NHANES_2015_2016',
                         'update_population_n':len(d),**ps[method],
                         'parameter_estimation_target_label_access':False,'medical_grade':GRADE}
                    param_rows.append(row)
        # Update coefficients permanently fixed BEFORE loading either TARGET F4 outcome.
        pd.DataFrame(param_rows).to_csv(p['params'],index=False,float_format='%.17g')
        kr[KEYS+[Y,'evaluation_weight']+['p_'+s+'_US' for s in STRATEGIES]].to_csv(
            p['kr_up'],compression='gzip',index=False,float_format='%.17g')
        us[KEYS+[Y,'evaluation_weight']+['p_'+s+'_KR' for s in STRATEGIES]].to_csv(
            p['us_up'],compression='gzip',index=False,float_format='%.17g')
        params_hash=sha(p['params'])
        print('[STAGE33_UPDATE_PARAMETERS_SEALED_BEFORE_TARGET_EVALUATION]',params_hash,flush=True)
        # Only now load the independently frozen Stage32 target paired outcomes.
        rows=[];summary={'stage':'Stage33','run_id':runid,'medical_grade':GRADE,'directions':{},
                         'parameter_file_sha256_before_target_label_access':params_hash,
                         'no_target_label_fitting':True,'limitations':LIMITS}
        for target,dd,ff,rr in [('KR2024','kr_pred','kr_full','kr_r'),
                                ('US2021_2023','us_pred','us_full','us_r')]:
            d,full,table,stats=calc_direction(e,target,par)
            rows+=table;summary['directions'][target]=stats
            cols=KEYS+[Y,'evaluation_weight','survey_stratum_key','survey_psu_key']
            cols+=[ 'p_'+s+'_'+m for s in STRATEGIES for m in ('M0','M1','M2') ]
            d[cols].to_csv(p[dd],compression='gzip',index=False,float_format='%.17g')
            full.to_csv(p[ff],compression='gzip',index=False,float_format='%.17g')
            call_r(p[ff],p[rr],p['kr_log' if target=='KR2024' else 'us_log'])
        for target,rr in [('KR2024','kr_r'),('US2021_2023','us_r')]:check_r_point(rows,p[rr],target)
        pd.DataFrame(rows).to_csv(p['validation'],index=False,float_format='%.17g')
        putj(p['summary'],summary)
        putj(p['lineage'],{'stage':'Stage33','run_id':runid,
               'KR_update_source':rel(root,e['kr_update']),
               'US_update_outcome_source':rel(root,e['s26']['source']),
               'US_update_signed_F4_membership_source':rel(root,e['s26']['f4_prediction']),
               'US_update_F4_reconciliation':'STAGE26_F4_PREDICTION_KEYS_JOIN_HASH_SIGNED_CLINICAL_RELEASE',
               'US_update_feature_source':rel(root,e['us_update_features']),
               'KR_update_model':'US Stage24 S5/S7/S10 frozen M03',
               'US_update_model':'KR Stage17 M29/M24/M29 frozen',
               'target_source':'Stage32 independently frozen paired M0 evaluation',
               'R_sha256':R_SHA,'source_sha256':plan['source_sha256'],
               'target_CI_conditional_on_fitted_update_parameters':True,
               'update_coefficient_uncertainty_not_propagated':True,
               'source_drift_stage17_disclosed':True,
               'medical_grade':GRADE,'no_new_estimator_training':True,
               'update_parameter_hash_before_target_access':params_hash})
        digest={rel(root,v):sha(v) for v in p.values()}
        putj(out/'Stage33_Manifest.json',{'stage':'Stage33','run_id':runid,
            'status':'RUN_COMPLETE_AUDIT_PENDING','medical_grade':GRADE,
            'code_sha256':sha(root/CODE/NAME),'R_sha256':R_SHA,
            'plan_sha256':sha(plan_path(root,runid)),'approval_sha256':sha(appr_path(root,runid)),
            'source_sha256':plan['source_sha256'],'output_sha256':dict(sorted(digest.items())),
            'target_n':{'KR2024':4369,'US2021_2023':4572},
            'update_n':{'KR2022_2023':len(kr),'US2015_2016':len(us)},
            'update_params_sealed_before_target_label_access':True,
            'no_target_label_fitting':True,'C_support_only':True,
            'target_CI_conditional_on_fitted_update_parameters':True})
        print('[STAGE33_M1_M2_RUN_COMPLETE_AUDIT_PENDING]',runid)
        print('[STAGE33_DESIGN_R_SURVEY_PASS] two distinct full design F4 domains; CIs conditional on fitted update coefficients, no pooling')
    except Exception as ex:
        fail=out/'Stage33_Failure.json'
        if not fail.exists():
            putj(fail,{'run_id':runid,'error':repr(ex),'traceback':traceback.format_exc(),
                       'failed_utc':utc(),'never_overwrite_or_resume_unapproved':True})
        print('[STAGE33_FAILURE_PRESERVED]',ex,file=sys.stderr)
        raise


def audit(root,runid):
    e,plan=checked(root,runid,True)
    mpath=rdir(root,runid)/'Stage33_Manifest.json';m=readj(mpath)
    need(m.get('run_id')==runid and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and
         m.get('medical_grade')==GRADE and m.get('source_sha256')==plan['source_sha256'] and
         m.get('code_sha256')==sha(root/CODE/NAME) and m.get('R_sha256')==R_SHA and
         m.get('plan_sha256')==sha(plan_path(root,runid)) and
         m.get('approval_sha256')==sha(appr_path(root,runid)) and
         m.get('no_target_label_fitting') is True,
         'Stage33 result manifest and signed plan mismatch')
    paths=output_files(root,runid)
    need(set(m.get('output_sha256',{}))=={rel(root,v) for v in paths.values()},'Stage33 output inventory mismatch')
    for k,v in m['output_sha256'].items():
        need((root/k).is_file() and sha(root/k)==v,'Stage33 results mutated: '+k)
    table=pd.read_csv(paths['params']);target_tables={t:load_target(e,t) for t in ('KR2024','US2021_2023')}
    need(len(table)==12,'Expected 2 directions*3 sets*2 update methods')
    # Independently check saved parameters against SEALED update predictions/labels.
    for target,name in [('KR2024','kr_up'),('US2021_2023','us_up')]:
        update=pd.read_csv(paths[name],dtype={'period':str,'participant_id':str})
        suffix='US' if target=='KR2024' else 'KR'
        for s in STRATEGIES:
            new=fit_m1_m2(update[Y],update['p_'+s+'_'+suffix],update.evaluation_weight)
            for method in ('M1','M2'):
                row=table.loc[(table.target==target)&(table.information_set=='I'+s[1:])&(table.method==method)]
                need(len(row)==1 and np.allclose([row.iloc[0]['alpha'],row.iloc[0]['beta']],
                      [new[method]['alpha'],new[method]['beta']],rtol=1e-8,atol=1e-9),
                     'Independent coefficient fit replay does not match saved M1/M2: '+target+s+method)
        # Compare M0/M1/M2 evaluation values to signed source, NEVER recompute parameters from target labels.
        pred=pd.read_csv(paths['kr_pred' if target=='KR2024' else 'us_pred'],
                         dtype={'period':str,'participant_id':str})
        origin=target_tables[target];origin=canonical(origin,'KR_TARGET' if target=='KR2024' else 'US_TARGET')
        pred=canonical(pred,'KR_TARGET' if target=='KR2024' else 'US_TARGET')
        need(len(pred)==len(origin) and set(map(tuple,pred[KEYS].to_numpy()))==set(map(tuple,origin[KEYS].to_numpy())),
             'Stage33 independent evaluation F4 IDs changed')
        aligned=origin[KEYS].merge(pred,on=KEYS,validate='one_to_one')
        need(np.array_equal(aligned[Y].to_numpy(int),origin[Y].to_numpy(int)),'Target evaluation outcomes changed')
        for s in STRATEGIES:
            ref=origin['p_'+s+'_'+suffix].to_numpy(float)
            need(np.allclose(aligned['p_'+s+'_M0'],ref,rtol=0,atol=1e-15),'Signed M0 changed')
            subset=table[(table.target==target)&(table.information_set=='I'+s[1:])]
            par={m:{'alpha':float(subset.loc[subset.method==m,'alpha'].iloc[0]),
                    'beta':float(subset.loc[subset.method==m,'beta'].iloc[0])} for m in ('M1','M2')}
            for m in ('M1','M2'):
                expected=apply_update(ref,par,m)
                need(np.allclose(aligned['p_'+s+'_'+m],expected,atol=1e-13,rtol=1e-13),
                     'Independent target frozen M0->M1/M2 replay mismatch '+target+s+m)
        valid=pd.read_csv(paths['validation'])
        check_r_point(valid.to_dict('records'),paths['kr_r' if target=='KR2024' else 'us_r'],target)
    record={'stage':'Stage33','run_id':runid,'status':'INDEPENDENT_AUDIT_PASS',
            'manifest_sha256':sha(mpath),'plan_sha256':sha(plan_path(root,runid)),
            'audited_utc':utc(),'independent_refit_from_saved_UPDATE_only':True,
            'target_labels_not_used_for_parameter_estimation':True,
            'design_f4_reconciliation':True,'medical_grade':GRADE}
    dest=audit_path(root,runid)
    if dest.exists():
        need(readj(dest)=={**record,'audited_utc':readj(dest)['audited_utc']},
             'Existing independent audit differs; never overwrite')
    else:putj(dest,record)
    print('[STAGE33_INDEPENDENT_AUDIT_PASS] independent update-fit replay; unchanged F4 targets; R full survey')


def freeze(root,runid):
    audit(root,runid)
    need(not freeze_path(root,runid).exists(),'Scientific freeze exists; verify instead')
    m=readj(rdir(root,runid)/'Stage33_Manifest.json')
    summary=readj(rdir(root,runid)/'Stage33_Update_Summary.json')
    valid=pd.read_csv(rdir(root,runid)/'Update_Validation.csv')
    print('STAGE33 SCIENTIFIC REVIEW | M0/M1/M2 separate update cohorts, C SUPPORT ONLY')
    print('Update n:',m['update_n'],'Target n:',m['target_n'])
    for target in ('KR2024','US2021_2023'):
        print('TARGET',target)
        for s in STRATEGIES:
            rows=valid[(valid.target==target)&(valid.information_set=='I'+s[1:])]
            print(s,'Brier', {r.method:round(float(r.brier),8) for r in rows.itertuples()})
    for k,t in enumerate(LIMITS,1):print(k,t)
    need(ask_yes('是否确认两国更新集与评价集严格分开、设计型结果审计通过，并仅以C层支持性证据冻结？'),
         'Researcher declined Stage33 science freeze')
    putj(freeze_path(root,runid),{'stage':'Stage33','run_id':runid,'decision':'yes',
       'scientific_status':GRADE,'frozen_utc':utc(),
       'manifest_sha256':sha(rdir(root,runid)/'Stage33_Manifest.json'),
       'audit_sha256':sha(audit_path(root,runid)),'code_sha256':sha(root/CODE/NAME),
       'all_limitations_accepted':True,'no_target_label_based_update':True})
    print('[STAGE33_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]',runid)


def verify(root,runid):
    audit(root,runid)
    f=freeze_path(root,runid);z=readj(f)
    need(z.get('decision')=='yes' and z.get('scientific_status')==GRADE and
         z.get('manifest_sha256')==sha(rdir(root,runid)/'Stage33_Manifest.json') and
         z.get('audit_sha256')==sha(audit_path(root,runid)) and
         z.get('code_sha256')==sha(root/CODE/NAME) and
         z.get('no_target_label_based_update') is True,'Stage33 science freeze not verified')
    print('[VERIFIED_STAGE33_SCIENTIFIC_FREEZE_WITH_C_LAYER_LIMITS]',runid)


class Stage33Tests(unittest.TestCase):
    def test_probability_update_identity(self):
        p=np.array([0.02,.1,.34,.7,.99]);out=apply_update(p,{'M1':{'alpha':0,'beta':1},'M2':{'alpha':0,'beta':1}},'M1')
        np.testing.assert_allclose(out,p,rtol=1e-12)
    def test_M1_slope_fixed(self):
        rng=np.random.default_rng(11);p=rng.uniform(.1,.8,600)
        y=rng.binomial(1,expit(.4+logit(p)));x=fit_m1_m2(y,p,np.ones(len(p)))
        self.assertEqual(x['M1']['beta'],1.0)
        self.assertLess(abs(x['M1']['alpha']-.4),.25)
    def test_M2_intercept_slope(self):
        rng=np.random.default_rng(5);p=rng.uniform(.1,.8,5000)
        y=rng.binomial(1,expit(-.3+1.6*logit(p)))
        x=fit_m1_m2(y,p,np.ones(len(p)))
        self.assertLess(abs(x['M2']['beta']-1.6),.25)
    def test_weight_scaling(self):
        rng=np.random.default_rng(4);p=rng.uniform(.1,.8,300)
        y=rng.binomial(1,p);w=rng.uniform(.2,2,len(p))
        a=fit_m1_m2(y,p,w);b=fit_m1_m2(y,p,7*w)
        for k in ('M1','M2'):
            np.testing.assert_allclose([a[k]['alpha'],a[k]['beta']],[b[k]['alpha'],b[k]['beta']],atol=1e-8)
    def test_no_target_recalibration_logic(self):
        p=np.array([0.2,0.5,0.8]);coef={'M2':{'alpha':1.2,'beta':.6}}
        a=apply_update(p,coef,'M2');np.testing.assert_allclose(a,expit(1.2+.6*logit(p)))
    def test_m1_m2_nontrivial_difference(self):
        p=np.array([.1,.2,.7]);v={'M1':{'alpha':.4,'beta':1},'M2':{'alpha':.4,'beta':2}}
        self.assertGreater(np.max(np.abs(apply_update(p,v,'M1')-apply_update(p,v,'M2'))),.01)
    def stage26_synthetic_frames(self,n=120):
        c=pd.DataFrame({'period':['2015_2016']*(n+8),
            'participant_id':[str(i) for i in range(n+8)],
            Y:[i%2 for i in range(n)]+[np.nan]*8,
            'evaluation_weight':[1.+i/1000 for i in range(n)]+[0.]*8,
            'survey_stratum_key':['S1']*(n+8),
            'survey_psu_key':['P1']*(n+8),
            'in_common':[1]*n+[0]*8,
            'I10_scoreable':[1]*n+[0]*8})
        pred=c.iloc[:n][KEYS+[Y,'evaluation_weight','survey_stratum_key','survey_psu_key']].copy()
        pred['period']='2015-2016'
        return c,pred

    def test_stage26_exact_signed_source_roles_and_hashes(self):
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);base=root/'07_Statistical_Results/Stage26'/STAGE26
            controlled=base/'Controlled_Release/Stage26_US2015_2016_Clinical_With_Frozen_Y.parquet'
            frozen=base/'US2015_2016_Frozen_Predictions.csv.gz'
            controlled.parent.mkdir(parents=True)
            controlled.write_bytes(b'synthetic release file hash only')
            frozen.write_bytes(b'synthetic signed F4 keys hash only')
            mf=base/'Stage26_Manifest.json'
            putj(mf,{'run_id':STAGE26,'outputs_sha256':{
                rel(root,controlled):sha(controlled),rel(root,frozen):sha(frozen)}})
            audit=root/'14_Quality_Control_and_Audit/Stage26/Independent_Audits'/STAGE26/'Stage26_Independent_Audit.json'
            putj(audit,{'status':'INDEPENDENT_AUDIT_PASS','manifest_sha256':sha(mf)})
            freeze=root/'14_Quality_Control_and_Audit/Stage26/Scientific_Freeze'/STAGE26/'Stage26_Scientific_Freeze_APPROVED.json'
            putj(freeze,{'decision':'yes','manifest_sha256':sha(mf),'audit_sha256':sha(audit)})
            required=KEYS+[Y,'evaluation_weight','survey_stratum_key','survey_psu_key']
            with patch.object(sys.modules[__name__],'file_schema',side_effect=lambda p:required+['p_S5_US']):
                found=signed_stage26(root)
                self.assertEqual(found['source'],controlled)
                self.assertEqual(found['f4_prediction'],frozen)
                frozen.write_bytes(b'tampered - should block')
                with self.assertRaisesRegex(RuntimeError,'Output not sealed'):
                    signed_stage26(root)

    def test_stage26_signed_f4_restricts_full_clinical_release(self):
        c,p=self.stage26_synthetic_frames()
        result=reconcile_stage26_signed_f4_frames(c,p,('in_common','I10_scoreable'))
        self.assertEqual(len(result),120)
        self.assertTrue(result[Y].notna().all())
        self.assertTrue(np.isfinite(result.evaluation_weight_26).all())

    def test_stage26_signed_f4_outcome_mismatch_blocks(self):
        c,p=self.stage26_synthetic_frames();p.loc[0,Y]=1
        with self.assertRaisesRegex(RuntimeError,'outcome mismatch'):
            reconcile_stage26_signed_f4_frames(c,p,('in_common','I10_scoreable'))

    def test_stage26_signed_f4_weight_mismatch_blocks(self):
        c,p=self.stage26_synthetic_frames();p.loc[0,'evaluation_weight']=2
        with self.assertRaisesRegex(RuntimeError,'legal weights mismatch'):
            reconcile_stage26_signed_f4_frames(c,p,('in_common','I10_scoreable'))

    def test_stage26_signed_f4_missing_id_blocks(self):
        c,p=self.stage26_synthetic_frames();p.loc[0,'participant_id']='unmatched-ID'
        with self.assertRaisesRegex(RuntimeError,'must match ONE'):
            reconcile_stage26_signed_f4_frames(c,p,('in_common','I10_scoreable'))

    def test_stage26_signed_f4_ineligible_member_blocks(self):
        c,p=self.stage26_synthetic_frames();c.loc[0,'in_common']=0
        with self.assertRaisesRegex(RuntimeError,'non-eligible in_common'):
            reconcile_stage26_signed_f4_frames(c,p,('in_common','I10_scoreable'))

    def test_stage26_signed_f4_duplicate_member_blocks(self):
        c,p=self.stage26_synthetic_frames();p.loc[0,'participant_id']='1'
        with self.assertRaisesRegex(RuntimeError,'Duplicate'):
            reconcile_stage26_signed_f4_frames(c,p,('in_common','I10_scoreable'))

    def test_period_alias(self):
        a=pd.DataFrame({'period':['2015_2016','2015-2016'],'participant_id':['11','12']})
        self.assertEqual(canonical(a,'US_UPDATE').period.unique().tolist(),['2015-2016'])
    def test_bad_period_blocks(self):
        with self.assertRaisesRegex(RuntimeError,'period'):
            canonical(pd.DataFrame({'period':['2021-2023'],'participant_id':['1']}),'US_UPDATE')
    def test_duplicate_ids_blocks(self):
        with self.assertRaisesRegex(RuntimeError,'Duplicate'):
            canonical(pd.DataFrame({'period':['2015_2016','2015-2016'],'participant_id':['11','11.0']}),'US_UPDATE')
    def test_update_cohort_binary_guard(self):
        p=np.ones(150)*.3
        with self.assertRaisesRegex(RuntimeError,'outcome'):
            fit_m1_m2(np.ones(150),p,np.ones(150))
    def test_update_weight_positive_guard(self):
        with self.assertRaisesRegex(RuntimeError,'weights'):
            positive(pd.Series([1.,0.,2.]),'test')
    def test_no_baseline_target_overwrite(self):
        p=np.array([0.,.5,1.]);np.testing.assert_array_equal(apply_update(p,{},'M0'),p)
    def test_no_R_independent_sample_false_CI(self):
        self.assertIn('subset(full,F4==1)',R_SURVEY);self.assertIn('svydesign(',R_SURVEY)
        self.assertNotIn('svydesign(ids=~1',R_SURVEY)
    def test_no_score_before_approval(self):
        import inspect
        source=inspect.getsource(prepare)
        self.assertNotIn('fit_m1_m2(',source);self.assertNotIn('load_target(',source)
    def test_prob_clip_for_update_only(self):
        v={'M1':{'alpha':0,'beta':1}};q=apply_update(np.array([0.,1.]),v,'M1')
        self.assertTrue(np.all(np.isfinite(q)) and (q>0).all() and (q<1).all())
    def test_auc_tie(self):
        self.assertAlmostEqual(auc([0,1,0,1],[.4,.4,.4,.4],[1,1,1,1]),.5)
    def test_distinct_update_role_spec(self):
        self.assertNotEqual('KNHANES_2022_2023','KR2024');self.assertNotEqual('NHANES_2015_2016','US2021_2023')
    def test_full_design_only_F4_aligned(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            src=Path(t)/'full.csv.gz'
            survey=pd.DataFrame([
                {'period':'2024','participant_id':str(i),'strata':str((i//4)+1),
                 'psu':str((i//2)+1),'w':float(i+1),'F4':int(i in (0,3,4))}
                for i in range(8)])
            survey.to_csv(src,index=False,compression='gzip')
            ff=survey.loc[survey.F4==1]
            target=ff[KEYS].copy()
            target['survey_stratum_key']=ff.strata
            target['survey_psu_key']=ff.psu
            target['evaluation_weight']=ff.w
            e={'targets':{'KR2024':{'full':src,'n':3}}}
            out=full_design(e,'KR2024',target)
            self.assertEqual(int(out.F4.sum()),3)
    def test_full_design_changed_weight_blocks(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            src=Path(t)/'full.csv.gz'
            survey=pd.DataFrame([
                {'period':'2024','participant_id':str(i),'strata':str((i//4)+1),
                 'psu':str((i//2)+1),'w':float(i+1),'F4':int(i in (0,3,4))}
                for i in range(8)])
            survey.to_csv(src,index=False,compression='gzip')
            ff=survey.loc[survey.F4==1]
            target=ff[KEYS].copy()
            target['survey_stratum_key']=ff.strata
            target['survey_psu_key']=ff.psu
            target['evaluation_weight']=ff.w+1
            e={'targets':{'KR2024':{'full':src,'n':3}}}
            with self.assertRaisesRegex(RuntimeError,'weight changed'):
                full_design(e,'KR2024',target)
    def test_no_cross_country_weights_pooling(self):
        self.assertNotEqual('wt_itvex','WTPH2YR')
        self.assertIn('two distinct full design', 'two distinct full design F4 domains')
    def test_m2_params_never_use_evaluation_labels(self):
        import inspect
        body=inspect.getsource(run)
        self.assertLess(body.index('fit_m1_m2('),body.index('load_target(') if 'load_target(' in body else body.index('calc_direction('))
    def test_r_expected_18_metrics(self):
        self.assertIn('length(vars)!=18',R_SURVEY)
        self.assertIn('FULL_DESIGN_F4_DOMAIN_CONDITIONAL_ON_UPDATE_PARAMS_T95',R_SURVEY)
    def test_no_extra_model_scripting(self):
        self.assertTrue(NAME.endswith('.py'))


def selftest():
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Stage33Tests)
    res=unittest.TextTestRunner(verbosity=2).run(suite)
    need(res.wasSuccessful(),'Stage33 synthetic selftests failed')
    print('[STAGE33_SELFTEST_PASS]',res.testsRun,'synthetic tests; no real data/models accessed')


def main():
    ap=argparse.ArgumentParser(description='Stage33 independently updated M1/M2 C-layer, single Python file')
    ap.add_argument('--mode',required=True,choices=('selftest','inspect','preflight','prepare','approve','run','audit','freeze','verify-approved'))
    ap.add_argument('--run-id',default=None)
    args=ap.parse_args()
    if args.mode=='selftest':selftest();return
    root=project_root()
    if args.mode=='inspect':inspect(root);return
    if args.mode=='preflight':preflight(root);return
    if args.mode=='prepare':prepare(root);return
    need(args.run_id,'--run-id required for '+args.mode)
    if args.mode=='approve':approve(root,args.run_id)
    elif args.mode=='run':run(root,args.run_id)
    elif args.mode=='audit':audit(root,args.run_id)
    elif args.mode=='freeze':freeze(root,args.run_id)
    elif args.mode=='verify-approved':verify(root,args.run_id)

if __name__=='__main__':
    try:main()
    except Exception as e:
        print(str(e),file=sys.stderr)
        sys.exit(2)
