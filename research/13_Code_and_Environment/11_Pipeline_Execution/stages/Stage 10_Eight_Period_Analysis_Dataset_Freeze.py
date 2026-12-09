#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage10 — eight-period analysis-ready data and role/label freeze (protocol 2026-11-16).

Single entry: run, audit, freeze. Never read KR2024 outcomes or validation labels.
Requires exact Stage09 2026-11-16 signed run. Preserves A/B/C population contracts.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

NAME = 'Stage 10_Eight_Period_Analysis_Dataset_Freeze.py'
ST09 = 'Stage 09_Survey_Weights_Common_Population_and_PSU_Design.py'
SIGNED09 = 'Stage09_20261116T080947_596931Z'
DATA = Path('04_Analysis_Ready_Data')
QC = Path('14_Quality_Control_and_Audit/Stage10')
S09 = Path('03_Joint_Data_Harmonization/07_Survey_Design')
S07 = Path('03_Joint_Data_Harmonization/05_Missingness_and_Scoreability')
S03 = Path('03_Joint_Data_Harmonization/02_Cohort_Eligibility')
S02 = Path('03_Joint_Data_Harmonization/01_Outcome_Harmonization')
S03QC = Path('14_Quality_Control_and_Audit/03_Cohort_QC/Stage03')
S02QC = Path('14_Quality_Control_and_Audit/02_Harmonization_QC/Stage02')
DEV = {('NHANES','2011_2012'),('NHANES','2013_2014'),('KNHANES','2022'),('KNHANES','2023')}
FEATURES = ['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker',
            'I7_education_3level','I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
FLAGS = ['I5_scoreable','I7_scoreable','I9_sensitivity_scoreable','I10_scoreable','fallback_information_set']
BASE = ['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker',
        'I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg','BMI_ge_30']
COUNTS = {
 ('NHANES','2011_2012'):(4712,4296,3942), ('NHANES','2013_2014'):(4891,4614,4260),
 ('NHANES','2015_2016'):(4716,4327,3993), ('NHANES','2017_March2020'):(7550,6713,5887),
 ('NHANES','2021_2023'):(6309,4890,4572), ('KNHANES','2022'):(4614,4473,3874),
 ('KNHANES','2023'):(5118,4947,4369)}


def need(condition, message):
    if not condition: raise RuntimeError('STAGE10_STOP: '+str(message))

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''): h.update(chunk)
    return h.hexdigest()

def jread(p):
    need(p.is_file(),f'File missing: {p}')
    return json.loads(p.read_text(encoding='utf-8'))

def jout(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f: json.dump(x,f,ensure_ascii=False,sort_keys=True,indent=2);f.write('\n')

def crecord(p,rows,fields=None):
    need(rows or fields,'Cannot write CSV without fields')
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields or list(rows[0]),extrasaction='ignore');w.writeheader();w.writerows(rows)

def crows(p):
    need(p.is_file(),f'File missing: {p}')
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def rel(root,p):
    p=Path(p).resolve();need(p.is_relative_to(root.resolve()),'Non-project path: '+str(p))
    return p.relative_to(root.resolve()).as_posix()

def roles(country, period):
    return 'DEVELOPMENT' if (country,period) in DEV else 'TEMPORAL_OR_TRANSFER_EVALUATION_FEATURES_ONLY'

def stage09_module(root):
    p=root/'13_Code_and_Environment/11_Pipeline_Execution/stages'/ST09
    need(p.is_file(),'Signed Stage09 official script missing')
    spec=importlib.util.spec_from_file_location('stage09_signed_official',p)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod,p

