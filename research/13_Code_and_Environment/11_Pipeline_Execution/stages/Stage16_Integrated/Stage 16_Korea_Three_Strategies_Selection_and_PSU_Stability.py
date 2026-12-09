#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""STAGE16 official implementation, Korea 2022-2023 only (no holdout access).

Scientific restrictions:
* The researcher must explicitly approve the dated Stage16 method contract.
* Independent full-precision, survey-weighted OOF re-scoring, 90 method tasks.
* Predefined absolute 1e-12 numerical tie; do NOT invent an undefined
  Stage12 calibration-in-the-large formula: hard stop if a numerical tie arises.
* 1000 year-by-stratum PSU resamples of FIXED OOF, conditional rank sensitivity
  ONLY, never describe as repeated model redevelopment or design-valid CI.
* Append-only, SHA-256 registered results. Never mutate upstream stages.
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, io, json, os, re, sys, zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd

NAME = 'Stage 16_Korea_Three_Strategies_Selection_and_PSU_Stability.py'
BASE = Path('05_Modeling_and_Validation/01_Korea_Experiments')
CODE_BASE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
QC = Path('14_Quality_Control_and_Audit/Stage16')
METHOD_CONTRACT = QC / 'Contracts/Stage16_Method_Execution_Contract_DRAFT.json'
CONTRACT_SHA = 'd4d568af172b5776a4c79f1d0330f7227be50067a522eea2e7a637bf9fb57fee'
SELECT_SHA = 'e320f22a1d7ad95b31c94d10e616afa16d1439fcc21ee6634e04f069f2746952'
M29_SHA = '145d0b3b6970a0267250c70f5d4a5aa712f268406567463384cf3f9d78050db2'
CV_SHA = '7daeffe30d93911ca1a124a9342b48de85f2a89ef1b2aef4e8d91ab14604e15e'
S12 = 'Stage12_20261116T103638_549956Z'
S11 = 'Stage11_20261116T085707_571330Z'
S10 = 'Stage10_20261116T083038_296643Z'
Y = 'Y_HbA1c_ge_5p7_candidate'
K = ['period', 'participant_id']
TIE = 1e-12
N = 8243
STAGES = {
 13: dict(info='I5', run='Stage13_20261116T124559_774436Z', code='Stage 13_Korea_I5_30_Algorithm_Development.py',code_sha='cab9cd8a46f1a081e8b795fdea670b1b30abd1636afdc2987802a2b3f15489a2',manifest_sha='3f6f8b2b4c3395a54d73fb2bcf8ce1dcd67e898f1b231f36f5af9def3cad4f96',status='STAGE13_I5_30_METHOD_TASKS_AUDITED_WITH_LIMITATIONS_PASS'),
 14: dict(info='I7', run='Stage14_20261116T160727_292441Z', code='Stage 14_Korea_I7_30_Algorithm_Development.py',code_sha='65924ff1fb8a8b865ecf44dee875eeaf4195afa1b5f95563531fa596a3c7ef3c',manifest_sha='b7dd280c30d0cfe83035b379e289e0d047c2df3d9e82a7a80621ad6c9a7aed43',status='STAGE14_I7_30_METHOD_TASKS_AUDITED_WITH_LIMITATIONS_PASS'),
 15: dict(info='I10',run='Stage15_20261117T044605_373246Z',code='Stage 15_Korea_I10_30_Algorithm_Development.py',code_sha='66060191f5a686a92b14da88d9d75b56b8bd1e67c3edd49c4905f243c5c23bdc',manifest_sha='04165456652e880c8ba993c79a422bdff142a269187c7aa1e68cfa953aa36057',status='STAGE15_I10_30_METHOD_TASKS_AUDITED_WITH_LIMITATIONS_PASS')
}
METHODS = [f'M{i:02d}' for i in range(1,31)]
EXPLICIT_UNWEIGHTED = {'M19','M20','M21','M22','M23','M24','M28'}
APPROVE_PHRASE = 'I_APPROVE_STAGE16_FIXED_OOF_CONDITIONAL_PSU_RESAMPLING_NOT_REDEVELOPMENT'


def require(cond, msg):
    if not cond: raise RuntimeError('STAGE16_HARD_STOP: '+msg)


def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for part in iter(lambda:f.read(1024*1024), b''):h.update(part)
    return h.hexdigest()


def safe(root, relative):
    require(isinstance(relative,str) and not relative.startswith('/'), 'unsafe manifest path')
    f=(root/relative).resolve()
    require(f.is_relative_to(root), 'registered path escapes project root')
    return f


def jread(p):return json.loads(Path(p).read_text(encoding='utf-8'))


def jwrite_x(p,obj):
    with Path(p).open('x',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False,indent=2,sort_keys=True);f.write('\n')


def csvwrite_x(p,rows,fields):
    with Path(p).open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)


def now():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')


def contract(root):
    p=root/METHOD_CONTRACT
    require(p.is_file() and sha(p)==CONTRACT_SHA, 'dated method contract missing/altered')
    d=jread(p)
    require(d.get('status')=='DRAFT_REQUIRES_EXPLICIT_SCIENTIFIC_APPROVAL' and d['researcher_approval']['decision']=='PENDING', 'expected original draft; never edit/overwrite it')
    require(d['primary_selection']['tie_tolerance_absolute']==TIE and d['conditional_stability_proposal']['replicates']==1000 and d['conditional_stability_proposal']['deterministic_random_seed']==20261117, 'method parameters changed')
    require(d['roles']['held_out_KR2024']=='FORBIDDEN_TO_READ', 'holdout prohibition changed')
    return d


def upstream(root,deep=True):
    """Verify upstream official frozen hashes, approvals, survey contract; read no held-out data."""
    doc=contract(root)
    st12=root/BASE/S12/'KR_Selection_and_Calibration_Protocol.json'
    require(st12.is_file() and sha(st12)==SELECT_SHA, 'Stage12 selection rule SHA mismatch')
    select=jread(st12)
    require(select['scoring_precision']=='FULL_FLOAT64_NO_PRE_ROUNDING' and select['tie_absolute_brier_tolerance']==TIE and 'SMALLER_ABSOLUTE_CALIBRATION_IN_THE_LARGE' in select['tie_rule'], 'Stage12 selection rule changed')
    cv=root/BASE/S11/'CV_Design_Contract.json'
    require(cv.is_file() and sha(cv)==CV_SHA,'Stage11 signed PSU CV contract changed')
    require(jread(cv).get('group_key')=='period::survey_stratum_key::survey_psu_key','Stage11 PSU group contract changed')
    stage12_manifest=jread(root/BASE/S12/'Stage12_Manifest.json')
    stage10=root/'04_Analysis_Ready_Data'/S10/'Development/KNHANES_DEVELOPMENT_I10_COMMON.parquet'
    stage10_manifest=jread(root/'04_Analysis_Ready_Data'/S10/'Stage10_Manifest.json')
    require(stage10.is_file() and sha(stage10)==stage12_manifest['input_sha256'][stage10.relative_to(root).as_posix()],'Stage10 development cohort not the frozen Stage12 input')
    require(stage10_manifest.get('outputs',{}).get(stage10.relative_to(root).as_posix())==sha(stage10),'Stage10 signed development snapshot mismatch')
    require(stage10_manifest.get('holdout_outcome_read') is False,'Stage10 holdout contract invalid')
    stage10_approval=root/'14_Quality_Control_and_Audit/Stage10/Approvals'/S10/'Stage10_Scientific_Freeze_APPROVED.json'
    require(stage10_approval.is_file(),'Stage10 scientific freeze missing')
    a10=jread(stage10_approval)
    require(a10.get('status')=='STAGE10_SCIENTIFIC_ANALYSIS_DATA_FREEZE_WITH_LIMITS_PASS' and a10.get('stage10_manifest_sha256')==sha(root/'04_Analysis_Ready_Data'/S10/'Stage10_Manifest.json') and a10.get('output_sha256')==stage10_manifest.get('outputs'), 'Stage10 researcher approval/output hash chain invalid')
    stage11_m=root/BASE/S11/'Stage11_Manifest.json'
    stage11_a=root/'14_Quality_Control_and_Audit/Stage11/Approvals'/S11/'Stage11_Scientific_Freeze_APPROVED.json'
    stage11_corr=root/'15_Revision_Records/Stage11_Approver_Name_Correction'/f'{S11}_Approver_Name_Correction.json'
    require(all(p.is_file() for p in (stage11_m,stage11_a,stage11_corr)),'Stage11 freeze/approver correction missing')
    a11=jread(stage11_a)
    require(a11.get('stage11_manifest_sha256')==sha(stage11_m) and a11.get('delta_MC_absolute_Brier')==0.005 and jread(stage11_corr).get('original_approval_sha256')==sha(stage11_a) and jread(stage11_corr).get('corrected_approver_name')=='Yang Longyin','Stage11 signed freeze/correction inconsistent')
    stage12_a=root/'14_Quality_Control_and_Audit/Stage12/Approvals'/S12/'Stage12_Scientific_Freeze_APPROVED.json'
    require(stage12_a.is_file(),'Stage12 freeze approval missing')
    a12=jread(stage12_a)
    require(a12.get('status')=='STAGE12_KR_METHOD_PROTOCOL_FREEZE_WITH_LIMITS_PASS' and a12.get('stage12_manifest_sha256')==sha(root/BASE/S12/'Stage12_Manifest.json') and a12.get('stage12_output_sha256')==stage12_manifest.get('output_sha256'),'Stage12 frozen protocol/approval inconsistent')
    # Verify the EXACT approved Stage09 survey contract rather than selecting latest by timestamp.
    sroot=root/'03_Joint_Data_Harmonization/07_Survey_Design'
    signed=[]
    for p in sorted(sroot.glob('Stage09_*/Eight_Period_Survey_Contract.csv')):
        approval=root/'14_Quality_Control_and_Audit/Stage09/Approvals'/p.parent.name/'Stage09_Scientific_Freeze_APPROVED.json'
        if approval.is_file():signed.append((p,approval))
    require(len(signed)==1,'exactly one signed Stage09 survey design required')
    sc,sa=signed[0]
    require(sha(sc)=='5302d0c73dd86c49d63fc7ed2a7ee2e8ad34a7d500279f8eee8e7b720d413b7c' and sha(sa)=='910d635dcec7719cb3d26fa419476b3f65095bde238930d980ae0276f6afd42b','Stage09 method-review contract/approval SHA mismatch')
    sr=list(csv.DictReader(sc.open(encoding='utf-8-sig',newline='')))
    yr={r['period']:r for r in sr if r['country']=='KNHANES' and r['period'] in ('2022','2023')}
    require(set(yr)=={'2022','2023'} and all(v['hba1c_evaluation_weight']=='wt_itvex' and v['pooling_rule']=='DEVELOPMENT_POOL_1_OVER_2' and v['stratum_field']=='kstrata' and v['psu_field']=='psu' for v in yr.values()),'Stage09 Korean legal survey design changed')
    stages={}
    for st,c in STAGES.items():
        run=root/BASE/c['run']; manifest=run/f'Stage{st}_Manifest.json'; source=root/CODE_BASE/c['code']
        approval=root/f'14_Quality_Control_and_Audit/Stage{st}/Approvals'/c['run']/f'Stage{st}_Scientific_Freeze_APPROVED.json'
        gate=run/f'Stage{st}_Scientific_Gate.json'
        for p in (manifest,source,approval,gate):require(p.is_file(),f'Stage{st} required source/approval missing: {p}')
        require(sha(manifest)==c['manifest_sha'] and sha(source)==c['code_sha'],f'Stage{st} signed source/manifest hash changed')
        a=jread(approval);m=jread(manifest);g=jread(gate)
        require(a.get('run_id')==c['run'] and a.get('status')==c['status'] and a.get('manifest_sha256')==c['manifest_sha'] and a.get('code_sha256')==c['code_sha'] and a.get('real_oof_complete_count')==30 and a.get('eligible_method_count')==30, f'Stage{st} scientific approval inconsistent')
        require(m['stage']==f'Stage{st}' and m['run_id']==c['run'] and m['KR2024_participant_or_outcome_access'] is False and g.get('KR2024_participant_or_outcome_access') is False and g[f'{c["info"]}_champion_selected'] is False, f'Stage{st} frozen/heldout gate failure')
        require(len(m.get('outputs',{}))==996, f'Stage{st} expected 996 registered outputs')
        if deep:
            for grp in ('inputs','outputs'):
                for relative,digest in m[grp].items():
                    p=safe(root,relative)
                    require(p.is_file() and sha(p)==digest,f'Stage{st} {grp} changed: {relative}')
            actual={p.relative_to(root).as_posix() for p in run.rglob('*') if p.is_file() and p!=manifest}
            require(actual==set(m['outputs']),f'Stage{st} sealed contents have extra/missing files')
        stages[st]={'run':run,'manifest':m,'approval_sha256':sha(approval)}
        print(f'STAGE{st}_SOURCE_MANIFEST_APPROVAL_PASS | {c["info"]} | deep_sha={deep}',flush=True)
    addon=root/'14_Quality_Control_and_Audit/Stage15/Supplementary_Evidence/Stage15_M29_Backend_Weight_Source_Addendum_20261117T075053867180Z.json'
    require(addon.is_file() and sha(addon)==M29_SHA and jread(addon)['training_weight_classification']=='MIXED_WEIGHT_SUPPORT', 'Stage15 M29 supplement changed')
    return {'contract':doc,'stages':stages,'source_development':stage10,'stage10_manifest':stage10_manifest,'stage12_manifest':stage12_manifest,'Stage09_survey_sha256':sha(sc),'Stage09_approval_sha256':sha(sa),'M29_sha256':sha(addon)}


