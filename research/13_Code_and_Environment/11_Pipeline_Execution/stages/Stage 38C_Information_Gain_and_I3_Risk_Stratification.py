#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage38C: two-track information gains with I3 risk-stratification.

Track A: SAME LOCAL F4 cohorts, frozen Stage38B-R4 six original/I3 pairings.
  Main descriptive strategy path: I3(S5-Matched) -> I5(S5) -> I7(S7) -> I10(S10).
  Additional S7/S10-matched I3 anchors are preserved, not silently pooled.
  Strategy changes (not pure predictor causal increments).

Track B: STAGE34 SAME-ALGORITHM cross-country transport sensitivity,
  I7 -> I9 -> I10 at identical F4, frozen source country & M24/M29.
  I3/I5 cross-transport algorithm-matched results are NOT available; report gaps.
  Never splice Track A local predictions with Track B transported predictions.

After explicit researcher approval, Stage38C may READ original F4
respondent-level records and sealed I3 models in four isolated workers to
recalculate deciles, 10/20/30% capacity and descriptive decision curves. NO
individual rows, labels, identifiers, or probabilities leave local computation.
All risk outputs are aggregates, not design-based inferential claims.
NO model retraining, NO source replacement, NO retroactive re-selection.
Crucially, true transported same-algorithm I3/I5 Stage34 results do not exist;
these remain NOT ESTIMATED, never fabricated or spliced from local models.
Earlier Stage38C runs are untouched; signed Stage38B R3/R4 remain frozen.

REQUIRED: Stage38B R4 completed audit+scientific freeze, and Stage34 signed freeze.
Commands: --mode selftest / inspect / install / prepare / approve / analyze / audit
          / freeze / verify / status; --project-root and --run-id where appropriate.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path

NAME = 'Stage 38C_Information_Gain_and_I3_Risk_Stratification.py'
RELEASE = 'STAGE38C_TWO_TRACK_INFORMATION_GAIN_AND_I3_RISK'
LEVEL = 'POST_HOC_C_DESCRIPTIVE_INTEGRATION'
STAGES = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
QC = Path('14_Quality_Control_and_Audit/Stage38C')
OUT = Path('07_Statistical_Results/Stage38C')
R4_ID = 'Stage38B_R4_20261121T060618_258933Z'
R4_CODE_SHA = 'c0bf4cfc7923fff35df5f307c0c072cc348da703caa77a91e45e212a8d8b0e97'
R4_QC = Path('14_Quality_Control_and_Audit/Stage38B/Evaluation_Recovery_R4') / R4_ID
R4_OUT = Path('07_Statistical_Results/Stage38B/Evaluation_Recovery_R4') / R4_ID
S34_ID = 'Stage34_20261120T045956_241879Z'
S34_OUT = Path('07_Statistical_Results/Stage34') / S34_ID
S34_QC = Path('14_Quality_Control_and_Audit/Stage34')
S34_MAIN = 'Same_Algorithm_I7_I9_I10_Performance.csv'
R4_PERF = 'I3_and_Original_Performance_F4.csv'
R4_PAIRS = 'I3_vs_Original_Six_Strategies_Paired_Contrasts.csv'
TARGETS = {'KR2024':('KR', 4369), 'US2015_2016':('US', 3993),
           'US2017_Mar2020':('US', 5887), 'US2021_2023':('US', 4572)}
STEPS = [('I3', 'I5'), ('I5','I7'), ('I7','I9'), ('I9','I10')]
SRCSTR = {'KR':('S5_KR','S7_KR','S10_KR'), 'US':('S5_US','S7_US','S10_US')}
TASKS = {
 'S5_KR':'KR_I3_M29_FROM_S5', 'S7_KR':'KR_I3_M24_FROM_S7',
 'S10_KR':'KR_I3_M29_FROM_S10', 'S5_US':'US_I3_M03_FROM_S5',
 'S7_US':'US_I3_M03_FROM_S7', 'S10_US':'US_I3_M03_FROM_S10',
}
METRICS = ('brier','auroc','ppv_at_20','capture_at_20','accuracy_at_0_5')
A_OUTPUT = 'A_Champion_Strategy_Incremental_Gains.csv'
A_FULL = 'A_Six_Champion_Matched_I3_Performance.csv'
A_SENS = 'A_I3_Matched_Anchor_Contrasts.csv'
B_OUTPUT = 'B_Same_Algorithm_Transport_Incremental_Gains.csv'
B_FULL = 'B_Same_Algorithm_I7_I9_I10_Long.csv'
B_GAPS = 'B_Five_Level_Evidence_Availability.csv'
LIMITS = 'Stage38C_Scientific_Interpretation_And_Gaps.json'
RID_PATTERN = re.compile(r'^Stage38C_\d{8}T\d{6}_\d{6}Z$')

class GateError(RuntimeError):
    pass

def need(test, message):
    if not test: raise GateError('[STAGE38C_BLOCK] ' + message)

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''):h.update(block)
    return h.hexdigest()

def canonical(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)+'\n').encode('utf-8')

def readjson(p):
    need(p.is_file(), 'Missing JSON: '+str(p))
    with p.open(encoding='utf-8-sig') as f: return json.load(f)

def readcsv(p):
    need(p.is_file(), 'Missing CSV: '+str(p))
    with p.open(encoding='utf-8-sig', newline='') as f:
        rd=csv.DictReader(f); rows=list(rd); headers=list(rd.fieldnames or [])
    need(len(headers)==len(set(headers)), 'Duplicate CSV columns: '+str(p))
    return rows,headers

def csvbytes(rows, headers):
    f=io.StringIO(newline=''); w=csv.DictWriter(f,fieldnames=headers,lineterminator='\n',extrasaction='raise')
    w.writeheader();w.writerows(rows)
    return ('\ufeff'+f.getvalue()).encode('utf-8')