def preflight(root):
    mod, script=stage09_module(root)
    a09path=root/QC.parent/'Stage09/Approvals'/SIGNED09/'Stage09_Scientific_Freeze_APPROVED.json'
    a09=jread(a09path)
    need(a09.get('run_id')==SIGNED09 and a09.get('status')=='SCIENTIFIC_SURVEY_DESIGN_FREEZE_WITH_LIMITS_PASS','Stage09 not scientifically frozen')
    out09,m09,g09=mod.validate_run(root,SIGNED09)
    need(a09.get('stage09_manifest_sha256')==digest(out09/'Stage09_Manifest.json') and
         a09.get('stage09_gate_sha256')==digest(out09/'Stage09_Scientific_Gate.json') and
         a09.get('stage09_code_sha256')==digest(script),'Signed Stage09 code/manifest/gate changed')
    need(a09.get('stage08_approval_sha256')==m09.get('stage08_approval_sha256'), 'Stage09 approval-Stage08 lineage mismatch')
    need(a09.get('r_survey_reference_status')=='R_SURVEY_REFERENCE_PASS' and
         g09.get('r_reference_status')=='R_SURVEY_REFERENCE_PASS','Actual R survey verification missing')
    need(a09.get('stage09_output_sha256')==m09.get('outputs'),'Stage09 output hashes differ from approval')
    need(g09.get('stage08_restrictions_preserved') is True and g09.get('i9_sensitivity_only') is True,
         'Stage08 caveats/I9 sensitivity contract not inherited')
    st07=mod.signed_stage07(root,mod.signed_stage08(root,m09['stage08_signed_run']))
    # Stage01 original READ-ONLY raw-source inventory: 40 XPT + 3 Korean SAS/ZIP.
    raw_inventory=root/'14_Quality_Control_and_Audit/01_Data_QC/Stage01/Stage01_Source_Manifest.csv'
    raw_entries=crows(raw_inventory)
    need(len(raw_entries)==43 and len({r['path'] for r in raw_entries})==43, 'Stage01 raw inventory incomplete')
    for r in raw_entries:
        original=(root/r['path']).resolve()
        need(original.is_relative_to((root/'02_Raw_Data_READ_ONLY').resolve()),'Raw input path outside protected folder')
        need(original.is_file() and digest(original)==r['sha256'], 'Raw source SHA-256 changed: '+r['path'])
    # Verify Stage03 lineage and the original Stage03 baseline specification.
    stage03ap=[]
    for p in (root/S03QC).glob('Stage03_*/Stage03_Scientific_Freeze_APPROVED.json'):
        a=jread(p)
        if a.get('status')=='SCIENTIFIC_COHORT_FREEZE_PASS' and a.get('run_id')==p.parent.name:
            v=p.parent/'Stage03_Verification.json'
            if v.is_file() and a.get('stage03_verification_sha256')==digest(v) and jread(v).get('output_sha256',{}).get('Eligible_Cohort_IDs.parquet')==st07['verification']['stage03_cohort_ids_sha256']:
                stage03ap.append((p,a,v,jread(v)))
    need(len(stage03ap)==1,'One hash-matching Stage03 scientific approval required')
    p3,a3,v3,m3=stage03ap[0]
    base03=root/S03/a3['run_id']
    for filename,hexdigest in m3['output_sha256'].items():
        f=base03/filename;need(f.is_file() and digest(f)==hexdigest,'Stage03 frozen output changed: '+filename)
    specfile=base03/'Clinical_Baseline_Profile_Spec.csv'
    spec=crows(specfile)
    need(len(spec)==10 and {r['predictor_id'] for r in spec}=={f'X{i:02d}' for i in range(1,11)},'Stage03 baseline 10-construct specification changed')
    # Stage03 stored immutable reference to the Stage02 approved label sources.
    ap2=root/S02QC/m3['stage02_run_id']/'Stage02_Scientific_Freeze_APPROVED.json'
    a2=jread(ap2)
    need(digest(ap2)==m3['stage02_approval_sha256'] and a2.get('scientific_freeze_status')=='SCIENTIFIC_METHOD_FREEZE_PASS','Stage02 signed lineage changed')
    v2=root/S02QC/m3['stage02_run_id']/'Stage02_Verification.json'
    need(digest(v2)==a2.get('verification_sha256'),'Stage02 scientific verification hash changed')
    for filename,hexdigest in a2['outcome_hashes'].items():
        file=root/filename;need(file.is_file() and digest(file)==hexdigest,'Stage02 frozen label file changed: '+filename)
        need('2024' not in filename,'KR2024 label path is forbidden')
    sources={(row['country'],str(row['period'])):root/row['output_path'] for row in jread(v2)['files']}
    need(len(sources)==7 and all(x in sources for x in DEV),'Stage02 development label source registry incomplete')
    return dict(mod=mod, stage09=out09, a09path=a09path, a09=a09, m09=m09, g09=g09,
                s07=st07['base'],s07verify=st07['verification'],
                stage03=base03, stage03ap=p3, stage03spec=specfile,
                stage02ap=ap2, raw_inventory=raw_inventory, label_sources=sources)

def unique_ids(x,label):
    x=x.astype('string')
    need(x.notna().all() and not x.duplicated().any(),label+': missing/duplicate IDs')
    return x

