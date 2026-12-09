#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 01 — Raw Data Import and Participant-Level Linkage.

Reads the 40 core NHANES XPT modules and the three yearly KNHANES SAS ZIPs
in 02_Raw_Data_READ_ONLY without modifying source files. The 2024 holdout
is loaded for ID/design QC ONLY; no outcome values or statistics are exported.
This stage does not establish scientific protocol-freeze approval.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import platform
import stat
import tempfile
import shutil
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

TITLE = 'Stage 01 — Raw Data Import and Participant-Level Linkage'
PERIODS = {
    '2011_2012': ('G', 'BPX'),
    '2013_2014': ('H', 'BPX'),
    '2015_2016': ('I', 'BPX'),
    '2017_March2020': ('P', 'BPXO'),
    '2021_2023': ('L', 'BPXO'),
}
MODULES = ('DEMO', 'BMX', 'BPQ', 'BP', 'DIQ', 'GHB', 'PAQ', 'SMQ')
KR24_ALLOW = ('ID', 'year', 'psu', 'sex', 'age', 'age_month', 'region', 'town_t', 'wt_hs', 'wt_itvex', 'wt_oe', 'wt_ntr', 'wt_pft', 'wt_tot', 'kstrata', 'DE1_dg', 'HE_prg', 'HE_dprg', 'HE_BMI', 'HE_wc', 'BS1_1', 'BS3_1', 'edu', 'DI1_dg', 'HE_sbp', 'HE_dbp', 'BE8_1', 'BE8_2')


def project_root() -> Path:
    for p in Path(__file__).resolve().parents:
        if (p / '02_Raw_Data_READ_ONLY').is_dir() and (p / '13_Code_and_Environment').is_dir():
            return p
    raise RuntimeError('Cannot find project root from script location')


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def csv_report(path: Path, rows: list[dict], names: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.partial')
    with tmp.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=names, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def gzip_data(path: Path, frame: pd.DataFrame, encoding: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.partial')
    frame.to_csv(tmp, index=False, encoding=encoding,
                 compression={'method': 'gzip', 'compresslevel': 6, 'mtime': 0})
    os.replace(tmp, path)


def audit_key(frame: pd.DataFrame, key: str, scope: str):
    if key not in frame.columns:
        raise RuntimeError(f'{scope}: missing participant key {key}')
    missing = int(frame[key].isna().sum())
    duplicate = int(frame[key].duplicated().sum())
    if not len(frame) or missing or duplicate:
        raise RuntimeError(f'{scope}: empty data or invalid participant keys: missing={missing}, duplicate={duplicate}')
    return missing, duplicate


def us_sources(raw: Path):
    result = []
    for period, (suffix, bp) in PERIODS.items():
        folder = raw / 'NHANES' / period
        if not folder.is_dir() and period == '2017_March2020':
            folder = raw / 'NHANES' / '2017_Mar2020'
        if not folder.is_dir():
            raise FileNotFoundError(f'NHANES survey directory missing: {period}')
        xpts = list(folder.iterdir())
        indexed = {}
        for path in xpts:
            if path.is_file() and path.suffix.lower() == '.xpt':
                key = path.stem.upper()
                if key in indexed:
                    raise RuntimeError(f'{period}: duplicated XPT module {key}')
                indexed[key] = path
        modules = [f'P_{name}' if suffix == 'P' else f'{name}_{suffix}'
                   for name in ('DEMO', 'BMX', 'BPQ', bp, 'DIQ', 'GHB', 'PAQ', 'SMQ')]
        missing = [name for name in modules if name not in indexed]
        if missing:
            raise FileNotFoundError(f'{period} required modules absent: {missing}')
        result.append((period, [(name, indexed[name]) for name in modules],
                       sorted(set(indexed) - set(modules))))
    return result


def korea_sources(raw: Path):
    entries = []
    for year in ('2022', '2023', '2024'):
        folder = raw / 'KNHANES' / year
        if not folder.is_dir():
            raise FileNotFoundError(f'KNHANES year folder missing: {year}')
        zipped = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == '.zip')
        sas = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == '.sas7bdat')
        if zipped:
            expected = f'HN{year[-2:]}_ALL(SAS).ZIP'
            matched = [p for p in zipped if p.name.upper() == expected]
            if len(matched) != 1:
                raise RuntimeError(f'{year}: expected one {expected} but found {[p.name for p in zipped]}')
            p = matched[0]
            with zipfile.ZipFile(p) as z:
                payload = [n for n in z.namelist() if n.lower().endswith('.sas7bdat') and not n.endswith('/')]
                if len(payload) != 1:
                    raise RuntimeError(f'{year}: expected exactly one SAS dataset inside ZIP, got {payload}')
            entries.append((year, p, payload[0], 'zip'))
        elif len(sas) == 1:
            entries.append((year, sas[0], sas[0].name, 'sas'))
        else:
            raise FileNotFoundError(f'{year}: expected SAS ZIP or one SAS7BDAT dataset')
    return entries


