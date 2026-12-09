#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage23 | NHANES 2011-2014 I5/I7/I10 independent numerical champion selection.

ONLY signed Stage20/21/22 development-OOF is used. No model refitting, no future
NHANES/KNHANES target outcomes. Workflow: selftest -> preflight -> prepare ->
approve (local yes/no) -> run -> audit -> freeze (yes/no) -> verify-approved.

Important: stratified PSU re-selection of FIXED OOF predictions measures
CONDITIONAL selection stability. It is NOT repeated nested-CV model refitting;
this limitation is explicit in all outputs and the approval contract.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
import math
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

STAGE = 'Stage23'
NAME = 'Stage 23_US_Independent_Selection_and_PSU_Stability.py'
CODE_BASE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
US_BASE = Path('05_Modeling_and_Validation/02_US_Experiments')
APPROVAL_BASE = Path('14_Quality_Control_and_Audit/Stage23/Approvals')
PARENTS = {
    'I5': ('Stage20', 'Stage20_20261118T034108_198521Z',
           'Stage 20_US_I5_30_Algorithm_Development.py',
           'bd52438340d56cc613c99f1565f14ebbfd8045edd03b0bac1dc67ca0fc524b79'),
    'I7': ('Stage21', 'Stage21_20261118T065545_020369Z',
           'Stage 21_US_I7_30_Algorithm_Development.py',
           '867b495a36d88545e22cc81a70909bbf4138a2776663d5a05814668189d301be'),
    'I10': ('Stage22', 'Stage22_20261118T085530_322726Z',
            'Stage 22_US_I10_30_Algorithm_Development.py',
            '11c57ecb5b445ecef3c63ba67cb6764c361379701003180058375d3106023eed'),
}
SETS = ('I5', 'I7', 'I10')
METHODS = tuple(f'M{i:02d}' for i in range(1, 31))
Y = 'Y_HbA1c_ge_5p7_candidate'
N = 8202
SEED = 20261116 + 23
B = 1000
TIE_EPS = 1e-12
RUN_RE = re.compile(r'^Stage23_\d{8}T\d{6}_\d{6}Z$')
OOF_COLUMNS = ('period','participant_id','outer_fold','method_id','information_set','p_oof')
SUCCESS = ('SUCCEEDED','SUCCEEDED_EXPLORATORY_NOT_SELECTION_ELIGIBLE')
POLICY = {
    'method': 'MIN_FULL_PRECISION_SURVEY_WEIGHTED_OUTER_OOF_BRIER',
    'tie_epsilon_abs': TIE_EPS,
    'tie_interpretation': 'NUMERICAL_ONLY_NOT_STATISTICAL_EQUIVALENCE',
    'tie_calibration_quality': 'ABS_SURVEY_WEIGHTED_CALIBRATION_IN_THE_LARGE_MEAN_Y_MINUS_P',
    'tie_resolution': 'WITHIN_1E-12_OF_BEST_FIRST_CALIBRATION_QUALITY_THEN_ASC_METHOD_ID',
    'no_min_improvement_gate': True,
    'no_training_weight_preference': True,
    'no_complexity_preference': True,
    'strata_definition': 'period::survey_stratum_key',
    'psu_definition': 'period::survey_stratum_key::survey_psu_key',
    'resampling': 'WITHIN_STRATUM_PSU_WITH_REPLACEMENT_ORIGINAL_PSU_COUNT',
    'resampling_repeats': B,
    'resampling_seed': SEED,
    'stability_scope': 'FIXED_OOF_CONDITIONAL_PSU_RESAMPLE_NOT_REPEATED_MODEL_DEVELOPMENT',
    'winner_never_overridden_by_stability': True,
    'common_cohort_n': N,
    'development_periods': ['2011_2012','2013_2014'],
    'external_target_labels_accessed': False,
}
LIMITS = [
    'Only signed NHANES2011-2014 development cohort N=8202, legal evaluation weights, and Stage20-22 approved OOF and eligibility are used.',
    'I5/I7/I10 each select one champion from its own 30 registered candidates; no combined 90-method championship.',
    'Selection minimizes full precision weighted OOF Brier; absolute difference <=1e-12 is a numerical tie, not equivalence.',
    'The outline does not numerically define tie calibration quality. Stage23 fixes it as absolute weighted calibration-in-the-large, then ascending M-ID, in this approval contract BEFORE selection.',
    'No model complexity, weight support, significance threshold, or delta_MC=0.005 selection gate overrides the frozen eligibility rule.',
    'M19-M24/M28 explicit unweighted fit and M29/M30 unverified internal AutoML weight consumption remain limitations; no unilateral disqualification.',
    'PSU resampling of the already fitted five-fold OOF is conditional FIXED-OOF stability, NOT full repeated nested model development; future publication must label it correctly.',
    'Bootstrap resampling is within frozen survey cycle+stratum, at whole-PSU level; identical replicates are used for I5/I7/I10.',
    'Champion-runner-up Brier gap, rank variability, winner frequency and conditional training-weight sensitivity are descriptive, not proof of superiority.',
    'No US 2015-2023 validation outcomes, KR2024 outcomes, I9 results, or Stage24 model refit are accessed by Stage23.',
    'Stage20 cross-country AutoML eligibility correction was made after old I5 outputs were observed; no retrospective preregistration or blinding claim.',
    'Scientific yes/no is a locally recorded researcher declaration, not authenticated electronic identity.',
]


def need(cond, why):
    if not bool(cond):
        raise RuntimeError('STAGE23_STOP: ' + str(why))


def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')


def rel(root, path):
    p = Path(path).resolve()
    root = root.resolve()
    need(p.is_relative_to(root), 'Path escapes project root: ' + str(path))
    return p.relative_to(root).as_posix()


def readj(p):
    need(Path(p).is_file(), 'JSON missing: ' + str(p))
    v = json.loads(Path(p).read_text(encoding='utf-8-sig'))
    need(isinstance(v, dict), 'JSON object expected: ' + str(p))
    return v