def build_period(root,run,ctx,country,period):
    holdout=(country,period)==('KNHANES','2024')
    f07=ctx['s07']/('HOLDOUT_2024_RESTRICTED/Stage07_KNHANES_2024.parquet' if holdout else f'Stage07_{country}_{period}.parquet')
    allowed=['participant_id',*FEATURES,*FLAGS]
    if not holdout:allowed+=['hba1c_lab_observed','is_common_I10_measured']
    feat=pd.read_parquet(f07,columns=allowed)
    feat['participant_id']=unique_ids(feat.participant_id,f'{country}/{period} Stage07')
    designpath=ctx['stage09']/('HOLDOUT_2024_RESTRICTED' if holdout else 'Design_Inputs')/f'Design_{country}_{period}.csv.gz'
    fields=['participant_id','survey_stratum_key','survey_psu_key','base_weight','evaluation_weight','in_clinical']
    if not holdout:fields+=['in_lab','in_I5','in_I7','in_I10','in_common']
    frame=pd.read_csv(designpath,compression='gzip',usecols=fields,dtype={'participant_id':'string','survey_stratum_key':'string','survey_psu_key':'string'})
    frame['participant_id']=unique_ids(frame.participant_id,f'{country}/{period} Stage09 design')
    need(set(feat.participant_id).issubset(set(frame.participant_id)),f'{country}/{period}: Stage07 IDs not in design frame')
    merged=feat.merge(frame,on='participant_id',how='left',validate='one_to_one',indicator=True)
    need(merged['_merge'].eq('both').all() and merged.in_clinical.eq(1).all(),f'{country}/{period}: clinical domain linkage mismatch')
    merged=merged.drop(columns=['_merge'])
    need((merged.base_weight>0).all() and merged.survey_stratum_key.notna().all() and merged.survey_psu_key.notna().all(),f'{country}/{period}: invalid candidate design')
    for col in FEATURES: merged[col]=pd.to_numeric(merged[col],errors='coerce')
    if holdout:
        need(not any('Y_' in col or 'hba1c' in col.lower() for col in merged), 'KR2024 outcome leakage')
        target=run/'HOLDOUT_2024_RESTRICTED'/'KNHANES_2024_NONLAB_AND_DESIGN_ONLY.parquet'
        target.parent.mkdir(parents=True,exist_ok=True);os.chmod(target.parent,0o700)
        merged.to_parquet(target,index=False);os.chmod(target,0o600)
        jout(run/'HOLDOUT_2024_RESTRICTED'/'Stage10_KR2024_Access_Log.json',{
             'outcome_read':False,'label_access':False,'aggregate_published':False,
             'model_selection_permitted':False,'data_role':'LOCKED_FUTURE_EVALUATION_FEATURES_ONLY',
             'stage07_source_hash':digest(f07),'stage09_design_source_hash':digest(designpath)})
        os.chmod(run/'HOLDOUT_2024_RESTRICTED'/'Stage10_KR2024_Access_Log.json',0o600)
        print('KNHANES 2024: RESTRICTED_NONLAB_ONLY; outcome NOT accessed',flush=True)
        return None
    expected=COUNTS[(country,period)]
    actual=(len(merged),int(merged.hba1c_lab_observed.sum()),int(merged.is_common_I10_measured.sum()))
    need(actual==expected,f'{country}/{period}: Stage07 counts changed: {actual}')
    for col,flag in [('I5_scoreable','in_I5'),('I7_scoreable','in_I7'),('I10_scoreable','in_I10'),('hba1c_lab_observed','in_lab'),('is_common_I10_measured','in_common')]:
        need(merged[col].astype(bool).eq(merged[flag].astype(bool)).all(),f'{country}/{period}: Stage07/09 {col} mismatch')
    merged['country']=country;merged['period']=period;merged['data_role']=roles(country,period)
    merged['paired_I10_eval']=merged.in_common.astype('int8')
    if (country,period) in DEV:
        labels=pd.read_csv(ctx['label_sources'][(country,period)],compression='gzip',
                           usecols=['participant_id','Y_HbA1c_ge_5p7_candidate'],dtype={'participant_id':'string'})
        labels['participant_id']=unique_ids(labels.participant_id,f'{country}/{period} Stage02 labels')
        merged=merged.merge(labels,on='participant_id',how='left',validate='one_to_one',indicator='label_link')
        need(merged.label_link.eq('both').all(),'Missing Stage02 source IDs for clinical cohort')
        observed=merged.hba1c_lab_observed.astype(bool)
        y=merged.Y_HbA1c_ge_5p7_candidate
        need(y[observed].notna().all() and y[~observed].isna().all() and y[observed].isin([0,1]).all(),
             f'{country}/{period}: lab status and development label mismatch')
        merged=merged.drop(columns=['label_link'])
        # Stage09's already approved country-specific equal-period pooling rule.
        merged['development_weight']=merged.evaluation_weight*0.5
    need(not any(c in merged.columns for c in ('LBXGH','HE_HbA1c','hba1c_percent_candidate')),
         'Raw HbA1c value leaked into Stage10 snapshot')
    folder='Development' if (country,period) in DEV else 'Evaluation_Features_ONLY'
    snapshot=run/folder/f'Analysis_{country}_{period}.parquet'
    snapshot.parent.mkdir(parents=True,exist_ok=True)
    if (country,period) not in DEV:
        need(not any('Y_HbA1c' in c for c in merged.columns), 'Validation label leaked')
    merged.to_parquet(snapshot,index=False)
    if (country,period) in DEV:
        modeling=merged.loc[merged.paired_I10_eval.eq(1)].copy()
        need(modeling['Y_HbA1c_ge_5p7_candidate'].notna().all() and modeling[FEATURES].notna().all(axis=None),
             'Development I10 common cohort incomplete')
        modeling.to_parquet(run/'Development'/f'Modeling_I10_{country}_{period}.parquet',index=False)
    # Full-frame baseline inputs MUST retain all sampling frame participants.
    # No outcome values and no validation / holdout labels in these inputs.
    public=frame.merge(feat[['participant_id',*BASE[:-1]]],on='participant_id',how='left',validate='one_to_one')
    public['BMI_ge_30']=(pd.to_numeric(public['I5_bmi_kg_m2'],errors='coerce')>=30).astype(float)
    public.loc[pd.to_numeric(public['I5_bmi_kg_m2'],errors='coerce').isna(),'BMI_ge_30']=float('nan')
    public['country']=country;public['period']=period
    bpath=run/'Baseline_Full_Frame_Inputs'/f'Baseline_{country}_{period}.csv.gz'
    bpath.parent.mkdir(parents=True,exist_ok=True)
    public.to_csv(bpath,index=False,compression={'method':'gzip','compresslevel':6,'mtime':0})
    print(f'{country} {period}: clinical={actual[0]} measured={actual[1]} I10_pair={actual[2]} | {folder}',flush=True)
    return {'country':country,'period':period,'role':roles(country,period),
            'clinical_n':actual[0],'lab_n':actual[1],'I10_common_n':actual[2],
            'baseline_input_file':rel(root,bpath),'source_stage07_sha256':digest(f07),
            'source_stage09_design_sha256':digest(designpath),
            'snapshot_sha256':digest(snapshot)}