def main():
    ap = argparse.ArgumentParser(description=TITLE)
    ap.add_argument('--dry-run', action='store_true', help='Only check input files/hash, no microdata read')
    args = ap.parse_args()
    root = project_root()
    raw = root / '02_Raw_Data_READ_ONLY'
    out = root / '03_Joint_Data_Harmonization' / '00_Stage01_Linked_Source'
    qc = root / '14_Quality_Control_and_Audit' / '01_Data_QC' / 'Stage01'
    run_id = 'Stage01_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    run = root / '00_Project_Management' / '03_Stage_Registry' / 'Runs' / 'Stage01' / run_id
    us = us_sources(raw)
    kr = korea_sources(raw)
    inventory = []
    for period, modules, extras in us:
        for module, file in modules:
            inventory.append({'country': 'NHANES', 'period': period, 'module': module,
                              'path': file.relative_to(root).as_posix(),
                              'bytes': file.stat().st_size, 'sha256': sha(file), 'internal_file': '',
                              'read_only_permission': 'YES' if not (file.stat().st_mode & (stat.S_IWUSR|stat.S_IWGRP|stat.S_IWOTH)) else 'NO'})
    for year, file, inner, kind in kr:
        inventory.append({'country': 'KNHANES', 'period': year, 'module': 'ALL',
                          'path': file.relative_to(root).as_posix(),
                          'bytes': file.stat().st_size, 'sha256': sha(file), 'internal_file': inner if kind == 'zip' else '',
                          'read_only_permission': 'YES' if not (file.stat().st_mode & (stat.S_IWUSR|stat.S_IWGRP|stat.S_IWOTH)) else 'NO'})
    assert len(inventory) == 43
    print(f'{TITLE}: found 40 XPT + 3 KNHANES year files; all SHA256 computed', flush=True)
    if args.dry_run:
        for period, _, extras in us:
            if extras:
                print(f'INFO: {period} optional modules not included in core 40: {extras}')
        print('STAGE01_PREFLIGHT_PASS | 43 files, no participant data accessed', flush=True)
        return

    run.mkdir(parents=True, exist_ok=False)
    qc.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    csv_report(qc / 'Stage01_Source_Manifest.csv', inventory,
               ['country', 'period', 'module', 'path', 'bytes', 'sha256', 'internal_file', 'read_only_permission'])
    reports, periods, overlaps = [], [], []
    for period, modules, extras in us:
        base_name, base_path = modules[0]
        wide = pd.read_sas(base_path, format='xport')
        audit_key(wide, 'SEQN', f'{period}/{base_name}')
        n0 = len(wide)
        reports.append({'country': 'NHANES', 'period': period, 'module': base_name,
                        'rows': n0, 'columns': len(wide.columns), 'null_id': 0,
                        'duplicate_id': 0, 'base_missing': 0, 'role': 'anchor_DEMO'})
        for module, path in modules[1:]:
            frame = pd.read_sas(path, format='xport')
            audit_key(frame, 'SEQN', f'{period}/{module}')
            duplicate_cols = sorted((set(wide.columns) & set(frame.columns)) - {'SEQN'})
            new_names = {c: f'{module}__{c}' for c in duplicate_cols}
            if set(new_names.values()) & (set(wide.columns) | set(frame.columns)):
                raise RuntimeError(f'{period}/{module}: column renaming collision')
            frame = frame.rename(columns=new_names)
            overlap = {'country': 'NHANES', 'period': period, 'module': module,
                       'duplicate_columns': ';'.join(duplicate_cols)}
            if duplicate_cols:
                overlaps.append(overlap)
            missed = int((~wide['SEQN'].isin(frame['SEQN'])).sum())
            reports.append({'country': 'NHANES', 'period': period, 'module': module,
                            'rows': len(frame), 'columns': len(frame.columns), 'null_id': 0,
                            'duplicate_id': 0, 'base_missing': missed, 'role': 'linked'})
            wide = wide.merge(frame, on='SEQN', how='left', validate='one_to_one', sort=False)
            if len(wide) != n0:
                raise RuntimeError(f'{period}: left join changed base row count')
            del frame
        dest = out / f'NHANES_{period}_linked.csv.gz'
        gzip_data(dest, wide, 'utf-8')
        periods.append({'country': 'NHANES', 'period': period, 'rows': len(wide),
                        'columns': len(wide.columns), 'module_count': 8,
                        'output_path': dest.relative_to(root).as_posix(),
                        'output_sha256': sha(dest), 'holdout': 'NO',
                        'status': 'TECHNICAL_PASS_FREEZE_PENDING'})
        print(f'NHANES {period}: {len(wide)} participants, 8 modules, {wide.shape[1]} columns', flush=True)
        del wide

    for year, file, inner, kind in kr:
        if year == '2024':
            try:
                import pyreadstat
            except ImportError as exc:
                raise RuntimeError(
                    'Install pyreadstat first'
                ) from exc

            with tempfile.TemporaryDirectory(
                prefix='kr24_restricted_'
            ) as tmpdir:
                sas_path = Path(tmpdir) / 'holdout.sas7bdat'

                if kind == 'zip':
                    with zipfile.ZipFile(file) as archive:
                        with archive.open(inner) as src, sas_path.open('wb') as dst:
                            shutil.copyfileobj(src, dst)
                else:
                    shutil.copyfile(file, sas_path)

                internal_sha = sha(sas_path)

                _, metadata = pyreadstat.read_sas7bdat(
                    str(sas_path),
                    metadataonly=True
                )

                cols = len(metadata.column_names)

                required_kr24 = set(['DE1_dg', 'HE_prg', 'HE_dprg', 'HE_BMI', 'HE_wc', 'BS1_1', 'BS3_1', 'edu', 'DI1_dg', 'HE_sbp', 'HE_dbp', 'BE8_1', 'BE8_2'])
                missing_kr24 = required_kr24 - set(metadata.column_names)
                if missing_kr24:
                    raise RuntimeError(
                        'KR2024 missing required columns: '
                        + ', '.join(sorted(missing_kr24))
                    )

                permitted = [
                    name for name in KR24_ALLOW
                    if name in metadata.column_names
                ]

                if 'ID' not in permitted:
                    raise RuntimeError('2024 ID missing')

                if any(
                    'hba1c' in name.lower()
                    for name in permitted
                ):
                    raise RuntimeError(
                        '2024 outcome leakage'
                    )

                narrow, _ = pyreadstat.read_sas7bdat(
                    str(sas_path),
                    usecols=permitted,
                )

                if set(narrow.columns) != set(permitted):
                    raise RuntimeError(
                        'Unexpected 2024 columns'
                    )

                narrow = narrow.loc[:, permitted]
                audit_key(narrow, 'ID', 'KNHANES/2024')

                rows, exported = narrow.shape

                reports.append({
                    'country': 'KNHANES',
                    'period': year,
                    'module': 'ALL',
                    'rows': rows,
                    'columns': cols,
                    'null_id': 0,
                    'duplicate_id': 0,
                    'base_missing': 0,
                    'role': 'restricted_ID_QC'
                })

                dest = (
                    out
                    / 'KNHANES_2024_ID_DESIGN_ONLY_HOLDOUT.csv.gz'
                )

                gzip_data(dest, narrow, 'latin1')
                del narrow

        else:
            if kind == 'zip':
                with zipfile.ZipFile(file) as archive:
                    sas_bytes = archive.read(inner)

                internal_sha = hashlib.sha256(
                    sas_bytes
                ).hexdigest()

                data = pd.read_sas(
                    io.BytesIO(sas_bytes),
                    format='sas7bdat',
                    encoding='latin1'
                )
                del sas_bytes
            else:
                internal_sha = sha(file)
                data = pd.read_sas(
                    file,
                    format='sas7bdat',
                    encoding='latin1'
                )

            audit_key(data, 'ID', f'KNHANES/{year}')
            rows, cols = data.shape

            reports.append({
                'country': 'KNHANES',
                'period': year,
                'module': 'ALL',
                'rows': rows,
                'columns': cols,
                'null_id': 0,
                'duplicate_id': 0,
                'base_missing': 0,
                'role': 'annual_all_in_one'
            })

            dest = out / f'KNHANES_{year}_source_bytes.csv.gz'
            gzip_data(dest, data, 'latin1')
            exported = cols
            del data
        periods.append({'country': 'KNHANES', 'period': year, 'rows': rows,
                        'columns': cols, 'module_count': 1,
                        'output_path': dest.relative_to(root).as_posix(),
                        'output_sha256': sha(dest),
                        'holdout': '2024_ID_DESIGN_ONLY' if year == '2024' else 'NO',
                        'status': 'TECHNICAL_PASS_FREEZE_PENDING'})
        print(f'KNHANES {year}: {rows} participants, {cols} source columns, {exported} exported', flush=True)
        if year == '2024':
            (run / 'KNHANES_2024_Technical_Access_Log.json').write_text(json.dumps({
                'access': 'COLUMN_RESTRICTED_SOURCE_READ; only permitted values decoded',
                'access_mode': 'COLUMN_RESTRICTED_SOURCE_READ',
                'note': 'Legacy filename: 14 fields include age/sex',
                'historical_access_requires_separate_reconciliation': True,
                'outcome_statistics_computed': False,
                'outcome_columns_exported': False,
                'permitted_columns': list(KR24_ALLOW),
                'source_sha256': sha(file), 'internal_sas_sha256': internal_sha,
            }, ensure_ascii=False, indent=2), encoding='utf-8')

    csv_report(qc / 'module_key_and_merge_qc.csv', reports,
               ['country', 'period', 'module', 'rows', 'columns', 'null_id', 'duplicate_id', 'base_missing', 'role'])
    csv_report(qc / 'period_output_audit.csv', periods,
               ['country', 'period', 'rows', 'columns', 'module_count', 'output_path',
                'output_sha256', 'holdout', 'status'])
    csv_report(qc / 'duplicate_column_resolution.csv', overlaps,
               ['country', 'period', 'module', 'duplicate_columns'])
    (run / 'run_metadata.json').write_text(json.dumps({
        'stage': TITLE, 'run_id': run_id,
        'status': 'TECHNICAL_PASS_SCIENTIFIC_FREEZE_PENDING',
        'raw_readonly_permission_status': 'PASS' if all(row['read_only_permission'] == 'YES' for row in inventory) else 'WARNING',
        'input_files': 43, 'periods': 8,
        'source_module_counts': {'NHANES': 40, 'KNHANES_zip_or_SAS': 3},
        'script_sha256': sha(Path(__file__).resolve()),
        'python_version': sys.version, 'pandas_version': pd.__version__,
        'system': platform.platform(),
        'KR2024': 'technical in-memory source read; only approved ID/design columns exported',
        'verified_utc': datetime.now(timezone.utc).isoformat(),
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    for item in inventory:
        if sha(root / item['path']) != item['sha256']:
            raise RuntimeError(
                f"Source changed: {item['path']}"
            )

    (qc / 'Stage01_Verification.json').write_text(
        json.dumps({
            'run_id': run_id,
            'source_file_count': 43,
            'country_period_count': 8,
            'kr2024_access_mode': 'COLUMN_RESTRICTED_SOURCE_READ',
            'original_source_sha256_before_after_equal': True,
            'scientific_freeze': 'PENDING',
            'historical_2024_access_must_be_preserved': True
        }, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )
    (qc / 'RUN_ID.txt').write_text(run_id + '\n', encoding='utf-8')
    if any(row['read_only_permission'] != 'YES' for row in inventory):
        print('READONLY_PERMISSION_WARNING | original file permissions allow writing; original bytes were not modified', flush=True)
    print('STAGE01_TECHNICAL_QC_PASS | 8 periods, 43 sources; SCIENTIFIC_FREEZE_PENDING', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, FileNotFoundError, ValueError, zipfile.BadZipFile, OSError) as exc:
        print(f'STAGE01_FAILED: {exc}', file=sys.stderr, flush=True)
        sys.exit(1)
