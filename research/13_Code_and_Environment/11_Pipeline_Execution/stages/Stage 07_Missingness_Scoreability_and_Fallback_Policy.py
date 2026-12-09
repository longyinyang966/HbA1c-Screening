#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage07 — missingness, scoreability, common-sample and fallback contracts.

Run from the project root on macOS with:
./.venv/bin/python -u '13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 07_Missingness_Scoreability_and_Fallback_Policy.py'

SCOPE
- Confirms the exact Stage06 scientific approval and all archived Stage06 output SHA256s.
- Does not fit/transform models or impute missing predictors. No label values are loaded.
- Clinical scoreability is distinct from having measured HbA1c.
- Freezes the order I10 -> I7 -> I5 -> NOT_SCOREABLE without outcome/holdout tuning.
- Marks I10-complete measured persons as the common comparison eligibility cohort,
  without asserting they have already satisfied later weight/PSU/period contracts.
- KNHANES 2024: read only ten approved non-lab predictors and status flags, and
  write restricted per-person output. No outcome or aggregate holdout summaries.
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

STAGE03_RUN = 'Stage03_20261112T052205_138610Z'
STAGE05_RUN = 'Stage05_20261112T061503_778028Z'
STAGE06_RUN = 'Stage06_20261112T065538_184009Z'

PERIODS = [
    ('NHANES', '2011_2012'),
    ('NHANES', '2013_2014'),
    ('NHANES', '2015_2016'),
    ('NHANES', '2017_March2020'),
    ('NHANES', '2021_2023'),
    ('KNHANES', '2022'),
    ('KNHANES', '2023'),
    ('KNHANES', '2024'),
]
I5 = ('I5_age_years', 'I5_female', 'I5_bmi_kg_m2',
      'I5_waist_cm', 'I5_current_smoker')
I7 = (*I5, 'I7_education_3level', 'I7_hypertension_history')
I9 = (*I7, 'I10_sbp_mmHg', 'I10_dbp_mmHg')
I10 = (*I9, 'I10_sedentary_min_day')
FEATURE_COLUMNS = ('country', 'period', 'participant_id', *I10,
                   'I5_complete', 'I7_complete', 'I9_complete', 'I10_complete',
                   'I10_bp_status', 'I10_sedentary_recode_status',
                   'I5_smoking_recode_reason', 'I7_education_recode_reason')
FALLBACK_LEVELS = ('I10', 'I7', 'I5', 'NOT_SCOREABLE')
PREDICTOR_DENYLIST = {
    'LBXGH', 'HE_HbA1c', 'HE_DM_hb', 'HE_DM_HbA1c', 'HE_GLU',
    'LBXGLU', 'LBDGLUSI', 'HE_fst', 'OGTT', 'HBA1C', 'Y', 'LABEL',
    'DIAGNOSED_AFTER_EXAM',
}
EXPECTED = {
    ('NHANES', '2011_2012'): (4712, 4263, 4257, 4121, 4104, 3942),
    ('NHANES', '2013_2014'): (4891, 4518, 4516, 4398, 4378, 4260),
    ('NHANES', '2015_2016'): (4716, 4287, 4282, 4200, 4163, 3993),
    ('NHANES', '2017_March2020'): (7550, 6720, 6707, 6178, 6141, 5887),
    ('NHANES', '2021_2023'): (6309, 4895, 4890, 4807, 4775, 4572),
    ('KNHANES', '2022'): (4614, 4320, 4208, 4168, 3963, 3874),
    ('KNHANES', '2023'): (5118, 4833, 4827, 4787, 4456, 4369),
}
EXPECTED_MEASURED = 34260
EXPECTED_MEASURED_I10 = 30897


def stop(message: str):
    raise RuntimeError(message)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def find_root() -> Path:
    for folder in Path(__file__).resolve().parents:
        if (folder / '02_Raw_Data_READ_ONLY').is_dir():
            return folder
    stop('请把Stage07 .py放进本科研项目的stages文件夹，不要直接在下载目录运行')


