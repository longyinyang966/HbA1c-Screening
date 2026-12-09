#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage34 | Cross-national measurement/overlap/I9 sensitivity | C-layer only.

FULL standalone Stage34 main program.
One Stage, one source file. NO patch import and NO supplementary .py files.
The previous version used a directory glob to reject multiple filenames starting
with Stage34, which incorrectly blocked valid use. This rebuilt version binds
execution to the exact canonical Stage34 source path, signed in each approval.
Standalone survey implementation is embedded R text;
Rscript and CRAN survey are external analysis dependencies.

IMPORTANT SCIENTIFIC GATE: Stage24A's independently frozen I9 models alone do NOT
suffice for an equal-algorithm I9-vs-I10 or I7-vs-I9 comparison. This script
requires an independently audited, SHA-sealed Stage24A-linked *prediction export*
with I7/I9/I10 scores from the SAME frozen M24/M29 algorithm under the SAME
country-specific development/refit settings for BOTH independent targets.
It refuses to substitute an I10 champion of another algorithm. If this input
has not been produced, inspect works, but preflight is intentionally BLOCKED.

Usage:
  python 'Stage 34_Cross_National_Measurement_Overlap_and_I9_Sensitivity.py' --mode selftest
  python ... --mode inspect|preflight|prepare
  python ... --mode approve|run|audit|freeze|verify-approved --run-id Stage34_...

The target-scoring subworkflow is integrated in THIS SINGLE Stage34 source:
  score-inspect -> score-preflight -> score-prepare -> score-approve ->
  score-run -> score-audit -> score-freeze -> score-verify-approved
