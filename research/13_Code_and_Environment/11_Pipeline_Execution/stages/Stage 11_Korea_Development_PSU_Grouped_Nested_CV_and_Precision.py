#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage11 — Korea development PSU-grouped nested CV and pre-holdout precision.

Protocol: NHANES x KNHANES unified protocol dated 2026-11-16.

This script runs exclusively on the *already frozen* Korean 2022/2023 I10
common development sample. It creates common PSU-grouped outer/inner splits
for I5/I7/I10, audits training/validation separation, and documents hypothetical
precision scenarios for the paired strategy Brier difference B5 - B10.

It NEVER trains candidate models and NEVER accesses KR2024 outcomes/rows.
The delta_MC clinical threshold is not inferred from the assumed scenarios;
science approval must provide an independently supported value and rationale.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

NAME = 'Stage 11_Korea_Development_PSU_Grouped_Nested_CV_and_Precision.py'
STAGE10_NAME = 'Stage 10_Eight_Period_Analysis_Dataset_Freeze.py'
SIGNED_STAGE10 = 'Stage10_20261116T083038_296643Z'
SIGNED_STAGE09 = 'Stage09_20261116T080947_596931Z'
PROTOCOL_DATE = '2026-11-16'
STAGE11_BASE = Path('05_Modeling_and_Validation/01_Korea_Experiments')
APPROVAL_BASE = Path('14_Quality_Control_and_Audit/Stage11/Approvals')
STAGE10_APPROVAL_BASE = Path('14_Quality_Control_and_Audit/Stage10/Approvals')
Y = 'Y_HbA1c_ge_5p7_candidate'
SEED = 20261116
OUTER = 5
INNER = 3
ALPHA = 0.05
INFORMATION_SETS = ['I5', 'I7', 'I10']
PRIMARY = 'Delta5_to_10_B5_minus_B10'
SEGMENTS = ['Delta5_to_7_B5_minus_B7', 'Delta7_to_10_B7_minus_B10']
RUN_PATTERN = re.compile(r'Stage11_\d{8}T\d{6}_\d{6}Z')


def require(flag, explanation):
    if not flag:
        raise RuntimeError('STAGE11_STOP: ' + str(explanation))


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1048576), b''):
            h.update(chunk)
    return h.hexdigest()


def load_json(path):
    p = Path(path)
    require(p.is_file(), 'JSON file missing: ' + str(p))
    return json.loads(p.read_text(encoding='utf-8'))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as f:
        json.dump(data, f, indent=2, sort_keys=True, ensure_ascii=False)
        f.write('\n')


def write_csv(path, frame):
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, encoding='utf-8-sig', mode='x')


def relative(root, path):
    resolved = Path(path).resolve()
    require(resolved.is_relative_to(root.resolve()), 'File escapes project root: ' + str(path))
    return resolved.relative_to(root.resolve()).as_posix()


def stable_int(text):
    return int(hashlib.sha256(str(text).encode('utf-8')).hexdigest()[:16], 16)


