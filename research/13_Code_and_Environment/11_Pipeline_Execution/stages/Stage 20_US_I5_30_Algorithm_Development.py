#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 20 | US NHANES 2011–2014 I5 / 30 registered algorithms.

Controlled rebuild dated 2026-11-18: prospective re-execution after disclosure
of the prior Stage20 M29/M30 eligibility discrepancy. Earlier runs remain
immutable and must not be represented as blind or prospectively unobserved.

The single official Stage20 entrypoint. Implementation is carried forward from the existing, SHA-pinned Korean
Stage13 implementation for a newly approved complete US re-training run;
actual US foldwise transforms are provided by the signed Stage19 contract.

Workflow (from the existing project root):
  --mode selftest
  --mode preflight --project-root .
  --mode prepare --project-root . [--allow-unweighted ...]
  --mode approve --project-root . --run-id Stage20_...    [yes/no prompt]
  --mode run --project-root . --run-id Stage20_... [--max-new-methods 1]
  --mode resume --project-root . --run-id Stage20_...
  --mode audit --project-root . --run-id Stage20_...
  --mode freeze --project-root . --run-id Stage20_...     [yes/no prompt]
  --mode verify-approved --project-root . --run-id Stage20_...

Only frozen 8202 US 2011–2014 development participants are used. No US
external evaluation periods, KR2024 target outcomes, or posthoc method changes.
No models in the NEW RUN are trained before its prospective approval. Every planned method
must have a success or failure record. No method is silently substituted.
"""
from __future__ import annotations

import argparse
import contextlib
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import traceback
import types
import unittest

import numpy as np
import pandas as pd

STAGE='Stage20'
CODE_NAME='Stage 20_US_I5_30_Algorithm_Development.py'
KR_CODE_NAME='Stage 13_Korea_I5_30_Algorithm_Development.py'
KR_CODE_SHA='cab9cd8a46f1a081e8b795fdea670b1b30abd1636afdc2987802a2b3f15489a2'
STAGE19_NAME='Stage 19_US_Foldwise_Preprocessing_30_Methods_and_Eligibility.py'
STAGE19_CODE_SHA='1f5fee287ce21af8307a0d8a3c9576b24c5aceae9ad320ddb20ffd64388ccf55'
S19_RUN='Stage19_20261117T141341_573868Z'
S18_RUN='US2011_2014_FORMAL_CANDIDATE_20261117_214018'
S10_RUN='Stage10_20261116T083038_296643Z'
S12_RUN='Stage12_20261116T103638_549956Z'
S12_NAME='Stage 12_Korea_Foldwise_Preprocessing_and_30_Algorithm_Registry.py'
US_DATA_SHA='648bbf03f33454a4f4c8f6b448e59e80368c40841a00166032e028df0c2094db'
CODE_BASE=Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
US_BASE=Path('05_Modeling_and_Validation/02_US_Experiments')
KR_BASE=Path('05_Modeling_and_Validation/01_Korea_Experiments')
APPROVAL_BASE=Path('14_Quality_Control_and_Audit/Stage20/Approvals')
LEGACY_SOURCE_SHA='e57a0b8eda05979eee0b0ddab2ce7d62dd64ee3c084b95552b4566bc669b4ec4'
LEGACY_MAIN_RUN='Stage20_20261117T163347_752234Z'
LEGACY_PREP_RUN='Stage20_20261117T163316_596137Z'
SUPERSESSION_LEDGER=Path('15_Revision_Records/07_Folder_Migration_Records/Stage20_CrossCountry_Eligibility_Rebuild/Stage20_Supersession_Manifest.json')
REVISION_REASON='POST_RUN_CROSS_COUNTRY_SELECTION_ELIGIBILITY_ALIGNMENT_WITH_KR_STAGE13'
REVISION_DISCLOSURE=('The initial US Stage20 run completed and its 30 model task outcomes were observed '
                     'before this eligibility correction. Initial US rule artificially excluded M29/M30. '
                     'This controlled rebuild applies the Korean Stage13 pre-existing eligibility rule '
                     'for a new whole-run training attempt, without claiming this change was initially blinded.')
DATA=Path('04_Analysis_Ready_Data')/S10_RUN/'Development/NHANES_DEVELOPMENT_I10_COMMON.parquet'
Y='Y_HbA1c_ge_5p7_candidate'
SEED=20261116
N=8202
K_OUTER=5
K_INNER=3
ID_LIST=[f'M{i:02d}' for i in range(1,31)]
RUN_ID_RE=re.compile(r'Stage20_\d{8}T\d{6}_\d{6}Z')
VALID_SUCCESS=('SUCCEEDED','SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE')
REVIEW_LIMITS=[
    'Only signed NHANES 2011-2014 I10-common participants N=8202 and fixed 5 outer / 3 inner PSU folds are used',
    'Training-only Stage19 preprocessing including RCS; validation and external target labels never fit transforms',
    'Weights normalized mean one within the parent fit-fold; actual estimator internal weight consumption is not assumed from API forwarding',
    'All M01-M30 source identities remain fixed; dependency, license, backend or timeout failures are recorded, never substituted',
    'M19-M24 and M28 can use explicit unweighted training only with affirmative prospective authorization; never mislabeled as weighted',
    'M29/M30 backend estimator weight consumption is not independently certified; API weight forwarding does not establish weighted fitting. As for signed KR Stage13, their complete 5-fold OOF may be eligible for Stage23 under the same preapproved PSU-grouping and method-success rule, with this material limitation disclosed',
    'M22/M23/M24/M28 use a documented PSU-disjoint backend validation; wrappers or dependencies may still fail',
    'SVM probability Platt calibration is fitted from disjoint training PSU folds only; no outer validation outcome leakage',
    'Stage13 non-Stage12 parameter grids were prospective KR Stage13 additions, not retroactively claimed Stage12 preregistration',
    'Stage19 RCS basis is the US production transformation, while KR Stage13 originally documented a scale-alignment correction',
    'Stage20 only estimates US I5 development OOF. It does not choose S5, which occurs at Stage23',
    'Scientific declaration and local yes/no are audit records, not a cryptographic identity signature',
]


def require(value, reason):
    if not bool(value):
        raise RuntimeError('STAGE20_STOP: '+str(reason))


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')


def rel(root,path):
    p=Path(path).resolve()
    require(p.is_relative_to(root.resolve()),'Outside project root: '+str(path))
    return p.relative_to(root.resolve()).as_posix()


def loadj(path):
    p=Path(path)
    require(p.is_file(),'Missing JSON: '+str(p))
    value=json.loads(p.read_text(encoding='utf-8-sig'))
    require(isinstance(value,dict),'Not a JSON mapping: '+str(p))
    return value


def savej(path,obj):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False,default=str)
        f.write('\n')


def savecsv(path,frame,gzip=False):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    require(not p.exists(),'Refuse overwrite: '+str(p))
    if gzip:
        frame.to_csv(p,index=False,compression={'method':'gzip','compresslevel':6,'mtime':0},float_format='%.17g')
    else:
        frame.to_csv(p,index=False,encoding='utf-8-sig',float_format='%.17g')


def module_from(path,tag):
    spec=importlib.util.spec_from_file_location(tag,path)
    require(spec is not None and spec.loader is not None,'Cannot import '+str(path))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def get_codes(root):
    code20=root/CODE_BASE/CODE_NAME
    code19=root/CODE_BASE/STAGE19_NAME
    code13=root/CODE_BASE/KR_CODE_NAME
    code12=root/CODE_BASE/S12_NAME
    require(code19.is_file() and sha(code19)==STAGE19_CODE_SHA,'Stage19 signed source hash differs')
    require(code13.is_file() and sha(code13)==KR_CODE_SHA,'Korean Stage13 source hash differs from uploaded reference')
    require(code12.is_file(),'Signed Korean Stage12 source missing')
    a12=loadj(root/'14_Quality_Control_and_Audit/Stage12/Approvals'/S12_RUN/'Stage12_Scientific_Freeze_APPROVED.json')
    require(a12.get('stage12_code_sha256')==sha(code12),'Korean Stage12 signed code changed')
    return {'20':code20,'19':code19,'13':code13,'12':code12}


def stage19_paths(root):
    out=root/US_BASE/S19_RUN
    app=root/'14_Quality_Control_and_Audit/Stage19/Approvals'/S19_RUN
    return out,app


def verify_signoff_light(root,m19):
    out,app=stage19_paths(root)
    require(out.is_dir() and app.is_dir(),'Stage19 run or approval not found')
    a=loadj(app/'Stage19_Scientific_Freeze_APPROVED.json')
    c=loadj(app/'US_Preprocessing_Contract_FROZEN.json')
    manifest=m19.verify_run(root,out,do_live=False)
    require(a.get('status')==m19.STAGE19_STATUS and a.get('run_id')==S19_RUN,'Stage19 signed approval invalid')
    require(a.get('stage19_code_sha256')==sha(root/CODE_BASE/STAGE19_NAME),'Stage19 signed source differs')
    require(a.get('stage19_manifest_sha256')==sha(out/'Stage19_Manifest.json'),'Stage19 signed manifest differs')
    require(a.get('stage19_frozen_contract_sha256')==sha(app/'US_Preprocessing_Contract_FROZEN.json'),
            'Stage19 frozen contract changed')
    require(a.get('stage19_inputs_sha256')==manifest.get('inputs_sha256') and
            a.get('stage19_output_sha256')==manifest.get('outputs_sha256'),'Stage19 I/O chain differs')
    require(c.get('stage20_eligible_for_independent_gate') is True and c.get('stage20_allowed') is False and
            c.get('science_signoff_declared') is True,'Stage19 Stage20 independent gate missing')
    return out,app,a,c,manifest


def verify_upstream(root,full=True,need_data=True):
    codes=get_codes(root)
    m19=module_from(codes['19'],'stage19_frozen_stage20')
    out19,app19,a19,c19,manifest19=verify_signoff_light(root,m19)
    if full:
        capture=io.StringIO()
        with contextlib.redirect_stdout(capture):
            m19.verify_approved(root,out19)
        require('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS]' in capture.getvalue(),
                'Stage19 independent scientific freeze verifier did not pass')
    require(c19.get('frozen_n')==N and c19.get('outer_folds')==5 and c19.get('inner_folds')==3 and
            c19.get('seed')==SEED and c19.get('stage18_approved_run')==S18_RUN,'Stage19 sample and folds contract changed')
    kr13=module_from(codes['13'],'stage13_implementation_stage20')
    kr12=module_from(codes['12'],'stage12_implementation_stage20')
    frozen=root/DATA
    require(frozen.is_file() and sha(frozen)==US_DATA_SHA,'Stage10 signed US development sample changed')
    s18=root/'Stage18_Local_Output'/S18_RUN
    outer_path=s18/'US_CV_Splits_CANDIDATE.csv'
    inner_path=s18/'US_Inner_CV_Splits_CANDIDATE.csv'
    frozen18=loadj(root/'14_Quality_Control_and_Audit/Stage18/Approvals'/S18_RUN/'Survey_Training_Contract_FROZEN.json')
    require(sha(outer_path)==frozen18.get('us_outer_cv_sha256') and
            sha(inner_path)==frozen18.get('us_inner_cv_sha256'),
            'Stage18 scientific frozen PSU fold SHA differs')
    kr12hyper=root/KR_BASE/S12_RUN/'KR_Hyperparameter_Protocol.json'
    a12=loadj(root/'14_Quality_Control_and_Audit/Stage12/Approvals'/S12_RUN/'Stage12_Scientific_Freeze_APPROVED.json')
    require(a12.get('stage12_output_sha256',{}).get(rel(root,kr12hyper))==sha(kr12hyper),
            'Stage12 signed hyperparameter search contract changed')
    grids=kr13.param_grids(loadj(kr12hyper))
    require(set(grids)==set(ID_LIST),'Korean Stage13 prospective search grids incomplete')
    info={'codes':codes,'m19':m19,'kr13':kr13,'kr12':kr12,'grids':grids,
          'frozen':frozen,'outer_path':outer_path,'inner_path':inner_path,
          'stage19_out':out19,'stage19_approval':app19,'stage19':a19,
          'stage19_frozen':c19,'stage19_manifest':manifest19,
          'stage12_hyper':kr12hyper}
    if need_data:
        cols=['period','participant_id','country','data_role','in_common','is_common_I10_measured',
              'survey_psu_key','survey_stratum_key','development_weight','evaluation_weight',Y]+m19.I5
        df=pd.read_parquet(frozen,columns=cols)
        require(len(df)==N and not df[['period','participant_id']].duplicated().any(),
                'Frozen US sample N/keys differ')
        df['period']=df.period.astype(str)
        df['participant_id']=df.participant_id.astype(str)
        for field in ('survey_stratum_key','survey_psu_key'):
            df[field]=df[field].astype(str)
            require(df[field].str.strip().ne('').all() and df[field].ne('nan').all(),
                    'Invalid US survey design: '+field)
        require(set(df.period)=={'2011_2012','2013_2014'} and
                set(df.country.astype(str))=={'NHANES'} and
                set(df.data_role.astype(str))=={'DEVELOPMENT'} and
                df.in_common.astype(bool).all() and df.is_common_I10_measured.astype(bool).all(),
                'Development-only I10 common population differs from signed data')
        require(df[Y].notna().all() and df[Y].isin([0,1]).all() and int(df[Y].sum())==2593,
                'Frozen US development outcome invalid')
        for w in ('development_weight','evaluation_weight'):
            df[w]=pd.to_numeric(df[w],errors='coerce')
            require(np.isfinite(df[w]).all() and df[w].gt(0).all(), 'Weight invalid: '+w)
        df['group_key']=df.period+'::'+df.survey_stratum_key+'::'+df.survey_psu_key
        outer=pd.read_csv(outer_path,dtype={'period':str,'participant_id':str,'group_key':str})
        inner=pd.read_csv(inner_path,dtype={'period':str,'participant_id':str,'group_key':str})
        require(len(outer)==N and len(inner)==N*(K_OUTER-1),'Frozen PSU fold lengths invalid')
        require(not outer[['period','participant_id']].duplicated().any(), 'Duplicate CV IDs')
        d=df.merge(outer[['period','participant_id','group_key','outer_fold']],
                   on=['period','participant_id'],how='left',validate='one_to_one',indicator=True,
                   suffixes=('','_signed'))
        require(d['_merge'].eq('both').all() and d.group_key.eq(d.group_key_signed).all(),
                'Stage18 PSU fold population/group mismatch')
        d=d.drop(columns=['_merge','group_key_signed'])
        require(set(d.outer_fold)==set(range(K_OUTER)) and
                d.groupby('group_key').outer_fold.nunique().eq(1).all(),
                'Frozen outer CV group overlap')
        d=d.sort_values(['period','participant_id'],kind='mergesort').reset_index(drop=True)
        inner['period']=inner.period.astype(str)
        inner['participant_id']=inner.participant_id.astype(str)
        require(set(inner.parent_outer_fold)==set(range(K_OUTER)) and
                set(inner.inner_fold)==set(range(K_INNER)), 'Frozen inner CV indices invalid')
        for parent in range(K_OUTER):
            tr=d.loc[d.outer_fold.ne(parent)]
            sub=inner.loc[inner.parent_outer_fold.eq(parent)]
            require(len(sub)==len(tr) and
                    set(zip(sub.period,sub.participant_id))==set(zip(tr.period,tr.participant_id)),
                    'Inner/outer parent training membership mismatch')
            require(sub.groupby('group_key').inner_fold.nunique().eq(1).all(),
                    'Inner PSU leakage')
        info.update(data=d,inner=inner)
    ledger_file,ledger=verify_supersession(root,full=full)
    info['supersession_ledger']=ledger_file
    info['supersession_manifest']=ledger
    # Explicit participant level IO restricted to frozen development source, no eval labels.
    inputs=[*codes.values(),frozen,outer_path,inner_path,kr12hyper,
           app19/'Stage19_Scientific_Freeze_APPROVED.json',
           app19/'US_Preprocessing_Contract_FROZEN.json',out19/'Stage19_Manifest.json',
           out19/'US_30_Model_Registry.csv',out19/'US_Preprocessing_Contract.json',
           out19/'US_Method_Eligibility_Audit.csv',ledger_file,root/ledger['archived_old_code_relative_path'],
           root/'14_Quality_Control_and_Audit/Stage12/Approvals'/S12_RUN/'Stage12_Scientific_Freeze_APPROVED.json']
    info['input_paths']=list(dict.fromkeys(map(Path,inputs)))
    return info


def verify_supersession(root, full=False):
    """Validate the migration ledger without mutating either historical run."""
    file=root/SUPERSESSION_LEDGER
    a=loadj(file)
    require(a.get('revision_reason')==REVISION_REASON and
            a.get('historical_scores_exposed_before_revision') is True and
            a.get('old_main_run_id')==LEGACY_MAIN_RUN and
            a.get('old_prepare_run_id')==LEGACY_PREP_RUN,
            'Legacy Stage20 cross-country eligibility revision disclosure invalid')
    require(a.get('new_active_code_sha256')==sha(root/CODE_BASE/CODE_NAME)==sha(Path(__file__).resolve()),
            'Supersession ledger is not bound to the installed Stage20 source')
    p=(root/a.get('archived_old_code_relative_path','')).resolve()
    require(p.is_relative_to(root) and p.is_file() and sha(p)==LEGACY_SOURCE_SHA and
            a.get('archived_old_code_sha256')==LEGACY_SOURCE_SHA,
            'Original Stage20 source archival proof invalid')
    historical=a.get('historical_run_files_sha256',{})
    require(set(historical)=={LEGACY_MAIN_RUN, LEGACY_PREP_RUN},
            'Both prior Stage20 runs must be explicitly inventoried')
    for runid, mapping in historical.items():
        old=root/US_BASE/runid
        require(old.is_dir() and len(mapping)>0 and
                all(isinstance(x,str) and isinstance(y,str) for x,y in mapping.items()),
                'Historical run inventory absent: '+runid)
        for fname in ('Stage20_Prospective_Model_Plan.json','Stage20_Execution_Contract.json'):
            path=rel(root,old/fname)
            require(path in mapping and (root/path).is_file() and sha(root/path)==mapping[path],
                    'Prior Stage20 prospective plan/contract changed: '+runid)
        if runid==LEGACY_MAIN_RUN:
            manifest=rel(root,old/'Stage20_Manifest.json')
            require(manifest in mapping and sha(root/manifest)==mapping[manifest],
                    'Prior Stage20 sealed manifest changed')
            for mid in ('M29','M30'):
                status_path=rel(root,old/f'Status_{mid}.json')
                require(status_path in mapping and sha(root/status_path)==mapping[status_path],
                        'Prior AutoML eligibility historical record changed: '+mid)
                record=loadj(root/status_path)
                require(record.get('selection_eligible') is False and
                        record.get('status')=='SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE',
                        'Historical 28/30 result is not honestly disclosed')
        if full:
            observed={rel(root,f):sha(f) for f in old.rglob('*') if f.is_file()}
            require(observed==mapping,'Historical Stage20 run file manifest changed: '+runid)
    return file,a


def kr_stage13_selection_eligible(mid, foldmeta, options, kr13):
    """Match KR Stage13's `eligible` gate, without a US-only AutoML ban.

    This is *not* an assertion that third-party AutoML internally consumed
    training weights. Retain the unverified backend caveat independently.
    """
    modes={r['train_weight_policy'] for r in foldmeta}
    internals={r['internal_split'] for r in foldmeta}
    return bool(internals.isdisjoint({'UNVERIFIED_PSU_GROUPING'}) and
                ('UNWEIGHTED_EXPLICIT' not in modes or options['allow_unweighted']) and
                (mid not in kr13.BACKEND_GROUPED or all(
                    isinstance(r.get('internal_validation_evidence'),dict) and
                    r['internal_validation_evidence'].get('overlap_psu_count')==0 and
                    r['internal_validation_evidence'].get('train_psu_n',0)>0 and
                    r['internal_validation_evidence'].get('validation_psu_n',0)>0
                    for r in foldmeta)))


def make_adapter(info):
    # Never write to or edit the Korean Stage13 script. Only replace its in-memory
    # prepare_transform dispatch so US model fits use the *signed US Stage19*
    # preprocessing implementation rather than unapproved bespoke code.
    kr13=info['kr13'];m19=info['m19']
    def us_preprocessor(mod,mid,train):
        mode=('rcs' if mid=='M04' else
              'native_nan' if mid in {'M12','M13','M14','M15'} else 'linear')
        return m19.FoldwisePreprocessor('I5',mode).fit(train[m19.I5])
    kr13.prepare_transform=us_preprocessor
    return types.SimpleNamespace(SETS={'I5':m19.I5},BINARY=m19.BINARY,
               EDU=m19.EDUCATION,WeightedShrinkageQDA=info['kr12'].WeightedShrinkageQDA)


def weighted_brier(y,p,w):
    y=np.asarray(y,dtype=float);p=np.asarray(p,dtype=float);w=np.asarray(w,dtype=float)
    require(len(y)>0 and len(y)==len(p)==len(w) and
            np.isfinite(y).all() and np.isin(y,[0,1]).all() and
            np.isfinite(p).all() and np.all((p>=0)&(p<=1)) and
            np.isfinite(w).all() and np.all(w>0),'Invalid survey-weighted Brier arguments')
    return float(np.average((y-p)**2,weights=w))


def get_run(root,runid):
    require(runid and RUN_ID_RE.fullmatch(runid), 'An exact Stage20 --run-id is required')
    out=(root/US_BASE/runid).resolve()
    require(out.parent==(root/US_BASE).resolve() and out.is_dir(), 'Unsafe or absent Stage20 run')
    return out


def selected_options(args):
    return {'allow_unweighted':bool(args.allow_unweighted),
            'allow_automl_exploratory':bool(args.allow_automl_exploratory),
            'allow_pytabkit_wrapper':bool(args.allow_pytabkit_wrapper)}


def dependency_report(info):
    kr13=info['kr13'];m19=info['m19']
    reg=pd.read_csv(info['stage19_out']/'US_30_Model_Registry.csv',dtype=str,keep_default_na=False)
    require(reg.method_id.tolist()==ID_LIST, 'Stage19 signed model registry differs from M01-M30')
    report=[]
    for mid in ID_LIST:
        modules=kr13.modules_for(mid)
        statuses={k:bool(kr13.probe(k)) for k in modules}
        name=reg.loc[reg.method_id.eq(mid),'method_name'].iloc[0]
        report.append({'method_id':mid,'official_method_name':name,'required_imports':modules,
                       'dependency_detectable':all(statuses.values()),
                       'module_availability':statuses,
                       'weight_policy_intended':('UNWEIGHTED_EXPLICIT' if mid in kr13.UNWEIGHTED else
                                                 'BACKEND_WEIGHT_API_UNVERIFIED' if mid in kr13.AUTO else
                                                 'WEIGHTED_FIT'),
                       'runtime_status':'DISCOVERY_ONLY_NOT_FIT_CERTIFICATION'})
    return report


def preflight(root):
    info=verify_upstream(root,full=True,need_data=True)
    make_adapter(info)
    print('[PASS] Stage19 signed chain, Stage18 PSU folds, legacy Stage20 revision ledger: verified')
    print('[PASS] Frozen US I5 common cohort:',len(info['data']),'positives:',int(info['data'][Y].sum()))
    print('[PASS] Korean Stage13 source and Stage12 contract SHA-256 pinned, US Stage19 transforms loaded')
    for entry in dependency_report(info):
        print(entry['method_id'],entry['official_method_name'],','.join(entry['required_imports']),
              'DETECTABLE' if entry['dependency_detectable'] else 'MISSING',
              entry['weight_policy_intended'])
    print('[DISCLOSURE] Prior US Stage20 results were observed before this cross-country rule correction')
    print('[PREFLIGHT_ONLY] Package discovery is not license/API/fit validation; no model fitted in new run')


def prepare(root,options):
    info=verify_upstream(root,full=True,need_data=True)
    require((root/CODE_BASE/CODE_NAME).is_file(), 'Stage20 source must be installed in official stages folder')
    require(sha(root/CODE_BASE/CODE_NAME)==sha(Path(__file__).resolve()), 'Stage20 entry source differs from installed official file')
    require(len(list((root/CODE_BASE).glob('Stage 20*.py')))==1,'Stage20 must have one official .py entry')
    methods=dependency_report(info)
    grids=info['grids']
    plan={'stage':STAGE,'run_stage19':S19_RUN,'run_stage18':S18_RUN,
          'stage12_protocol':S12_RUN,'country':'NHANES','information_set':'I5',
          'cohort':'US2011_2014_I10_COMMON_8202','outcome':Y,
          'outer_folds':K_OUTER,'inner_folds':K_INNER,'seed':SEED,
          'score':'EVALUATION_WEIGHTED_OOF_BRIER_FULL_FLOAT64',
          'selection':'STAGE23_ONLY_INDEPENDENT_US_I5_I7_I10',
          'training_weight':'DEVELOPMENT_WEIGHT_MEAN_ONE_IN_PARENT_FIT_FOLD',
          'preprocessing':'STAGE19_SIGNED_FOLDWISE_TRAINING_ONLY; M04_USES_STAGE19_RCS',
          'model_backend':'PINNED_KOREAN_STAGE13_IMPLEMENTATION_WITH_US_STAGE19_PREPROCESSOR_ADAPTER',
          'stage13_source_hash':KR_CODE_SHA,'stage19_source_hash':STAGE19_CODE_SHA,
          'prospective_source_disclosure':'KR Stage13 contains grids added prospectively at KR Stage13, not retrospectively claimed as KR Stage12 grids',
          'backend_internal_weight_limitation':'AutoML sample_weight argument forwarding is NOT equivalent to independent evidence of estimator-internal consumption',
          'eligibility_policy':'EXACT_KR_STAGE13_SUCCESS_AND_PSU_GROUPING_RULE_NO_SPECIAL_AUTOML_EXCLUSION',
          'methodology_revision':REVISION_REASON,
          'pre_revision_scores_already_exposed':True,
          'revision_disclosure':REVISION_DISCLOSURE,
          'supersedes_previous_us_run':LEGACY_MAIN_RUN,
          'supersession_ledger_sha256':sha(info['supersession_ledger']),
          'options':options,
          'models':{m['method_id']:{**m,'grid':grids[m['method_id']]} for m in methods},
          'limitations':REVIEW_LIMITS,'no_evaluation_period_data_access':True,
          'stage20_real_model_fits_before_approval':0,'status':'PREPARED_NOT_APPROVED'}
    out=root/US_BASE/('Stage20_'+stamp())
    require(not out.exists(),'Run exists, stop')
    out.mkdir(parents=True,exist_ok=False)
    os.chmod(out,0o700)
    try:
        savej(out/'Stage20_Prospective_Model_Plan.json',plan)
        signed_inputs={rel(root,p):sha(p) for p in info['input_paths']}
        contract={'stage':STAGE,'run_id':out.name,'source_sha256':sha(root/CODE_BASE/CODE_NAME),
                  'stage19_approved_run':S19_RUN,'stage19_approval_sha256':sha(info['stage19_approval']/'Stage19_Scientific_Freeze_APPROVED.json'),
                  'stage19_frozen_contract_sha256':sha(info['stage19_approval']/'US_Preprocessing_Contract_FROZEN.json'),
                  'stage18_signed_run':S18_RUN,'data_sha256':US_DATA_SHA,
                  'outer_sha256':sha(info['outer_path']),'inner_sha256':sha(info['inner_path']),
                  'plan_sha256':sha(out/'Stage20_Prospective_Model_Plan.json'),
                  'inputs_sha256':signed_inputs,'created_utc':datetime.now(timezone.utc).isoformat(),
                  'model_count':30,'prospective_approval_required':True,
                  'real_model_fits_started':False,
                  'methodology_revision':REVISION_REASON,
                  'supersedes_prior_run_id':LEGACY_MAIN_RUN,
                  'prior_run_scores_exposed':True,
                  'supersession_ledger_sha256':sha(info['supersession_ledger'])}
        savej(out/'Stage20_Execution_Contract.json',contract)
        savej(out/'Stage20_Code_Registry_Record.json',{
            'stage_id':'Stage20','stage_name':'US I5 thirty-algorithm development',
            'run_id':out.name,'code_role':'ACTIVE','entry_relative_path':rel(root,root/CODE_BASE/CODE_NAME),
            'code_sha256':sha(root/CODE_BASE/CODE_NAME),
            'reference_korean_stage13_sha256':KR_CODE_SHA,
            'signed_us_stage19_sha256':STAGE19_CODE_SHA,
            'source_replacement':'REBUILT_STAGE20_REPLACES_20261117_PREVIOUS_RUN_AND_SOURCE',
            'methodology_revision':REVISION_REASON,
            'archived_old_code_relative_path':info['supersession_manifest']['archived_old_code_relative_path'],
            'supersession_ledger_sha256':sha(info['supersession_ledger']),
            'scientific_state':'PROSPECTIVE_METHOD_APPROVAL_PENDING',
            'expected_downstream':'Stage23 after Stage20 audited I5 scores; Stage21 follows for I7',
            'central_registry_note':'This run-scoped provenance record does not silently overwrite any central Stage_Code_Registry',
        })
    except Exception:
        shutil.rmtree(out)
        raise
    print('[PREPARED_NOT_APPROVED] Stage20 prospective 30-method I5 plan created; no models trained')
    print('[RUN_ID]',out.name)
    print('[RUN_DIRECTORY]',out)
    print('[NEXT] Researcher must inspect revised plan and explicitly approve (yes/no) before any NEW-RUN fitting')
    return out


def verify_plan(root,out,require_approval=False,full=False):
    contract=loadj(out/'Stage20_Execution_Contract.json')
    plan=loadj(out/'Stage20_Prospective_Model_Plan.json')
    require(contract.get('run_id')==out.name and contract.get('stage')==STAGE and
            contract.get('source_sha256')==sha(Path(__file__).resolve()),'Code or run contract version changed')
    require(contract.get('plan_sha256')==sha(out/'Stage20_Prospective_Model_Plan.json'),
            'Prospective model plan changed after prepare')
    require(plan.get('status')=='PREPARED_NOT_APPROVED' and plan.get('run_stage19')==S19_RUN and
            plan.get('stage20_real_model_fits_before_approval')==0 and
            list(plan.get('models',{}))==ID_LIST and
            plan.get('eligibility_policy')=='EXACT_KR_STAGE13_SUCCESS_AND_PSU_GROUPING_RULE_NO_SPECIAL_AUTOML_EXCLUSION' and
            plan.get('pre_revision_scores_already_exposed') is True and
            plan.get('supersedes_previous_us_run')==LEGACY_MAIN_RUN and
            contract.get('methodology_revision')==REVISION_REASON and
            contract.get('supersedes_prior_run_id')==LEGACY_MAIN_RUN and
            contract.get('prior_run_scores_exposed') is True, 'Prospective plan/revision disclosure invalid')
    code_record=loadj(out/'Stage20_Code_Registry_Record.json')
    require(code_record.get('run_id')==out.name and code_record.get('code_role')=='ACTIVE' and
            code_record.get('code_sha256')==contract.get('source_sha256') and
            code_record.get('entry_relative_path')==rel(root,root/CODE_BASE/CODE_NAME),
            'Stage20 unique official code registry provenance invalid')
    for name,digest in contract.get('inputs_sha256',{}).items():
        file=(root/name).resolve()
        require(file.is_relative_to(root) and file.is_file() and sha(file)==digest,
                'Signed Stage20 upstream input changed: '+name)
    info=verify_upstream(root,full=full,need_data=False)
    require(contract.get('supersession_ledger_sha256')==sha(info['supersession_ledger'])==plan.get('supersession_ledger_sha256'),
            'Stage20 supersession ledger changed after approval')
    require(contract.get('data_sha256')==sha(info['frozen'])==US_DATA_SHA and
            contract.get('outer_sha256')==sha(info['outer_path']) and
            contract.get('inner_sha256')==sha(info['inner_path']) and
            contract.get('stage19_approval_sha256')==sha(info['stage19_approval']/'Stage19_Scientific_Freeze_APPROVED.json'),
            'Stage20 signed upstream contract changed')
    if require_approval:
        approval=loadj(out/'Stage20_Prospective_Approval.json')
        require(approval.get('status')=='STAGE20_PROSPECTIVE_I5_MODEL_PLAN_APPROVED_WITH_LIMITS' and
                approval.get('run_id')==out.name and
                approval.get('code_sha256')==contract['source_sha256'] and
                approval.get('plan_sha256')==contract['plan_sha256'] and
                approval.get('approval')=='yes' and
                approval.get('not_digital_signature') is True and
                approval.get('prior_run_results_observed_before_revision') is True and
                approval.get('methodology_revision')==REVISION_REASON,
                'Stage20 real training forbidden before yes/no prospective approval')
    return contract,plan


def review_yes_no(label):
    value=input(label+' 输入 yes/no：').strip().lower()
    require(value in ('yes','no'),'Only yes/no accepted')
    return value=='yes'


def approve(root,runid):
    out=get_run(root,runid)
    contract,plan=verify_plan(root,out,full=True)
    path=out/'Stage20_Prospective_Approval.json'
    require(not path.exists(),'Stage20 prospective approval exists, never overwrite')
    print('\nStage20 REBUILD PRETRAIN REVIEW: 8202 US development participants, shared PSU 5+3 folds, 30 fixed methods')
    print('[MANDATORY REVISION DISCLOSURE]',REVISION_DISCLOSURE)
    print('[SELECTION POLICY] M29/M30 may enter Stage23 when Korean Stage13-equivalent eligibility checks pass; internal training-weight verification remains incomplete')
    print('IMPORTANT: Includes explicitly unweighted paths; AutoML unverified internal training weights; missing backends record failure.')
    print('METHOD RESTRICTIONS:',plan['options'])
    print('SIGNED LIMITATIONS:')
    for number,item in enumerate(REVIEW_LIMITS,1):print(number,item)
    accepted=review_yes_no('是否已审阅并接受上述Stage20训练前方案及限制？')
    if not accepted:
        print('[BLOCK] Researcher answered no; no approval generated, no models trained')
        return
    a19=loadj(root/'14_Quality_Control_and_Audit/Stage19/Approvals'/S19_RUN/'Stage19_Scientific_Freeze_APPROVED.json')
    savej(path,{'stage':STAGE,'status':'STAGE20_PROSPECTIVE_I5_MODEL_PLAN_APPROVED_WITH_LIMITS',
                'run_id':runid,'approval':'yes','reviewer_declared_inherited_from_stage19':a19.get('reviewer_declared'),
                'reviewer_confirmation_method':'LOCAL_YES_NO_TERMINAL_DECLARATION',
                'not_digital_signature':True,
                'approved_utc':datetime.now(timezone.utc).isoformat(),
                'code_sha256':contract['source_sha256'],'plan_sha256':contract['plan_sha256'],
                'accepted_limits':REVIEW_LIMITS,'no_real_model_fits_before_this_approval':True,
                'prior_run_results_observed_before_revision':True,
                'methodology_revision':REVISION_REASON})
    print('[PROSPECTIVE_APPROVED_WITH_LIMITS] No candidate trained before this recorded approval')
    print('[NEXT] Run --mode run or --mode resume with exact --run-id')


def get_parent(data,inner,parent):
    tr=data.loc[data.outer_fold.ne(parent)].copy()
    sub=inner.loc[inner.parent_outer_fold.eq(parent),['period','participant_id','inner_fold']]
    require(len(tr)==len(sub) and not sub.duplicated(['period','participant_id']).any(),
            'Parent outer training membership invalid')
    keyed=sub.set_index(['period','participant_id'])['inner_fold']
    index=pd.MultiIndex.from_frame(tr[['period','participant_id']])
    require(index.isin(keyed.index).all(),'Missing inner fold participant')
    labels=keyed.reindex(index).to_numpy(dtype=int)
    require(set(labels)==set(range(K_INNER)),'All three inner folds required')
    return tr,labels


def model_worker(root,runid,mid):
    require(mid in ID_LIST,'Not a registered method')
    out=get_run(root,runid)
    contract,plan=verify_plan(root,out,require_approval=True,full=False)
    info=verify_upstream(root,full=False,need_data=True)
    mod=make_adapter(info)
    kr13=info['kr13']
    require(list(plan['models'][mid]['grid'])==info['grids'][mid],
            'Model grid changed from approved prospective implementation')
    require(plan['models'][mid]['official_method_name']==
            pd.read_csv(info['stage19_out']/'US_30_Model_Registry.csv').set_index('method_id').loc[mid,'method_name'],
            'Model identity changed from Stage19 signed registry')
    require(all(kr13.probe(package) for package in kr13.modules_for(mid)),
            'DEPENDENCY_MISSING: '+','.join(kr13.modules_for(mid)))
    opts=plan['options']
    if mid in kr13.UNWEIGHTED: require(opts['allow_unweighted'],'UNWEIGHTED_NOT_APPROVED')
    if mid in kr13.AUTO: require(opts['allow_automl_exploratory'],'AUTOML_INTERNAL_SPLIT_NOT_APPROVED')
    if mid in kr13.BACKEND_GROUPED and mid not in kr13.AUTO:
        require(opts['allow_pytabkit_wrapper'],'PYTABKIT_WRAPPER_NOT_REVIEWED')
    d=info['data'];inner=info['inner']
    workspace=out/'Method_Work'/mid
    workspace.mkdir(parents=True,exist_ok=True)
    folds=[]
    started=time.monotonic()
    for k in range(K_OUTER):
        part=workspace/f'Outer_{k}_Predictions.csv.gz'
        meta=workspace/f'Outer_{k}_Meta.json'
        if part.exists() and meta.exists():
            record=loadj(meta)
            require(record.get('oof_sha256')==sha(part),'Cached OOF file hash mismatch')
            fold=pd.read_csv(part,dtype={'period':str,'participant_id':str})
            require(len(fold)==int(record['validation_n']) and
                    fold.outer_fold.eq(k).all() and fold.method_id.eq(mid).all(),
                    'Cached partial fold invalid')
            folds.append(fold)
            print(mid,'outer',k,'CACHED_VERIFIED',flush=True)
            continue
        if part.exists() or meta.exists():
            archived=workspace/'_Interrupted'/('outer'+str(k)+'_'+stamp())
            archived.mkdir(parents=True,exist_ok=False)
            for path in (part,meta):
                if path.exists():path.rename(archived/path.name)
            print(mid,'archived incomplete outer fold',k,flush=True)
        train,inner_labels=get_parent(d,inner,k)
        valid=d.loc[d.outer_fold.eq(k)].copy()
        require(len(valid)>0 and set(train.group_key).isdisjoint(set(valid.group_key)),
                'Outer PSU leakage')
        scores=[]
        for idx,params in enumerate(plan['models'][mid]['grid']):
            cand,evidence=kr13.candidate_oof(mod,train,mid,params,inner_labels,
                                             workspace/f'outer{k}_candidate{idx}',opts)
            s=weighted_brier(train[Y],cand,train.evaluation_weight)
            scores.append({'grid_index':idx,'params':params,
                           'weighted_inner_oof_brier':s,
                           'inner_backend_group_evidence':evidence})
        choice=min(scores,key=lambda r:(r['weighted_inner_oof_brier'],r['grid_index']))
        t0=time.monotonic()
        fit=kr13.model_fit(mod,mid,choice['params'],train,workspace/f'outer{k}_refit',opts)
        p=kr13.model_predict(fit,mid,valid,mod)
        fold=pd.DataFrame({'period':valid.period.to_numpy(str),
                  'participant_id':valid.participant_id.to_numpy(str),
                  'outer_fold':k,'method_id':mid,'information_set':'I5','p_oof':p})
        savecsv(part,fold,gzip=True)
        evidence=fit.get('internal_validation_evidence')
        rec={'method_id':mid,'outer_fold':k,'train_n':len(train),'validation_n':len(valid),
             'best_candidate':choice,'all_candidates':scores,
             'oof_sha256':sha(part),'weighted_oof_brier':weighted_brier(valid[Y],p,valid.evaluation_weight),
             'train_weight_policy':fit['weight_policy'],'training_weight_applied':fit['trained_weight_applied'],
             'backend_internal_weight_consumption_verified':fit.get('backend_internal_weight_consumption_verified'),
             'internal_split':fit['internal_split'],'internal_validation_evidence':evidence,
             'weight_implementation_note':fit['weight_implementation_note'],
             'seconds_refit':round(time.monotonic()-t0,4),
             'no_stage20_final_refit':'STAGE24_FINAL_REFIT_REQUIRED'}
        savej(meta,rec)
        folds.append(fold)
        print(mid,'outer',k+1,'/ 5 Brier',f'{rec["weighted_oof_brier"]:.9f}',flush=True)
    oof=pd.concat(folds,ignore_index=True)
    require(len(oof)==N and not oof.duplicated(['period','participant_id']).any(),
            'Incomplete 8202-person OOF')
    merged=d[['period','participant_id',Y,'evaluation_weight','outer_fold']].merge(
        oof,on=['period','participant_id'],validate='one_to_one',indicator=True)
    require(merged['_merge'].eq('both').all() and
            merged.outer_fold_x.eq(merged.outer_fold_y).all(),
            'OOF identities or frozen folds differ')
    score=weighted_brier(merged[Y],merged.p_oof,merged.evaluation_weight)
    op=out/f'OOF_{mid}.csv.gz'
    if op.exists():
        earlier=pd.read_csv(op,dtype={'period':str,'participant_id':str})
        x=oof.sort_values(['period','participant_id']).reset_index(drop=True)
        y=earlier.sort_values(['period','participant_id']).reset_index(drop=True)
        require(x[['period','participant_id','outer_fold','method_id','information_set']].equals(
                y[['period','participant_id','outer_fold','method_id','information_set']]) and
                np.allclose(x.p_oof,y.p_oof,atol=1e-12,rtol=0),
                'Recovered OOF does not match frozen fold results')
    else:
        savecsv(op,oof,gzip=True)
    foldmeta=[loadj(workspace/f'Outer_{k}_Meta.json') for k in range(5)]
    actual_modes=set(r['train_weight_policy'] for r in foldmeta)
    backend_grouped=mid in kr13.BACKEND_GROUPED
    group_ok=not backend_grouped or all(r['internal_validation_evidence'] and
                  r['internal_validation_evidence']['overlap_psu_count']==0 for r in foldmeta)
    # Eligibility parity with Korean Stage13: do not introduce a US-only ban on
    # M29/M30. These backends still have unverified internal weight consumption
    # and that limitation MUST be reported, not confused with eligibility.
    eligible=kr_stage13_selection_eligible(mid,foldmeta,opts,kr13)
    status={'method_id':mid,'official_method_name':plan['models'][mid]['official_method_name'],
        'status':'SUCCEEDED' if eligible else 'SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE',
        'selection_eligible':bool(eligible),'I5_oof_weighted_brier':score,
        'common_n':N,'five_outer_folds':5,'oof_sha256':sha(op),
        'training_weight_modes':sorted(actual_modes),
        'all_folds_weight_argument_submitted':all(r['training_weight_applied'] for r in foldmeta),
        'automl_backend_internal_weight_use_verified':False if mid in kr13.AUTO else None,
        'internal_tuning_policies':sorted({r['internal_split'] for r in foldmeta}),
        'calibration':'SVM_PSU_GROUPED_PLATT' if mid in kr13.SVM else 'NONE_PREDICT_PROBA',
        'backend_group_audit':'GROUP_DISJOINT_RECORDED' if backend_grouped else 'NOT_APPLICABLE',
        'algorithm_substitution':False,'evaluation_outcomes_accessed':False,
        'selection_eligibility_basis':'KR_STAGE13_SUCCESS_AND_PSU_GROUPING_SAME_RULE',
        'automl_internal_weights_unverified_limitation':mid in kr13.AUTO,
        'selection_rule_revision':REVISION_REASON,
        'training_elapsed_seconds':round(time.monotonic()-started,3)}
    savej(out/f'Status_{mid}.json',status)
    print(mid,status['status'],'I5_WEIGHTED_OOF_BRIER',f'{score:.12g}',flush=True)


def process_one(root,out,mid,timeout):
    import subprocess,signal
    path=out/f'Status_{mid}.json'
    if path.exists():
        old=loadj(path)
        if old.get('status') in VALID_SUCCESS:
            op=out/f'OOF_{mid}.csv.gz'
            require(op.is_file() and sha(op)==old.get('oof_sha256'),'Previously successful OOF hash changed')
            print(mid,'VERIFIED_CACHED',flush=True)
        else:
            print(mid,'RECORDED_FAILURE_PRESERVED',flush=True)
        return
    logfile=out/f'Worker_{mid}.log'
    command=[sys.executable,str(root/CODE_BASE/CODE_NAME),'--mode','worker',
             '--project-root',str(root),'--run-id',out.name,'--method-id',mid]
    env=os.environ.copy()
    env.update({'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1',
                'VECLIB_MAXIMUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1',
                'TOKENIZERS_PARALLELISM':'false'})
    started=time.monotonic()
    print(mid,'START',flush=True)
    with logfile.open('a',encoding='utf-8') as f:
        proc=subprocess.Popen(command,cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT,
                              start_new_session=os.name=='posix')
        try:
            rc=proc.wait(timeout=timeout)
            timedout=False
        except subprocess.TimeoutExpired:
            if os.name=='posix':os.killpg(proc.pid,signal.SIGKILL)
            else:proc.kill()
            proc.wait()
            rc=None;timedout=True
    if rc==0 and path.is_file():
        print(mid,loadj(path)['status'],flush=True)
        return
    tail=''
    try:tail='\n'.join(logfile.read_text(encoding='utf-8')[-5000:].splitlines()[-16:])[-2000:]
    except OSError:pass
    failure='TIMEOUT' if timedout else 'WORKER_FAILED'
    for recognized in ('DEPENDENCY_MISSING','UNWEIGHTED_NOT_APPROVED',
                        'AUTOML_INTERNAL_SPLIT_NOT_APPROVED','PYTABKIT_WRAPPER_NOT_REVIEWED'):
        if recognized in tail:failure=recognized;break
    contract=loadj(out/'Stage20_Prospective_Model_Plan.json')
    savej(path,{'method_id':mid,'official_method_name':contract['models'][mid]['official_method_name'],
                'status':failure,'selection_eligible':False,
                'I5_oof_weighted_brier':None,'reason':tail,
                'worker_return_code':rc,'duration_sec':round(time.monotonic()-started,2),
                'evaluation_outcomes_accessed':False})
    print(mid,failure,'see',logfile,flush=True)


def seal(root,out):
    require(not (out/'Stage20_Manifest.json').exists(),'Stage20 run already sealed')
    rows=[loadj(out/f'Status_{mid}.json') for mid in ID_LIST]
    status_frame=pd.DataFrame([{k:r.get(k) for k in
        ['method_id','official_method_name','status','selection_eligible','I5_oof_weighted_brier',
         'reason','worker_return_code','duration_sec']} for r in rows])
    savecsv(out/'US_I5_Thirty_Model_Status.csv',status_frame)
    eligible=[r for r in rows if r.get('selection_eligible')]
    if eligible:
        score_frame=pd.DataFrame([{'method_id':r['method_id'],
                                   'I5_oof_weighted_brier':r['I5_oof_weighted_brier'],
                                   'not_champion_selection':True} for r in eligible])
        savecsv(out/'US_I5_Eligible_Development_OOF_Scores_FOR_STAGE23_ONLY.csv',score_frame)
    successes=[r for r in rows if r.get('status') in VALID_SUCCESS]
    # Stage20 official I5×30 deliverables: long-format actual OOF (only fully
    # successful methods) and an all-30 score/status table. Failures contribute
    # no invented probabilities or Brier scores.
    oof_columns=['period','participant_id','outer_fold','method_id','information_set','p_oof']
    frames=[pd.read_csv(out/f"OOF_{r['method_id']}.csv.gz",
                        dtype={'period':str,'participant_id':str})
            for r in successes]
    combined=(pd.concat(frames,ignore_index=True) if frames else pd.DataFrame(columns=oof_columns))
    require(len(combined)==len(successes)*N and
            list(combined.columns)==oof_columns,'Combined OOF schema/length invalid')
    savecsv(out/'US_I5_30_OOF.csv.gz',combined,gzip=True)
    scores=pd.DataFrame([{'method_id':r['method_id'],
                         'official_method_name':r['official_method_name'],
                         'status':r['status'],
                         'selection_eligible':bool(r.get('selection_eligible',False)),
                         'weighted_oof_brier':r.get('I5_oof_weighted_brier'),
                         'is_champion_decision':False} for r in rows])
    savecsv(out/'US_I5_30_Method_Scores.csv',scores)
    gate={'stage':STAGE,'run_id':out.name,'registered_methods':30,'accounted_method_tasks':30,
          'real_oof_complete_methods':len(successes),
          'eligible_i5_development_oof_methods':len(eligible),
          'failed_tasks':30-len(successes),
          'status_counts':dict(Counter(r['status'] for r in rows)),
          'I5_champion_selected':False,'S5_selection_stage':'Stage23',
          'us_evaluation_labels_accessed':False,
          'science_state':'I5_EXECUTION_AUDIT_PENDING_RESEARCHER_REVIEW',
          'methodology_revision':REVISION_REASON,
          'supersedes_prior_run_id':LEGACY_MAIN_RUN,
          'historic_scores_exposed_before_revision':True,
          'eligibility_policy':'KR_STAGE13_SAME_SUCCESS_AND_GROUPING_RULE',
          'limitations':REVIEW_LIMITS}
    savej(out/'Stage20_Scientific_Gate.json',gate)
    outputs={rel(root,p):sha(p) for p in sorted(out.rglob('*')) if p.is_file() and p.name!='Stage20_Manifest.json'}
    contract=loadj(out/'Stage20_Execution_Contract.json')
    manifest={'stage':STAGE,'run_id':out.name,'protocol_date':'2026-11-16',
              'stage19_signed_run':S19_RUN,'code_sha256':sha(root/CODE_BASE/CODE_NAME),
              'execution_contract_sha256':sha(out/'Stage20_Execution_Contract.json'),
              'plan_sha256':contract['plan_sha256'],
              'inputs_sha256':contract['inputs_sha256'],'outputs_sha256':outputs,
              'created_utc':datetime.now(timezone.utc).isoformat(),
              'country':'NHANES','information_set':'I5','frozen_n':N,
              'us_evaluation_labels_accessed':False,'status':'SEALED_NOT_SCIENTIFIC_APPROVED',
              'methodology_revision':REVISION_REASON,
              'supersedes_prior_run_id':LEGACY_MAIN_RUN,
              'supersession_ledger_sha256':sha(root/SUPERSESSION_LEDGER)}
    savej(out/'Stage20_Manifest.json',manifest)
    print('[STAGE20_RUN_COMPLETE] 30/30 statuses | success:',len(successes),
          '| eligible:',len(eligible),'| failures:',30-len(successes),flush=True)
    print('[OUTPUT]',out,flush=True)
    print('[BLOCK] Audit and scientific freeze required before Stage23 uses US I5 OOF',flush=True)


def execute(root,runid,timeout,max_new):
    require(60<=timeout<=172800,'Per-method timeout should be 60..172800 seconds')
    out=get_run(root,runid)
    verify_plan(root,out,require_approval=True,full=False)
    require(not (out/'Stage20_Manifest.json').exists(),'Stage20 already sealed; use --mode audit')
    done=0
    for mid in ID_LIST:
        if not (out/f'Status_{mid}.json').exists():
            if max_new is not None and done>=max_new:
                print('[PAUSED] Completed',done,'new methods in this invocation. Resume same run-id.')
                return
            done+=1
        process_one(root,out,mid,timeout)
    seal(root,out)


def audit(root,runid,full=True):
    out=get_run(root,runid)
    manifest=loadj(out/'Stage20_Manifest.json')
    gate=loadj(out/'Stage20_Scientific_Gate.json')
    contract,plan=verify_plan(root,out,require_approval=True,full=full)
    require(manifest.get('run_id')==runid and manifest.get('stage')==STAGE and
            manifest.get('code_sha256')==sha(Path(__file__).resolve()) and
            manifest.get('execution_contract_sha256')==sha(out/'Stage20_Execution_Contract.json') and
            manifest.get('methodology_revision')==REVISION_REASON and
            manifest.get('supersedes_prior_run_id')==LEGACY_MAIN_RUN and
            manifest.get('supersession_ledger_sha256')==sha(root/SUPERSESSION_LEDGER),
            'Stage20 run/code lineage differs')
    require(manifest.get('inputs_sha256')==contract.get('inputs_sha256'),
            'Stage20 signed input provenance differs')
    for path,digest in manifest.get('outputs_sha256',{}).items():
        p=(root/path).resolve()
        require(p.is_relative_to(root) and p.is_file() and sha(p)==digest,
                'Stage20 output changed: '+path)
    actual={rel(root,p) for p in out.rglob('*') if p.is_file() and p.name!='Stage20_Manifest.json'}
    require(actual==set(manifest.get('outputs_sha256',{})),
            'Unregistered files added or removed after Stage20 sealing')
    info=verify_upstream(root,full=False,need_data=True)
    d=info['data'];inner=info['inner']
    rows=[loadj(out/f'Status_{mid}.json') for mid in ID_LIST]
    allkeys=set(zip(d.period,d.participant_id))
    combined=pd.read_csv(out/'US_I5_30_OOF.csv.gz',
                         dtype={'period':str,'participant_id':str})
    score_table=pd.read_csv(out/'US_I5_30_Method_Scores.csv',dtype={'method_id':str})
    require(score_table.method_id.tolist()==ID_LIST and len(combined)%N==0 and
            combined.columns.tolist()==['period','participant_id','outer_fold',
                                        'method_id','information_set','p_oof'],
            'Stage20 official OOF/score deliverables invalid')
    successful=0;eligible=0
    for mid,r in zip(ID_LIST,rows):
        require(r.get('method_id')==mid and
                r.get('official_method_name')==plan['models'][mid]['official_method_name'],
                'Algorithm identity mismatch: '+mid)
        if r.get('status') not in VALID_SUCCESS:
            require(r.get('I5_oof_weighted_brier') is None and r.get('selection_eligible') is False,
                    'Failed method fabricated score: '+mid)
            continue
        successful+=1;eligible+=int(bool(r.get('selection_eligible')))
        op=out/f'OOF_{mid}.csv.gz'
        require(op.is_file() and sha(op)==r.get('oof_sha256'),'OOF output modified: '+mid)
        oof=pd.read_csv(op,dtype={'period':str,'participant_id':str})
        require(len(oof)==N and not oof[['period','participant_id']].duplicated().any() and
                set(zip(oof.period,oof.participant_id))==allkeys and
                oof.method_id.eq(mid).all() and oof.information_set.eq('I5').all(),
                'OOF coverage/identity invalid '+mid)
        merged=d[['period','participant_id',Y,'evaluation_weight','outer_fold']].merge(
            oof,on=['period','participant_id'],validate='one_to_one',indicator=True)
        require(merged['_merge'].eq('both').all() and merged.outer_fold_x.eq(merged.outer_fold_y).all(),
                'OOF outer fold changed '+mid)
        expected=weighted_brier(merged[Y],merged.p_oof,merged.evaluation_weight)
        require(abs(expected-r['I5_oof_weighted_brier'])<1e-12,
                'OOF weighted score not reproducible '+mid)
        assembled=combined.loc[combined.method_id.eq(mid)]
        require(len(assembled)==N and
                not assembled[['period','participant_id']].duplicated().any(),
                'Long-format US_I5_30_OOF incomplete for '+mid)
        assembled=assembled.sort_values(['period','participant_id']).reset_index(drop=True)
        baseline=oof.sort_values(['period','participant_id']).reset_index(drop=True)
        require(assembled[['period','participant_id','outer_fold','method_id','information_set']].equals(
                baseline[['period','participant_id','outer_fold','method_id','information_set']]) and
                np.allclose(assembled.p_oof,baseline.p_oof,rtol=0,atol=1e-12),
                'Long-format OOF not identical to individual OOF '+mid)
        row=score_table.loc[score_table.method_id.eq(mid)]
        require(len(row)==1 and abs(float(row.weighted_oof_brier.iloc[0])-expected)<1e-12 and
                bool(row.selection_eligible.iloc[0])==bool(r['selection_eligible']),
                'All-30 score table differs '+mid)
        records=[loadj(out/'Method_Work'/mid/f'Outer_{k}_Meta.json') for k in range(K_OUTER)]
        scientific_eligibility=kr_stage13_selection_eligible(mid,records,plan['options'],info['kr13'])
        require(bool(r.get('selection_eligible'))==scientific_eligibility and
                r.get('status')==('SUCCEEDED' if scientific_eligibility else
                                 'SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE') and
                r.get('selection_eligibility_basis')=='KR_STAGE13_SUCCESS_AND_PSU_GROUPING_SAME_RULE' and
                r.get('automl_internal_weights_unverified_limitation')==(mid in info['kr13'].AUTO),
                'Independently recomputed KR-consistent eligibility differs: '+mid)
        for k in range(K_OUTER):
            path=out/'Method_Work'/mid/f'Outer_{k}_Predictions.csv.gz'
            meta=loadj(out/'Method_Work'/mid/f'Outer_{k}_Meta.json')
            require(sha(path)==meta['oof_sha256'] and
                    meta['train_n']+meta['validation_n']==N and
                    meta['outer_fold']==k,'Fold metadata or hash mismatch '+mid)
            tr,labels=get_parent(d,inner,k)
            require(len(meta.get('all_candidates',[]))==len(plan['models'][mid]['grid']),
                    'Inner search candidates incomplete '+mid)
            for ix,candidate in enumerate(meta['all_candidates']):
                require(candidate.get('grid_index')==ix and
                        candidate.get('params')==plan['models'][mid]['grid'][ix] and
                        math.isfinite(candidate.get('weighted_inner_oof_brier',math.nan)),
                        'Inner candidate grid or score changed '+mid)
            chosen=min(meta['all_candidates'],
                       key=lambda c:(c['weighted_inner_oof_brier'],c['grid_index']))
            require(chosen==meta['best_candidate'],'Inner OOF selected grid changed '+mid)
            folded=pd.read_csv(path,dtype={'period':str,'participant_id':str})
            matching=oof.loc[oof.outer_fold.eq(k)]
            folded=folded.sort_values(['period','participant_id']).reset_index(drop=True)
            matching=matching.sort_values(['period','participant_id']).reset_index(drop=True)
            require(len(folded)==len(matching)==meta['validation_n'] and
                    folded[['period','participant_id','outer_fold','method_id','information_set']].equals(
                        matching[['period','participant_id','outer_fold','method_id','information_set']]) and
                    np.allclose(folded.p_oof,matching.p_oof,rtol=0,atol=1e-12),
                    'Signed outer fold artifact differs from combined OOF '+mid)
            if mid in info['kr13'].BACKEND_GROUPED:
                evidence=meta.get('internal_validation_evidence')
                require(isinstance(evidence,dict) and evidence.get('overlap_psu_count')==0,
                        'Backend split has PSU leakage '+mid)
                _,_,expected_e=info['kr13'].prospective_backend_psu_holdout(tr)
                require(evidence==expected_e,'Backend group hash mismatch '+mid)
                for cand in meta.get('all_candidates',[]):
                    proofs=cand['inner_backend_group_evidence']
                    require(len(proofs)==3,'Backend inner split proof missing '+mid)
                    for ik,item in enumerate(proofs):
                        sub=tr.iloc[np.flatnonzero(labels!=ik)]
                        _,_,expected_i=info['kr13'].prospective_backend_psu_holdout(sub)
                        require(item.get('inner_validation_fold')==ik and
                                item.get('backend_group_evidence')==expected_i,
                                'Backend inner split proof mismatch '+mid)
    require(len(combined)==successful*N and
            set(combined.method_id.astype(str))=={r['method_id'] for r in rows if r.get('status') in VALID_SUCCESS},
            'Combined OOF unexpectedly contains missing/failed methods')
    for row in rows:
        if row.get('status') not in VALID_SUCCESS:
            scores=score_table.loc[score_table.method_id.eq(row['method_id'])]
            require(len(scores)==1 and pd.isna(scores.weighted_oof_brier.iloc[0]) and
                    not bool(scores.selection_eligible.iloc[0]),
                    'Failed method cannot have a fabricated score: '+row['method_id'])
    require(gate.get('accounted_method_tasks')==30 and
            gate.get('real_oof_complete_methods')==successful and
            gate.get('eligible_i5_development_oof_methods')==eligible and
            gate.get('I5_champion_selected') is False and
            gate.get('us_evaluation_labels_accessed') is False and
            gate.get('methodology_revision')==REVISION_REASON and
            gate.get('historic_scores_exposed_before_revision') is True and
            gate.get('eligibility_policy')=='KR_STAGE13_SAME_SUCCESS_AND_GROUPING_RULE',
            'Scientific gate counts or scope differ')
    print('[STAGE20_INDEPENDENT_AUDIT_PASS]',runid)
    print('[REAL_5FOLD_COMPLETE]',successful,'| ELIGIBLE_FOR_STAGE23:',eligible,
          '| FAILED:',30-successful)
    return out,manifest,gate


def freeze(root,runid):
    out,manifest,gate=audit(root,runid,full=True)
    require(gate['eligible_i5_development_oof_methods']>0,
            'No eligible completed I5 candidate; cannot scientifically freeze')
    dest=root/APPROVAL_BASE/runid/'Stage20_Scientific_Freeze_APPROVED.json'
    require(not dest.exists(),'Stage20 freeze already exists, do not overwrite')
    print('REBUILT AFTER PREVIOUS US RUN RESULTS OBSERVED:',REVISION_DISCLOSURE)
    print('Stage20 review: completed:',gate['real_oof_complete_methods'],
          '| eligible:',gate['eligible_i5_development_oof_methods'],
          '| failures:',gate['failed_tasks'])
    for number,item in enumerate(REVIEW_LIMITS,1):print(number,item)
    if not review_yes_no('是否接受本次30项方法执行结果、失败记录及限制并科学冻结？'):
        print('[BLOCK] Reviewer answered no; no scientific freeze created')
        return
    previous=loadj(out/'Stage20_Prospective_Approval.json')
    savej(dest,{'stage':STAGE,'run_id':runid,
                'status':'STAGE20_US_I5_30_METHOD_TASKS_AUDITED_WITH_LIMITS_PASS',
                'approval':'yes','reviewer_confirmation_method':'LOCAL_YES_NO_TERMINAL_DECLARATION',
                'reviewer_declared_inherited_from_stage19':previous.get('reviewer_declared_inherited_from_stage19'),
                'approved_utc':datetime.now(timezone.utc).isoformat(),
                'manifest_sha256':sha(out/'Stage20_Manifest.json'),
                'code_sha256':sha(root/CODE_BASE/CODE_NAME),
                'eligible_method_count':gate['eligible_i5_development_oof_methods'],
                'real_oof_complete_count':gate['real_oof_complete_methods'],
                'accepted_limits':REVIEW_LIMITS,'not_digital_signature':True,
                'methodology_revision':REVISION_REASON,
                'prior_run_scores_exposed':True,
                'supersession_ledger_sha256':sha(root/SUPERSESSION_LEDGER)})
    print('[STAGE20_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS] Reviewer declared yes')
    print('[APPROVAL]',dest)
    print('[NEXT] Run --mode verify-approved before any downstream use')


def verify_approved(root,runid):
    out,manifest,gate=audit(root,runid,full=True)
    p=root/APPROVAL_BASE/runid/'Stage20_Scientific_Freeze_APPROVED.json'
    a=loadj(p)
    require(a.get('status')=='STAGE20_US_I5_30_METHOD_TASKS_AUDITED_WITH_LIMITS_PASS' and
            a.get('run_id')==runid and a.get('approval')=='yes' and
            a.get('manifest_sha256')==sha(out/'Stage20_Manifest.json') and
            a.get('code_sha256')==sha(root/CODE_BASE/CODE_NAME) and
            a.get('eligible_method_count')==gate['eligible_i5_development_oof_methods'] and
            a.get('real_oof_complete_count')==gate['real_oof_complete_methods'] and
            a.get('accepted_limits')==REVIEW_LIMITS and a.get('not_digital_signature') is True and
            a.get('methodology_revision')==REVISION_REASON and
            a.get('prior_run_scores_exposed') is True and
            a.get('supersession_ledger_sha256')==sha(root/SUPERSESSION_LEDGER),
            'Stage20 scientific freeze record altered or incomplete')
    print('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS] Stage20 US I5 models audited and frozen')
    print('[NEXT] Stage21 US I7; US S5 selection reserved for Stage23')


class Stage20Tests(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(len(ID_LIST),30)
        self.assertEqual(ID_LIST[0],'M01')
        self.assertEqual(ID_LIST[-1],'M30')
    def test_sample_and_folds_contract(self):
        self.assertEqual((N,K_OUTER,K_INNER,SEED),(8202,5,3,20261116))
    def test_reject_invalid_brier(self):
        with self.assertRaises(RuntimeError):weighted_brier([0,1],[.5,1.1],[1,2])
    def test_weighted_brier(self):
        expected=(1*(0-.2)**2+3*(1-.8)**2)/4
        self.assertAlmostEqual(weighted_brier([0,1],[.2,.8],[1,3]),expected,14)
    def test_reject_negative_weight(self):
        with self.assertRaises(RuntimeError):weighted_brier([0,1],[.3,.7],[1,-2])
    def test_reject_unknown_run(self):
        with self.assertRaises(RuntimeError):get_run(Path('/tmp'),'Stage20_bad')
    def test_label_scope(self):
        self.assertEqual(Y,'Y_HbA1c_ge_5p7_candidate')
    def test_reviewer_no_means_block(self):
        from unittest.mock import patch
        with patch('builtins.input',return_value='no'):
            self.assertFalse(review_yes_no('test'))
    def test_reviewer_yes(self):
        from unittest.mock import patch
        with patch('builtins.input',return_value='yes'):
            self.assertTrue(review_yes_no('test'))
    def test_illegal_review(self):
        from unittest.mock import patch
        with patch('builtins.input',return_value='maybe'):
            with self.assertRaises(RuntimeError):review_yes_no('test')
    def test_parent_folds(self):
        df=pd.DataFrame({'period':['2011_2012']*6,'participant_id':[str(i) for i in range(6)],
                         'outer_fold':[0,0,1,1,2,2]})
        inner=pd.DataFrame({'period':['2011_2012']*4,'participant_id':['2','3','4','5'],
                            'parent_outer_fold':[0]*4,'inner_fold':[0,1,2,0]})
        tr,ids=get_parent(df,inner,0)
        self.assertEqual(len(tr),4)
        self.assertEqual(set(ids),{0,1,2})
    def test_fold_sha(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.json'
            savej(p,{'n':1})
            first=sha(p)
            p.write_text('{"n":2}',encoding='utf-8')
            self.assertNotEqual(first,sha(p))
    def test_no_posthoc_alternative(self):
        self.assertIn('Stage23',REVIEW_LIMITS[10])
    def test_models_fixed(self):
        self.assertTrue(all(re.fullmatch('M\\d{2}',x) for x in ID_LIST))


    def test_kr_auto_eligible_with_grouped_psu_even_when_internal_weight_unverified(self):
        module=types.SimpleNamespace(BACKEND_GROUPED={'M29','M30'},AUTO={'M29','M30'})
        meta=[{'train_weight_policy':'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED',
               'internal_split':'GROUPED_PSU_EXPLICIT_TUNING_DATA',
               'backend_internal_weight_consumption_verified':False,
               'internal_validation_evidence':{'overlap_psu_count':0,
                                                'train_psu_n':10,'validation_psu_n':3}}
              for _ in range(5)]
        opts={'allow_unweighted':True,'allow_automl_exploratory':True}
        self.assertTrue(kr_stage13_selection_eligible('M29',meta,opts,module))
        self.assertTrue(kr_stage13_selection_eligible('M30',meta,opts,module))

    def test_backend_psu_overlap_blocks_kr_auto(self):
        module=types.SimpleNamespace(BACKEND_GROUPED={'M29'},AUTO={'M29'})
        meta=[{'train_weight_policy':'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED',
               'internal_split':'GROUPED_PSU_EXPLICIT_TUNING_DATA',
               'internal_validation_evidence':{'overlap_psu_count':1,
                                                'train_psu_n':10,'validation_psu_n':3}}]
        self.assertFalse(kr_stage13_selection_eligible('M29',meta,{},module))

    def test_kr_unweighted_requires_approved_option(self):
        module=types.SimpleNamespace(BACKEND_GROUPED=set(),AUTO=set())
        meta=[{'train_weight_policy':'UNWEIGHTED_EXPLICIT',
               'internal_split':'NONE','internal_validation_evidence':None}]
        self.assertFalse(kr_stage13_selection_eligible('M19',meta,{'allow_unweighted':False},module))
        self.assertTrue(kr_stage13_selection_eligible('M19',meta,{'allow_unweighted':True},module))

    def test_revision_discloses_prior_us_results(self):
        self.assertEqual(LEGACY_MAIN_RUN,'Stage20_20261117T163347_752234Z')
        self.assertIn('observed',REVISION_DISCLOSURE)
        self.assertIn('M29/M30',REVISION_DISCLOSURE)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--mode',required=True,
                    choices=['selftest','preflight','prepare','approve','run','resume',
                             'worker','audit','freeze','verify-approved'])
    ap.add_argument('--project-root',type=Path,default=Path('.'))
    ap.add_argument('--run-id',default=None)
    ap.add_argument('--method-id',default=None)
    ap.add_argument('--allow-unweighted',action='store_true')
    ap.add_argument('--allow-automl-exploratory',action='store_true')
    ap.add_argument('--allow-pytabkit-wrapper',action='store_true')
    ap.add_argument('--per-method-timeout',type=int,default=14400)
    ap.add_argument('--max-new-methods',type=int,default=None)
    args=ap.parse_args()
    if args.mode=='selftest':
        tests=unittest.defaultTestLoader.loadTestsFromTestCase(Stage20Tests)
        result=unittest.TextTestRunner(verbosity=2).run(tests)
        if result.wasSuccessful():
            print('[PASS] Stage20 internal tests:',result.testsRun,'(software only)')
            return 0
        return 2
    root=args.project_root.expanduser().resolve()
    require((root/CODE_BASE).is_dir() and (root/'02_Raw_Data_READ_ONLY').is_dir(),
            'Use the actual research project root')
    if args.mode=='preflight':preflight(root);return 0
    if args.mode=='prepare':prepare(root,selected_options(args));return 0
    require(args.run_id is not None,'Specify exact Stage20 --run-id')
    if args.mode=='approve':approve(root,args.run_id);return 0
    if args.mode=='worker':model_worker(root,args.run_id,args.method_id);return 0
    if args.mode in ('run','resume'):
        if args.max_new_methods is not None:
            require(1<=args.max_new_methods<=30,'--max-new-methods 1..30')
        execute(root,args.run_id,args.per_method_timeout,args.max_new_methods)
        return 0
    if args.mode=='audit':audit(root,args.run_id,full=True);return 0
    if args.mode=='freeze':freeze(root,args.run_id);return 0
    verify_approved(root,args.run_id)
    return 0

if __name__=='__main__':
    try:
        sys.exit(main())
    except (RuntimeError,ValueError,KeyError,TypeError,ImportError,FileNotFoundError,
            PermissionError,json.JSONDecodeError,OSError) as exc:
        print('[FAIL] Stage20:',exc,file=sys.stderr,flush=True)
        sys.exit(2)