R_BASELINE = r'''args<-commandArgs(trailingOnly=TRUE)
if(length(args)!=3)stop('expected manifest, output file, project root')
if(!requireNamespace('survey',quietly=TRUE))stop('R survey package required')
options(survey.lonely.psu='adjust',survey.adjust.domain.lonely=TRUE)
meta<-read.csv(args[1],stringsAsFactors=FALSE,check.names=FALSE)
variables<-c('I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker','I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg','BMI_ge_30')
binary<-c('I5_female','I5_current_smoker','I7_hypertension_history','BMI_ge_30')
result<-list()
for(i in seq_len(nrow(meta))){
  m<-meta[i,]
  d<-read.csv(gzfile(file.path(args[3],m$baseline_input_file)),stringsAsFactors=FALSE,check.names=FALSE)
  for(n in c('base_weight','in_clinical',variables))d[[n]]<-as.numeric(d[[n]])
  d<-d[is.finite(d$base_weight)&d$base_weight>0&!is.na(d$survey_stratum_key)&!is.na(d$survey_psu_key),,drop=FALSE]
  design<-survey::svydesign(id=~survey_psu_key,strata=~survey_stratum_key,weights=~base_weight,data=d,nest=TRUE)
  domain<-subset(design,in_clinical==1)
  df<-survey::degf(design)
  if(!is.finite(df)||df<=0)stop('invalid design df: ',m$period)
  for(v in variables){
    z<-domain$variables[[v]]
    usable<-sum(!is.na(z))
    if(usable<2)stop('No analyzable baseline values for ',m$period,' ',v)
    if(v %in% binary && any(!z[!is.na(z)] %in% c(0,1)))stop('invalid binary ',v)
    fit<-survey::svymean(as.formula(paste0('~',v)),domain,na.rm=TRUE)
    est<-as.numeric(coef(fit))[1];se<-as.numeric(survey::SE(fit))[1]
    if(!is.finite(est)||!is.finite(se))stop('bad design-based estimate for ',m$period,' ',v)
    q<-qt(0.975,df=df); lo<-est-q*se;hi<-est+q*se
    if(v %in% binary){lo<-max(0,lo);hi<-min(1,hi)}
    result[[length(result)+1]]<-data.frame(country=m$country,period=m$period,role=m$role,
      variable=v,statistic=ifelse(v %in% binary,'weighted_proportion','weighted_mean'),
      eligible_clinical_n=as.integer(m$clinical_n),nonmissing_unweighted_n=as.integer(usable),
      estimate=est,standard_error=se,ci95_low=lo,ci95_high=hi,
      design_df=df,weight_type='CLINICAL_BASE_WEIGHT',
      interval='survey_linearization_t_full_design_df',stringsAsFactors=FALSE)
  }
}
write.csv(do.call(rbind,result),args[2],row.names=FALSE,fileEncoding='UTF-8')
'''