def verify_upstream(root, stage10_id):
    require(stage10_id == SIGNED_STAGE10, 'Use explicit Stage10 approved run ' + SIGNED_STAGE10)
    script = root / '13_Code_and_Environment/11_Pipeline_Execution/stages' / STAGE10_NAME
    require(script.is_file(), 'Official signed Stage10 source missing')
    spec = importlib.util.spec_from_file_location('hba1c_signed_stage10', script)
    require(spec and spec.loader, 'Cannot load Stage10 verification code')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    stage10, manifest, gate = module.verify_stage10(root, stage10_id)

    approval = root / STAGE10_APPROVAL_BASE / stage10_id / 'Stage10_Scientific_Freeze_APPROVED.json'
    a = load_json(approval)
    require(a.get('run_id') == stage10_id and a.get('status') ==
            'STAGE10_SCIENTIFIC_ANALYSIS_DATA_FREEZE_WITH_LIMITS_PASS',
            'Stage10 approval status is not a valid signed freeze')
    require(a.get('stage10_code_sha256') == sha256(script) and
            a.get('stage10_manifest_sha256') == sha256(stage10 / 'Stage10_Manifest.json') and
            a.get('stage10_gate_sha256') == sha256(stage10 / 'Stage10_Scientific_Gate.json') and
            a.get('output_sha256') == manifest.get('outputs'),
            'Stage10 signed source/manifest/output chain mismatch')
    require(manifest.get('stage09_signed_run') == SIGNED_STAGE09 and
            manifest.get('protocol_date') == PROTOCOL_DATE and
            manifest.get('holdout_outcome_read') is False and
            manifest.get('development_only_labels') is True and
            gate.get('baseline_R_status') == 'R_SURVEY_WEIGHTED_BASELINE_PASS' and
            gate.get('kr2024_outcome_accessed') is False and
            gate.get('evaluation_labels_accessed') is False and
            gate.get('I9_role') == 'SENSITIVITY_ONLY',
            'Stage10 data roles, R survey or holdout access gate invalid')

    source = stage10 / 'Development/KNHANES_DEVELOPMENT_I10_COMMON.parquet'
    require(source.is_file(), 'Frozen Korean development I10 sample missing')
    require(manifest.get('outputs', {}).get(relative(root, source)) == sha256(source),
            'Frozen Korean data hash absent or altered')
    required_columns = [
        'participant_id', 'country', 'period',
        'survey_stratum_key', 'survey_psu_key',
        'development_weight', Y,
        'in_common', 'paired_I10_eval', 'I10_scoreable'
    ]
    # This single source is the only participant-level input to Stage11.
    d = pd.read_parquet(source, columns=required_columns)
    require(len(d) == 8243 and set(d['country'].astype(str)) == {'KNHANES'} and
            d.groupby('period').size().to_dict() == {'2022': 3874, '2023': 4369},
            'KR2022/23 I10 common sample differs from Stage10 freeze')
    require(d[Y].isin([0, 1]).all() and d[Y].notna().all() and
            d[['in_common', 'paired_I10_eval', 'I10_scoreable']].astype(bool).all().all(),
            'I10 common flags or development outcome not valid')
    for name in ['participant_id', 'survey_stratum_key', 'survey_psu_key']:
        d[name] = d[name].astype('string')
        require(d[name].notna().all() and d[name].str.strip().ne('').all(),
                name + ' cannot be missing')
    d['period'] = d['period'].astype(str)
    require(not d.duplicated(['period', 'participant_id']).any(),
            'Duplicated participant within Korean survey year')
    d['development_weight'] = pd.to_numeric(d['development_weight'], errors='coerce')
    weights = d['development_weight'].to_numpy(dtype='float64')
    require(np.isfinite(weights).all() and (weights > 0).all(),
            'Missing, nonpositive or nonfinite development weight')
    d['group_key'] = (d['period'] + '::' + d['survey_stratum_key'] +
                      '::' + d['survey_psu_key'])
    d = d.sort_values(['period', 'participant_id'], kind='mergesort').reset_index(drop=True)

    # Reconcile Korean development identities against the signed Stage10 key list.
    key_manifest = stage10 / 'Development_Common_Keys_Manifest.csv'
    km = pd.read_csv(key_manifest, dtype=str)
    kr = km.loc[km.country.eq('KNHANES')].copy()
    require(set(kr['period']) == {'2022', '2023'} and len(kr) == 2,
            'Stage10 common-key manifest lacks Korean development periods')
    for row in kr.itertuples():
        ids = sorted(d.loc[d.period.eq(row.period), 'participant_id'].astype(str).tolist())
        digest = hashlib.sha256(('\n'.join(ids) + '\n').encode('utf-8')).hexdigest()
        require(len(ids) == int(row.common_I10_n) and digest == row.sample_key_sha256,
                'Stage10 Korean development common-key digest mismatch for ' + row.period)

    return d, source, approval, script, stage10, key_manifest


