#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage08 official entry point: fully automated measurement-equivalence evidence audit.

Only signed upstream manifests, official codebook HTTP(S) documentation and a bundled
KDCA methodological guide are read. No participant-level data, no 2024 outcomes,
no old audit files overwritten, no artificial human attestations.

An official page *containing a variable name* proves the variable is documented;
it does NOT by itself prove measurement equivalence. In particular, HbA1c laboratory
methods, US BP protocol switches and cross-country construct differences must not
be silently graded A. Evidence gaps lead to UNRESOLVED and block dependent gates.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import subprocess
import shutil
from urllib.parse import urlparse
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

VERSION = 'Stage08-Official'
CANONICAL_NAME = 'stage08.py'
ASSET_DIR = 'stage08_assets'
PERIODS = [
    ('US11','NHANES','2011_2012','2011','G'),
    ('US13','NHANES','2013_2014','2013','H'),
    ('US15','NHANES','2015_2016','2015','I'),
    ('US17','NHANES','2017_March2020','2017','P'),
    ('US21','NHANES','2021_2023','2021','L'),
    ('KR22','KNHANES','2022',None,None),
    ('KR23','KNHANES','2023',None,None),
    ('KR24','KNHANES','2024',None,None),
]
CODES = {x[0]: x for x in PERIODS}
CONSTRUCTS = ['AGE','SEX','BMI','WAIST','SMOKING','EDUCATION','HTN_DIAG','SBP','DBP','SEDENTARY','HBA1C']
SETS = {
 'I5': ['AGE','SEX','BMI','WAIST','SMOKING'],
 'I7': ['AGE','SEX','BMI','WAIST','SMOKING','EDUCATION','HTN_DIAG'],
 'I9': ['AGE','SEX','BMI','WAIST','SMOKING','EDUCATION','HTN_DIAG','SBP','DBP'],
 'I10':['AGE','SEX','BMI','WAIST','SMOKING','EDUCATION','HTN_DIAG','SBP','DBP','SEDENTARY'],
}
PAIRS = [
    ('US_DEV_CONSISTENCY','US11','US13','development_harmonization'),
    ('KR_DEV_CONSISTENCY','KR22','KR23','development_harmonization'),
    ('US11_TO_US15','US11','US15','us_temporal'),
    ('US13_TO_US15','US13','US15','us_temporal'),
    ('US11_TO_US17','US11','US17','us_temporal'),
    ('US13_TO_US17','US13','US17','us_temporal'),
    ('US11_TO_US21','US11','US21','us_temporal'),
    ('US13_TO_US21','US13','US21','us_temporal'),
    ('KR22_TO_KR24','KR22','KR24','kr_temporal_holdout'),
    ('KR23_TO_KR24','KR23','KR24','kr_temporal_holdout'),
    ('US11_TO_KR24','US11','KR24','us_to_kr'),
    ('US13_TO_KR24','US13','KR24','us_to_kr'),
    ('KR22_TO_US21','KR22','US21','kr_to_us'),
    ('KR23_TO_US21','KR23','US21','kr_to_us'),
    ('US15_TO_US21','US15','US21','recalibration_target_check'),
    ('US17_TO_US21','US17','US21','us_protocol_change'),
]
EXPECTED_07 = {
 ('NHANES','2011_2012'):(4104,153,6,449,4296,3942),
 ('NHANES','2013_2014'):(4378,138,2,373,4614,4260),
 ('NHANES','2015_2016'):(4163,119,5,429,4327,3993),
 ('NHANES','2017_March2020'):(6141,566,13,830,6713,5887),
 ('NHANES','2021_2023'):(4775,115,5,1414,4890,4572),
 ('KNHANES','2022'):(3963,245,112,294,4473,3874),
 ('KNHANES','2023'):(4456,371,6,285,4947,4369),
}
QC_BASE = Path('14_Quality_Control_and_Audit/02_Harmonization_QC')
SIGNED = {
 'Stage04':('Stage04','02_I5_Harmonization'),
 'Stage05':('Stage05','03_I7_Harmonization'),
 'Stage06':('Stage06','04_I10_Harmonization'),
 'Stage07':('Stage07','05_Missingness_and_Scoreability'),
}
ROOT_OUT = Path('03_Joint_Data_Harmonization/08_Measurement_Equivalence/Outputs')
ROOT_QC = Path('14_Quality_Control_and_Audit/Stage08')
OFFICIAL_DOMAIN = 'wwwn.cdc.gov'
PDF_SHA = '921818c62267bd2949dd08e7d0143ef8cd30eb3086722e696481aa162ba42ce3'
TXT_SHA = 'ea3d1308949a82c9143566134776d414e65880fe3a26503f3f56f5c82eca1d06'


def sha(p:Path)->str:
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def check(flag:bool, message:str):
    if not flag:raise ValueError(message)


def read_json(p:Path):
    check(p.is_file(),f'FILE_NOT_FOUND: {p}')
    return json.loads(p.read_text(encoding='utf-8'))


def relpath(root:Path,p:Path)->str:
    check(p.resolve().is_relative_to(root.resolve()),f'PATH_ESCAPES_PROJECT: {p}')
    return p.resolve().relative_to(root.resolve()).as_posix()