def r_baselines(run,records,root):
    manifest=run/'R_Baseline_Input_Manifest.csv'
    crecord(manifest,records)
    script=run/'Stage10_R_survey_baseline.R';script.write_text(R_BASELINE,encoding='utf-8')
    output=run/'Cardiometabolic_Baseline_Weighted.csv'
    rscript=shutil.which('Rscript')
    if rscript is None:
        (run/'R_Baseline_Status.txt').write_text('R_NOT_INSTALLED\n',encoding='utf-8')
        return 'PENDING_R_SURVEY'
    p=subprocess.run([rscript,'--vanilla',str(script),str(manifest),str(output),str(root)],capture_output=True,text=True,timeout=600)
    if p.returncode!=0 or not output.is_file():
        (run/'R_Baseline_Status.txt').write_text(('R_RUN_FAILED\n'+p.stderr+'\n'+p.stdout)[:12000],encoding='utf-8')
        return 'PENDING_R_SURVEY'
    rows=crows(output)
    need(len(rows)==(len(COUNTS)+2)*len(BASE),'R survey baseline output row count incomplete')
    keys={(r['country'],r['period'],r['variable']) for r in rows}
    need(len(keys)==len(rows) and all(float(r['design_df'])>0 for r in rows),'R baseline duplicates/invalid df')
    need(all(np.isfinite(float(r[k])) for r in rows for k in ['estimate','standard_error','ci95_low','ci95_high']),
         'R baseline non-finite results')
    (run/'R_Baseline_Status.txt').write_text('R_SURVEY_WEIGHTED_BASELINE_PASS\n',encoding='utf-8')
    return 'R_SURVEY_WEIGHTED_BASELINE_PASS'