def grouped_assign(d, k, seed):
    # Outcome-assisted balancing uses ONLY Korean 2022-2023 development labels.
    stats = (d.groupby(['period', 'group_key'], sort=True)
             .agg(n=('participant_id', 'size'),
                  weight=('development_weight', 'sum'),
                  events=(Y, 'sum')).reset_index())
    assignment = {}
    for period, p in stats.groupby('period', sort=True):
        require(len(p) >= 2 * k, 'Insufficient PSU groups in period ' + period)
        require(int(p.events.sum()) >= k and int((p.n-p.events).sum()) >= k,
                'Too few events or non-events for grouped CV: ' + period)
        p = p.assign(tie=p.group_key.map(lambda s: stable_int(f'{seed}:{s}')))
        p = p.sort_values(['n', 'weight', 'tie'], ascending=[False, False, True])
        target = np.maximum(p[['n', 'weight', 'events']].sum().to_numpy(float) / k, 1e-12)
        balance = np.zeros((k, 3), dtype=float)
        counts = np.zeros(k, dtype=int)
        for group in p.itertuples():
            scores = (balance / target).sum(axis=1) + 0.1 * counts
            idx = min(range(k), key=lambda i: (scores[i], counts[i],
                                               stable_int(f'{seed}:{period}:{i}')))
            assignment[group.group_key] = idx
            counts[idx] += 1
            balance[idx] += np.array([group.n, group.weight, group.events], dtype=float)
        require(np.all(counts > 0), 'Empty PSU-grouped fold: ' + period)
    return assignment


def create_cv(d):
    data = d.copy()
    data['outer_fold'] = data.group_key.map(grouped_assign(data, OUTER, SEED)).astype(int)
    outer = data[['period', 'participant_id', 'group_key',
                  'survey_stratum_key', 'survey_psu_key', 'outer_fold']].copy()
    outer['information_sets'] = '|'.join(INFORMATION_SETS)
    outer['common_I10_development_population'] = 1
    inner_rows, audit_rows = [], []
    for o in range(OUTER):
        train = data.loc[data.outer_fold.ne(o)].copy()
        valid = data.loc[data.outer_fold.eq(o)]
        require(set(train.group_key).isdisjoint(set(valid.group_key)),
                'Outer-fold PSU leakage: ' + str(o))
        require(train[Y].nunique() == valid[Y].nunique() == 2,
                'Outer-fold class degeneration: ' + str(o))
        audit_rows.append(dict(scope='OUTER', outer_fold=o, inner_fold='',
                               train_n=len(train), valid_n=len(valid),
                               psu_overlap=0, valid_events=int(valid[Y].sum())))
        mapping = grouped_assign(train, INNER, SEED + 1000 + o)
        train['inner_fold'] = train.group_key.map(mapping).astype(int)
        inner_rows.append(train[['period', 'participant_id', 'group_key',
                                 'outer_fold', 'inner_fold']].copy())
        for i in range(INNER):
            tr, va = train.loc[train.inner_fold.ne(i)], train.loc[train.inner_fold.eq(i)]
            require(set(tr.group_key).isdisjoint(set(va.group_key)),
                    f'Inner-fold PSU leakage: outer={o} inner={i}')
            require(tr[Y].nunique() == va[Y].nunique() == 2,
                    f'Inner-fold class degeneration: outer={o} inner={i}')
            audit_rows.append(dict(scope='INNER', outer_fold=o, inner_fold=i,
                                   train_n=len(tr), valid_n=len(va), psu_overlap=0,
                                   valid_events=int(va[Y].sum())))
    inner = pd.concat(inner_rows, ignore_index=True)
    audit = pd.DataFrame(audit_rows)
    require(len(outer) == 8243 and len(inner) == 8243 * (OUTER - 1) and
            len(audit) == OUTER * (INNER + 1), 'CV fold coverage counts invalid')
    require(outer.groupby('group_key')['outer_fold'].nunique().eq(1).all(),
            'One PSU assigned multiple outer folds')
    return outer, inner, audit