def cohort(root,u):
    """Only frozen Stage10 Korea 2022/23 development parquet and Stage11 fold roster."""
    p=u['source_development']
    cols=['period','participant_id','country','survey_stratum_key','survey_psu_key','evaluation_weight','development_weight',Y]
    df=pd.read_parquet(p,columns=cols)
    require(len(df)==N,'signed common development sample must contain 8243 people')
    for c in ['period','participant_id','survey_stratum_key','survey_psu_key']:
        df[c]=df[c].astype('string')
        require(df[c].notna().all() and df[c].str.len().gt(0).all(),'missing design key '+c)
    require(df['period'].value_counts().to_dict()=={'2022':3874,'2023':4369} and set(df.country)=={'KNHANES'}, 'development period/country mismatch')
    require(not df.duplicated(K).any() and df[Y].isin([0,1]).all() and int(df[Y].sum())==2058,'development labels/IDs invalid')
    for c in ['evaluation_weight','development_weight']:
        df[c]=pd.to_numeric(df[c],errors='coerce').astype('float64')
        require(np.isfinite(df[c]).all() and df[c].gt(0).all(),'invalid signed '+c)
    require(np.allclose(df.development_weight,df.evaluation_weight*0.5,rtol=1e-12,atol=1e-10),'signed Stage09/10 Korean two-year weight pooling not reproducible')
    folds=root/BASE/S11/'KR_CV_Splits.csv'
    sha_in=u['stage12_manifest']['input_sha256']
    require(sha(folds)==sha_in[folds.relative_to(root).as_posix()],'Stage11 frozen CV split file changed')
    fv=pd.read_csv(folds,dtype={'period':str,'participant_id':str,'group_key':str,'survey_stratum_key':str,'survey_psu_key':str})
    require(len(fv)==N and not fv.duplicated(K).any() and set(fv.outer_fold)==set(range(5)), 'Stage11 fold roster invalid')
    df['period']=df['period'].astype(str);df['participant_id']=df['participant_id'].astype(str)
    needed=K+['group_key','outer_fold','survey_stratum_key','survey_psu_key']
    df=df.merge(fv[needed],on=K,how='left',validate='one_to_one',suffixes=('','_fold'),indicator=True,sort=False)
    require(df['_merge'].eq('both').all() and df['outer_fold'].notna().all(), 'Stage11 fold linking failed')
    require(df['survey_stratum_key'].astype(str).eq(df['survey_stratum_key_fold'].astype(str)).all() and df['survey_psu_key'].astype(str).eq(df['survey_psu_key_fold'].astype(str)).all(),'signed Stage11 strata/PSU differs from Stage10')
    df=df.drop(columns=['_merge','survey_stratum_key_fold','survey_psu_key_fold'])
    expected=df['period']+'::'+df.survey_stratum_key+'::'+df.survey_psu_key
    require(expected.eq(df['group_key']).all(),'Stage11 group key not reproducible')
    require(df.groupby('group_key').outer_fold.nunique().eq(1).all(), 'PSU leakage across outer folds')
    df=df.sort_values(K,kind='mergesort').reset_index(drop=True)
    return df


def design(df):
    by=df[['period','survey_stratum_key','group_key']].drop_duplicates()
    by['stratum']=by.period.astype(str)+'::'+by.survey_stratum_key.astype(str)
    counts=by.groupby('stratum',sort=True).size()
    require(counts.min()>0 and by.groupby('group_key').stratum.nunique().eq(1).all(),'invalid PSU strata')
    singleton=counts[counts.eq(1)]
    return {'year_strata_count':int(len(counts)), 'PSU_groups':int(len(by)),
            'single_PSU_strata_count':int(len(singleton)),
            'single_PSU_strata_fingerprints':[hashlib.sha256(str(x).encode()).hexdigest() for x in singleton.index],
            'PSUs_by_year':{str(p):int(by.loc[by.period.eq(p),'group_key'].nunique()) for p in ['2022','2023']},
            'PSU_count_min_per_stratum':int(counts.min()),'PSU_count_max_per_stratum':int(counts.max()),
            'interpretation':'Fixed-OOF year-stratum PSU resampling; singleton strata retained, NOT design-valid inference'}


def read_all_oof(root,u,df):
    """Independent 90 OOF joins and original weighted Brier recomputation.
    Returns a dense 8243x90 squared-error matrix for the fixed-OOF bootstrap.
    No OOF subject-level rows written outside this in-memory analysis.
    """
    n=len(df);kdf=df[K+['outer_fold']];yy=df[Y].to_numpy(dtype=np.float64);w=df.development_weight.to_numpy(dtype=np.float64)
    error=np.empty((n,90),dtype=np.float64); audit=[]; names=[]
    s=0
    for st,c in STAGES.items():
        rundir=u['stages'][st]['run']; manifest=u['stages'][st]['manifest'];info=c['info']
        score_file=rundir/f'KR_{info}_Eligible_Development_OOF_Scores_FOR_STAGE16_ONLY.csv'
        expected_score_col=f'{info}_oof_weighted_brier'
        require(manifest['outputs'].get(score_file.relative_to(root).as_posix())==sha(score_file),f'{info} registered score list changed')
        score_table=pd.read_csv(score_file,dtype={'method_id':str})
        require(len(score_table)==30 and set(score_table.method_id)==set(METHODS),'frozen score registry incomplete '+info)
        score_by=dict(zip(score_table.method_id,score_table[expected_score_col]))
        for mid in METHODS:
            status_path=rundir/f'Status_{mid}.json'; oof=rundir/f'OOF_{mid}.csv.gz'
            require(manifest['outputs'].get(status_path.relative_to(root).as_posix())==sha(status_path),'status SHA changed '+info+'/'+mid)
            status=jread(status_path)
            require(status['status']=='SUCCEEDED' and status['selection_eligible'] is True and status['method_id']==mid and status['common_n']==N and status['five_outer_folds']==5 and not status['KR2024_accessed'] and not status['algorithm_substitution'], 'eligible task failed '+info+'/'+mid)
            require(sha(oof)==status['oof_sha256']==manifest['outputs'].get(oof.relative_to(root).as_posix()),'OOF bytes digest mismatched '+info+'/'+mid)
            a=pd.read_csv(oof,dtype={'period':str,'participant_id':str,'outer_fold':int,'method_id':str,'information_set':str})
            require(len(a)==n and not a.duplicated(K).any() and set(['period','participant_id','outer_fold','method_id','information_set','p_oof']).issubset(a.columns),'OOF columns/keys invalid '+info+'/'+mid)
            require(a.method_id.eq(mid).all() and a.information_set.eq(info).all(),'OOF method/info identity changed '+info+'/'+mid)
            require(Y not in a.columns and 'development_weight' not in a.columns,'OOF must not supply outcome/weight '+info+'/'+mid)
            merged=kdf.merge(a[K+['outer_fold','p_oof']],on=K,how='left',indicator=True,validate='one_to_one',suffixes=('_signed','_oof'),sort=False)
            require(merged['_merge'].eq('both').all() and merged.outer_fold_signed.eq(merged.outer_fold_oof).all(),'OOF fold/key mismatch '+info+'/'+mid)
            pp=pd.to_numeric(merged.p_oof,errors='coerce').to_numpy(dtype=np.float64)
            require(np.isfinite(pp).all() and ((pp>=0)&(pp<=1)).all(),'OOF probability invalid '+info+'/'+mid)
            err=np.square(yy-pp,dtype=np.float64);error[:,s]=err
            b=float(np.sum(w*err,dtype=np.float64)/np.sum(w,dtype=np.float64))
            registered=float(status[expected_score_col]);scoref=float(score_by[mid])
            require(np.isfinite(b) and abs(b-registered)<=TIE and abs(b-scoref)<=TIE,'independent Brier differs from frozen score '+info+'/'+mid)
            # Audit fold-by-fold weight path. The authoritative meta is immutable.
            modes=[];meta_hashes=[];backend_notes=[]
            for fold in range(5):
                p=rundir/'Method_Work'/mid/f'Outer_{fold}_Meta.json'
                require(manifest['outputs'].get(p.relative_to(root).as_posix())==sha(p),'fit-meta SHA mismatch '+info+'/'+mid+'/'+str(fold))
                md=jread(p);policy=md.get('train_weight_policy')
                require(policy in {'WEIGHTED_FIT','WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED','UNWEIGHTED_EXPLICIT'}, 'invalid training weight mode '+info+'/'+mid+'/'+str(fold))
                require(bool(md.get('training_weight_applied'))==(policy!='UNWEIGHTED_EXPLICIT'), 'training weight policy conflicts with API flag '+info+'/'+mid+'/'+str(fold))
                modes.append(policy);meta_hashes.append(sha(p))
                backend_notes.append({'fold':fold,'fit_weight_policy':policy,'internal_split':md.get('internal_split'),'backend_group_audit':md.get('internal_validation_evidence',{}).get('overlap_psu_count') if isinstance(md.get('internal_validation_evidence'),dict) else None})
            require(sorted(set(modes))==sorted(status.get('training_weight_modes',[])),'five-fold weight modes conflict with status '+info+'/'+mid)
            category=('EXPLICIT_UNWEIGHTED' if mid in EXPLICIT_UNWEIGHTED else 'MIXED_WEIGHT_SUPPORT' if mid=='M29' and st==15 else 'API_FORWARDED_BACKEND_UNVERIFIED' if 'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED' in modes else 'WEIGHTED_FIT_API')
            audit.append({'information_set':info,'method_id':mid,'official_method_name':status['official_method_name'],'selection_eligible':True,'n':N,'outer_folds':5,
                          'brier_recalculated':repr(b),'brier_frozen_status':repr(registered),'brier_frozen_score_list':repr(scoref),'absolute_brier_delta':repr(abs(b-registered)),
                          'OOF_sha256':sha(oof),'fold_meta_sha256_joined':hashlib.sha256('|'.join(meta_hashes).encode()).hexdigest(),
                          'fold_fit_weight_modes':'|'.join(modes),'fit_weight_category':category,
                          'backend_internal_consumption_confirmed':'MIXED_BY_FOLD_SOURCE_ONLY_NOT_HISTORICAL_TRACE' if mid=='M29' and st==15 else 'NOT_VERIFIED_BY_THIS_STAGE',
                          'weight_note':('Stage15 addendum: folds 0/4 best CatBoost source supports weights; 1/2/3 best NeuralNetTorch ignores training weights; no historical per-fit trace.' if mid=='M29' and st==15 else ''),
                          'outer_PSU_overlap':0,'KR2024_accessed':False})
            names.append((info,mid));s+=1
        print('INDEPENDENT_OOF_RECALCULATION_PASS',info,'30/30',flush=True)
    require(s==90 and len(names)==90 and np.isfinite(error).all(),'90 OOF matrix incomplete')
    return error,audit,names