def run_stage(root):
    root=root.resolve();ctx=preflight(root)
    runid=datetime.now(timezone.utc).strftime('Stage10_%Y%m%dT%H%M%S_%fZ')
    dest=root/DATA/runid;dest.mkdir(parents=True,exist_ok=False)
    outputs=[]
    for country,period, *_ in ctx['mod'].PERIODS:
        result=build_period(root,dest,ctx,country,period)
        if result is not None:outputs.append(result)
    need(len(outputs)==7 and tuple(sum(r[x] for r in outputs) for x in ['clinical_n','lab_n','I10_common_n'])==(37910,34260,30897),
         'Stage10 7-period count closure failed')
    # Separate development pools. No label is ever merged into evaluation files.
    for country,periods in [('NHANES',['2011_2012','2013_2014']),('KNHANES',['2022','2023'])]:
        frames=[pd.read_parquet(dest/'Development'/f'Modeling_I10_{country}_{period}.parquet') for period in periods]
        pooled=pd.concat(frames,ignore_index=True)
        need(not pooled.duplicated(['country','period','participant_id']).any(),'Pooled model IDs duplicate')
        p=dest/'Development'/f'{country}_DEVELOPMENT_I10_COMMON.parquet'
        pooled.to_parquet(p,index=False)
    cr=ctx['stage09']/'Eight_Period_Survey_Contract.csv';pool=ctx['stage09']/'Pooled_Development_Design_Contract.csv'
    contracts=crows(cr);pooled_contract=crows(pool)
    need(len(contracts)==8 and len(pooled_contract)==2,'Stage09 contracts changed')
    need(all(float(r['per_cycle_multiplier'])==0.5 for r in pooled_contract),'Pooled development weights not registered')

    # Stage10 role/access register: precommitted development, update, and target partitions.
    role_rows=[]
    for country,period,*_ in ctx['mod'].PERIODS:
        is_dev=(country,period) in DEV
        is_holdout=(country,period)==('KNHANES','2024')
        if country=='KNHANES':
            role='KR_DEVELOPMENT_AND_US_TO_KR_UPDATE' if is_dev else 'KR2024_INDEPENDENT_TEMPORAL_TARGET'
        else:
            role=('US_DEVELOPMENT' if is_dev else
                  'US2015_TEMPORAL_AND_KR_TO_US_UPDATE' if period=='2015_2016' else
                  'US_TEMPORAL_EVALUATION')
        role_rows.append({
            'country':country,'period':period,'role':role,
            'stage10_development_label_access':int(is_dev),
            'stage10_evaluation_or_holdout_label_access':0,
            'stage10_is_holdout_design_only':int(is_holdout),
            'use_for_country_champion_selection':int(is_dev),
            'can_train_i9_now':0,
            'i9_training_stage':'Stage17' if country=='KNHANES' else 'Stage24',
            'local_update_stage':'Stage33' if (country,period) in {('KNHANES','2022'),('KNHANES','2023'),('NHANES','2015_2016')} else 'NONE',
            'target_evaluation_stage':'Stage25' if is_holdout else
                                      'Stage26' if period=='2015_2016' else
                                      'Stage27' if period=='2017_March2020' else
                                      'Stage28' if period=='2021_2023' else 'NONE',
            'restriction':'NO_HOLDOUT_OUTCOME_ACCESS_BEFORE_SIX_STRATEGIES_FROZEN' if is_holdout
                           else 'DEVELOPMENT_ONLY' if is_dev else 'FEATURES_ONLY_UNTIL_AUTHORIZED_EVALUATION',
        })
    need(len(role_rows)==8,'Stage10 requires eight role definitions')
    crecord(dest/'Eight_Period_Roles_and_Access.csv',role_rows)
    # Stage09 signed A/B/C target-population weights remain the authority.
    denominators=crows(ctx['stage09']/'Target_Population_Weight_Denominators.csv')
    need(len(denominators)==24,'Stage09 must register 8 periods x 3 populations')
    need(len({(x['country'],x['period'],x['population']) for x in denominators})==24,
         'Stage09 population keys duplicate')
    for row in denominators:
        if (row['country'],row['period'])==('KNHANES','2024'):
            need(not row.get('unweighted_n') and not row.get('weighted_total_UNCALIBRATED'),
                 '2024 denominator disclosure prohibited')
    crecord(dest/'Denominator_Manifest.csv',denominators)
    jout(dest/'I9_Training_Authorization.json',{
        'role':'SENSITIVITY_ONLY_NOT_A_FOURTH_PRIMARY_STRATEGY',
        'candidate_model_pool':'OUTSIDE_180_CORE_TASKS',
        'KR':{'select_i10_champion':'Stage16','train_freeze_i9':'Stage17'},
        'US':{'select_i10_champion':'Stage23','train_freeze_i9':'Stage24'},
        'i9_algorithm_source':'COUNTRY_SPECIFIC_FROZEN_I10_OOF_CHAMPION',
        'allow_stage10_i9_training':False,'allow_holdout_label_training':False,
        'must_precede':'Stage25_KR2024_PRIMARY_EVALUATION',
        'do_not_reselect_30_algorithms_for_i9':True,
    })
    # Stable, reproducible sample-key hashes for the three information-set strategies.
    # Use one common measured I10 cohort per country/period for paired developer ranking.
    key_rows=[]
    for country,period in sorted(DEV):
        p=dest/'Development'/f'Modeling_I10_{country}_{period}.parquet'
        ids=pd.read_parquet(p,columns=['participant_id'])['participant_id'].astype('string')
        need(ids.notna().all() and ids.is_unique,'Stage10 development model keys invalid')
        values=sorted(ids.tolist())
        hashval=hashlib.sha256(('\n'.join(values)+'\n').encode('utf-8')).hexdigest()
        key_rows.append({'country':country,'period':period,'information_sets':'I5|I7|I10',
                         'common_I10_n':len(values),'sample_key_sha256':hashval,
                         'source_file':rel(root,p)})
    crecord(dest/'Development_Common_Keys_Manifest.csv',key_rows)
    # Evidence and dictionary are not recomputed from holdout records.
    dictionary=[{'variable':f,'origin':'Stage07 harmonized NONLAB','role':'PRELAB_FEATURE','information_set':('I5' if f.startswith('I5_') else 'I7' if f.startswith('I7_') else 'I10')} for f in FEATURES]
    dictionary += [{'variable':x,'origin':'Stage09 signed design','role':'DESIGN_ONLY','information_set':'ALL'} for x in ['base_weight','evaluation_weight','survey_stratum_key','survey_psu_key','in_clinical','in_lab','in_common']]
    dictionary += [{'variable':'Y_HbA1c_ge_5p7_candidate','origin':'Stage02 signed outcome','role':'DEVELOPMENT_LABEL_ONLY','information_set':'NONE'},
                   {'variable':'I9_sensitivity_scoreable','origin':'Stage07 signed missingness','role':'SENSITIVITY_ONLY_NOT_ROUTINE_FALLBACK','information_set':'I9'}]
    crecord(dest/'Frozen_Variable_Dictionary.csv',dictionary)
    # Stage03 cohort flow/spec are inherited as hash-tracked inputs, not overwritten.
    crecord(dest/'Seven_Period_Freeze_Cascade.csv',[{k:v for k,v in r.items() if k not in ('baseline_input_file',)} for r in outputs])
    # Pre-registered, country-specific equal-year pooled development baseline.
    # Separate country design objects: do not mix US and KR survey designs.
    baseline_records=list(outputs)
    for country, periods, pooled_period in [('NHANES',['2011_2012','2013_2014'],'2011_2014_DEV_POOL'),
                                            ('KNHANES',['2022','2023'],'2022_2023_DEV_POOL')]:
        pieces=[]
        for period in periods:
            path=dest/'Baseline_Full_Frame_Inputs'/f'Baseline_{country}_{period}.csv.gz'
            part=pd.read_csv(path,compression='gzip',dtype={'survey_stratum_key':'string','survey_psu_key':'string'})
            part['base_weight']=pd.to_numeric(part['base_weight'])*0.5
            pieces.append(part)
        pooled=pd.concat(pieces,ignore_index=True)
        pooled['period']=pooled_period
        target=dest/'Baseline_Full_Frame_Inputs'/f'Baseline_{country}_{pooled_period}.csv.gz'
        pooled.to_csv(target,index=False,compression={'method':'gzip','compresslevel':6,'mtime':0})
        source_rows=[r for r in outputs if r['country']==country and r['period'] in periods]
        baseline_records.append({'country':country,'period':pooled_period,'role':'DEVELOPMENT_POOLED',
                                 'clinical_n':sum(r['clinical_n'] for r in source_rows),
                                 'lab_n':sum(r['lab_n'] for r in source_rows),
                                 'I10_common_n':sum(r['I10_common_n'] for r in source_rows),
                                 'baseline_input_file':rel(root,target),
                                 'source_stage07_sha256':'PERIOD_SOURCES_HASHED',
                                 'source_stage09_design_sha256':'PERIOD_SOURCES_HASHED',
                                 'snapshot_sha256':'POOLED_BASELINE_ONLY'})
    crstatus=r_baselines(dest,baseline_records,root)
    gate={'run_id':runid,'stage':'Stage10','stage09_signed_run':SIGNED09,'stage08_signed_run':ctx['m09']['stage08_signed_run'],
          'counts_7periods':{'clinical':37910,'lab':34260,'I10_common':30897},
          'baseline_R_status':crstatus,'stage08_caveats_preserved':True,'I9_role':'SENSITIVITY_ONLY',
          'development_labels_only':True,'evaluation_labels_accessed':False,
          'kr2024_outcome_accessed':False,'kr2024_aggregate_published':False,
          'scientific_status':('TECHNICAL_AND_R_PASS_PENDING_EXPLICIT_FREEZE' if crstatus=='R_SURVEY_WEIGHTED_BASELINE_PASS' else 'BLOCKED_PENDING_REAL_R_SURVEY_BASELINE')}
    jout(dest/'Stage10_Scientific_Gate.json',gate)
    dependencies={rel(root,p):digest(p) for p in [ctx['a09path'],ctx['stage03ap'],ctx['stage03spec'],ctx['stage02ap'],ctx['raw_inventory'],cr,pool,ctx['stage09']/'Target_Population_Weight_Denominators.csv']}
    for r in outputs:
        dependencies[rel(root,ctx['s07']/f"Stage07_{r['country']}_{r['period']}.parquet")]=r['source_stage07_sha256']
    dependencies[rel(root,ctx['s07']/'HOLDOUT_2024_RESTRICTED/Stage07_KNHANES_2024.parquet')]=digest(ctx['s07']/'HOLDOUT_2024_RESTRICTED/Stage07_KNHANES_2024.parquet')
    dependencies[rel(root,ctx['stage09']/'HOLDOUT_2024_RESTRICTED/Design_KNHANES_2024.csv.gz')]=digest(ctx['stage09']/'HOLDOUT_2024_RESTRICTED/Design_KNHANES_2024.csv.gz')
    for r in outputs:
        p=ctx['label_sources'].get((r['country'],r['period']))
        if p is not None and (r['country'],r['period']) in DEV:dependencies[rel(root,p)]=digest(p)
    manifest={'protocol_date':'2026-11-16','stage':'Stage10','run_id':runid,'created_utc':datetime.now(timezone.utc).isoformat(),
       'stage09_signed_run':SIGNED09,'stage09_approval_sha256':digest(ctx['a09path']),
       'stage09_manifest_sha256':digest(ctx['stage09']/'Stage09_Manifest.json'),
       'stage10_code_sha256':digest(Path(__file__).resolve()),'inputs':dependencies,
       'outputs':{rel(root,p):digest(p) for p in dest.rglob('*') if p.is_file() and p.name!='Stage10_Manifest.json'},
       'python':sys.version,'pandas':pd.__version__,'platform':platform.platform(),
       'holdout_outcome_read':False,'development_only_labels':True}
    jout(dest/'Stage10_Manifest.json',manifest)
    need((dest/'HOLDOUT_2024_RESTRICTED/KNHANES_2024_NONLAB_AND_DESIGN_ONLY.parquet').is_file(), 'Missing controlled holdout snapshot')
    print('STAGE10_RUN_COMPLETE | seven-period count closure: 37910 / 34260 / 30897')
    print('R baseline:',crstatus)
    print('Scientific status:',gate['scientific_status'])
    print('Run directory:',dest)
    return 0