def development_design_diagnostics(d):
    result = []
    for period, sub in d.groupby('period', sort=True):
        w = sub.development_weight.to_numpy(dtype=float)
        psus = sub.groupby(['survey_stratum_key','survey_psu_key'], dropna=False)
        by_stratum = sub.groupby('survey_stratum_key')['survey_psu_key'].nunique()
        result.append(dict(
            country='KNHANES', period=period, n=len(sub),
            event_n=int(sub[Y].sum()), event_rate=float(sub[Y].mean()),
            weight_sum=float(w.sum()), weight_cv=float(w.std() / w.mean()),
            weight_kish_n=float(w.sum()**2 / np.dot(w,w)),
            stratum_n=int(by_stratum.size), psu_group_n=int(psus.ngroups),
            psu_with_at_least_one_event_n=int(psus[Y].sum().gt(0).sum()),
            psu_minus_strata_df=int(psus.ngroups - by_stratum.size),
            singleton_strata_n=int(by_stratum.eq(1).sum()),
            design_df_note='DEVELOPMENT_SUBSET_DIAGNOSTIC_NOT_KR2024_TARGET_DF'
        ))
    return pd.DataFrame(result)


def precision_scenarios():
    """Power/CI *assumption grid*, not an observed survey variance or observed effect.

    Paired losses have marginal SD=sigma each with correlation rho. Their
    difference has SD=sigma*sqrt(2*(1-rho)). This is a hypothetical
    covariance model for B5-B10 and, separately, B5-B7 and B7-B10.
    """
    from scipy.stats import nct, norm, t
    comparisons = [(PRIMARY, 'PRIMARY_CONFIRMATORY', [0.0, .0025, .005, .010]),
                   (SEGMENTS[0], 'KEY_SECONDARY_HOLM_GATED', [0.0, .00125, .0025, .005]),
                   (SEGMENTS[1], 'KEY_SECONDARY_HOLM_GATED', [0.0, .00125, .0025, .005])]
    n_values = [2500, 3500, 4500]
    deff_values = [0.8, 1.2, 2.0, 3.0]
    df_values = [60, 100, 140]
    sd_values = [0.10, 0.20]
    rho_values = [0.30, 0.70, 0.90]
    rows = []
    for comparison, role, effects in comparisons:
        for n in n_values:
            for deff in deff_values:
                for df in df_values:
                    critical = float(t.ppf(1-ALPHA/2, df))
                    for sd in sd_values:
                        for rho in rho_values:
                            paired_sd = sd * math.sqrt(2 * (1 - rho))
                            se = paired_sd * math.sqrt(deff / n)
                            width = 2 * critical * se
                            approximate_mde80 = (critical + norm.ppf(.80)) * se
                            for delta in effects:
                                ncp = delta / se
                                power_raw = float(nct.sf(critical, df, ncp) +
                                                  nct.cdf(-critical, df, ncp))
                                if not math.isfinite(power_raw):
                                    # scipy nct may return NaN for extreme noncentrality.
                                    # High positive noncentrality implies power -> 1.
                                    power_raw = (1.0 if ncp > 50 else
                                                 float(norm.sf(critical-ncp) + norm.cdf(-critical-ncp)))
                                power = float(np.clip(power_raw, 0.0, 1.0))
                                rows.append(dict(
                                    comparison=comparison, inference_role=role,
                                    development_only='NO_KR2024_DATA_ACCESSED',
                                    hypothesized_target_n=n,
                                    hypothetical_design_effect=deff,
                                    hypothesized_target_df=df,
                                    hypothesized_per_strategy_loss_sd=sd,
                                    hypothetical_paired_loss_correlation=rho,
                                    implied_paired_loss_difference_sd=paired_sd,
                                    hypothesized_delta_brier=delta,
                                    assumed_effective_n=n/deff,
                                    expected_CI95_total_width=width,
                                    approximate_MDE_80pct=approximate_mde80,
                                    hypothetical_power_two_sided=power,
                                    alpha_two_sided=ALPHA,
                                    method='NONCENTRAL_T_APPROX_CONDITIONAL_ON_ASSUMPTIONS',
                                    scientific_status='SCENARIO_NOT_OBSERVED_KR2024'
                                ))
    frame = pd.DataFrame(rows)
    require(len(frame) == 2592 and
            frame.hypothetical_power_two_sided.between(0,1).all(),
            'Precision scenario construction error')
    return frame