def verify_hash_manifest(base: Path, manifest: dict, label: str):
    if not isinstance(manifest, dict) or not manifest:
        stop(f'{label} SHA256清单不存在')
    for relative, expected in manifest.items():
        path = Path(relative)
        if path.is_absolute() or '..' in path.parts:
            stop(f'{label}存在不安全的相对路径: {relative}')
        full = base / path
        if not full.is_file() or sha256(full) != expected:
            stop(f'{label}输出哈希核验失败: {relative}')


def output_input_path(base: Path, country: str, period: str) -> Path:
    if (country, period) == ('KNHANES', '2024'):
        return base / 'HOLDOUT_2024_RESTRICTED/I10_KNHANES_2024.parquet'
    return base / f'I10_{country}_{period}.parquet'


def signed_preflight(root: Path):
    qcbase = root / '14_Quality_Control_and_Audit/02_Harmonization_QC'
    q6 = qcbase / 'Stage06' / STAGE06_RUN
    v6path = q6 / 'Stage06_Verification.json'
    a6path = q6 / 'Stage06_Scientific_Freeze_APPROVED.json'
    for p in (v6path, a6path):
        if not p.is_file():
            stop(f'上游缺少Stage06科学签署或技术QC文件: {p.name}')
    v6 = json.loads(v6path.read_text(encoding='utf-8'))
    a6 = json.loads(a6path.read_text(encoding='utf-8'))
    if v6.get('run_id') != STAGE06_RUN or a6.get('run_id') != STAGE06_RUN:
        stop('Stage06上游运行ID不一致')
    if v6.get('status') != 'TECHNICAL_QC_PASS_I10_SCIENTIFIC_REVIEW_PENDING':
        stop('Stage06原始技术QC状态不符')
    if a6.get('status') != 'SCIENTIFIC_I10_FREEZE_PASS':
        stop('Stage06科学冻结尚未被批准')
    if a6.get('stage06_verification_sha256') != sha256(v6path):
        stop('Stage06科学冻结后技术QC文件可能发生变化')
    if a6.get('stage06_output_sha256') != v6.get('output_sha256'):
        stop('Stage06批准和输出SHA注册表不一致')
    if v6.get('stage05_run_id') != STAGE05_RUN:
        stop('Stage06上游Stage05运行ID不一致')
    a5path = qcbase / 'Stage05' / STAGE05_RUN / 'Stage05_Scientific_Freeze_APPROVED.json'
    if not a5path.is_file() or sha256(a5path) != a6.get('stage05_approval_sha256'):
        stop('Stage05批准记录与Stage06签署记录不一致')
    if a6.get('KR2024_outcome_access_prohibited') is not True:
        stop('Stage06批准记录未明确禁止韩国2024结局访问')
    if a6.get('KR2024_model_selection_prohibited') is not True:
        stop('Stage06批准记录未明确禁止韩国2024模型选择')
    if a6.get('missing_values_imputed') is not False:
        stop('Stage06不应在变量协调阶段完成插补')
    for key in ('KR2024_outcome_accessed', 'KR2024_feature_distribution_reported',
                'KR2024_used_for_method_or_model_selection', 'outcomes_read_by_this_stage'):
        if v6.get(key) is not False:
            stop(f'Stage06保留集/结局保护出现异常: {key}')
    base = root / '03_Joint_Data_Harmonization/04_I10_Harmonization' / STAGE06_RUN
    verify_hash_manifest(base, v6.get('output_sha256'), 'Stage06')
    for country, period in PERIODS:
        p = output_input_path(base, country, period)
        if not p.is_file() or str(p.relative_to(base)) not in v6['output_sha256']:
            stop(f'Stage06缺少已注册I10文件: {country}/{period}')
    p3 = root / '14_Quality_Control_and_Audit/03_Cohort_QC/Stage03' / STAGE03_RUN
    v3path = p3 / 'Stage03_Verification.json'
    a3path = p3 / 'Stage03_Scientific_Freeze_APPROVED.json'
    if not v3path.is_file() or not a3path.is_file():
        stop('Stage03冻结文件不存在')
    v3 = json.loads(v3path.read_text(encoding='utf-8'))
    a3 = json.loads(a3path.read_text(encoding='utf-8'))
    if v3.get('run_id') != STAGE03_RUN or a3.get('status') != 'SCIENTIFIC_COHORT_FREEZE_PASS':
        stop('Stage03冻结状态异常')
    if a3.get('stage03_verification_sha256') != sha256(v3path):
        stop('Stage03 QC文件与签署哈希不一致')
    cohort_path = (root / '03_Joint_Data_Harmonization/02_Cohort_Eligibility' / STAGE03_RUN /
                   'Eligible_Cohort_IDs.parquet')
    if not cohort_path.is_file() or sha256(cohort_path) != v3.get('output_sha256', {}).get(cohort_path.name):
        stop('Stage03冻结的参与者ID文件哈希异常')
    ids = pd.read_parquet(cohort_path,
                          columns=['country', 'period', 'participant_id', 'hba1c_observed'])
    ids['participant_id'] = ids['participant_id'].astype('string')
    ids['period'] = ids['period'].astype('string')
    if ids.duplicated(['country', 'period', 'participant_id']).any() or ids['participant_id'].isna().any():
        stop('Stage03 ID存在缺失或重复')
    holdout_ids = ids.country.eq('KNHANES') & ids.period.eq('2024')
    if ids.loc[holdout_ids, 'hba1c_observed'].notna().any():
        stop('禁止读取或记录韩国2024 HbA1c观察状态')
    print('STAGE07_PREFLIGHT_PASS | Stage06 scientific approval and SHA256 verified', flush=True)
    return base, ids, v6, sha256(a6path), sha256(v6path), sha256(cohort_path)


