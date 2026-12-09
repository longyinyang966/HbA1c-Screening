#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 02 — HbA1c Laboratory Outcome Harmonization.

Standalone, portable Stage 02 implementation for the NHANES x KNHANES study.
Reads only Stage 01 controlled CSV.GZ outputs. Builds provisional same-survey
HbA1c labels in the seven NON-holdout periods; never reads the 2024 outcome.

IMPORTANT: "TECHNICAL_QC_PASS" does NOT mean scientific/methodological freeze.
The Korean field's unit/method, special codes, cross-period comparability, and
survey-weight contract require official documentation review in later stages.
Do not use this output as a final analysis cohort or report crude proportions
as nationally representative prevalence.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

STAGE = 'Stage 02 — HbA1c Laboratory Outcome Harmonization'
THRESHOLD = 5.7
# Technical outlier review band only, not a clinical diagnostic cutoff.
REVIEW_LOWER, REVIEW_UPPER = 2.0, 20.0
# [country, period, source filename, participant ID, HbA1c source field, input encoding, CDC URL]
SOURCES = [
    ('NHANES', '2011_2012', 'NHANES_2011_2012_linked.csv.gz', 'SEQN', 'LBXGH', 'utf-8',
     'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2011/DataFiles/GHB_G.htm'),
    ('NHANES', '2013_2014', 'NHANES_2013_2014_linked.csv.gz', 'SEQN', 'LBXGH', 'utf-8',
     'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2013/DataFiles/GHB_H.htm'),
    ('NHANES', '2015_2016', 'NHANES_2015_2016_linked.csv.gz', 'SEQN', 'LBXGH', 'utf-8',
     'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2015/DataFiles/GHB_I.htm'),
    ('NHANES', '2017_March2020', 'NHANES_2017_March2020_linked.csv.gz', 'SEQN', 'LBXGH', 'utf-8',
     'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/P_GHB.htm'),
    ('NHANES', '2021_2023', 'NHANES_2021_2023_linked.csv.gz', 'SEQN', 'LBXGH', 'utf-8',
     'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/GHB_L.htm'),
    ('KNHANES', '2022', 'KNHANES_2022_source_bytes.csv.gz', 'ID', 'HE_HbA1c', 'latin1', ''),
    ('KNHANES', '2023', 'KNHANES_2023_source_bytes.csv.gz', 'ID', 'HE_HbA1c', 'latin1', ''),
]
HOLDOUT_NAME = 'KNHANES_2024_ID_DESIGN_ONLY_HOLDOUT.csv.gz'
HOLDOUT_APPROVED = {
    'ID', 'year', 'psu', 'sex', 'age', 'age_month', 'region', 'town_t',
    'wt_hs', 'wt_itvex', 'wt_oe', 'wt_ntr', 'wt_pft', 'wt_tot', 'kstrata'
}


def root_dir() -> Path:
    # Portable on macOS, Windows, Linux; no user-specific or absolute paths.
    for directory in Path(__file__).resolve().parents:
        if (directory / '03_Joint_Data_Harmonization').is_dir() and (directory / '14_Quality_Control_and_Audit').is_dir():
            return directory
    raise RuntimeError('Cannot locate project root. Place this script inside 13_Code_and_Environment/11_Pipeline_Execution/stages/')


def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def atomic_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.part')
    with temp.open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temp, path)


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.part')
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')
    os.replace(temp, path)


def read_header(path: Path, encoding: str) -> list[str]:
    # For KR2024 this is the ONLY permitted file operation: read the header.
    with gzip.open(path, 'rt', encoding=encoding, newline='') as f:
        return next(csv.reader(f))


def prior_stage01_hashes(project: Path) -> dict[str, str]:
    f = project / '14_Quality_Control_and_Audit/01_Data_QC/Stage01/period_output_audit.csv'
    if not f.is_file():
        raise FileNotFoundError(f'Stage01 audit not found: {f.relative_to(project)}')
    with f.open(encoding='utf-8-sig', newline='') as stream:
        records = list(csv.DictReader(stream))
    found = {}
    for record in records:
        path = str(record.get('output_path', '')).strip().replace('\\', '/')
        digest = str(record.get('output_sha256', '')).strip().lower()
        if not path or not digest or path in found:
            raise RuntimeError('Stage01 period_output_audit.csv has a missing or duplicate hash entry')
        found[path] = digest
    return found