def protocol_record():
    return {
        'protocol_date': PROTOCOL_DATE,
        'primary_estimand': PRIMARY,
        'primary_target_period': 'KNHANES_2024_NO_ACCESS_STAGE11',
        'primary_target_population': 'PREDEFINED_KR2024_I10_COMMON_EVALUABLE_DOMAIN',
        'primary_hypothesis': 'TWO_SIDED_H0_DELTA5_TO_10_EQUALS_ZERO',
        'alpha': ALPHA,
        'secondary_estimands': SEGMENTS,
        'secondary_inference': 'REPORT_BOTH_SEGMENT_ESTIMATES_AND_CI; HOLM_P_VALUE_INTERPRETATION_ONLY_IF_PRIMARY_GATE_PASSES',
        'same_person_same_weight_design': True,
        'sign_convention': 'POSITIVE_DELTA_MEANS_S10_LOWER_BRIER_THAN_S5',
        'model_selection_policy': 'SEPARATE_KOREAN_S5_S7_S10_BY_DEVELOPMENT_OOF_WEIGHTED_BRIER_AT_STAGE16',
        'delta_MC': 'NOT_APPROVED_BY_AUTOMATED_SCENARIOS',
        'delta_MC_role': 'CLINICAL_INTERPRETATION_REFERENCE_NOT_NULL_HYPOTHESIS',
        'delta_MC_provenance_required_before_freeze': True,
        'observed_KR2024_sample_or_outcome_used': False,
        'prospective_stage25_design_diagnostics': [
            'evaluation_n', 'positive_n', 'positive_psu_n',
            'design_psu_df', 'weight_dispersion', 'effective_n',
            'actual_paired_loss_variance', 'design_CI_width'
        ],
        'stage25_prospective_reporting': 'UNFAVORABLE_OR_LOW_PRECISION_RESULTS_REPORTED_WITHOUT_CHANGE_OF_HYPOTHESIS_OR_COHORT',
        'no_candidate_models_trained_in_stage11': True,
    }


def output_manifest(root, p, inputs):
    return dict(
        stage='Stage11', run_id=p.name, protocol_date=PROTOCOL_DATE,
        stage10_signed_run=SIGNED_STAGE10,
        stage09_signed_run=SIGNED_STAGE09,
        stage11_code_sha256=sha256(Path(__file__).resolve()),
        input_sha256={relative(root,q):sha256(q) for q in inputs},
        output_sha256={relative(root,q):sha256(q) for q in sorted(p.rglob('*'))
                       if q.is_file() and q.name != 'Stage11_Manifest.json'},
        python=sys.version, numpy=np.__version__, pandas=pd.__version__,
        platform=platform.platform(), created_utc=datetime.now(timezone.utc).isoformat(),
        holdout_2024_outcomes_accessed=False,
    )