def verify_stage10(root,runid=None):
    ctx=preflight(root)
    folders=[root/DATA/runid] if runid else [p.parent for p in sorted((root/DATA).glob('Stage10_*/Stage10_Manifest.json'))]
    chosen=folders[0] if runid else (folders[-1] if folders else None)
    need(chosen is not None and chosen.is_dir() and chosen.parent.resolve()==(root/DATA).resolve(), 'Stage10 run not found')
    man=jread(chosen/'Stage10_Manifest.json');gate=jread(chosen/'Stage10_Scientific_Gate.json')
    need(man.get('run_id')==chosen.name==gate.get('run_id') and man.get('stage09_signed_run')==SIGNED09,'Run chain mismatch')
    need(man.get('stage09_approval_sha256')==digest(ctx['a09path']) and
         man.get('stage09_manifest_sha256')==digest(ctx['stage09']/'Stage09_Manifest.json'),'Stage09 upstream hash changed')
    need(man.get('stage10_code_sha256')==digest(Path(__file__).resolve()),'Stage10 code modified after run')
    need(man.get('holdout_outcome_read') is False and man.get('development_only_labels') is True and
         gate.get('kr2024_outcome_accessed') is False and gate.get('evaluation_labels_accessed') is False,'Outcome isolation not met')
    for field in ('inputs','outputs'):
        for file,h in man.get(field,{}).items():
            path=(root/file).resolve()
            need(path.is_relative_to(root.resolve()) and path.is_file() and digest(path)==h,field+' digest mismatch: '+file)
    access=crows(chosen/'Eight_Period_Roles_and_Access.csv')
    need(len(access)==8 and sum(int(r['stage10_development_label_access']) for r in access)==4, 'Stage10 role isolation failed')
    keys=crows(chosen/'Development_Common_Keys_Manifest.csv')
    need(len(keys)==4 and all(r['information_sets']=='I5|I7|I10' for r in keys),'Stage10 paired feature sets are not the same')
    need(len(crows(chosen/'Denominator_Manifest.csv'))==24,'Stage10 A/B/C denominators incomplete')
    auth=jread(chosen/'I9_Training_Authorization.json')
    need(auth.get('allow_stage10_i9_training') is False and auth.get('allow_holdout_label_training') is False,'Stage10 I9 authorization drift')
    records=crows(chosen/'Seven_Period_Freeze_Cascade.csv')
    need(len(records)==7 and tuple(sum(int(row[k]) for row in records) for k in ['clinical_n','lab_n','I10_common_n'])==(37910,34260,30897), 'Frozen cohort cascade changed')
    if gate.get('baseline_R_status')=='R_SURVEY_WEIGHTED_BASELINE_PASS':
        baselines=crows(chosen/'Cardiometabolic_Baseline_Weighted.csv')
        need(len(baselines)==81,'Design-weighted baseline row count mismatch')
    return chosen,man,gate