def check_inputs(project: Path) -> tuple[list[dict], Path]:
    stage01 = project / '03_Joint_Data_Harmonization/00_Stage01_Linked_Source'
    audit = (
        project
        / '14_Quality_Control_and_Audit/01_Data_QC/Stage01/Stage01_Verification.json'
    )

    if not audit.is_file():
        raise RuntimeError(
            'Corrected Stage01 must be rerun first'
        )

    record = json.loads(
        audit.read_text(encoding='utf-8')
    )

    if (
        record.get('kr2024_access_mode')
        != 'COLUMN_RESTRICTED_SOURCE_READ'
        or record.get('original_source_sha256_before_after_equal')
        is not True
    ):
        raise RuntimeError(
            'Stage01 access/integrity audit not passed'
        )

    hashes = prior_stage01_hashes(project)
    verified = []
    for country, period, filename, id_col, hb_col, encoding, reference in SOURCES:
        path = stage01 / filename
        if not path.is_file():
            raise FileNotFoundError(f'Stage01 input is missing: {path.relative_to(project)}')
        rel = path.relative_to(project).as_posix()
        actual = hash_file(path)
        if hashes.get(rel) != actual:
            raise RuntimeError(f'Stage01 SHA256 mismatch: {rel}. Do not continue until source integrity is resolved.')
        cols = read_header(path, encoding)
        if cols.count(id_col) != 1 or cols.count(hb_col) != 1:
            raise RuntimeError(f'{country} {period}: required columns {id_col}, {hb_col} are missing/ambiguous')
        verified.append({'country': country, 'period': period, 'path': rel,
                         'sha256': actual, 'id_field': id_col, 'raw_hba1c_field': hb_col,
                         'status': 'HASH_AND_FIELD_PASS'})
    holdout = stage01 / HOLDOUT_NAME
    if not holdout.is_file():
        raise FileNotFoundError(f'Protected KR2024 Stage01 input missing: {holdout.relative_to(project)}')
    rel = holdout.relative_to(project).as_posix()
    actual = hash_file(holdout)
    if hashes.get(rel) != actual:
        raise RuntimeError('KR2024 protected Stage01 input hash mismatch')
    header = read_header(holdout, 'latin1')  # HEADER ONLY; no 2024 participant rows read
    if not header or 'ID' not in header or len(header) != len(set(header)):
        raise RuntimeError('KR2024 restricted file has an invalid header')
    unexpected = set(header) - HOLDOUT_APPROVED
    if unexpected or any('hba1c' in col.lower() or 'lbxgh' in col.lower() for col in header):
        # KR2024_APPROVED_COVARIATES_V2
        unexpected_after_contract = set(unexpected) - set(('BE8_1', 'BE8_2', 'BS1_1', 'BS3_1', 'DE1_dg', 'DI1_dg', 'HE_BMI', 'HE_dbp', 'HE_dprg', 'HE_prg', 'HE_sbp', 'HE_wc', 'edu'))
        if unexpected_after_contract:
            raise RuntimeError(
                f'KR2024 holdout field isolation violated: {sorted(unexpected_after_contract)}'
            )
    verified.append({'country': 'KNHANES', 'period': '2024', 'path': rel,
                     'sha256': actual, 'id_field': 'ID', 'raw_hba1c_field': 'NOT_ACCESSED',
                     'status': 'HASH_AND_ALLOWED_HEADER_ONLY_PASS'})
    return verified, holdout