def grouped_error(df,error):
    grp=df['group_key'].astype(str).to_numpy();groups=sorted(set(grp));groupindex={g:i for i,g in enumerate(groups)}
    gidx=np.array([groupindex[g] for g in grp],dtype=np.int32)
    wg=np.bincount(gidx,weights=df.development_weight.to_numpy(np.float64),minlength=len(groups))
    sums=np.zeros((len(groups),error.shape[1]),dtype=np.float64)
    np.add.at(sums,gidx,error*df.development_weight.to_numpy(np.float64)[:,None])
    by=df[['group_key','period','survey_stratum_key']].drop_duplicates().copy()
    by['stratum']=by.period.astype(str)+'::'+by.survey_stratum_key.astype(str)
    strata={}
    for k,sub in by.groupby('stratum',sort=True):strata[k]=np.array(sorted(groupindex[g] for g in sub.group_key),dtype=np.int32)
    require(sum(len(v) for v in strata.values())==len(groups),'PSU group partition does not cover all groups')
    return wg,sums,strata,groups


def score_from_groups(wg,sums,mult):
    weight=float(np.dot(mult,wg))
    require(np.isfinite(weight) and weight>0,'invalid PSU resample denominator')
    b=np.asarray(mult @ sums,dtype=np.float64)/weight
    require(np.isfinite(b).all(),'invalid PSU resample Brier')
    return b


def ranks(scores,names):
    """No unverified CITL surrogate. All pairwise near-equality triggers halt.
    Handles original and resampled Brier arrays, enforcing Stage12 1e-12.
    """
    require(len(scores)==len(names) and np.isfinite(scores).all(), 'invalid ranking data')
    order=np.argsort(scores,kind='stable')
    gaps=np.diff(np.asarray(scores)[order])
    if len(gaps) and np.any(gaps<=TIE):
        i=int(np.flatnonzero(gaps<=TIE)[0]);a=names[int(order[i])];b=names[int(order[i+1])]
        raise RuntimeError('STAGE12_TIE_CALIBRATION_FORMULA_NOT_SIGNED: numerical tie between '+str(a)+' and '+str(b)+'; stop before choosing champions; original Stage12 does not give an executable calibration-in-the-large definition. Obtain a dated scientific amendment, never invent it.')
    return order


def method_report_for_original(error,df,audit,names):
    w=df.development_weight.to_numpy(np.float64)
    values=np.sum(error*w[:,None],axis=0,dtype=np.float64)/np.sum(w,dtype=np.float64)
    winners=[];ordinals={};score_map={};ranks0={}
    for k,info in enumerate(['I5','I7','I10']):
        subset=names[k*30:(k+1)*30]
        scores=values[k*30:(k+1)*30]
        require(all(t[0]==info for t in subset),'information layer mapping changed')
        order=ranks(scores,subset)
        rank_index={int(i):j+1 for j,i in enumerate(order)}
        ordinals[info]=[int(i) for i in order];ranks0[info]=rank_index
        for j,mid in enumerate(METHODS):score_map[(info,mid)]=float(scores[j])
        win,runner=int(order[0]),int(order[1]);first=audit[k*30+win];second=audit[k*30+runner]
        delta=float(scores[runner]-scores[win])
        require(delta>TIE,'original winner/runner-up tie must fail')
        winners.append({'strategy':f'S{[5,7,10][k]}_KR','information_set':info,
           'winner_method_id':subset[win][1],'winner_method_name':first['official_method_name'],
           'winner_brier_full_precision':repr(float(scores[win])),
           'runner_up_method_id':subset[runner][1],'runner_up_method_name':second['official_method_name'],
           'runner_up_brier_full_precision':repr(float(scores[runner])),
           'runner_minus_winner_brier_gap':repr(delta),
           'winner_training_weight_modes':first['fold_fit_weight_modes'],
           'runner_up_training_weight_modes':second['fold_fit_weight_modes'],
           'winner_weight_category':first['fit_weight_category'],
           'runner_up_weight_category':second['fit_weight_category'],
           'selection_rule':'FULL_FLOAT64_WT_BRIER_STAGE12_1E-12_TIE_PROTOCOL',
           'calibration_tie_used':False,'selection_eligible_n':30})
    for item in audit:
        item['original_rank']=ranks0[item['information_set']][int(item['method_id'][1:])-1]
    return winners,ordinals,score_map,values


def bootstrap(df,error,names,ordinals,replicates=1000,seed=20261117):
    wg,sums,strata,groups=grouped_error(df,error)
    G=len(groups)
    require(G>2 and G<50000 and replicates==1000 and seed==20261117, 'unexpected PSU resampling settings')
    rng=np.random.default_rng(seed)
    mults=np.empty((replicates,G),dtype=np.int16)
    records=[];failed=[]
    rank_lists={(info,mid):[] for info in ['I5','I7','I10'] for mid in METHODS}
    selected=Counter();top2=Counter();win0={info:METHODS[ordinals[info][0]] for info in ['I5','I7','I10']}
    for r in range(replicates):
        m=np.zeros(G,dtype=np.int16)
        for ids in strata.values():
            choices=ids[rng.integers(0,len(ids),size=len(ids))]
            counts=np.bincount(choices,minlength=G)
            require(counts.max()<=32767,'multiplicity int16 overflow')
            m+=counts.astype(np.int16)
        mults[r]=m
        try:
            b=score_from_groups(wg,sums,m)
            candidate=[]
            for k,info in enumerate(['I5','I7','I10']):
                x=b[k*30:(k+1)*30];order=ranks(x,names[k*30:(k+1)*30])
                best,second=int(order[0]),int(order[1]);gap=float(x[second]-x[best])
                candidate.append((info,order,best,second,gap,float(x[best]),float(x[second])))
            for info,order,best,second,gap,b1,b2 in candidate:
                selected[(info,METHODS[best])]+=1;top2[(info,METHODS[best])]+=1;top2[(info,METHODS[second])]+=1
                rr=np.empty(30,dtype=int);rr[order]=np.arange(1,31)
                for i,mid in enumerate(METHODS):rank_lists[(info,mid)].append(int(rr[i]))
                records.append({'replicate':r,'information_set':info,'valid':True,'winner_method_id':METHODS[best],
                    'runner_up_method_id':METHODS[second],'winner_brier':repr(b1),'runner_up_brier':repr(b2),
                    'runner_minus_winner_gap':repr(gap),'original_winner_is_top1':bool(METHODS[best]==win0[info]),
                    'original_winner_is_top2':bool(win0[info] in (METHODS[best],METHODS[second])),'failure_reason':''})
        except RuntimeError as e:
            if 'STAGE12_TIE_CALIBRATION_FORMULA_NOT_SIGNED' in str(e):
                raise RuntimeError('STAGE16_BOOTSTRAP_TIE_UNRESOLVED: a replicate requires the Stage12 signed calibration tie-break; do not classify it as a failed replicate') from e
            failed.append({'replicate':r,'reason':str(e)})
            for info in ['I5','I7','I10']:
                records.append({'replicate':r,'information_set':info,'valid':False,'winner_method_id':'',
                    'runner_up_method_id':'','winner_brier':'','runner_up_brier':'','runner_minus_winner_gap':'',
                    'original_winner_is_top1':False,'original_winner_is_top2':False,'failure_reason':str(e)})
    valid=replicates-len(failed)
    require(valid>0,'no valid PSU resamples')
    results=[]
    for info in ['I5','I7','I10']:
        for mid in METHODS:
            r=rank_lists[(info,mid)];cnt=selected[(info,mid)];top=top2[(info,mid)]
            results.append({'information_set':info,'method_id':mid,'is_original_winner':mid==win0[info],
                'attempted_replicates':replicates,'valid_replicates':valid,
                'winner_count':cnt,'winner_frequency_all_attempted':repr(cnt/replicates),
                'winner_frequency_valid_only':repr(cnt/valid),'top2_count':top,'top2_frequency_valid_only':repr(top/valid),
                'rank_mean_valid_only':repr(float(np.mean(r))) if r else '',
                'rank_median_valid_only':repr(float(np.median(r))) if r else '',
                'rank_min_valid_only':min(r) if r else None,'rank_max_valid_only':max(r) if r else None,
                'rank_q025_conditional':repr(float(np.quantile(r,.025))) if r else '',
                'rank_q975_conditional':repr(float(np.quantile(r,.975))) if r else ''})
    return results,records,mults,groups,failed


def check_preflight_file(p,root):
    require(p.is_file() and p.parent.parent==(root/QC/'PreExecution').resolve(),'preflight directory not in Stage16 PreExecution')
    d=jread(p)
    require(d['status']=='PREEXECUTION_90_OOF_AND_PSU_DIAGNOSTICS_PASS_NO_SELECTION' and d['source_code_sha256']==sha(Path(__file__).resolve()) and d['contract_sha256']==CONTRACT_SHA and d['has_any_selection_results'] is False, 'preflight source/contract/status mismatch')
    return d