def audit_stage(root,runid):
    p,m,g=verify_stage10(root,runid)
    print('STAGE10_INDEPENDENT_AUDIT_PASS:',p.name)
    print('R baseline:',g['baseline_R_status'])
    print('Scientific status:',g['scientific_status'])
    return 0

def freeze_stage(root,runid,approver,accepted):
    need(accepted and len(approver.strip())>=2,'Actual approver + explicit caveat acceptance required')
    p,m,g=verify_stage10(root,runid)
    need(g['scientific_status']=='TECHNICAL_AND_R_PASS_PENDING_EXPLICIT_FREEZE','Stage10 not eligible for freeze; check actual R survey')
    q=root/QC/'Approvals'/p.name
    q.mkdir(parents=True,exist_ok=True)
    dest=q/'Stage10_Scientific_Freeze_APPROVED.json'
    need(not dest.exists(),'Already signed: cannot overwrite Stage10 approval')
    jout(dest,{'stage':'Stage10','run_id':p.name,'status':'STAGE10_SCIENTIFIC_ANALYSIS_DATA_FREEZE_WITH_LIMITS_PASS',
         'approved_utc':datetime.now(timezone.utc).isoformat(),'approver_declared':approver.strip(),
         'not_digitally_authenticated':True,'stage10_manifest_sha256':digest(p/'Stage10_Manifest.json'),
         'stage10_gate_sha256':digest(p/'Stage10_Scientific_Gate.json'),
         'stage10_code_sha256':digest(Path(__file__).resolve()),
         'stage09_approval_sha256':m['stage09_approval_sha256'],
         'limits_accepted':['Stage08 B/C equivalence is conditional, not unconditional invariance',
           'I9 sensitivity-only; I10/I7/I5 fallback stays predeclared',
           'Weight and domain-dependent estimates; lonely PSU adjustment must be disclosed',
           'Stage10 releases labels for development only; evaluation/2024 labels remain restricted',
           'No causal or future CVD event benefit is inferred from cross-sectional baselines'],
         'output_sha256':m['outputs']})
    print('STAGE10_SCIENTIFIC_ANALYSIS_DATA_FREEZE_WITH_LIMITS_PASS')
    print('Signed run:',p.name)
    print('Approval record:',dest)
    return 0

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=['run','audit','freeze'])
    ap.add_argument('--project-root',default='.')
    ap.add_argument('--run-id')
    ap.add_argument('--approver',default='')
    ap.add_argument('--accept-with-limits',action='store_true')
    args=ap.parse_args()
    root=Path(args.project_root).expanduser().resolve()
    need((root/'13_Code_and_Environment').is_dir() and (root/'14_Quality_Control_and_Audit').is_dir(),'Run from project root')
    if args.action=='run':return run_stage(root)
    if args.action=='audit':return audit_stage(root,args.run_id)
    return freeze_stage(root,args.run_id,args.approver,args.accept_with_limits)

if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print('STAGE10_FAILED | '+str(exc),file=sys.stderr,flush=True)
        sys.exit(2)