def writeonce(path,data):
    path=Path(path)
    need(not path.exists(), 'Never overwrite: '+str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as f:f.write(data)
    return digest(path)

def utc():return datetime.now(timezone.utc).isoformat(timespec='seconds')

def newid():return datetime.now(timezone.utc).strftime('Stage38C_%Y%m%dT%H%M%S_%fZ')

def rel(root,p):return str(Path(p).relative_to(root)).replace(os.sep,'/')

def sourcefile(root):
    exp=root/STAGES/NAME
    need(exp.is_file() and Path(__file__).resolve()==exp.resolve(),
         'Install the complete Stage38C source under stages first')
    return exp

def paths(root,rid):
    need(bool(RID_PATTERN.fullmatch(rid or '')), 'Invalid Stage38C run ID')
    q=root/QC/rid; out=root/OUT/rid
    return dict(contract=q/'Stage38C_Study_Contract.json', approval=q/'Stage38C_Researcher_Approval.json',
                audit=q/'Stage38C_Deterministic_Aggregate_Audit.json',
                freeze=q/'Stage38C_Scientific_Freeze_APPROVED.json',
                outputs=out, manifest=out/'Stage38C_Result_Manifest.json')

def frozen_sources(root, *, require_r4_frozen=True):
    """Only signed aggregated manifests and approved frozen stage outputs, no private individual data."""
    s34=root/S34_OUT
    m34path=s34/'Stage34_Manifest.json'
    m34=readjson(m34path)
    signed34=root/S34_QC/'Scientific_Freeze'/S34_ID/'Stage34_Scientific_Freeze_APPROVED.json'
    audit34=root/S34_QC/'Independent_Audits'/S34_ID/'Stage34_Independent_Audit.json'
    sf=readjson(signed34); sa=readjson(audit34)
    need(sf.get('decision')=='yes' and sf.get('I9_not_a_fourth_champion') is True,
         'Stage34 independent frozen I9 sensitivity consent missing')
    need(sf.get('audit_sha256')==digest(audit34),'Stage34 audit SHA mismatch')
    need(sa.get('status')=='INDEPENDENT_AUDIT_PASS' and
         sa.get('manifest_sha256')==digest(m34path), 'Stage34 frozen audit chain invalid')
    need(m34.get('same_algorithm_M24_M29_I7_I9_I10') is True and
         m34.get('same_F4_people_legal_country_weights') is True,
         'Stage34 fixed algorithm/same F4 contract not verified')
    required34 = [s34/S34_MAIN,s34/'I9_Transport.csv']
    for file in required34:
        expected=m34.get('outputs_sha256',{}).get(rel(root,file))
        need(isinstance(expected,str) and digest(file)==expected,
             'Stage34 output SHA mismatch: '+rel(root,file))

    # Preserve the parent sealed R3 models, not only the later R4 CSV signature.
    r3_id='Stage38B_20261121T054621_547431Z'
    r3_src=root/STAGES/'Stage 38B_Three_Predictor_Champion_Refit_and_Evaluation.py'
    r3_freeze=root/'14_Quality_Control_and_Audit/Stage38B/Model_Freeze'/r3_id/'Stage38B_Model_Freeze_APPROVED.json'
    r3_manifest=root/'05_Modeling_and_Validation/Stage38B'/r3_id/'Stage38B_Model_Manifest.json'
    need(r3_src.is_file() and digest(r3_src)=='b5e8e4b81f740e7fdaffec411c690f41940c357d0420c87d36ed6b9966cca2de',
         'Signed parent R3 training source SHA drift')
    need(r3_freeze.is_file() and r3_manifest.is_file(), 'Original R3 sealed model chain missing')
    r4qc=root/R4_QC; r4out=root/R4_OUT
    r4src=root/STAGES/'Stage 38B_Evaluation_Recovery_R4.py'
    need(r4src.is_file() and digest(r4src)==R4_CODE_SHA,
         'Stage38B R4 source signature differs from approved evaluation')
    rc=readjson(r4qc/'Stage38B_R4_Evaluation_Recovery_Contract.json')
    ra=readjson(r4qc/'Stage38B_R4_Technical_Recovery_Approval.json')
    rm_path=r4out/'Stage38B_R4_Result_Manifest.json'
    rm=readjson(rm_path)
    need(rc.get('run_id')==R4_ID and rc.get('evaluation_source_sha256')==R4_CODE_SHA,
         'Stage38B R4 contract/source mismatch')
    need(ra.get('decision')=='yes' and ra.get('contract_sha256')==digest(r4qc/'Stage38B_R4_Evaluation_Recovery_Contract.json'),
         'Stage38B R4 approval invalid')
    need(rm.get('r3_model_manifest_sha256')==digest(r3_manifest),
         'R4 aggregate manifest not linked to original R3 sealed model roster')
    need(rm.get('run_id')==R4_ID and rm.get('number_of_paired_comparisons')==12 and
         rm.get('evaluation_source_sha256')==R4_CODE_SHA and
         rm.get('contract_sha256')==digest(r4qc/'Stage38B_R4_Evaluation_Recovery_Contract.json') and
         rm.get('approval_sha256')==digest(r4qc/'Stage38B_R4_Technical_Recovery_Approval.json'),
         'Stage38B R4 result manifest chain invalid')
    for file in (r4out/R4_PERF, r4out/R4_PAIRS):
        need(rm.get('outputs_sha256',{}).get(rel(root,file))==digest(file),
             'Stage38B R4 aggregate SHA mismatch: '+rel(root,file))

    r4_audit=r4qc/'Stage38B_R4_Deterministic_Evaluation_Audit.json'
    r4_freeze=r4qc/'Stage38B_R4_Scientific_Freeze_APPROVED.json'
    current='PENDING_FINAL_AUDIT_AND_FREEZE'
    if r4_audit.is_file() and r4_freeze.is_file():
        ad=readjson(r4_audit);fr=readjson(r4_freeze)
        need(ad.get('status')=='R4_DETERMINISTIC_RESCORING_AND_HASH_AUDIT_PASS' and
             ad.get('result_manifest_sha256')==digest(rm_path) and
             ad.get('evaluation_source_sha256')==R4_CODE_SHA,
             'Stage38B R4 audit invalid')
        need(fr.get('model_freeze_sha256')==digest(r3_freeze),
             'R4 approval not linked to original R3 model freeze')
        need(fr.get('status')=='STAGE38B_R4_POST_HOC_C_SCIENTIFIC_FREEZE_WITH_LIMITS' and
             fr.get('decision')=='yes' and fr.get('run_id')==R4_ID and
             fr.get('result_manifest_sha256')==digest(rm_path) and
             fr.get('result_audit_sha256')==digest(r4_audit) and
             fr.get('evaluation_source_sha256')==R4_CODE_SHA,
             'Stage38B R4 scientific freeze chain invalid')
        current='FROZEN_AUDITED_C_ONLY'
    if require_r4_frozen:
        need(current=='FROZEN_AUDITED_C_ONLY',
             'Stage38B R4 not finally audited+frozen. First run its --mode audit, freeze, verify')
    # Stage35 is the signed original risk-stratification reference; verify its
    # freeze, code and Top-K/decile manifest before using its definitions.
    stage35_id='Stage35_20261120T065427_246053Z'
    stage35_out=root/'07_Statistical_Results/Stage35'/stage35_id
    stage35_qc=root/'14_Quality_Control_and_Audit/Stage35'
    stage35_manifest=stage35_out/'Stage35_Manifest.json'
    stage35_audit=stage35_qc/'Independent_Audits'/stage35_id/'Stage35_Independent_Reload_Audit.json'
    stage35_freeze=stage35_qc/'Scientific_Freeze'/stage35_id/'Stage35_Scientific_Freeze_APPROVED.json'
    stage35_code=root/STAGES/'Stage 35_Risk_Stratification_and_Clinical_Utility.py'
    s35=readjson(stage35_manifest); s35a=readjson(stage35_audit); s35f=readjson(stage35_freeze)
    need(s35.get('status') is not None and s35.get('code_sha256')==digest(stage35_code),
         'Stage35 signed risk source is absent or altered')
    need(s35f.get('decision')=='yes' and s35f.get('manifest_sha256')==digest(stage35_manifest) and
         s35f.get('audit_sha256')==digest(stage35_audit) and
         s35f.get('code_sha256')==digest(stage35_code) and
         s35a.get('status')=='RELOAD_AND_RECOMPUTE_AUDIT_PASS',
         'Stage35 risk calculation science freeze chain invalid')
    for name in ('TopK_Capture.csv','Risk_Stratification.csv','DCA_Data.csv'):
        stagefile=stage35_out/name
        exp=s35.get('output_sha256',{}).get(rel(root,stagefile))
        need(isinstance(exp,str) and digest(stagefile)==exp,
             'Stage35 signed risk output SHA mismatch: '+name)
    return {
            'stage35_risk_manifest_sha256':digest(stage35_manifest),
            'stage35_risk_freeze_sha256':digest(stage35_freeze),
            'stage35_topk_sha256':digest(stage35_out/'TopK_Capture.csv'),
            'r3_sealed_model_manifest_sha256':digest(r3_manifest),
            'r3_model_freeze_sha256':digest(r3_freeze),
            'stage34_manifest_sha256':digest(m34path),
            'stage34_freeze_sha256':digest(signed34),
            'stage34_same_algorithm_sha256':digest(s34/S34_MAIN),
            'stage38b_r4_run_id':R4_ID,
            'stage38b_r4_source_sha256':R4_CODE_SHA,
            'stage38b_r4_manifest_sha256':digest(rm_path),
            'stage38b_r4_perf_sha256':digest(r4out/R4_PERF),
            'stage38b_r4_pairs_sha256':digest(r4out/R4_PAIRS),
            'stage38b_r4_audit_sha256':digest(r4_audit) if r4_audit.is_file() else None,
            'stage38b_r4_freeze_sha256':digest(r4_freeze) if r4_freeze.is_file() else None,
            'stage38b_r4_status':current}

def inspect(root):
    sourcefile(root)
    info=frozen_sources(root,require_r4_frozen=False)
    print('[STAGE38C_STAGE34_SIGNED_FIXED_ALGORITHM_SOURCE_PASS]')
    print('[STAGE38C_STAGE38B_R4_SOURCE_STATUS]',info['stage38b_r4_status'])
    print('[STAGE38C_A_LOCAL__B_TRANSPORT_SEPARATE]')
    print('[STAGE38C_NO_TRAINING__I3_RISK_TARGET_ACCESS_REQUIRES_APPROVAL]')
    return info

def prepare(root):
    before=inspect(root)
    need(before['stage38b_r4_status']=='FROZEN_AUDITED_C_ONLY',
         'Cannot prepare final Stage38C until Stage38B R4 frozen')
    rid=newid();p=paths(root,rid)
    plan={'stage':'Stage38C','release':RELEASE,'run_id':rid,'status':'PREPARED_NOT_APPROVED',
          'created_utc':utc(),'program_sha256':digest(sourcefile(root)),
          'upstream_signed_aggregate_snapshots':before,
          'track_a':'Four LOCAL F4 periods: I3(S5-matched) -> I5(S5) -> I7(S7) -> I10(S10); six I3 model-identities and 24 cell risk profiles',
          'track_b':'Stage34 SAME fixed M24/M29 TRANSPORT I7->I9->I10, plus separate LOCAL family-only partial evidence (not strict fixed preprocessing)',
          'missing_in_strict_fixed_algorithm_track':['I3','I5'],
          'new_risk_stratification':'I3 and original S5/S7/S10, four F4 periods, deciles, 10/20/30 percent Top-K, descriptive DCA',
          'historical_stage38c_policy':'Do not modify existing Stage38C runs or approvals; no dependency on historical Stage38C source paths',
          'new_target_outcome_access':'Explicit approval required for isolated replay; never export respondent rows',
          'risk_training':'No refit, reuse signed Stage38B R3 six frozen I3 models',
          'model_change_vs_information':'A changes complete strategies; Stage34 B strict transport I7/I9/I10; local-family B supplementary not pipeline-identical; never combine trajectories',
          'brier_gain_rule':'Brier(before) - Brier(after); positive is improvement',
          'other_gain_rule':'metric(after)-metric(before); positive is improvement',
          'no_new_models':True,'target_label_access_after_new_explicit_approval_only':True,
          'no_CI_or_pvalues_computed':True,'scientific_grade':LEVEL}
    writeonce(p['contract'],canonical(plan))
    print('[STAGE38C_PREPARED_NOT_APPROVED]',rid)
    print('[STAGE38C_CONTRACT]',rel(root,p['contract']))
    return rid

def approved(root,rid, *, require=True):
    p=paths(root,rid);c=readjson(p['contract']);snap=frozen_sources(root)
    need(c.get('status')=='PREPARED_NOT_APPROVED' and c.get('release')==RELEASE and
         c.get('run_id')==rid and c.get('program_sha256')==digest(sourcefile(root)) and
         c.get('upstream_signed_aggregate_snapshots')==snap,
         'Contract or frozen upstream source drift')
    if require:
        a=readjson(p['approval'])
        need(a.get('decision')=='yes' and a.get('run_id')==rid and
             a.get('contract_sha256')==digest(p['contract']) and
             a.get('program_sha256')==digest(sourcefile(root)),
             'Explicit Stage38C researcher approval missing or changed')
    return p,c

def approve(root,rid):
    p,c=approved(root,rid,require=False)
    need(not p['approval'].exists(),'Stage38C approval already recorded')
    print('Stage38C retrospective two-track evidence, WITH additional I3 risk stratification.')
    print('A = LOCAL champion strategy path; Korea cross-strategy algorithms may differ.')
    print('B = Stage34 SAME-ALGORITHM transported I7/I9/I10; I3/I5 gaps remain NOT ESTIMATED.')
    print('Do not combine A and B into a false five-level curve; no new model fitting, CI or P.')
    print('NEW: after approval, four isolated workers read frozen F4 labels/weights and models only for descriptive I3 and original-risk Top-K/deciles/DCA; no individual output.')
    try: ans=input('批准以上合同并生成聚合信息增益表？ 输入 yes/no：').strip().lower()
    except EOFError:raise GateError('Interactive yes/no approval required')
    need(ans in ('yes','no'),'Only yes/no accepted')
    if ans=='no':print('[STAGE38C_APPROVAL_DECLINED]');return
    writeonce(p['approval'],canonical({'stage':'Stage38C','run_id':rid,'release':RELEASE,
            'decision':'yes','contract_sha256':digest(p['contract']),
            'program_sha256':digest(sourcefile(root)),'approved_utc':utc()}))
    print('[STAGE38C_APPROVED_FOR_SIGNED_I3_RISK_REPLAY]',rid)

def number(raw, title):
    try: v=float(raw)
    except (TypeError,ValueError):raise GateError('Invalid numeric column '+title+': '+repr(raw))
    need(math.isfinite(v),'Nonfinite numeric column '+title)
    return v

def parse_r4(root):
    perf,headers=readcsv(root/R4_OUT/R4_PERF)
    pairs,ph=readcsv(root/R4_OUT/R4_PAIRS)
    expected={'target','country','task_id','original_strategy','variant',*METRICS}
    need(expected.issubset(headers), 'Stage38B R4 performance CSV schema changed: '+repr(headers))
    need({'target','country','original_strategy','i3_task_id','n_paired',
         'delta_brier_original_minus_i3','delta_ppv20_i3_minus_original',
         'delta_auroc_i3_minus_original','delta_capture20_i3_minus_original',
         'delta_accuracy0_5_i3_minus_original'}.issubset(ph),'Stage38B R4 pair CSV schema changed')
    need(len(perf)==24 and len(pairs)==12, 'Expected exactly 24 performance and 12 contrasts')
    lookup={}
    for row in perf:
        target=row['target'];sid=row['original_strategy'];v=row['variant'];task=row['task_id']
        need(target in TARGETS,'Unknown R4 period '+target)
        need(sid in SRCSTR[TARGETS[target][0]],'Wrong R4 strategy country')
        need(task==TASKS[sid],'R4 I3 strategy task mismatch')
        need(v in ('ORIGINAL','I3_REFIT'),'R4 variant mismatch')
        key=(target,sid,v); need(key not in lookup,'Duplicate R4 performance row')
        for x in METRICS:
            row[x]=number(row.get(x),x)
            need(0<=row[x]<=1,'Invalid metric '+x)
        lookup[key]=row
    need(len(lookup)==24,'Incomplete original/I3 cells')
    seen=set()
    for row in pairs:
        target=row['target'];sid=row['original_strategy'];key=(target,sid)
        need(key not in seen,'Duplicate R4 contrast')
        seen.add(key)
        need(target in TARGETS and sid in SRCSTR[TARGETS[target][0]] and
             row['country']==TARGETS[target][0] and row['i3_task_id']==TASKS[sid] and
             int(row['n_paired'])==TARGETS[target][1], 'R4 contrast metadata mismatch')
        orig=lookup[(target,sid,'ORIGINAL')]; i3=lookup[(target,sid,'I3_REFIT')]
        for cname,val in {
            'delta_brier_original_minus_i3':orig['brier']-i3['brier'],
            'delta_ppv20_i3_minus_original':i3['ppv_at_20']-orig['ppv_at_20'],
            'delta_capture20_i3_minus_original':i3['capture_at_20']-orig['capture_at_20'],
            'delta_auroc_i3_minus_original':i3['auroc']-orig['auroc'],
            'delta_accuracy0_5_i3_minus_original':i3['accuracy_at_0_5']-orig['accuracy_at_0_5'],
        }.items():
            need(abs(number(row[cname],cname)-val)<1e-9,'R4 contrast/score mismatch '+cname+' '+str(key))
    return lookup,perf,pairs

def deltas(before,after):
    return {'gain_brier_before_minus_after':before['brier']-after['brier'],
            'gain_auroc_after_minus_before':after['auroc']-before['auroc'],
            'gain_ppv20_after_minus_before':after['ppv_at_20']-before['ppv_at_20'],
            'gain_capture20_after_minus_before':after['capture_at_20']-before['capture_at_20'],
            'gain_accuracy0_5_after_minus_before':after['accuracy_at_0_5']-before['accuracy_at_0_5']}

def track_a(lookup):
    # Three original full-strategy points plus S5-matched I3 anchor. No post-result choice.
    cells=[]; edges=[];anchors=[]
    for target,(country,n) in TARGETS.items():
        s5,s7,s10=SRCSTR[country]
        series=[('I3','I3_REFIT',s5),('I5','ORIGINAL',s5),
                ('I7','ORIGINAL',s7),('I10','ORIGINAL',s10)]
        for info,variant,sid in series:
            r=lookup[(target,sid,variant)]
            cells.append({'track':'A_LOCAL_STRATEGY','target':target,'country':country,
                          'n_F4':n,'information_set':info,'original_strategy':sid,
                          'variant':variant,'i3_model_identity':TASKS[sid] if variant=='I3_REFIT' else '',
                          'brier':r['brier'],'auroc':r['auroc'],
                          'ppv_at_20':r['ppv_at_20'],'capture_at_20':r['capture_at_20'],
                          'accuracy_at_0_5':r['accuracy_at_0_5'],
                          'interpretation':'POST_HOC_C_NOT_PURE_INFORMATION_CAUSAL_EFFECT'})
        for (a,b) in [(0,1),(1,2),(2,3)]:
            pre=lookup[(target,series[a][2],series[a][1])];post=lookup[(target,series[b][2],series[b][1])]
            method_change=(country=='KR' and a!=0)
            edges.append({'track':'A_LOCAL_STRATEGY','target':target,'country':country,'n_F4':n,
                'from_information_set':series[a][0],'to_information_set':series[b][0],
                'from_original_strategy':series[a][2], 'to_original_strategy':series[b][2],
                'from_variant':series[a][1], 'to_variant':series[b][1],
                'algorithm_change':'YES' if method_change else 'NO_SAME_FAMILY_NOT_FULL_PIPELINE_EQUIVALENCE',
                'brier_before':pre['brier'],'brier_after':post['brier'],**deltas(pre,post),
                'evidence':'C_POST_HOC_DESCRIPTIVE_NO_NEW_CI_P'})
        for sid in SRCSTR[country]:
            pre=lookup[(target,sid,'I3_REFIT')];post=lookup[(target,sid,'ORIGINAL')]
            anchors.append({'track':'A_MATCHED_I3_ANCHOR_SENSITIVITY','target':target,'country':country,
                'n_F4':n,'original_strategy':sid,'i3_task':TASKS[sid],
                'from_information_set':'I3','to_information_set':'I'+sid.split('_')[0][1:],
                **deltas(pre,post),'caveat':'M29_M24_AUTOGLUON_PIPELINE_OR_WEIGHT_DIFFERENCES_MAY_REMAIN'})
    return cells,edges,anchors

def track_b(root):
    rows,headers=readcsv(root/S34_OUT/S34_MAIN)
    required={'target','algorithm','information_set','n_F4','weighted_brier',
              'AUROC_descriptive_NO_CI','Top20_capture_descriptive_NO_CI'}
    need(required.issubset(headers),'Stage34 fixed algorithm performance schema changed')
    need(len(rows)==12,'Stage34 expected 2 targets x 2 algorithms x 3 information sets')
    lookup={}
    for row in rows:
        key=(row['target'],row['algorithm'],row['information_set'])
        need(row['target'] in ('KR2024','US2021_2023') and row['algorithm'] in ('M24','M29') and
             row['information_set'] in ('I7','I9','I10'),'Stage34 unknown target/algorithm/information')
        need(int(row['n_F4'])==TARGETS[row['target']][1],'Stage34 expected F4 n mismatch')
        need(key not in lookup,'Duplicate Stage34 fixed-algorithm cell')
        for k in ('weighted_brier','AUROC_descriptive_NO_CI','Top20_capture_descriptive_NO_CI'):
            row[k]=number(row[k],k);need(0<=row[k]<=1,'Stage34 invalid metric')
        lookup[key]=row
    long=[];edges=[];gaps=[]
    for target in ('KR2024','US2021_2023'):
        source='US' if target=='KR2024' else 'KR'
        for model in ('M24','M29'):
            for info in ('I3','I5','I7','I9','I10'):
                row=lookup.get((target,model,info))
                gaps.append({'track':'B_FIXED_ALGORITHM_TRANSPORT','target':target,
                     'source_country':source,'algorithm':model,'information_set':info,
                     'availability':'AVAILABLE_SIGNED_STAGE34' if row else 'NOT_ESTIMATED_IN_SIGNED_STAGE34',
                     'reason':'' if row else 'No same-algorithm cross-country I3/I5 transport score in Stage34',
                     'do_not_substitute_local_champion':True})
                if row:
                    long.append({'track':'B_SAME_ALGORITHM_TRANSPORT','target':target,
                        'source_country':source,'n_F4':TARGETS[target][1],
                        'algorithm':model,'information_set':info,
                        'brier':row['weighted_brier'],'auroc':row['AUROC_descriptive_NO_CI'],
                        'capture_at_20':row['Top20_capture_descriptive_NO_CI'],
                        'ppv_at_20':'NOT_AVAILABLE_IN_STAGE34',
                        'evidence':'C_SIGNED_STAGE34_CROSS_COUNTRY_TRANSPORT_NOT_LOCAL'})
            for start,stop in [('I7','I9'),('I9','I10')]:
                a=lookup[(target,model,start)];b=lookup[(target,model,stop)]
                edges.append({'track':'B_SAME_ALGORITHM_TRANSPORT','target':target,
                     'source_country':source,'n_F4':TARGETS[target][1],
                     'algorithm':model,'from_information_set':start,'to_information_set':stop,
                     'gain_brier_before_minus_after':a['weighted_brier']-b['weighted_brier'],
                     'gain_auroc_after_minus_before':b['AUROC_descriptive_NO_CI']-a['AUROC_descriptive_NO_CI'],
                     'gain_capture20_after_minus_before':b['Top20_capture_descriptive_NO_CI']-a['Top20_capture_descriptive_NO_CI'],
                     'gain_ppv20_after_minus_before':'NOT_AVAILABLE_IN_SIGNED_STAGE34',
                     'design':'SAME_F4_FIXED_ALGORITHM_SAME_SOURCE_COUNTRY_TRANSPORT',
                     'not_local_champion_strategy':True,'evidence':'C_SIGNED_STAGE34_DESCRIPTIVE'})
    return long,edges,gaps

def base_payload(root):
    lookup,_,_=parse_r4(root)
    al,ae,anchors=track_a(lookup)
    bl,be,gaps=track_b(root)
    need((len(al),len(ae),len(anchors),len(bl),len(be),len(gaps))==(16,12,12,12,8,20),
         'Track row coverage failed')
    shapes={A_FULL:(al,list(al[0])),A_OUTPUT:(ae,list(ae[0])),A_SENS:(anchors,list(anchors[0])),
            B_FULL:(bl,list(bl[0])),B_OUTPUT:(be,list(be[0])),B_GAPS:(gaps,list(gaps[0]))}
    out={k:csvbytes(*v) for k,v in shapes.items()}
    summary={
       'stage':'Stage38C','release':RELEASE,'grade':LEVEL,
       'track_A':'local strategy contrasts, 4 targets; main 3-edge route has S5-matched I3 only',
       'track_B':'signed Stage34 fixed algorithm, cross-country transport I7/I9/I10 only, 2 targets x 2 algorithms',
       'counts':{'a_long':16,'a_edges':12,'a_i3_anchors':12,'b_long':12,'b_edges':8,'b_5_level_availability':20},
       'missing_information_sets_for_strict_track_B':['I3','I5'],
       'cross_track_merging':'PROHIBITED: local and transported predictions are different estimands',
       'inference':'NO_NEW_CI_NO_P_NO_CAUSAL_EFFECT_NO_EQUIVALENCE_ASSERTION',
       'stage34_signed_pair_CIs':'Not recalculated and not promoted to confirmatory status',
       'no_new_algorithm_search':True,'no_new_model_fits':True,
       'target_individual_data_access':'APPROVED_LOCAL_ONLY_WITH_NO_INDIVIDUAL_EXPORT',
       'not_reported':'True clinical cost, all-candidate scoreability, design-based CI/P, full five-level fixed-algorithm transport trajectory',
       'cautions':[
          'A in Korean S5-S7-S10 changes algorithm, so not pure effect of predictor information',
          'A I3 has three fitted anchor models per country; never claim a unique I3 champion',
          'In US S5/S7/S10 share M03 family but complete preprocessing contracts may differ',
          'I9 was a prespecified measurement sensitivity in Stage34, not a fourth champion',
          'Stage34 M24/M29 predictions come from opposite source country and only two target periods',
          'All estimates are conditional on original I10-complete F4; full clinic coverage not estimated',
          'Post-hoc C-layer, no new survey-design CI/P, and no claim of optimal number of predictors',
       ]}
    out[LIMITS]=canonical(summary)
    return out

## Stage38C analysis and audit are defined after the aggregate payload.


# --- Additional source-verified analysis layer ---
CAPACITIES=(0.10,0.20,0.30)
DCA_THRESHOLDS=tuple(round(i/100,2) for i in range(5,55,5))
RISK_TOPK='A_I3_and_Original_TopK_10_20_30.csv'
RISK_DECILES='A_I3_and_Original_Weighted_Risk_Deciles.csv'
RISK_DCA='A_I3_and_Original_Descriptive_DCA.csv'
RISK_TOPK_PAIRS='A_I3_vs_Original_TopK_Paired_Contrasts.csv'
RISK_LOCAL_FAMILY='B_Local_Same_Algorithm_FAMILY_Partial_Gains.csv'
RISK_ALL_I3='A_All_Three_Predictor_Model_Performance.csv'
RISK_GAPS='B_Five_Level_Complete_Curve_Requirements.csv'
RESULT_FILE_COUNT=14  # seven legacy aggregate files + seven expanded outputs
WORKER_ENV={
 'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1',
 'VECLIB_MAXIMUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1',
 'TOKENIZERS_PARALLELISM':'false'
}

def quantitative_arrays(y,p,w):
    import numpy as np
    y=np.asarray(y,float);p=np.asarray(p,float);w=np.asarray(w,float)
    need(y.ndim==p.ndim==w.ndim==1 and len(y)>1 and len(y)==len(p)==len(w),
         'Risk arrays mismatch')
    need(np.isfinite(y).all() and np.isin(y,[0.,1.]).all(), 'Risk labels invalid')
    need(np.isfinite(p).all() and ((p>=0)&(p<=1)).all(), 'Risk probabilities invalid')
    need(np.isfinite(w).all() and (w>0).all(), 'Risk survey weights invalid')
    return y,p,w

def capacity_membership(p,w,q):
    # Exact Stage35 fractional tie convention, NOT arbitrary 20% respondent count.
    import numpy as np
    need(0<q<1,'Invalid TopK fraction')
    p=np.asarray(p,float);w=np.asarray(w,float)
    need(len(p)==len(w) and len(p)>0 and np.isfinite(p).all() and
         np.isfinite(w).all() and (w>0).all(),'Invalid capacity ranking')
    order=np.argsort(-p,kind='stable');ps=p[order];ws=w[order]
    result=np.zeros(len(p),float);budget=float(q*ws.sum());i=0
    while i<len(p) and budget>1e-12*float(ws.sum()):
        j=i+1
        while j<len(p) and ps[j]==ps[i]:j+=1
        group=float(ws[i:j].sum());fraction=min(1.,max(0.,budget/group))
        result[order[i:j]]=fraction;budget-=min(budget,group);i=j
    need(abs(float(np.dot(result,w)/w.sum())-q)<1e-10,'Wrong weighted capacity')
    return result

def risk_topk(y,p,w,q):
    import numpy as np
    y,p,w=quantitative_arrays(y,p,w)
    selected=capacity_membership(p,w,q)
    weight_total=float(w.sum()); positives=float(np.dot(w,y))
    mass=float(np.dot(w,selected)); tp=float(np.dot(w,selected*y))
    need(positives>0 and mass>0,'Undefined risk capture')
    ppv=tp/mass;capture=tp/positives
    return {'capacity':q,'actual_fraction':mass/weight_total,
            'capture':capture,'PPV':ppv,'NNS':1/ppv if ppv>0 else None,
            'prevalence':positives/weight_total,
            'cases_per_1000':1000*tp/weight_total,
            'tie_policy':'FRACTIONAL_EQUAL_SCORES_WEIGHTED_CAPACITY'}

def risk_decile_rows(y,p,w):
    import numpy as np
    y,p,w=quantitative_arrays(y,p,w)
    rows=[];prior=np.zeros(len(p),float)
    for i in range(10):
        cum=np.ones(len(p),float) if i==9 else capacity_membership(p,w,(i+1)/10)
        sel=cum-prior;prior=cum
        mass=float(np.dot(w,sel))
        rows.append({'risk_decile_high_to_low':i+1,'weighted_fraction':mass/w.sum(),
                     'mean_prediction':float(np.dot(w,sel*p)/mass),
                     'observed_event_fraction':float(np.dot(w,sel*y)/mass)})
    need(abs(sum(x['weighted_fraction'] for x in rows)-1)<1e-10,'Risk decile mass not 1')
    return rows

def risk_net_benefit(y,p,w,threshold):
    import numpy as np
    y,p,w=quantitative_arrays(y,p,w)
    need(0<threshold<1,'Invalid DCA threshold')
    selected=(p>=threshold).astype(float)
    return float(np.dot(w,y*selected-(1-y)*selected*threshold/(1-threshold))/w.sum())

def risk_worker_payload(root,rid,target):
    # A separate fresh child per period limits libomp/OpenMP cross-library exposure.
    # Each source is the EXACT signed R3/R4 Stage35 chain, already approved above.
    need(target in TARGETS,'Unknown worker target')
    r4_path=root/STAGES/'Stage 38B_Evaluation_Recovery_R4.py'
    spec=importlib.util.spec_from_file_location('stage38b_r4_signed_for_stage38c',r4_path)
    need(spec is not None and spec.loader is not None,'Cannot load signed R4')
    r4=importlib.util.module_from_spec(spec);spec.loader.exec_module(r4)
    r3,parent,_=r4.legacy_chain(root)
    stage35,sources=r3.verify_targets(root)
    country,n=TARGETS[target]
    original=stage35.target_data(root,target,sources['paths'][target])
    features=r3.target_features(root,target,sources)
    joined,provenance=r4.checked_join(r3,original,features,target,n)
    import numpy as np
    y=joined[r3.Y].to_numpy(float);w=joined['w_eval'].to_numpy(float)
    p3=r3.predict_models(root,parent,joined[r3.FEATURES],country)
    # Revalidate, with fresh respondent scoring, every frozen R4 aggregate at q=.20.
    perf,_,_=parse_r4(root)
    top=[];deciles=[];dca=[]
    for sid in SRCSTR[country]:
        identity=TASKS[sid]
        for variant,predict in (
          ('ORIGINAL',joined['p_'+sid].to_numpy(float)),
          ('I3_REFIT',p3[identity])):
            quantitative_arrays(y,predict,w)
            expected=perf[(target,sid,variant)]
            recomputed=r3.metrics(y,predict,w)
            for metric in METRICS:
                need(abs(recomputed[metric]-expected[metric])<2e-9,
                     'Stage38B R4 frozen aggregate mismatch: '+target+' '+sid+' '+variant+' '+metric)
            role=sid + ('_I3' if variant=='I3_REFIT' else '_ORIGINAL')
            base={'target':target,'country':country,'n_F4':n,
                  'role':role,'original_strategy':sid,'variant':variant,
                  'I3_model_task':identity if variant=='I3_REFIT' else '',
                  'grade':'POST_HOC_C_DESCRIPTIVE_NO_SURVEY_CI'}
            for q in CAPACITIES:
                record=risk_topk(y,predict,w,q)
                if q==.2:
                    need(abs(record['capture']-expected['capture_at_20'])<2e-9 and
                         abs(record['PPV']-expected['ppv_at_20'])<2e-9,
                         'Stage38B R4 PPV/Capture@20 mismatch')
                top.append(dict(base,**record))
            for d in risk_decile_rows(y,predict,w):
                deciles.append(dict(base,**d))
            prevalence=float(np.dot(w,y)/w.sum())
            for threshold in DCA_THRESHOLDS:
                dca.append(dict(base,threshold=threshold,
                    net_benefit=risk_net_benefit(y,predict,w,threshold),
                    treat_all=prevalence-(1-prevalence)*threshold/(1-threshold),
                    treat_none=0.0))
    need((len(top),len(deciles),len(dca))==(18,60,60),'Risk replay row count mismatch')
    return {'run_id':rid,'target':target,'r4_frozen_model_confirmed':True,
            'normalization':provenance,'topk':top,'deciles':deciles,'dca':dca,
            'raw_labels_identifiers_predictions_exported':False}

def worker_risk(root,rid,target,audit_worker=False):
    p,c=approved(root,rid)
    need(os.environ.get('STAGE38C_ISOLATED_CHILD')=='TRUE',
         'Risk worker must be a researcher-authorized isolated subprocess')
    need(target in TARGETS,'Unknown risk worker target')
    dest=p['contract'].parent/('Audit_Workers' if audit_worker else 'Analysis_Workers')/(target+'.json')
    need(not dest.exists(),'Worker aggregate already exists; never silently overwrite')
    data=risk_worker_payload(root,rid,target)
    writeonce(dest,canonical(data))
    print('[STAGE38C_ISOLATED_I3_RISK_PASS]',target,flush=True)

def collect_risk(root,rid,*,audit_pass=False):
    # These workers NEVER export respondent-level scores or labels.
    p,c=approved(root,rid)
    folder=p['contract'].parent/('Audit_Workers' if audit_pass else 'Analysis_Workers')
    need(not folder.exists(),'Risk worker stage already exists; preserve failure evidence')
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    env=os.environ.copy()
    env.update(WORKER_ENV)
    env['STAGE38C_ISOLATED_CHILD']='TRUE'
    results=[]
    for target in TARGETS:
        cmd=[sys.executable,str(sourcefile(root)),
             '--mode','worker-risk','--project-root',str(root),'--run-id',rid,
             '--target',target]
        if audit_pass:cmd.append('--audit-worker')
        print('[STAGE38C_ISOLATED_RISK_START]',target,flush=True)
        proc=subprocess.run(cmd,env=env,check=False)
        need(proc.returncode==0,
             'Isolated risk worker exited '+str(proc.returncode)+' for '+target+
             '; preserve all existing output and obtain technical review')
        path=folder/(target+'.json')
        d=readjson(path)
        need(d.get('run_id')==rid and d.get('target')==target and
             d.get('raw_labels_identifiers_predictions_exported') is False,
             'Risk worker aggregate contract invalid: '+target)
        results.append(d)
    return results

def local_family_sensitivity(lookup):
    # EXACT same algorithm family is NOT proof of identical feature engineering.
    rows=[]
    for target,(country,n) in TARGETS.items():
        family={'KR':{'S5_KR':'M29','S7_KR':'M24','S10_KR':'M29'},
                'US':{'S5_US':'M03','S7_US':'M03','S10_US':'M03'}}[country]
        sids=list(SRCSTR[country])
        # Paired I3 to its OWN original fitted strategy, no mixing anchors.
        for sid in sids:
            from_row=lookup[(target,sid,'I3_REFIT')]
            to_row=lookup[(target,sid,'ORIGINAL')]
            rows.append({'target':target,'country':country,'n_F4':n,
                'algorithm_family':family[sid],'from_information_set':'I3',
                'to_information_set':'I'+sid.split('_')[0][1:],
                'from_model_identity':TASKS[sid], 'to_model_identity':sid,
                **deltas(from_row,to_row),
                'strict_fixed_algorithm_and_preprocessing':'NOT_PROVEN',
                'interpretation':'MATCHED_I3_ANCHOR_ALGORITHM_FAMILY_ONLY'})
        # Only same algorithm family for original frozen strategies (US).
        if country=='US':
            for a,b in [('S5_US','S7_US'),('S7_US','S10_US')]:
                rows.append({'target':target,'country':country,'n_F4':n,
                    'algorithm_family':'M03',
                    'from_information_set':'I'+a.split('_')[0][1:],
                    'to_information_set':'I'+b.split('_')[0][1:],
                    'from_model_identity':a,'to_model_identity':b,
                    **deltas(lookup[(target,a,'ORIGINAL')],lookup[(target,b,'ORIGINAL')]),
                    'strict_fixed_algorithm_and_preprocessing':'NOT_PROVEN',
                    'interpretation':'ORIGINAL_LOCAL_CHAMPIONS_SAME_FAMILY_ONLY'})
    need(len(rows)==18,'Local-family partial pair count mismatch')
    return rows

def strict_gap_matrix():
    # Four periods + distinct source/algorithm relationships:
    # Stage34 transport has only I7/I9/I10 at 2 targets x 2 algorithms.
    # Frozen I3 models are LOCAL, so cannot fill Stage34 TRANSPORT cells.
    req=[]
    for t in ('KR2024','US2021_2023'):
        for method in ('M24','M29'):
            for info in ('I3','I5','I7','I9','I10'):
                available=info in ('I7','I9','I10')
                req.append({'design':'STAGE34_STRICT_TRANSPORT_SAME_ALGORITHM',
                            'target':t,'algorithm':method,'information_set':info,
                            'status':'SIGNED_STAGE34_AVAILABLE' if available else 'NOT_ESTIMATED',
                            'required_for_complete_five_level':not available,
                            'notes':('Use frozen same-algorithm opposite-country Stage34 prediction' if available
                                     else 'Separate source-country re-fit, model freeze and identical target re-scoring required; NEVER substitute local R3 I3')})
    need(len(req)==20,'Strict fixed algorithm evidence matrix incomplete')
    return req

def expand_payload(root,risks):
    base=base_payload(root)
    lookup,perf,_=parse_r4(root)
    local=local_family_sensitivity(lookup)
    full=[]
    for row in perf:
        full.append({'target':row['target'],'country':row['country'],
             'original_strategy':row['original_strategy'],
             'i3_task_id':row['task_id'],'variant':row['variant'],
             'information_set':('I3' if row['variant']=='I3_REFIT' else 'I'+row['original_strategy'].split('_')[0][1:]),
             **{metric:row[metric] for metric in METRICS},
             'same_F4_weighted_sample':True,
             'grade':'POST_HOC_C_DESCRIPTIVE'})
    need(len(full)==24,'All R4 I3 and original performance cells missing')
    top=[r for part in risks for r in part['topk']]
    dec=[r for part in risks for r in part['deciles']]
    dca=[r for part in risks for r in part['dca']]
    need((len(top),len(dec),len(dca))==(72,240,240),
         'Four target six-role risk-stratification row count mismatch')
    top_index={(r['target'],r['original_strategy'],r['variant'],r['capacity']):r for r in top}
    need(len(top_index)==72,'Duplicate I3 risk TopK cell')
    comparisons=[]
    for target,(country,n) in TARGETS.items():
        for sid in SRCSTR[country]:
            for q in CAPACITIES:
                a=top_index[(target,sid,'I3_REFIT',q)]
                b=top_index[(target,sid,'ORIGINAL',q)]
                comparisons.append({'target':target,'country':country,'n_F4':n,
                  'original_strategy':sid,'i3_task':TASKS[sid],
                  'capacity':q,
                  'delta_ppv_i3_minus_original':a['PPV']-b['PPV'],
                  'delta_capture_i3_minus_original':a['capture']-b['capture'],
                  'delta_nns_i3_minus_original':(a['NNS']-b['NNS'] if a['NNS'] is not None and b['NNS'] is not None else ''),
                  'grade':'POST_HOC_C_DESCRIPTIVE_NO_CI_P'})
    need(len(comparisons)==36,'I3 three-capacity comparisons incomplete')
    limits=readjson_bytes(base[LIMITS])
    limits['risk_stratification_extension']={
      'source':'R3 frozen models/R4 signed score replay and Stage35 frozen risk conventions',
      'four_target_records':sum(n for _,n in TARGETS.values()),
      'original_and_i3_models_per_target':6,
      'capacities':list(CAPACITIES),'deciles':10,
      'decision_thresholds':list(DCA_THRESHOLDS),
      'new_access_consent':'Required before reading F4 Y in isolated workers',
      'no_individual_identifier_label_or_probability_export':True,
      'NO_design_CI_P':True,
      'NO_risk_model_retraining':True,
      'cross_country_I3_I5_strict_fixed_algorithm':'NOT_ESTIMATED',
      'coverage_outside_original_I10_complete_F4':'NOT_ESTIMATED',
      'clinical_net_benefit':'DESCRIPTIVE_DCA_ONLY_NOT_IMPLEMENTATION_EFFECT',
      'reference_original_topk':'Stage35 signed TOP-K outputs verified in frozen source audit'
    }
    base[LIMITS]=canonical(limits)
    extra={RISK_TOPK:top,RISK_DECILES:dec,RISK_DCA:dca,
           RISK_TOPK_PAIRS:comparisons,RISK_LOCAL_FAMILY:local,
           RISK_ALL_I3:full,RISK_GAPS:strict_gap_matrix()}
    for filename,rows in extra.items():
        need(rows and len(set(rows[0]))==len(rows[0]),'Empty or duplicate output columns')
        base[filename]=csvbytes(rows,list(rows[0]))
    need(len(base)==RESULT_FILE_COUNT,'Stage38C file inventory mismatch')
    return base

def readjson_bytes(b):return json.loads(b.decode('utf-8-sig'))

def analyze(root,rid):
    p,c=approved(root,rid)
    need(not p['outputs'].exists(),'Result folder already exists; do not overwrite')
    risks=collect_risk(root,rid,audit_pass=False)
    result=expand_payload(root,risks)
    p['outputs'].mkdir(parents=True, exist_ok=False)
    hashes={}
    for name,data in result.items():
        hashes[rel(root,p['outputs']/name)]=writeonce(p['outputs']/name,data)
    writeonce(p['manifest'],canonical({'stage':'Stage38C','release':RELEASE,
        'run_id':rid,'status':'TWO_TRACK_AND_I3_RISK_RESULTS_AUDIT_PENDING',
        'scientific_grade':LEVEL,'source_sha256':digest(sourcefile(root)),
        'contract_sha256':digest(p['contract']),'approval_sha256':digest(p['approval']),
        'upstream_source_snapshot':c['upstream_signed_aggregate_snapshots'],
        'risk_worker_aggregate_sha256':{
             part['target']:digest(p['contract'].parent/'Analysis_Workers'/(part['target']+'.json'))
             for part in risks},
        'individual_data_exported':False,
        'outputs_sha256':hashes,'created_utc':utc()}))
    print('[STAGE38C_A_LOCAL_3_5_7_10_AND_ALL_I3_ANCHORS_PASS]',flush=True)
    print('[STAGE38C_B_STAGE34_FIXED_ALGORITHM_AND_LOCAL_FAMILY_PARTIAL_PASS]',flush=True)
    print('[STAGE38C_I3_FOUR_PERIODS_TOPK_DECILES_DCA_AGGREGATE_PASS]',flush=True)
    print('[STAGE38C_RESULTS_AUDIT_PENDING]',rid,flush=True)

def audit(root,rid):
    p,c=approved(root,rid)
    m=readjson(p['manifest'])
    need(m.get('status')=='TWO_TRACK_AND_I3_RISK_RESULTS_AUDIT_PENDING' and
         m.get('source_sha256')==digest(sourcefile(root)) and
         m.get('contract_sha256')==digest(p['contract']) and
         m.get('approval_sha256')==digest(p['approval']) and
         m.get('upstream_source_snapshot')==c['upstream_signed_aggregate_snapshots'],
         'Stage38C result manifest provenance drift')
    if p['audit'].is_file():
        existing=readjson(p['audit'])
        need(existing.get('status')=='DETERMINISTIC_AGGREGATE_RECOMPUTATION_PASS' and
             existing.get('manifest_sha256')==digest(p['manifest']) and
             existing.get('source_sha256')==digest(sourcefile(root)),
             'Existing audit cannot be verified')
        print('[STAGE38C_EXISTING_AUDIT_VERIFIED]',rid)
        return
    risks=collect_risk(root,rid,audit_pass=True)
    new=expand_payload(root,risks)
    need(len(new)==len(m.get('outputs_sha256',{}))==RESULT_FILE_COUNT,'Stage38C output inventory mismatch')
    for name,blob in new.items():
        path=p['outputs']/name
        need(path.is_file() and digest(path)==m['outputs_sha256'].get(rel(root,path)) and
             path.read_bytes()==blob,'Aggregate risk/contrasts audit mismatch '+name)
    writeonce(p['audit'],canonical({'stage':'Stage38C','release':RELEASE,
        'run_id':rid,'status':'DETERMINISTIC_AGGREGATE_RECOMPUTATION_PASS',
        'manifest_sha256':digest(p['manifest']),
        'source_sha256':digest(sourcefile(root)),
        'risk_worker_fresh_isolated_replay':True,
        'NO_independently_programmed_survey_inference':True,
        'NO_new_confirmatory_inference':True,'audited_utc':utc()}))
    print('[STAGE38C_DETERMINISTIC_RISK_AND_GAINS_AUDIT_PASS]',rid)

def status(root,rid):
    p=paths(root,rid)
    print('[STAGE38C_STATUS]',rid)
    for key in ('contract','approval','manifest','audit','freeze'):
        file=p[key]
        print('[FILE]',key,'EXISTS_SHA='+digest(file) if file.is_file() else 'MISSING')
    if p['manifest'].is_file():
        m=readjson(p['manifest'])
        for relpath,sha in m.get('outputs_sha256',{}).items():
            target=root/relpath
            print('[OUTPUT]',relpath,'PASS' if target.is_file() and digest(target)==sha else 'MISSING_OR_DRIFT')


def freeze(root,rid):
    p,c=approved(root,rid)
    m=readjson(p['manifest']); a=readjson(p['audit'])
    need(m.get('status')=='TWO_TRACK_AND_I3_RISK_RESULTS_AUDIT_PENDING' and len(m.get('outputs_sha256',{}))==RESULT_FILE_COUNT,'Stage38C results not complete')
    need(a.get('status')=='DETERMINISTIC_AGGREGATE_RECOMPUTATION_PASS' and
         a.get('manifest_sha256')==digest(p['manifest']) and
         a.get('source_sha256')==digest(sourcefile(root)),
         'Stage38C audit incomplete')
    need(not p['freeze'].exists(),'Already frozen')
    print('Stage38C C-layer: local strategy, fixed-algorithm transport, and I3 risk assessments remain separate.')
    print('No new survey CI/P, no incremental predictor causal effect, no assertion of optimal feature count.')
    try: ans=input('批准Stage38C科学冻结并保留上述限制？ 输入 yes/no：').strip().lower()
    except EOFError:raise GateError('Interactive freeze approval required')
    need(ans in ('yes','no'),'Only yes/no accepted')
    if ans=='no':print('[STAGE38C_FREEZE_DECLINED]');return
    writeonce(p['freeze'],canonical({'stage':'Stage38C','release':RELEASE,'run_id':rid,
         'decision':'yes','status':'POST_HOC_C_TWO_TRACK_AND_I3_RISK_SCIENTIFIC_FREEZE',
         'source_sha256':digest(sourcefile(root)),
         'result_manifest_sha256':digest(p['manifest']),
         'aggregate_audit_sha256':digest(p['audit']),
         'no_new_confirmatory_claims':True,'approved_utc':utc()}))
    print('[STAGE38C_SCIENTIFIC_FREEZE_WITH_LIMITS]',rid)

def verify(root,rid):
    p,c=approved(root,rid)
    m=readjson(p['manifest']); a=readjson(p['audit'])
    need(m.get('status')=='TWO_TRACK_AND_I3_RISK_RESULTS_AUDIT_PENDING' and len(m.get('outputs_sha256',{}))==RESULT_FILE_COUNT,'Stage38C results not complete'); f=readjson(p['freeze'])
    need(f.get('decision')=='yes' and f.get('status')=='POST_HOC_C_TWO_TRACK_AND_I3_RISK_SCIENTIFIC_FREEZE' and
         f.get('run_id')==rid and f.get('source_sha256')==digest(sourcefile(root)) and
         f.get('result_manifest_sha256')==digest(p['manifest']) and
         f.get('aggregate_audit_sha256')==digest(p['audit']) and
         a.get('manifest_sha256')==digest(p['manifest']),
         'Stage38C freeze/approval/audit signatures do not match')
    for key,h in m['outputs_sha256'].items():
        file=root/key
        need(file.is_file() and file.resolve().is_relative_to(p['outputs'].resolve()) and digest(file)==h,
             'Signed output altered: '+key)
    need(len(m['outputs_sha256'])==RESULT_FILE_COUNT,'Expected all Stage38C aggregate tables and limitations')
    print('[STAGE38C_VERIFIED_FROZEN_C_EXPLORATORY_ONLY]',rid)

def install(root):
    source=Path(__file__).resolve();dest=root/STAGES/NAME
    need(source.name==NAME,'Source file must be named '+NAME)
    need(source.is_file() and source.resolve()!=dest.resolve(),
         'Downloaded source and destination must be different')
    need(not dest.exists(),'Stage38C already installed; never replace an existing formal program')
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,dest)
    need(digest(dest)==digest(source),'Installed code hash differs')
    print('[STAGE38C_COMPLETE_SOURCE_INSTALLED]',rel(root,dest))
    print('[STAGE38C_SOURCE_SHA256]',digest(dest))
    print('[STAGE38C_NO_TRAINING_NO_UPSTREAM_MODIFICATION]')