def build_labels(path: Path, country: str, period: str, id_col: str, lab_col: str, encoding: str) -> tuple[pd.DataFrame, dict]:
    # Read ONLY the participant key + source HbA1c field; no diagnosis, survey weights,
    # no additional predictors and no Korean 2024 raw data.
    data = pd.read_csv(path, compression='gzip', encoding=encoding,
                       usecols=[id_col, lab_col], low_memory=False,
                       dtype={id_col: 'string', lab_col: 'string'})
    if data.empty or data[id_col].isna().any() or data[id_col].duplicated().any():
        raise RuntimeError(f'{country} {period}: invalid Stage01 participant IDs')
    raw = data[lab_col].astype('string').str.strip()
    numeric = pd.to_numeric(raw, errors='coerce')
    missing = raw.isna() | raw.eq('').fillna(False)
    not_numeric = ~missing & numeric.isna()
    nonpositive = numeric.notna() & (numeric <= 0)
    review_extreme = numeric.notna() & ((numeric < REVIEW_LOWER) | (numeric > REVIEW_UPPER)) & ~nonpositive
    valid = numeric.notna() & ~nonpositive & ~review_extreme
    status = pd.Series('VALID_CANDIDATE', index=data.index, dtype='string')
    status.loc[missing] = 'MISSING_SOURCE'
    status.loc[not_numeric] = 'NONNUMERIC_REVIEW'
    status.loc[nonpositive] = 'NONPOSITIVE_REVIEW'
    status.loc[review_extreme] = 'EXTREME_VALUE_REVIEW'
    numeric_candidate = numeric.where(valid)
    y = pd.Series(pd.NA, index=data.index, dtype='Int64')
    y.loc[valid] = (numeric.loc[valid] >= THRESHOLD).astype('int64')
    output = pd.DataFrame({
        'country': country,
        'period': period,
        'participant_id': data[id_col],
        'hba1c_source_field': lab_col,
        'hba1c_source_raw': raw,
        'hba1c_numeric_unfiltered_for_review': numeric,
        'hba1c_percent_candidate': numeric_candidate,
        'Y_HbA1c_ge_5p7_candidate': y,
        'hba1c_qc_status': status,
    })
    count = lambda mask: int(mask.sum())
    summary = {
        'country': country, 'period': period, 'total_stage01_records': len(data),
        'source_field': lab_col, 'id_unique': 'YES',
        'valid_candidate_hba1c_n': count(valid), 'missing_source_n': count(missing),
        'nonnumeric_review_n': count(not_numeric), 'nonpositive_review_n': count(nonpositive),
        'extreme_value_review_n': count(review_extreme),
        'candidate_y1_n_UNWEIGHTED_NOT_COHORT': int(y.eq(1).sum()),
        'candidate_y0_n_UNWEIGHTED_NOT_COHORT': int(y.eq(0).sum()),
        'status': 'TECHNICAL_PASS_METHOD_FREEZE_PENDING',
    }
    if summary['valid_candidate_hba1c_n'] + sum(summary[k] for k in
        ('missing_source_n', 'nonnumeric_review_n', 'nonpositive_review_n', 'extreme_value_review_n')) != len(data):
        raise RuntimeError(f'{country} {period}: HbA1c missing/category decomposition failed')
    return output, summary


