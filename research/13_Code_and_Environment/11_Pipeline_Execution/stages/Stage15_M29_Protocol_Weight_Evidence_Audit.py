#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Supplementary read-only Stage15 M29 protocol/weight evidence audit.

Does not modify the sealed Stage15 run, model predictions, algorithm status,
model selection contract, or historical weight-consumption assertions.
"""
from __future__ import annotations

import hashlib
import importlib.util
import inspect
import json
import sys
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

sys.dont_write_bytecode = True

RID = 'Stage15_20261117T044605_373246Z'
CODE_SHA = '66060191f5a686a92b14da88d9d75b56b8bd1e67c3edd49c4905f243c5c23bdc'
CODE_REL = Path('13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 15_Korea_I10_30_Algorithm_Development.py')
BASE = Path('05_Modeling_and_Validation/01_Korea_Experiments')
EXPECTED_FEATURES = [
    'I5_age_years', 'I5_female', 'I5_bmi_kg_m2', 'I5_waist_cm',
    'I5_current_smoker', 'I7_education_3level', 'I7_hypertension_history',
    'I10_sbp_mmHg', 'I10_dbp_mmHg', 'I10_sedentary_min_day',
]


def need(ok, message):
    if not ok:
        raise RuntimeError('M29_STAGE15_SUPPLEMENT_STOP: ' + message)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def readj(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def main():
    root = Path.cwd().resolve()
    run = root / BASE / RID
    code = root / CODE_REL
    need(code.is_file() and digest(code) == CODE_SHA, 'official Stage15 code changed')
    need(run.is_dir(), 'official Stage15 run not found')
    manifest = readj(run / 'Stage15_Manifest.json')
    gate = readj(run / 'Stage15_Scientific_Gate.json')
    status = readj(run / 'Status_M29.json')
    plan = readj(run / 'Stage15_Prospective_Model_Plan.json')
    contract = readj(run / 'Stage15_Execution_Contract.json')
    need(manifest.get('code_sha256') == CODE_SHA and manifest.get('run_id') == RID, 'manifest lineage')
    need(contract.get('code_sha256') == CODE_SHA and contract.get('run_id') == RID, 'contract lineage')
    need(digest(run / 'Stage15_Prospective_Model_Plan.json') == contract['plan_sha256'], 'preapproved plan changed')
    need(plan.get('sample') == 'KNHANES_2022_2023_I10_COMMON_N8243', 'development population')
    need(plan.get('information_set') == 'I10', 'information set')
    need(plan.get('i10_added_fields') == EXPECTED_FEATURES[-3:], 'I10 added variables')
    need(plan.get('same_5_outer_3_inner_psu_groups') is True, 'PSU nested folds')
    need(plan.get('model_grids_identical_to_signed_stage14') is True, 'grids changed')
    need(plan.get('no_2024_access') is True and plan.get('no_I9_as_fourth_strategy') is True, 'holdout/I9 contract')
    need(plan.get('backend_validation_protocol', {}).get('M29') ==
         'PSU_GROUP_DISJOINT_EXPLICIT_TUNING_DATA_NO_BAGGING_WEIGHT_API', 'M29 training configuration')
    need(sorted(plan.get('models', {})) == [f'M{i:02d}' for i in range(1, 31)], '30 models')
    need(sum(len(m['grid']) for m in plan['models'].values()) == 84, '84 grid configurations')
    need(gate.get('I10_champion_selected') is False and gate.get('S10_selection_stage') == 'Stage16', 'early selection')
    need(gate.get('KR2024_participant_or_outcome_access') is False, 'KR2024 access')
    need(gate.get('eligible_i10_development_oof_methods') == 30, 'not all 30 eligible')
    need(status.get('method_id') == 'M29' and status.get('status') == 'SUCCEEDED'
         and status.get('selection_eligible') is True and status.get('common_n') == 8243
         and status.get('five_outer_folds') == 5, 'M29 fit/OFF eligibility')
    need(status.get('training_weight_modes') == ['WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED'], 'historical weight label changed')
    need(status.get('all_5_folds_weight_argument_submitted') is True, 'weight not forwarded in all folds')
    need(status.get('automl_backend_internal_weight_use_verified') is False, 'original evidence incorrectly upgraded')
    need(status.get('KR2024_accessed') is False, 'M29 claims KR2024 access')

    spec = importlib.util.spec_from_file_location('stage15_source_supplement', code)
    need(spec is not None and spec.loader is not None, 'Stage15 source cannot import')
    stage15 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(stage15)
    stage12path = root / stage15.ROOT_SCRIPTS / stage15.S12_NAME
    stage12 = stage15.lib_from_path(stage12path)
    need(stage12.SETS.get('I10') == EXPECTED_FEATURES, 'frozen Stage12 ten-variable mismatch')
    need(stage15.N == 8243 and stage15.BACKEND_GROUPED.__contains__('M29'), 'N/PSU grouping')
    source = code.read_text(encoding='utf-8')
    need("sample_weight='_weight_'" in source and 'weight_evaluation=True' in source,
         'source no longer forwards training weights')

    prefix = (BASE / RID).as_posix() + '/'
    files = {
        key: value for key, value in manifest['outputs'].items()
        if key.startswith(prefix) and (
            key[len(prefix):].startswith('Method_Work/M29/') or
            key[len(prefix):] in {'Status_M29.json', 'OOF_M29.csv.gz', 'Worker_M29.log'}
        )
    }
    need(len(files) >= 15, 'M29 manifest entries too few')
    for key, expected in files.items():
        path = (root / key).resolve()
        need(path.is_relative_to(run.resolve()) and path.is_file() and digest(path) == expected,
             'M29 artifact SHA failure: ' + key)

    from autogluon.tabular import TabularPredictor
    try:
        version = metadata.version('autogluon.tabular')
    except metadata.PackageNotFoundError:
        version = 'unknown'
    folds = []
    for k in range(5):
        fold = readj(run / 'Method_Work' / 'M29' / f'Outer_{k}_Meta.json')
        evidence = fold.get('internal_validation_evidence') or {}
        need(fold.get('outer_fold') == k and fold.get('training_weight_applied') is True, f'outer {k} weight flag')
        need(fold.get('train_weight_policy') == 'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED', f'outer {k} policy')
        need(fold.get('internal_split') == 'GROUPED_PSU_EXPLICIT_TUNING_DATA', f'outer {k} group protocol')
        need(evidence.get('overlap_psu_count') == 0 and evidence.get('train_psu_n', 0) > 0 and
             evidence.get('validation_psu_n', 0) > 0, f'outer {k} PSU overlap')
        path = run / 'Method_Work' / 'M29' / f'outer{k}_refit' / 'autogluon'
        need((path / 'predictor.pkl').is_file(), f'outer {k} model not found')
        p = TabularPredictor.load(str(path))
        need(p.sample_weight == '_weight_' and p.weight_evaluation is True and p.label == '_target_',
             f'outer {k} weight config')
        features = p.feature_metadata.get_features()
        need('_weight_' not in features and '_target_' not in features, f'outer {k} weight/label leakage')
        names = p.model_names()
        need(bool(names), f'outer {k} empty model list')
        per_model = []
        for model_name in names:
            # model_info is model metadata, NOT a record of arguments passed to each internal .fit.
            info = p.model_info(model_name)
            per_model.append({
                'name': model_name,
                'model_type': str(info.get('model_type', 'unknown')),
                'has_model_metadata': bool(info),
                'per_model_weight_consumption_verified': False,
                'verification_scope': 'saved model metadata, not historical fit call trace',
            })
        folds.append({
            'fold': k,
            'model_best': str(p.model_best),
            'models_count': len(names),
            'train_psu_count': evidence['train_psu_n'],
            'validation_psu_count': evidence['validation_psu_n'],
            'psu_overlap_count': 0,
            'weight_api_config_verified': True,
            'models': per_model,
        })
        print(f'M29_OUTER_{k}_SUPPLEMENT_PASS | models={len(names)} | PSU_overlap=0', flush=True)
        del p

    for key, expected in files.items():
        need(digest(root / key) == expected, 'M29 files modified while inspecting: ' + key)

    output = {
        'stage': 'Stage15', 'run_id': RID, 'algorithm': 'M29 AutoGluon',
        'audit_time_utc': datetime.now(timezone.utc).isoformat(),
        'audit_scope': 'append-only supplementary evidence; no retraining; no official Stage15 edits',
        'stage15_source_sha256': CODE_SHA,
        'stage15_manifest_sha256': digest(run / 'Stage15_Manifest.json'),
        'stage15_approved_plan_sha256': digest(run / 'Stage15_Prospective_Model_Plan.json'),
        'autogluon_installed_version': version,
        'outline_machine_checkable_conditions': {
            'I5_I7_I10_frozen_variables': 'PASS',
            'I10_sample_8243': 'PASS', '5_outer_3_inner_PSU_protocol': 'PASS',
            '30_algorithms_84_grids': 'PASS',
            'Stage16_exclusive_selection': 'PASS',
            'KR2024_holdout_not_accessed_record': 'PASS',
        },
        'm29_weight_api_forwarding': 'PASS',
        'm29_five_outer_saved_predictors': 'PASS',
        'm29_manifest_sha256_files_pass': len(files),
        'm29_brier_previous_full_stage15_audit': status['I10_oof_weighted_brier'],
        'backend_estimator_internal_sample_weight_consumption': 'UNVERIFIED',
        'scientific_limitation_action': 'RETAIN',
        'qualification_action': 'UNCHANGED',
        'may_edit_frozen_stage15_source_or_results': False,
        'fold_details': folds,
    }
    outdir = root / '14_Quality_Control_and_Audit' / 'Stage15' / 'Supplementary_Evidence'
    outdir.mkdir(parents=True, exist_ok=True)
    suffix = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    dest = outdir / f'Stage15_M29_Weight_Protocol_Evidence_{suffix}.json'
    with dest.open('x', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False, sort_keys=True)
        f.write('\n')
    print('STAGE15_M29_PROTOCOL_COMPATIBILITY_PASS')
    print('M29_EVIDENCE_HASH_PASS:', len(files))
    print('AUTOGLUON_BACKEND_WEIGHT_CONSUMPTION: UNVERIFIED')
    print('STAGE15_SCIENTIFIC_LIMITATION: RETAIN')
    print('SUPPLEMENTARY_EVIDENCE_FILE:', dest)


if __name__ == '__main__':
    main()