def prepare(root,deep):
    u=upstream(root,deep=deep);df=cohort(root,u);diag=design(df)
    err,audit,names=read_all_oof(root,u,df)
    # Intentionally NO ranking and NO output of per-method Brier in the pre-execution record.
    require(len(audit)==90 and err.shape==(8243,90),'preflight 90 independent OOF audit failed')
    d={'status':'PREEXECUTION_90_OOF_AND_PSU_DIAGNOSTICS_PASS_NO_SELECTION',
       'checked_utc':datetime.now(timezone.utc).isoformat(),'source_code_sha256':sha(Path(__file__).resolve()),'contract_sha256':CONTRACT_SHA,
       'complete_manifest_sha_verified':deep,'development_n':N,'event_n':int(df[Y].sum()),
       'eligible_90_of_90':True,'all_90_oof_scores_recomputed_and_matched':True,
       'any_numerical_tie_checked':False,'has_any_selection_results':False,
       'design':diag,'KR2024_accessed':False,
       'stage_manifest_sha256':{str(st):STAGES[st]['manifest_sha'] for st in STAGES},
       'Stage09_survey_sha256':u['Stage09_survey_sha256'],'M29_addendum_sha256':M29_SHA,
       'limitations':['Fixed-OOF PSU resampling is NOT repeated model redevelopment','Conditional PSU percentile summaries are NOT survey-design confidence intervals','Stage12 CITL formula unresolved: stop if tie actually occurs']}
    folder=root/QC/'PreExecution'/f'Stage16_PreExecution_{now()}'
    folder.mkdir(parents=True,exist_ok=False)
    p=folder/'Stage16_PreExecution_Diagnostics.json';jwrite_x(p,d)
    jwrite_x(folder/'Stage16_PreExecution_Integrity.json',{'preflight_sha256':sha(p),'source_sha256':sha(Path(__file__).resolve()),'contract_sha256':CONTRACT_SHA})
    print('STAGE16_PREEXECUTION_90_OOF_AND_PSU_DIAGNOSTICS_PASS')
    print('STAGE16_NO_CHAMPION_SELECTED_NO_BOOTSTRAP_EXECUTED')
    print('PREFLIGHT_JSON:',p)
    return p


def approve(root,preflight,approver,phrase):
    require(phrase==APPROVE_PHRASE,'approval phrase mismatch; researcher must explicitly approve fixed-OOF conditional bootstrap limitation')
    require(approver.strip() and len(approver.strip())>=3,'real declared approver name needed')
    p=preflight.resolve();d=check_preflight_file(p,root)
    proof=p.parent/'Stage16_PreExecution_Integrity.json'
    require(jread(proof).get('preflight_sha256')==sha(p),'preflight hash altered')
    require(d['eligible_90_of_90'] is True and d['all_90_oof_scores_recomputed_and_matched'] is True, 'preflight incomplete')
    payload={'stage':'Stage16','status':'SCIENTIFIC_METHOD_APPROVED_FOR_EXECUTION',
       'approver_declared':approver.strip(),'approval_time_utc':datetime.now(timezone.utc).isoformat(),
       'approval_type':'EXPLICIT_TERMINAL_DECLARATION_NOT_CRYPTOGRAPHIC_SIGNATURE',
       'approved_contract_sha256':CONTRACT_SHA,'preexecution_sha256':sha(p),
       'source_code_sha256':sha(Path(__file__).resolve()),
       'scientific_acknowledgement':'1000 fixed-OOF year-stratum PSU bootstrap replicates: conditional rank sensitivity only; NOT repeated model redevelopment; no design-based CI claims',
       'KR2024_accessed':False,'Stage13_15_modified':False}
    out=root/QC/'Approvals/Method'/f'Stage16_Method_Approval_{now()}.json'
    out.parent.mkdir(parents=True,exist_ok=True);jwrite_x(out,payload)
    print('STAGE16_METHOD_EXPLICIT_APPROVAL_RECORDED')
    print('APPROVAL_JSON:',out)
    print('APPROVAL_SHA256:',sha(out))
    return out


def valid_authorization(root,approval,preflight):
    p=approval.resolve();f=preflight.resolve()
    require(p.is_file() and p.parent==(root/QC/'Approvals/Method').resolve(),'method approval not in authorized folder')
    a=jread(p);d=check_preflight_file(f,root)
    require(a.get('status')=='SCIENTIFIC_METHOD_APPROVED_FOR_EXECUTION' and a.get('approved_contract_sha256')==CONTRACT_SHA and a.get('preexecution_sha256')==sha(f) and a.get('source_code_sha256')==sha(Path(__file__).resolve()),'researcher authorization does not bind this method/source/preflight')
    require(a.get('approver_declared') and a.get('KR2024_accessed') is False,'invalid approval identity/holdout metadata')
    proof=jread(f.parent/'Stage16_PreExecution_Integrity.json')
    require(proof.get('preflight_sha256')==sha(f),'preflight source hash chain broken')
    return a


def run(root,approval,preflight,deep):
    a=valid_authorization(root,approval,preflight)
    approval_digest=sha(approval)
    for earlier in sorted((root/BASE).glob('Stage16_*/Stage16_Run_Manifest.json')):
        old=jread(earlier)
        require(old.get('researcher_method_approval_sha256')!=approval_digest,
                'this method approval already produced a Stage16 run; never rerun to select among results: '+str(earlier))
    u=upstream(root,deep=deep);df=cohort(root,u);dg=design(df)
    before=check_preflight_file(preflight,root)
    require(dg==before['design'],'PSU design has changed since pre-execution audit')
    err,rows,names=read_all_oof(root,u,df)
    # Everything above is read-only. Resolve any Stage12 tie BEFORE creating a sealed result dir.
    winners,orders,scores,values=method_report_for_original(err,df,rows,names)
    print('STAGE16_PRIMARY_THREE_CHAMPIONS_COMPUTED_AFTER_SCIENTIFIC_METHOD_APPROVAL',flush=True)
    st,per,mult,groups,failed=bootstrap(df,err,names,orders,1000,20261117)
    valid=1000-len(failed)
    print('STAGE16_CONDITIONAL_FIXED_OOF_PSU_BOOTSTRAP_COMPLETE',valid,'/',1000,flush=True)
    folder=root/BASE/f'Stage16_{now()}'
    folder.mkdir(parents=True,exist_ok=False)
    csvwrite_x(folder/'Full_OOF_Audit.csv',rows,list(rows[0]))
    csvwrite_x(folder/'Winner_RunnerUp.csv',winners,list(winners[0]))
    csvwrite_x(folder/'Winner_Stability.csv',st,list(st[0]))
    with gzip.open(folder/'Winner_Stability_Details.csv.gz','xt',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(per[0]));writer.writeheader();writer.writerows(per)
    np.savez_compressed(folder/'PSU_Bootstrap_Multiplicities.npz',multiplicities=mult,
       hashed_group_ids=np.array([hashlib.sha256(g.encode()).hexdigest() for g in groups]),
       random_seed=np.array([20261117],dtype=np.int64))
    jwrite_x(folder/'PSU_Design_Diagnostics.json',dg)
    restricted=[]
    for index,info in enumerate(['I5','I7','I10']):
        base=index*30
        subset=[(mid,float(values[base+i])) for i,mid in enumerate(METHODS) if mid not in EXPLICIT_UNWEIGHTED]
        ordered=sorted(subset,key=lambda v:(v[1],v[0]))
        restricted.append({'information_set':info,'scenario':'SECONDARY_EXCLUDE_ALL_EXPLICIT_UNWEIGHTED',
            'retained_method_n':len(subset),'excluded_method_ids':sorted(EXPLICIT_UNWEIGHTED),
            'scenario_best_method_id':ordered[0][0],'scenario_best_full_precision_brier':repr(ordered[0][1]),
            'replaces_primary_champion':False})
    jwrite_x(folder/'Training_Weight_Sensitivity.json',{
        'primary':'ALL_FROZEN_ELIGIBLE_30_METHODS_PER_INFORMATION_SET_NO_RETROSPECTIVE_EXCLUSIONS',
        'training_weight_classification_source':'Frozen 5-fold Method_Work metadata plus Stage15 M29 append-only evidence',
        'category_counts_by_information_set':{info:dict(Counter(r['fit_weight_category'] for r in rows if r['information_set']==info)) for info in ['I5','I7','I10']},
        'secondary_uniform_exclusion_scenario':restricted,
        'strict_all_five_folds_backend_consumption_scenario':'NOT_ESTIMABLE_WITH_CURRENT_BACKEND_PER_FIT_EVIDENCE',
        'never_replaces_primary_champions':True})
    jwrite_x(folder/'Winner_Stability_Failures.json',{'attempted':1000,'valid':valid,'failed':len(failed),'failure_records':failed,
       'scope':'CONDITIONAL_FIXED_OOF_PSU_RESAMPLING_ONLY','inference':'NO_DESIGN_BASED_CI_NO_REDEVELOPMENT'})
    strategy={ 'stage':'Stage16','run_id':folder.name,'sample':'KNHANES_2022_2023_COMMON_8243',
      'development_n':N,'outer_grouped_folds':5,'inner_grouped_folds':3,
      'selection':'INDEPENDENT_FULL_PRECISION_SURVEY_WEIGHTED_OOF_BRIER',
      'tie_rule':'STAGE12_TOLERANCE_1E-12_THEN_CALIBRATION_IN_THE_LARGE_THEN_METHOD_ID',
      'tie_events':0,'strategies':{r['strategy']:{'information_set':r['information_set'],'method_id':r['winner_method_id'],'full_precision_oof_brier':r['winner_brier_full_precision'],'runner_up':r['runner_up_method_id'],'gap':r['runner_minus_winner_brier_gap']} for r in winners},
      'training_weight_caveats':'Weights for model fitting differ from legal weights for evaluation. M29 I10 mixed backend support retained.',
      'stability_scope':'CONDITIONAL_FIXED_OOF_PSU_RESAMPLING_NOT_REPEATED_REDEVELOPMENT',
      'replicates_attempted':1000,'replicates_valid':valid,'KR2024_accessed':False,
      'researcher_method_approval_sha256':sha(approval)}
    jwrite_x(folder/'KR_Three_Strategies_Manifest.json',strategy)
    jwrite_x(folder/'Stage16_Scientific_Gate.json',{'stage':'Stage16','run_id':folder.name,'primary_90_oof_independently_recomputed':True,
      'three_strategies_selected':True,'numerical_tie_used':False,'method_approval_verified':True,
      'conditional_stability_replicates_attempted':1000,'conditional_stability_valid':valid,
      'M29_I10_weight_class':'MIXED_WEIGHT_SUPPORT','KR2024_accessed':False,
      'stage16_freeze_approved':False,'status':'STAGE16_EXECUTED_AWAITING_INDEPENDENT_SCIENTIFIC_AUDIT'})
    outs={p.relative_to(root).as_posix():sha(p) for p in folder.iterdir() if p.is_file()}
    jwrite_x(folder/'Stage16_Run_Manifest.json',{'stage':'Stage16','run_id':folder.name,
      'source_sha256':sha(Path(__file__).resolve()),'contract_draft_sha256':CONTRACT_SHA,
      'researcher_method_approval_sha256':sha(approval),'preflight_sha256':sha(preflight),
      'researcher_method_approval_path':approval.resolve().relative_to(root).as_posix(),
      'preflight_path':preflight.resolve().relative_to(root).as_posix(),
      'parents':{f'Stage{st}_Manifest_sha256':STAGES[st]['manifest_sha'] for st in STAGES},
      'stage10_development_sha256':sha(u['source_development']),
      'Stage09_survey_sha256':u['Stage09_survey_sha256'],
      'outputs':outs,'created_utc':datetime.now(timezone.utc).isoformat(),
      'KR2024_participant_or_outcome_access':False,
      'limitations':['No historical complete per-backend weight traces for M29','Fixed-OOF PSU resampling is not repeated model redevelopment','No design-based confidence intervals']})
    print('STAGE16_RUN_COMPLETE_REQUIRES_INDEPENDENT_AUDIT_AND_FREEZE')
    print('RUN_DIRECTORY:',folder)
    print('STAGE16_KR2024_NOT_ACCESSED')
    return folder


