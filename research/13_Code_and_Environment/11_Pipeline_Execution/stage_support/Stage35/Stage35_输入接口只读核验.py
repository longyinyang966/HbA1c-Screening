#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage35 G08 | READ-ONLY upstream source / schema reconnaissance.

This is an auxiliary inspection tool, NOT the Stage35 main experiment. It never
opens respondent rows or the clinical outcome values, does not perform analysis,
and does not alter or re-run frozen stages. Only writes a metadata-only report
under 14_Quality_Control_and_Audit/Stage35/G08_Input_Inspection.

Usage (from project root):
    python Stage35_输入接口只读核验.py --mode selftest
    python Stage35_输入接口只读核验.py --mode inspect --project-root .
"""
from __future__ import annotations
import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import unittest
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

STAGE_RUNS = {
    'Stage25': 'Stage25_20261119T021331_983705Z',
    'Stage26': 'Stage26_20261119T043231_137829Z',
    'Stage28': 'Stage28_20261119T081933_755689Z',
    'Stage29': 'Stage29_20261119T124845_152538Z',
    'Stage30': 'Stage30_20261119T125510_744747Z',
    'Stage31': 'Stage31_20261119T135844_646245Z',
    'Stage32': 'Stage32_20261119T142131_210357Z',
    'Stage33': 'Stage33_20261119T160045_419235Z',
    'Stage34': 'Stage34_20261120T045956_241879Z',
}
SCORE_RUN = 'Stage34Score_20261120T045642_683997Z'
RESULTS = Path('07_Statistical_Results')
QC = Path('14_Quality_Control_and_Audit')
OUT = QC / 'Stage35/G08_Input_Inspection'
COLUMNS_NEEDED = {
    'identity': ['period', 'participant_id'],
    'target_label': ['Y_HbA1c_ge_5p7_candidate'],
    'local_probabilities': [f'p_S{i}_KR' for i in (5,7,10)] + [f'p_S{i}_US' for i in (5,7,10)],
    'survey': ['survey_stratum_key', 'survey_psu_key','evaluation_weight', 'wt_itvex','WTPH2YR'],
    'domain': ['F4'],
}
SENSITIVE_HEADERS = {'participant_id', 'Y_HbA1c_ge_5p7_candidate', 'HbA1c'}
OUT_LIMIT=100


def sha(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(4*1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()


def loadj(path):
    try:
        with path.open('r',encoding='utf-8') as f:return json.load(f)
    except (OSError,UnicodeError,json.JSONDecodeError):return None


def rel(root,path):
    return path.relative_to(root).as_posix()


def safe_file(root,path):
    return (path.is_file() and not path.is_symlink() and
            path.resolve().is_relative_to(root.resolve()))


def csv_header(path):
    opening=gzip.open if path.name.lower().endswith('.gz') else open
    with opening(path,'rt',encoding='utf-8-sig',newline='') as f:
        return next(csv.reader(f))


def schema_only(path):
    n=path.name.lower()
    try:
        if n.endswith('.csv') or n.endswith('.csv.gz'):
            return {'status':'OK','columns':csv_header(path)}
        if n.endswith('.parquet'):
            try:import pyarrow.parquet as pq
            except ImportError:return {'status':'SCHEMA_UNAVAILABLE_INSTALL_PYARROW','columns':[]}
            # Parquet metadata only, no row materialization.
            return {'status':'OK','columns':pq.ParquetFile(path).schema_arrow.names}
    except Exception as e:
        return {'status':'ERROR','reason':type(e).__name__,'columns':[]}
    return {'status':'NOT_APPLICABLE','columns':[]}


def data_like(path):
    lower=path.name.lower()
    return lower.endswith(('.csv.gz','.csv','.parquet'))


def classify_columns(cols):
    c=set(cols)
    return {name:sorted(c.intersection(keys)) for name,keys in COLUMNS_NEEDED.items()}


def stage_files(root,stage,run):
    base=root/RESULTS/stage/run
    if not base.is_dir():return {'status':'MISSING_RUN_DIRECTORY','path':rel(root,base),'files':[]}
    files=[]
    for p in sorted(base.rglob('*')):
        if len(files)>=OUT_LIMIT:break
        if not safe_file(root,p) or not data_like(p):continue
        meta=schema_only(p)
        files.append({'path':rel(root,p),'bytes':p.stat().st_size,
                      'schema_status':meta['status'], 'columns':meta['columns'],
                      'relevant_fields':classify_columns(meta['columns'])})
    return {'status':'FOUND','path':rel(root,base),'files':files,
            'list_truncated':len(files)>=OUT_LIMIT}


def stage_audit_chain(root,stage,run):
    base=root/RESULTS/stage/run
    manifest=base/(stage+'_Manifest.json')
    audit=root/QC/stage/'Independent_Audits'/run/(stage+'_Independent_Audit.json')
    freeze=root/QC/stage/'Scientific_Freeze'/run/(stage+'_Scientific_Freeze_APPROVED.json')
    result={'manifest':rel(root,manifest),'audit':rel(root,audit),
            'freeze':rel(root,freeze),'status':'MISSING', 'verified_bindings':[]}
    if not all(safe_file(root,p) for p in [manifest,audit,freeze]):
        result['missing']=[rel(root,p) for p in (manifest,audit,freeze) if not safe_file(root,p)]
        return result
    m,a,z=loadj(manifest),loadj(audit),loadj(freeze)
    if not all(isinstance(x,dict) for x in (m,a,z)):
        result['status']='UNREADABLE_JSON';return result
    mh=sha(manifest);ah=sha(audit);fh=sha(freeze)
    tests={
        'manifest_run_id':m.get('run_id')==run,
        'manifest_stage':m.get('stage')==stage,
        'audit_run_id':a.get('run_id')==run,
        'audit_binds_manifest':a.get('manifest_sha256')==mh,
        'freeze_run_id':z.get('run_id')==run,
        'freeze_binds_manifest':z.get('manifest_sha256')==mh,
        'freeze_binds_audit':z.get('audit_sha256')==ah,
        'freeze_decision_yes':z.get('decision')=='yes',
    }
    result.update({'status':'LINKED' if all(tests.values()) else 'REQUIRES_REVIEW',
                   'binding_checks':tests,
                   'manifest_sha256':mh,'audit_sha256':ah,'freeze_sha256':fh,
                   'manifest_status':str(m.get('status','')),
                   'clinical_grade':str(m.get('medical_grade',m.get('clinical_grade',''))),
                   'output_hash_entry_count':len(m.get('outputs_sha256') or m.get('output_sha256') or {}),
                   'outputs_rehashed':'NO_METADATA_INSPECTION_ONLY'})
    return result


def discover_stage27(root):
    d=root/RESULTS/'Stage27'
    if not d.is_dir():return []
    return sorted([p.name for p in d.iterdir()
                   if p.is_dir() and re.fullmatch(r'Stage27_\d{8}T\d{6}_\d{6}Z',p.name)])


def collect(root):
    if not (root/'13_Code_and_Environment').is_dir() or not (root/RESULTS).is_dir():
        raise RuntimeError('必须在 HbA1c_Information_Algorithm_Study 项目根目录运行')
    report={'tool':'Stage35_G08_METADATA_ONLY_INSPECTOR','stage':'Stage35',
            'generated_utc':datetime.now(timezone.utc).isoformat(),
            'scope':'UPSTREAM_FROZEN_RESULT_SCHEMA_ONLY_NO_RESPONDENT_ROWS',
            'no_outcome_values_read':True, 'no_source_modified':True,
            'primary_policy':'Top-20% weighted target population',
            'scenario_policies':['Top-10%','Top-30%','Top-40%'],
            'stages':{},'stage27_runs':discover_stage27(root),
            'stage34_scoring':{},'stage25_aggregate_candidate_files':[],
            'known_design_hazards':[
                'Do not pool US/KR weights or survey designs',
                'F4 coverage is conditional and NOT full-clinical-cohort scoreability',
                'Missing outcome Y is not negative Y=0',
                'Do not reuse Stage33 updating cohort for updated-model independent validation',
                'No retrospective target-based model selection or threshold optimization',
                'G08 must fix tie policy, guideline implementation and DCA thresholds before Stage35 outcome analysis',
                'Stage35 is a retrospective screening simulation, not clinical trial or causal proof',
            ]}
    runs=dict(STAGE_RUNS)
    for rid in report['stage27_runs']:
        # Scan Stage27 candidates separately; no silent selection of one run.
        name='Stage27/'+rid
        runs[name]=rid
    for s,r in runs.items():
        stage='Stage27' if s.startswith('Stage27/') else s
        data=stage_files(root,stage,r)
        chain=stage_audit_chain(root,stage,r)
        report['stages'][s]={'run_id':r,'result_directory':data['path'],
                             'files_status':data['status'],
                             'files':data['files'],
                             'list_truncated':data.get('list_truncated',False),
                             'freeze_evidence':chain}
        if s=='Stage25':
            base=root/RESULTS/stage/r
            if base.is_dir():
                for p in sorted(base.rglob('*')):
                    if not safe_file(root,p):continue
                    lname=p.name.lower()
                    if ('primary' in lname or 'paired_strategy' in lname or 'stage25_summary' in lname):
                        if p.suffix.lower() in {'.json','.csv','.gz'}:
                            report['stage25_aggregate_candidate_files'].append(rel(root,p))
    scorefreeze=root/QC/'Stage34/Scoring_Runs'/SCORE_RUN/'Stage34_Scoring_Freeze_APPROVED.json'
    scorecontract=root/QC/'Stage34/Input_Contracts/Stage34_I9_Same_Algorithm_Scoring_Contract.json'
    for key,p in [('score_contract',scorecontract),('score_freeze_candidate',scorefreeze)]:
        report['stage34_scoring'][key]={'path':rel(root,p),'exists':safe_file(root,p),
                                       'sha256':sha(p) if safe_file(root,p) else None}
    return report


def write_report(root,report):
    out=root/OUT
    out.mkdir(parents=True,exist_ok=True)
    jpath=out/'Stage35_G08_Metadata_Only_Inspection.json'
    tpath=out/'Stage35_G08_Metadata_Only_Inspection.txt'
    zpath=out/'Stage35_G08_Metadata_Only_Inspection.zip'
    with jpath.open('w',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2,sort_keys=True)
        f.write('\n')
    lines=[
        'Stage35 G08 readonly metadata inspection',
        'NO respondent rows, NO outcome values, NO frozen file modification',
        'Generated UTC: '+report['generated_utc'],
        'Stage27 candidate runs: '+(', '.join(report['stage27_runs']) or 'NONE'),
    ]
    for stage,d in report['stages'].items():
        c=d['freeze_evidence']
        lines.append(f"{stage} {d['run_id']} : {d['files_status']} / freeze={c['status']} / dataset_files={len(d['files'])}")
        if c.get('status')!='LINKED':
            lines.append('   Missing/review: '+', '.join(c.get('missing',[])))
        for entry in d['files']:
            # Only schema, no respondent content.
            cols=entry.get('columns',[])
            selected=[x for x in cols if x in (COLUMNS_NEEDED['identity']+
                  COLUMNS_NEEDED['target_label']+
                  COLUMNS_NEEDED['local_probabilities']+
                  COLUMNS_NEEDED['survey']+COLUMNS_NEEDED['domain'])]
            if selected:
                lines.append('   '+entry['path']+' :: '+', '.join(selected))
    lines.append('Stage25 aggregate candidate files:')
    lines.extend('   '+p for p in report['stage25_aggregate_candidate_files'])
    lines.append('No contents of Stage25 aggregate result files were read or modified.')
    tpath.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    with ZipFile(zpath,'w',ZIP_DEFLATED) as z:
        for p in [jpath,tpath]:z.write(p,arcname=p.name)
    print('[STAGE35_G08_METADATA_ONLY_INSPECTION_COMPLETE]')
    print('[STAGE35_REPORT]',rel(root,zpath))
    print('[STAGE35_NO_TARGET_OUTCOME_VALUES_READ]')
    for stage,d in report['stages'].items():
        print('[STAGE35_INPUT]',stage,d['files_status'],d['freeze_evidence']['status'],len(d['files']))
    print('[STAGE35_PRIMARY_AGGREGATE_CANDIDATES]',len(report['stage25_aggregate_candidate_files']))
    return zpath


class Tests(unittest.TestCase):
    def test_csv_header_reads_columns_only(self):
        with TemporaryDirectory() as td:
            p=Path(td)/'a.csv.gz'
            with gzip.open(p,'wt',encoding='utf8') as f:
                f.write('period,participant_id,Y_HbA1c_ge_5p7_candidate\n')
                f.write('private_period,PRIVATE_ID,1\n')
            cols=csv_header(p)
            self.assertEqual(cols,['period','participant_id','Y_HbA1c_ge_5p7_candidate'])
            self.assertNotIn('PRIVATE_ID',repr(schema_only(p)))
    def test_classifies_without_values(self):
        c=classify_columns(['period','p_S5_KR','F4','not_a_label'])
        self.assertEqual(c['domain'],['F4'])
        self.assertEqual(c['local_probabilities'],['p_S5_KR'])
    def test_invalid_freeze_chain_blocks_linked_status(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            p=root/RESULTS/'Stage25'/'test'/'Stage25_Manifest.json'
            p.parent.mkdir(parents=True)
            p.write_text('{"run_id":"test","stage":"Stage25"}')
            a=root/QC/'Stage25/Independent_Audits/test/Stage25_Independent_Audit.json'
            z=root/QC/'Stage25/Scientific_Freeze/test/Stage25_Scientific_Freeze_APPROVED.json'
            for x in [a,z]:
                x.parent.mkdir(parents=True)
                x.write_text('{}')
            self.assertEqual(stage_audit_chain(root,'Stage25','test')['status'],'REQUIRES_REVIEW')
    def test_stage27_candidate_regex(self):
        with TemporaryDirectory() as td:
            root=Path(td); d=root/RESULTS/'Stage27';d.mkdir(parents=True)
            (d/'Stage27_20261120T123456_123456Z').mkdir()
            (d/'Stage27_OLD').mkdir()
            self.assertEqual(discover_stage27(root),['Stage27_20261120T123456_123456Z'])


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--mode',choices=('selftest','inspect'),required=True)
    a.add_argument('--project-root',default='.')
    args=a.parse_args()
    if args.mode=='selftest':
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
        res=unittest.TextTestRunner(verbosity=2).run(suite)
        if not res.wasSuccessful():sys.exit(2)
        print('[STAGE35_READONLY_INSPECTOR_SELFTEST_PASS]',res.testsRun)
        return
    root=Path(args.project_root).resolve(strict=True)
    report=collect(root)
    write_report(root,report)

if __name__=='__main__':
    try:main()
    except Exception as ex:
        print('[STAGE35_INPUT_INSPECTION_BLOCK]',str(ex),file=sys.stderr)
        sys.exit(2)