def write_json(p:Path, obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')


def write_csv(p:Path,rows:list[dict],fields:list[str]):
    with p.open('x',newline='',encoding='utf-8-sig') as f:
        wr=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore')
        wr.writeheader();wr.writerows(rows)


def signed_stage(root:Path, stage:str, explicit_run:str|None=None)->dict:
    folder, data_folder=SIGNED[stage]
    qbase=root/QC_BASE/folder
    check(qbase.is_dir(),f'{stage}: missing QC directory: {qbase}')
    candidates=sorted(qbase.glob(f'{stage}_*/{stage}_Scientific_Freeze_APPROVED.json'))
    if explicit_run:
        candidates=[p for p in candidates if p.parent.name==explicit_run]
    check(len(candidates)==1,f'{stage}: expected exactly one signed run; found {len(candidates)}. Specify --stage07-run if needed for Stage07')
    appr_path=candidates[0]; run=appr_path.parent.name
    ver_path=appr_path.parent/f'{stage}_Verification.json'
    a=read_json(appr_path);v=read_json(ver_path)
    check(a.get('run_id')==run and v.get('run_id')==run,f'{stage}: signed run id mismatch')
    status=str(a.get('status',''))
    check(status.startswith('SCIENTIFIC_') and status.endswith('_PASS'),f'{stage}: signed status does not indicate PASS ({status})')
    check(a.get(f'{stage.lower()}_verification_sha256')==sha(ver_path),
          f'{stage}: verification digest differs from approval')
    outputs=v.get('output_sha256')
    check(isinstance(outputs,dict) and bool(outputs),f'{stage}: empty output digest manifest')
    if f'{stage.lower()}_output_sha256' in a:
        check(a[f'{stage.lower()}_output_sha256']==outputs,
              f'{stage}: approved output digest registry differs')
    datadir=root/'03_Joint_Data_Harmonization'/data_folder/run
    check(datadir.is_dir(),f'{stage}: missing output directory')
    for name,digest in outputs.items():
        check(re.fullmatch('[0-9a-fA-F]{64}',str(digest)) is not None,
              f'{stage}: bad output sha for {name}')
        p=datadir/name
        check(p.resolve().is_relative_to(datadir.resolve()),f'{stage}: path traversal in manifest')
        check(p.is_file() and sha(p)==digest,f'{stage}: output modified or missing: {name}')
    return dict(stage=stage,run_id=run,approval_status=status,
                approval_path=relpath(root,appr_path),approval_sha256=sha(appr_path),
                verification_path=relpath(root,ver_path),verification_sha256=sha(ver_path),
                output_count=len(outputs),output_base=relpath(root,datadir),
                approval=a,verification=v)


def verify_stage07(root:Path, stage07:dict)->dict:
    folder=root/stage07['output_base']
    p=folder/'Stage07_Scoreability_and_Fallback_Coverage.csv'
    check(p.is_file(),'Stage07 signed run coverage report missing')
    expected_sha=stage07['verification']['output_sha256'].get(p.name)
    check(expected_sha==sha(p),'Stage07 report hash not signed')
    with p.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    check(len(rows)==7,'Stage07 signed coverage must have exactly seven non-holdout rows')
    mapping=['clinical_best_I10_n','clinical_best_I7_n','clinical_best_I5_n',
             'clinical_unscoreable_n','hba1c_lab_observed_n','measured_I10_scoreable_n']
    actual={}
    for r in rows:
        k=(r.get('country'),r.get('period'))
        check(k in EXPECTED_07 and k not in actual,f'Stage07 unexpected/duplicated period: {k}')
        actual[k]=tuple(int(r[x]) for x in mapping)
    check(actual==EXPECTED_07,'Stage07 seven-period exact counts do not match frozen reference')
    sums=tuple(sum(actual[k][i] for k in actual) for i in range(6))
    check(sums==(31980,1707,149,4074,34260,30897),'Stage07 totals do not close')
    return {'source_file':relpath(root,p),'source_sha256':sha(p),'periods':7,
            'clinical_total':sum(sums[:4]), 'measured_hba1c':sums[4],
            'measured_i10':sums[5], 'status':'EXACT_SIGNED_COUNTS_PASS'}


def auto_access_audit(root:Path)->dict:
    base=root/'00_Project_Management/00_Pre_Experiment/03_Historical_Data_Access'
    p=base/'Outcome_Access_Log.csv'
    if not p.is_file() or p.stat().st_size==0:
        return {'status':'MISSING_ACCESS_LOG','path':p.relative_to(root).as_posix()}
    with p.open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    if not rows:
        return {'status':'EMPTY_ACCESS_LOG','path':relpath(root,p),'sha256':sha(p)}
    # Historical exposure is disclosed, never reset to "never accessed".
    return {'status':'LOG_PRESERVED_CONTENT_NOT_AUTOMATICALLY_ATTESTED',
            'path':relpath(root,p),'sha256':sha(p),'entries':len(rows),
            'historical_access_not_claimed_absent':True}


def codebook_specs(code:str,key:str)->tuple[str,list[str],str,str,str]:
    period=CODES[code]
    if code.startswith('KR'):
        fields={
         'AGE':['age'],'SEX':['sex'],'BMI':['HE_BMI'],'WAIST':['HE_wc'],
         'SMOKING':['BS1_1','BS3_1'],'EDUCATION':['edu'],
         'HTN_DIAG':['DI1_dg'],'SBP':['HE_sbp'],'DBP':['HE_dbp'],
         'SEDENTARY':['BE8_1','BE8_2'],'HBA1C':['HE_HbA1c']}
        units={'AGE':'years','SEX':'binary','BMI':'kg/m2','WAIST':'cm',
               'SMOKING':'binary_derived','EDUCATION':'3_level_derived',
               'HTN_DIAG':'binary','SBP':'mmHg','DBP':'mmHg',
               'SEDENTARY':'min/day_derived','HBA1C':'%'}
        proto={'AGE':'KR_AGE_RELEASING_POLICY_VERIFY','SEX':'KR_RECORDED_SEX',
               'BMI':'KR_EXAM_BMI','WAIST':'KR_EXAM_WAIST',
               'SMOKING':'KR_BS1_BS3_100_CIGARETTES','EDUCATION':'KR_COLLEGE_GRADUATE',
               'HTN_DIAG':'KR_PHYSICIAN_DIAGNOSIS',
               'SBP':'KR_BP_2ND_3RD_PUBLISHED_MEAN','DBP':'KR_BP_2ND_3RD_PUBLISHED_MEAN',
               'SEDENTARY':'KR_SITTING_OR_LYING_EXCLUDING_SLEEP',
               'HBA1C':'KR_LAB_METHOD_REQUIRES_ANALYTIC_PROTOCOL'}
        return ('KDCA_OFFICIAL_GUIDE_2022_2024',fields[key],units[key],proto[key],
                'Bundled KDCA raw-data user guide (2026-07 revision; metadata only for KR2024)')
    year,suffix=period[3],period[4]
    spec={
        'AGE':('DEMO',['RIDAGEYR'],'years','US_AGE_80PLUS_TOPCODE'),
        'SEX':('DEMO',['RIAGENDR'],'binary','US_RECORDED_SEX'),
        'BMI':('BMX',['BMXBMI'],'kg/m2','US_EXAM_BMI'),
        'WAIST':('BMX',['BMXWAIST'],'cm','US_EXAM_WAIST'),
        'SMOKING':('SMQ',['SMQ020','SMQ040'],'binary_derived','US_100_CIGARETTE_AND_CURRENT'),
        'EDUCATION':('DEMO',['DMDEDUC2'],'3_level_derived','US_SOME_COLLEGE_GROUP'),
        'HTN_DIAG':('BPQ',['BPQ020'],'binary','US_HEALTH_PROFESSIONAL_TOLD'),
        'SBP':('BPXO' if code in ('US17','US21') else 'BPX',
               ['BPXOSY1'] if code in ('US17','US21') else ['BPXSY1'],
               'mmHg','US_OSCILLOMETRIC_VALID_PAIR_ALL_READINGS' if code in ('US17','US21') else 'US_AUSCULTATORY_VALID_PAIR_ALL_READINGS'),
        'DBP':('BPXO' if code in ('US17','US21') else 'BPX',
               ['BPXODI1'] if code in ('US17','US21') else ['BPXDI1'],
               'mmHg','US_OSCILLOMETRIC_VALID_PAIR_ALL_READINGS' if code in ('US17','US21') else 'US_AUSCULTATORY_VALID_PAIR_ALL_READINGS'),
        'SEDENTARY':('PAQ',['PAD680'],'min/day','US_PAD680_TYPI_DAY_WITH_PROBES'),
        'HBA1C':('GHB',['LBXGH'],'%','US_GHB_LAB_METHOD_REQUIRES_ANALYTIC_PROTOCOL'),
    }
    module,fields,unit,proto=spec[key]
    filename=f'P_{module}' if code=='US17' else f'{module}_{suffix}'
    url=f'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/{year}/DataFiles/{filename}.htm'
    return url,fields,unit,proto,'CDC NHANES official data documentation and codebook'


def _download_cdc(url:str, timeout:int=18)->tuple[str,bytes]:
    """Two independent TLS-VERIFIED clients; never disable certificate validation.

    curl is a fallback for macOS Python SSL chain problems. No shell execution.
    """
    if urlparse(url).scheme!='https' or urlparse(url).netloc.lower()!='wwwn.cdc.gov':
        return 'UNTRUSTED_DOMAIN',b''
    errors=[]
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (Stage08 measurement-equivalence audit)'})
        with urllib.request.urlopen(req,timeout=timeout) as r:
            actual=urlparse(r.url)
            if actual.scheme!='https' or actual.netloc.lower()!='wwwn.cdc.gov':
                return 'UNTRUSTED_REDIRECT',b''
            body=r.read(4_000_001)
        if 2000<=len(body)<=4_000_000:return 'PYTHON_TLS_FETCH_OK',body
        errors.append('PYTHON_BODY_SIZE_INVALID')
    except Exception as e:
        errors.append('PYTHON_'+type(e).__name__+':'+str(e)[:100])
    if shutil.which('curl'):
        try:
            cp=subprocess.run(['curl','--fail','--silent','--show-error','--location',
                '--max-redirs','3','--connect-timeout',str(timeout),
                '--max-time',str(timeout+12),'--retry','2',
                '--proto','=https','--proto-redir','=https',
                '--user-agent','Mozilla/5.0 (Stage08 measurement-equivalence audit)',
                '--write-out','\n__CDC_EFFECTIVE_URL__%{url_effective}',url],
                capture_output=True,timeout=timeout+30)
            if cp.returncode==0 and b'\n__CDC_EFFECTIVE_URL__' in cp.stdout:
                body,eff=cp.stdout.rsplit(b'\n__CDC_EFFECTIVE_URL__',1)
                actual=urlparse(eff.decode('utf-8','replace'))
                if actual.scheme=='https' and actual.netloc.lower()=='wwwn.cdc.gov' and 2000<=len(body)<=4_000_000:
                    return 'CURL_SYSTEM_TLS_FETCH_OK',body
                errors.append('CURL_DOMAIN_OR_SIZE_INVALID')
            else:errors.append('CURL_EXIT_'+str(cp.returncode)+':'+cp.stderr.decode('utf-8','replace')[:100])
        except Exception as e:errors.append('CURL_'+type(e).__name__+':'+str(e)[:100])
    else:errors.append('CURL_NOT_INSTALLED')
    return 'DOWNLOAD_FAILED|'+'|'.join(errors),b''


def get_official_text(url:str, cache:Path,offline:bool,timeout:int=18)->tuple[str,str,str]:
    """Return status / source SHA256 / parsed document text. Only CDC domain."""
    fname=hashlib.sha256(url.encode()).hexdigest()[:22]+'.html'
    p=cache/fname
    if not p.exists() and not offline:
        st,body=_download_cdc(url,timeout)
        if body:
            p.write_bytes(body)
        else:return st,'',''
    if not p.is_file():return 'OFFLINE_SOURCE_NOT_CACHED','',''
    content=p.read_bytes()
    if not (b'nhanes' in content.lower() or b'health and nutrition' in content.lower()):
        return 'NOT_RECOGNIZED_AS_CDC_CODEBOOK',sha(p),''
    raw=html.unescape(content.decode('utf-8','replace'))
    clean=re.sub(r'<script\b.*?</script>',' ',raw,flags=re.S|re.I)
    clean=re.sub(r'<style\b.*?</style>',' ',clean,flags=re.S|re.I)
    clean=re.sub(r'<[^>]+>',' ',clean)
    clean=re.sub(r'\s+',' ',clean)
    if len(clean)<1000:return 'CDC_DOCUMENT_TOO_SHORT',sha(p),''
    return 'SOURCE_READABLE_CACHED_OFFICIAL_URL',sha(p),clean


def validate_reference(pdf:Path,txt:Path)->str:
    if not(pdf.is_file() and txt.is_file()):return 'KDCA_OFFICIAL_GUIDE_BUNDLE_MISSING'
    if sha(pdf)!=PDF_SHA or sha(txt)!=TXT_SHA:return 'KDCA_GUIDE_DIGEST_MISMATCH'
    return 'OFFICIAL_KDCA_GUIDE_HASH_VERIFIED'


def build_sources(cache_results:dict,kdca_status:str,kdca_txt:str)->list[dict]:
    out=[]
    # KDCA wave IX official method-table: the same guide explicitly covers 2022–2024.
    kr_method=bool(re.search(r'HPLC[\s\S]{0,300}HLC-723G11[\s\S]{0,150}당화혈색소',kdca_txt,re.I))
    for code,country,period,_,_ in PERIODS:
        for key in CONSTRUCTS:
            url,fields,unit,proto,desc=codebook_specs(code,key)
            if code.startswith('US'):
                cstatus,csha,body=cache_results[url]
                found=all(re.search(r'Variable\s+Name\s*:\s*'+re.escape(f)+r'(?![A-Za-z0-9_])',body,re.I)
                          for f in fields)
                status='OFFICIAL_FIELD_CONFIRMED' if cstatus.startswith('SOURCE_READABLE') and found else 'OFFICIAL_EVIDENCE_UNRESOLVED'
                evidence_detail=cstatus if not found else 'Raw source fields verified in exact CDC codebook'
                digest=csha
                method_evidence=int(key=='HBA1C' and found and
                    ('hplc' in body.lower() or 'high-performance liquid chromatography' in body.lower()) and
                    'laboratory methodology' in body.lower())
                method_mention='CDC_DOC_HPLC' if method_evidence else ''
                if key=='HBA1C' and method_evidence and code=='US21':
                    method_mention='CDC_DOC_HPLC_WITH_G8_TO_D100_EQUIPMENT_CHANGE'
            else:
                found=all(re.search((r'N\(\d+(?:\.\d+)?\)\s+' if f in ('age','sex','edu') else r'(?<![A-Za-z0-9_])') + re.escape(f) +r'(?![A-Za-z0-9_])',kdca_txt)
                          for f in fields)
                status='OFFICIAL_FIELD_CONFIRMED' if kdca_status.startswith('OFFICIAL_KDCA') and found else 'OFFICIAL_EVIDENCE_UNRESOLVED'
                evidence_detail=kdca_status if not found else 'Source fields located in the exact KDCA official 2022–2024 guide'
                digest=PDF_SHA if found else ''
                method_evidence=int(key=='HBA1C' and found and kr_method)
                method_mention='KDCA_HPLC_TOSOH_HLC_723G11_2022_2024' if method_evidence else ''
            out.append(dict(country=country,period=period,period_id=code,construct_id=key,
                raw_fields=';'.join(fields),normalized_unit=unit,method_profile=proto,
                official_source=url,source_description=desc,source_sha256=digest,
                field_presence_verified=int(status=='OFFICIAL_FIELD_CONFIRMED'),
                instrument_method_documented=method_evidence,
                instrument_evidence=method_mention,
                method_invariance_verified=0,
                evidence_status=status,detail=evidence_detail,
                review_mode='AUTO_OFFICIAL_SOURCE_DOCUMENTATION',
                holdout_role='METADATA_ONLY' if code=='KR24' else 'NON_HOLDOUT'))
    return out


def grade_pair(src:dict,tgt:dict,key:str)->tuple[str,str,str]:
    """A/B/C only when supportable; never auto certify missing lab method."""
    if not(src['field_presence_verified'] and tgt['field_presence_verified']):
        return 'UNRESOLVED','OFFICIAL_CODEBOOK_FIELD_EVIDENCE_MISSING','Cannot infer comparability when at least one official source cannot be checked'
    s,t=src['method_profile'],tgt['method_profile']
    cross=src['country']!=tgt['country']
    if key=='HBA1C':
        # When both official sources document chromatography, a cautious B/C can
        # describe a documented but imperfectly comparable outcome measurement.
        # Never use A; and never confuse this with full assay traceability proof.
        if not (src.get('instrument_method_documented') and tgt.get('instrument_method_documented')):
            return 'UNRESOLVED','HBA1C_ANALYTIC_METHOD_NOT_DOCUMENTED','Both sides need official assay-method documentation, not mere variable field names'
        if src['country']!=tgt['country']:
            return 'C','CROSS_COUNTRY_HPLC_DIFFERENT_ASSAY_OR_INSTRUMENT','Both assays use chromatography, but analyzer/calibration interchangeability is not demonstrated'
        if 'US21' in (src['period_id'],tgt['period_id']):
            return 'C','US_2021_2023_G8_TO_D100_INSTRUMENT_CHANGE','CDC explicitly documents the 2021–2023 instrument change; not assumed invariant'
        if 'US17' in (src['period_id'],tgt['period_id']):
            return 'C','US_PREPANDEMIC_SECONDARY_ASSAY_CHANGES','CDC describes secondary assay changes; verify bridging and QA before pooling'
        if src['country']=='KNHANES':
            return 'B','KDCA_2022_2024_HPLC_HLC_723G11','KDCA ninth-wave guide documents the assay for 2022–2024; instrument identity is not complete comparability proof'
        return 'B','US_2011_2016_HPLC_LAB_QA','HPLC methodology documented by CDC; changes of test center and lab checks remain relevant'
    if key in ('SBP','DBP'):
        if s==t:
            return 'B','SAME_RECORDED_BP_FAMILY_AGGREGATION_REVIEW','Same documented source family; predeclared aggregation contract must still be assessed'
        return 'C','BP_DEVICE_OR_AGGREGATION_DIFFERENCE','Auscultatory/oscillometric or published 2nd-3rd vs valid-pair means differ'
    if key=='EDUCATION' and cross:
        return 'C','US_SOME_COLLEGE_VS_KR_COLLEGE_GRADUATION','Harmonized 3rd category has a known cross-national definition mismatch'
    if key=='HTN_DIAG' and cross:
        return 'C','HEALTH_PROFESSIONAL_VS_PHYSICIAN','Physician-only diagnosis and doctor/health professional disclosure differ'
    if key=='SEDENTARY':
        if cross:
            return 'C','SITTING_VS_SITTING_OR_LYING','Questionnaire wording differs (sitting versus sitting/lying)'
        if 'US21' in (src['period_id'],tgt['period_id']):
            return 'C','PAD680_REPORTED_PROBES','CDC documents changes in probes across periods'
        return 'B','SELF_REPORT_PROBES_MAY_VARY','A shared item is not enough to assert identical interview probes'
    if key=='WAIST' and cross:
        return 'C','WAIST_MEASUREMENT_SITE_NOT_VERIFIED','Unit parity does not establish anatomical landmark equivalence'
    if key=='AGE' and cross:
        return 'C','AGE_TOPCODING_DIFFERENCE_NOT_RESOLVED','Different public-use confidentiality topcoding policies not reconciled'
    if key=='SMOKING' and cross:
        return 'B','SMOKING_DERIVED_100_CIGARETTE_RULE','Both sides use the prespecified current and lifetime smoking definition'
    if key=='BMI' and cross:return 'B','BOTH_SOURCE_BMI_KG_M2','Unit matches, instrumentation details not certified identical'
    if key=='SEX' and cross:return 'B','RELEASED_BINARY_SEX','Released two-category coding aligned by Stage04; collection mechanism may differ'
    if key=='EDUCATION':return 'B','SAME_NATIONAL_EDUCATION_RECODE','Within-country questionnaire comparability subject to codebook changes'
    if key=='HTN_DIAG':return 'B','SAME_NATIONAL_HTN_RECODE','Within-country diagnosis item; cannot infer unchanged question from field name'
    if key=='AGE':return 'B','SAME_NATIONAL_AGE_RELEASE','Within-country harmonized age measure; specific age topcoding needs confirmation'
    return 'B','SAME_CONSTRUCT_CODEBOOK_FIELDS','Variable and units exist, but identical measurement is not proven'


def audit_run(root:Path,package:Path,offline:bool,stage07_run:str|None,strict:bool)->int:
    check(root.is_dir() and (root/'03_Joint_Data_Harmonization').is_dir(),
          'project-root does not appear to be the study project')
    up=[signed_stage(root,f'Stage0{i}',stage07_run if i==7 else None) for i in range(4,8)]
    stage07_result=verify_stage07(root,up[-1])
    history=auto_access_audit(root)
    sap=root/'03_Joint_Data_Harmonization/08_Measurement_Equivalence/Review_Input/Stage08_SAP_Locked.json'
    sap_hash=''
    if sap.is_file():
        contract=read_json(sap)
        check(contract.get('i9_features')==SETS['I9'],'Stage08 existing I9 locked SAP mismatch')
        check(contract.get('primary_information_sets')==['I5','I7','I10'], 'Existing SAP primary information sets drifted')
        sap_hash=sha(sap)
    ref=(package/ASSET_DIR) if (package/ASSET_DIR).is_dir() else (package/'references')
    pdf,txt=ref/'KDCA_2022_2024_Guide.pdf',ref/'KDCA_2022_2024_Guide_pdftotext.txt'
    kdca_status=validate_reference(pdf,txt)
    kdca_txt=txt.read_text(encoding='utf-8',errors='replace') if kdca_status.startswith('OFFICIAL_KDCA') else ''
    cache=root/ROOT_QC/'Official_CDC_Codebook_Cache'
    cache.mkdir(parents=True,exist_ok=True)
    urls=sorted({codebook_specs(code,key)[0] for code,_,_,_,_ in PERIODS for key in CONSTRUCTS if code.startswith('US')})
    cache_results={}
    with ThreadPoolExecutor(max_workers=6) as pool:
        pending={pool.submit(get_official_text,url,cache,offline):url for url in urls}
        for fut in as_completed(pending):cache_results[pending[fut]]=fut.result()
    source=build_sources(cache_results,kdca_status,kdca_txt)
    check(len(source)==88,'internal 88-row contract invalid')
    by={(r['period_id'],r['construct_id']):r for r in source}
    comparisons=[]; gates=[]
    severity={'A':0,'B':1,'C':2,'D':3,'UNRESOLVED':9}
    for comparison_id,a,b,role in PAIRS:
        is_cross=CODES[a][1]!=CODES[b][1]
        by_comparison={}
        for key in CONSTRUCTS:
            x,y=by[(a,key)],by[(b,key)]
            grade,reason,detail=grade_pair(x,y,key)
            rec=dict(comparison_id=comparison_id,source_period_id=a,target_period_id=b,
                comparison_role=role,construct_id=key,automatic_grade=grade,
                automatic_reason=reason,automatic_explanation=detail,
                source_field_evidence=x['evidence_status'],target_field_evidence=y['evidence_status'],
                source_official_url=x['official_source'],target_official_url=y['official_source'],
                source_sha256=x['source_sha256'],target_sha256=y['source_sha256'],
                review_mode='AUTO_RULE_ENGINE',is_cross_country=int(is_cross))
            comparisons.append(rec);by_comparison[key]=rec
        for sname,keys in SETS.items():
            include=keys+['HBA1C']
            unresolved=[key for key in include if by_comparison[key]['automatic_grade']=='UNRESOLVED']
            worst='UNRESOLVED' if unresolved else max((by_comparison[key]['automatic_grade'] for key in include),key=severity.get)
            if unresolved:decision='PENDING_EVIDENCE'
            elif worst=='D':decision='BLOCK'
            elif worst=='C':decision='SUPPORT_ONLY' if is_cross else 'SENSITIVITY_ONLY'
            elif worst=='B':decision='PERMITTED_WITH_CAVEAT'
            else:decision='PERMITTED'
            gates.append(dict(comparison_id=comparison_id,source_period_id=a,target_period_id=b,
                information_set=sname,comparison_role=role,aggregate_grade=worst,
                decision=decision,unresolved_components=';'.join(unresolved),
                prespecified_i9_sensitivity=int(sname=='I9'),
                hba1c_is_outcome_not_feature=True))
    check(len(comparisons)==176 and len(gates)==64,'176×64 contract violated')
    run='Stage08_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    out=root/ROOT_OUT/run
    out.mkdir(parents=True,exist_ok=False)
    def csv_out(filename,records):
        write_csv(out/filename,records,list(records[0]))
    csv_out('Measurement_Equivalence_Matrix.csv',source)
    csv_out('Directional_Equivalence_Grades.csv',comparisons)
    csv_out('Information_Set_Gates.csv',gates)
    outcomes=Counter(r['evidence_status'] for r in source)
    decisions=Counter(g['decision'] for g in gates)
    all_documented=not any(r['automatic_grade']=='UNRESOLVED' for r in comparisons)
    audit={
      'stage':'Stage08','version':VERSION,'run_id':run,
      'mode':'AUTOMATED_EVIDENCE_COLLECTION_AND_DETERMINISTIC_COMPARISON_WITH_METHOD_DOCUMENTATION',
      'structural_qc':'PASS',
      'scientific_status':'AUTOMATED_EVIDENCE_AUDIT_COMPLETE_WITH_LIMITS_NOT_FORMAL_FREEZE' if all_documented else 'BLOCKED_UNRESOLVED_OFFICIAL_EVIDENCE',
      'automatic_source_rows':len(source),'automatic_comparison_rows':len(comparisons),'information_set_gates':len(gates),
      'confirmed_source_fields':sum(r['field_presence_verified'] for r in source),
      'documented_lab_methods':sum(r['instrument_method_documented'] for r in source if r['construct_id']=='HBA1C'),
      'source_evidence_summary':dict(outcomes),'decision_summary':dict(decisions),
      'signed_upstream_runs':[{'stage':r['stage'],'run_id':r['run_id'],
              'approval_path':r['approval_path'],'approval_sha256':r['approval_sha256'],
              'verification_path':r['verification_path'],'verification_sha256':r['verification_sha256'],
              'output_count':r['output_count']} for r in up],
      'stage07_signed_counts':stage07_result,
      'kr2024_access_history':history,'kr2024':'METADATA_REFERENCE_ONLY; NO_HOLDOUT_MICRODATA_READ',
      'kdca_source_status':kdca_status,'cdc_source_url_count':len(urls),
      'cdc_pages_readable':sum(cache_results[u][0]=='SOURCE_READABLE_CACHED_OFFICIAL_URL' for u in urls),
      'cdc_failure_summary':dict(Counter(v[0].split('|')[0] for v in cache_results.values() if v[0]!='SOURCE_READABLE_CACHED_OFFICIAL_URL')),
      'cdc_failures':[{'url':u,'error':v[0]} for u,v in cache_results.items() if v[0]!='SOURCE_READABLE_CACHED_OFFICIAL_URL'],
      'i9':'I7+SBP+DBP sensitivity only; not fallback nor fourth primary set',
      'manual_data_entry_required':False,
      'warning':'AUTO field existence cannot establish all methodological invariance; unresolved differences remain blocked, not fabricated PASS.',
      'protocol_change_requires_formal_governance':True,
    }
    write_json(out/'Stage08_Scientific_Gate.json',audit)
    write_json(out/'I9_Sensitivity_Contract.json', {'i9_protocol_version':'2026-11-16','registration_status':'PROTOCOL_ONLY_NOT_A_TRAINED_MODEL','algorithm_identity_rule':'COUNTRY_SPECIFIC_I10_OOF_CHAMPION','algorithm_selection_stages':{'KR':'Stage16','US':'Stage23'},'training_and_freeze_stages':{'KR':'Stage17','US':'Stage24'},'training_population':'SAME_COUNTRY_I10_COMMON_DEVELOPMENT_SAMPLE','preprocessing_and_calibration':'DEVELOPMENT_FOLDS_ONLY','algorithm_reselection_allowed':False,'separate_i9_30_model_competition_allowed':False,'holdout_outcome_training_allowed':False,'must_freeze_before':'KR2024_STAGE25_OUTCOME_ACCESS','models_per_country':1,'outside_180_core_candidate_tasks':True,'measurement_bias_causal_attribution_permitted':False,'role':'SENSITIVITY_ONLY','i9_features':SETS['I9'],'i10_features':SETS['I10'],'primary_information_sets':['I5','I7','I10'],'fallback_priority':['I10','I7','I5','NOT_SCOREABLE'],'not_routine_fallback':True,'no_holdout_outcomes_used':True,'locked_by_upstream_stage07':True})
    tracked=[out/n for n in ('Measurement_Equivalence_Matrix.csv','Directional_Equivalence_Grades.csv',
              'Information_Set_Gates.csv','Stage08_Scientific_Gate.json','I9_Sensitivity_Contract.json')]
    inputs=[pdf,txt,Path(__file__).resolve()]
    if sap.is_file():inputs.append(sap)
    history_path=root/history['path']
    if history_path.is_file():inputs.append(history_path)
    inputs.extend(root/d['approval_path'] for d in up)
    inputs.extend(root/d['verification_path'] for d in up)
    report=root/stage07_result['source_file'];inputs.append(report)
    manifest={'inputs':{str(p):sha(p) for p in inputs},
             'outputs':{relpath(root,p):sha(p) for p in tracked},
             'upstream_approval_hashes':{d['stage']:d['approval_sha256'] for d in up},
             'source_statuses':{u: {'source_status':cache_results[u][0], 'cached_sha256':cache_results[u][1]}
                                for u in urls},
             'stage08_code_sha256':sha(Path(__file__).resolve()),'i9_sap_sha256':sap_hash,
             'generated_utc':datetime.now(timezone.utc).isoformat(),'no_2024_outcome_read':True}
    write_json(out/'Stage08_Manifest.json',manifest)
    print('\n=========== Stage08 正式自动审计 ===========')
    print('上游签署 + SHA256 核验: 4/4 PASS')
    print('Stage07 七期精确核验: PASS | 临床候选:',stage07_result['clinical_total'])
    print('自动生成: 88 来源证据 / 176 方向对照 / 64 信息集门禁')
    print('已在官方文档定位来源字段:',audit['confirmed_source_fields'],'/88')
    print('KDCA 官方方法学来源:',kdca_status)
    print('CDC 有效代码本:',audit['cdc_pages_readable'],'/',len(urls))
    print('CDC 获取失败分类:',audit['cdc_failure_summary'])
    for fault in audit['cdc_failures'][:3]:print('CDC 获取诊断:',fault['url'],'->',fault['error'][:220])
    print('HbA1c 方法证据:',audit['documented_lab_methods'],'/8')
    print('信息集门禁分布:',dict(decisions))
    print('科学状态:',audit['scientific_status'])
    print('KR2024: 仅元数据；未读取2024 HbA1c/任何逐人值')
    print('新运行目录:',out)
    if strict and not all_documented:return 2
    return 0




def freeze_signed_methodology(root: Path, run_id: str | None, approver: str | None,
                              accept_with_limits: bool) -> int:
    """Immutable, caveat-aware scientific protocol approval after automatic re-audit.

    This is an operator's explicit protocol acceptance, NOT a claim of full assay
    equivalence, independent medical peer review or a cryptographic signature.
    Does not access any participant data, change prior runs, or generate scores.
    """
    root = root.resolve()
    check((root/'02_Raw_Data_READ_ONLY').is_dir() and
          (root/'13_Code_and_Environment').is_dir(), 'Invalid study project root')
    check(bool(approver and approver.strip()),
          'Formal freeze requires --approver identifying the person accepting scientific restrictions')
    check(bool(accept_with_limits),
          'Formal freeze requires explicit --accept-with-limits; no silent scientific signoff')
    check(not any(x in approver for x in ('\n','\r')), 'Invalid approver identifier')

    root_outputs=root/ROOT_OUT
    check(root_outputs.is_dir(), 'Stage08 Outputs directory missing')
    if run_id:
        check(bool(re.fullmatch(r'Stage08_[0-9]{8}T[0-9]{6}_[0-9]{6}Z',run_id)),
              'Run ID format invalid')
        chosen=root_outputs/run_id
    else:
        candidates=sorted(x for x in root_outputs.glob('Stage08_*') if
                          x.is_dir() and re.fullmatch(r'Stage08_[0-9]{8}T[0-9]{6}_[0-9]{6}Z',x.name))
        check(bool(candidates), 'No Stage08 official run to freeze')
        chosen=candidates[-1]
    check(chosen.is_dir(), f'Stage08 run missing: {chosen}')
    run_id=chosen.name
    gate_path=chosen/'Stage08_Scientific_Gate.json'
    manifest_path=chosen/'Stage08_Manifest.json'
    contract_path=chosen/'I9_Sensitivity_Contract.json'
    src_path=chosen/'Measurement_Equivalence_Matrix.csv'
    grades_path=chosen/'Directional_Equivalence_Grades.csv'
    gates_path=chosen/'Information_Set_Gates.csv'
    gate=read_json(gate_path)
    manifest=read_json(manifest_path)
    contract=read_json(contract_path)
    check(gate.get('run_id')==run_id and gate.get('stage')=='Stage08',
          'Stage08 gate does not belong to selected run')
    check(gate.get('scientific_status')==
          'AUTOMATED_EVIDENCE_AUDIT_COMPLETE_WITH_LIMITS_NOT_FORMAL_FREEZE',
          'Stage08 automated evidence audit incomplete; cannot freeze')
    check(gate.get('structural_qc')=='PASS','Stage08 structural QC not passed')

    tracked=[src_path, grades_path, gates_path, gate_path, contract_path]
    expected_outputs=manifest.get('outputs',{})
    check(isinstance(expected_outputs,dict) and
          set(expected_outputs)=={relpath(root,f) for f in tracked},
          'Stage08 output registry incomplete or unexpected')
    for output in tracked:
        check(output.is_file() and sha(output)==expected_outputs[relpath(root,output)],
              f'FROZEN_OUTPUT_CHANGED: {output.name}')

    input_hashes=manifest.get('inputs',{})
    check(isinstance(input_hashes,dict) and len(input_hashes)>=10,
          'Stage08 input SHA registry incomplete')
    for name,digest in input_hashes.items():
        item=Path(name)
        check(item.resolve().is_relative_to(root),'Manifest input path escapes study root')
        check(re.fullmatch(r'[0-9a-fA-F]{64}',str(digest)) is not None and
              item.is_file() and sha(item)==digest,
              f'FROZEN_INPUT_CHANGED: {item.name}')
    check(manifest.get('stage08_code_sha256')==sha(Path(__file__).resolve()),
          'Stage08 code changed after audit. Run the new canonical code with run --offline, then freeze that run.')
    check(manifest.get('no_2024_outcome_read') is True and
          gate.get('kr2024')=='METADATA_REFERENCE_ONLY; NO_HOLDOUT_MICRODATA_READ',
          'Protected Korea-2024 boundary mismatch')
    check(manifest.get('i9_sap_sha256','')==(
        sha(root/'03_Joint_Data_Harmonization/08_Measurement_Equivalence/Review_Input/Stage08_SAP_Locked.json')
        if (root/'03_Joint_Data_Harmonization/08_Measurement_Equivalence/Review_Input/Stage08_SAP_Locked.json').is_file() else ''),
        'Locked I9 SAP hash differs from the audited version')
    check(contract.get('i9_features')==SETS['I9'] and
          contract.get('i10_features')==SETS['I10'] and
          contract.get('primary_information_sets')==['I5','I7','I10'] and
          contract.get('not_routine_fallback') is True and
          contract.get('no_holdout_outcomes_used') is True,
          'I9 sensitivity/fallback contract not unchanged')

    # Revalidate signed ancestors and seven-period source totals. No row-level input.
    upstream=gate.get('signed_upstream_runs',[])
    check(len(upstream)==4 and [d['stage'] for d in upstream]==list(SIGNED),
          'Stage04-07 signed lineage missing')
    checked=[]
    for item in upstream:
        st=item['stage']
        actual=signed_stage(root,st,item['run_id'] if st=='Stage07' else None)
        check(actual['approval_sha256']==item['approval_sha256'] and
              actual['verification_sha256']==item['verification_sha256'],
              f'{st} upstream signed lineage mismatch')
        checked.append(actual)
    counts=verify_stage07(root,checked[-1])
    check(counts==gate.get('stage07_signed_counts') and
          counts['clinical_total']==37910 and counts['measured_hba1c']==34260 and
          counts['measured_i10']==30897, 'Stage07 signed totals changed')
    history=auto_access_audit(root)
    check(history==gate.get('kr2024_access_history') and
          history.get('status')=='LOG_PRESERVED_CONTENT_NOT_AUTOMATICALLY_ATTESTED',
          'Korea-2024 historic access declaration is missing or changed')

    # Verify the official-source cache and regenerate the entire 88-row source
    # matrix to detect copied grades or post-hoc editing.
    assets=Path(__file__).resolve().parent/ASSET_DIR
    pdf=assets/'KDCA_2022_2024_Guide.pdf'
    txt=assets/'KDCA_2022_2024_Guide_pdftotext.txt'
    check(validate_reference(pdf,txt)=='OFFICIAL_KDCA_GUIDE_HASH_VERIFIED',
          'KDCA official guide changed')
    cached=root/ROOT_QC/'Official_CDC_Codebook_Cache'
    url_manifest=manifest.get('source_statuses',{})
    check(isinstance(url_manifest,dict) and len(url_manifest)==35,
          '35 CDC documents not registered')
    source_map={}
    for url,meta in url_manifest.items():
        parsed=urlparse(url)
        check(parsed.scheme=='https' and parsed.netloc.lower()==OFFICIAL_DOMAIN,
              'CDC source URL not official HTTPS')
        status,digest,content=get_official_text(url,cached,True)
        check(status=='SOURCE_READABLE_CACHED_OFFICIAL_URL' and
              meta.get('source_status')==status and
              meta.get('cached_sha256')==digest and bool(content),
              f'CDC cache/document SHA mismatch: {url}')
        source_map[url]=(status,digest,content)
    regenerated=build_sources(source_map,'OFFICIAL_KDCA_GUIDE_HASH_VERIFIED',
                              txt.read_text(encoding='utf-8',errors='replace'))
    def load_csv(path):
        with path.open(encoding='utf-8-sig',newline='') as f:
            return list(csv.DictReader(f))
    sources=load_csv(src_path)
    comps=load_csv(grades_path)
    set_gates=load_csv(gates_path)
    check(len(sources)==88 and len(comps)==176 and len(set_gates)==64,
          'Stage08 evidence dimensions changed')
    for got, expected in zip(sources,regenerated):
        check(set(got)==set(expected) and
              all(got[k]==str(v) for k,v in expected.items()),
              'Source evidence rows do not match recomputed official-method metadata')
    by={(r['period_id'],r['construct_id']):r for r in regenerated}
    comparison_by={}
    severity={'A':0,'B':1,'C':2,'D':3,'UNRESOLVED':9}
    for row,pair in zip(comps,[p for p in PAIRS for _ in CONSTRUCTS]):
        cid,a,b,role=pair
        check(row['comparison_id']==cid and row['source_period_id']==a and
              row['target_period_id']==b and row['comparison_role']==role,
              'Directional comparison identity/order mismatch')
        key=row['construct_id']
        check(key in CONSTRUCTS,'Unknown construct')
        g,r,d=grade_pair(by[a,key],by[b,key],key)
        check(row['automatic_grade']==g and row['automatic_reason']==r and
              row['automatic_explanation']==d,
              'Directional grade differs from reproducible rules')
        comparison_by[(cid,key)]=row
    for row,pair in zip(set_gates,[p for p in PAIRS for _ in SETS]):
        cid,a,b,role=pair
        name=row['information_set']
        check(row['comparison_id']==cid and row['source_period_id']==a and
              row['target_period_id']==b and row['comparison_role']==role and
              name in SETS,'Information set gate order/identity mismatch')
        keys=SETS[name]+['HBA1C']
        grades=[comparison_by[(cid,k)]['automatic_grade'] for k in keys]
        check('UNRESOLVED' not in grades and 'D' not in grades,
              'Non-permitted information set cannot be formally frozen')
        worst=max(grades,key=severity.get)
        cross=CODES[a][1]!=CODES[b][1]
        decision=('SUPPORT_ONLY' if cross else 'SENSITIVITY_ONLY') if worst=='C' else (
                  'PERMITTED_WITH_CAVEAT' if worst=='B' else 'PERMITTED')
        check(row['aggregate_grade']==worst and row['decision']==decision and
              row['unresolved_components']=='' and
              row['prespecified_i9_sensitivity']==str(int(name=='I9')),
              'Information set gate differs from recomputed methods')
    check(gate.get('confirmed_source_fields')==88 and
          gate.get('documented_lab_methods')==8 and
          gate.get('cdc_pages_readable')==35 and
          gate.get('cdc_failure_summary')=={} and
          gate.get('cdc_failures')==[],
          'Source/equipment documentation is incomplete')
    check(gate.get('decision_summary')==dict(Counter(r['decision'] for r in set_gates)),
          'Information-set summary does not match row-level gates')

    # Explicit operator acceptance is mandatory; we do not impersonate a
    # scientist, IRB or committee. This records acceptance, not proven identity.
    qc=root/ROOT_QC/'Approvals'/run_id
    qc.mkdir(parents=True,exist_ok=True)
    destination=qc/'Stage08_Scientific_Freeze_APPROVED.json'
    check(not destination.exists(),'Stage08 scientific approval already exists; refusing to overwrite')
    approval={
        'stage':'Stage08','run_id':run_id,
        'status':'SCIENTIFIC_METHOD_FREEZE_WITH_LIMITS_PASS',
        'decision':'APPROVE_PREDECLARED_INFORMATION_SET_USE_RESTRICTIONS',
        'approval_mode':'EXPLICIT_OPERATOR_PROTOCOL_ACCEPTANCE_AFTER_AUTOMATED_REAUDIT',
        'approver_declared':approver.strip(),
        'approver_identity_cryptographically_verified':False,
        'not_independent_peer_review':True,
        'approved_utc':datetime.now(timezone.utc).isoformat(),
        'stage08_script_sha256':sha(Path(__file__).resolve()),
        'stage08_scientific_gate_sha256':sha(gate_path),
        'stage08_manifest_sha256':sha(manifest_path),
        'stage08_i9_contract_sha256':sha(contract_path),
        'stage08_output_sha256':expected_outputs,
        'stage08_upstream_approval_hashes':manifest['upstream_approval_hashes'],
        'stage07_exact_counts':counts,
        'gate_decisions_with_limits':gate['decision_summary'],
        'approved_use':'Only as permitted by each row in Information_Set_Gates.csv',
        'not_claimed':'Unconditional country/period equivalence, proven assay interchangeability, or KR2024 outcomes never accessed historically',
        'limitations_accepted':[
            'All B/C measurement and operational differences must be reported',
            'SENSITIVITY_ONLY cannot be treated as primary evidence',
            'SUPPORT_ONLY cannot be treated as confirmatory model transport',
            'I9 is predeclared sensitivity only; fallback remains I10->I7->I5',
            'Korea-2024 outcome was not read by Stage08; historical access remains separately disclosed',
            'Further design/weight and analysis-set eligibility checks remain Stage09/10 responsibilities',
        ],
        'technical_evidence_sha256':{
            'stage08_sources':sha(src_path),
            'directional_comparisons':sha(grades_path),
            'information_set_gates':sha(gates_path),
        },
        'subsequent_stage_must_validate_approval_and_all_sha256':True,
    }
    # Exclusive creation, so a second invocation will not overwrite approval.
    with destination.open('x',encoding='utf-8') as f:
        f.write(json.dumps(approval,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    print('STAGE08_SCIENTIFIC_METHOD_FREEZE_WITH_LIMITS_PASS')
    print('Signed Stage08 run:',run_id)
    print('Declared approver:',approver.strip())
    print('Gates:',gate['decision_summary'])
    print('Approval record:',destination)
    print('This is caveated protocol approval, NOT unconditional equivalence or digital identity verification.')
    return 0


def install_one_entry(root:Path, package:Path)->int:
    """Reversible migration of old Stage08 CODE; never changes prior QC/data artifacts."""
    import tempfile
    root=root.resolve()
    check((root/'02_Raw_Data_READ_ONLY').is_dir() and (root/'13_Code_and_Environment').is_dir(),
          'Invalid project root (expected the real HbA1c study project)')
    source=package/'stage08.py'
    check(source.is_file(),f'Missing official script: {source}')
    ref=package/'references'
    if not ref.is_dir():ref=package/ASSET_DIR
    required=[ref/'KDCA_2022_2024_Guide.pdf',ref/'KDCA_2022_2024_Guide_pdftotext.txt']
    check(validate_reference(*required)=='OFFICIAL_KDCA_GUIDE_HASH_VERIFIED',
          'Bundled KDCA official reference missing or digest mismatch; refuse installation')
    stages=root/'13_Code_and_Environment/11_Pipeline_Execution/stages'
    check(stages.is_dir(),f'Original pipeline stages directory not found: {stages}')
    canonical=stages/CANONICAL_NAME
    oldfiles=[p for p in stages.iterdir() if p.is_file() and
              re.fullmatch(r'(?i)stage[ _-]*0?8(?:[ _-].*)?\.py',p.name)]
    oldassets=[p for p in stages.iterdir() if p.is_dir() and
               p.name in ('stage08_auto_v2_assets','stage08_auto_v3_assets',ASSET_DIR)]
    # If identical canonical code AND current references already match, a second install is a no-op,
    # apart from safely archiving any other leftover old stage08 entry points.
    same=(canonical.is_file() and sha(canonical)==sha(source) and
          validate_reference(stages/ASSET_DIR/'KDCA_2022_2024_Guide.pdf',
                            stages/ASSET_DIR/'KDCA_2022_2024_Guide_pdftotext.txt')=='OFFICIAL_KDCA_GUIDE_HASH_VERIFIED')
    backup=root/'13_Code_and_Environment/11_Pipeline_Execution/_Stage08_Legacy_Archive'/('archive_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'))
    backup.mkdir(parents=True,exist_ok=False)
    moved=[]; tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode='wb',delete=False,dir=stages,prefix='.stage08-install-',suffix='.tmp') as o:
            tmp=Path(o.name)
            with source.open('rb') as inp:shutil.copyfileobj(inp,o)
        check(sha(tmp)==sha(source),'Installation staging file digest mismatch')
        # stage08.py is the ONE canonical active implementation; archive legacy versions, do not delete.
        for p in sorted(oldfiles+oldassets):
            if same and p in (canonical, stages/ASSET_DIR):continue
            target=backup/p.name
            check(not target.exists(),f'Backup name collision: {target}')
            os.replace(p,target)
            moved.append((target,p))
            print('ARCHIVED OLD STAGE08:',p.name)
        asset_dest=stages/ASSET_DIR
        if not same:
            shutil.copytree(ref,asset_dest)
            check(validate_reference(asset_dest/'KDCA_2022_2024_Guide.pdf',
                  asset_dest/'KDCA_2022_2024_Guide_pdftotext.txt')=='OFFICIAL_KDCA_GUIDE_HASH_VERIFIED',
                  'Installed KDCA digest check failed')
            os.replace(tmp,canonical);tmp=None
        print('STAGE08_SINGLE_ENTRY_INSTALL_PASS')
        print('Active script:',canonical)
        print('Historical scripts backup:',backup)
        print('Earlier Stage08 OUTPUTS / AUDITS: preserved unchanged')
        print('Next: python "13_Code_and_Environment/11_Pipeline_Execution/stages/stage08.py" run --project-root .')
        return 0
    except Exception:
        if tmp is not None and tmp.exists():tmp.unlink()
        if not same:
            if canonical.exists() and sha(canonical)==sha(source):canonical.unlink()
            asset_dest=stages/ASSET_DIR
            if asset_dest.exists():shutil.rmtree(asset_dest)
        for previous,restore in reversed(moved):
            if previous.exists() and not restore.exists():os.replace(previous,restore)
        raise
    finally:
        if tmp is not None and tmp.exists():tmp.unlink()


def main():
    ap=argparse.ArgumentParser(description='Stage08 UNIQUE official script: install/run; no manual 88/176 form filling')
    ap.add_argument('action',nargs='?',choices=['install','run','freeze'],default='run',help='install archives old code; run audits evidence; freeze verifies all SHA256s and records explicit limited-use approval')
    ap.add_argument('--project-root',default='.',help='project root')
    ap.add_argument('--stage07-run',default=None,help='explicit signed Stage07 run ID if needed')
    ap.add_argument('--offline',action='store_true',help='read previously cached CDC documents without network')
    ap.add_argument('--strict',action='store_true',help='nonzero exit if unresolved official evidence')
    ap.add_argument('--run-id',default=None,help='exact Stage08 audited run to sign; defaults to most recent official run')
    ap.add_argument('--approver',default=None,help='name or role of actual protocol decision-maker')
    ap.add_argument('--accept-with-limits',action='store_true',help='explicitly accept every recorded B/C limitation and sensitivity/support restriction')
    args=ap.parse_args()
    try:
        if args.action=='install':
            return install_one_entry(Path(args.project_root),Path(__file__).resolve().parent)
        if args.action=='freeze':
            return freeze_signed_methodology(Path(args.project_root), args.run_id,
                                              args.approver, args.accept_with_limits)
        return audit_run(Path(args.project_root).resolve(),Path(__file__).resolve().parent,
                         args.offline,args.stage07_run,args.strict)
    except (ValueError,OSError,KeyError,TypeError,json.JSONDecodeError,UnicodeError) as exc:
        print('STAGE08_STOP:',exc,file=sys.stderr)
        return 2

if __name__=='__main__':sys.exit(main())