def audit(root,folder,deep):
    require(folder.is_dir() and folder.parent==(root/BASE).resolve() and re.fullmatch(r'Stage16_\d{8}T\d{12}Z',folder.name),'stage16 run folder invalid')
    manfile=folder/'Stage16_Run_Manifest.json';m=jread(manfile)
    require(m.get('stage')=='Stage16' and m.get('run_id')==folder.name and m.get('source_sha256')==sha(Path(__file__).resolve()) and m.get('contract_draft_sha256')==CONTRACT_SHA,'Stage16 source/contract lineage mismatch')
    for label,pkey,hkey in [('approval','researcher_method_approval_path','researcher_method_approval_sha256'),('preflight','preflight_path','preflight_sha256')]:
        original=safe(root,m[pkey])
        require(original.is_file() and sha(original)==m[hkey], 'Stage16 '+label+' binding missing/changed')
    valid_authorization(root,safe(root,m['researcher_method_approval_path']),safe(root,m['preflight_path']))
    for name,h in m['outputs'].items():
        p=safe(root,name)
        require(p.is_file() and sha(p)==h,'Stage16 file hash mismatch '+name)
    require({p.relative_to(root).as_posix() for p in folder.iterdir() if p.is_file() and p!=manfile}==set(m['outputs']),'Stage16 sealed run contains added/removed files')
    u=upstream(root,deep=deep);df=cohort(root,u)
    err,rows,names=read_all_oof(root,u,df)
    winners,orders,scores,values=method_report_for_original(err,df,rows,names)
    got=pd.read_csv(folder/'Winner_RunnerUp.csv',dtype=str).fillna('')
    expected=pd.DataFrame(winners,dtype=str).fillna('')
    require(got.astype(str).equals(expected.astype(str)), 'independent recomputed winner/runner-up differs')
    a=pd.read_csv(folder/'Full_OOF_Audit.csv',dtype=str).fillna('')
    exp=pd.DataFrame(rows,dtype=str).fillna('')
    require(a.astype(str).equals(exp.astype(str)),'independent 90 OOF audit content mismatch')
    # Recompute bootstrap from exact fixed seed and sample PSU grouping.
    st,per,mults,groups,failed=bootstrap(df,err,names,orders,1000,20261117)
    with np.load(folder/'PSU_Bootstrap_Multiplicities.npz',allow_pickle=False) as z:
        require(np.array_equal(z['multiplicities'],mults),'PSU bootstrap multiplicities not reproducible')
    got_st=pd.read_csv(folder/'Winner_Stability.csv',dtype=str).fillna('')
    exp_st=pd.DataFrame(st,dtype=str).fillna('')
    require(got_st.astype(str).equals(exp_st.astype(str)),'PSU summary does not reproduce')
    with gzip.open(folder/'Winner_Stability_Details.csv.gz','rt',encoding='utf-8-sig') as f:
        details=list(csv.DictReader(f))
    require(len(details)==len(per) and all(all(str(x.get(k,''))==str(y.get(k,'')) for k in y) for x,y in zip(details,per)), 'PSU full replicate record does not reproduce')
    require(jread(folder/'PSU_Design_Diagnostics.json')==design(df),'PSU design diagnostics changed')
    gate=jread(folder/'Stage16_Scientific_Gate.json')
    require(gate.get('stage16_freeze_approved') is False and gate.get('KR2024_accessed') is False and gate.get('conditional_stability_valid')==1000-len(failed),'Stage16 gate invalid')
    print('STAGE16_INDEPENDENT_RECOMPUTATION_AND_SHA_AUDIT_PASS')
    print('STAGE16_STRATEGIES_3_OF_3 | OOF_90_OF_90 | PSU_VALID',1000-len(failed),'/1000')
    print('STAGE16_PENDING_RESEARCHER_SCIENTIFIC_FREEZE')
    return winners


def review_export(root,folder):
    # Reviewer package contains only aggregate scores/stability, no participant IDs or PSU IDs.
    outdir=root/'00_Project_Management/04_Organization_Reports'
    require(outdir.is_dir(),'existing review report folder missing')
    names=['KR_Three_Strategies_Manifest.json','Winner_RunnerUp.csv','Winner_Stability.csv',
           'Full_OOF_Audit.csv','PSU_Design_Diagnostics.json','Training_Weight_Sensitivity.json','Stage16_Scientific_Gate.json','Stage16_Run_Manifest.json']
    out=outdir/f'Stage16_Scientific_Review_{now()}.zip'
    evidence={'stage':'Stage16','run_id':folder.name,'KR2024_accessed':False,'review_package_has_subject_data':False,
      'run_manifest_sha256':sha(folder/'Stage16_Run_Manifest.json'),
      'files_sha256':{n:sha(folder/n) for n in names},'source_sha256':sha(Path(__file__).resolve()),
      'review_generated_utc':datetime.now(timezone.utc).isoformat(),
      'freeze_signoff':'NOT_YET_APPROVED','scope_limit':'Fixed-OOF conditional PSU rank sensitivity, not complete redevelopment'}
    with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED) as z:
        for n in names:z.write(folder/n,n)
        z.writestr('Stage16_Review_Integrity.json',json.dumps(evidence,indent=2,ensure_ascii=False))
    with zipfile.ZipFile(out) as z:require(z.testzip() is None,'ZIP CRC failed')
    print('STAGE16_SCIENTIFIC_REVIEW_EXPORT_PASS')
    print('REVIEW_ZIP:',out)
    print('REVIEW_SHA256:',sha(out))


def selftest():
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as td:
        p=Path(td)/'x';p.write_bytes(b'abc')
        require(sha(p)=='ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad','SHA synthetic test')
        names=[('I5','M01'),('I5','M02'),('I5','M03')]
        require(list(ranks(np.array([.1,.2,.3]),names))==[0,1,2],'rank synthetic test')
        try:ranks(np.array([.1,.1+1e-13,.3]),names)
        except RuntimeError as e:require('TIE_CALIBRATION_FORMULA' in str(e),'tie stop did not apply')
        else:raise RuntimeError('numerical tie was not blocked')
        require(np.allclose(score_from_groups(np.array([1.,3.]),np.array([[.1,.2],[.9,1.2]]),np.array([1,1])),np.array([.25,.35])),'PSU weight test')
    print('STAGE16_SYNTHETIC_SHA_RANK_TIE_WEIGHTED_PSU_SELFTEST_PASS')


# ---- Stage16 integrated independent audit: source version intentionally changed ----
# The ORIGINAL Stage16 code stays at its already-approved official pathname.
# This consolidated revision is installed under stages/Stage16_Integrated/.
# It authenticates original execution lineage and independently recomputes its
# frozen outputs. No upstream OOF, source, model, or Stage16 result is rewritten.

ORIGINAL_STAGE16_EXECUTION_SHA = '96bb24c9c5cf99f6dfa4782afae06cf2c7aaedd90318ec06afe46134e92f5eda'
ORIGINAL_STAGE16_RUN_MANIFEST_SHA = '6dd3b704d98dfcc513160382cff0508ba5fa192ba74eb0223060157ef89a8f4a'
INTEGRATED_STAGE16_FOLDER = 'Stage16_Integrated'
AUDIT_PASS_STATUS = 'STAGE16_INDEPENDENT_FULL_OOF_AND_PSU_RECOMPUTATION_PASS'
FREEZE_PHRASE = 'I_APPROVE_STAGE16_SCIENTIFIC_FREEZE_WITH_REPORTED_LIMITATIONS'


def independent_compare_number(actual, recorded, context, tolerance=1e-14):
    """Compare float64 values, NOT their rounded display strings."""
    try:
        f = float(recorded)
    except (TypeError, ValueError) as exc:
        raise RuntimeError('STAGE16_INDEPENDENT_BAD_NUMERIC_FIELD '+context) from exc
    require(np.isfinite(actual) and np.isfinite(f), 'nonfinite '+context)
    require(abs(float(actual)-f) <= tolerance,
            'independent numerical mismatch '+context+' actual='+repr(float(actual))+' recorded='+str(recorded))


def independent_existing_run_guard(root, folder):
    """Check original frozen authorizations, original program and run's 10 output files.
    This does not compare historical SHA with this new integrated auditor's SHA.
    """
    root=root.resolve()
    folder=folder.resolve()
    require(folder.parent==(root/BASE).resolve() and re.fullmatch(r'Stage16_\d{8}T\d{12}Z',folder.name),
            'run folder must be an actual Stage16 result directory')
    man=folder/'Stage16_Run_Manifest.json'
    require(man.is_file(),'Stage16 run manifest missing')
    d=jread(man)
    require(sha(man)==ORIGINAL_STAGE16_RUN_MANIFEST_SHA,
            'Stage16 original run manifest changed since uploaded scientific review')
    require(d.get('stage')=='Stage16' and d.get('run_id')==folder.name,
            'run id or stage changed')
    require(d.get('source_sha256')==ORIGINAL_STAGE16_EXECUTION_SHA,
            'original execution source does not match frozen lineage')
    require(d.get('contract_draft_sha256')==CONTRACT_SHA,
            'original approved Stage16 contract mismatch')
    require(d.get('KR2024_participant_or_outcome_access') is False,
            'holdout access gate must remain false')
    historic=root/CODE_BASE/NAME
    require(historic.is_file() and sha(historic)==ORIGINAL_STAGE16_EXECUTION_SHA,
            'historical approved Stage16 code modified or missing: do not overwrite')
    expected_outputs=d.get('outputs',{})
    require(isinstance(expected_outputs,dict) and len(expected_outputs)==10,
            'expected exactly ten Stage16 sealed output files')
    for relative,digest in expected_outputs.items():
        p=safe(root,relative)
        require(p.parent==folder and p.is_file() and sha(p)==digest,
                'sealed Stage16 result changed: '+relative)
    actual={p.relative_to(root).as_posix() for p in folder.iterdir() if p.is_file() and p!=man}
    require(actual==set(expected_outputs),'Stage16 run gained/lost a file; immutable output violated')
    approval=safe(root,d['researcher_method_approval_path'])
    preflight=safe(root,d['preflight_path'])
    require(approval.is_file() and preflight.is_file(), 'original preflight/approval missing')
    require(sha(approval)==d['researcher_method_approval_sha256'] and
            sha(preflight)==d['preflight_sha256'],
            'original approval/preflight bytes changed')
    a=jread(approval);p=jread(preflight)
    require(a.get('status')=='SCIENTIFIC_METHOD_APPROVED_FOR_EXECUTION' and
            a.get('source_code_sha256')==ORIGINAL_STAGE16_EXECUTION_SHA and
            a.get('preexecution_sha256')==sha(preflight) and
            a.get('approved_contract_sha256')==CONTRACT_SHA,
            'historical approval not bound to original run')
    require(p.get('status')=='PREEXECUTION_90_OOF_AND_PSU_DIAGNOSTICS_PASS_NO_SELECTION' and
            p.get('source_code_sha256')==ORIGINAL_STAGE16_EXECUTION_SHA and
            p.get('contract_sha256')==CONTRACT_SHA and
            p.get('KR2024_accessed') is False,
            'historical preflight not bound to original source')
    before=jread(preflight.parent/'Stage16_PreExecution_Integrity.json')
    require(before.get('preflight_sha256')==sha(preflight) and
            before.get('source_sha256')==ORIGINAL_STAGE16_EXECUTION_SHA,
            'historical preflight checksum record changed')
    require(all(d.get('parents',{}).get(f'Stage{st}_Manifest_sha256')==STAGES[st]['manifest_sha']
                for st in STAGES), 'upstream Stage13/14/15 manifest lineage changed')
    return d,sha(man),a