def jbytes(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2,
                       allow_nan=False) + '\n').encode('utf-8')


def cbytes(frame):
    return frame.to_csv(index=False, float_format='%.17g').encode('utf-8-sig')


def write_once(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        need(p.is_file() and hashlib.sha256(data).hexdigest() == sha(p),
             'Existing file differs; preserve failed/historical run: ' + str(p))
    else:
        with p.open('xb') as f:
            f.write(data)


def import_source(path, key):
    spec = importlib.util.spec_from_file_location(key, path)
    need(spec is not None and spec.loader is not None, 'Invalid source: ' + str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def runpath(root, runid):
    need(bool(runid) and RUN_RE.fullmatch(runid), 'Exact Stage23 --run-id required')
    p = (root / US_BASE / runid).resolve()
    need(p.parent == (root / US_BASE).resolve() and p.is_dir(), 'Missing Stage23 run')
    return p


def upstream_paths(root):
    found = {}
    for info, (stage, rid, name, signed_hash) in PARENTS.items():
        code = root / CODE_BASE / name
        out = root / US_BASE / rid
        approval = (root / '14_Quality_Control_and_Audit' / stage / 'Approvals'
                    / rid / f'{stage}_Scientific_Freeze_APPROVED.json')
        need(code.is_file() and sha(code) == signed_hash,
             stage + ' installed code/hash mismatch')
        need(out.is_dir(), 'Missing signed ' + stage + ' run ' + rid)
        need(approval.is_file(), 'Missing science approval ' + stage)
        man = out / f'{stage}_Manifest.json'
        gate = out / f'{stage}_Scientific_Gate.json'
        scores = out / f'US_{info}_30_Method_Scores.csv'
        combined = out / f'US_{info}_30_OOF.csv.gz'
        for path in (man, gate, scores, combined):
            need(path.is_file(), 'Missing parent artifact ' + str(path))
        found[info] = {'stage':stage, 'runid':rid, 'code':code, 'run':out,
                       'approval':approval, 'manifest':man, 'gate':gate,
                       'scores':scores, 'combined':combined}
    return found


def signed_chain(root, full=True, with_data=False):
    """Reuse Stage22 verify-approved, which independently re-audits Stage21/20.

    No outputs are generated or altered by this read-only gate.
    """
    parents = upstream_paths(root)
    mod22 = import_source(parents['I10']['code'], 'stage22_signed_for_stage23')
    if full:
        buf = io.StringIO()
        with redirect_stdout(buf):
            mod22.verify_approved(root, parents['I10']['runid'], parents['I7']['runid'])
        need('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS]' in buf.getvalue(),
             'Stage22 full independent freeze recheck not verified')
        print('[PASS] Stage20/21/22 signed science chain independently re-audited', flush=True)
    for info in SETS:
        p = parents[info]
        man, gate, appr = readj(p['manifest']), readj(p['gate']), readj(p['approval'])
        need(man.get('run_id') == p['runid'] and
             man.get('information_set') == info and
             man.get('code_sha256') == sha(p['code']) and
             appr.get('run_id') == p['runid'] and
             appr.get('manifest_sha256') == sha(p['manifest']) and
             gate.get('accounted_method_tasks') == 30 and
             gate.get(f'eligible_{info.lower()}_development_oof_methods',0) >= 1 and
             gate.get('us_evaluation_labels_accessed') is False and
             gate.get(f'{info}_champion_selected') is False,
             'Parent freeze/status/cohort/eligibility mismatch: ' + info)
        p['manifest_obj'] = man
        p['gate_obj'] = gate
        p['approval_obj'] = appr
    data = None
    if with_data:
        s20 = import_source(parents['I5']['code'], 'stage20_signed_stage23_data')
        verified = s20.verify_upstream(root, full=False, need_data=True)
        data = verified['data']
        need(len(data) == N and {'period','participant_id','group_key',
             'survey_stratum_key','survey_psu_key','evaluation_weight',Y,
             'outer_fold'} <= set(data.columns), 'Signed Stage10 data schema wrong')
        need(data.groupby('group_key').outer_fold.nunique().eq(1).all(),
             'Frozen PSU groups split across outer folds')
    return parents, data


def source_hashes(root, parents):
    paths = []
    for s in SETS:
        p = parents[s]
        paths.extend(p[x] for x in ('code','approval','manifest','gate','scores','combined'))
        paths.extend([p['run']/f'Status_{m}.json' for m in METHODS])
    frozen = root / '04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z/Development/NHANES_DEVELOPMENT_I10_COMMON.parquet'
    outer = root / 'Stage18_Local_Output/US2011_2014_FORMAL_CANDIDATE_20261117_214018/US_CV_Splits_CANDIDATE.csv'
    inner = root / 'Stage18_Local_Output/US2011_2014_FORMAL_CANDIDATE_20261117_214018/US_Inner_CV_Splits_CANDIDATE.csv'
    registry = root / US_BASE / 'Stage19_20261117T141341_573868Z/US_30_Model_Registry.csv'
    paths.extend([frozen, outer, inner, registry])
    for p in paths:
        need(p.is_file(), 'Stage23 source artifact missing: ' + str(p))
    return {rel(root,p):sha(p) for p in paths}


def check_plan(root, run, require_approved=True, full=True):
    parents, data = signed_chain(root, full=full, with_data=True)
    contract = readj(run/'Stage23_Execution_Contract.json')
    plan_path = run/'Stage23_Prospective_Selection_Plan.json'
    plan = readj(plan_path)
    need(plan.get('stage') == STAGE and plan.get('run_id') == run.name and
         plan.get('status') == 'PREPARED_NOT_APPROVED' and
         plan.get('policy') == POLICY and plan.get('limitations') == LIMITS and
         plan.get('selection_not_performed_before_approval') is True and
         contract.get('run_id') == run.name and
         contract.get('code_sha256') == sha(Path(__file__).resolve()) and
         contract.get('plan_sha256') == sha(plan_path) and
         contract.get('source_sha256') == source_hashes(root, parents),
         'Stage23 prospective contract, source SHA or policy changed')
    if require_approved:
        approved = readj(run/'Stage23_Prospective_Approval.json')
        need(approved.get('decision') == 'yes' and
             approved.get('run_id') == run.name and
             approved.get('code_sha256') == contract['code_sha256'] and
             approved.get('plan_sha256') == contract['plan_sha256'] and
             approved.get('source_sha256') == contract['source_sha256'] and
             approved.get('accepted_limits') == LIMITS and
             approved.get('local_yes_no_only') is True,
             'Stage23 genuine prior yes/no approval missing or altered')
    return parents, data, contract, plan


def prepare(root):
    parents, data = signed_chain(root, full=True, with_data=True)
    source = source_hashes(root, parents)
    need(int(data[Y].sum()) == 2593 and len(data) == N,
         'Frozen US cohort expected event count differs')
    rid = 'Stage23_' + stamp()
    out = root/US_BASE/rid
    out.mkdir(parents=True, exist_ok=False)
    plan = {
        'stage': STAGE, 'run_id':rid, 'country':'NHANES',
        'development_periods':['2011_2012','2013_2014'],
        'common_n': N, 'information_sets':list(SETS),
        'upstream_runs':{s:parents[s]['runid'] for s in SETS},
        'methods_per_set':30, 'policy':POLICY, 'limitations':LIMITS,
        'selection_not_performed_before_approval':True,
        'status':'PREPARED_NOT_APPROVED',
        'science_approval_required_before_selection':True,
        'created_utc':datetime.now(timezone.utc).isoformat(),
    }
    write_once(out/'Stage23_Prospective_Selection_Plan.json',jbytes(plan))
    contract = {
        'stage':STAGE,'run_id':rid,'code_sha256':sha(Path(__file__).resolve()),
        'plan_sha256':sha(out/'Stage23_Prospective_Selection_Plan.json'),
        'source_sha256':source,
        'upstream_approvals_sha256':{s:sha(parents[s]['approval']) for s in SETS},
        'country':'NHANES','sample_n':N,'outcome_column':Y,
        'weight_column':'evaluation_weight','strata':'period::survey_stratum_key',
        'psu':'period::survey_stratum_key::survey_psu_key',
        'no_external_evaluation':True,'not_cryptographic_identity':True,
        'created_utc':datetime.now(timezone.utc).isoformat(),
    }
    write_once(out/'Stage23_Execution_Contract.json',jbytes(contract))
    print('[PREPARED_NOT_APPROVED] Stage23 protocol fixed; NO champion selection yet')
    print('[RUN_ID]',rid)
    print('[RUN_DIRECTORY]',out)
    print('[NEXT] --mode approve --run-id',rid)


def yesno(prompt):
    try:
        raw = input(prompt + ' 输入 yes/no：').strip().lower()
    except EOFError as e:
        raise RuntimeError('Use an interactive terminal for yes/no; do not put approval inside python heredoc') from e
    need(raw in ('yes','no'), 'Invalid approval; enter only yes or no')
    return raw == 'yes'


def approve(root, runid):
    out = runpath(root,runid)
    parents, data, contract, plan = check_plan(root,out,require_approved=False,full=True)
    need(not (out/'Stage23_Prospective_Approval.json').exists(),
         'Do not overwrite preselection approval')
    need(not (out/'US_Three_Strategies_Manifest.json').exists(),
         'Selection already attempted before approval')
    print('Stage23 PRESELECTION REVIEW: NHANES2011-2014 N=8202; 3 x 30 candidates')
    print('Upstream approved runs:',{s:parents[s]['runid'] for s in SETS})
    print('TIE: abs(weighted calibration-in-the-large) THEN numeric method ID')
    print('PSU: 1000 within-period+stratum replicates on FIXED OOF predictions')
    for i, q in enumerate(LIMITS,1): print(i, q)
    if not yesno('是否接受Stage23选优方案和科研限制？'):
        print('[BLOCK] Answered no; Stage23 selection NOT authorized');return
    a = {'stage':STAGE,'run_id':runid,'decision':'yes',
         'approved_utc':datetime.now(timezone.utc).isoformat(),
         'code_sha256':contract['code_sha256'],
         'plan_sha256':contract['plan_sha256'],
         'source_sha256':contract['source_sha256'],
         'accepted_limits':LIMITS,'local_yes_no_only':True,
         'not_digital_signature':True}
    write_once(out/'Stage23_Prospective_Approval.json',jbytes(a))
    print('[PROSPECTIVE_APPROVED_WITH_LIMITS] Stage23 OOF-only selection authorized')


def valid_brier(y,p,w):
    y = np.asarray(y,dtype=np.float64)
    p = np.asarray(p,dtype=np.float64)
    w = np.asarray(w,dtype=np.float64)
    need(y.ndim == p.ndim == w.ndim == 1 and len(y)>0 and
         len(y) == len(p) == len(w) and np.isfinite(y).all() and
         np.isin(y,[0.,1.]).all() and np.isfinite(p).all() and
         (p >= 0).all() and (p <= 1).all() and np.isfinite(w).all() and
         (w > 0).all(), 'Invalid probability, Y, or evaluation weight')
    return float(np.average(np.square(y-p),weights=w))


def tobool(x):
    need(str(x) in ('True','False','true','false'), 'Nonboolean eligibility CSV')
    return str(x).lower() == 'true'


def ranking(ids, briers, calibration, eps=TIE_EPS):
    need(bool(ids) and len(set(ids))==len(ids), 'Empty or duplicate ranking candidates')
    need(eps>=0, 'Invalid epsilon')
    for m in ids:
        need(m in briers and m in calibration and
             math.isfinite(briers[m]) and math.isfinite(calibration[m]) and
             briers[m]>=0 and 0 <= calibration[m]<=1, 'Invalid ranking score for '+m)
    remaining = sorted(ids, key=lambda m:(briers[m],m))
    ordered = []
    while remaining:
        min_b = min(briers[m] for m in remaining)
        tied = sorted([m for m in remaining if briers[m]-min_b <= eps],
                      key=lambda m:(calibration[m],m))
        ordered.extend(tied)
        taken = set(tied)
        remaining = [m for m in remaining if m not in taken]
    return ordered


def read_method_matrix(root, parents, d):
    """Read and reconstruct all real 8202-person OOF predictions by frozen ID."""
    frame = d[['period','participant_id','outer_fold','evaluation_weight',Y,
               'group_key','survey_stratum_key']].copy()
    frame['period'] = frame.period.astype(str)
    frame['participant_id'] = frame.participant_id.astype(str)
    frame = frame.sort_values(['period','participant_id'],kind='mergesort').reset_index(drop=True)
    need(len(frame)==N and not frame[['period','participant_id']].duplicated().any(),
         'Invalid signed common cohort keys')
    keys = frame[['period','participant_id','outer_fold']]
    y = frame[Y].to_numpy(dtype=float)
    weights = frame.evaluation_weight.to_numpy(dtype=float)
    valid_brier(y,np.full(N,0.5),weights)
    all_scores, all_audits, sets = [], [], {}
    for info in SETS:
        p = parents[info]
        score_csv = pd.read_csv(p['scores'],dtype={'method_id':str})
        need(score_csv.method_id.tolist()==list(METHODS) and
             not score_csv.method_id.duplicated().any(), 'Official scoreboard invalid '+info)
        score_csv = score_csv.set_index('method_id')
        briers, cals, eligible, preds, modes = {},{},[],{},{}
        for mid in METHODS:
            f = p['run']/f'Status_{mid}.json'
            st = readj(f)
            need(st.get('method_id')==mid and st.get('selection_eligible') in (True,False),
                 'Method identity/eligibility wrong '+info+'/'+mid)
            rec = score_csv.loc[mid]
            need(tobool(rec['selection_eligible']) == st['selection_eligible'] and
                 str(rec['status']) == str(st['status']),
                 'Score/Status registry mismatch '+info+'/'+mid)
            success = st['status'] in SUCCESS
            need(not st['selection_eligible'] or success,
                 'Invalid eligibility without real trained model '+info+'/'+mid)
            recorded = st.get(info+'_oof_weighted_brier')
            if success:
                opath = p['run']/f'OOF_{mid}.csv.gz'
                need(opath.is_file() and sha(opath)==st.get('oof_sha256'),
                     'OOF missing/changed: '+info+'/'+mid)
                o = pd.read_csv(opath,dtype={'period':str,'participant_id':str})
                need(list(o.columns)==list(OOF_COLUMNS) and len(o)==N and
                     not o[['period','participant_id']].duplicated().any() and
                     o['method_id'].eq(mid).all() and o['information_set'].eq(info).all(),
                     'OOF schema/sample/method differs '+info+'/'+mid)
                o = o.sort_values(['period','participant_id'],kind='mergesort').reset_index(drop=True)
                need(o[['period','participant_id','outer_fold']].equals(keys),
                     'OOF participant or PSU outer folds mismatched '+info+'/'+mid)
                prob = pd.to_numeric(o['p_oof'],errors='coerce').to_numpy(dtype=float)
                score = valid_brier(y,prob,weights)
                need(recorded is not None and abs(float(recorded)-score)<=1e-12 and
                     abs(float(rec['weighted_oof_brier'])-score)<=1e-12,
                     'Brier not independently reproduced '+info+'/'+mid)
                cal = float(abs(np.average(y-prob,weights=weights)))
                briers[mid],cals[mid],preds[mid] = score,cal,prob
                if st['selection_eligible']:eligible.append(mid)
            else:
                need(recorded is None and pd.isna(rec['weighted_oof_brier']),
                     'Failed methods must not contain fabricated scores')
                score,cal = None,None
            m = st.get('training_weight_modes') or []
            if isinstance(m,str):m = [m]
            need(isinstance(m,list), 'Invalid training modes '+info+'/'+mid)
            modes[mid] = sorted(map(str,m))
            all_scores.append({
                'information_set':info,'method_id':mid,
                'official_method_name':str(rec['official_method_name']),
                'status':str(st['status']),
                'selection_eligible':bool(st['selection_eligible']),
                'weighted_oof_brier':score,
                'abs_weighted_calibration_in_the_large':cal,
                'training_weight_modes':'|'.join(modes[mid]),
                'automl_internal_weight_unverified':mid in ('M29','M30'),
                'explicit_unweighted_method':mid in ('M19','M20','M21','M22','M23','M24','M28'),
                'parent_run_id':p['runid'],
            })
            all_audits.append({
                'information_set':info,'method_id':mid,
                'status':str(st['status']),
                'selection_eligible':bool(st['selection_eligible']),
                'participant_oof_n':N if success else 0,
                'verified_oof_sha256':st.get('oof_sha256') if success else None,
                'recomputed_weighted_oof_brier':score,
                'signed_recorded_weighted_oof_brier':recorded,
                'survey_weight':'evaluation_weight','five_outer_folds':5,
                'psu_disjoint_covered_by_signed_parent_audit':True,
                'no_external_outcomes':True,
            })
        need(bool(eligible), 'No eligible model in '+info+'; must not invent champion')
        need(len(preds)==p['gate_obj']['real_oof_complete_methods'] and
             len(eligible)==p['gate_obj'][f'eligible_{info.lower()}_development_oof_methods'],
             'Parent gate counts disagree with recomputed OOF '+info)
        sets[info] = {'briers':briers, 'calibration':cals, 'eligible':eligible,
                      'predictions':preds, 'weight_modes':modes}
        print('[OOF_RECHECK]',info,'successful:',len(preds),'eligible:',len(eligible),flush=True)
    return frame, sets, pd.DataFrame(all_scores), pd.DataFrame(all_audits)


def group_stats(frame, sets):
    group_codes, group_names = pd.factorize(frame.group_key,sort=True)
    ng = len(group_names)
    st = frame.period.astype(str)+'::'+frame.survey_stratum_key.astype(str)
    gstrata = []
    for group in group_names:
        variants = st[frame.group_key.eq(group)].unique()
        need(len(variants)==1, 'PSU group crosses strata')
        gstrata.append(variants[0])
    unique_strata = sorted(set(gstrata))
    strata_ix = [np.flatnonzero(np.asarray(gstrata)==s) for s in unique_strata]
    need(len(strata_ix)>=2 and ng >= 20, 'Unexpected frozen survey PSU design')
    w = frame.evaluation_weight.to_numpy(dtype=float)
    y = frame[Y].to_numpy(dtype=float)
    weight_psu = np.bincount(group_codes, weights=w, minlength=ng)
    need((weight_psu>0).all(), 'PSU group without positive weights')
    results = {}
    for s in SETS:
        ids = sets[s]['eligible']
        err = np.vstack([np.bincount(group_codes,weights=w*(y-sets[s]['predictions'][mid])**2,
                                    minlength=ng) for mid in ids])
        residual = np.vstack([np.bincount(group_codes,weights=w*(y-sets[s]['predictions'][mid]),
                                         minlength=ng) for mid in ids])
        results[s] = (ids,err,residual)
    return ng, strata_ix, weight_psu, results


def selection_sensitivity(info, eligible, briers, calibr, score_rows):
    chosen_all=ranking(eligible,briers,calibr)[0]
    rows=[{'information_set':info,'sensitivity_rule':'ALL_SIGNED_ELIGIBLE',
           'eligible_count':len(eligible),'chosen_method':chosen_all,
           'changes_primary_champion':False,
           'not_primary_selection':False}]
    restricted=[m for m in eligible if m not in ('M19','M20','M21','M22','M23','M24','M28','M29','M30')]
    chosen=ranking(restricted,briers,calibr)[0] if restricted else None
    rows.append({'information_set':info,
                 'sensitivity_rule':'EXCLUDE_EXPLICIT_UNWEIGHTED_AND_UNVERIFIED_AUTOML_DIAGNOSTIC_ONLY',
                 'eligible_count':len(restricted),'chosen_method':chosen,
                 'changes_primary_champion':chosen != chosen_all,
                 'not_primary_selection':True})
    return rows


def calculate(frame, sets, score_rows, audit_rows):
    ng,strata_ix, wg, gs = group_stats(frame, sets)
    rng = np.random.default_rng(SEED)
    count_matrix = np.zeros((B,ng),dtype=np.int16)
    for b in range(B):
        for ix in strata_ix:
            sampled = rng.choice(ix,size=len(ix),replace=True)
            count_matrix[b,:] += np.bincount(sampled,minlength=ng).astype(np.int16)
    need(np.all(count_matrix.sum(axis=1)==ng),'Bootstrapped PSU replication invalid')
    wtotal = count_matrix@wg
    need((wtotal>0).all(), 'Empty survey weight bootstrap replicate')
    win_rows, stable_rows, rank_rows, draws, sens = [],[],[],[],[]
    strategy = {}
    for info in SETS:
        entry = sets[info]
        ids=entry['eligible']
        point_rank=ranking(ids,entry['briers'],entry['calibration'])
        win=point_rank[0]
        runner=point_rank[1] if len(point_rank)>1 else None
        sw=entry['briers'][win]
        sr=entry['briers'][runner] if runner else None
        best_numeric=min(entry['briers'][m] for m in ids)
        tied=[m for m in ids if entry['briers'][m]-best_numeric<=TIE_EPS]
        signed_delta=(sr-sw) if runner else None
        win_rows.append({
            'information_set':info,'strategy_id':'S'+info[1:]+'_US',
            'winner_method_id':win,'winner_weighted_oof_brier':sw,
            'runner_up_method_id':runner,'runner_up_weighted_oof_brier':sr,
            'runner_minus_winner_signed_brier_difference':signed_delta,
            'winner_runner_up_absolute_brier_gap':abs(signed_delta) if runner else None,
            'numerical_tie_set_size':len(tied),
            'winner_abs_weighted_calibration_in_the_large':entry['calibration'][win],
            'winner_training_weight_modes':'|'.join(entry['weight_modes'][win]),
            'winning_method_automl_weight_unverified':win in ('M29','M30'),
            'valid_development_candidate_count':len(ids),
            'external_evaluation_not_used':True,
        })
        ids2, err, resid=gs[info]
        need(ids==ids2,'Internal method ordering mismatch')
        rep_scores = (count_matrix@err.T)/wtotal[:,None]
        rep_cals = np.abs((count_matrix@resid.T)/wtotal[:,None])
        ranks=np.empty((B,len(ids)),dtype=np.int16)
        wins=[];gaps=[]
        for b in range(B):
            sc={m:float(rep_scores[b,i]) for i,m in enumerate(ids)}
            ca={m:float(rep_cals[b,i]) for i,m in enumerate(ids)}
            rk=ranking(ids,sc,ca)
            for pos,m in enumerate(rk,1):ranks[b,ids.index(m)] = pos
            wins.append(rk[0])
            gap=abs(sc[rk[1]]-sc[rk[0]]) if len(rk)>1 else np.nan
            gaps.append(float(gap))
            draws.append({'information_set':info,'replicate':b+1,
                          'winner_method_id':rk[0],
                          'runner_up_method_id':rk[1] if len(rk)>1 else None,
                          'absolute_top_two_brier_gap':gap,
                          'unique_psu_in_resample':int(np.count_nonzero(count_matrix[b,:]))})
        counts=Counter(wins)
        for j,m in enumerate(ids):
            pos = ranks[:,j]
            rank_rows.append({'information_set':info,'method_id':m,
                 'primary_point_estimate_rank':point_rank.index(m)+1,
                 'psu_resample_winner_frequency':counts[m]/B,
                 'psu_resample_mean_rank':float(np.mean(pos)),
                 'psu_resample_rank_sd':float(np.std(pos,ddof=1)),
                 'psu_resample_rank_q025':float(np.quantile(pos,.025)),
                 'psu_resample_rank_q975':float(np.quantile(pos,.975)),
                 'resampling_conditional_on_fixed_oof':True})
        fixed_winner_freq=counts[win]/B
        stable_rows.append({'information_set':info,'strategy_id':'S'+info[1:]+'_US',
            'primary_winner_method_id':win,'conditional_psu_winner_frequency':fixed_winner_freq,
            'bootstrap_repetitions':B,'bootstrap_seed':SEED,
            'bootstrap_abs_gap_median':float(np.median(gaps)),
            'bootstrap_abs_gap_q025':float(np.quantile(gaps,.025)),
            'bootstrap_abs_gap_q975':float(np.quantile(gaps,.975)),
            'observed_survey_psu_groups':ng,'observed_cycle_strata':len(strata_ix),
            'scope':'FIXED_OOF_CONDITIONAL_PSU_RESAMPLE_NOT_REPEATED_MODEL_DEVELOPMENT',
            'changes_champion':False})
        sens.extend(selection_sensitivity(info,ids,entry['briers'],entry['calibration'],score_rows))
        strategy['S'+info[1:]+'_US']={
            'information_set':info,'method_id':win,
            'weighted_development_oof_brier':sw,
            'runner_up_method_id':runner,'runner_up_weighted_oof_brier':sr,
            'runner_up_absolute_gap':abs(signed_delta) if runner else None,
            'numerical_tie_member_ids':sorted(tied),
            'signed_parent_run':PARENTS[info][1],
            'conditional_psu_resample_winner_frequency':fixed_winner_freq,
            'stage24_full_development_refit_required':True,
            'training_weight_limitation':('AUTOML_INTERNAL_ESTIMATOR_WEIGHT_USE_UNVERIFIED' if win in ('M29','M30') else
                                        'EXPLICIT_UNWEIGHTED_TRAINING' if win in ('M19','M20','M21','M22','M23','M24','M28') else
                                        'REFER_TO_SIGNED_MODEL_TRAINING_WEIGHT_AUDIT'),
        }
        print('[SELECTED]','S'+info[1:]+'_US',win,'Brier',format(sw,'.12g'),
              'runner',runner,'absolute gap',format(abs(signed_delta),'.8g') if runner else 'N/A',flush=True)
    return {
        'US_All_90_Methods_Scores.csv': cbytes(score_rows),
        'US_Full_OOF_Audit.csv':cbytes(audit_rows),
        'US_Winner_RunnerUp.csv':cbytes(pd.DataFrame(win_rows)),
        'US_Winner_Stability.csv':cbytes(pd.DataFrame(stable_rows)),
        'US_PSU_Rank_Stability.csv':cbytes(pd.DataFrame(rank_rows)),
        'US_PSU_Bootstrap_Winner_Draws.csv':cbytes(pd.DataFrame(draws)),
        'US_Weight_Policy_Sensitivity.csv':cbytes(pd.DataFrame(sens)),
    }, strategy, (ng,len(strata_ix))


def build_results(root, parents, data):
    frame,sets,score_rows,audit_rows=read_method_matrix(root,parents,data)
    file_bytes, strategy, psuinfo = calculate(frame,sets,score_rows,audit_rows)
    strategy_manifest={
        'stage':STAGE,'country':'NHANES','development_period':'2011-2014',
        'development_n':N,'strategy_count':3,'strategy_ids':['S5_US','S7_US','S10_US'],
        'numeric_development_champions_only':True,
        'policies':POLICY,'upstream_runs':{s:parents[s]['runid'] for s in SETS},
        'strategies':strategy,'do_not_use_future_labels_for_selection':True,
        'conditional_stability_not_full_retraining':True,
        'parent_auto_ml_limitations_carried_forward':True,
    }
    file_bytes['US_Three_Strategies_Manifest.json']=jbytes(strategy_manifest)
    file_bytes['US_PSU_Resampling_Contract.json']=jbytes({
        'stage':STAGE,'policy':POLICY,'real_observed_psu_groups':psuinfo[0],
        'real_observed_cycle_strata':psuinfo[1],
        'full_model_retraining_per_bootstrap':False,
        'fixed_oof_predictions_only':True,
    })
    return file_bytes, strategy_manifest


def run_selection(root, runid):
    out=runpath(root,runid)
    need(not (out/'Stage23_Manifest.json').exists(),
         'Stage23 already sealed; use audit, do not overwrite')
    parents,data,contract,plan=check_plan(root,out,require_approved=True,full=True)
    content,strategies=build_results(root,parents,data)
    gate={'stage':STAGE,'run_id':runid,
          'registered_candidate_tasks':90,
          'independent_information_set_champions':3,
          'eligible_method_counts':{s:parents[s]['gate_obj'][f'eligible_{s.lower()}_development_oof_methods'] for s in SETS},
          'scientific_state':'INDEPENDENT_AUDIT_AND_SCIENCE_FREEZE_PENDING',
          'external_us_or_korean_target_outcomes_accessed':False,
          'stage24_refit_performed':False,
          'psu_stability_conditional_on_fixed_oof':True,
          'limitations':LIMITS}
    content['Stage23_Scientific_Gate.json']=jbytes(gate)
    content['Stage23_Code_Registry_Entry.json']=jbytes({
        'stage_id':STAGE,'stage_label':'US independent selection and PSU stability',
        'entry_relative_path':rel(root,Path(__file__).resolve()),
        'role':'ACTIVE','source_sha256':sha(Path(__file__).resolve()),
        'run_id':runid,'upstream_runs':{s:parents[s]['runid'] for s in SETS},
        'scientific_state':'AUDIT_PENDING',
        'limitations':LIMITS,
        'historical_versions_policy':'DO_NOT_OVERWRITE_SIGNED_EXECUTION_CODE',
    })
    for name,content_bytes in content.items():
        write_once(out/name,content_bytes)
    outputs={rel(root,p):sha(p) for p in sorted(out.rglob('*'))
             if p.is_file() and p.name!='Stage23_Manifest.json'}
    man={'stage':STAGE,'run_id':runid,'country':'NHANES',
         'information_sets':list(SETS),
         'upstream_runs':{s:parents[s]['runid'] for s in SETS},
         'upstream_science_approval_sha256':contract['upstream_approvals_sha256'],
         'source_sha256':contract['source_sha256'],
         'source_code_sha256':sha(Path(__file__).resolve()),
         'execution_contract_sha256':sha(out/'Stage23_Execution_Contract.json'),
         'prospective_approval_sha256':sha(out/'Stage23_Prospective_Approval.json'),
         'outputs_sha256':outputs,
         'development_n':N,'seed':SEED,'psu_bootstrap_replicates':B,
         'created_utc':datetime.now(timezone.utc).isoformat(),
         'external_target_labels_accessed':False,
         'status':'SEALED_AUDIT_AND_SCIENTIFIC_FREEZE_PENDING'}
    write_once(out/'Stage23_Manifest.json',jbytes(man))
    print('[STAGE23_RUN_COMPLETE] Three US strategy identities selected only from signed development OOF')
    print('[OUTPUT]',out)
    print('[BLOCK] Stage23 independent audit and scientific freeze required before Stage24')


def audit(root, runid):
    out=runpath(root,runid)
    parents,data,contract,plan=check_plan(root,out,require_approved=True,full=True)
    man=readj(out/'Stage23_Manifest.json')
    need(man.get('stage')==STAGE and man.get('run_id')==runid and
         man.get('upstream_runs')=={s:parents[s]['runid'] for s in SETS} and
         man.get('upstream_science_approval_sha256')==contract['upstream_approvals_sha256'] and
         man.get('source_sha256')==contract['source_sha256'] and
         man.get('source_code_sha256')==sha(Path(__file__).resolve()) and
         man.get('execution_contract_sha256')==sha(out/'Stage23_Execution_Contract.json') and
         man.get('prospective_approval_sha256')==sha(out/'Stage23_Prospective_Approval.json') and
         man.get('status')=='SEALED_AUDIT_AND_SCIENTIFIC_FREEZE_PENDING' and
         man.get('external_target_labels_accessed') is False and
         man.get('development_n')==N and man.get('psu_bootstrap_replicates')==B,
         'Stage23 sealed manifest code/upstream/external scope invalid')
    expected,strategies=build_results(root,parents,data)
    gate=readj(out/'Stage23_Scientific_Gate.json')
    need(gate.get('independent_information_set_champions')==3 and
         gate.get('registered_candidate_tasks')==90 and
         gate.get('external_us_or_korean_target_outcomes_accessed') is False and
         gate.get('stage24_refit_performed') is False and
         gate.get('limitations')==LIMITS and
         gate.get('psu_stability_conditional_on_fixed_oof') is True,
         'Stage23 scientific gate mismatch')
    for k,v in expected.items():
        p=out/k
        need(p.is_file() and p.read_bytes()==v,
             'Independent deterministic OOF/PSU selection recomputation differs: '+k)
    expected_output={rel(root,p):sha(p) for p in sorted(out.rglob('*'))
                     if p.is_file() and p.name!='Stage23_Manifest.json'}
    need(man.get('outputs_sha256')==expected_output,
         'Stage23 output set/SHA changed after sealing')
    scores=pd.read_csv(out/'US_All_90_Methods_Scores.csv')
    winners=pd.read_csv(out/'US_Winner_RunnerUp.csv')
    need(len(scores)==90 and winners.information_set.tolist()==list(SETS) and
         len(winners)==3 and
         set(strategies['strategies'])=={'S5_US','S7_US','S10_US'},
         'Stage23 numeric selection matrix malformed')
    print('[STAGE23_INDEPENDENT_AUDIT_PASS]',runid)
    print('[REAL_OOF_BRIER_RECOMPUTED] 90 status/eligible tasks | 3 independent strategy winners')
    print('[PSU_STABILITY] 1000 fixed-OOF conditional survey-PSU draws per information set')
    return out,man,strategies


def freeze(root,runid):
    out,man,result=audit(root,runid)
    dest=root/APPROVAL_BASE/runid/'Stage23_Scientific_Freeze_APPROVED.json'
    need(not dest.exists(), 'Do not overwrite Stage23 scientific approval')
    print('Stage23 US selection:',{k:v['method_id'] for k,v in result['strategies'].items()})
    for i,q in enumerate(LIMITS,1):print(i,q)
    if not yesno('是否接受Stage23三个开发期数值冠军及科研限制并科学冻结？'):
        print('[BLOCK] Answered no; Stage23 remains scientifically unsigned');return
    contract=readj(out/'Stage23_Execution_Contract.json')
    approval={'stage':STAGE,'run_id':runid,'status':'STAGE23_US_3_NUMERICAL_STRATEGIES_AUDITED_WITH_LIMITS_PASS',
              'decision':'yes','approved_utc':datetime.now(timezone.utc).isoformat(),
              'code_sha256':sha(Path(__file__).resolve()),
              'manifest_sha256':sha(out/'Stage23_Manifest.json'),
              'execution_contract_sha256':sha(out/'Stage23_Execution_Contract.json'),
              'upstream_science_approval_sha256':contract['upstream_approvals_sha256'],
              'strategies':{k:v['method_id'] for k,v in result['strategies'].items()},
              'accepted_limits':LIMITS,'not_digital_signature':True,
              'confirmation_method':'LOCAL_YES_NO_ONLY'}
    write_once(dest,jbytes(approval))
    print('[STAGE23_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]')
    print('[APPROVAL]',dest)
    print('[NEXT] --mode verify-approved')


def verify_approved(root,runid):
    out,man,result=audit(root,runid)
    a=readj(root/APPROVAL_BASE/runid/'Stage23_Scientific_Freeze_APPROVED.json')
    c=readj(out/'Stage23_Execution_Contract.json')
    need(a.get('run_id')==runid and a.get('status')=='STAGE23_US_3_NUMERICAL_STRATEGIES_AUDITED_WITH_LIMITS_PASS' and
         a.get('decision')=='yes' and a.get('code_sha256')==sha(Path(__file__).resolve()) and
         a.get('manifest_sha256')==sha(out/'Stage23_Manifest.json') and
         a.get('execution_contract_sha256')==sha(out/'Stage23_Execution_Contract.json') and
         a.get('upstream_science_approval_sha256')==c['upstream_approvals_sha256'] and
         a.get('strategies')=={k:v['method_id'] for k,v in result['strategies'].items()} and
         a.get('accepted_limits')==LIMITS and a.get('not_digital_signature') is True,
         'Stage23 approved freeze declaration or upstream lineage invalid')
    print('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS] Stage23 US S5/S7/S10 selected and independently rechecked')
    print('[NEXT] Stage24: full refit and freeze of selected strategies and bridge/update contract')


class Stage23Tests(unittest.TestCase):
    def test_policy_scope(self):
        self.assertEqual((len(METHODS),list(SETS),N,B,SEED),(30,['I5','I7','I10'],8202,1000,20261139))
    def test_weighted_brier(self):
        self.assertAlmostEqual(valid_brier([0,1],[.2,.8],[1,3]), .04, 14)
    def test_bad_weights(self):
        with self.assertRaises(RuntimeError):valid_brier([0,1],[.2,.8],[0,1])
    def test_bad_probs(self):
        with self.assertRaises(RuntimeError):valid_brier([0,1],[.2,1.1],[1,1])
    def test_tie_calibration_first(self):
        self.assertEqual(ranking(['M02','M01'],{'M02':.1,'M01':.1+1e-13},
                                 {'M02':.2,'M01':.05})[0],'M01')
    def test_strict_best_outside_tie(self):
        self.assertEqual(ranking(['M02','M01'],{'M02':.1,'M01':.101},
                                 {'M02':.2,'M01':.01})[0],'M02')
    def test_tie_id(self):
        self.assertEqual(ranking(['M02','M01'],{'M02':.1,'M01':.1},
                                 {'M02':.05,'M01':.05})[0],'M01')
    def test_all_30_methods(self):
        self.assertEqual(len(set(METHODS)),30)
    def test_no_candidates(self):
        with self.assertRaises(RuntimeError):ranking([],{},{})
    def test_invalid_run(self):
        with self.assertRaises(RuntimeError):runpath(Path('/tmp'),'Stage23_bad')
    def test_bool_csv(self):
        self.assertTrue(tobool('True'))
        with self.assertRaises(RuntimeError):tobool('maybe')
    def test_yes(self):
        with patch('builtins.input',return_value='yes  '):self.assertTrue(yesno('test'))
    def test_no(self):
        with patch('builtins.input',return_value='no'):self.assertFalse(yesno('test'))
    def test_invalid_confirmation(self):
        with patch('builtins.input',return_value='maybe'):
            with self.assertRaises(RuntimeError):yesno('test')
    def test_interactive_eof_rejected(self):
        with patch('builtins.input',side_effect=EOFError):
            with self.assertRaises(RuntimeError):yesno('test')
    def test_singleton_strata_bootstrap_contract(self):
        ix=[np.array([0]),np.array([1,2])]
        rng=np.random.default_rng(SEED)
        cnt=np.zeros(3,dtype=int)
        for indexes in ix:
            cnt+=np.bincount(rng.choice(indexes,size=len(indexes),replace=True),minlength=3)
        self.assertEqual(int(cnt.sum()),3)
        self.assertEqual(int(cnt[0]),1)
    def test_no_external_labels_policy(self):
        self.assertFalse(POLICY['external_target_labels_accessed'])


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--mode',required=True,choices=['selftest','preflight','prepare','approve','run','audit','freeze','verify-approved'])
    ap.add_argument('--project-root',default='.')
    ap.add_argument('--run-id',default=None)
    args=ap.parse_args()
    if args.mode=='selftest':
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(Stage23Tests)
        res=unittest.TextTestRunner(verbosity=2).run(suite)
        need(res.wasSuccessful(), 'Stage23 selftest failed')
        print('[PASS] Stage23',res.testsRun,'selftests (synthetic only; no real selection)')
        return 0
    root=Path(args.project_root).resolve()
    need((root/CODE_BASE/NAME).is_file() and
         (root/CODE_BASE/NAME).resolve()==Path(__file__).resolve(),
         'Stage23 is not running from its sole formal ACTIVE script path')
    if args.mode=='preflight':
        parents,data=signed_chain(root,full=True,with_data=True)
        hashes=source_hashes(root,parents)
        print('[PREFLIGHT_PASS] Stage20/21/22 full science freezes, cohort/PSU and',len(hashes),'input hashes verified')
        print('[NO_CHAMPION_SELECTED] Preflight is read-only and does not rank candidates')
        return 0
    if args.mode=='prepare':prepare(root);return 0
    need(args.run_id is not None, 'Specify --run-id for '+args.mode)
    if args.mode=='approve':approve(root,args.run_id)
    elif args.mode=='run':run_selection(root,args.run_id)
    elif args.mode=='audit':audit(root,args.run_id)
    elif args.mode=='freeze':freeze(root,args.run_id)
    elif args.mode=='verify-approved':verify_approved(root,args.run_id)
    return 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print('[STAGE23_BLOCKED]',str(exc),file=sys.stderr,flush=True)
        sys.exit(2)