def save_label_file(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.part')
    frame.to_csv(temp, index=False, encoding='utf-8',
                 compression={'method': 'gzip', 'compresslevel': 6, 'mtime': 0})
    os.replace(temp, path)


def main() -> int:
    parser = argparse.ArgumentParser(description=STAGE)
    parser.add_argument('--dry-run', action='store_true', help='Source/hash/header checks only; no labels written')
    args = parser.parse_args()
    project = root_dir()
    verified, holdout = check_inputs(project)
    print('STAGE02_PREFLIGHT_PASS | 8 Stage01 output hashes verified; KR2024 header only', flush=True)
    if args.dry_run:
        return 0

    output_dir = project / '03_Joint_Data_Harmonization/01_Outcome_Harmonization'
    dictionary_dir = project / '03_Joint_Data_Harmonization/10_Final_Dictionaries'
    qc_dir = project / '14_Quality_Control_and_Audit/02_Harmonization_QC/Stage02'
    now = datetime.now(timezone.utc)
    run_id = 'Stage02_' + now.strftime('%Y%m%dT%H%M%S_%fZ')
    run_dir = project / '00_Project_Management/03_Stage_Registry/Runs/Stage02' / run_id
    # Each run gets a new, immutable results directory. Never overwrite earlier
    # calculations; a tiny latest-manifest pointer is updated only on success.
    outputs = output_dir / run_id
    outputs.mkdir(parents=True, exist_ok=False)
    run_dir.mkdir(parents=True, exist_ok=False)
    qc_run = qc_dir / run_id
    qc_run.mkdir(parents=True, exist_ok=False)

    try:
        summaries, methods, manifest = [], [], []
        for country, period, filename, id_col, lab_col, enc, cdc_url in SOURCES:
            frame, summary = build_labels(
                project / '03_Joint_Data_Harmonization/00_Stage01_Linked_Source' / filename,
                country, period, id_col, lab_col, enc)
            destination = outputs / f'{country}_{period}_HbA1c_candidate_outcome.csv.gz'
            save_label_file(destination, frame)
            summary['output_file'] = destination.relative_to(project).as_posix()
            summary['output_sha256'] = hash_file(destination)
            summaries.append(summary)
            manifest.append({'country':country, 'period':period,
                             'output_path': summary['output_file'],
                             'sha256': summary['output_sha256'],
                             'label_status': 'PRELIMINARY_NOT_COHORT_NOT_SURVEY_WEIGHTED'})
            methods.append({
                'country': country, 'period': period,
                'lab_source_module': 'GHB' if country == 'NHANES' else 'KNHANES annual health examination',
                'source_field': lab_col,
                'unit': 'percent_CDC_CODEBOOK' if country == 'NHANES' else 'percent_CANDIDATE_KDCA_VERIFY',
                'unit_documentation_status': 'CDC_CODEBOOK_FIELD_VERIFIED' if country == 'NHANES' else 'KDCA_CODEBOOK_REVIEW_PENDING',
                'laboratory_method_comparability': 'REVIEW_PENDING',
                'special_missing_code_confirmation': 'REVIEW_PENDING',
                'official_source_or_entry': cdc_url if cdc_url else 'https://knhanes.kdca.go.kr/knhanes/main.do',
                'clinical_label_status': 'PROVISIONAL_NOT_FROZEN',
                'reviewer_signoff': '',
            })
            print(f'{country} {period}: {len(frame)} records, {summary["valid_candidate_hba1c_n"]} usable HbA1c candidates; outcome file written', flush=True)
            del frame

        fields_qc = ['country', 'period', 'total_stage01_records', 'source_field', 'id_unique',
                     'valid_candidate_hba1c_n', 'missing_source_n', 'nonnumeric_review_n',
                     'nonpositive_review_n', 'extreme_value_review_n',
                     'candidate_y1_n_UNWEIGHTED_NOT_COHORT', 'candidate_y0_n_UNWEIGHTED_NOT_COHORT',
                     'status', 'output_file', 'output_sha256']
        atomic_csv(qc_run / 'Stage02_HbA1c_QC.csv', summaries, fields_qc)
        atomic_csv(qc_run / 'Stage02_Input_Integrity.csv', verified,
                   ['country','period','path','sha256','id_field','raw_hba1c_field','status'])
        atomic_csv(
            qc_run / 'Stage02_Method_Freeze_Blockers.csv',
            [
                {
                    'country': m['country'],
                    'period': m['period'],
                    'method_review': m['laboratory_method_comparability'],
                    'unit_review': m['unit_documentation_status'],
                    'special_code_review': m['special_missing_code_confirmation'],
                    'scientific_freeze': 'PENDING'
                }
                for m in methods
            ],
            [
                'country', 'period', 'method_review',
                'unit_review', 'special_code_review',
                'scientific_freeze'
            ]
        )
        atomic_csv(qc_run / 'Stage02_Laboratory_Method_Register.csv', methods,
                   ['country','period','lab_source_module','source_field','unit',
                    'unit_documentation_status','laboratory_method_comparability',
                    'special_missing_code_confirmation','official_source_or_entry',
                    'clinical_label_status','reviewer_signoff'])
        atomic_csv(dictionary_dir / f'{run_id}_Stage02_Candidate_Outcome_Dictionary.csv', [
            {'variable':'Y_HbA1c_ge_5p7_candidate', 'definition': '1 if valid source HbA1c percent >= 5.7; otherwise 0; missing when not valid',
             'status':'PROVISIONAL_NOT_COHORT_NOT_WEIGHTED', 'scope':'NHANES all five periods and KNHANES 2022-2023 only'},
            {'variable':'hba1c_percent_candidate', 'definition':'numeric source value in candidate percent units; review extremes flagged',
             'status':'OFFICIAL_METHOD_REVIEW_PENDING', 'scope':'NON_HOLDOUT_ONLY'},
        ], ['variable','definition','status','scope'])
        holdout_audit = {
            'country':'KNHANES', 'period':'2024', 'status':'HOLDOUT_PROTECTED',
            'stage01_input_path': holdout.relative_to(project).as_posix(),
            'accessed':'Stage01 output compressed CSV HEADER ONLY + file hash',
            'participant_rows_read':0, 'source_2024_SAS_accessed':False,
            'hba1c_column_read':False, 'hba1c_y_created':False,
            'any_2024_outcome_prevalence_calculated':False,
            'outcome_file_written':False,
            'historical_2024_access_logs_must_be_preserved':True,
        }
        atomic_json(qc_run / 'Stage02_KR2024_Holdout_Access_Audit.json', holdout_audit)
        metadata = {
            'stage':STAGE, 'run_id':run_id, 'utc_timestamp':now.isoformat(),
            'scientific_state':'TECHNICAL_QC_PASS_SCIENTIFIC_METHOD_FREEZE_PENDING',
            'stage01_input_hashes_verified':8, 'non_holdout_outcome_files':7,
            'source_lab_methods_fully_verified':False,
            'threshold_percent':THRESHOLD, 'technical_review_band_percent':[REVIEW_LOWER, REVIEW_UPPER],
            'cohort_eligibility_applied':False, 'survey_weights_applied':False,
            'kr2024_outcome_accessed':False, 'kr2024_outcome_exported':False,
            'source_code_sha256':hash_file(Path(__file__).resolve()),
            'python':sys.version, 'pandas':pd.__version__, 'platform':platform.platform(),
            'files':manifest, 'qc_directory':qc_run.relative_to(project).as_posix(),
        }
        atomic_json(run_dir / 'run_metadata.json', metadata)
        atomic_json(qc_run / 'Stage02_Verification.json', metadata)
        atomic_json(output_dir / 'Stage02_latest_manifest.json', {
            'run_id':run_id, 'status':'TECHNICAL_QC_PASS_SCIENTIFIC_METHOD_FREEZE_PENDING',
            'files':manifest, 'metadata_path':(run_dir/'run_metadata.json').relative_to(project).as_posix(),
        })
        print(f'STAGE02_TECHNICAL_QC_PASS | 7 outcome files; KR2024 protected; SCIENTIFIC_METHOD_FREEZE_PENDING | {run_id}', flush=True)
        print('QC:', qc_run.relative_to(project).as_posix(), flush=True)
        print('Output:', outputs.relative_to(project).as_posix(), flush=True)
        return 0
    except Exception:
        # Do not mark a failed run completed. Preserve partial outputs for audit.
        atomic_json(run_dir / 'FAILED_RUN.json', {
            'stage':STAGE, 'run_id':run_id,
            'status':'FAILED_PARTIAL_OUTPUTS_RETAINED',
            'note':'Run failed. Inspect terminal traceback. No completed manifest issued.',
        })
        raise


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print(f'STAGE02_FAILED | {type(error).__name__}: {error}', file=sys.stderr, flush=True)
        raise