def independent_weighted_scores(root, u, df):
    """Second scoring implementation: separate full OOF loading and np.average.
    Returns original-order 8243x90 squared errors and independent 90-row checks.
    No reuse of read_all_oof(), method_report_for_original(), or bootstrap().
    """
    yy=df[Y].astype(float).to_numpy(dtype=np.float64)
    w=df['development_weight'].astype(float).to_numpy(dtype=np.float64)
    identifiers=df[K+['outer_fold']].copy()
    all_sq=np.empty((len(df),90),dtype=np.float64)
    evidence=[]
    for layer, st in enumerate((13,14,15)):
        info=STAGES[st]['info']
        previous=u['stages'][st]['run']
        files=u['stages'][st]['manifest']['outputs']
        fixed_scores=previous/f'KR_{info}_Eligible_Development_OOF_Scores_FOR_STAGE16_ONLY.csv'
        registry=pd.read_csv(fixed_scores,dtype={'method_id':str}).set_index('method_id')
        require(len(registry)==30 and set(registry.index)==set(METHODS),'frozen score roster not unique/complete')
        for idx,mid in enumerate(METHODS):
            oof=previous/f'OOF_{mid}.csv.gz'
            status_file=previous/f'Status_{mid}.json'
            require(files.get(oof.relative_to(root).as_posix())==sha(oof) and
                    files.get(status_file.relative_to(root).as_posix())==sha(status_file),
                    'frozen OOF/status hash mismatch '+info+mid)
            meta=jread(status_file)
            require(meta.get('status')=='SUCCEEDED' and meta.get('selection_eligible') is True and
                    meta.get('common_n')==N and meta.get('five_outer_folds')==5 and
                    meta.get('KR2024_accessed') is False and meta.get('algorithm_substitution') is False,
                    'original eligibility changed '+info+mid)
            tab=pd.read_csv(oof,dtype={'period':str,'participant_id':str,'method_id':str,'information_set':str})
            require(len(tab)==N and not tab.duplicated(K).any(),'independent OOF IDs invalid '+info+mid)
            require({'outer_fold','p_oof'}.issubset(tab.columns) and
                    tab['method_id'].eq(mid).all() and tab['information_set'].eq(info).all(),
                    'OOF model metadata invalid '+info+mid)
            linked=identifiers.merge(tab[K+['outer_fold','p_oof']],on=K,
                                     how='left',validate='one_to_one',indicator=True,
                                     suffixes=('_official','_pred'),sort=False)
            require(linked['_merge'].eq('both').all() and
                    linked['outer_fold_official'].eq(linked['outer_fold_pred']).all(),
                    'OOF keys or shared PSU-fold identity mismatch '+info+mid)
            prob=pd.to_numeric(linked['p_oof'],errors='coerce').to_numpy(np.float64)
            require(np.isfinite(prob).all() and ((0<=prob)&(prob<=1)).all(),
                    'OOF prediction missing/invalid '+info+mid)
            square=(prob-yy)**2
            all_sq[:,layer*30+idx]=square
            brier=float(np.average(square,weights=w))
            label=f'{info}_oof_weighted_brier'
            independent_compare_number(brier,meta[label],info+mid+' official status')
            independent_compare_number(brier,registry.loc[mid,label],info+mid+' official scores')
            modes=[];hashes=[]
            for fold in range(5):
                mp=previous/'Method_Work'/mid/f'Outer_{fold}_Meta.json'
                hashval=sha(mp)
                require(files.get(mp.relative_to(root).as_posix())==hashval,
                        'fold-fit metadata changed '+info+mid)
                dat=jread(mp)
                mode=dat.get('train_weight_policy')
                require(mode in ('WEIGHTED_FIT','UNWEIGHTED_EXPLICIT',
                                 'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED'),
                        'undocumented training weight mode '+info+mid)
                require(bool(dat.get('training_weight_applied'))==(mode!='UNWEIGHTED_EXPLICIT'),
                        'fit argument conflicts with declared mode '+info+mid)
                modes.append(mode);hashes.append(hashval)
            require(sorted(set(modes))==sorted(meta.get('training_weight_modes',[])),
                    'frozen weight mode classification mismatch '+info+mid)
            class_name=('EXPLICIT_UNWEIGHTED' if mid in EXPLICIT_UNWEIGHTED
                       else 'MIXED_WEIGHT_SUPPORT' if st==15 and mid=='M29'
                       else 'API_FORWARDED_BACKEND_UNVERIFIED'
                       if 'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED' in modes
                       else 'WEIGHTED_FIT_API')
            evidence.append({'information_set':info,'method_id':mid,
                'independent_weighted_brier':repr(brier),
                'original_status_sha256':sha(status_file),
                'original_oof_sha256':sha(oof),
                'train_weight_modes':'|'.join(modes),
                'fit_weight_category':class_name,
                'fold_metadata_sha256_concat':hashlib.sha256('|'.join(hashes).encode()).hexdigest()})
        print('STAGE16_INDEPENDENT_PRIMARY_RESCORING_PASS',info,'30/30',flush=True)
    require(len(evidence)==90 and all_sq.shape==(N,90),'independent OOF matrix incomplete')
    return all_sq,evidence


def independent_original_ranking(square,df,evidence,folder):
    names=[r['information_set'] for r in evidence]
    require(names==['I5']*30+['I7']*30+['I10']*30,'90 matrix ordering invalid')
    all_scores=np.average(square,weights=df.development_weight.to_numpy(float),axis=0)
    independent_winners={};rankmap={}
    official=pd.read_csv(folder/'Winner_RunnerUp.csv',dtype=str).fillna('')
    require(len(official)==3 and set(official.information_set)=={'I5','I7','I10'},
            'three winner rows must exist and be unique')
    full=pd.read_csv(folder/'Full_OOF_Audit.csv',dtype=str).fillna('')
    require(len(full)==90 and set(zip(full.information_set,full.method_id))==
            {(info,mid) for info in ['I5','I7','I10'] for mid in METHODS},
            'all 90 Full_OOF_Audit rows must be unique')
    full=full.set_index(['information_set','method_id'])
    for layer,info in enumerate(('I5','I7','I10')):
        vals=np.asarray(all_scores[layer*30:layer*30+30],dtype=float)
        order=np.argsort(vals,kind='stable')
        gap=np.diff(vals[order])
        require(len(gap)==29 and np.all(gap>TIE),
                'numerical tie requires signed Stage12 calibration formula; must stop '+info)
        ranks=np.empty(30,int);ranks[order]=np.arange(1,31)
        first,second=(int(order[0]),int(order[1]))
        best,runner=METHODS[first],METHODS[second]
        matching=official.loc[official.information_set.eq(info)]
        require(len(matching)==1,'missing '+info+' winner report')
        row=matching.iloc[0]
        require(row['winner_method_id']==best and row['runner_up_method_id']==runner
                and row['strategy']==f'S{[5,7,10][layer]}_KR' and
                row['calibration_tie_used']=='False' and int(row['selection_eligible_n'])==30,
                'independent winner or tie status mismatch '+info)
        independent_compare_number(vals[first],row['winner_brier_full_precision'],info+' champion')
        independent_compare_number(vals[second],row['runner_up_brier_full_precision'],info+' runner')
        independent_compare_number(vals[second]-vals[first],row['runner_minus_winner_brier_gap'],info+' difference')
        independent_winners[info]={'strategy':row['strategy'],'method_id':best,
            'runner_up_method_id':runner,'brier_weighted':repr(float(vals[first])),
            'runner_brier_weighted':repr(float(vals[second])),
            'runner_minus_champion':repr(float(vals[second]-vals[first]))}
        rankmap[info]=ranks
        for idx,mid in enumerate(METHODS):
            a=full.loc[(info,mid)];ev=evidence[layer*30+idx]
            independent_compare_number(vals[idx],a['brier_recalculated'],info+mid+' full OOF')
            independent_compare_number(vals[idx],a['brier_frozen_status'],info+mid+' frozen status')
            independent_compare_number(vals[idx],a['brier_frozen_score_list'],info+mid+' frozen list')
            require(int(a['original_rank'])==int(ranks[idx]) and
                    a['OOF_sha256']==ev['original_oof_sha256'] and
                    a['fold_meta_sha256_joined']==ev['fold_metadata_sha256_concat'] and
                    a['fold_fit_weight_modes']==ev['train_weight_modes'] and
                    a['fit_weight_category']==ev['fit_weight_category'] and
                    a['selection_eligible']=='True' and int(a['outer_PSU_overlap'])==0 and
                    int(a['n'])==N and int(a['outer_folds'])==5 and
                    a['KR2024_accessed']=='False',
                    'Full OOF audit category/provenance mismatch '+info+mid)
        print('STAGE16_INDEPENDENT_PRIMARY_CHAMPION_AND_30_RANKS_PASS',info,best,flush=True)
    strat=jread(folder/'KR_Three_Strategies_Manifest.json')
    require(strat['run_id']==folder.name and strat.get('KR2024_accessed') is False and
            strat['replicates_attempted']==1000 and strat['replicates_valid']==1000,
            'strategies manifest differs from approved run')
    for info,rec in independent_winners.items():
        sg=strat['strategies'][rec['strategy']]
        require(sg['method_id']==rec['method_id'] and sg['runner_up']==rec['runner_up_method_id'],
                'strategies manifest winner identity differs '+info)
        independent_compare_number(float(rec['brier_weighted']),sg['full_precision_oof_brier'],info+' manifest Brier')
        independent_compare_number(float(rec['runner_minus_champion']),sg['gap'],info+' manifest gap')
    sensitivity=jread(folder/'Training_Weight_Sensitivity.json')
    require(sensitivity.get('never_replaces_primary_champions') is True,
            'training weight sensitivity must not replace primary winners')
    for layer,info in enumerate(['I5','I7','I10']):
        counts=dict(Counter(r['fit_weight_category'] for r in evidence if r['information_set']==info))
        require(counts==sensitivity['category_counts_by_information_set'][info],
                'fit-weight category counts mismatch '+info)
        restricted=next((r for r in sensitivity['secondary_uniform_exclusion_scenario']
                         if r['information_set']==info),None)
        require(restricted is not None and restricted['replaces_primary_champion'] is False and
                set(restricted['excluded_method_ids'])==EXPLICIT_UNWEIGHTED and
                restricted['retained_method_n']==23,'secondary exclusion protocol altered')
        cand=[(float(all_scores[layer*30+i]),mid) for i,mid in enumerate(METHODS)
              if mid not in EXPLICIT_UNWEIGHTED]
        winning_score,winning_mid=min(cand)
        require(restricted['scenario_best_method_id']==winning_mid,
                'nonweighted exclusion scenario mismatch '+info)
        independent_compare_number(winning_score,restricted['scenario_best_full_precision_brier'],info+' exclusion')
    return all_scores,independent_winners,rankmap