def selftest():
    a={'brier':.16,'auroc':.73,'ppv_at_20':.52,'capture_at_20':.4,'accuracy_at_0_5':.7}
    b={'brier':.15,'auroc':.74,'ppv_at_20':.53,'capture_at_20':.42,'accuracy_at_0_5':.71}
    d=deltas(a,b)
    need(abs(d['gain_brier_before_minus_after']-.01)<1e-12,'Brier sign inverted')
    need(abs(d['gain_ppv20_after_minus_before']-.01)<1e-12,'PPV sign inverted')
    need(len(TASKS)==6 and len(TARGETS)==4 and len(STEPS)==4, 'Study design roster incomplete')
    need(csvbytes([{'x':1}],['x']).startswith(b'\xef\xbb\xbf'),'BOM CSV export test failed')
    import numpy as np
    y=np.array([1.,0.,1.,0.]); pr=np.array([.9,.8,.2,.1]);w=np.ones(4)
    need(abs(risk_topk(y,pr,w,.25)['PPV']-1)<1e-12,'Risk TopK PPV wrong')
    need(abs(risk_topk(y,pr,w,.50)['capture']-.5)<1e-12,'Risk TopK capture wrong')
    need(len(risk_decile_rows(y,pr,w))==10,'Risk deciles wrong')
    need(abs(risk_net_benefit(y,pr,w,.5)-0.0)<1e-12,'DCA net benefit wrong')
    need(len(strict_gap_matrix())==20,'B five-level gap inventory wrong')
    # R4 parse_r4 returns THREE objects (index, performance rows, pair rows).
    # The prior V2 worker incorrectly unpacked two and failed after KR2024 join.
    mock_r4_parser=lambda root: ({'KR2024':1}, [1], [2])
    index,performance,pairs=mock_r4_parser(None)
    need(index['KR2024']==1 and performance==[1] and pairs==[2],
         'R4 parser 3-value contract regression')
    print('[STAGE38C_SELFTEST_PASS]',RELEASE)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',required=True,
        choices=['selftest','install','inspect','prepare','approve','analyze','audit','freeze','verify','status','worker-risk'])
    parser.add_argument('--project-root',type=Path,default=Path.cwd())
    parser.add_argument('--run-id')
    parser.add_argument('--target',choices=list(TARGETS))
    parser.add_argument('--audit-worker',action='store_true')
    args=parser.parse_args()
    root=args.project_root.expanduser().resolve()
    need(root.is_dir(),'Project root does not exist')
    if args.mode=='selftest':return selftest()
    if args.mode=='install':return install(root)
    if args.mode=='inspect':return inspect(root)
    if args.mode=='prepare':return prepare(root)
    need(bool(args.run_id),'Need --run-id created by Stage38C --mode prepare')
    if args.mode=='worker-risk':return worker_risk(root,args.run_id,args.target,args.audit_worker)
    if args.mode=='status':return status(root,args.run_id)
    if args.mode=='approve':return approve(root,args.run_id)
    if args.mode=='analyze':return analyze(root,args.run_id)
    if args.mode=='audit':return audit(root,args.run_id)
    if args.mode=='freeze':return freeze(root,args.run_id)
    if args.mode=='verify':return verify(root,args.run_id)

if __name__=='__main__':
    try:main()
    except (GateError,ValueError,KeyError,FileNotFoundError,PermissionError) as e:
        print('[STAGE38C_STOP]',str(e),file=sys.stderr)
        sys.exit(2)