def select_fallback(i5: pd.Series, i7: pd.Series, i10: pd.Series) -> pd.Series:
    # STRICT PRIORITY: a lower information set must never override an available higher one.
    values = np.select([i10.to_numpy(dtype=bool),
                        i7.to_numpy(dtype=bool),
                        i5.to_numpy(dtype=bool)], ['I10', 'I7', 'I5'],
                       default='NOT_SCOREABLE')
    return pd.Series(values, index=i5.index, dtype='string')


def prepare_period(i10path: Path, country: str, period: str, ids: pd.DataFrame):
    # Explicit allowlist: NO lab outcomes, training scores, post-diagnostic markers,
    # participant outcome or survey design values read from source feature files.
    if set(FEATURE_COLUMNS) & PREDICTOR_DENYLIST:
        stop('白名单意外包含实验室结局或泄漏特征')
    df = pd.read_parquet(i10path, columns=list(FEATURE_COLUMNS))
    if df['country'].astype('string').ne(country).any() or df['period'].astype('string').ne(period).any():
        stop(f'{country}/{period}时期或国家身份不匹配')
    df['participant_id'] = df['participant_id'].astype('string')
    if df['participant_id'].isna().any() or df['participant_id'].duplicated().any():
        stop(f'{country}/{period}参与者ID重复或缺失')
    counts = [df[list(cols)].notna().all(axis=1) for cols in (I5, I7, I9, I10)]
    for field, expected in zip(('I5_complete', 'I7_complete', 'I9_complete', 'I10_complete'), counts):
        if df[field].isna().any() or not df[field].astype('boolean').eq(expected).all():
            stop(f'{country}/{period}冻结{field}与十项实际特征不一致')
    f5, f7, f9, f10 = counts
    if (f10 & ~f9).any() or (f9 & ~f7).any() or (f7 & ~f5).any():
        stop('嵌套可评分关系违反 I10 ⊂ I9 ⊂ I7 ⊂ I5')
    eligible = ids.loc[ids.country.eq(country) & ids.period.eq(period),
                       ['participant_id', 'hba1c_observed']]
    if len(eligible) != len(df) or set(eligible.participant_id) != set(df.participant_id):
        stop(f'{country}/{period} Stage03临床候选与Stage06的ID集合不同')
    scores = df[['country', 'period', 'participant_id', *I10]].copy()
    scores['I5_scoreable'] = f5.astype('boolean')
    scores['I7_scoreable'] = f7.astype('boolean')
    scores['I9_sensitivity_scoreable'] = f9.astype('boolean')
    scores['I10_scoreable'] = f10.astype('boolean')
    scores['I5_missing_count'] = df[list(I5)].isna().sum(axis=1).astype('Int64')
    scores['I7_missing_count'] = df[list(I7)].isna().sum(axis=1).astype('Int64')
    scores['I10_missing_count'] = df[list(I10)].isna().sum(axis=1).astype('Int64')
    scores['fallback_information_set'] = select_fallback(f5, f7, f10)
    scores['is_common_I5_I7_I10_scoreable'] = f10.astype('boolean')
    scores['missing_BP_status'] = df['I10_bp_status'].astype('string')
    scores['missing_sedentary_status'] = df['I10_sedentary_recode_status'].astype('string')
    scores['smoking_recode_reason'] = df['I5_smoking_recode_reason'].astype('string')
    scores['education_recode_reason'] = df['I7_education_recode_reason'].astype('string')
    if country == 'KNHANES' and period == '2024':
        # Nothing derived from holdout is summarized or accessed beyond an allowlisted
        # per-person restricted parquet. Outcome availability and labels are not loaded.
        return scores, None, None
    merged = scores[['participant_id']].merge(eligible, on='participant_id',
                                               how='left', validate='one_to_one', indicator=True)
    if not merged['_merge'].eq('both').all() or merged['hba1c_observed'].isna().any():
        stop(f'{country}/{period} Stage03测量状态无法完整关联')
    observed = merged['hba1c_observed'].astype('boolean')
    scores['hba1c_lab_observed'] = observed.to_numpy(dtype=bool)
    scores['is_common_I10_measured'] = (f10.to_numpy(dtype=bool) & observed.to_numpy(dtype=bool))
    n = EXPECTED[(country, period)]
    actual = (len(df), int(f5.sum()), int(f7.sum()), int(f9.sum()), int(f10.sum()),
              int(scores['is_common_I10_measured'].sum()))
    if actual != n:
        stop(f'{country}/{period} 与Stage06冻结人数不一致: {actual} vs {n}')
    if scores['is_common_I10_measured'].sum() > observed.sum():
        stop('I10已测共同样本不得超出有效HbA1c人数')
    return scores, observed, df