def independent_bootstrap_verification(df,square,rankmap,winners,folder):
    """Rebuild original year×stratum PSU draws, validate all 3000 detail rows,
    then independently recompute the complete 90-row ranking stability table.
    """
    group_strings=df['group_key'].astype(str).to_numpy()
    group_ids=sorted(set(group_strings))
    gids={s:i for i,s in enumerate(group_ids)}
    group_index=np.fromiter((gids[g] for g in group_strings),dtype=np.int32,count=len(df))
    g=len(group_ids)
    require(g==377,'frozen Korean PSU group count changed')
    strata_df=df[['group_key','period','survey_stratum_key']].drop_duplicates()
    strata_df['strata']=strata_df.period.astype(str)+'::'+strata_df.survey_stratum_key.astype(str)
    strata={s:np.array(sorted(gids[str(x)] for x in chunk.group_key),dtype=np.int32)
            for s,chunk in strata_df.groupby('strata',sort=True)}
    require(len(strata)==54 and sum(map(len,strata.values()))==g,
            'stratification/PSU partition changed')
    weights=df['development_weight'].to_numpy(dtype=np.float64)
    group_weight=np.bincount(group_index,weights=weights,minlength=g)
    # Independent weighted PSU aggregation via numpy bincount, one model at a time.
    group_loss=np.column_stack([
       np.bincount(group_index,weights=weights*square[:,i],minlength=g)
       for i in range(90)
    ])
    archive=folder/'PSU_Bootstrap_Multiplicities.npz'
    with np.load(archive,allow_pickle=False) as z:
        stored=np.array(z['multiplicities'],dtype=np.int32)
        hashes=z['hashed_group_ids'].astype(str)
        seed=z['random_seed']
    require(stored.shape==(1000,g) and int(seed[0])==20261117 and
            np.array_equal(hashes,np.array([hashlib.sha256(x.encode()).hexdigest()
                                             for x in group_ids])),
            'bootstrap multiplicity matrix or group identity inconsistent')
    rng=np.random.default_rng(20261117)
    ranks=np.empty((1000,90),dtype=np.int16)
    selected={};top2={}
    expected_details=[]
    for rep in range(1000):
        multiplicity=np.zeros(g,dtype=np.int32)
        for ids in strata.values():
            draws=ids[rng.integers(0,len(ids),size=len(ids))]
            np.add.at(multiplicity,draws,1)
        require(np.array_equal(multiplicity,stored[rep]),
                'bootstrap seed/draw sequence cannot reproduce replicate '+str(rep))
        require(all(int(multiplicity[ids].sum())==len(ids) for ids in strata.values()),
                'bootstrap strata multiplicities changed')
        denom=float(np.dot(multiplicity,group_weight))
        require(denom>0 and np.isfinite(denom),'invalid bootstrap weight total')
        b=(multiplicity@group_loss)/denom
        require(np.isfinite(b).all(),'nonfinite bootstrap Brier')
        for layer,info in enumerate(('I5','I7','I10')):
            vals=b[layer*30:layer*30+30]
            ids=np.argsort(vals,kind='stable')
            require(np.all(np.diff(vals[ids])>TIE),
                    'bootstrap numerical tie; unsigned calibration rule '+str(rep)+'/'+info)
            rr=np.empty(30,dtype=np.int16);rr[ids]=np.arange(1,31)
            ranks[rep,layer*30:layer*30+30]=rr
            b1,b2=int(ids[0]),int(ids[1])
            originally=winners[info]['method_id']
            expected_details.append((rep,info,METHODS[b1],METHODS[b2],
                                     float(vals[b1]),float(vals[b2]),
                                     float(vals[b2]-vals[b1]),
                                     originally==METHODS[b1],
                                     originally in (METHODS[b1],METHODS[b2])))
    failures=jread(folder/'Winner_Stability_Failures.json')
    require(failures['attempted']==1000 and failures['valid']==1000 and
            failures['failed']==0 and not failures['failure_records'],
            'bootstrap failures inconsistent with 1000 valid replicates')
    with gzip.open(folder/'Winner_Stability_Details.csv.gz','rt',encoding='utf-8-sig',newline='') as f:
        details=list(csv.DictReader(f))
    require(len(details)==3000,'bootstrap details must contain 3000 rows')
    for actual,expected in zip(details,expected_details):
        rep,info,first,second,loss1,loss2,gap,is_first,is_top2=expected
        require(int(actual['replicate'])==rep and actual['information_set']==info and
                actual['valid']=='True' and actual['winner_method_id']==first and
                actual['runner_up_method_id']==second and actual['failure_reason']=='' and
                actual['original_winner_is_top1']==str(is_first) and
                actual['original_winner_is_top2']==str(is_top2),
                'bootstrap replicate record mismatch '+str(rep)+'/'+info)
        independent_compare_number(loss1,actual['winner_brier'],str(rep)+info+' boot winner')
        independent_compare_number(loss2,actual['runner_up_brier'],str(rep)+info+' boot runner')
        independent_compare_number(gap,actual['runner_minus_winner_gap'],str(rep)+info+' boot gap')
    stability=pd.read_csv(folder/'Winner_Stability.csv',dtype=str).fillna('')
    require(len(stability)==90 and set(zip(stability.information_set,stability.method_id))==
            {(info,mid) for info in ('I5','I7','I10') for mid in METHODS},
            'stability model roster incomplete')
    stability=stability.set_index(['information_set','method_id'])
    win_counts={}
    for layer,info in enumerate(('I5','I7','I10')):
        for i,mid in enumerate(METHODS):
            vals=ranks[:,layer*30+i].astype(np.float64)
            n_first=int(np.count_nonzero(vals==1))
            n_top=int(np.count_nonzero(vals<=2))
            sr=stability.loc[(info,mid)]
            require(sr['is_original_winner']==str(mid==winners[info]['method_id']) and
                    int(sr['attempted_replicates'])==1000 and int(sr['valid_replicates'])==1000 and
                    int(sr['winner_count'])==n_first and int(sr['top2_count'])==n_top and
                    int(sr['rank_min_valid_only'])==int(np.min(vals)) and
                    int(sr['rank_max_valid_only'])==int(np.max(vals)),
                    'stability count/rank mismatch '+info+mid)
            for col,expect in (
                ('winner_frequency_all_attempted',n_first/1000),
                ('winner_frequency_valid_only',n_first/1000),
                ('top2_frequency_valid_only',n_top/1000),
                ('rank_mean_valid_only',float(np.mean(vals))),
                ('rank_median_valid_only',float(np.median(vals))),
                ('rank_q025_conditional',float(np.quantile(vals,.025))),
                ('rank_q975_conditional',float(np.quantile(vals,.975)))):
                independent_compare_number(expect,sr[col],info+mid+' '+col)
            if mid==winners[info]['method_id']:
                win_counts[info]={'method_id':mid,'winner_count':n_first,
                                  'conditional_frequency':repr(n_first/1000)}
        require(sum(int(stability.loc[(info,mid)]['winner_count']) for mid in METHODS)==1000,
                'winner counts do not sum to 1000 for '+info)
        require(sum(int(stability.loc[(info,mid)]['top2_count']) for mid in METHODS)==2000,
                'top2 counts do not sum to 2000 for '+info)
        print('STAGE16_INDEPENDENT_1000_PSU_REPLICATES_PASS',info,flush=True)
    gate=jread(folder/'Stage16_Scientific_Gate.json')
    require(gate['stage16_freeze_approved'] is False and
            gate['status']=='STAGE16_EXECUTED_AWAITING_INDEPENDENT_SCIENTIFIC_AUDIT' and
            gate['three_strategies_selected'] is True and gate['numerical_tie_used'] is False and
            gate['conditional_stability_valid']==1000 and gate['KR2024_accessed'] is False,
            'original Stage16 scientific gate changed unexpectedly')
    require(jread(folder/'PSU_Design_Diagnostics.json')==design(df),
            'PSU design diagnostic mismatch')
    return win_counts