Then run original Stage34: preflight -> prepare -> approve -> run -> audit -> freeze -> verify-approved.
No retrospective approval or modification of Stage17/24/24A/24B/29-33.
"""
from __future__ import annotations
import argparse
import importlib.util
import importlib.metadata
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import traceback
import unittest

import numpy as np
import pandas as pd

STAGE='Stage34'
NAME='Stage 34_Cross_National_Measurement_Overlap_and_I9_Sensitivity.py'
CODE=Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
RESULTS=Path('07_Statistical_Results/Stage34')
QC=Path('14_Quality_Control_and_Audit/Stage34')
RUNS={'Stage29':'Stage29_20261119T124845_152538Z',
      'Stage32':'Stage32_20261119T142131_210357Z',
      'Stage33':'Stage33_20261119T160045_419235Z',
      'Stage25':'Stage25_20261119T021331_983705Z',
      'Stage28':'Stage28_20261119T081933_755689Z'}
GRADE='C_SUPPORT_ONLY_WITH_CAVEATS'
KEYS=['period','participant_id']
Y='Y_HbA1c_ge_5p7_candidate'
ALGOS=('M24','M29')
TARGETS=('KR2024','US2021_2023')
SETS={
 'I5':['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker'],
 'I7':['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker',
       'I7_education_3level','I7_hypertension_history'],
 'I9':['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker',
       'I7_education_3level','I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg'],
 'I10':['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker',
       'I7_education_3level','I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg',
       'I10_sedentary_min_day']}
RUN_RE=re.compile(r'^Stage34_\d{8}T\d{6}_\d{6}Z$')
I9_CONTRACT=QC/'Input_Contracts'/'Stage34_I9_Same_Algorithm_Scoring_Contract.json'
S24A='Stage24A_20261118T133119_982876Z'
S24B='Stage24B_20261119T171207_601427Z'
S17='Stage17_20261117T114840580832Z'
S24='Stage24_20261118T121245_246704Z'
US_STAGE19_NAME='Stage 19_US_Foldwise_Preprocessing_30_Methods_and_Eligibility.py'
US_STAGE24_NAME='Stage 24_US_Champion_Bridge_Refit_and_Transfer_Update_Freeze.py'
US_STAGE19_SERIALIZATION_ALIAS='stage19_frozen_stage20'
# These are the historical, exact module identities used when signed Korean
# Stage13/14/15 workers imported the verified Stage12 FoldwiseTransform.
# Stage17 refits and Stage24A I9 bundles may additionally use the aliases
# below. Only these explicit names may resolve to signed Stage12 bytes.
KR_STAGE12_SERIALIZATION_ALIASES=(
    'stage12_signed_stage13',
    'stage12_signed_stage14',
    'stage12_signed_stage15',
    'stage12_signed_for_stage24a',
    'stage12_signed_for_stage24b',
    'stage12_frozen_for_stage17',
    'stage12_signed_for_stage17',
    'stage12_signed_for_stage24b_worker',
)
SCORE_RUN_RE=re.compile(r'^Stage34Score_\d{8}T\d{6}_\d{6}Z$')
SCORE_TASKS={'KR2024': {'M24': {'I7':'M24_I7','I9':'M24_I9','I10':'M24_I10'}, 'M29': {'I7':'M29_I7','I9':'M29_I9','I10':'M29_I10'}},
             'US2021_2023': {'M24': {'I7':'S7_KR','I9':'M24_I9','I10':'BR_M24_I10'}, 'M29': {'I7':'BR_M29_I7','I9':'M29_I9','I10':'S10_KR'}}}

LIMITS=[
 'Stage34 is C-layer supportive measurement and input ablation analysis, NOT proof of US/KR instrument, HbA1c or causal equivalence.',
 'I9 is exactly I7 plus SBP and DBP; sedentary minutes is excluded. No I9 outcome-based winner selection or retroactive original pre-registration.',
 'I9/I10 comparisons and I7->I9 blood-pressure increment require the same frozen source country and exact M24/M29 algorithm for all I7/I9/I10 scores on identical target persons.',
 'Stage24A I9 bundles and corresponding I7/I10 same-algorithm development refits must have independent prospective audit; NEVER substitute S10 championship algorithms or refit on targets.',
 'KR2024 n=4369 uses Korean wt_itvex; US2021-2023 n=4572 uses US WTPH2YR; full separate strata/PSU original designs and F4 domains are retained.',
 'Stage29 marginal 1st-99th percentile shared support is a descriptive sensitivity domain, NOT high-dimensional positivity, measurement harmonization or causal comparability.',
 'Brier and paired difference 95% design intervals are unadjusted descriptive intervals using full survey frames with F4 subset; no multiplicity or non-design AUROC/calibration CIs are asserted.',
 'Top20% case capture here is only a prespecified descriptive same-population score sensitivity, not Stage35 decision utility or clinical implementation proof.',
 'F4 is I10-complete by definition. F4 conditional scoreability is NOT full-population operational coverage; all-cohort fallback is not inferred from F4.',
 'Stage33 M1/M2 update parameter uncertainty is not propagated here; this stage never changes M0/M1/M2 or re-estimates those parameters.',
 'Stage17 source-hash drift and potentially imperfect AutoGluon sample-weight consumption remain disclosed; Korean vs US strategies may differ in algorithms.',
 'Target HbA1c labels were previously released in Stage25/28. Approval here is prospective only for this new sensitivity comparison.',
 'Local yes/no is a recorded researcher declaration, not cryptographic human identity verification.'
]

R_CODE=r'''
args <- commandArgs(trailingOnly=TRUE)
if(length(args)!=2)stop("R input/output arguments missing")
if(!requireNamespace("survey",quietly=TRUE))stop("R survey is required")
suppressPackageStartupMessages(library(survey))
options(survey.lonely.psu="fail", survey.adjust.domain.lonely=FALSE)
d <- read.csv(args[[1]],check.names=FALSE,stringsAsFactors=FALSE)
base <- c("period","participant_id","strata","psu","w","F4","support_I9","support_I10")
if(!all(base%in%names(d)))stop("Original full design/F4/support columns missing")
if(anyDuplicated(d[c("period","participant_id")]))stop("Duplicate full design IDs")
if(anyNA(d$w)||any(!is.finite(d$w))||any(d$w<=0))stop("Invalid full design weights")
if(anyNA(d$strata)||anyNA(d$psu))stop("Invalid full design strata/PSU")
if(anyNA(d$F4)||!all(d$F4%in%c(0,1)))stop("Invalid F4")
for(s in c("support_I9","support_I10"))if(anyNA(d[[s]])||!all(d[[s]]%in%c(0,1)))stop("Invalid support")
if(any(tapply(d$psu,d$strata,function(z)length(unique(z)))<2))stop("Singleton full design PSU")
metric <- c(paste0("b_",rep(c("M24","M29"),each=3),"_I",rep(c(7,9,10),2)),
            paste0("d_",rep(c("M24","M29"),each=2),"_",rep(c("7_9","9_10"),2)),
            paste0("t_S",c(5,7,10)))
if(!all(metric%in%names(d)))stop("Stage34 outcome-independent paired loss columns missing")
for(m in metric)if(anyNA(d[[m]][d$F4==1])||any(!is.finite(d[[m]][d$F4==1])))stop(paste("Missing F4 metric",m))
full <- svydesign(ids=~psu,strata=~strata,weights=~w,nest=TRUE,data=d)
df <- as.numeric(degf(full));if(!is.finite(df)||df<=0)stop("Invalid design df")
get <- function(k,domain){
  sub <- if(domain=="F4")subset(full,F4==1) else
         if(domain=="I9")subset(full,F4==1&support_I9==1) else
         subset(full,F4==1&support_I10==1)
  r <- svymean(as.formula(paste0("~",k)),sub,na.rm=FALSE)
  val <- as.numeric(coef(r)[1]);se <- as.numeric(SE(r)[1]);crit <- qt(.975,df)
  if(!is.finite(val)||!is.finite(se))stop(paste("Survey domain invalid",domain,k))
  data.frame(domain=domain,metric=k,estimate=val,se=se,df=df,
    lower95=val-crit*se,upper95=val+crit*se,
    method="FULL_FRAME_F4_DOMAIN_UNADJUSTED_SUPPORTIVE_T95")
}
out <- list();for(k in metric)out[[length(out)+1]] <- get(k,"F4")
for(domain in c("I9","I10"))for(k in c("t_S5","t_S7","t_S10"))
   out[[length(out)+1]] <- get(k,domain)
res <- do.call(rbind,out)
for(alg in c("M24","M29")){
  g <- function(k)res$estimate[res$metric==k & res$domain=="F4"]
  if(abs(g(paste0("d_",alg,"_7_9"))-(g(paste0("b_",alg,"_I7"))-g(paste0("b_",alg,"_I9"))))>1e-10)stop("I7/I9 identity")
  if(abs(g(paste0("d_",alg,"_9_10"))-(g(paste0("b_",alg,"_I9"))-g(paste0("b_",alg,"_I10"))))>1e-10)stop("I9/I10 identity")
}
write.csv(res,args[[2]],row.names=FALSE)
cat("[STAGE34_R_FULL_SURVEY_F4_SUPPORT_PASS] full=",nrow(d)," f4=",sum(d$F4==1)," df=",df,"\n",sep="")
'''
R_SHA=hashlib.sha256(R_CODE.encode('utf-8')).hexdigest()


def need(ok,why):
    if not bool(ok): raise RuntimeError('[STAGE34_BLOCK] '+str(why))
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def utc():return datetime.now(timezone.utc).isoformat()
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for x in iter(lambda:f.read(1024*1024),b''):h.update(x)
    return h.hexdigest()
def jb(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False,default=str)+'\n').encode('utf-8')
def put(p,b):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(b)
def putj(p,v):put(p,jb(v))
def readj(p):
    need(Path(p).is_file(),'Missing JSON '+str(p))
    x=json.loads(Path(p).read_text(encoding='utf-8-sig'))
    need(isinstance(x,dict),'Expected JSON dictionary '+str(p))
    return x
def rel(root,p):
    p=Path(p).resolve();root=root.resolve()
    need(p.is_relative_to(root),'Path escapes project: '+str(p))
    return p.relative_to(root).as_posix()
def root_from_source():
    code=Path(__file__).resolve()
    for root in code.parents:
        if (root/CODE/NAME).resolve()==code and (root/'07_Statistical_Results').is_dir():return root
    raise RuntimeError('[STAGE34_BLOCK] Place the single Stage34 .py in the existing project stages folder')
def active(root, source_path=None):
    """Bind execution to the exact canonical source; never count backup filenames.

    Integrity is enforced by SHA-256 in every prospective plan and approval.
    Residual historical scripts do not constitute an active executor; the
    operator's actual Python entrypoint is the only authority here.
    """
    expected=root/CODE/NAME
    executing=Path(__file__ if source_path is None else source_path)
    need(expected.is_file() and executing.resolve()==expected.resolve(),
         'Stage34 must execute the canonical stages/Stage 34_Cross_National_Measurement_Overlap_and_I9_Sensitivity.py')
    need('svydesign(' in R_CODE and 'subset(full,F4==1' in R_CODE,
         'Embedded R full survey design source missing')

def paths(root,run):
    need(bool(RUN_RE.fullmatch(run or '')),'Invalid run ID')
    out=root/RESULTS/run;qc=root/QC
    return {'out':out,'plan':qc/'Contracts'/run/'Stage34_Prospective_Sensitivity_Plan.json',
            'approval':qc/'Approvals'/run/'Stage34_Sensitivity_Approval.json',
            'audit':qc/'Independent_Audits'/run/'Stage34_Independent_Audit.json',
            'freeze':qc/'Scientific_Freeze'/run/'Stage34_Scientific_Freeze_APPROVED.json'}

def parent(root,s):
    rid=RUNS[s];base=root/'07_Statistical_Results'/s/rid
    mf=base/(s+'_Manifest.json')
    ap=root/'14_Quality_Control_and_Audit'/s/'Independent_Audits'/rid/(s+'_Independent_Audit.json')
    fr=root/'14_Quality_Control_and_Audit'/s/'Scientific_Freeze'/rid/(s+'_Scientific_Freeze_APPROVED.json')
    m=readj(mf);a=readj(ap);z=readj(fr)
    need(m.get('run_id')==rid and m.get('stage')==s and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING',s+' signed run changed')
    need(a.get('status')=='INDEPENDENT_AUDIT_PASS' and a.get('manifest_sha256')==sha(mf),s+' independent audit not bound')
    need(z.get('decision')=='yes' and z.get('manifest_sha256')==sha(mf) and z.get('audit_sha256')==sha(ap),s+' scientific freeze not bound')
    need((z.get('scientific_status') if s in ('Stage29','Stage33') else z.get('medical_grade'))==GRADE, s+' frozen C-layer status changed')
    need(m.get('medical_grade')==GRADE or (s=='Stage29' and m.get('medical_grade')==GRADE),s+' medical C grade mismatch')
    digests=m.get('output_sha256') or m.get('outputs_sha256')
    need(isinstance(digests,dict) and len(digests)>1,s+' missing signed outputs map')
    for k,h in digests.items():
        p=root/k
        need(p.is_file() and rel(root,p)==k and sha(p)==h,s+' signed output mutated: '+str(k))
    return {'base':base,'manifest':mf,'audit':ap,'freeze':fr,'meta':m,'hashes':digests}

def signed_member(root,info,path):
    p=Path(path)
    need(p.is_file() and info['hashes'].get(rel(root,p))==sha(p),'Not frozen output: '+str(p))
    return p

def schema(p):
    if str(p).endswith('.csv.gz'):
        with gzip.open(p,'rt',encoding='utf-8-sig') as f:return next(csv.reader(f))
    if str(p).endswith('.csv'):
        with Path(p).open('r',encoding='utf-8-sig') as f:return next(csv.reader(f))
    import pyarrow.parquet as pq
    return pq.read_schema(p).names

def periodize(d,target):
    out=d.copy();need(set(KEYS).issubset(out.columns),'Missing participant keys')
    per=out.period.astype(str).str.strip()
    if target=='KR2024':need(per.isin({'2024','KNHANES_2024'}).all(),'Unknown KR2024 period');per[:]='2024'
    else:need(per.isin({'2021_2023','2021-2023'}).all(),'Unknown US2021–23 period');per[:]='2021-2023'
    out['period']=per
    out['participant_id']=out.participant_id.astype(str).str.strip()
    need(out['participant_id'].ne('').all() and not out[KEYS].duplicated().any(),'Duplicate/empty target keys')
    return out

def scan_stage24a(root):
    hits=[]
    for base in [root/'07_Statistical_Results/Stage24A',root/'05_Modeling_and_Validation',root/'14_Quality_Control_and_Audit/Stage24A']:
        if base.exists():
            hits.extend(str(p.relative_to(root)) for p in base.rglob('Stage24A_Freeze_Manifest.json'))
    return sorted(set(hits))

def input_contract(root):
    p=root/I9_CONTRACT
    need(p.is_file(),
       'Stage24A same-algorithm I7/I9/I10 signed target-score contract is absent: '+rel(root,p)+
       '; must obtain actual Stage24A frozen model/score interface; DO NOT fabricate or substitute champion I10')
    c=readj(p)
    need(c.get('status')=='INDEPENDENTLY_AUDITED_FROZEN_SAME_ALGORITHM_SCORES' and
         c.get('medical_grade')==GRADE and c.get('no_target_labels_used_to_fit_I9_or_comparators') is True and
         c.get('I9_equals_I7_plus_SBP_DBP_no_sedentary') is True and
         c.get('same_algorithms')==list(ALGOS), 'Stage24A score contract scientific definition mismatch')
    source=c.get('stage24a',{})
    refs={}
    for k in ('manifest','audit','freeze'):
        val=source.get(k,{});q=root/val.get('path','')
        need(q.is_file() and rel(root,q)==val.get('path') and sha(q)==val.get('sha256'), 'Stage24A signed '+k+' mismatch')
        refs[k]=readj(q)
    need(refs['manifest'].get('stage')=='Stage24A' and
         refs['manifest'].get('run_id')==S24A and
         refs['audit'].get('counts')=={'SUCCEEDED':4,'FAILED':0} and
         refs['audit'].get('verification')=='SOURCE_HASHES_AND_SUCCESSFUL_MODELS_DISK_RELOADED' and
         refs['audit'].get('manifest_sha256')==source['manifest']['sha256'] and
         refs['freeze'].get('decision')=='yes' and
         refs['freeze'].get('status')=='STAGE24A_SCIENTIFIC_FREEZE_WITH_LIMITS' and
         refs['freeze'].get('counts')=={'SUCCEEDED':4,'FAILED':0} and
         refs['freeze'].get('manifest_sha256')==source['manifest']['sha256'] and
         refs['freeze'].get('source_code_sha256')==refs['manifest'].get('source_code_sha256'),
         'Stage24A actual frozen audit/approval chain inconsistent')
    # Stage24B was introduced after the original Stage34 draft.  It must be
    # independently frozen before US-source I7/I10 counterpart predictions.
    bsrc=c.get('stage24b',{})
    bref={}
    for k in ('manifest','audit','freeze'):
        entry=bsrc.get(k,{})
        q=root/entry.get('path','')
        need(q.is_file() and rel(root,q)==entry.get('path') and sha(q)==entry.get('sha256'),
             'Stage24B signed '+k+' absent/mutated')
        bref[k]=readj(q)
    need(bref['manifest'].get('stage')=='Stage24B' and bref['manifest'].get('run_id')==S24B and
         bref['manifest'].get('counts')=={'SUCCEEDED':4,'FAILED':0} and
         bref['audit'].get('status')=='INDEPENDENT_AUDIT_PASS' and
         bref['audit'].get('manifest_sha256')==bsrc['manifest']['sha256'] and
         bref['freeze'].get('status')=='STAGE24B_SCIENTIFIC_FREEZE_WITH_LIMITS' and
         bref['freeze'].get('decision')=='yes' and
         bref['freeze'].get('manifest_sha256')==bsrc['manifest']['sha256'] and
         bref['freeze'].get('audit_sha256')==bsrc['audit']['sha256'],
         'Stage24B four US comparison models not scientifically frozen')
    need(isinstance(c.get('targets'),dict) and set(c['targets'])==set(TARGETS), 'Both independent target scores required')
    required=set(KEYS)|{f'p_{a}_{i}' for a in ALGOS for i in ('I7','I9','I10')}
    files={}
    for target,detail in c['targets'].items():
        need(detail.get('source_country')==('US' if target=='KR2024' else 'KR'), 'I9 model source not the foreign frozen country')
        p=root/detail.get('path','')
        need(p.is_file() and rel(root,p)==detail.get('path') and sha(p)==detail.get('sha256'), 'I9 target score file changed')
        need(required.issubset(set(schema(p))), 'I9 signed same-algo I7/I9/I10 prediction columns missing: '+target)
        need(not any(s in set(schema(p)) for s in [Y,'HbA1c','hba1c']), 'I9 score export must be label-free')
        files[target]=p
    # A signed score export alone is not sufficient: the scoring MANIFEST,
    # audit, and scientific FREEZE must form one immutable approval chain.
    manifest_entry=c.get('scoring_manifest',{})
    manifest_file=root/manifest_entry.get('path','')
    need(manifest_file.is_file() and rel(root,manifest_file)==manifest_entry.get('path')
         and sha(manifest_file)==manifest_entry.get('sha256'),
         'Stage34 scoring manifest missing, moved or modified')
    score_manifest=readj(manifest_file)
    need(score_manifest.get('stage')=='Stage34' and
         score_manifest.get('score_run_id')==c.get('score_run_id') and
         score_manifest.get('status')=='SCORING_COMPLETE_AUDIT_PENDING' and
         score_manifest.get('score_export_sha256')=={t:c['targets'][t]['sha256'] for t in TARGETS} and
         score_manifest.get('no_target_outcome_read_or_target_model_fit') is True,
         'Stage34 scoring manifest is inconsistent with the signed label-free exports')
    # Scoring must be independently audited, after model freeze and before Stage34
    # evaluation approval. An input producer audit links exact score-file hashes.
    audit=c.get('scoring_audit',{});q=root/audit.get('path','')
    need(q.is_file() and sha(q)==audit.get('sha256') and rel(root,q)==audit.get('path'), 'Independent I9 scoring export audit absent')
    v=readj(q)
    need(v.get('status')=='INDEPENDENT_AUDIT_PASS' and
         v.get('stage24a_manifest_sha256')==source['manifest']['sha256'] and
         v.get('stage24b_manifest_sha256')==bsrc['manifest']['sha256'] and
         v.get('score_manifest_sha256')==manifest_entry['sha256'] and
         v.get('score_export_sha256')=={t:c['targets'][t]['sha256'] for t in TARGETS} and
         v.get('same_frozen_algorithm_and_development_only_I7_I9_I10') is True and
         v.get('no_target_label_based_scoring_or_selection') is True and
         v.get('score_labels_absent') is True,
         'Stage34 I9 score audit does not certify provenance, target-label isolation and exact output bytes')
    freeze_entry=c.get('score_freeze',{})
    freeze_file=root/freeze_entry.get('path','')
    need(freeze_file.is_file() and rel(root,freeze_file)==freeze_entry.get('path') and
         sha(freeze_file)==freeze_entry.get('sha256'),
         'Stage34 independently scored input has no unchanged scientific freeze')
    freeze_record=readj(freeze_file)
    need(freeze_record.get('status')=='STAGE34_LABEL_FREE_SCORING_SCIENTIFIC_FREEZE_WITH_LIMITS' and
         freeze_record.get('decision')=='yes' and
         freeze_record.get('score_run_id')==c.get('score_run_id') and
         freeze_record.get('score_manifest_sha256')==manifest_entry['sha256'] and
         freeze_record.get('audit_sha256')==audit['sha256'] and
         freeze_record.get('code_sha256')==sha(root/CODE/NAME) and
         freeze_record.get('medical_grade')==GRADE and
         freeze_record.get('no_target_outcomes_read') is True,
         'Stage34 scoring contract has no valid researcher-approved scientific freeze')
    return c,files,p

def evidence(root,require_i9=True):
    active(root)
    parents={s:parent(root,s) for s in ('Stage29','Stage32','Stage33')}
    p29=parents['Stage29'];p32=parents['Stage32'];p33=parents['Stage33']
    need(p33['meta'].get('no_target_label_fitting') is True,'Stage33 fitted on evaluation labels')
    overlap=signed_member(root,p29,p29['base']/'Overlap_Analysis.json')
    med=signed_member(root,p29,p29['base']/'Cross_National_Eligibility.json')
    o=readj(overlap);m=readj(med)
    need(o.get('not_a_joint_covariate_density_or_causal_positivity_test') is True and
         m.get('status')=='SUPPORT_ONLY_WITH_CAVEATS' and
         o.get('does_not_certify_same_variable_meaning_across_countries') is True,
         'Stage29 source medical support grade was upgraded')
    s29hash=p29['meta'].get('input_sha256',{})
    feature_paths={
     'KR2024':root/'07_Statistical_Results/Stage25'/RUNS['Stage25']/'Controlled_Release/Stage25_KR2024_F4_Clinical_Release.parquet',
     'US2021_2023':root/'07_Statistical_Results/Stage28'/RUNS['Stage28']/'Controlled_Release/Stage28_US2021_2023_Clinical_With_Frozen_Y.parquet'}
    for target,path in feature_paths.items():
        need(path.is_file() and s29hash.get(rel(root,path))==sha(path), 'Stage29 signed feature clinical release mutated '+target)
        need(set(KEYS+SETS['I10']).issubset(schema(path)), 'Stage29 signed features schema missing '+target)
    pairs={};full={}
    for code,target in [('KR2024','KR2024'),('US2021_2023','US2021_2023')]:
        folder=p32['base']; p=folder/(code+'_F4_Stage32_Paired_Predictions.csv.gz')
        f=folder/(code+'_Stage32_Full_Design_F4_For_R.csv.gz')
        pairs[target]=signed_member(root,p32,p);full[target]=signed_member(root,p32,f)
        cols=set(schema(p));need(set(KEYS+[Y,'evaluation_weight','survey_stratum_key','survey_psu_key']).issubset(cols), 'Stage32 pair schema incomplete')
        source='US' if target=='KR2024' else 'KR';local='KR' if target=='KR2024' else 'US'
        need(all(f'p_S{n}_{c}' in cols for n in (5,7,10) for c in (source,local)), 'Stage32 frozen M0/local probabilities incomplete')
        need(set(KEYS+['strata','psu','w','F4']).issubset(schema(f)), 'Stage32 full-frame survey source incomplete')
    i9=None;files={}
    if require_i9:i9,files,_=input_contract(root)
    sources=[p29['manifest'],p29['audit'],p29['freeze'],p32['manifest'],p32['audit'],p32['freeze'],
             p33['manifest'],p33['audit'],p33['freeze'],overlap,med,*feature_paths.values(),*pairs.values(),*full.values(),root/CODE/NAME]
    if require_i9:
        sources.extend([root/I9_CONTRACT,*files.values(),root/i9['scoring_audit']['path'],
                        root/i9['scoring_manifest']['path'],root/i9['score_freeze']['path']])
        sources.extend(root/i9['stage24a'][k]['path'] for k in ('manifest','audit','freeze'))
        sources.extend(root/i9['stage24b'][k]['path'] for k in ('manifest','audit','freeze'))
    hashes={rel(root,p):sha(p) for p in sources}
    return {'parents':parents,'overlap':o,'feature_paths':feature_paths,'pairs':pairs,'full':full,
            'scores':files,'i9_contract':i9,'source_sha256':dict(sorted(hashes.items()))}

def r_ready():
    try:z=subprocess.run(['Rscript','-e','stopifnot(requireNamespace("survey",quietly=TRUE))'],capture_output=True,text=True,timeout=30)
    except (FileNotFoundError,subprocess.TimeoutExpired) as ex:raise RuntimeError('[STAGE34_BLOCK] Rscript plus survey unavailable') from ex
    need(z.returncode==0,'R survey unavailable: '+z.stderr[-500:])

def inspect(root):
    print('Stage34 | READ-ONLY source/dependency inventory (no respondent values)')
    for s in ('Stage29','Stage32','Stage33'):
        p=root/'07_Statistical_Results'/s/RUNS[s]/(s+'_Manifest.json')
        print('[FOUND]' if p.is_file() else '[MISSING]',s,'signed result',rel(root,p))
    print('[STAGE24A_MANIFEST_CANDIDATES]',scan_stage24a(root))
    print('[STAGE24B_FROZEN_EXPECTED]',S24B)
    print('[STAGE34_I9_SCORE_INPUT_CONTRACT]', 'FOUND' if (root/I9_CONTRACT).is_file() else 'MISSING',str(I9_CONTRACT))
    print('[I9_REQUIRED] Stage24A frozen M24/M29 I9 PLUS identical-algorithm I7/I10 development-only comparator scores for both independent F4 targets')
    print('[I9_COLUMNS] period,participant_id,'+','.join(f'p_{a}_{i}' for a in ALGOS for i in ('I7','I9','I10')))
    print('[I9_SCORING_PROVENANCE] Stage24A manifest/audit/freeze and independently audited label-free target-score exports MUST be SHA-signed; see module documentation and contract checks')
    print('[EMBEDDED_R_SURVEY_SHA256]',R_SHA)
    print('[NO_NEW_TRAINING] Stage34 refuses unsanctioned I9 refit or S10 champion as a same-algorithm comparator')
    print('[NEXT] First use --mode score-inspect and --mode score-preflight; formal --mode preflight requires audited scores')

def preflight(root):
    e=evidence(root,True)
    r_ready()
    print('[STAGE34_PREFLIGHT_PASS] Stage29/32/33 frozen; Stage24A same-algo label-free I7/I9/I10 scores independently audited and hash-verified')
    print('[STAGE34_TARGETS] KR2024 4369 | US2021-2023 4572')
    print('[STAGE34_GRADE]',GRADE)
    print('[STAGE34_NO_TARGET_OUTCOME_READ] Paths, hashes, JSON contracts and schemas only')
    return e

def plan(root,run):return paths(root,run)['plan']
def approval(root,run):return paths(root,run)['approval']
def auditpath(root,run):return paths(root,run)['audit']
def freezepath(root,run):return paths(root,run)['freeze']
def ask_yes(msg):
    try:v=input(msg+' 输入 yes/no：').strip().lower()
    except EOFError as ex:raise RuntimeError('[STAGE34_BLOCK] Interactive researcher decision required') from ex
    need(v in ('yes','no'),'Only yes/no allowed')
    return v=='yes'

def prepare(root):
    e=preflight(root);run='Stage34_'+stamp();q=plan(root,run)
    putj(q,{'stage':STAGE,'run_id':run,'status':'PREPARED_NOT_APPROVED','created_utc':utc(),
            'source_sha256':e['source_sha256'],'code_sha256':sha(root/CODE/NAME),
            'R_sha256':R_SHA,'grade':GRADE,'limits':LIMITS,
            'scope':['I9_same_algorithm','I7_to_I9','I9_vs_I10','overlap_restriction','measurement_risk','F4_conditional_scoreability'],
            'stage24a_scoring_contract':rel(root,root/I9_CONTRACT),
            'no_training_no_target_label_based_selection':True})
    print('[STAGE34_PREPARED_NOT_APPROVED]',run)
    print('[STAGE34_PLAN]',rel(root,q))

def checked(root,run,require_approval=True):
    e=preflight(root);p=readj(plan(root,run))
    need(p.get('run_id')==run and p.get('source_sha256')==e['source_sha256'] and
         p.get('code_sha256')==sha(root/CODE/NAME) and p.get('R_sha256')==R_SHA and
         p.get('status')=='PREPARED_NOT_APPROVED' and p.get('limits')==LIMITS,
         'Stage34 prospective source/code/analysis plan changed')
    if require_approval:
        a=readj(approval(root,run))
        need(a.get('decision')=='yes' and a.get('plan_sha256')==sha(plan(root,run)) and
             a.get('code_sha256')==sha(root/CODE/NAME),'Stage34 researcher approval changed')
    return e,p

def approve(root,run):
    checked(root,run,False)
    need(not paths(root,run)['out'].exists(),'Results already exist prior to approval')
    for i,t in enumerate(LIMITS,1):print(i,t)
    need(ask_yes('是否批准严格同算法I7/I9/I10、测量与共同支持的C层敏感性分析？'),'Researcher declined')
    putj(approval(root,run),{'stage':STAGE,'run_id':run,'decision':'yes','recorded_utc':utc(),
        'plan_sha256':sha(plan(root,run)),'code_sha256':sha(root/CODE/NAME),
        'local_yes_no_only':True})
    print('[STAGE34_SENSITIVITY_APPROVED_WITH_LIMITS]',run)

def score_keys(d,target):
    z=periodize(d,target)
    need(not any(col in z.columns for col in (Y,'HbA1c','hba1c')),'Target outcome must never enter frozen I9 score input')
    prob_cols=[f'p_{a}_{i}' for a in ALGOS for i in ('I7','I9','I10')]
    need(set(prob_cols).issubset(z.columns),'Same frozen M24/M29 I7/I9/I10 score matrix incomplete')
    for k in prob_cols:
        v=pd.to_numeric(z[k],errors='coerce').to_numpy(float)
        need(np.isfinite(v).all() and ((v>=0)&(v<=1)).all(),'Invalid frozen sensitivity probability '+k)
        z[k]=v
    return z

def support_masks(features,variable_summary):
    v={x['feature']:x for x in variable_summary}
    need(set(v)==set(SETS['I10']),'Stage29 original 10 construct support table changed')
    masks={}
    for f,item in v.items():
        if item['kind']=='categorical':
            cats=set(item['shared_categories']);m=features[f].astype(str).str.strip().isin(cats).to_numpy(bool)
        elif item['kind']=='continuous':
            bounds=item['intersect_q01_q99'];x=pd.to_numeric(features[f],errors='coerce').to_numpy(float)
            need(np.isfinite(x).all(),'Nonfinite Stage29 support numeric value '+f)
            m=np.zeros(len(x),dtype=bool) if bounds is None else ((x>=bounds[0])&(x<=bounds[1]))
        else:raise RuntimeError('[STAGE34_BLOCK] Unknown Stage29 feature type')
        masks[f]=m
    return {key:np.logical_and.reduce([masks[f] for f in fields]) for key,fields in SETS.items()}

def coverage_f4(d):
    # F4 is already all I10-scoreable. Never infer full-clinical-population coverage.
    return {'F4_n':int(len(d)),'conditional_F4_input_scoring_fraction':{k:1.0 for k in SETS},
            'full_clinical_coverage':'NOT_ESTIMATED_FROM_F4',
            'dynamic_stepdown_policy':'I10 then I7 then I5 then unscoreable',
            'cannot_estimate_stepdown_from_I10_common_F4':True}

def top_weighted_capture(y,p,w,q=.2):
    y=np.asarray(y,float);p=np.asarray(p,float);w=np.asarray(w,float)
    need(len(y)==len(p)==len(w)>0 and (w>0).all() and np.isfinite(w).all() and
         np.isfinite(p).all() and np.isin(y,[0,1]).all() and 0<q<1,'Invalid TopK inputs')
    need(float(np.dot(w,y))>0,'No target events')
    order=np.argsort(-p,kind='mergesort');x=p[order];ww=w[order];yy=y[order]
    budget=q*ww.sum();num=0.;i=0
    while i<len(x) and budget>0:
        j=i+1
        while j<len(x) and x[j]==x[i]:j+=1
        mass=ww[i:j].sum();fraction=min(1.,budget/mass)
        num+=fraction*np.dot(ww[i:j],yy[i:j]);budget-=fraction*mass;i=j
    return float(num/np.dot(w,y))

def auc(y,p,w):
    y=np.asarray(y,int);p=np.asarray(p,float);w=np.asarray(w,float)
    ix=np.argsort(p,kind='mergesort');y=y[ix];p=p[ix];w=w[ix]
    count=0.;neg=0.;i=0
    while i<len(p):
        j=i+1
        while j<len(p) and p[j]==p[i]:j+=1
        wp=w[i:j][y[i:j]==1].sum();wn=w[i:j][y[i:j]==0].sum()
        count+=wp*(neg+wn*.5);neg+=wn;i=j
    den=w[y==1].sum()*w[y==0].sum();need(den>0,'AUROC requires both classes')
    return float(count/den)

def target_data(e,target):
    d=periodize(pd.read_csv(e['pairs'][target],compression='gzip',dtype={'period':str,'participant_id':str,'survey_stratum_key':str,'survey_psu_key':str}),target)
    expected=4369 if target=='KR2024' else 4572
    need(len(d)==expected,'Stage32 frozen F4 n differs')
    y=pd.to_numeric(d[Y],errors='coerce').to_numpy(float)
    w=pd.to_numeric(d.evaluation_weight,errors='coerce').to_numpy(float)
    need(np.isfinite(y).all() and np.isin(y,[0,1]).all() and np.isfinite(w).all() and (w>0).all(), 'F4 Y or weight invalid')
    feature_cols=KEYS+SETS['I10']+(['F4'] if target=='KR2024' else [])
    f=periodize(pd.read_parquet(e['feature_paths'][target],columns=feature_cols),target)
    if target=='KR2024':f=f[pd.to_numeric(f.F4,errors='coerce').eq(1)].drop(columns='F4')
    need(not f[KEYS].duplicated().any(),'Duplicate Stage29 release keys')
    f=d[KEYS].merge(f,on=KEYS,how='left',validate='one_to_one',indicator=True,sort=False)
    need(f['_merge'].eq('both').all(),'Signed Stage29 feature F4 target keys mismatch')
    f=f.drop(columns='_merge')
    masks=support_masks(f,e['overlap']['variable_summary'])
    stage29=e['overlap']['information_set_joint_marginal_support'][target]
    for k,m in masks.items():
        actual=float(np.average(m.astype(float),weights=w))
        ref=stage29[k]['all_features_in_marginal_shared_support_weighted_fraction']
        need(int(m.sum())==stage29[k]['all_features_in_marginal_shared_support_n'] and
             abs(actual-ref)<1e-10,'Stage29 independent common support mask mismatch '+target+k)
    s=score_keys(pd.read_csv(e['scores'][target],compression='gzip',dtype={'period':str,'participant_id':str}),target)
    need(len(s)==len(d) and set(map(tuple,s[KEYS].to_numpy()))==set(map(tuple,d[KEYS].to_numpy())),
         'Stage24A I9 I7 I10 score export not same F4 participants')
    s=d[KEYS].merge(s,on=KEYS,validate='one_to_one',sort=False)
    need(len(s)==len(d),'I9 signed score reordering failed')
    return d,f,s,masks

def full_frame(e,target,d,masks,losses):
    f=periodize(pd.read_csv(e['full'][target],compression='gzip',dtype={'period':str,'participant_id':str,'strata':str,'psu':str}),target)
    need(len(f)>len(d) and set(KEYS+['strata','psu','w','F4']).issubset(f.columns),'Invalid original full frame')
    flag=pd.to_numeric(f.F4,errors='coerce').to_numpy(float)
    need(np.isin(flag,[0,1]).all() and int(flag.sum())==len(d),'Stage32 original F4 membership changed')
    f4=f.loc[flag==1,KEYS+['strata','psu','w']]
    side=d[KEYS+['survey_stratum_key','survey_psu_key','evaluation_weight']].merge(f4,on=KEYS,validate='one_to_one',indicator=True)
    need(len(side)==len(d) and side['_merge'].eq('both').all(),'Original survey F4 identities changed')
    need(np.allclose(side.evaluation_weight.astype(float),side.w.astype(float),rtol=1e-12,atol=0), 'Full-frame weights changed')
    need((side.survey_stratum_key.astype(str)==side.strata.astype(str)).all() and
         (side.survey_psu_key.astype(str)==side.psu.astype(str)).all(), 'Survey PSU/stratum identity changed')
    result=f[KEYS+['strata','psu','w','F4']].copy()
    idx=pd.MultiIndex.from_frame(result[KEYS]).get_indexer(pd.MultiIndex.from_frame(d[KEYS]))
    need((idx>=0).all() and len(np.unique(idx))==len(d),'Full survey alignment invalid')
    for key,values in [('support_I9',masks['I9'].astype(float)),('support_I10',masks['I10'].astype(float)),*losses.items()]:
        result[key]=0. if key.startswith('support_') else np.nan
        result.iloc[idx,result.columns.get_loc(key)]=np.asarray(values,float)
    need(int(result.F4.sum())==len(d),'Full survey F4 count altered')
    return result

def results_for_target(e,target):
    d,features,scores,masks=target_data(e,target)
    y=d[Y].to_numpy(int);w=d.evaluation_weight.to_numpy(float)
    loss={};rows=[]
    for algorithm in ALGOS:
        ps={info:scores[f'p_{algorithm}_{info}'].to_numpy(float) for info in ('I7','I9','I10')}
        for info,p in ps.items():
            v=(y-p)**2;loss[f'b_{algorithm}_{info}']=v
            rows.append({'target':target,'algorithm':algorithm,'information_set':info,'n_F4':len(d),
               'weighted_brier':float(np.average(v,weights=w)),
               'AUROC_descriptive_NO_CI':auc(y,p,w),
               'Top20_capture_descriptive_NO_CI':top_weighted_capture(y,p,w),
               'mean_prediction_descriptive':float(np.average(p,weights=w)),
               'O_over_E_descriptive_NO_CI':float(np.average(y,weights=w)/np.average(p,weights=w)),
               'medical_grade':GRADE})
        loss[f'd_{algorithm}_7_9']=loss[f'b_{algorithm}_I7']-loss[f'b_{algorithm}_I9']
        loss[f'd_{algorithm}_9_10']=loss[f'b_{algorithm}_I9']-loss[f'b_{algorithm}_I10']
    src='US' if target=='KR2024' else 'KR';local='KR' if src=='US' else 'US'
    for n in (5,7,10):
        loss[f't_S{n}']=(y-d[f'p_S{n}_{src}'].to_numpy(float))**2-(y-d[f'p_S{n}_{local}'].to_numpy(float))**2
    full=full_frame(e,target,d,masks,loss)
    summary={'target':target,'F4_n':len(d),'weighted_prevalence':float(np.average(y,weights=w)),
       'measurement_equivalence':'UNPROVEN','medical_grade':GRADE,
       'overlap':{i:{'n':int(m.sum()),'weighted_fraction':float(np.average(m.astype(float),weights=w))} for i,m in masks.items()},
       'conditional_F4_coverage':coverage_f4(d),'same_algorithm_assessed':list(ALGOS)}
    robust=[]
    for info in ('I9','I10'):
        mask=masks[info]
        for n in (5,7,10):
            v=loss[f't_S{n}'];robust.append({'target':target,'support_domain':info,
              'strategy':'I'+str(n),'support_n':int(mask.sum()),
              'full_transport_brier':float(np.average(v,weights=w)),
              'support_transport_brier':float(np.average(v[mask],weights=w[mask])),
              'weighted_support_fraction':float(np.average(mask.astype(float),weights=w)),
              'medical_grade':GRADE})
    return full,rows,robust,summary

def outputs(root,run):
    d=paths(root,run)['out']
    return {'kr_full':d/'KR2024_Stage34_Full_Design_For_R.csv.gz',
        'us_full':d/'US2021_2023_Stage34_Full_Design_For_R.csv.gz',
        'kr_r':d/'KR2024_Stage34_R_Survey_Contrasts.csv',
        'us_r':d/'US2021_2023_Stage34_R_Survey_Contrasts.csv',
        'kr_log':d/'KR2024_Stage34_R_Survey.log',
        'us_log':d/'US2021_2023_Stage34_R_Survey.log',
        'i9':d/'I9_Transport.csv', 'performance':d/'Same_Algorithm_I7_I9_I10_Performance.csv', 'robust':d/'Transport_Robustness.csv',
        'measurement':d/'Measurement_Sensitivity.json',
        'scoreability':d/'Scoreability_and_Fallback.json',
        'r_validation':d/'Stage34_R_Design_Audit.json'}

def call_r(inp,out,log,write=True):
    z=subprocess.run(['Rscript','-e',R_CODE,str(inp),str(out)],capture_output=True,text=True,timeout=3600)
    if write:put(log,('EmbeddedR_SHA256='+R_SHA+'\nRC='+str(z.returncode)+'\n'+z.stdout+'\n'+z.stderr).encode())
    need(z.returncode==0 and out.exists(),'Stage34 full-frame R survey failed: '+z.stderr[-900:])
    return pd.read_csv(out)

def compare_r(rows,full,target,table):
    expected=19 # 13 F4 base metrics plus 6 I9/I10 support-domain t_S metrics
    need(len(table)==expected and set(table.domain)=={'F4','I9','I10'},'R output domains and metrics differ')
    f4=full.loc[full.F4==1];w=f4.w.to_numpy(float)
    for k in [f'b_{a}_I{i}' for a in ALGOS for i in (7,9,10)]+[f'd_{a}_{x}' for a in ALGOS for x in ('7_9','9_10')]+[f't_S{i}' for i in (5,7,10)]:
        r=table.loc[(table.domain=='F4')&(table.metric==k)]
        need(len(r)==1 and abs(r.iloc[0]['estimate']-np.average(f4[k],weights=w))<1e-9,'R weighted F4 mean mismatch '+target+k)
    for domain in ('I9','I10'):
        use=f4.loc[f4['support_'+domain]==1]
        for s in (5,7,10):
            r=table.loc[(table.domain==domain)&(table.metric=='t_S'+str(s))]
            need(len(r)==1 and abs(r.iloc[0]['estimate']-np.average(use['t_S'+str(s)],weights=use.w))<1e-9,
                 'R support-domain paired mean mismatch')

def analyze(e,root,run,write):
    p=outputs(root,run);al=[];ro=[];summary={'stage':STAGE,'run_id':run,'grade':GRADE,
                                             'targets':{},'Stage29_overlap_reproduced':True,
                                             'same_algorithm_comparator':True,
                                             'limitations':LIMITS}
    design={};comparisons=[];robust_with_ci=[]
    for target,prefix in [('KR2024','kr'),('US2021_2023','us')]:
        full,rows,robust,record=results_for_target(e,target)
        al+=rows;ro+=robust;summary['targets'][target]=record
        if write:full.to_csv(p[prefix+'_full'],compression='gzip',index=False,float_format='%.17g')
        with tempfile.TemporaryDirectory() as td:
            temp=Path(td)
            if write:
                r=call_r(p[prefix+'_full'],p[prefix+'_r'],p[prefix+'_log'])
            else:
                inp=temp/'full.csv.gz';out=temp/'metrics.csv'
                full.to_csv(inp,index=False,compression='gzip',float_format='%.17g')
                r=call_r(inp,out,temp/'log.txt',False)
        compare_r(rows,full,target,r)
        rr=r.set_index(['domain','metric'])
        per={(row['algorithm'],row['information_set']):row for row in rows}
        for alg in ALGOS:
            row={'target':target,'algorithm':alg,'source_country':'US' if target=='KR2024' else 'KR',
                 'n_F4':record['F4_n'],'medical_grade':GRADE,
                 'Brier_I7':per[alg,'I7']['weighted_brier'],
                 'Brier_I9':per[alg,'I9']['weighted_brier'],
                 'Brier_I10':per[alg,'I10']['weighted_brier'],
                 'I7_to_I9_Brier_gain':float(rr.loc[('F4',f'd_{alg}_7_9'),'estimate']),
                 'I9_minus_I10_Brier':float(rr.loc[('F4',f'd_{alg}_9_10'),'estimate']),
                 'I9_minus_I10_lower95_design_unadjusted':float(rr.loc[('F4',f'd_{alg}_9_10'),'lower95']),
                 'I9_minus_I10_upper95_design_unadjusted':float(rr.loc[('F4',f'd_{alg}_9_10'),'upper95']),
                 'I7_to_I9_gain_lower95_design_unadjusted':float(rr.loc[('F4',f'd_{alg}_7_9'),'lower95']),
                 'I7_to_I9_gain_upper95_design_unadjusted':float(rr.loc[('F4',f'd_{alg}_7_9'),'upper95']),
                 'Top20_capture_I9_minus_I10_NO_CI':per[alg,'I9']['Top20_capture_descriptive_NO_CI']-per[alg,'I10']['Top20_capture_descriptive_NO_CI'],
                 'AUROC_I9_minus_I10_NO_CI':per[alg,'I9']['AUROC_descriptive_NO_CI']-per[alg,'I10']['AUROC_descriptive_NO_CI']}
            comparisons.append(row)
        for original in robust:
            dmn=original['support_domain'];mt='t_S'+original['strategy'][1:]
            v=rr.loc[(dmn,mt)]
            robust_with_ci.append({**original,
                 'support_transport_lower95_design_unadjusted':float(v['lower95']),
                 'support_transport_upper95_design_unadjusted':float(v['upper95']),
                 'support_transport_se_design':float(v['se'])})
        design[target]={'full_n':len(full),'F4_n':int(full.F4.sum()),
                        'design_df':float(r.iloc[0].df),
                        'R_verified_full_original_design':True}
    sensitivity={'stage':STAGE,'run_id':run,'medical_grade':GRADE,
        'clinical_measurement_equivalence_not_proven':True,
        'Stage08_original_C_grade_alerts_preserved':True,
        'Stage29_1_99_percent_marginal_overlap_rule_not_high_dimensional_positivity':True,
        'signed_stage29_overlap':e['overlap']['information_set_joint_marginal_support'],
        'signed_stage29_variable_level_measurement_and_support':e['overlap']['variable_summary'],
        'Stage34_recomputed_support':{t:v['overlap'] for t,v in summary['targets'].items()},
        'do_not_infer_sedentary_causal_effect':True,'source_hashes':e['source_sha256'],
        'limitations':LIMITS}
    if write:
        pd.DataFrame(comparisons).to_csv(p['i9'],index=False,float_format='%.17g')
        pd.DataFrame(al).to_csv(p['performance'],index=False,float_format='%.17g')
        pd.DataFrame(robust_with_ci).to_csv(p['robust'],index=False,float_format='%.17g')
        putj(p['measurement'],sensitivity)
        putj(p['scoreability'],{t:v['conditional_F4_coverage'] for t,v in summary['targets'].items()})
        putj(p['r_validation'],design)
    return summary,design,comparisons,al,robust_with_ci,sensitivity

def run(root,runid):
    e,p=checked(root,runid,True)
    out=paths(root,runid)['out'];need(not out.exists(),'Stage34 results exist; never overwrite; audit instead')
    out.mkdir(parents=True,exist_ok=False)
    try:
        summary,design,comps,al,ro,sens=analyze(e,root,runid,True)
        filemap={rel(root,p):sha(p) for p in outputs(root,runid).values()}
        putj(out/'Stage34_Summary.json',summary)
        filemap[rel(root,out/'Stage34_Summary.json')]=sha(out/'Stage34_Summary.json')
        putj(out/'Stage34_Manifest.json',{'stage':STAGE,'run_id':runid,
            'status':'RUN_COMPLETE_AUDIT_PENDING','medical_grade':GRADE,
            'code_sha256':sha(root/CODE/NAME),'R_sha256':R_SHA,
            'plan_sha256':sha(plan(root,runid)),'approval_sha256':sha(approval(root,runid)),
            'source_sha256':p['source_sha256'],'outputs_sha256':dict(sorted(filemap.items())),
            'same_algorithm_M24_M29_I7_I9_I10':True,'no_model_refit_no_target_based_selection':True,
            'same_F4_people_legal_country_weights':True})
        print('[STAGE34_I9_MEASUREMENT_OVERLAP_RUN_COMPLETE_AUDIT_PENDING]',runid)
        for target,v in summary['targets'].items():print('[STAGE34_SUPPORT]',target,{i:round(v['overlap'][i]['weighted_fraction'],5) for i in ('I7','I9','I10')})
    except Exception as ex:
        p=out/'Stage34_Failure.json'
        if not p.exists():putj(p,{'run_id':runid,'error':repr(ex),'traceback':traceback.format_exc(),'preserve_no_overwrite':True})
        print('[STAGE34_FAILURE_PRESERVED]',ex,file=sys.stderr)
        raise

def audit(root,runid):
    e,p=checked(root,runid,True)
    o=paths(root,runid)['out'];mfile=o/'Stage34_Manifest.json';m=readj(mfile)
    need(m.get('run_id')==runid and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING' and
         m.get('code_sha256')==sha(root/CODE/NAME) and m.get('R_sha256')==R_SHA and
         m.get('source_sha256')==p['source_sha256'] and m.get('plan_sha256')==sha(plan(root,runid)) and
         m.get('approval_sha256')==sha(approval(root,runid)) and m.get('medical_grade')==GRADE,
         'Stage34 result plan/approval/manifest mismatch')
    for path,digest in m['outputs_sha256'].items():
        need((root/path).is_file() and sha(root/path)==digest, 'Stage34 stored output altered '+path)
    summary,design,comps,al,ro,sensitivity=analyze(e,root,runid,False)
    need(readj(o/'Stage34_Summary.json')==summary,'Independent Stage34 full target results changed')
    need(readj(o/'Stage34_R_Design_Audit.json')==design,'Original survey design metadata changed')
    need(readj(o/'Measurement_Sensitivity.json')==sensitivity,'Measurement caveat changed')
    for key,frame in [('I9_Transport.csv',pd.DataFrame(comps)),('Same_Algorithm_I7_I9_I10_Performance.csv',pd.DataFrame(al)),('Transport_Robustness.csv',pd.DataFrame(ro))]:
        old=pd.read_csv(o/key)
        need(list(old.columns)==list(frame.columns) and len(old)==len(frame), 'Stage34 signed table schema differs '+key)
        for col in frame:
            if pd.api.types.is_numeric_dtype(frame[col]):
                need(np.allclose(old[col].to_numpy(float),frame[col].to_numpy(float),rtol=1e-10,atol=1e-12),'Stage34 result numeric replay differs '+col)
            else:need(old[col].astype(str).tolist()==frame[col].astype(str).tolist(),'Stage34 result categories differ '+col)
    ap=auditpath(root,runid);record={'stage':STAGE,'run_id':runid,'status':'INDEPENDENT_AUDIT_PASS',
        'manifest_sha256':sha(mfile),'medical_grade':GRADE,
        'same_frozen_I7_I9_I10_algorithm_and_F4_records':True,
        'Stage29_1_99_support_recomputed':True,
        'separate_FULL_R_survey_design_reexecuted':True,
        'cross_country_measurement_equivalence_unproven':True}
    if ap.exists():need(readj(ap)==record,'Existing Stage34 audit record differs')
    else:putj(ap,record)
    print('[STAGE34_INDEPENDENT_AUDIT_PASS] Stage24A same-alg I9; Stage29 overlap; Stage32 frozen targets; C-only')

def freeze(root,runid):
    audit(root,runid)
    need(not freezepath(root,runid).exists(),'Stage34 scientific freeze already exists')
    s=readj(paths(root,runid)['out']/'Stage34_Summary.json')
    print('STAGE34 SCIENTIFIC REVIEW | I9 same-algo + descriptive overlap/measurement | C-only')
    for target,v in s['targets'].items():print(target,'F4_n',v['F4_n'],'weighted marginal support I9',v['overlap']['I9']['weighted_fraction'], 'I10',v['overlap']['I10']['weighted_fraction'])
    for i,lim in enumerate(LIMITS,1):print(i,lim)
    need(ask_yes('是否接受上述I9/共同支持结果、证据限制和审计，并声明Stage34科学冻结？'),'Researcher declined Stage34 scientific freeze')
    putj(freezepath(root,runid),{'stage':STAGE,'run_id':runid,'decision':'yes',
        'scientific_status':GRADE,'manifest_sha256':sha(paths(root,runid)['out']/'Stage34_Manifest.json'),
        'audit_sha256':sha(auditpath(root,runid)),'code_sha256':sha(root/CODE/NAME),
        'R_sha256':R_SHA,'limits':LIMITS,'signed_utc':utc(),
        'I9_not_a_fourth_champion':True,'no_measurement_equivalence_claim':True})
    print('[STAGE34_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]',runid)

def verify(root,runid):
    audit(root,runid)
    f=readj(freezepath(root,runid))
    need(f.get('decision')=='yes' and f.get('scientific_status')==GRADE and f.get('limits')==LIMITS and
         f.get('manifest_sha256')==sha(paths(root,runid)['out']/'Stage34_Manifest.json') and
         f.get('audit_sha256')==sha(auditpath(root,runid)) and
         f.get('code_sha256')==sha(root/CODE/NAME) and f.get('R_sha256')==R_SHA,
         'Stage34 scientific freeze evidence not bound to audited results')
    print('[VERIFIED_STAGE34_SCIENTIFIC_FREEZE_WITH_C_LAYER_LIMITS]',runid)

# ---------------------------------------------------------------------------
# Stage34 integrated, separately prospectively approved, LABEL-FREE scoring.
# This block creates real independently reloaded target predictions and its
# SHA-bound input contract. It does NOT use target outcomes or fit new models.
# ---------------------------------------------------------------------------
SCORING_COLS=KEYS+[f'p_{a}_{i}' for a in ALGOS for i in ('I7','I9','I10')]
SCORE_BASE=QC/'Scoring_Runs'
SCORE_LIMITS=[
    'Score ONLY frozen cross-national models on independent F4 feature sets; never supply HbA1c labels to the model or use evaluation outcomes for selection.',
    'KR2024 receives US Stage24A I9 + Stage24B I7/I10 frozen refits; US2021-2023 receives KR Stage17 I7/I10 + Stage24A I9.',
    'Only M24 and M29 same-algorithm, same target people and information sets I7/I9/I10. No new training, hyperparameter selection, champion substitution or recalibration.',
    'Stage24A and Stage24B are later investigator-approved C-layer supplements; do not describe them as originally preregistered.',
    'M24 FT-Transformer training was unweighted; M29 AutoGluon weight forwarding is not proof of weight consumption by every base learner.',
    'Score file is label-free, but original controlled clinical source has been opened selecting NON-LABEL columns only; previous Stage25/28 target labels had already been released upstream.',
    'Frozen Stage17 source-code drift remains disclosed; rely on frozen model bundles and signed Stage12/Stage19 preprocessing sources, not mutable Stage17 fitting code.',
    'Audit reloads the signed frozen estimators independently, repeats scoring, compares sample keys and probabilities, and binds exact output bytes. It is not an independently written scoring implementation.',
    'Researcher local yes/no is a recorded declaration, not cryptographic identity verification.'
]


def score_runpaths(root, rid):
    need(bool(SCORE_RUN_RE.fullmatch(rid or '')), 'Invalid score run identifier')
    d=root/SCORE_BASE/rid
    return {'dir':d,'plan':d/'Stage34_Scoring_Prospective_Plan.json',
            'approval':d/'Stage34_Scoring_Approval.json',
            'manifest':d/'Stage34_Scoring_Manifest.json',
            'audit':d/'Stage34_Scoring_Independent_Reload_Audit.json',
            'freeze':d/'Stage34_Scoring_Freeze_APPROVED.json',
            'KR2024':d/'KR2024_I7_I9_I10_Frozen_Same_Algorithm_Scores.csv.gz',
            'US2021_2023':d/'US2021_2023_I7_I9_I10_Frozen_Same_Algorithm_Scores.csv.gz'}


def score_parent_files(root):
    qa=root/'14_Quality_Control_and_Audit'
    kr=root/'05_Modeling_and_Validation/01_Korea_Experiments'/S17
    us=root/'05_Modeling_and_Validation/02_US_Experiments'
    ma=qa/'Stage24A/Contracts'/S24A/'Stage24A_Freeze_Manifest.json'
    aa=qa/'Stage24A/Independent_Audits'/S24A/'Stage24A_Independent_Audit.json'
    fa=qa/'Stage24A/Scientific_Freeze'/S24A/'Stage24A_Scientific_Freeze_APPROVED.json'
    mb=us/(S24B+'_US')/'Stage24B_Freeze_Manifest.json'
    ab=qa/'Stage24B/Independent_Audits'/S24B/'Stage24B_Independent_Audit.json'
    fb=qa/'Stage24B/Scientific_Freeze'/S24B/'Stage24B_Scientific_Freeze_APPROVED.json'
    cb=root/CODE/'Stage 24B_US_M24_M29_I7_I10_Auxiliary_Refit_and_Freeze.py'
    ca=root/CODE/'Stage 24A_I9_Sensitivity_Model_Refit_and_Freeze.py'
    cs=root/CODE/'Stage 12_Korea_Foldwise_Preprocessing_and_30_Algorithm_Registry.py'
    # The US Stage24 parent signed the *actual Stage19 source*. The Stage20
    # worker serialized some frozen preprocessors under its historical import
    # alias `stage19_frozen_stage20`; that alias is NOT a Stage12 class.
    us24=us/S24/'Stage24_Manifest.json'
    us24approval=qa/'Stage24/Approvals'/S24/'Stage24_Scientific_Freeze_APPROVED.json'
    code19=root/CODE/US_STAGE19_NAME
    code24=root/CODE/US_STAGE24_NAME
    return {'a_manifest':ma,'a_audit':aa,'a_freeze':fa,
            'b_manifest':mb,'b_audit':ab,'b_freeze':fb,
            'code24a':ca,'code24b':cb,'code12':cs,
            'us24_manifest':us24,'us24_approval':us24approval,
            'code19':code19,'code24':code24,
            'kr_manifest':kr/'Freeze_Manifest.json','kr_registry':kr/'KR_Frozen_S5_S7_S10.json'}


def score_model_dir(root,target,alg,info):
    if target=='KR2024':
        if info=='I9':
            base=root/'05_Modeling_and_Validation/02_US_Experiments'/(S24A+'_US')/'Models'/alg
            return 'Stage24A',base
        base=root/'05_Modeling_and_Validation/02_US_Experiments'/(S24B+'_US')/'Models'/(alg+'_'+info)
        return 'Stage24B',base
    if info=='I9':
        base=root/'05_Modeling_and_Validation/01_Korea_Experiments'/(S24A+'_KR')/'Models'/alg
        return 'Stage24A',base
    task=SCORE_TASKS[target][alg][info]
    base=root/'05_Modeling_and_Validation/01_Korea_Experiments'/S17/'Models'/task
    return 'Stage17',base


def score_signed_asset_map(root,stage,parent):
    if stage=='Stage17':
        return parent['kr_manifest']['files_sha256']
    if stage=='Stage24A':
        return parent['a_manifest']['output_sha256']
    if stage=='Stage24B':
        return parent['b_manifest']['output_sha256']
    raise RuntimeError('[STAGE34_BLOCK] Unexpected same-algorithm source')


def score_model_metadata(root,target,alg,info,parents):
    source,folder=score_model_dir(root,target,alg,info)
    descfile=folder/'Model_Descriptor.json'
    fitfile=folder/'Fit_Complete.json'
    signed=score_signed_asset_map(root,source,parents)
    # Stage24A writes Model_Descriptor + Status_M24/M29 at the run root;
    # unlike Stage17 and Stage24B, it has NO per-model Fit_Complete.json.
    # The four successes are attested by its frozen manifest and audit counts.
    for path in ([descfile] if source=='Stage24A' else [descfile,fitfile]):
        k=rel(root,path)
        need(path.is_file() and signed.get(k)==sha(path), 'Unsigned / altered frozen model metadata '+k)
    desc=readj(descfile)
    fit={} if source=='Stage24A' else readj(fitfile)
    method=desc.get('method_id',desc.get('algorithm'))
    need(method==alg, 'Frozen same-algorithm identity changed '+str(folder))
    if source=='Stage17':
        need(desc.get('algorithm')==alg and fit.get('method_id')==alg and
             fit.get('information_set')==info and fit.get('holdout_KR2024_accessed') is False and
             fit.get('task_id')==SCORE_TASKS[target][alg][info] and
             desc.get('prediction_contract')=='RAW_PROBABILITY_NO_EXTRA_STAGE17_CALIBRATION',
             'Korean Stage17 bridge/champion frozen fit does not match same algorithm '+info)
        need(fit.get('role') in ('BRIDGE','CHAMPION'), 'KR model not authorized bridge/champion')
        need(desc.get('kind')==('pytabkit' if alg=='M24' else 'autogluon'), 'Stage17 backend changed')
    else:
        expected_country='US' if target=='KR2024' else 'KR'
        need(desc.get('country')==expected_country and desc.get('stage')==source and
             desc.get('method_id')==alg and desc.get('features')==SETS[info],
             'Stage24A/B signed model feature order or country differs')
        need(desc.get('algorithm')==('FT_Transformer' if alg=='M24' else 'AutoGluon'),
             'Stage24A/B method implementation altered')
        need(desc.get('frozen_params')==({'n_epochs':64} if alg=='M24' else {'time_limit':120}),
             'Stage24A/B frozen I9 hyperparameters inconsistent')
        need(desc.get('target_outcomes_accessed') is False, 'Target outcome accessed for frozen refit')
        if alg=='M24':
            need(desc.get('trained_weight_applied') is False, 'M24 training weight policy changed')
        else:
            need(desc.get('backend_internal_weight_consumption_verified') is False, 'M29 unverified weight consumption hidden')
        if source=='Stage24B':
            need(desc.get('information_set')==info and desc.get('role')=='SUPPORTING_C_LAYER_SAME_ALGORITHM_I9_COMPARATOR'
                 and fit.get('status')=='SUCCESS_AND_DISK_RELOAD_VERIFIED',
                 'US Stage24B source role or disk-reload status invalid')
        else:
            need(desc.get('features')==SETS['I9'], 'Stage24A I9 not exactly nine predictors')
    asset_prefix=rel(root,folder)+'/'
    expected={k:v for k,v in signed.items() if k.startswith(asset_prefix)}
    actual={rel(root,p) for p in folder.rglob('*') if p.is_file()}
    need(bool(expected) and actual==set(expected),
         'Signed frozen model bundle gained/lost files '+str(folder))
    for k,v in expected.items():
        need(sha(root/k)==v, 'Model bundle SHA mismatch '+k)
    if source=='Stage17':
        need((folder/'fitted_preprocessor.joblib').is_file(),'Frozen KR preprocessor missing')
        need((folder/('fitted_estimator.joblib' if alg=='M24' else 'autogluon')).exists(),
             'Frozen KR estimator missing')
    else:
        need((folder/'Preprocessor.joblib').is_file(), 'Frozen US/KR auxiliary preprocessor missing')
        need((folder/('Estimator.joblib' if alg=='M24' else 'Fit_Workspace/autogluon')).exists(),
             'Frozen auxiliary estimator missing')
    return {'source':source,'folder':folder,'descriptor':desc,
            'descriptor_sha256':sha(descfile),'signed_bundle_file_count':len(expected)}


def score_source_evidence(root):
    """Source schemas, signed files and digests only; no respondent rows/labels."""
    e=evidence(root,require_i9=False)
    p=score_parent_files(root)
    for k,q in p.items():
        need(q.is_file(), 'Missing frozen scoring parent '+k+': '+str(q))
    ma,aa,fa=map(lambda k:readj(p[k]),('a_manifest','a_audit','a_freeze'))
    mb,ab,fb=map(lambda k:readj(p[k]),('b_manifest','b_audit','b_freeze'))
    us24m=readj(p['us24_manifest'])
    us24a=readj(p['us24_approval'])
    # Bind the exact frozen Stage19 module source to the US scientific freeze.
    # Never deserialize by importing a module only because its name resembles
    # Stage19 or Stage12. Stage24 is the authoritative signed US parent.
    need(us24m.get('run_id')==S24 and us24m.get('frozen_champions')==3 and
         us24m.get('external_target_outcomes_accessed') is False and
         us24a.get('decision')=='yes' and
         us24a.get('manifest_sha256')==sha(p['us24_manifest']) and
         us24m.get('code_sha256')==sha(p['code24']) and
         us24m.get('source_sha256',{}).get(rel(root,p['code19']))==sha(p['code19']),
         'Stage19 source must match the signed Stage24 US freeze before loading joblib')
    need(ma.get('stage')=='Stage24A' and ma.get('run_id')==S24A and
         ma.get('source_code_sha256')==sha(p['code24a']) and
         ma.get('external_target_outcomes_accessed') is False and
         ma.get('supporting_I9_only') is True and
         aa.get('run_id')==S24A and aa.get('counts')=={'SUCCEEDED':4,'FAILED':0} and
         aa.get('verification')=='SOURCE_HASHES_AND_SUCCESSFUL_MODELS_DISK_RELOADED' and
         aa.get('manifest_sha256')==sha(p['a_manifest']) and
         fa.get('status')=='STAGE24A_SCIENTIFIC_FREEZE_WITH_LIMITS' and fa.get('decision')=='yes' and
         fa.get('counts')=={'SUCCEEDED':4,'FAILED':0} and
         fa.get('manifest_sha256')==sha(p['a_manifest']) and
         fa.get('source_code_sha256')==sha(p['code24a']),
         'Stage24A signed independent 4/4 freeze absent or mutated')
    need(mb.get('stage')=='Stage24B' and mb.get('run_id')==S24B and
         mb.get('counts')=={'SUCCEEDED':4,'FAILED':0} and mb.get('target_outcomes_accessed') is False and
         mb.get('source_code_sha256')==sha(p['code24b']) and
         ab.get('status')=='INDEPENDENT_AUDIT_PASS' and ab.get('counts')=={'SUCCEEDED':4,'FAILED':0} and
         ab.get('manifest_sha256')==sha(p['b_manifest']) and
         fb.get('status')=='STAGE24B_SCIENTIFIC_FREEZE_WITH_LIMITS' and
         fb.get('decision')=='yes' and fb.get('support_grade')==GRADE and
         fb.get('manifest_sha256')==sha(p['b_manifest']) and
         fb.get('audit_sha256')==sha(p['b_audit']) and
         fb.get('source_code_sha256')==sha(p['code24b']),
         'Stage24B independent 4/4 freeze absent or mutated')
    need(mb.get('parent_evidence',{}).get('parent_stage24a_manifest_sha256')==sha(p['a_manifest']),
         'Stage24B did not derive from the exact audited Stage24A I9 source')
    need(sha(p['code12'])=='03ffad69d8dc437ee227b22a51eaa8fdf186d742d0584245e77af819d965dc76',
         'Frozen Stage12 preprocessing code changed')
    need(mb.get('parent_evidence',{}).get('stage12_source_sha256')==sha(p['code12']),
         'Stage24B preprocessing backend source changed')
    kr=readj(p['kr_manifest'])
    need(kr.get('run_id')==S17 and kr.get('stage')=='Stage17' and
         kr.get('KR2024_accessed') is False and isinstance(kr.get('files_sha256'),dict),
         'KR Stage17 signed model manifest missing')
    registry=readj(p['kr_registry'])
    need(registry.get('run_id')==S17 and registry.get('probability_calibration')=='NONE_AS_PREDECLARED',
         'KR Stage17 frozen probability contract changed')
    kr_approval_dir=root/'14_Quality_Control_and_Audit/Stage17/Approvals/Scientific_Freeze'/S17
    kas=list(kr_approval_dir.glob('Stage17_Scientific_Freeze_APPROVED_*.json'))
    need(len(kas)==1, 'KR Stage17 unique scientific freeze approval missing')
    ka=readj(kas[0])
    need(ka.get('run_manifest_sha256')==sha(p['kr_manifest']) and
         ka.get('status')=='STAGE17_SCIENTIFIC_FREEZE_APPROVED_WITH_LIMITATIONS' and
         ka.get('stage17_code_sha256')==kr.get('source_code_sha256'),
         'KR Stage17 scientific freeze signature invalid')
    audit_dir=root/'14_Quality_Control_and_Audit/Stage17/Independent_Audits'/S17
    kr_audits=list(audit_dir.glob('Audit_*/Stage17_Independent_Audit_Result.json'))
    signed_audits=[q for q in kr_audits if sha(q)==ka.get('independent_audit_sha256')]
    need(len(signed_audits)==1, 'KR Stage17 freeze independent audit digest not found')
    kra=readj(signed_audits[0])
    need(kra.get('status')=='STAGE17_INDEPENDENT_SIX_MODEL_RELOAD_AUDIT_PASS' and
         kra.get('n_models')==6 and kra.get('stage17_run_manifest_sha256')==sha(p['kr_manifest']),
         'KR Stage17 six-model audit not signed')
    integrity=signed_audits[0].parent/'Stage17_Independent_Audit_Integrity.json'
    integrity_data=readj(integrity)
    need(integrity_data.get('result_sha256')==sha(signed_audits[0]) and
         integrity_data.get('stage17_run_manifest_sha256')==sha(p['kr_manifest']),
         'KR Stage17 independent audit integrity changed')
    parent={'a_manifest':ma,'b_manifest':mb,'kr_manifest':kr}
    records={}
    for target in TARGETS:
        for alg in ALGOS:
            for info in ('I7','I9','I10'):
                record=score_model_metadata(root,target,alg,info,parent)
                records[target+'_'+alg+'_'+info]={k:v for k,v in record.items() if k!='descriptor'}
                records[target+'_'+alg+'_'+info]['folder']=rel(root,record['folder'])
    # Use official Stage32 signed paired IDs, not target outcomes, for cohort membership.
    for target in TARGETS:
        sch=set(schema(e['feature_paths'][target]))
        need(set(KEYS+SETS['I10']).issubset(sch), 'Target clinical feature schema lacks required non-laboratory predictors')
        need(set(KEYS).issubset(schema(e['pairs'][target])), 'Frozen target F4 membership unavailable')
    # Index ONLY source/control files; every model asset already checked against
    # the signed parent output maps above. No pickle is opened during preflight.
    sourcefiles=[*p.values(),kas[0],signed_audits[0],integrity,root/CODE/NAME,
                 *e['feature_paths'].values(),*e['pairs'].values()]
    digests={rel(root,x):sha(x) for x in sourcefiles}
    return {'evidence':e,'parent_files':p,'parents':parent,'models':records,
            'source_sha256':dict(sorted(digests.items()))}


def score_inspect(root):
    print('Stage34 | REBUILT FULL SINGLE SOURCE | LABEL-FREE SCORING INVENTORY | no outcomes read')
    p=score_parent_files(root)
    for k,q in p.items():print('[FOUND]' if q.is_file() else '[MISSING]',k,rel(root,q))
    for target in TARGETS:
        print('[TARGET]',target,'source_country=', 'US' if target=='KR2024' else 'KR')
        for alg in ALGOS:
            for info in ('I7','I9','I10'):
                source,folder=score_model_dir(root,target,alg,info)
                print('  ',alg,info,source,'descriptor=',folder.joinpath('Model_Descriptor.json').is_file())
    print('[NO_OUTCOME_READ] inspect lists only source paths and model descriptor existence')
    print('[NEXT] --mode score-preflight')


def score_preflight(root):
    obj=score_source_evidence(root)
    try:
        import joblib  # noqa: F401
        from autogluon.tabular import TabularPredictor  # noqa: F401
        import pytabkit  # noqa: F401
    except ImportError as ex:
        raise RuntimeError('[STAGE34_BLOCK] Native signed predictor dependencies unavailable: '+str(ex)) from ex
    need(importlib.metadata.version('autogluon.tabular')=='1.6.3',
         'AutoGluon 1.6.3 frozen backend required')
    print('[STAGE34_SCORE_PREFLIGHT_PASS] Stage17/24A/24B frozen 12 model bundles verified, 2 F4 feature sources; no target labels read')
    print('[STAGE34_CANONICAL_ENTRYPOINT_VERIFIED]',rel(root,root/CODE/NAME))
    print('[STAGE34_SCORE_GRADE]',GRADE)
    return obj


def score_prepare(root):
    data=score_preflight(root)
    rid='Stage34Score_'+stamp()
    ps=score_runpaths(root,rid)
    putj(ps['plan'],{'stage':STAGE,'score_run_id':rid,'status':'SCORING_PREPARED_NOT_APPROVED',
         'created_utc':utc(),'code_sha256':sha(root/CODE/NAME),
         'source_sha256':data['source_sha256'],'target_roles':{t:('US' if t=='KR2024' else 'KR') for t in TARGETS},
         'model_descriptor_sha256':{k:v['descriptor_sha256'] for k,v in data['models'].items()},
         'n_f4_expected':{'KR2024':4369,'US2021_2023':4572},
         'no_target_outcome_reads_or_model_selection':True,
         'output_columns':SCORING_COLS,'medical_grade':GRADE,'limits':SCORE_LIMITS})
    print('[STAGE34_SCORE_PREPARED_NOT_APPROVED]',rid)
    print('[STAGE34_SCORE_PLAN]',rel(root,ps['plan']))


def score_checked(root,rid,require_approval=True):
    ps=score_runpaths(root,rid)
    plan=readj(ps['plan'])
    e=score_preflight(root)
    need(plan.get('stage')==STAGE and plan.get('score_run_id')==rid and
         plan.get('status')=='SCORING_PREPARED_NOT_APPROVED' and
         plan.get('code_sha256')==sha(root/CODE/NAME) and
         plan.get('source_sha256')==e['source_sha256'] and
         plan.get('no_target_outcome_reads_or_model_selection') is True and
         plan.get('medical_grade')==GRADE and plan.get('limits')==SCORE_LIMITS and
         plan.get('output_columns')==SCORING_COLS and
         plan.get('model_descriptor_sha256')=={k:v['descriptor_sha256'] for k,v in e['models'].items()},
         'Stage34 scoring source, model or prospective contract has changed')
    if require_approval:
        a=readj(ps['approval'])
        need(a.get('decision')=='yes' and a.get('stage')==STAGE and
             a.get('score_run_id')==rid and a.get('plan_sha256')==sha(ps['plan']) and
             a.get('code_sha256')==sha(root/CODE/NAME),
             'No researcher approval for this exact frozen-model target scoring plan')
    return e,ps


def score_approve(root,rid):
    e,ps=score_checked(root,rid,require_approval=False)
    need(not ps['approval'].exists() and not ps['manifest'].exists(), 'Score approval/run already exists')
    print('STAGE34 LABEL-FREE FROZEN SCORING | TWO COUNTRIES | C-LAYER ONLY')
    for i,s in enumerate(SCORE_LIMITS,1):print(i,s)
    if not ask_yes('是否事先批准对两个已冻结目标F4特征集进行12组不含结局的独立同算法评分？'):
        print('[STAGE34_SCORE_NOT_APPROVED]');return
    putj(ps['approval'],{'stage':STAGE,'score_run_id':rid,'decision':'yes',
         'plan_sha256':sha(ps['plan']),'code_sha256':sha(root/CODE/NAME),
         'recorded_utc':utc(),'local_yes_no_only':True})
    print('[STAGE34_SCORE_APPROVED_WITH_LIMITS]',rid)


def score_target_features(e,target):
    """Read only frozen F4 member KEYS and non-laboratory feature columns.

    Source parquet may physically contain HbA1c, but column projection never
    includes it; no outcome variable is passed to the model.
    """
    pe=e['evidence']
    fields=KEYS+SETS['I10']+(['F4'] if target=='KR2024' else [])
    feat=periodize(pd.read_parquet(pe['feature_paths'][target],columns=fields),target)
    if target=='KR2024':
        need(pd.to_numeric(feat.F4,errors='coerce').isin([0,1]).all(),'KR F4 clinical flag invalid')
        feat=feat.loc[pd.to_numeric(feat.F4,errors='coerce').eq(1)].drop(columns='F4')
    need(not feat[KEYS].duplicated().any(),'Duplicate clinical feature keys')
    membership=periodize(pd.read_csv(pe['pairs'][target],compression='gzip',usecols=KEYS,dtype=str),target)
    expected=4369 if target=='KR2024' else 4572
    need(len(membership)==expected and not membership[KEYS].duplicated().any(),
         'Frozen Stage32 F4 member count or keys invalid')
    d=membership.merge(feat,on=KEYS,validate='one_to_one',how='left',sort=False,indicator=True)
    need(d['_merge'].eq('both').all() and len(d)==expected, 'Target features do not match signed F4 keys')
    d=d.drop(columns='_merge')
    for col in SETS['I10']:
        arr=pd.to_numeric(d[col],errors='coerce').to_numpy(float)
        need(np.isfinite(arr).all(), 'Target frozen nonlab feature nonfinite '+col)
        d[col]=arr
    for col in ('I5_female','I5_current_smoker','I7_hypertension_history'):
        need(set(d[col].unique()).issubset({0.,1.}), 'Target binary coding differs '+col)
    need(set(d['I7_education_3level'].unique()).issubset({1.,2.,3.}), 'Target education encoding changed')
    need(not any(x in d for x in [Y,'HbA1c','hba1c']), 'Outcome leaked into score feature frame')
    return d


def score_preprocessor_aliases(path):
    # All entries are exact historical aliases discovered in signed upstream
    # Stage13/14/15, Stage17 and Stage24A/B sources. An existing alias must
    # already point to the identical signed Stage12 file; otherwise BLOCK.
    source=Path(path).resolve()
    for alias in KR_STAGE12_SERIALIZATION_ALIASES:
        existing=sys.modules.get(alias)
        if existing is not None:
            bound=getattr(existing,'__file__',None)
            need(bool(bound) and Path(bound).resolve()==source,
                 'Existing KR Stage12 alias points to an unsigned source: '+alias)
            continue
        spec=importlib.util.spec_from_file_location(alias,str(source))
        need(spec and spec.loader,'Cannot import signed Stage12 transformer for '+alias)
        module=importlib.util.module_from_spec(spec)
        sys.modules[alias]=module
        try:spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(alias,None)
            raise


def score_serialized_source_for_alias(alias,stage12,stage19):
    # Exact source dispatch. A broad stage12_* regex would permit unapproved
    # aliases; never infer provenance from the spelling of an unknown name.
    if alias==US_STAGE19_SERIALIZATION_ALIAS:
        return Path(stage19)
    if alias in KR_STAGE12_SERIALIZATION_ALIASES:
        return Path(stage12)
    raise RuntimeError('[STAGE34_BLOCK] Unrecognized signed serialized module: '+alias)


def score_load_joblib(path,stage12,stage19):
    import joblib
    # Only called after score_preflight independently binds the Stage19 bytes
    # to the Stage24 freeze approval, and Stage12 bytes to Stage24B freeze.
    for attempt in range(3):
        try:return joblib.load(path)
        except ModuleNotFoundError as err:
            alias=err.name or ''
            source=score_serialized_source_for_alias(alias,stage12,stage19)
            if alias in sys.modules:
                old=getattr(sys.modules[alias],'__file__',None)
                need(bool(old) and Path(old).resolve()==source.resolve(),
                     'Serialized module alias is already bound to another source: '+alias)
                raise RuntimeError('[STAGE34_BLOCK] Signed module was loaded but deserialization still failed: '+alias)
            spec=importlib.util.spec_from_file_location(alias,str(source))
            need(spec and spec.loader, 'Signed serialized source cannot be imported: '+alias)
            mod=importlib.util.module_from_spec(spec)
            sys.modules[alias]=mod
            try:spec.loader.exec_module(mod)
            except Exception:
                sys.modules.pop(alias,None)
                raise
    raise RuntimeError('[STAGE34_BLOCK] Cannot deserialize frozen model after verified alias imports')



def score_verified_preprocessor_feature_order(pp, info):
    """Verify the EXACT raw input order against the signed preprocessor API.

    Stage12 FoldwiseTransform persists `.columns`; the signed US Stage19
    preprocessing implementation persists `.features`.  An empty missing
    attribute must NEVER be treated as evidence of an order mismatch. The
    deserialized class must originate from an explicitly permitted signed
    source alias, which score_source_evidence() binds by SHA-256 before load.
    """
    need(info in SETS, 'Unknown prediction information set')
    module=type(pp).__module__
    if module==US_STAGE19_SERIALIZATION_ALIAS:
        attr='features'
    elif module in KR_STAGE12_SERIALIZATION_ALIASES:
        attr='columns'
    else:
        raise RuntimeError('[STAGE34_BLOCK] Frozen preprocessor class provenance not approved: '+module)
    value=getattr(pp,attr,None)
    need(isinstance(value,(list,tuple)) and list(value)==SETS[info],
         'Signed '+module+' preprocessor '+attr+' does not match exact '+info+' feature order')
    need(callable(getattr(pp,'transform',None)),
         'Signed frozen preprocessor has no transform implementation')
    return attr


def score_native(root,model,features,alg,info,stage12,stage19):
    import joblib
    folder=model['folder']
    if model['source']=='Stage17':
        pp=score_load_joblib(folder/'fitted_preprocessor.joblib',stage12,stage19)
        modelpath=folder/'fitted_estimator.joblib'
        auto=folder/'autogluon'
    else:
        pp=score_load_joblib(folder/'Preprocessor.joblib',stage12,stage19)
        modelpath=folder/'Estimator.joblib'
        auto=folder/'Fit_Workspace/autogluon'
    score_verified_preprocessor_feature_order(pp,info)
    X=pp.transform(features[SETS[info]].copy())
    need(isinstance(X,pd.DataFrame) and len(X)==len(features), 'Frozen transform returned invalid frame')
    need(np.isfinite(X.select_dtypes(include='number').to_numpy(float)).all(),
         'Signed transformed numerical features are nonfinite')
    if alg=='M24':
        fitted=score_load_joblib(modelpath,stage12,stage19)
        raw=fitted.predict_proba(X)
    else:
        from autogluon.tabular import TabularPredictor
        fitted=TabularPredictor.load(str(auto))
        raw=fitted.predict_proba(X,as_multiclass=False)
    if isinstance(raw,pd.Series):raw=raw.to_numpy()
    pred=np.asarray(raw,dtype=float)
    if pred.ndim==2:
        need(pred.shape==(len(features),2),'Binary frozen score array must have 2 columns')
        pred=pred[:,1]
    pred=pred.reshape(-1)
    need(len(pred)==len(features) and np.isfinite(pred).all() and
         (pred>=0).all() and (pred<=1).all(),
         'Frozen score has NaN, out-of-range probability or wrong length')
    return pred


def score_target(root,e,target):
    d=score_target_features(e,target)
    output=d[KEYS].copy()
    score_preprocessor_aliases(e['parent_files']['code12'])
    for alg in ALGOS:
        for info in ('I7','I9','I10'):
            model=score_model_metadata(root,target,alg,info,e['parents'])
            output[f'p_{alg}_{info}']=score_native(root,model,d,alg,info,e['parent_files']['code12'],e['parent_files']['code19'])
    need(list(output.columns)==SCORING_COLS,'Score table contains an outcome, weight, or unexpected column')
    return score_keys(output,target)


def score_run(root,rid):
    e,ps=score_checked(root,rid)
    need(not any(ps[t].exists() for t in TARGETS) and not ps['manifest'].exists(),
         'Existing scoring output cannot be overwritten or repeated')
    digests={}
    try:
        for target in TARGETS:
            print('[STAGE34_SCORE_START]',target,flush=True)
            data=score_target(root,e,target)
            data.to_csv(ps[target],index=False,compression='gzip',float_format='%.17g')
            digests[target]=sha(ps[target])
            print('[STAGE34_SCORE_TARGET_DONE]',target,len(data),flush=True)
        putj(ps['manifest'],{'stage':STAGE,'score_run_id':rid,
            'status':'SCORING_COMPLETE_AUDIT_PENDING','medical_grade':GRADE,
            'plan_sha256':sha(ps['plan']),'approval_sha256':sha(ps['approval']),
            'code_sha256':sha(root/CODE/NAME),
            'source_sha256':e['source_sha256'],
            'model_descriptor_sha256':{k:v['descriptor_sha256'] for k,v in e['models'].items()},
            'score_export_sha256':digests,
            'score_export_paths':{t:rel(root,ps[t]) for t in TARGETS},
            'no_target_outcome_read_or_target_model_fit':True,
            'limits':SCORE_LIMITS})
    except Exception:
        # Never erase partial scores. Preserve an explicit failure marker.
        failure=ps['dir']/'Scoring_Failure_Preserved.json'
        if not failure.exists():
            putj(failure,{'score_run_id':rid,'failure':'SCORE_RUN_FAILED_PRESERVED',
                          'traceback':traceback.format_exc()[-8000:]})
        raise
    print('[STAGE34_SCORE_RUN_COMPLETE_AUDIT_PENDING]',rid)


def score_audit(root,rid):
    e,ps=score_checked(root,rid)
    m=readj(ps['manifest'])
    need(m.get('stage')==STAGE and m.get('score_run_id')==rid and
         m.get('status')=='SCORING_COMPLETE_AUDIT_PENDING' and
         m.get('plan_sha256')==sha(ps['plan']) and
         m.get('approval_sha256')==sha(ps['approval']) and
         m.get('code_sha256')==sha(root/CODE/NAME) and
         m.get('source_sha256')==e['source_sha256'] and
         m.get('no_target_outcome_read_or_target_model_fit') is True and
         m.get('limits')==SCORE_LIMITS,
         'Scoring output missing approved and signed provenance')
    diffs={}
    for target in TARGETS:
        need(ps[target].is_file() and sha(ps[target])==m.get('score_export_sha256',{}).get(target),
             'Frozen label-free score file mutated '+target)
        previous=score_keys(pd.read_csv(ps[target],compression='gzip',dtype={'period':str,'participant_id':str}),target)
        need(len(previous)==(4369 if target=='KR2024' else 4572) and
             list(previous.columns)==SCORING_COLS,
             'Score export columns / respondent count changed')
        new=score_target(root,e,target)
        need(previous[KEYS].equals(new[KEYS]), 'Independent rescore respondent order changed '+target)
        prior=previous[SCORING_COLS[2:]].to_numpy(dtype=float)
        trial=new[SCORING_COLS[2:]].to_numpy(dtype=float)
        delta=float(np.max(np.abs(prior-trial)))
        need(delta<=1e-8, 'Independent disk-reloaded score replay differs '+target+' '+str(delta))
        diffs[target]=delta
    record={'stage':STAGE,'score_run_id':rid,'status':'INDEPENDENT_AUDIT_PASS',
        'score_manifest_sha256':sha(ps['manifest']),
        'stage24a_manifest_sha256':sha(e['parent_files']['a_manifest']),
        'stage24b_manifest_sha256':sha(e['parent_files']['b_manifest']),
        'score_export_sha256':m['score_export_sha256'],
        'rescore_max_abs_difference':diffs,
        'same_frozen_algorithm_and_development_only_I7_I9_I10':True,
        'no_target_label_based_scoring_or_selection':True,
        'score_labels_absent':True,
        'same_full_frozen_F4_target_membership':True,
        'medical_grade':GRADE,'limits':SCORE_LIMITS}
    if ps['audit'].is_file():
        need(readj(ps['audit'])==record,'Existing scoring audit bytes or statements differ')
    else:putj(ps['audit'],record)
    print('[STAGE34_SCORE_INDEPENDENT_RELOAD_AUDIT_PASS] 12 signed model-target scores replayed; label-free')
    return e,ps,record


def score_contract_contents(root,e,ps,rid):
    parent=e['parent_files']
    ref=lambda key:{'path':rel(root,parent[key]),'sha256':sha(parent[key])}
    return {'stage':'Stage34','score_run_id':rid,
        'status':'INDEPENDENTLY_AUDITED_FROZEN_SAME_ALGORITHM_SCORES',
        'medical_grade':GRADE,
        'no_target_labels_used_to_fit_I9_or_comparators':True,
        'I9_equals_I7_plus_SBP_DBP_no_sedentary':True,
        'same_algorithms':list(ALGOS),
        'stage24a':{k:ref('a_'+k) for k in ('manifest','audit','freeze')},
        'stage24b':{k:ref('b_'+k) for k in ('manifest','audit','freeze')},
        'stage17':{'manifest':ref('kr_manifest')},
        'scoring_manifest':{'path':rel(root,ps['manifest']),'sha256':sha(ps['manifest'])},
        'scoring_audit':{'path':rel(root,ps['audit']),'sha256':sha(ps['audit'])},
        'score_freeze':{'path':rel(root,ps['freeze']),'sha256':sha(ps['freeze'])},
        'targets':{t:{'source_country':('US' if t=='KR2024' else 'KR'),
                      'path':rel(root,ps[t]),'sha256':sha(ps[t]),
                      'n_expected':4369 if t=='KR2024' else 4572}
                   for t in TARGETS},
        'limitations':SCORE_LIMITS}


def score_freeze(root,rid):
    e,ps,_=score_audit(root,rid)
    if ps['freeze'].exists():
        # Crash-safe continuation of the SAME researcher-signed decision: only
        # finish its exact, missing metadata contract; never sign a new decision.
        old=readj(ps['freeze'])
        need(old.get('decision')=='yes' and old.get('score_run_id')==rid and
             old.get('status')=='STAGE34_LABEL_FREE_SCORING_SCIENTIFIC_FREEZE_WITH_LIMITS' and
             old.get('score_manifest_sha256')==sha(ps['manifest']) and
             old.get('audit_sha256')==sha(ps['audit']) and
             old.get('code_sha256')==sha(root/CODE/NAME),
             'Existing signed scoring freeze changed; cannot resume contract')
        need(not (root/I9_CONTRACT).exists(),
             'Already signed Stage34 input scoring contract; do not overwrite')
        putj(root/I9_CONTRACT,score_contract_contents(root,e,ps,rid))
        print('[STAGE34_SCORE_EXISTING_FREEZE_CONTRACT_FINALIZED]',rid)
        return
    need(not (root/I9_CONTRACT).exists(), 'Official Stage34 scoring contract already exists; do not overwrite')
    print('STAGE34 LABEL-FREE SCORING | SCIENTIFIC FREEZE REVIEW')
    print('Frozen score n: KR2024 4369; US2021-2023 4572; M24/M29 each I7/I9/I10')
    for i,s in enumerate(SCORE_LIMITS,1):print(i,s)
    if not ask_yes('是否接受真实冻结模型的复评分审计，并签署Stage34输入合同（仅C层）？'):
        print('[STAGE34_SCORE_FREEZE_DECLINED]');return
    putj(ps['freeze'],{'stage':STAGE,'score_run_id':rid,
        'status':'STAGE34_LABEL_FREE_SCORING_SCIENTIFIC_FREEZE_WITH_LIMITS',
        'decision':'yes','score_manifest_sha256':sha(ps['manifest']),
        'audit_sha256':sha(ps['audit']),'code_sha256':sha(root/CODE/NAME),
        'medical_grade':GRADE,'no_target_outcomes_read':True,'limits':SCORE_LIMITS,
        'local_yes_no_only':True})
    putj(root/I9_CONTRACT,score_contract_contents(root,e,ps,rid))
    print('[STAGE34_SCORE_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]',rid)
    print('[STAGE34_I9_INPUT_CONTRACT_WRITTEN]',rel(root,root/I9_CONTRACT))


def score_verify(root,rid):
    e,ps,_=score_audit(root,rid)
    z=readj(ps['freeze'])
    need(z.get('status')=='STAGE34_LABEL_FREE_SCORING_SCIENTIFIC_FREEZE_WITH_LIMITS' and
         z.get('decision')=='yes' and z.get('medical_grade')==GRADE and
         z.get('score_manifest_sha256')==sha(ps['manifest']) and
         z.get('audit_sha256')==sha(ps['audit']) and
         z.get('code_sha256')==sha(root/CODE/NAME) and
         z.get('no_target_outcomes_read') is True and z.get('limits')==SCORE_LIMITS,
         'Score freeze not bound to independently audited output')
    contract=readj(root/I9_CONTRACT)
    need(contract==score_contract_contents(root,e,ps,rid),
         'Official Stage34 score input contract changed since scientific freeze')
    input_contract(root)   # Run original Stage34 formal input gate too.
    print('[VERIFIED_STAGE34_LABEL_FREE_SCORE_FREEZE_WITH_C_LAYER_LIMITS]',rid)
    print('[NEXT] Stage34 main --mode preflight / prepare; do not reuse this score-run-id for Stage34 main contract')


class Tests(unittest.TestCase):
    def test_I9_9_features_no_sedentary(self):
        self.assertEqual(len(SETS['I9']),9)
        self.assertNotIn('I10_sedentary_min_day',SETS['I9'])
    def test_I9_plus_sedentary_equals_I10(self):self.assertEqual(SETS['I10'],SETS['I9']+['I10_sedentary_min_day'])
    def test_I7_plus_BP_equals_I9(self):self.assertEqual(SETS['I9'],SETS['I7']+['I10_sbp_mmHg','I10_dbp_mmHg'])
    def test_fixed_methods(self):self.assertEqual(ALGOS,('M24','M29'))
    def test_no_model_train(self):self.assertNotIn('fit_predict(',R_CODE)
    def test_grade_no_promote(self):self.assertEqual(GRADE,'C_SUPPORT_ONLY_WITH_CAVEATS')
    def test_strict_us_period(self):
        d=pd.DataFrame({'period':['2021_2023','2021-2023'],'participant_id':['1','2']})
        self.assertEqual(periodize(d,'US2021_2023').period.tolist(),['2021-2023']*2)
    def test_unknown_period_blocks(self):
        with self.assertRaises(RuntimeError):periodize(pd.DataFrame({'period':['2022'],'participant_id':['1']}),'US2021_2023')
    def test_duplicate_id_blocks(self):
        with self.assertRaises(RuntimeError):periodize(pd.DataFrame({'period':['2024','2024'],'participant_id':['1','1']}),'KR2024')
    def test_scores_no_label(self):
        a=pd.DataFrame({'period':['2024'],'participant_id':['1'],Y:[1],
            **{f'p_{m}_{i}':[.5] for m in ALGOS for i in ('I7','I9','I10')}})
        with self.assertRaises(RuntimeError):score_keys(a,'KR2024')
    def test_scores_missing_same_algo_blocks(self):
        a=pd.DataFrame({'period':['2024'],'participant_id':['1'],'p_M24_I9':[.3]})
        with self.assertRaises(RuntimeError):score_keys(a,'KR2024')
    def test_scores_probability_range_blocks(self):
        a=pd.DataFrame({'period':['2024'],'participant_id':['1'],
            **{f'p_{m}_{i}':[2.] for m in ALGOS for i in ('I7','I9','I10')}})
        with self.assertRaises(RuntimeError):score_keys(a,'KR2024')
    def test_support_nested(self):
        d=pd.DataFrame({f:[1,2,3] for f in SETS['I10']});info=[]
        for f in SETS['I10']:
            info.append({'feature':f,'kind':'continuous','intersect_q01_q99':[1.,2.]})
        masks=support_masks(d,info)
        self.assertEqual(masks['I10'].tolist(),[True,True,False])
    def test_i9_vs_i10_brier_identity(self):
        y=np.array([0,1]);p9=np.array([.1,.7]);p10=np.array([.2,.9])
        self.assertAlmostEqual(np.mean((y-p9)**2-(y-p10)**2),.5*((.01+.09)-(.04+.01)))
    def test_top20_ties_fractional(self):
        y=[1,0,1,0];p=[.5,.5,.5,.5];w=[1,1,1,1]
        self.assertAlmostEqual(top_weighted_capture(y,p,w),.2)
    def test_top20_perfect(self):
        y=[1,0,0,0,0];p=[.9,.1,.1,.1,.1];w=[1]*5
        self.assertEqual(top_weighted_capture(y,p,w),1.)
    def test_auc_ties(self):self.assertAlmostEqual(auc([0,1],[.5,.5],[1,1]),.5)
    def test_whole_survey_R(self):
        self.assertIn('svydesign(',R_CODE);self.assertIn('subset(full,F4==1',R_CODE)
    def test_preflight_requires_real_stage24a_input(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(RuntimeError):input_contract(Path(td))
    def test_no_recalibration(self):
        self.assertNotIn('fit_m1_m2(',R_CODE)
    def test_score_fixed_country_sources(self):
        self.assertEqual(SCORE_TASKS['KR2024']['M29']['I7'],'M29_I7')
        self.assertEqual(SCORE_TASKS['US2021_2023']['M24']['I10'],'BR_M24_I10')
    def test_source_output_binds_without_labels(self):
        self.assertEqual(set(SCORE_TASKS),set(TARGETS))
        self.assertEqual(len(SCORE_TASKS['KR2024']),2)
        self.assertEqual(len(SCORE_TASKS['KR2024']['M24']),3)
    def test_score_keys_bad_probability(self):
        d=pd.DataFrame({'period':['2024'],'participant_id':['1'],**{f'p_{m}_{i}':[.25] for m in ALGOS for i in ('I7','I9','I10')}})
        d['p_M24_I9']=-.01
        with self.assertRaises(RuntimeError):score_keys(d,'KR2024')
    def test_score_path_guard(self):
        with self.assertRaises(RuntimeError):score_runpaths(Path('/tmp'),'../../other')
    def test_stage24a_country_specific_i9_source(self):
        src,path=score_model_dir(Path('/tmp/test-project'),'US2021_2023','M29','I9')
        self.assertEqual(src,'Stage24A')
        self.assertTrue(str(path).endswith(S24A+'_KR/Models/M29'))
    def test_scoring_is_label_free(self):
        self.assertNotIn(Y,SCORING_COLS)

    def test_stage19_signed_historical_alias_is_exactly_mapped(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            s12=d/'signed12.py';s19=d/'signed19.py'
            s12.write_text('pass\n');s19.write_text('pass\n')
            self.assertEqual(score_serialized_source_for_alias(
                'stage19_frozen_stage20',s12,s19),s19)
            self.assertEqual(score_serialized_source_for_alias(
                'stage12_signed_for_stage24b',s12,s19),s12)
            with self.assertRaises(RuntimeError):
                score_serialized_source_for_alias('stage19_unapproved_module',s12,s19)

    def test_korean_stage13_14_15_historical_aliases_are_exact(self):
        source12=Path('/signed/stage12.py');source19=Path('/signed/stage19.py')
        for n in (13,14,15):
            alias='stage12_signed_stage'+str(n)
            self.assertIn(alias,KR_STAGE12_SERIALIZATION_ALIASES)
            self.assertEqual(score_serialized_source_for_alias(alias,source12,source19),source12)
        with self.assertRaises(RuntimeError):
            score_serialized_source_for_alias('stage12_signed_stage16',source12,source19)
        with self.assertRaises(RuntimeError):
            score_serialized_source_for_alias('stage12_unsigned_STAGE13',source12,source19)

    def test_korean_historical_alias_columns_checked_not_features(self):
        for n in (13,14,15):
            cls=type('SignedKRStage12Alias',(),{
                '__module__':'stage12_signed_stage'+str(n),
                'transform':lambda self,d:d.copy()})
            pp=cls();pp.columns=list(SETS['I9'])
            pp.features=list(reversed(SETS['I9']))
            self.assertEqual(score_verified_preprocessor_feature_order(pp,'I9'),'columns')
            pp.columns=list(reversed(SETS['I9']))
            with self.assertRaises(RuntimeError):
                score_verified_preprocessor_feature_order(pp,'I9')

    def test_korean_stage13_signed_joblib_roundtrip_real_module(self):
        import joblib
        alias='stage12_signed_stage13'
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);s12=d/'signed_stage12.py';s19=d/'signed_stage19.py'
            s19.write_text('pass\n',encoding='utf-8')
            s12.write_text(
                'class FoldwiseTransform:\n'
                '    def __init__(self, columns): self.columns=list(columns)\n'
                '    def transform(self, frame): return frame.copy()\n',encoding='utf-8')
            old=sys.modules.get(alias)
            try:
                spec=importlib.util.spec_from_file_location(alias,str(s12))
                mod=importlib.util.module_from_spec(spec)
                sys.modules[alias]=mod;spec.loader.exec_module(mod)
                path=d/'korean.joblib'
                joblib.dump(mod.FoldwiseTransform(SETS['I9']),path)
                sys.modules.pop(alias,None)
                loaded=score_load_joblib(path,s12,s19)
                self.assertEqual(type(loaded).__module__,alias)
                self.assertEqual(score_verified_preprocessor_feature_order(loaded,'I9'),'columns')
            finally:
                sys.modules.pop(alias,None)
                if old is not None:sys.modules[alias]=old

    def test_korean_stage14_and_15_joblib_load_after_alias_registration(self):
        import joblib
        for alias,info in (('stage12_signed_stage14','I7'),('stage12_signed_stage15','I10')):
            with tempfile.TemporaryDirectory() as td:
                d=Path(td);s12=d/'stage12.py';s19=d/'stage19.py'
                s19.write_text('pass\n',encoding='utf-8')
                s12.write_text(
                    'class FoldwiseTransform:\n'
                    '    def __init__(self, columns): self.columns=list(columns)\n'
                    '    def transform(self, frame): return frame.copy()\n',encoding='utf-8')
                old={a:sys.modules.get(a) for a in KR_STAGE12_SERIALIZATION_ALIASES}
                try:
                    spec=importlib.util.spec_from_file_location(alias,str(s12))
                    mod=importlib.util.module_from_spec(spec)
                    sys.modules[alias]=mod;spec.loader.exec_module(mod)
                    path=d/'frozen.joblib'
                    joblib.dump(mod.FoldwiseTransform(SETS[info]),path)
                    for a in KR_STAGE12_SERIALIZATION_ALIASES:sys.modules.pop(a,None)
                    score_preprocessor_aliases(s12)
                    loaded=score_load_joblib(path,s12,s19)
                    self.assertEqual(score_verified_preprocessor_feature_order(loaded,info),'columns')
                finally:
                    for a in KR_STAGE12_SERIALIZATION_ALIASES:
                        sys.modules.pop(a,None)
                        if old[a] is not None:sys.modules[a]=old[a]

    def test_korean_stage12_alias_collision_is_blocked(self):
        import types
        alias='stage12_signed_stage13'
        old=sys.modules.get(alias)
        fake=types.ModuleType(alias)
        fake.__file__='/different/unsigned_stage12.py'
        try:
            sys.modules[alias]=fake
            with self.assertRaises(RuntimeError):
                score_preprocessor_aliases(Path('/expected/signed_stage12.py'))
        finally:
            sys.modules.pop(alias,None)
            if old is not None:sys.modules[alias]=old

    def test_stage19_signed_alias_joblib_reload(self):
        import joblib
        alias=US_STAGE19_SERIALIZATION_ALIAS
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            s12=d/'signed12.py';s19=d/'signed19.py'
            s12.write_text('pass\n')
            s19.write_text('class FrozenTransform:\n    def __init__(self, value): self.value = value\n')
            spec=importlib.util.spec_from_file_location(alias,str(s19))
            mod=importlib.util.module_from_spec(spec)
            original=sys.modules.get(alias)
            try:
                sys.modules[alias]=mod
                spec.loader.exec_module(mod)
                p=d/'frozen.joblib'
                joblib.dump(mod.FrozenTransform(17),p)
                sys.modules.pop(alias,None)
                loaded=score_load_joblib(p,s12,s19)
                self.assertEqual(loaded.value,17)
                self.assertEqual(type(loaded).__module__,alias)
            finally:
                sys.modules.pop(alias,None)
                if original is not None:sys.modules[alias]=original

    def test_stage12_signed_joblib_i9_full_native_score_path(self):
        import joblib
        alias='stage12_signed_for_stage24b'
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);s12=d/'signed12.py';s19=d/'signed19.py'
            s19.write_text('pass\n',encoding='utf-8')
            s12.write_text(
                'import numpy as np\n'
                'class MockKRStage12Preprocessor:\n'
                '    def __init__(self, columns): self.columns=list(columns)\n'
                '    def transform(self, X): return X.copy()\n'
                'class MockM24Estimator:\n'
                '    def predict_proba(self, X):\n'
                '        return np.tile(np.array([[0.2,0.8]]),(len(X),1))\n',
                encoding='utf-8')
            spec=importlib.util.spec_from_file_location(alias,str(s12))
            mod=importlib.util.module_from_spec(spec)
            old=sys.modules.get(alias)
            try:
                sys.modules[alias]=mod;spec.loader.exec_module(mod)
                folder=d/'model';folder.mkdir()
                joblib.dump(mod.MockKRStage12Preprocessor(SETS['I9']),
                            folder/'Preprocessor.joblib')
                joblib.dump(mod.MockM24Estimator(),folder/'Estimator.joblib')
                sys.modules.pop(alias,None)
                x=pd.DataFrame({col:[float(i),float(i+1)]
                     for i,col in enumerate(SETS['I9'])})
                pred=score_native(d,{'source':'Stage24B','folder':folder},x,
                                  'M24','I9',s12,s19)
                np.testing.assert_allclose(pred,[0.8,0.8])
            finally:
                sys.modules.pop(alias,None)
                if old is not None:sys.modules[alias]=old

    def test_stage19_signed_joblib_i9_full_native_score_path(self):
        # Exercise the actual score_native M24 path, rather than merely testing
        # its feature-order helper; all records and estimators are synthetic.
        import joblib
        alias=US_STAGE19_SERIALIZATION_ALIAS
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);s12=d/'signed12.py';s19=d/'signed19.py'
            s12.write_text('pass\n',encoding='utf-8')
            s19.write_text(
                'import numpy as np\n'
                'class MockUSStage19Preprocessor:\n'
                '    def __init__(self, features): self.features=list(features)\n'
                '    def transform(self, X): return X.copy()\n'
                'class MockM24Estimator:\n'
                '    def predict_proba(self, X):\n'
                '        return np.tile(np.array([[0.65,0.35]]),(len(X),1))\n',
                encoding='utf-8')
            spec=importlib.util.spec_from_file_location(alias,str(s19))
            mod=importlib.util.module_from_spec(spec)
            old=sys.modules.get(alias)
            try:
                sys.modules[alias]=mod;spec.loader.exec_module(mod)
                folder=d/'model';folder.mkdir()
                joblib.dump(mod.MockUSStage19Preprocessor(SETS['I9']),
                            folder/'Preprocessor.joblib')
                joblib.dump(mod.MockM24Estimator(),folder/'Estimator.joblib')
                sys.modules.pop(alias,None)
                x=pd.DataFrame({col:[float(i),float(i+1)]
                     for i,col in enumerate(SETS['I9'])})
                pred=score_native(d,{'source':'Stage24A','folder':folder},x,
                                  'M24','I9',s12,s19)
                np.testing.assert_allclose(pred,[0.35,0.35])
                self.assertEqual(len(pred),2)
            finally:
                sys.modules.pop(alias,None)
                if old is not None:sys.modules[alias]=old

    def test_stage19_provenance_gate_is_signed_not_name_only(self):
        import inspect as _inspect
        body=_inspect.getsource(score_source_evidence)
        self.assertIn("us24a.get('manifest_sha256')==sha(p['us24_manifest'])",body)
        self.assertIn("us24m.get('source_sha256',{}).get(rel(root,p['code19']))==sha(p['code19'])",body)

    def test_stage19_verified_features_not_columns_for_i9(self):
        # Reproduce the exact signed US Stage19 vs Stage12 API difference.
        cls=type('SyntheticSignedUSStage19',(),{
            '__module__':US_STAGE19_SERIALIZATION_ALIAS,
            'transform':lambda self,d:d.copy()})
        pp=cls()
        pp.features=list(SETS['I9'])
        self.assertFalse(hasattr(pp,'columns'))
        self.assertEqual(score_verified_preprocessor_feature_order(pp,'I9'),'features')

    def test_stage12_signed_columns_not_features_for_i9(self):
        cls=type('SyntheticSignedKRStage12',(),{
            '__module__':'stage12_signed_for_stage24a',
            'transform':lambda self,d:d.copy()})
        pp=cls()
        pp.columns=list(SETS['I9'])
        self.assertFalse(hasattr(pp,'features'))
        self.assertEqual(score_verified_preprocessor_feature_order(pp,'I9'),'columns')

    def test_signed_preprocessor_wrong_feature_order_blocks(self):
        for module,attr in ((US_STAGE19_SERIALIZATION_ALIAS,'features'),
                            ('stage12_frozen_for_stage17','columns')):
            cls=type('SyntheticSignedPP',(),{'__module__':module,
                    'transform':lambda self,d:d.copy()})
            pp=cls();setattr(pp,attr,list(reversed(SETS['I9'])))
            with self.assertRaises(RuntimeError):
                score_verified_preprocessor_feature_order(pp,'I9')

    def test_unknown_preprocessor_origin_blocks_even_if_features_match(self):
        cls=type('UnapprovedPreprocessor',(),{
            '__module__':'arbitrary_unapproved_worker',
            'transform':lambda self,d:d.copy()})
        pp=cls();pp.features=list(SETS['I9']);pp.columns=list(SETS['I9'])
        with self.assertRaises(RuntimeError):
            score_verified_preprocessor_feature_order(pp,'I9')

    def test_stage19_alias_must_not_substitute_stage12_columns(self):
        cls=type('SignedStage19IncorrectProperty',(),{
            '__module__':US_STAGE19_SERIALIZATION_ALIAS,
            'transform':lambda self,d:d.copy()})
        pp=cls();pp.columns=list(SETS['I9'])
        with self.assertRaises(RuntimeError):
            score_verified_preprocessor_feature_order(pp,'I9')

    def test_serialized_source_unknown_alias_blocks(self):
        with self.assertRaises(RuntimeError):
            score_serialized_source_for_alias('stage20_forged',Path('/x'),Path('/y'))

    def test_canonical_main_accepts_extra_stage34_named_files(self):
        # The old version's global glob gate would falsely reject this case.
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);folder=root/CODE;folder.mkdir(parents=True)
            canonical=folder/NAME;canonical.write_text('signed main')
            (folder/'Stage34_old_backup.py').write_text('old')
            (folder/'Stage 34_legacy.py').write_text('old')
            active(root,source_path=canonical)

    def test_canonical_main_rejects_noncanonical_entrypoint(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);folder=root/CODE;folder.mkdir(parents=True)
            canonical=folder/NAME;canonical.write_text('canonical')
            unrelated=folder/'Stage34_old_backup.py';unrelated.write_text('old')
            with self.assertRaises(RuntimeError):active(root,source_path=unrelated)

    def test_scoring_contract_manifest_and_freeze_bound_by_code(self):
        import inspect as _inspect
        body=_inspect.getsource(input_contract)
        self.assertIn('scoring_manifest',body)
        self.assertIn('score_freeze',body)
        self.assertIn('score_manifest_sha256',body)
        self.assertIn('researcher-approved scientific freeze',body)

    def test_scoring_contract_binds_both_target_scores_and_model_parent(self):
        import inspect as _inspect
        body=_inspect.getsource(input_contract)
        self.assertIn('stage24b_manifest_sha256',body)
        self.assertIn('score_export_sha256',body)
        self.assertIn('no_target_label_based_scoring_or_selection',body)

    def test_scoring_freeze_requires_audit_and_no_overwrite(self):
        import inspect as _inspect
        body=_inspect.getsource(score_freeze)
        self.assertIn('score_audit(root,rid)',body)
        self.assertIn('not (root/I9_CONTRACT).exists()',body)
        self.assertIn('putj(root/I9_CONTRACT',body)

    def test_scoring_export_contract_contains_hashed_manifest(self):
        import inspect as _inspect
        body=_inspect.getsource(score_contract_contents)
        self.assertIn("'scoring_manifest'",body)
        self.assertIn("'score_freeze'",body)


def selftest():
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
    r=unittest.TextTestRunner(verbosity=2).run(suite)
    if not r.wasSuccessful():raise SystemExit(1)
    print('[STAGE34_SELFTEST_PASS]',r.testsRun,'synthetic checks; no target rows or model bundles accessed')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',required=True,choices=['selftest','inspect','preflight','prepare','approve','run','audit','freeze','verify-approved',
        'score-inspect','score-preflight','score-prepare','score-approve','score-run','score-audit','score-freeze','score-verify-approved'])
    p.add_argument('--run-id',default=None)
    args=p.parse_args()
    if args.mode=='selftest':return selftest()
    root=root_from_source()
    if args.mode=='inspect':return inspect(root)
    if args.mode=='score-inspect':return score_inspect(root)
    if args.mode=='score-preflight':return score_preflight(root)
    if args.mode=='score-prepare':return score_prepare(root)
    if args.mode=='preflight':return preflight(root)
    if args.mode=='prepare':return prepare(root)
    need(args.run_id is not None,'--run-id required for '+args.mode)
    acts={'approve':approve,'run':run,'audit':audit,'freeze':freeze,'verify-approved':verify,
          'score-approve':score_approve,'score-run':score_run,'score-audit':score_audit,
          'score-freeze':score_freeze,'score-verify-approved':score_verify}
    acts[args.mode](root,args.run_id)

if __name__=='__main__':
    try:main()
    except (RuntimeError,ValueError,KeyError,FileNotFoundError) as e:
        print(str(e),file=sys.stderr)
        raise SystemExit(2)