def run_stage(root, stage10_id):
    d, source, approval, script10, st10, keys = verify_upstream(root, stage10_id)
    outer, inner, overlap = create_cv(d)
    diagnostics = development_design_diagnostics(d)
    scenarios = precision_scenarios()
    date = datetime.now(timezone.utc).strftime('Stage11_%Y%m%dT%H%M%S_%fZ')
    p = root / STAGE11_BASE / date
    p.mkdir(parents=True, exist_ok=False)
    write_csv(p / 'KR_CV_Splits.csv', outer)
    write_csv(p / 'KR_Inner_CV_Splits.csv', inner)
    write_csv(p / 'PSU_Leakage_Audit.csv', overlap)
    write_csv(p / 'KR_Development_Design_Diagnostics.csv', diagnostics)
    write_csv(p / 'Strategy_Precision_Scenarios.csv', scenarios)
    write_json(p / 'CV_Design_Contract.json', dict(
        seed=SEED, outer_folds=OUTER, inner_folds=INNER,
        group_key='period::survey_stratum_key::survey_psu_key',
        assignment='DETERMINISTIC_YEAR_BALANCED_PSU_GROUP_WITH_DEV_LABEL_BALANCING',
        development_years=['2022','2023'], n=8243,
        common_information_sets=INFORMATION_SETS,
        common_I10_development_ids_for_all_three_information_sets=True,
        stage12_preprocessing='FIT_ONLY_WITHIN_RELEVANT_TRAINING_FOLDS',
        stage13_to_15_oof='SHARED_OUTER_PSU_FOLDS_AND_TRAINING_SAMPLE',
        stage16_champion='SEPARATE_S5_S7_S10_OOF_WEIGHTED_BRIER',
        no_model_training_in_stage11=True,
        kr2024_person_records_accessed=False))
    write_json(p / 'Strategy_Estimand_and_Test_Contract.json', protocol_record())
    write_json(p / 'delta_MC_Decision_Template.json', dict(
        status='PENDING_REAL_SCIENTIFIC_DECISION',
        delta_MC_absolute_Brier=None,
        clinical_justification_and_source=None,
        acceptable_CI_total_width=None,
        alpha=ALPHA,
        is_hypothesis_test_null=False,
        effect_selection_must_not_use_KR2024_outcomes=True,
        note='Scenario candidate effects are hypothetical inputs, not an automatically approved delta_MC.'))
    report = '''# Stage11 / 2026-11-16 precision planning — restricted to KR2022–2023 development\n\n**Confirmatory estimand:** on the same KR2024 I10-evaluable participants and\nlegal survey weights, Δ5→10 = Brier(S5_KR) − Brier(S10_KR). The two-sided null is\nΔ=0 at α=0.05. Δ5→7 and Δ7→10 are key secondary paired differences: both\nestimates/CIs must be reported, with Holm confirmation gated on the primary test.\n\nAll numbers in Strategy_Precision_Scenarios.csv are **hypothetical**, not an\nobserved KR2024 confidence interval or study power. N, design effect, df,\nmarginal SD and paired-loss correlation are assumption ranges. Both deff<1 and\ndeff>1 are included; the effective N shown is only N/deff **under this\nassumption**, not a measured design-based ESS. The variance proxy is\nSD(loss difference) = SD(loss)·sqrt(2·(1−rho)). The t-distribution/noncentral-t\ncalculations summarize conditional approximate CI width and power; they do not\nreplace a real survey-stratified PSU variance analysis. The same proxy applied\nto the two segment contrasts is a sensitivity scenario, not evidence that their\nloss correlations are identical.\n\nThe observed KR2022–2023 design diagnostics (including positive PSU counts,\nweight dispersion, Kish effective N and subset PSU-minus-strata df) are kept\nseparate. None estimates KR2024 actual design df, pair covariance, prevalence,\nor power. Development-stage candidate predictions are **not fitted in Stage11**.\n\nδ_MC must be a clinically justified, explicitly sourced decision threshold\napproved by the actual scientific reviewer before Stage11 freeze. It is not\nBrier null hypothesis, is not a model-selection rule, and is not automatically\none of the hypothetical scenario deltas. If actual KR2024 precision is poor,\nreport wide CIs and uncertainty without changing the main test, data period,\nor selection procedure after seeing outcomes.\n\nThere is no KR2024 record/label access in this stage.\n'''
    (p / 'Design_Precision_Simulation_Report.md').write_text(report, encoding='utf-8')
    write_json(p / 'Stage11_Scientific_Gate.json', dict(
        run_id=date, stage10_signed_run=SIGNED_STAGE10,
        status='CV_AND_HYPOTHETICAL_PRECISION_PASS_DELTA_MC_APPROVAL_PENDING',
        korea_development_n=8243, outer_folds=OUTER, inner_folds=INNER,
        group_leakage=False, kr2024_outcome_access=False,
        delta_MC_approved=False, primary_estimand=PRIMARY,
        secondary_precision_scenarios_present=True,
        stage08_10_caveats_inherited=True))
    write_json(p / 'Stage11_Manifest.json', output_manifest(root,p,[
        source, approval, script10, keys,
        st10/'Stage10_Manifest.json', st10/'Stage10_Scientific_Gate.json']))
    print('STAGE11_RUN_COMPLETE | Korea development common I10: 8243')
    print('PSU CV: outer 5 / inner 3 | zero group leakage')
    print('Design diagnostics: 2 Korean development years')
    print('Strategy precision scenarios:',len(scenarios),'| primary and 2 segments')
    print('KR2024 participant/outcome access: NONE')
    print('Scientific status: DELTA_MC_APPROVAL_PENDING')
    print('Run directory:',p)
    return p