def independent_audit(root,folder,deep_sha=True):
    """Read-only calculations first; ONLY AFTER PASS write append-only QC files.
    Does not modify any original source, signed method approval, or sealed run.
    """
    execution,manifest_sha,method_approval=independent_existing_run_guard(root,folder)
    u=upstream(root,deep=deep_sha)
    df=cohort(root,u)
    require(design(df)['single_PSU_strata_count']==0,
            'singleton-strata protocol not previously approved for independent audit')
    square,models=independent_weighted_scores(root,u,df)
    scores,winners,rank_by_info=independent_original_ranking(square,df,models,folder)
    psu_counts=independent_bootstrap_verification(df,square,rank_by_info,winners,folder)
    # Clear evidence lineage: original source/approval still bound to original run,
    # while the new consolidated independent audit has its OWN distinct code SHA.
    audit_code=Path(__file__).resolve()
    payload={
      'stage':'Stage16', 'run_id':folder.name, 'status':AUDIT_PASS_STATUS,
      'audit_utc':datetime.now(timezone.utc).isoformat(),
      'audit_origin':'AUTO_GENERATED_BY_LOCAL_INTEGRATED_STAGE16_CODE',
      'audit_type':'INDEPENDENT_REIMPLEMENTATION_OF_BRIER_RANKS_AND_PSU_BOOTSTRAP',
      'auditor_script_relative_path':audit_code.relative_to(root).as_posix(),
      'auditor_source_sha256':sha(audit_code),
      'original_execution_source_sha256':ORIGINAL_STAGE16_EXECUTION_SHA,
      'original_stage16_manifest_sha256':manifest_sha,
      'method_approval_sha256':execution['researcher_method_approval_sha256'],
      'method_contract_sha256':CONTRACT_SHA,
      'Stage10_frozen_development_sha256':execution['stage10_development_sha256'],
      'upstream_manifest_sha256':{str(st):STAGES[st]['manifest_sha'] for st in STAGES},
      'stage15_M29_supplement_sha256':M29_SHA,
      'checks':{'source_and_method_approval_lineage':'PASS',
         'sealed_stage16_10_outputs_sha256':'PASS',
         'stage13_14_15_parent_manifest_and_output_sha256':'PASS',
         'all_90_oof_row_and_fold_join_rescored':'PASS',
         'all_90_full_precision_weighted_briers_and_ranks':'PASS',
         'three_primary_champions_and_winner_runner_up_gaps':'PASS',
         'all_90_training_weight_modes_and_categories':'PASS',
         'psu_year_stratum_sampling_and_original_seed':'PASS',
         '1000_psu_multiplicity_rows_reproduced':'PASS',
         '3000_psu_winner_runner_details_reproduced':'PASS',
         '90_psu_stability_rank_summaries_reproduced':'PASS',
         'KR2024_not_accessed_record':'PASS'},
      'n_development':N, 'n_oof_algorithms':90, 'n_outer_folds_per_algorithm':5,
      'n_psu_groups':377, 'n_year_strata':54,'n_psu_replicates_valid':1000,
      'winners':winners, 'original_winner_psu_frequencies':psu_counts,
      'training_weight_caveats':[
         'I5 M29 API forwarding; backend internal historical fitting unverified',
         'I7 M24 explicit unweighted fitting; secondary exclusion does not replace primary winner',
         'I10 M29 mixed backend weight support; 3 NN Torch folds ignored training weights',
         'Fit weights must not be confused with evaluation weights'],
      'scientific_limits':[
         'Fixed-OOF conditionally resampled PSU ranks; NOT full model redevelopment',
         'Conditional rank percentiles are NOT design-based confidence intervals',
         'No Stage12 1e-12 numerical ties observed; unsigned tie formula was NOT invoked',
         'No independent access to KR2024 holdout at any step'],
      'stage16_scientific_freeze_approved':False,
      'human_signature_verified':False,
      'note':'This result was generated by executing the project-local code on its frozen inputs, not authored manually.'
    }
    audit_root=root/QC/'Independent_Audits'/folder.name/f'Audit_{now()}'
    audit_root.mkdir(parents=True,exist_ok=False)
    record=audit_root/'Stage16_Independent_Audit_Result.json'
    rescore=audit_root/'Stage16_Independent_90_Model_Rescore.csv'
    integrity=audit_root/'Stage16_Independent_Audit_Integrity.json'
    jwrite_x(record,payload)
    csvwrite_x(rescore,models,list(models[0]))
    jwrite_x(integrity,{'stage':'Stage16','run_id':folder.name,
        'audit_result_sha256':sha(record),
        'rescore_90_sha256':sha(rescore),
        'auditor_source_sha256':sha(audit_code),
        'original_run_manifest_sha256':manifest_sha,
        'original_source_sha256':ORIGINAL_STAGE16_EXECUTION_SHA,
        'status':AUDIT_PASS_STATUS})
    # The only shared/reviewer artifact is a de-identified archive; original
    # detailed per-person OOF and per-PSU IDs are never exported.
    reports=root/'00_Project_Management/04_Organization_Reports'
    require(reports.is_dir(),'existing shared reporting directory missing')
    review=reports/f'Stage16_Independent_Audit_Review_{now()}.zip'
    with zipfile.ZipFile(review,mode='x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in (record,rescore,integrity):z.write(p,p.name)
    with zipfile.ZipFile(review) as z:
        require(z.testzip() is None,'independent audit review ZIP CRC failure')
    print('STAGE16_INDEPENDENT_FULL_OOF_AND_PSU_AUDIT_PASS')
    print('STAGE16_QC_AUDIT_DIRECTORY:',audit_root)
    print('AUDIT_RESULT_JSON:',record)
    print('AUDIT_INTEGRITY_SHA256:',sha(integrity))
    print('REVIEW_ZIP:',review)
    print('REVIEW_SHA256:',sha(review))
    print('STAGE16_NOT_FROZEN_RESEARCHER_SIGNOFF_REQUIRED')
    return record


def integrated_freeze(root,folder,audit_result,approver,phrase):
    """Separate explicit researcher action, never automatically freeze a run."""
    require(phrase==FREEZE_PHRASE and len(approver.strip())>=3,
            'explicit researcher science freeze approval required')
    man,man_sha,_=independent_existing_run_guard(root,folder)
    audit_result=audit_result.resolve()
    aud_root=(root/QC/'Independent_Audits'/folder.name).resolve()
    require(audit_result.is_file() and audit_result.parent.parent==aud_root and
            audit_result.name=='Stage16_Independent_Audit_Result.json',
            'independent audit result not in canonical Stage16 QC directory')
    ad=jread(audit_result)
    integ=audit_result.parent/'Stage16_Independent_Audit_Integrity.json'
    rec=jread(integ)
    require(ad.get('status')==AUDIT_PASS_STATUS and ad.get('run_id')==folder.name and
            ad.get('stage16_scientific_freeze_approved') is False and
            ad.get('original_stage16_manifest_sha256')==man_sha and
            ad.get('original_execution_source_sha256')==ORIGINAL_STAGE16_EXECUTION_SHA and
            ad.get('auditor_source_sha256')==sha(Path(__file__).resolve()) and
            rec.get('audit_result_sha256')==sha(audit_result) and
            rec.get('rescore_90_sha256')==sha(audit_result.parent/'Stage16_Independent_90_Model_Rescore.csv') and
            rec.get('original_run_manifest_sha256')==man_sha,
            'independent audit or its binding hashes have changed')
    all_checks=ad.get('checks',{})
    require(len(all_checks)>=10 and all(v=='PASS' for v in all_checks.values()),
            'independent audit does not satisfy all scientific checks')
    outdir=root/QC/'Approvals/Scientific_Freeze'/folder.name
    require(not list(outdir.glob('Stage16_Scientific_Freeze_APPROVED_*.json')),
            'Stage16 already scientifically frozen; never create another contradictory freeze')
    require(not list((root/BASE).glob('Stage16_*/Stage16_Run_Manifest.json')) or
            len(list((root/BASE).glob('Stage16_*/Stage16_Run_Manifest.json')))==1,
            'more than one Stage16 run exists; resolve selection multiplicity before freezing')
    payload={'stage':'Stage16','run_id':folder.name,
       'status':'STAGE16_SCIENTIFIC_FREEZE_APPROVED_WITH_DISCLOSED_LIMITATIONS',
       'approved_utc':datetime.now(timezone.utc).isoformat(),
       'approver_declared':approver.strip(),
       'approval_type':'EXPLICIT_TERMINAL_DECLARATION_NOT_CRYPTOGRAPHIC_SIGNATURE',
       'stage16_original_execution_source_sha256':ORIGINAL_STAGE16_EXECUTION_SHA,
       'stage16_run_manifest_sha256':man_sha,
       'stage16_independent_audit_result_sha256':sha(audit_result),
       'stage16_independent_audit_integrity_sha256':sha(integ),
       'stage16_auditor_source_sha256':sha(Path(__file__).resolve()),
       'stage16_method_approval_sha256':man['researcher_method_approval_sha256'],
       'scientific_limits_accepted':ad['scientific_limits'],
       'training_weight_caveats_accepted':ad['training_weight_caveats'],
       'winners_frozen':ad['winners'],
       'original_stage16_sealed_files_modified':False,
       'KR2024_accessed':False,
       'digital_signature_verified':False}
    outdir.mkdir(parents=True,exist_ok=True)
    out=outdir/f'Stage16_Scientific_Freeze_APPROVED_{now()}.json'
    jwrite_x(out,payload)
    print('STAGE16_SCIENTIFIC_FREEZE_SIGNED_WITH_LIMITATIONS')
    print('SCIENTIFIC_FREEZE_JSON:',out)
    print('SCIENTIFIC_FREEZE_SHA256:',sha(out))
    return out


def integrated_selftest():
    selftest()
    from tempfile import TemporaryDirectory
    samples=np.array([.1,.2,.3,.4])
    weights=np.array([1,2,1,2.])
    expected=np.dot(samples,weights)/weights.sum()
    independent_compare_number(float(np.average(samples,weights=weights)),expected,'independent synthetic Brier')
    try:
        independent_compare_number(.123,.456,'expected mismatch')
    except RuntimeError:
        pass
    else:
        raise RuntimeError('independent mismatch detector failed synthetic test')
    require(ORIGINAL_STAGE16_EXECUTION_SHA!='0'*64 and len(ORIGINAL_STAGE16_EXECUTION_SHA)==64,
            'historical source SHA bad')
    print('STAGE16_INTEGRATED_INDEPENDENT_AUDIT_SYNTHETIC_TEST_PASS')



def main():
    ap=argparse.ArgumentParser(description="Stage16 unified runner + program-generated independent auditing. Old official execution code remains immutable.")
    ap.add_argument('command',choices=['selftest','independent-audit','audit',
         'scientific-freeze','prepare','approve','run','export-review'])
    ap.add_argument('--project-root',type=Path)
    ap.add_argument('--preflight',type=Path)
    ap.add_argument('--approval',type=Path)
    ap.add_argument('--run-dir',type=Path)
    ap.add_argument('--audit-file',type=Path)
    ap.add_argument('--approver')
    ap.add_argument('--confirm')
    ap.add_argument('--no-deep-sha',action='store_true',
                    help='For legacy debug only; independent audit always performs deep hash checks')
    x=ap.parse_args()
    if x.command=='selftest':
        integrated_selftest()
        return
    require(x.project_root is not None,'--project-root required')
    root=x.project_root.resolve()
    require(root.is_dir() and (root/BASE).is_dir(),'invalid project root')
    integrated_file=(root/CODE_BASE/INTEGRATED_STAGE16_FOLDER/NAME).resolve()
    require(Path(__file__).resolve()==integrated_file,
            'integrated auditor must run from its approved Stage16_Integrated folder')
    if x.command in ('audit','independent-audit','export-review'):
        require(x.run_dir is not None,'--run-dir required')
        require(not x.no_deep_sha,'independent scientific audit requires all parent output SHA256 checks')
        independent_audit(root,x.run_dir.resolve(),deep_sha=True)
        return
    if x.command=='scientific-freeze':
        require(x.run_dir is not None and x.audit_file is not None,
                '--run-dir and --audit-file required for scientific freeze')
        integrated_freeze(root,x.run_dir.resolve(),x.audit_file,
                          x.approver or '',x.confirm or '')
        return
    # The primary Stage16 run already exists and is scientifically selected.
    # No additional Stage16 selection is allowed under a source revision.
    prior=list((root/BASE).glob('Stage16_*/Stage16_Run_Manifest.json'))
    require(not prior,
            'Stage16 already executed under the original approved code; '
            'do not rerun/reauthorize after seeing winners; '
            'use independent-audit or scientific-freeze only')
    if x.command=='prepare':prepare(root,not x.no_deep_sha)
    elif x.command=='approve':
        require(x.preflight is not None,'--preflight required')
        approve(root,x.preflight,x.approver or '',x.confirm or '')
    elif x.command=='run':
        require(x.approval is not None and x.preflight is not None,
                '--approval and --preflight required')
        run(root,x.approval,x.preflight,not x.no_deep_sha)


if __name__=='__main__':
    try:main()
    except Exception as e:
        print('STAGE16_INTEGRATED_HARD_STOP:',e,file=sys.stderr)
        raise SystemExit(2)