def main():
    root = find_root()
    source, cohort, v6, approval_hash, verification_hash, cohort_hash = signed_preflight(root)
    run_id = datetime.now(timezone.utc).strftime('Stage07_%Y%m%dT%H%M%S_%fZ')
    out = root / '03_Joint_Data_Harmonization/05_Missingness_and_Scoreability' / run_id
    qc = root / '14_Quality_Control_and_Audit/02_Harmonization_QC/Stage07' / run_id
    if out.exists() or qc.exists():
        stop('Stage07输出run_id冲突，禁止覆盖历史文件')

    # Compute all non-holdout diagnostics before writing; check holdout independently.
    frames = {}
    coverage_rows, missing_rows, absent_rows, paired_rows = [], [], [], []
    total_clinical = total_measured = total_measured_I10 = 0
    restricted_seen = False
    for country, period in PERIODS:
        holdout = (country, period) == ('KNHANES', '2024')
        scores, observed, details = prepare_period(
            output_input_path(source, country, period), country, period, cohort)
        if holdout:
            if len(scores) != 5164:
                stop('韩国2024临床候选ID数不匹配')
            frames['HOLDOUT_2024_RESTRICTED/Stage07_KNHANES_2024.parquet'] = scores
            restricted_seen = True
            print('KNHANES 2024: ID/schema PASS; scoreability distribution REDACTED; outcome FORBIDDEN', flush=True)
            continue
        n = len(scores)
        nmeas = int(observed.sum())
        total_clinical += n
        total_measured += nmeas
        file_name = f'Stage07_{country}_{period}.parquet'
        frames[file_name] = scores
        fallback = scores['fallback_information_set']
        clinical_counts = fallback.value_counts().reindex(FALLBACK_LEVELS, fill_value=0)
        lab_counts = fallback[observed.to_numpy(dtype=bool)].value_counts().reindex(FALLBACK_LEVELS, fill_value=0)
        common_measured = int(scores['is_common_I10_measured'].sum())
        total_measured_I10 += common_measured
        if sum(clinical_counts) != n or sum(lab_counts) != nmeas:
            stop('fallback各级计数之和与分母不一致')
        row = {
            'country': country, 'period': period,
            'clinical_candidate_n': n, 'hba1c_lab_observed_n': nmeas,
            'clinical_I5_scoreable_n': int(scores.I5_scoreable.sum()),
            'clinical_I7_scoreable_n': int(scores.I7_scoreable.sum()),
            'clinical_I9_scoreable_n': int(scores.I9_sensitivity_scoreable.sum()),
            'clinical_I10_scoreable_n': int(scores.I10_scoreable.sum()),
            'measured_I5_scoreable_n': int((scores.I5_scoreable & observed).sum()),
            'measured_I7_scoreable_n': int((scores.I7_scoreable & observed).sum()),
            'measured_I10_scoreable_n': common_measured,
            'clinical_best_I10_n': int(clinical_counts['I10']),
            'clinical_best_I7_n': int(clinical_counts['I7']),
            'clinical_best_I5_n': int(clinical_counts['I5']),
            'clinical_unscoreable_n': int(clinical_counts['NOT_SCOREABLE']),
            'measured_best_I10_n': int(lab_counts['I10']),
            'measured_best_I7_n': int(lab_counts['I7']),
            'measured_best_I5_n': int(lab_counts['I5']),
            'measured_unscoreable_n': int(lab_counts['NOT_SCOREABLE']),
            'coverage_is_weighted': False,
            'inclusion_is_model_sample_freeze': False,
        }
        coverage_rows.append(row)
        paired_rows.append({
            'country': country, 'period': period,
            'I10_clinical_common_n': int(scores.I10_scoreable.sum()),
            'I10_lab_measured_common_n': common_measured,
            'role': 'PRELIMINARY_ELIGIBILITY_ONLY_PENDING_STAGE08_09_10',
            'shared_population_for_I5_I7_I10': True,
            'not_a_weighted_estimate': True,
        })
        missing = scores[['country', 'period', 'participant_id']].copy()
        for field in I10:
            miss = scores[field].isna()
            missing[f'missing__{field}'] = miss.to_numpy(dtype=bool)
            missing_rows.append({
                'country': country, 'period': period, 'predictor': field,
                'clinical_missing_n': int(miss.sum()),
                'measured_missing_n': int((miss & observed).sum()),
                'clinical_n': n, 'measured_n': nmeas,
                'missing_value_imputed': False,
            })
        missing['hba1c_lab_observed'] = observed.to_numpy(dtype=bool)
        missing['fallback_information_set'] = fallback
        absent_rows.append(missing)
        print(f'{country} {period}: clinical={n} I5={int(scores.I5_scoreable.sum())} '
              f'I7={int(scores.I7_scoreable.sum())} I10={int(scores.I10_scoreable.sum())} '
              f'measured_I10={common_measured} fallback=I10>I7>I5', flush=True)
    if not restricted_seen or len(coverage_rows) != 7:
        stop('没有正确隔离韩国2024或七期非保留队列不完整')
    if (total_clinical, total_measured, total_measured_I10) != (37910, 34260, 30897):
        stop(f'汇总人数与签署历史不一致: {(total_clinical, total_measured, total_measured_I10)}')
    if sum(x['clinical_I10_scoreable_n'] for x in coverage_rows) != 31980:
        stop('I10七期临床共同可评分人数与Stage06不一致')
    if sum(x['clinical_I7_scoreable_n'] for x in coverage_rows) != 33687:
        stop('I7七期临床可评分人数与Stage05不一致')
    if sum(x['clinical_I5_scoreable_n'] for x in coverage_rows) != 33836:
        stop('I5七期临床可评分人数与Stage04不一致')

    policy = {
        'stage': 'Stage07', 'policy_status': 'PREDECLARED_PENDING_SCIENTIFIC_REVIEW',
        'fallback_priority_order': ['I10', 'I7', 'I5', 'NOT_SCOREABLE'],
        'I10': list(I10), 'I7': list(I7), 'I5': list(I5),
        'rule': 'Use I10 if all 10 available; else I7 if all 7 available; else I5 if all 5 available; otherwise NOT_SCOREABLE',
        'I9_role': 'STAGE08_SENSITIVITY_ONLY_NOT_A_ROUTINE_FALLBACK',
        'no_use_of_hba1c_outcome_to_select_level': True,
        'no_holdout_data_used_to_select_rules': True,
        'no_algorithm_performance_used_to_select_rules': True,
        'clinical_scoreability_distinct_from_hba1c_measurement': True,
        'primary_paired_population': 'same participants with all I10 observed AND HbA1c measured; later survey/access contracts mandatory',
        'real_missingness_population': 'separate full clinical candidates; do not assume absent I10 risk exists',
        'simulated_missingness': 'later Stage37, restricted to I10 common sample with frozen model predictions',
        'all_missing_predictor_values_preserved': True,
        'imputation_fitted_on_full_dataset': False,
        'imputation_fitted_on_holdout': False,
        'future_imputation': {
            'model_native_nan': 'allowed only for learners with verified native NaN support',
            'default_other_models': 'within-training-fold median/mode or prespecified constant plus missing indicators',
            'categorical_encoding_and_scaling': 'fit within the corresponding training fold only',
            'mice_knn': 'not default; only registered sensitivity with resources approval',
        },
        'posterior_optimization_of_fallback_rule': 'PROHIBITED',
        'KR2024_outcome_access': 'FORBIDDEN',
        'survey_weights': 'PENDING_STAGE09',
        'final_analysis_set_lock': 'PENDING_STAGE10',
        'cross_nation_measurement_equivalence': 'PENDING_STAGE08',
    }

    out.mkdir(parents=True, exist_ok=False)
    qc.mkdir(parents=True, exist_ok=False)
    for rel, frame in frames.items():
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path, index=False)
    pd.DataFrame(coverage_rows).to_csv(out / 'Stage07_Scoreability_and_Fallback_Coverage.csv', index=False)
    pd.DataFrame(missing_rows).to_csv(out / 'Stage07_Predictor_Missingness_by_Period.csv', index=False)
    pd.DataFrame(paired_rows).to_csv(out / 'Stage07_Common_Sample_Eligibility_Registry.csv', index=False)
    pd.concat(absent_rows, ignore_index=True).to_csv(
        out / 'Stage07_Real_Missingness_Matrix.csv.gz', index=False, compression='gzip')
    (out / 'Fallback_Policy.json').write_text(json.dumps(policy, ensure_ascii=False, indent=2), encoding='utf-8')
    # No additional PyYAML dependency; fully specified scalar strings/arrays in YAML 1.2.
    yaml_text = ('# Fixed before models; scientific sign-off still pending.\n'
                 'status: PREDECLARED_PENDING_SCIENTIFIC_REVIEW\n'
                 'priority: [I10, I7, I5, NOT_SCOREABLE]\n'
                 'I10_complete: all_10_predictors_nonmissing\n'
                 'I7_complete: all_7_predictors_nonmissing\n'
                 'I5_complete: all_5_predictors_nonmissing\n'
                 'on_I10_missing: use_I7_if_all_7_available_else_I5_if_all_5_else_NOT_SCOREABLE\n'
                 'I9: sensitivity_only_no_routine_fallback\n'
                 'imputation: fit_only_in_training_fold\n'
                 'true_missingness: report_coverage_and_selection_separately\n'
                 'paired_common_sample: I10_complete_and_HbA1c_measured_before_weight_contract\n'
                 'KR2024_outcome: FORBIDDEN\n'
                 'KR2024_tuning_or_distribution_reporting: FORBIDDEN\n')
    (out / 'Fallback_Policy.yaml').write_text(yaml_text, encoding='utf-8')
    leakage = pd.DataFrame([
        {'column': f, 'role': 'PRELAB_NONLAB_PREDICTOR', 'feature_allowed': True, 'read_or_fit_outcomes': False}
        for f in I10
    ] + [
        {'column': f, 'role': 'BANNED_OUTCOME_OR_POSTDIAGNOSTIC_PROXY',
         'feature_allowed': False, 'read_or_fit_outcomes': False}
        for f in sorted(PREDICTOR_DENYLIST)
    ])
    leakage.to_csv(out / 'Stage07_Clinical_Leakage_Gate_Register.csv', index=False)
    manifest = {str(p.relative_to(out)): sha256(p) for p in sorted(out.rglob('*')) if p.is_file()}
    record = {
        'stage': 'Stage07', 'run_id': run_id,
        'status': 'TECHNICAL_QC_PASS_FALLBACK_SCIENTIFIC_REVIEW_PENDING',
        'stage06_run_id': STAGE06_RUN,
        'stage06_approval_sha256': approval_hash,
        'stage06_verification_sha256': verification_hash,
        'stage06_output_sha256': v6['output_sha256'],
        'stage03_cohort_ids_sha256': cohort_hash,
        'periods_processed': 8,
        'nonholdout_periods_reported': 7,
        'clinical_candidates_7periods': total_clinical,
        'lab_measured_7periods': total_measured,
        'clinical_I10_complete_7periods': 31980,
        'lab_measured_I10_complete_7periods': 30897,
        'fallback_policy': 'I10_TO_I7_TO_I5_ELSE_NOT_SCOREABLE',
        'outcomes_read_by_this_stage': False,
        'imputation_fitted': False,
        'KR2024_outcome_accessed': False,
        'KR2024_feature_distribution_reported': False,
        'KR2024_used_for_method_or_model_selection': False,
        'KR2024_feature_rows_protected': True,
        'survey_weights_applied': False,
        'analysis_set_finalized': False,
        'future_sensitivity_required': True,
        'output_sha256': manifest,
        'script_sha256': sha256(Path(__file__).resolve()),
        'python_version': sys.version.split()[0],
        'pandas_version': pd.__version__,
        'platform': platform.platform(),
        'finished_utc': datetime.now(timezone.utc).isoformat(),
    }
    (qc / 'Stage07_Verification.json').write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\nSTAGE07_TECHNICAL_QC_PASS | FALLBACK SCIENTIFIC_REVIEW_PENDING', flush=True)
    print('KR2024: OUTCOME_NOT_ACCESSED | DISTRIBUTIONS_REDACTED', flush=True)
    print('Clinical I10, seven periods:', 31980, flush=True)
    print('HbA1c measured + I10 complete, seven periods:', 30897, flush=True)
    print('Survey/weight and measurement equivalence: PENDING_STAGE08_09', flush=True)
    print('Output:', out.relative_to(root), flush=True)
    print('QC:', qc.relative_to(root), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(f'STAGE07_FAILED | {type(error).__name__}: {error}', file=sys.stderr, flush=True)
        raise