def find_run(root, runid):
    require(runid and RUN_PATTERN.fullmatch(runid),
            'Specify an exact Stage11 run using --run-id')
    base=(root/STAGE11_BASE).resolve()
    p=(base/runid).resolve()
    require(p.parent==base and p.is_dir(), 'Stage11 run missing or wrong location')
    return p


def audit_stage(root, runid, stage10_id):
    d, source, approval, script10, st10, keys = verify_upstream(root, stage10_id)
    p=find_run(root, runid)
    manifest=load_json(p/'Stage11_Manifest.json')
    gate=load_json(p/'Stage11_Scientific_Gate.json')
    require(manifest.get('run_id')==gate.get('run_id')==p.name and
            manifest.get('stage10_signed_run')==SIGNED_STAGE10 and
            manifest.get('stage11_code_sha256')==sha256(Path(__file__).resolve()),
            'Stage11 lineage, code or run identifier mismatch')
    for field in ['input_sha256', 'output_sha256']:
        for name, digest in manifest.get(field,{}).items():
            q=(root/name).resolve()
            require(q.is_relative_to(root) and q.is_file() and sha256(q)==digest,
                    field + ': changed, missing or unsafe file ' + name)
    expected_o, expected_i, expected_a=create_cv(d)
    actual_o=pd.read_csv(p/'KR_CV_Splits.csv', dtype={'period':str,'participant_id':str,'group_key':str})
    actual_i=pd.read_csv(p/'KR_Inner_CV_Splits.csv',dtype={'period':str,'participant_id':str,'group_key':str})
    main_cols=['period','participant_id','group_key','outer_fold']
    inner_cols=main_cols+['inner_fold']
    require(expected_o[main_cols].astype(str).equals(actual_o[main_cols].astype(str)) and
            expected_i[inner_cols].astype(str).equals(actual_i[inner_cols].astype(str)),
            'PSU CV changed from deterministic development splits')
    require(len(pd.read_csv(p/'PSU_Leakage_Audit.csv'))==len(expected_a) and
            len(pd.read_csv(p/'Strategy_Precision_Scenarios.csv'))==2592,
            'PSU audit or hypothetical scenarios incomplete')
    require(gate.get('kr2024_outcome_access') is False and
            gate.get('group_leakage') is False and
            gate.get('primary_estimand')==PRIMARY and
            gate.get('stage08_10_caveats_inherited') is True,
            'Stage11 scientific restrictions changed')
    print('STAGE11_INDEPENDENT_AUDIT_PASS:',p.name)
    print('CV and manifest SHA-256: PASS')
    print('Scientific state:',gate['status'])
    return p,manifest,gate


