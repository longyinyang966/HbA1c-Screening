#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage16 PRE-SELECTION, read-only preflight and prospective scientific review.

Does not choose S5/S7/S10, does not run stability, does not read 2024 data.
The final Stage16 selection/stability implementation is subject to approval of a
complete prospective review of the precise repeated-development protocol.
"""
from __future__ import annotations
import argparse, csv, hashlib, io, json, re, sys, zipfile
from datetime import datetime, timezone
from pathlib import Path

NAME = "Stage16_Prospective_Preflight.py"
BASE = Path("05_Modeling_and_Validation/01_Korea_Experiments")
STAGES = {
    13: dict(run="Stage13_20261116T124559_774436Z", info="I5", code="Stage 13_Korea_I5_30_Algorithm_Development.py", code_sha="cab9cd8a46f1a081e8b795fdea670b1b30abd1636afdc2987802a2b3f15489a2", status="STAGE13_I5_30_METHOD_TASKS_AUDITED_WITH_LIMITATIONS_PASS", manifest_sha="3f6f8b2b4c3395a54d73fb2bcf8ce1dcd67e898f1b231f36f5af9def3cad4f96"),
    14: dict(run="Stage14_20261116T160727_292441Z", info="I7", code="Stage 14_Korea_I7_30_Algorithm_Development.py", code_sha="65924ff1fb8a8b865ecf44dee875eeaf4195afa1b5f95563531fa596a3c7ef3c", status="STAGE14_I7_30_METHOD_TASKS_AUDITED_WITH_LIMITATIONS_PASS", manifest_sha="b7dd280c30d0cfe83035b379e289e0d047c2df3d9e82a7a80621ad6c9a7aed43"),
    15: dict(run="Stage15_20261117T044605_373246Z", info="I10", code="Stage 15_Korea_I10_30_Algorithm_Development.py", code_sha="66060191f5a686a92b14da88d9d75b56b8bd1e67c3edd49c4905f243c5c23bdc", status="STAGE15_I10_30_METHOD_TASKS_AUDITED_WITH_LIMITATIONS_PASS", manifest_sha="04165456652e880c8ba993c79a422bdff142a269187c7aa1e68cfa953aa36057")
}
M29_ADDENDUM = "Stage15_M29_Backend_Weight_Source_Addendum_20261117T075053867180Z.json"
M29_ADDENDUM_SHA = "145d0b3b6970a0267250c70f5d4a5aa712f268406567463384cf3f9d78050db2"
APPROVED_STAGE11 = ("14_Quality_Control_and_Audit/Stage11/Approvals/"
                    "Stage11_20261116T085707_571330Z/Stage11_Scientific_Freeze_APPROVED.json")


def need(x, message):
    if not x: raise RuntimeError("STAGE16_PREFLIGHT_STOP: " + message)


def sha(path:Path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()


def readj(path): return json.loads(path.read_text(encoding="utf-8"))


def path_in(root, relative):
    need(isinstance(relative,str) and not relative.startswith('/'),"unsafe registered path")
    p=(root/relative).resolve()
    need(p.is_relative_to(root),"path escapes project root")
    return p


def check_one_stage(root, st, conf, deep):
    run=root/BASE/conf['run']; code=root/'13_Code_and_Environment/11_Pipeline_Execution/stages'/conf['code']
    manifest=run/f'Stage{st}_Manifest.json'; gate=run/f'Stage{st}_Scientific_Gate.json'
    approval=root/f'14_Quality_Control_and_Audit/Stage{st}/Approvals'/conf['run']/f'Stage{st}_Scientific_Freeze_APPROVED.json'
    for p in (code,manifest,gate,approval): need(p.is_file(),f'Stage{st} missing required file {p}')
    need(sha(code)==conf['code_sha'],f'Stage{st} source code SHA changed')
    need(sha(manifest)==conf['manifest_sha'],f'Stage{st} Manifest SHA changed')
    a=readj(approval); m=readj(manifest); g=readj(gate)
    need(a.get('run_id')==conf['run'] and a.get('stage')==f'Stage{st}' and a.get('status')==conf['status'], f'Stage{st} approval mismatch')
    need(a.get('code_sha256')==sha(code) and a.get('manifest_sha256')==sha(manifest), f'Stage{st} approval SHA mismatch')
    need(a.get('eligible_method_count')==30 and a.get('real_oof_complete_count')==30, f'Stage{st} approval task count')
    need(m.get('run_id')==conf['run'] and m.get('stage')==f'Stage{st}' and m.get('code_sha256')==sha(code), f'Stage{st} Manifest lineage')
    need(m.get('KR2024_participant_or_outcome_access') is False, f'Stage{st} holdout-access flag')
    need(g.get('KR2024_participant_or_outcome_access') is False and g.get(f'{conf["info"]}_champion_selected') is False, f'Stage{st} premature champion/holdout access')
    need(g.get('accounted_method_tasks')==30 and g.get(f'eligible_{conf["info"].lower()}_development_oof_methods')==30, f'Stage{st} scientific gate count')
    need(isinstance(m.get('outputs'),dict) and isinstance(m.get('inputs'),dict),f'Stage{st} invalid Manifest')
    score=run/f'KR_{conf["info"]}_Eligible_Development_OOF_Scores_FOR_STAGE16_ONLY.csv'
    scores=list(csv.DictReader(score.open(encoding='utf-8-sig',newline='')))
    need(len(scores)==30 and {r['method_id'] for r in scores}=={f'M{i:02d}' for i in range(1,31)},f'Stage{st} score registry')
    sf=f'{conf["info"]}_oof_weighted_brier'
    for i in range(1,31):
        mid=f'M{i:02d}'
        p=run/f'Status_{mid}.json'; oof=run/f'OOF_{mid}.csv.gz'
        need(p.is_file() and oof.is_file(),f'Stage{st} {mid} missing status/OOF')
        status=readj(p)
        need(status.get('method_id')==mid and status.get('status')=='SUCCEEDED' and status.get('selection_eligible') is True and status.get('common_n')==8243 and status.get('five_outer_folds')==5 and status.get('KR2024_accessed') is False and status.get('algorithm_substitution') is False, f'Stage{st} {mid} qualification')
        value=next(r[sf] for r in scores if r['method_id']==mid)
        need(abs(float(value)-float(status[sf]))<1e-12,f'Stage{st} {mid} score/status mismatch')
        relative=str(oof.relative_to(root))
        need(m['outputs'].get(relative)==status.get('oof_sha256'),f'Stage{st} {mid} OOF SHA registry mismatch')
        # Even lightweight mode validates one-to-one hashes for sealed score, gate and statuses.
        for q in (p,):
            relative=str(q.relative_to(root));need(m['outputs'].get(relative)==sha(q),f'Stage{st} status SHA mismatch {mid}')
    for q in (score,gate):
        relative=q.relative_to(root).as_posix()
        need(m['outputs'].get(relative)==sha(q),f'Stage{st} output SHA mismatch {q.name}')
    if deep:
        for section in ('inputs','outputs'):
            for relative,digest in m[section].items():
                p=path_in(root,relative)
                need(p.is_file() and sha(p)==digest, f'Stage{st} {section} file SHA mismatch: {relative}')
        actual={p.relative_to(root).as_posix() for p in run.rglob('*') if p.is_file() and p!=manifest}
        need(actual==set(m['outputs']), f'Stage{st} sealed run contents changed (extra/missing files)')
    print(f'STAGE{st}_FROZEN_RECORD_PASS | {conf["info"]} | 30/30 | registered_outputs={len(m["outputs"])}')
    return {'stage':f'Stage{st}', 'run_id':conf['run'], 'information_set':conf['info'],
            'source_code_sha256':sha(code), 'manifest_sha256':sha(manifest),
            'approval_sha256':sha(approval),'scientific_gate_sha256':sha(gate),
            'eligible_methods':30,'manifest_registered_files':len(m['outputs']),
            'full_manifest_bytes_verified':deep}


def check(root, deep):
    need(root.is_dir() and (root/BASE).is_dir(),'project root not valid')
    source=root/APPROVED_STAGE11
    need(source.is_file(),'Stage11 scientific approval missing; historical audit pending state is not final approval')
    a=readj(source)
    need(a.get('stage') in ('Stage11',None) and a.get('run_id')=='Stage11_20261116T085707_571330Z', 'Stage11 signed run mismatch')
    need(abs(float(a.get('delta_MC_absolute_Brier',0))-0.005)<1e-15, 'Stage11 signed delta_MC mismatch')
    stage11={'path':APPROVED_STAGE11,'sha256':sha(source),'delta_MC':0.005,
             'declared_approver':a.get('approver_declared'),'approval_status':a.get('status')}
    print('STAGE11_SIGNED_DELTA_MC_0_005_PASS')
    records=[check_one_stage(root,st,conf,deep) for st,conf in STAGES.items()]
    addon=root/'14_Quality_Control_and_Audit/Stage15/Supplementary_Evidence'/M29_ADDENDUM
    need(addon.is_file(), 'M29 append-only source addendum not found')
    need(sha(addon)==M29_ADDENDUM_SHA, 'M29 addendum SHA mismatch')
    mj=readj(addon)
    need(mj.get('scientific_limitation')=='RETAIN_WITH_SPECIFIC_FINDINGS' and
         mj.get('M29_Stage16_qualification')=='UNCHANGED' and
         mj.get('training_weight_classification')=='MIXED_WEIGHT_SUPPORT' and
         mj.get('official_stage15_manifest_sha256')==STAGES[15]['manifest_sha'],
         'M29 weight-evidence scientific meaning mismatch')
    print('M29_MIXED_WEIGHT_SUPPORT_ADDENDUM_PASS')
    print('KR2024_ROLE_EXCLUSION_PASS | This program did not load 2024 data')
    return {'stage11_approval':stage11,'frozen_stages':records,
            'M29_stage15_addendum_sha256':M29_ADDENDUM_SHA,
            'M29_training_weight_classification':'MIXED_WEIGHT_SUPPORT',
            'KR2024_accessed':False,'full_manifest_bytes_verified':deep}


def plan_payload(root,evidence):
    return {
       'stage':'Stage16','contract_role':'PROSPECTIVE_REVIEW_ONLY',
       'research_outline':'2026-11-16 revised HbA1c outline: Stage16 four specified outputs',
       'scope':'Korea 2022-2023 only; three independent information-set selections',
       'eligible_algorithms':'M01-M30 for each I5/I7/I10; no retrospective exclusion based on weight support',
       'selection_rule':'minimum FULL-PRECISION legal-survey-weighted OUTER OOF Brier within EACH information set',
       'numerical_tie':'absolute Brier difference <=1e-12 then frozen calibration-quality and algorithm-ID tie breaks',
       'development_common_sample_n':8243,
       'cv_structure':'5 outer / 3 inner PSU-grouped, frozen shared outer folds',
       'outer_oof_primary_analysis':'recompute from the frozen Stage10/12 development Y and legal weights by participant key; compare to all 90 Stage13-15 registered scores',
       'no_external_holdout_access':'KR2024 never read in Stage16',
       'stability_scope_required_by_outline':'PSU-level repeated development or resampling, selection frequencies, top-two differences, ranking variability and weight/eligibility sensitivity',
       'stability_method_status':'NOT_YET_PRESPECIFIED_IN_SUFFICIENT_DETAIL_FOR_EXECUTION',
       'critical_methodological_distinction':'PSU resampling of FIXED OOF predictions quantifies conditional rank sensitivity; it is NOT equivalent to repeated model redevelopment',
       'questions_for_researcher_before_stage16_selection':[
          'Confirm exact PSU-level repeated-development/re-sampling estimand and legal complex-survey design method, with strata and singleton-PSU rules.',
          'Specify replication count, deterministic seed, within-replicate model-training and selection scheme, and failure handling BEFORE Stage16 execution.',
          'Confirm calibration-quality tie-break metric is explicitly defined by frozen Stage12 contract (do not invent).',
          'Confirm Stage16 full OOF re-scoring uses exact signed Stage09/Stage10/Stage12 sample, weights and PSU identifiers.',
       ],
       'scientific_output_contract':['KR_Three_Strategies_Manifest','Winner_RunnerUp','Winner_Stability','Full_OOF_Audit'],
       'future_stage':'Stage17 only after Stage16 final scientific approval',
       'm29_explanation':'Mixed weight support: 2 winning CatBoost outer fits have weight-supported source; 3 NeuralNetTorch winning outer fits ignore training weight. No historical per-fit call trace. Eligibility unchanged.',
       'no_champion_selected_here':True,'no_retraining_here':True,
       'parents':evidence,
    }


def export(root,evidence):
    folder=root/'00_Project_Management/04_Organization_Reports'
    need(folder.is_dir(), 'existing 04_Organization_Reports folder missing; not creating project structure')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out=folder/f'Stage16_Prospective_Review_{stamp}.zip'
    plan=plan_payload(root,evidence)
    data={'Stage16_Prospective_Plan.json':json.dumps(plan,ensure_ascii=False,indent=2,sort_keys=True).encode('utf8'),
          'Stage16_Upstream_Evidence.json':json.dumps(evidence,ensure_ascii=False,indent=2,sort_keys=True).encode('utf8')}
    info={'stage':'Stage16','created_utc':datetime.now(timezone.utc).isoformat(),
          'files_sha256':{k:hashlib.sha256(v).hexdigest() for k,v in data.items()},
          'source_sha256':sha(Path(__file__).resolve()),
          'stage16_champion_selection_executed':False,
          'PSU_stability_executed':False}
    data['Stage16_Review_Integrity.json']=json.dumps(info,ensure_ascii=False,indent=2,sort_keys=True).encode('utf8')
    with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED) as z:
        for name,contents in data.items():z.writestr(name,contents)
    with zipfile.ZipFile(out) as z:need(z.testzip() is None,'ZIP CRC failed')
    print('STAGE16_PROSPECTIVE_REVIEW_EXPORT_PASS')
    print('STAGE16_CHAMPION_NOT_SELECTED | STABILITY_NOT_RUN | KR2024_NOT_ACCESSED')
    print('REVIEW_ZIP:',out)
    return out


def selftest():
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as td:
        p=Path(td)/'file';p.write_bytes(b'hello')
        need(sha(p)=='2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824', 'SHA test')
        try:path_in(Path(td).resolve(),'../outside')
        except RuntimeError:pass
        else:raise RuntimeError('path escape not rejected')
    print('STAGE16_PROSPECTIVE_SYNTHETIC_SELFTEST_PASS')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('command',choices=['selftest','preflight','prepare'])
    ap.add_argument('--project-root',type=Path)
    ap.add_argument('--deep-sha',action='store_true',help='verify ALL frozen Stage13-15 registered source/output files, rather than essential status and metadata only')
    args=ap.parse_args()
    if args.command=='selftest':selftest();return
    need(args.project_root is not None,'--project-root required')
    root=args.project_root.resolve()
    evidence=check(root,args.deep_sha)
    print('STAGE16_UPSTREAM_PREFLIGHT_PASS')
    if args.command=='prepare':export(root,evidence)

if __name__=='__main__':
    try:main()
    except Exception as e:
        print(f'STAGE16_STOP: {e}',file=sys.stderr)
        sys.exit(2)