def freeze_stage(root,args):
    require(args.accept_with_limits and len(args.approver.strip())>=2,
            'Real reviewer and explicit acceptance of recorded limitations required')
    require(args.delta_mc is not None and math.isfinite(args.delta_mc) and 0 < args.delta_mc < 1,
            'Provide positive finite clinically meaningful delta_MC on absolute Brier scale')
    require(args.target_ci_width is not None and
            math.isfinite(args.target_ci_width) and 0 < args.target_ci_width < 1,
            'Provide supported acceptable total 95% CI width on absolute Brier scale')
    require(len(args.delta_mc_rationale.strip())>=40,
            'Document clinical justification and evidence source for delta_MC (>=40 chars)')
    require(len(args.precision_rationale.strip())>=40,
            'Document target CI width/assumption justification and evidence source (>=40 chars)')
    p,m,g=audit_stage(root,args.run_id,args.stage10_run)
    contract=load_json(p/'Strategy_Estimand_and_Test_Contract.json')
    require(contract.get('primary_estimand')==PRIMARY and
            contract.get('secondary_estimands')==SEGMENTS and
            contract.get('alpha')==ALPHA,
            'Primary/secondary statistical contract differs from study protocol')
    approval=root/APPROVAL_BASE/p.name/'Stage11_Scientific_Freeze_APPROVED.json'
    require(not approval.exists(), 'Stage11 signed approval exists; never overwrite')
    write_json(approval,dict(
        stage='Stage11',run_id=p.name,protocol_date=PROTOCOL_DATE,
        status='STAGE11_CV_AND_PRECISION_PROTOCOL_FREEZE_WITH_LIMITS_PASS',
        approved_utc=datetime.now(timezone.utc).isoformat(),
        approver_declared=args.approver, not_digitally_authenticated=True,
        delta_MC_absolute_Brier=args.delta_mc,
        delta_MC_clinical_rationale_and_source=args.delta_mc_rationale,
        acceptable_CI95_total_width=args.target_ci_width,
        precision_assumptions_rationale_and_source=args.precision_rationale,
        alpha=ALPHA,
        primary_estimand=PRIMARY,
        secondary_estimands=SEGMENTS,
        main_gate_and_Holm_rule=contract['secondary_inference'],
        stage10_signed_run=SIGNED_STAGE10,
        stage11_manifest_sha256=sha256(p/'Stage11_Manifest.json'),
        stage11_code_sha256=sha256(Path(__file__).resolve()),
        stage11_output_sha256=m['output_sha256'],
        limitations=[
            'Survey t/noncentral-t power numbers conditional on hypothetical assumptions only',
            'No measured KR2024 design df, pair covariance, or power',
            'KR2024 outcomes must not influence clinical threshold, selection or model fitting',
            'Stage08-10 medical comparability and survey limits remain active',
            'I9 sensitivity only; no I9 model trained at Stage11',
            'All preprocessing/optimization/calibration fitted inside training folds at Stage12-15',
            'No after-outcome changes to primary H0, C sample, alpha, or secondary Holm gate']))
    print('STAGE11_CV_AND_PRECISION_PROTOCOL_FREEZE_WITH_LIMITS_PASS')
    print('Approval record:',approval)
    return approval


def main():
    parser=argparse.ArgumentParser(description='Stage11: KR development PSU CV, strategy delta precision, 2026-11-16 protocol')
    parser.add_argument('action',choices=['run','audit','freeze'])
    parser.add_argument('--project-root', default='.')
    parser.add_argument('--stage10-run',default=SIGNED_STAGE10)
    parser.add_argument('--run-id',default=None)
    parser.add_argument('--approver',default='')
    parser.add_argument('--delta-mc',type=float,default=None)
    parser.add_argument('--delta-mc-rationale',default='')
    parser.add_argument('--target-ci-width',type=float,default=None)
    parser.add_argument('--precision-rationale',default='')
    parser.add_argument('--accept-with-limits',action='store_true')
    a=parser.parse_args()
    root=Path(a.project_root).expanduser().resolve()
    require((root/'02_Raw_Data_READ_ONLY').is_dir() and
            (root/'13_Code_and_Environment/11_Pipeline_Execution/stages').is_dir(),
            'Use real study project root')
    if a.action=='run':
        run_stage(root,a.stage10_run)
    elif a.action=='audit':
        audit_stage(root,a.run_id,a.stage10_run)
    else:
        freeze_stage(root,a)


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,RuntimeError,ImportError,json.JSONDecodeError) as exc:
        print('STAGE11_FAILED |',exc,file=sys.stderr)
        sys.exit(2)
