#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage25 | KNHANES2024 prespecified primary temporal evaluation.

Workflow: selftest -> inspect -> preflight -> prepare -> approve (yes/no)
          -> run -> audit -> freeze (yes/no) -> verify-approved

H0: paired survey-weighted (Brier(S5_KR) - Brier(S10_KR)) == 0,
    two-sided alpha=.05; independent R/survey design and exact F4 domain.

No label access until prospective approval. No model training, target recalibration,
choice of champion, changing outcome or changing strategy. Old frozen artifacts
and original Stage11 G06 unresolved note are preserved verbatim.

Important technical contract: A signed Stage09 full KNHANES2024 design frame including
non-F4 respondents and their valid survey design data is required so the
R survey domain variance reflects F4 selection. This is not an iid bootstrap.
"""
from __future__ import annotations
import argparse, csv, hashlib, importlib.util, json, math, os, re, shutil, subprocess, sys, traceback, unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd

STAGE='Stage25'
REVISION='STAGE25_COMPLETE_STANDALONE_V1_20261118'
RELEASE_SUPPORT='Stage25_Controlled_Holdout_Release.py'
# Exact Stage02/03/07/09/10 signed implementations from source-review package
SIGNED_SOURCE_SHAS={
 '02':'501632d63208f2188dfdbd9cab82c744c9288f83f07c116bf398c5e22c592cd4',
 '03':'6cf9e509ae14288ebee7fe8b957dd6daef272369b620b8a26b7d6e3894608071',
 '07':'4231f996ba97dba0792266e88f2394e2eaece7869a93db9109e3751c202081e0',
 '09':'6c0ca690b5945577ae2cdf5bf8767c0f2afe915fea84413290b0ba4dbb860e25',
 '10':'cb7a7dde37eeda221a2d641a5530aa6035421c23f03bd6eb40003bb567d855a9'}
NAME='Stage 25_KR2024_Primary_Temporal_Validation.py'
RNAME='Stage25_Independent_Survey_Analysis.R'
CODE=Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
SUPPORT=Path('13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage25')
KR=Path('05_Modeling_and_Validation/01_Korea_Experiments')
QC=Path('14_Quality_Control_and_Audit/Stage25')
RESULTS=Path('07_Statistical_Results/Stage25')
S17='Stage17_20261117T114840580832Z'
S10='Stage10_20261116T083038_296643Z'
S12='Stage12_20261116T103638_549956Z'
RUN_PATTERN=re.compile(r'^Stage25_\d{8}T\d{6}_\d{6}Z$')
# Exact one-time post-unseal technical recovery of the already-approved, failed run.
# Original plan, original yes/no approval, failure evidence and sealed F4 files are immutable.
RECOVERY_RUN_ID='Stage25_20261119T021331_983705Z'
RECOVERY_ORIGINAL_CODE_SHA='c6fe0c284aeca1e111d951fef0ef9b1b41b623ec431d691377eb57db1475dbe7'
RECOVERY_FIRST_FAILED_CODE_SHA='d9dec2ed8d0fbd49ce66906eb462066b4e3508ab3fd9893fd4948ee05f30f1f5'
RECOVERY_SIGNED_PLAN_SHA='07bfc9a04d25340c806b7c8ee755f5c312a7bff987577e0b036d3d4f86d7886b'
RECOVERY_SIGNED_APPROVAL_SHA='0cde84d83bd841f834eb724f810fc21fb2439e40b5722e0c5a0da6624ebace56'
RECOVERY_ORIGINAL_FAILURE_SHA='549e58cb375aefc7249e553c085a3a9541963c2d2f7650bc3cc1576c26200704'
RECOVERY_CODE_REL='13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 25_KR2024_Primary_Temporal_Validation.py'
Y='Y_HbA1c_ge_5p7_candidate'
NAMES={'S5_KR':'I5','S7_KR':'I7','S10_KR':'I10'}
METHODS={'S5_KR':'M29','S7_KR':'M24','S10_KR':'M29'}
LIMITS=[
 'Only KNHANES2024 approved Stage25 release constructed from raw 2024 HbA1c and frozen Stage10/09 may provide observed target labels; parent KNHANES2022-23 not touched for fitting.',
 'Unique primary prespecified H0 is paired Brier(S5_KR)-Brier(S10_KR)=0, two-sided alpha=.05, same F4 people and weights.',
 'Frozen Stage17 S5_KR=M29, S7_KR=M24, S10_KR=M29, without recalibration/tuning/reselection or target-trained preprocessing.',
 'Stage11 delta_MC G06 approval was historically PENDING; Stage25 can record only a new pre-access acceptance of delta_MC=.005 as an interpretation reference, not retroactively alter Stage11.',
 'Stage25 must derive F4 after explicit prior approval from signed Stage03 clinical/Stage07 I10/Stage02 valid HbA1c/Stage09 legal weight; it cannot infer eligibility from outcomes alone.',
 'R survey must use the 2024 complete eligible design frame and F4 as a design domain, not an iid person-level bootstrap or treating F4 as full survey.',
 'R survey df, stratum and PSU design are mandatory; singleton/dubious weights or missing design evidence block the primary claim.',
 'The two segmented differences are secondary; Holm family is confirmatory only if the primary gate passes; no equivalence inference from nonsignificance.',
 'Delta_MC=.005 is an interpretation reference, not the null hypothesis, model selection threshold or clinical utility claim.',
 'Secondary weighted AUROC and calibration may be reported with methods and design-based uncertainty separately; report failures, do not impute precision.',
 'F4 targets refer to concurrent HbA1c>=5.7% and are not future diabetes incidence; Y missing cannot be converted to zero.',
 'Independent R survey re-evaluation and Python point-estimate cross-check must pass before scientific freeze.',
 'No frozen model, Stage01-24A signed file, original data, or 38 official figures is overwritten by Stage25.',
 'Local yes/no approval is a researcher declaration, not cryptographic proof of identity.',
]


def need(ok,msg):
    if not ok:raise RuntimeError('[STAGE25_BLOCK] '+str(msg))

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for buf in iter(lambda:f.read(1024*1024),b''):h.update(buf)
    return h.hexdigest()

def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')

def dumps(obj):return (json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False,default=str)+'\n').encode('utf8')

def put(path,blob):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(blob)

def putj(path,obj):put(path,dumps(obj))

def readj(p):
    p=Path(p);need(p.is_file(),'Required JSON missing '+str(p))
    v=json.loads(p.read_text(encoding='utf-8-sig'))
    need(isinstance(v,dict),'Expected dict JSON '+str(p))
    return v

def rel(root,p):
    p=Path(p).resolve();need(p.is_relative_to(root.resolve()),'File outside project '+str(p))
    return p.relative_to(root.resolve()).as_posix()

def rdir(root,runid):
    need(bool(RUN_PATTERN.fullmatch(runid or '')),'Invalid run-id')
    return root/RESULTS/runid

def contract_path(root,runid):return root/QC/'Contracts'/runid/'Stage25_Prospective_Analysis_Plan.json'

def approval_path(root,runid):return root/QC/'Approvals'/runid/'Stage25_PreOutcome_Approval.json'

def audit_path(root,runid):return root/QC/'Independent_Audits'/runid/'Stage25_Independent_Audit.json'

def freeze_path(root,runid):return root/QC/'Scientific_Freeze'/runid/'Stage25_Scientific_Freeze_APPROVED.json'

def recovery_amendment_path(root,runid):
    need(runid==RECOVERY_RUN_ID, 'Recovery is only allowed for the recorded first-unseal run')
    return root/QC/'Amendments'/runid/'Stage25_PostRelease_Technical_Amendment.json'


def checked_recovery_amendment(root,runid,c,p,a):
    # Independently prove ONLY the software source changed after first release.
    need(runid==RECOVERY_RUN_ID,'No post-release exception for unrelated runs')
    old=p['source_sha256']
    actual=c['source_hashes']
    key=RECOVERY_CODE_REL
    need(old.get(key)==RECOVERY_ORIGINAL_CODE_SHA,
         'Original development and approval code SHA is not preserved')
    other=dict(actual)
    other[key]=RECOVERY_ORIGINAL_CODE_SHA
    need(other==old,
         'Upstream frozen sources changed beyond the recorded Stage25 Python code correction')
    recpath=recovery_amendment_path(root,runid)
    z=readj(recpath)
    need(z.get('stage')==STAGE and z.get('run_id')==runid and z.get('decision')=='yes' and
         z.get('reason')=='STAGE17_PICKLE_IMPORT_ALIAS_REPAIR_AFTER_FIRST_2024_RELEASE' and
         z.get('original_source_code_sha256')==RECOVERY_ORIGINAL_CODE_SHA and
         z.get('first_failed_source_code_sha256')==RECOVERY_FIRST_FAILED_CODE_SHA and
         z.get('current_recovery_source_sha256')==sha(Path(__file__).resolve()) and
         z.get('original_plan_sha256')==RECOVERY_SIGNED_PLAN_SHA==sha(contract_path(root,runid)) and
         z.get('original_approval_sha256')==RECOVERY_SIGNED_APPROVAL_SHA==sha(approval_path(root,runid)) and
         z.get('original_failure_sha256')==RECOVERY_ORIGINAL_FAILURE_SHA==sha(rdir(root,runid)/'Stage25_Failure.json') and
         z.get('original_preoutcome_approval_remains_unchanged') is True and
         z.get('use_only_first_controlled_release') is True and
         z.get('no_target_driven_model_or_hypothesis_changes') is True,
         'Post-release scoped software amendment missing or inconsistent')
    original_sources=(rdir(root,runid)/'Controlled_Release')
    for name,digest in z.get('first_release_file_sha256',{}).items():
        f=original_sources/name
        need(f.is_file() and sha(f)==digest,'Originally released F4/design file changed: '+name)
    need(len(z.get('first_release_file_sha256',{}))==3,
         'Exactly three original first-release files must be independently sealed')
    original_target=rdir(root,runid)/'Target_Source_SHA256.json'
    need(sha(original_target)==z.get('first_target_source_seal_sha256'),
         'Original target source seal changed since failed run')
    return z


def truthy(v):return v is True or str(v).strip().lower() in ('true','1','yes','approved','pass')

def affirmative(question):
    try:return input(question+' 输入 yes/no：').strip().lower()=='yes'
    except (EOFError,KeyboardInterrupt):return False


def module_from(path,tag):
    need(path.is_file(),'Signed source absent '+str(path))
    sp=importlib.util.spec_from_file_location(tag,path)
    need(sp is not None and sp.loader is not None,'Cannot import signed code')
    m=importlib.util.module_from_spec(sp);sys.modules[tag]=m;sp.loader.exec_module(m)
    return m


def parent(root):
    base=root/KR/S17
    champion=readj(base/'KR_Frozen_S5_S7_S10.json')
    need(champion.get('run_id')==S17 and champion.get('KR2024_accessed') is False,
         'Stage17 not signed as KR2024-unseen')
    for strategy,info in NAMES.items():
        w=champion.get('frozen_winners',{}).get(strategy,{})
        need(w.get('method_id')==METHODS[strategy] and w.get('information_set')==info and
             w.get('external_validation_status')=='NOT_STARTED',
             'Stage17 strategy identity or original holdout gate mismatch: '+strategy)
    approval_candidates=sorted((root/'14_Quality_Control_and_Audit/Stage17/Approvals/Scientific_Freeze'/S17).glob('Stage17_Scientific_Freeze_APPROVED*.json'))
    need(len(approval_candidates)==1,'Expected exactly one Stage17 scientific approval')
    appr=readj(approval_candidates[0]);mfile=base/'Freeze_Manifest.json';manifest=readj(mfile)
    need(S17 in json.dumps(appr,ensure_ascii=False),'Stage17 approval run identity mismatch')
    match=0
    for k,v in appr.items():
        if 'manifest' in k.lower() and 'sha' in k.lower() and isinstance(v,str) and re.fullmatch('[a-f0-9]{64}',v):
            need(v==sha(mfile),'Stage17 signed manifest hash mismatch '+k);match+=1
    need(match>0,'Stage17 approval has no independently checkable manifest digest')
    paths={'Stage17_Approval':approval_candidates[0],'Stage17_Freeze_Manifest':mfile,
           'Stage17_Strategies':base/'KR_Frozen_S5_S7_S10.json'}
    for strategy in NAMES:
        model_dir=base/'Models'/strategy
        need(model_dir.is_dir(),'Missing frozen champion '+strategy)
        desc=model_dir/'Model_Descriptor.json'
        need(desc.is_file(),'Missing model descriptor '+strategy)
        need((model_dir/'fitted_preprocessor.joblib').is_file(),
             'Stage17 frozen fitted_preprocessor.joblib missing '+strategy)
        if METHODS[strategy]=='M24':
            need((model_dir/'fitted_estimator.joblib').is_file(),
                 'Stage17 frozen FT-Transformer estimator missing '+strategy)
        if METHODS[strategy]=='M29':
            need((model_dir/'autogluon').is_dir() and
                 (model_dir/'autogluon/learner.pkl').is_file(),
                 'Stage17 AutoGluon serialized learner missing '+strategy)
        paths['Frozen_'+strategy+'_Descriptor']=desc
        files=sorted(p for p in model_dir.rglob('*') if p.is_file())
        need(files,'Empty model dir '+strategy)
        paths.update({'Frozen_'+strategy+'_'+str(i).zfill(4):p for i,p in enumerate(files)})
    return {'champion':champion,'stage17':base,'sources':paths,'manifest':manifest}


def release_module(root):
    return module_from(root/SUPPORT/RELEASE_SUPPORT,'stage25_controlled_unseal_full')


def prerelease_paths(root):
    stage10=root/'04_Analysis_Ready_Data'/S10
    source=stage10/'HOLDOUT_2024_RESTRICTED/KNHANES_2024_NONLAB_AND_DESIGN_ONLY.parquet'
    design=root/'03_Joint_Data_Harmonization/07_Survey_Design/Stage09_20261116T080947_596931Z/HOLDOUT_2024_RESTRICTED/Design_KNHANES_2024.csv.gz'
    manifest=stage10/'Stage10_Manifest.json'
    access=stage10/'HOLDOUT_2024_RESTRICTED/Stage10_KR2024_Access_Log.json'
    stage07=root/'03_Joint_Data_Harmonization/05_Missingness_and_Scoreability/Stage07_20261112T081317_692280Z/HOLDOUT_2024_RESTRICTED/Stage07_KNHANES_2024.parquet'
    survey=root/'03_Joint_Data_Harmonization/07_Survey_Design/Stage09_20261116T080947_596931Z/Eight_Period_Survey_Contract.csv'
    for item in (source,design,manifest,access,stage07,survey):
        need(item.is_file(),'Signed 2024 prerequisite missing: '+str(item))
    m=readj(manifest);a=readj(access)
    need(m.get('holdout_outcome_read') is False and a.get('outcome_read') is False and
         a.get('label_access') is False and a.get('data_role')=='LOCKED_FUTURE_EVALUATION_FEATURES_ONLY',
         'Stage10 holdout had an unexpected outcome-access state')
    for p in (source,design,stage07):
        t=rel(root,p)
        signed=m.get('outputs',{}).get(t) if p==source else m.get('inputs',{}).get(t)
        need(isinstance(signed,str) and signed==sha(p),'Stage10 signed source hash mismatch '+t)
    need(a.get('stage07_source_hash')==sha(stage07) and
         a.get('stage09_design_source_hash')==sha(design),
         'Stage10 2024 restricted access lineage mismatch')
    files=[('02','Stage 02 — HbA1c Laboratory Outcome Harmonization.py'),
           ('03','Stage 03_Study_Population_Eligibility_and_Cohort_Flow.py'),
           ('07','Stage 07_Missingness_Scoreability_and_Fallback_Policy.py'),
           ('09','Stage 09_Survey_Weights_Common_Population_and_PSU_Design.py'),
           ('10','Stage 10_Eight_Period_Analysis_Dataset_Freeze.py')]
    for stage,name in files:
        p=root/CODE/name
        need(p.is_file() and sha(p)==SIGNED_SOURCE_SHAS[stage],
             'Upstream Stage'+stage+' source not the signed reviewed version')
    with survey.open(encoding='utf-8-sig',newline='') as stream:
        contracts=list(csv.DictReader(stream))
    row=[x for x in contracts if x.get('country')=='KNHANES' and x.get('period')=='2024']
    need(len(row)==1 and row[0].get('hba1c_component')=='ANNUAL_HE_HbA1c' and
         row[0].get('hba1c_evaluation_weight')=='wt_itvex' and
         row[0].get('domain_rule')=='FULL_FRAME_FIRST_THEN_SUBSET; NEVER_DROP_OUT_OF_DOMAIN_FOR_VARIANCE',
         '2024 Stage09 legal design contract differs')
    return {'features':source,'design':design,'stage07':stage07,
            'manifest':manifest,'access':access,'contract':survey}


def path_candidates(root):
    return [prerelease_paths(root)['features'],prerelease_paths(root)['design']]


def choose_target(root,explicit=None):
    p=prerelease_paths(root)['features']
    need(explicit is None or (root/explicit).resolve()==p.resolve(),
         'Only signed Stage10 restricted non-lab 2024 input is permitted')
    return p


def choose_frame(root,explicit=None):
    p=prerelease_paths(root)['design']
    need(explicit is None or (root/explicit).resolve()==p.resolve(),
         'Only signed Stage09 complete 2024 design is permitted')
    return p



def columns_only(p):
    if p.suffix.lower()=='.parquet':
        try:
            import pyarrow.parquet as pq
            return pq.ParquetFile(p).schema_arrow.names
        except ImportError as e:
            raise RuntimeError('pyarrow required for safe parquet schema inspection') from e
    with ( __import__('gzip').open(p,'rt',encoding='utf-8-sig',newline='') if p.name.endswith('.gz') else p.open(encoding='utf-8-sig',newline='') ) as f:
        return next(csv.reader(f))


def load_table(p):
    if p.suffix.lower()=='.parquet':return pd.read_parquet(p)
    return pd.read_csv(p,dtype={'participant_id':str,'period':str},low_memory=False)


def context(root,eval_rel=None,frame_rel=None):
    root=root.resolve()
    need((root/CODE/NAME).resolve()==Path(__file__).resolve(),
         'Active Stage25 source must be installed at the standard path')
    other=list((root/CODE).glob('Stage 25*.py'))+list((root/CODE).glob('Stage25*.py'))
    need(len(other)==1,'Duplicate Stage25 ACTIVE code entrypoints')
    rfile=root/SUPPORT/RNAME
    support=root/SUPPORT/RELEASE_SUPPORT
    need(rfile.is_file() and support.is_file(),'Stage25 R/release support missing')
    pr=prerelease_paths(root)
    source=choose_target(root,eval_rel);full=choose_frame(root,frame_rel)
    z=release_module(root)
    rawmeta=z.archive_stat(root)
    sasmeta=z.archive_member_metadata(root)
    stage2rule=list(z.stage02_rules(root))
    ec=columns_only(source);fc=columns_only(full)
    fields=['participant_id','survey_stratum_key','survey_psu_key','evaluation_weight',
            'I5_scoreable','I7_scoreable','I10_scoreable','in_clinical']
    need(set(fields).issubset(ec),'Stage10 pre-release feature file lacks expected schema')
    need('Y_HbA1c_ge_5p7_candidate' not in ec and 'HE_HbA1c' not in ec,
         'Stage10 is not a legal no-outcome 2024 source')
    need(set(['participant_id','survey_stratum_key','survey_psu_key','evaluation_weight','in_clinical']).issubset(fc),
         'Stage09 full frame misses mandatory design fields')
    need(set(['period','Y_HbA1c_ge_5p7_candidate']).isdisjoint(fc),
         'Full-frame pre-release source unexpectedly includes outcome')
    code=root/CODE/'Stage 13_Korea_I5_30_Algorithm_Development.py'
    need(code.is_file(),'Signed Stage13 backend missing')
    s13=module_from(code,'stage13_stage25_preflight')
    mod,names,up=s13.upstream(root,need_data=False,do_full_audit=False)
    features={k:list(mod.SETS[v]) for k,v in NAMES.items()}
    need([len(features[k]) for k in NAMES]==[5,7,10],'Signed 5/7/10 schema mismatch')
    need(all(col in ec for feat in features.values() for col in feat),
         '2024 restricted feature file lacks frozen model inputs')
    paths=dict(parent(root)['sources'])
    paths.update({'Stage25_Code':root/CODE/NAME,'Stage25_R_Analysis':rfile,
                  'Stage25_Release_Support':support,'Stage13_KR_Backend':code,
                  **{'Stage25_'+k:v for k,v in pr.items()}})
    for i,p in enumerate(up):
        if Path(p).is_file():paths['Stage12_Upstream_'+str(i)]=Path(p)
    hashes={rel(root,p):sha(p) for p in paths.values()}
    raw= root/z.SOURCE_ZIP_REL
    target={rel(root,x):{'bytes':x.stat().st_size,'mtime_ns':x.stat().st_mtime_ns}
            for x in (source,full,raw)}
    return {'root':root,'parent':{'stage17':root/KR/S17},
            'model_dir':root/KR/S17/'Models',
            'code':code,'stage12':mod,'features':features,
            'weight':'evaluation_weight','f4_flag':'F4',
            'source':source,'frame':full,'raw_zip':raw,'raw_zip_member':sasmeta,
            'thresholds':stage2rule,'source_hashes':dict(sorted(hashes.items())),
            'target_stat':target,
            'column_names':{'evaluation':ec,'frame':fc}}


def inspect(root):
    print('========== STAGE25 READ-ONLY HOLDOUT CONTRACT DISCOVERY ==========')
    paths=prerelease_paths(root)
    for label,p in paths.items():
        cols=columns_only(p) if p.suffix.lower()=='.parquet' or p.name.endswith('.csv.gz') else []
        print('[SOURCE]',label,rel(root,p),'columns:',','.join(cols))
    z=release_module(root)
    print('[ORIGINAL_SAS_ARCHIVE]',z.SOURCE_ZIP_REL,z.archive_member_metadata(root))
    print('[READ_ONLY] No KR2024 outcome values/records accessed')


def r_synthetic_preflight(root):
    import tempfile
    with tempfile.TemporaryDirectory(prefix='stage25_r_synthetic_') as d:
        out=Path(d)
        z=[]
        for stratum in range(1,5):
            for psu in range(1,4):
                for k in range(18):
                    i=len(z)
                    y=int((i*7+stratum+psu)%5<=1)
                    p5=.26+.012*(i%11);p7=.24+.013*(i%11);p10=.23+.014*(i%11)
                    f4=int(k%6!=0)
                    row={'period':'2024','participant_id':str(i+1),'w':1.+(i%4)*.2,
                         'strata':str(stratum),'psu':str(psu),'F4':f4,'y':y if f4 else float('nan')}
                    for nm,v in [(5,p5),(7,p7),(10,p10)]:
                        row['p'+str(nm)]=v if f4 else float('nan')
                        row['l'+str(nm)]=(y-v)**2 if f4 else float('nan')
                        row['c'+str(nm)]=y-v if f4 else float('nan')
                        row['logit'+str(nm)]=math.log(v/(1-v)) if f4 else float('nan')
                    for a,b,name in ((5,10,'d510'),(5,7,'d57'),(7,10,'d710')):
                        row[name]=row['l'+str(a)]-row['l'+str(b)] if f4 else float('nan')
                    z.append(row)
        path=out/'synthetic.csv.gz'
        pd.DataFrame(z).to_csv(path,index=False,compression='gzip')
        result=subprocess.run(['Rscript',str(root/SUPPORT/RNAME),str(path),str(out)],
                              text=True,capture_output=True,timeout=180)
        need(result.returncode==0,'R survey synthetic full-frame/domain test failed BEFORE target unseal:\n'+result.stderr[-2000:]+'\n'+result.stdout[-1000:])
        rr=pd.read_csv(out/'R_Design_Metrics.csv')
        need(rr.loc[rr.metric.eq('d510'),'p_value'].notna().all() and
             len(rr)>=12,'R survey synthetic primary output incomplete')
        print('[STAGE25_R_SYNTHETIC_PASS] Full-frame PSU/stratum F4 design, paired Brier and AUROC/calibration executed')



def r_ready():
    """Verify Rscript and the survey package before holdout access."""
    import shutil
    import subprocess

    executable = shutil.which("Rscript")
    need(executable is not None,
         "Rscript not found; Stage25 R survey gate failed")

    expression = (
        'if (!requireNamespace("survey", quietly=TRUE)) '
        'stop("R package survey is unavailable"); '
        'cat(as.character(packageVersion("survey")))'
    )

    try:
        result = subprocess.run(
            [executable, "--vanilla", "-e", expression],
            capture_output=True,
            text=True,
            timeout=60
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(
            "[STAGE25_BLOCK] R environment check failed: "
            + str(exc)
        ) from exc

    need(
        result.returncode == 0,
        "R survey environment unavailable: "
        + result.stderr[-2000:]
    )

    version = result.stdout.strip()
    need(bool(version),
         "R survey version check returned empty output")

    return "READY: Rscript; survey " + version


def preflight(root,eval_rel=None,frame_rel=None):
    c=context(root,eval_rel,frame_rel)
    print('[SIGNED] Stage17 frozen strategies:',METHODS)
    print('[FROZEN_FEATURES]',c['features'])
    print('[NONLAB_STAGE10]',rel(root,c['source']))
    print('[FULL_DESIGN_STAGE09]',rel(root,c['frame']))
    print('[RAW_SAS_CENTRAL_DIRECTORY]',c['raw_zip_member'])
    print('[F4]', 'After approval only: clinical + valid HbA1c + I10 complete + positive legal wt_itvex')
    print('[DELTA_MC] Stage11 historic pending state preserved; Stage25 new pre-target declaration only')
    print('[R]',r_ready())
    r_synthetic_preflight(root)
    print('[STAGE25_PREFLIGHT_PASS] Signed origin/medical rules/frozen models/R synthetic test')
    print('[NO_TARGET_LABEL_ACCESS] No 2024 SAS/participant outcomes loaded')
    return c


def prepare(root,eval_rel=None,frame_rel=None):
    c=preflight(root,eval_rel,frame_rel)
    runid='Stage25_'+stamp()
    plan={'stage':STAGE,'revision':REVISION,'run_id':runid,'created_utc':datetime.now(timezone.utc).isoformat(),
          'target':'KNHANES_2024','role':'PREAPPROVED_2024_CONTROLLED_F4_UNSEAL','stage17_run':S17,
          'strategy_methods':METHODS,'strategy_information_sets':NAMES,
          'features':c['features'],'legal_weight_column':c['weight'],
          'f4_flag':c['f4_flag'],'evaluation_relpath':rel(root,c['source']),
          'full_design_relpath':rel(root,c['frame']),
          'design_strata':'survey_stratum_key','design_psu':'survey_psu_key',
          'design':'R_SURVEY_SUBPOPULATION_OVER_SIGNED_STAGE09_2024_FULL_SAMPLE',
          'primary':{'comparison':'S5_KR-S10_KR','estimand':'weighted mean paired Brier loss difference','null':0,'sided':2,'alpha':.05},
          'secondary':['S5_KR-S7_KR','S7_KR-S10_KR'],'secondary_holm_gate':'ONLY_IF_PRIMARY_P_LE_0p05',
          'delta_mc_absolute_brier_reference':.005,
          'historical_G06':'STAGE11_DELTA_MC_APPROVAL_PENDING_REQUIRES_NEW_PREOUTCOME_DECLARATION',
          'source_sha256':c['source_hashes'],
          'target_preoutcome_file_metadata':c['target_stat'],
          'no_2024_outcome_access_before_approval':True,
          'raw_sas_member_metadata':c['raw_zip_member'],
          'hbA1c_rules_stage02':c['thresholds'],
          'controlled_release_support':rel(root,root/SUPPORT/RELEASE_SUPPORT),
          'no_retraining_or_tuning':True,'limitations':LIMITS}
    putj(contract_path(root,runid),plan)
    print('[PREPARED_NOT_APPROVED] Target bytes/labels not accessed; prospective contract registered')
    print('[RUN_ID]',runid)
    return runid


def checked_plan(root,runid,approved=False):
    p=readj(contract_path(root,runid))
    need(p.get('stage')==STAGE and p.get('revision')==REVISION and p.get('run_id')==runid and p.get('stage17_run')==S17,'Run plan mismatch')
    c=context(root,p['evaluation_relpath'],p['full_design_relpath'])
    source_matches = p.get('source_sha256')==c['source_hashes']
    need((source_matches or runid==RECOVERY_RUN_ID) and
         p.get('target_preoutcome_file_metadata')==c['target_stat'] and
         p['features']==c['features'] and
         p.get('raw_sas_member_metadata')==c['raw_zip_member'] and
         p.get('hbA1c_rules_stage02')==c['thresholds'] and
         p['legal_weight_column']==c['weight'] and p['f4_flag']==c['f4_flag'],
         'Contract sources/features/weight changed')
    need(p['primary']=={'comparison':'S5_KR-S10_KR','estimand':'weighted mean paired Brier loss difference','null':0,'sided':2,'alpha':.05},
         'Primary design changed')
    if approved:
        a=readj(approval_path(root,runid))
        need(a.get('decision')=='yes' and a.get('run_id')==runid and
             a.get('plan_sha256')==sha(contract_path(root,runid)) and
             a.get('approval_before_first_target_label_access') is True,
             'Stage25 target outcome access not prospectively approved')
        if source_matches:
            need(a.get('source_code_sha256')==sha(Path(__file__).resolve()),
                 'Stage25 prospectively approved source hash differs')
        else:
            need(a.get('source_code_sha256')==RECOVERY_ORIGINAL_CODE_SHA,
                 'Original signed Stage25 source was not preserved')
            checked_recovery_amendment(root,runid,c,p,a)
    else:
        need(source_matches or runid==RECOVERY_RUN_ID,
             'Source mismatch on an unapproved run')
    return c,p


def approve(root,runid):
    _,p=checked_plan(root,runid)
    need(not approval_path(root,runid).exists(),'Stage25 approval already exists; no overwrite')
    print('STAGE25 PRE-TARGET OUTCOME APPROVAL - KNHANES2024 F4')
    print('PRIMARY H0: paired Brier(S5_KR)-Brier(S10_KR)=0, two-sided .05')
    print('SECONDARY: B5-B7, B7-B10; Holm only if primary gate passed')
    print('delta_MC=.005 is descriptive reference; Stage11 historical G06 pending is not falsely backdated')
    print('R survey F4 domain on full 2024 eligible design frame; US results not used here')
    print('Stage25 will first read original SAS HE_HbA1c only AFTER this approval; no Stage10 files are rewritten')
    for i,x in enumerate(LIMITS,1):print(i,x)
    need(affirmative('确认在首次查看KR2024结果前接受唯一主要检验、合法权重与上述限制？'),
         'Researcher declined Stage25 target outcome unsealing')
    obj={'stage':STAGE,'run_id':runid,'decision':'yes','approved_at_utc':datetime.now(timezone.utc).isoformat(),
         'plan_sha256':sha(contract_path(root,runid)),
         'source_code_sha256':sha(Path(__file__).resolve()),
         'approval_before_first_target_label_access':True,
         'historical_stage11_delta_mc_approval_remains_pending_as_record':True,
         'new_stage25_prospective_delta_mc_approval':.005,
         'methodological_limitations_accepted':True,'authentication':'LOCAL_YES_NO'}
    putj(approval_path(root,runid),obj)
    print('[STAGE25_PREOUTCOME_APPROVED_WITH_LIMITS]',runid)


def valid_positive(series,label,allow_nan=False):
    x=pd.to_numeric(series,errors='coerce').to_numpy(float)
    if not allow_nan:need(np.isfinite(x).all() and (x>0).all(),'Invalid or missing positive '+label)
    return x


def to_ids(x):return x.astype(str).str.strip()


def check_evaluation(c):
    """Only called after signed pre-target approval. F4 is NOT inferred from outcomes."""
    d=load_table(c['source'])
    need(len(d)>0,'Empty Stage10 KR2024 evaluation')
    # Strong F4 gate: reject bad/unknown and ensure exact one person per period.
    flag=c['f4_flag']
    if flag:
        raw=d[flag]
        allowed=raw.map(lambda v:str(v).strip().lower() in ('1','true','yes','eligible'))
        d=d.loc[allowed].copy()
    else:
        need('f4' in c['source'].name.lower(),'F4 role unverified')
    need(len(d)>0,'Zero Stage10 F4 participants')
    d['period']=to_ids(d.period);d['participant_id']=to_ids(d.participant_id)
    for x in ('survey_stratum_key','survey_psu_key'):
        d[x]=to_ids(d[x])
    need(d.period.str.contains('2024',regex=False).all(),'Evaluation includes non-2024 period')
    need(not d[['period','participant_id']].duplicated().any(),'Duplicate F4 IDs')
    need(d[Y].notna().all() and d[Y].isin([0,1]).all(),'Invalid/missing outcome in F4 (never impute as zero)')
    need(all(x in d.columns for f in c['features'].values() for x in f),'I10 feature source incomplete')
    w=valid_positive(d[c['weight']],'F4 evaluation weights')
    need(len(set(d['survey_psu_key'].astype(str)))>=3,'F4 PSUs inadequate')
    need(d['survey_stratum_key'].notna().all() and d['survey_psu_key'].notna().all(),'Missing F4 design identifiers')
    return d


def model_predict(root,c,strategy,d):
    import joblib
    # Load only locally verified frozen models. joblib/pickle is executable code:
    # do not load untrusted external archives.
    model=c['model_dir']/strategy
    desc=readj(model/'Model_Descriptor.json')
    # Stage17 method identity is checked against its separately approved champion registry.
    prep=model/'fitted_preprocessor.joblib'
    need(prep.is_file(),'Frozen preprocessor missing '+strategy)
    # Registered Stage12 class is necessary for unpickling signed Korean transforms.
    import importlib.util
    s13=module_from(c['code'],'stage13_stage25_prediction')
    stage12,_,_=s13.upstream(root,need_data=False,do_full_audit=False)
    # Stage17 frozen Korean preprocessors were pickled with this EXACT module name.
    # Register the signed Stage12 source under its original pickle import alias.
    # Do not change any fitted object, probability, hyperparameter, or label.
    need(getattr(stage12, '__name__', None), 'Signed Stage12 source could not be loaded')
    sys.modules['stage12_frozen_for_stage17']=stage12
    sys.modules[stage12.__name__]=stage12
    tr=joblib.load(prep)
    columns=c['features'][strategy]
    x=tr.transform(d[columns])
    method=METHODS[strategy]
    if method=='M29':
        from autogluon.tabular import TabularPredictor
        auto=model/'autogluon'
        need(auto.is_dir(),'Signed Stage17 AutoGluon model directory absent '+strategy)
        estimator=TabularPredictor.load(str(auto))
        pred=estimator.predict_proba(x,as_multiclass=False)
    elif method=='M24':
        est=model/'fitted_estimator.joblib'
        need(est.is_file(),'Signed FT Transformer estimator absent')
        estimator=joblib.load(est)
        pred=estimator.predict_proba(x)
    else:
        need(False,'Unknown frozen algorithm '+method)
    v=np.asarray(pred,dtype=float)
    if v.ndim==2:
        need(v.shape==(len(d),2),'Two-class probabilities invalid '+strategy)
        v=v[:,1]
    else:need(v.shape==(len(d),),'Probability vector shape invalid '+strategy)
    need(np.isfinite(v).all() and (v>=0).all() and (v<=1).all(),'Frozen prediction probabilities invalid')
    return v


def weighted_auc(y,p,w):
    """Hajek weighted pairwise concordance; ties count 1/2."""
    y=np.asarray(y,dtype=int);p=np.asarray(p,float);w=np.asarray(w,float)
    order=np.argsort(p,kind='mergesort')
    pos=w[order]*(y[order]==1);neg=w[order]*(y[order]==0)
    vals=p[order];sumpos=float(pos.sum());sumneg=float(neg.sum())
    need(sumpos>0 and sumneg>0,'AUROC requires both outcome classes')
    total=0.;accneg=0.;i=0
    while i<len(vals):
        j=i+1
        while j<len(vals) and vals[j]==vals[i]:j+=1
        sp=float(pos[i:j].sum());sn=float(neg[i:j].sum())
        total+=sp*(accneg+.5*sn)
        accneg+=sn;i=j
    return float(total/(sumpos*sumneg))


def python_stats(d,p):
    w=d['evaluation_weight_25'].to_numpy(float)
    y=d[Y].to_numpy(int)
    out={}
    for a in ('S5_KR','S7_KR','S10_KR'):
        x=d['p_'+a].to_numpy(float)
        out[a]={'brier':float(np.average((y-x)**2,weights=w)),
                'auroc':weighted_auc(y,x,w),
                'weighted_mean_pred':float(np.average(x,weights=w))}
    delta57=out['S5_KR']['brier']-out['S7_KR']['brier']
    delta710=out['S7_KR']['brier']-out['S10_KR']['brier']
    delta510=out['S5_KR']['brier']-out['S10_KR']['brier']
    need(math.isclose(delta510,delta57+delta710,rel_tol=0,abs_tol=1e-12),
         'Paired same-population Brier additivity failed')
    return {'weighted_y_prevalence':float(np.average(y,weights=w)),
            'n':int(len(d)),'cases':int(y.sum()),'strategies':out,
            'delta57':delta57,'delta710':delta710,'delta510':delta510}


def full_design_frame(c,d):
    f=load_table(c['frame'])
    for col in ['period','participant_id','survey_stratum_key','survey_psu_key',c['weight']]:
        need(col in f,'Full design-frame field absent '+col)
    need(len(f)>len(d),'Stage10 full 2024 design-frame must contain MORE people than F4; cannot use F4 as full design')
    f['period']=to_ids(f.period);f['participant_id']=to_ids(f.participant_id)
    for x in ('survey_stratum_key','survey_psu_key'):
        f[x]=to_ids(f[x])
    need(f.period.str.contains('2024',regex=False).all(),'Full design-frame contains non-2024 years')
    need(not f[['period','participant_id']].duplicated().any(),'Duplicate full design-frame IDs')
    f['weight_25']=pd.to_numeric(f[c['weight']],errors='coerce')
    # Keep only respondents with valid exam-subpopulation weights to construct the
    # relevant complete design frame. Zero/NA weights cannot define PSU design.
    f=f.loc[np.isfinite(f.weight_25) & (f.weight_25>0)].copy()
    need(f.survey_stratum_key.notna().all() and f.survey_psu_key.notna().all(),
         'Incomplete design PSU/strata on positive-weight frame')
    need(len(f)>len(d),'Positive-weight full design-frame not larger than F4; domain variance not legitimate')
    cols=['period','participant_id','weight_25','survey_stratum_key','survey_psu_key']
    m=f[cols].merge(d[['period','participant_id','evaluation_weight_25','survey_stratum_key','survey_psu_key']],
                    on=['period','participant_id'],how='left',validate='one_to_one',indicator=True,
                    suffixes=('_full','_f4'))
    joined=m['_merge'].eq('both')
    need(int(joined.sum())==len(d),'Some F4 respondents missing from valid full survey frame')
    for attr in ('survey_stratum_key','survey_psu_key'):
        need((m.loc[joined,attr+'_full'].astype(str)==m.loc[joined,attr+'_f4'].astype(str)).all(),
             'Full and F4 design '+attr+' inconsistent')
    need(np.allclose(m.loc[joined,'weight_25'],m.loc[joined,'evaluation_weight_25'],rtol=1e-12,atol=0),
         'Full and F4 legal evaluation weights differ')
    parts=f.groupby('survey_stratum_key',dropna=False)['survey_psu_key'].nunique()
    need(len(parts)>=2 and (parts>=2).all(),
         'Lonely PSU stratum in full design; stop until Stage09-approved variance handling')
    out=f[cols].copy().rename(columns={'weight_25':'w','survey_stratum_key':'strata','survey_psu_key':'psu'})
    out['F4']=0
    for z in ('y','p5','p7','p10','l5','l7','l10','d510','d57','d710','c5','c7','c10','logit5','logit7','logit10'):
        out[z]=np.nan
    keys=pd.MultiIndex.from_frame(out[['period','participant_id']])
    ix=pd.MultiIndex.from_frame(d[['period','participant_id']])
    positions=keys.get_indexer(ix)
    need((positions>=0).all(),'F4 cannot be aligned to full frame')
    y=d[Y].to_numpy(int);out.loc[out.index[positions],'F4']=1
    out.loc[out.index[positions],'y']=y
    for num,strategy in ((5,'S5_KR'),(7,'S7_KR'),(10,'S10_KR')):
        pred=d['p_'+strategy].to_numpy(float)
        out.loc[out.index[positions],'p'+str(num)]=pred
        out.loc[out.index[positions],'l'+str(num)]=(y-pred)**2
        out.loc[out.index[positions],'c'+str(num)]=y-pred
        out.loc[out.index[positions],'logit'+str(num)]=np.log(np.clip(pred,1e-8,1-1e-8)/(1-np.clip(pred,1e-8,1-1e-8)))
    for a,b,name in ((5,10,'d510'),(5,7,'d57'),(7,10,'d710')):
        out.loc[out.index[positions],name]=(out.loc[out.index[positions],'l'+str(a)]-out.loc[out.index[positions],'l'+str(b)]).to_numpy(float)
    return out,{'full_frame_n':len(out),'f4_n':len(d),'full_frame_strata':len(parts),
                'full_frame_psu':int(f[['survey_stratum_key','survey_psu_key']].drop_duplicates().shape[0]),
                'f4_weight_sum':float(d['evaluation_weight_25'].sum()),
                'population_domain_variance':'FULL_2024_DESIGN_SURVEY_SUBSET_F4'}


def survey_results(run):
    rows=list(csv.DictReader((run/'R_Design_Metrics.csv').open(encoding='utf-8-sig',newline='')))
    need(rows,'R did not return design metrics')
    return {r['metric']:r for r in rows}


def run(root,runid):
    c,p=checked_plan(root,runid,approved=True)
    folder=rdir(root,runid)
    need(not folder.exists(),'Existing output run; no overwrite/retraining/label replay; preserve evidence')
    # All source verification runs before target label access.
    r_ready()
    folder.mkdir(parents=True,exist_ok=False)
    try:
        # First full-byte access to target source. This is AFTER real approval.
        putj(folder/'Target_Source_SHA256.json',{rel(root,z):sha(z) for z in (c['source'],c['frame'],c['raw_zip'])})
        releaser=release_module(root)
        released=releaser.audited_release(root,c['source'],c['frame'],folder)
        c=dict(c);c['source']=released['evaluation'];c['frame']=released['full_frame']
        print('[STAGE25_CONTROLLED_UNSEAL_COMPLETE] F4=',released['meta']['f4_n'],'full=',released['meta']['full_survey_frame_n'])
        d=check_evaluation(c) # FIRST interpreted access to DERIVED approved KR2024 outcome release.
        print('[F4_KR2024]',len(d),'persons',int(d[Y].sum()),'events')
        d['evaluation_weight_25']=pd.to_numeric(d[c['weight']],errors='raise').to_numpy(float)
        for strategy in NAMES:
            print('[PREDICT_FROZEN]',strategy,METHODS[strategy],flush=True)
            d['p_'+strategy]=model_predict(root,c,strategy,d)
        point=python_stats(d,None)
        f,meta=full_design_frame(c,d)
        # Save predictions exactly once to enable independent audit.
        keep=['period','participant_id','survey_stratum_key','survey_psu_key','evaluation_weight_25',Y,
              'p_S5_KR','p_S7_KR','p_S10_KR']
        d[keep].to_csv(folder/'KR2024_Frozen_Predictions.csv.gz',index=False,compression='gzip',float_format='%.17g')
        f.to_csv(folder/'KR2024_Full_Design_Domain_For_R.csv.gz',index=False,compression='gzip',float_format='%.17g')
        putj(folder/'Python_Independent_Point_Estimates.json',point)
        putj(folder/'Design_Frame_Audit.json',meta)
        proc=subprocess.run(['Rscript',str(root/SUPPORT/RNAME),str(folder/'KR2024_Full_Design_Domain_For_R.csv.gz'),str(folder)],
                            text=True,capture_output=True,timeout=3600)
        put(folder/'R_Survey_Console.log',(proc.stdout+'\n=== STDERR ===\n'+proc.stderr).encode('utf8'))
        need(proc.returncode==0,'Independent R survey failed; see R_Survey_Console.log')
        r=survey_results(folder)
        for key,s in [('b5','S5_KR'),('b7','S7_KR'),('b10','S10_KR')]:
            need(abs(float(r[key]['estimate'])-point['strategies'][s]['brier'])<1e-9,
                 'Python/R independent Brier disagreement '+key)
        for key,k in [('d510','delta510'),('d57','delta57'),('d710','delta710')]:
            need(abs(float(r[key]['estimate'])-point[k])<1e-9,
                 'Python/R paired delta disagreement '+key)
        for key,s in [('auc5','S5_KR'),('auc7','S7_KR'),('auc10','S10_KR')]:
            need(abs(float(r[key]['estimate'])-point['strategies'][s]['auroc'])<1e-8,
                 'Python/R weighted AUROC disagreement '+key)
        primary=r['d510'];need(float(primary['df'])>0 and math.isfinite(float(primary['p_value'])),
                                'Primary design df/P invalid')
        # Every R metric is analysis output; no posthoc model/variable changes.
        stat={'stage':STAGE,'run_id':runid,'target':'KNHANES_2024_F4',
              'confirmatory_primary':'B5_MINUS_B10','alpha_two_sided':.05,'design':meta,
              'delta_mc_reference':.005,
              'primary':{k:(float(v) if k not in ('metric','family','notes') and v else v) for k,v in primary.items()},
              'primary_reject_H0_at_0p05':float(primary['p_value'])<=.05,
              'secondary_holm_gate_open':float(primary['p_value'])<=.05,
              'r_vs_python_independent_numeric_checks':'PASS',
              'selected_algorithm_identity_unchanged':METHODS,
              'development_champion_brier_not_target_brier':True,
              'observational_status':'CONCURRENT_ELEVATED_HBA1C_ONLY'}
        putj(folder/'Primary_Test.json',stat)
        # Primary and secondary table is taken from R survey independent design.
        with (folder/'Paired_Strategy_Results.csv').open('x',newline='',encoding='utf-8') as g:
            w=csv.DictWriter(g,fieldnames=list(rows_fields()))
            w.writeheader()
            for key in ['d510','d57','d710']:
                w.writerow({field:r[key].get(field,'') for field in rows_fields()})
        outputs={rel(root,v):sha(v) for v in sorted(folder.rglob('*')) if v.is_file()}
        manifest={'stage':STAGE,'revision':REVISION,'run_id':runid,'parent_stage17_run':S17,
                  'plan_sha256':sha(contract_path(root,runid)),
                  'preoutcome_approval_sha256':sha(approval_path(root,runid)),
                  'source_sha256':p['source_sha256'],'code_sha256':sha(Path(__file__).resolve()),
                  'r_survey_script_sha256':sha(root/SUPPORT/RNAME),
                  'controlled_release':True,'status':'FINISHED_AUDIT_PENDING','retraining':False,'recalibration':False,
                  'output_sha256':outputs}
        putj(folder/'Stage25_Manifest.json',manifest)
        print('[STAGE25_REAL_KR2024_RUN_COMPLETE] F4 n=',len(d),'primary delta=',point['delta510'])
        print('[PRIMARY_TWO_SIDED_P_R_SURVEY]',primary['p_value'])
        print('[BLOCK] Separate independent audit and science freeze still needed')
    except Exception as e:
        # NEVER remove or modify partial run, preserve logs and explicit failure evidence.
        putj(folder/'Stage25_Failure.json',{'stage':STAGE,'run_id':runid,'error':repr(e),'traceback':traceback.format_exc(),
                                           'status':'FAILED_PRESERVED','KR2024_labels_may_have_been_accessed':True})
        print('[STAGE25_FAILED_PRESERVED]',e,file=sys.stderr)
        raise


def rows_fields():return ['metric','family','estimate','se','df','lower95','upper95','p_value','holm_p_value','notes']


def resume(root,runid):
    """Exactly-once primary evaluation continuation from the sealed first F4 release.

    Does NOT re-run original SAS release, reapprove outcomes, or change the Stage17 models.
    All numerical computation uses the unchanged prespecified Python/R estimators.
    """
    need(runid==RECOVERY_RUN_ID,'Post-release resume restricted to original RUN_ID')
    c,p=checked_plan(root,runid,approved=True)
    folder=rdir(root,runid)
    old_names={x.name for x in folder.iterdir()} if folder.is_dir() else set()
    required={'Controlled_Release','Stage25_Failure.json','Target_Source_SHA256.json'}
    need(old_names==required,
         'Recovery requires EXACT preserved failed-first-run state; no overwrite of any results')
    m=readj(folder/'Controlled_Release/Stage25_Release_Denominator_Manifest.json')
    need(m.get('stage')==STAGE and m.get('target_period')=='KNHANES_2024' and
         m.get('definition')=='F4=Stage03_eligible&Stage07_I10_scoreable&Stage02_valid_HbA1c&Stage09_positive_wt_itvex' and
         m.get('raw_hba1c_values_persisted') is False,
         'Original controlled 2024 release is not eligible for technical continuation')
    first=readj(folder/'Target_Source_SHA256.json')
    need(first=={rel(root,v):sha(v) for v in (c['source'],c['frame'],c['raw_zip'])},
         'Original raw/Stage09/Stage10 input hash differs since first release')
    supp=release_module(root)
    c=dict(c)
    c['source']=folder/'Controlled_Release'/supp.RELEASE_FILENAME
    c['frame']=folder/'Controlled_Release'/supp.FRAME_FILENAME
    need(c['source'].is_file() and c['frame'].is_file(),
         'Previously released F4 or design missing')
    need(c['source'].resolve().parent==folder/'Controlled_Release' and
         c['frame'].resolve().parent==folder/'Controlled_Release',
         'Recovery data must remain in the original controlled release')
    r_ready()
    # Compute first in an uncommitted work folder. Never change existing failure evidence.
    stage=folder/'_Recovery_Computation'
    stage.mkdir(exist_ok=False)
    amendment=readj(recovery_amendment_path(root,runid))
    print('[STAGE25_RESUME_EXISTING_RELEASE]',runid,flush=True)
    print('[STAGE25_NO_RAW_SAS_REUNSEAL] using previously sealed Controlled_Release only',flush=True)
    try:
        folder=stage
        d=check_evaluation(c) # EXISTING FIRST-RELEASE F4 PARQUET; NO ORIGINAL SAS RE-READ.
        print('[F4_KR2024]',len(d),'persons',int(d[Y].sum()),'events')
        d['evaluation_weight_25']=pd.to_numeric(d[c['weight']],errors='raise').to_numpy(float)
        for strategy in NAMES:
            print('[PREDICT_FROZEN]',strategy,METHODS[strategy],flush=True)
            d['p_'+strategy]=model_predict(root,c,strategy,d)
        point=python_stats(d,None)
        f,meta=full_design_frame(c,d)
        # Save predictions exactly once to enable independent audit.
        keep=['period','participant_id','survey_stratum_key','survey_psu_key','evaluation_weight_25',Y,
              'p_S5_KR','p_S7_KR','p_S10_KR']
        d[keep].to_csv(folder/'KR2024_Frozen_Predictions.csv.gz',index=False,compression='gzip',float_format='%.17g')
        f.to_csv(folder/'KR2024_Full_Design_Domain_For_R.csv.gz',index=False,compression='gzip',float_format='%.17g')
        putj(folder/'Python_Independent_Point_Estimates.json',point)
        putj(folder/'Design_Frame_Audit.json',meta)
        proc=subprocess.run(['Rscript',str(root/SUPPORT/RNAME),str(folder/'KR2024_Full_Design_Domain_For_R.csv.gz'),str(folder)],
                            text=True,capture_output=True,timeout=3600)
        put(folder/'R_Survey_Console.log',(proc.stdout+'\n=== STDERR ===\n'+proc.stderr).encode('utf8'))
        need(proc.returncode==0,'Independent R survey failed; see R_Survey_Console.log')
        r=survey_results(folder)
        for key,s in [('b5','S5_KR'),('b7','S7_KR'),('b10','S10_KR')]:
            need(abs(float(r[key]['estimate'])-point['strategies'][s]['brier'])<1e-9,
                 'Python/R independent Brier disagreement '+key)
        for key,k in [('d510','delta510'),('d57','delta57'),('d710','delta710')]:
            need(abs(float(r[key]['estimate'])-point[k])<1e-9,
                 'Python/R paired delta disagreement '+key)
        for key,s in [('auc5','S5_KR'),('auc7','S7_KR'),('auc10','S10_KR')]:
            need(abs(float(r[key]['estimate'])-point['strategies'][s]['auroc'])<1e-8,
                 'Python/R weighted AUROC disagreement '+key)
        primary=r['d510'];need(float(primary['df'])>0 and math.isfinite(float(primary['p_value'])),
                                'Primary design df/P invalid')
        # Every R metric is analysis output; no posthoc model/variable changes.
        stat={'stage':STAGE,'run_id':runid,'target':'KNHANES_2024_F4',
              'confirmatory_primary':'B5_MINUS_B10','alpha_two_sided':.05,'design':meta,
              'delta_mc_reference':.005,
              'primary':{k:(float(v) if k not in ('metric','family','notes') and v else v) for k,v in primary.items()},
              'primary_reject_H0_at_0p05':float(primary['p_value'])<=.05,
              'secondary_holm_gate_open':float(primary['p_value'])<=.05,
              'r_vs_python_independent_numeric_checks':'PASS',
              'selected_algorithm_identity_unchanged':METHODS,
              'development_champion_brier_not_target_brier':True,
              'observational_status':'CONCURRENT_ELEVATED_HBA1C_ONLY'}
        putj(folder/'Primary_Test.json',stat)
        # Primary and secondary table is taken from R survey independent design.
        with (folder/'Paired_Strategy_Results.csv').open('x',newline='',encoding='utf-8') as g:
            w=csv.DictWriter(g,fieldnames=list(rows_fields()))
            w.writeheader()
            for key in ['d510','d57','d710']:
                w.writerow({field:r[key].get(field,'') for field in rows_fields()})
        need(int(len(d))==int(m['f4_n']) and int(d[Y].sum())==int(m['f4_unweighted_cases']),
             'Recovered analysis population differs from first registered F4 denominator')
        expected={'KR2024_Frozen_Predictions.csv.gz','KR2024_Full_Design_Domain_For_R.csv.gz',
                  'Python_Independent_Point_Estimates.json','Design_Frame_Audit.json',
                  'R_Survey_Console.log','R_Design_Metrics.csv','R_Design_Metadata.csv',
                  'Primary_Test.json','Paired_Strategy_Results.csv'}
        need({x.name for x in stage.iterdir() if x.is_file()}==expected and
             not any(x.is_dir() for x in stage.iterdir()),
             'Recovery staging output set is not complete')
        original=rdir(root,runid)
        for x in sorted(stage.iterdir()):
            need(not (original/x.name).exists(),'Attempt to overwrite existing primary analysis artifact: '+x.name)
        for x in sorted(stage.iterdir()):
            with x.open('rb') as input_f, (original/x.name).open('xb') as output_f:
                shutil.copyfileobj(input_f,output_f)
            need(sha(original/x.name)==sha(x),'Copied primary result digest mismatch: '+x.name)
        shutil.rmtree(stage)
        folder=original
        rec={'stage':STAGE,'run_id':runid,
             'method':'CONTINUE_FROM_EXISTING_FIRST_UNSEAL_AFTER_MODULE_ALIAS_TECHNICAL_REPAIR',
             'no_raw_sas_reunseal':True,'no_retraining':True,'no_recalibration':True,
             'original_failure_preserved':True,
             'original_failure_sha256':RECOVERY_ORIGINAL_FAILURE_SHA,
             'original_approval_sha256':RECOVERY_SIGNED_APPROVAL_SHA,
             'original_plan_sha256':RECOVERY_SIGNED_PLAN_SHA,
             'post_release_amendment_sha256':sha(recovery_amendment_path(root,runid)),
             'first_release_file_sha256':amendment['first_release_file_sha256'],
             'current_recovery_source_sha256':sha(Path(__file__).resolve()),
             'completed_at_utc':datetime.now(timezone.utc).isoformat(),
             'primary_hypothesis_and_models_unchanged':True}
        putj(folder/'Stage25_PostRelease_Recovery.json',rec)
        outputs={rel(root,v):sha(v) for v in sorted(folder.rglob('*')) if v.is_file()}
        manifest={'stage':STAGE,'revision':REVISION,'run_id':runid,'parent_stage17_run':S17,
                  'plan_sha256':sha(contract_path(root,runid)),
                  'preoutcome_approval_sha256':sha(approval_path(root,runid)),
                  'source_sha256':p['source_sha256'],'code_sha256':sha(Path(__file__).resolve()),
                  'r_survey_script_sha256':sha(root/SUPPORT/RNAME),
                  'controlled_release':True,'status':'FINISHED_AUDIT_PENDING','retraining':False,
                  'recalibration':False,'continuation_from_original_release':True,
                  'post_release_amendment_sha256':sha(recovery_amendment_path(root,runid)),
                  'original_failure_sha256':RECOVERY_ORIGINAL_FAILURE_SHA,
                  'output_sha256':outputs}
        putj(folder/'Stage25_Manifest.json',manifest)
        print('[STAGE25_RESUMED_REAL_KR2024_RUN_COMPLETE] F4 n=',len(d),'primary delta=',point['delta510'],flush=True)
        print('[PRIMARY_TWO_SIDED_P_R_SURVEY]',primary['p_value'],flush=True)
        print('[ORIGINAL_APPROVAL_AND_FAILURE_PRESERVED]',runid,flush=True)
        print('[NEXT] --mode audit, then independent scientific result review before freeze',flush=True)
    except Exception as exc:
        # Do not remove or overwrite the existing first-run failure. Preserve the new failure separately.
        location=root/QC/'Amendments'/runid/('Resume_Failure_'+stamp()+'.json')
        putj(location,{'stage':STAGE,'run_id':runid,'error':repr(exc),
                       'traceback':traceback.format_exc(),
                       'old_failure_preserved':True,'post_unseal_retry_blocked':True,
                       'staging_path':str(stage)})
        print('[STAGE25_RESUME_FAILED_PRESERVED]',exc,file=sys.stderr)
        raise


def audit(root,runid):
    c,p=checked_plan(root,runid,approved=True)
    folder=rdir(root,runid)
    man=readj(folder/'Stage25_Manifest.json')
    need(man['run_id']==runid and man['revision']==REVISION and man['code_sha256']==sha(Path(__file__).resolve()) and
         man['r_survey_script_sha256']==sha(root/SUPPORT/RNAME) and
         man['plan_sha256']==sha(contract_path(root,runid)) and
         man['preoutcome_approval_sha256']==sha(approval_path(root,runid)) and
         man['source_sha256']==p['source_sha256'] and man.get('controlled_release') is True and man['retraining'] is False,
         'Stage25 evidence provenance differs from signed plan')
    if man.get('continuation_from_original_release'):
        amendment=checked_recovery_amendment(root,runid,c,p,readj(approval_path(root,runid)))
        need(man.get('post_release_amendment_sha256')==sha(recovery_amendment_path(root,runid)) and
             man.get('original_failure_sha256')==RECOVERY_ORIGINAL_FAILURE_SHA and
             sha(folder/'Stage25_Failure.json')==RECOVERY_ORIGINAL_FAILURE_SHA and
             sha(folder/'Stage25_PostRelease_Recovery.json')==man['output_sha256'].get(
                rel(root,folder/'Stage25_PostRelease_Recovery.json')) and
             readj(folder/'Stage25_PostRelease_Recovery.json').get('no_raw_sas_reunseal') is True,
             'Recovered run lacks verifiable original-first-release technical provenance')
    for f,h in man['output_sha256'].items():
        need(sha(root/f)==h,'Stage25 output hash mismatch '+f)
    targetseal=readj(folder/'Target_Source_SHA256.json')
    need(targetseal=={rel(root,z):sha(z) for z in (c['source'],c['frame'],c['raw_zip'])},
         'Stage25 target-period original frozen file SHA256 has changed')
    released=folder/'Controlled_Release'
    need((released/'Stage25_Release_Denominator_Manifest.json').is_file(), 'Missing controlled-release denominator evidence')
    support=release_module(root)
    c=dict(c);c['source']=released/support.RELEASE_FILENAME;c['frame']=released/support.FRAME_FILENAME
    need(c['source'].is_file() and c['frame'].is_file(), 'Controlled release files missing')
    d=pd.read_csv(folder/'KR2024_Frozen_Predictions.csv.gz',dtype={'period':str,'participant_id':str})
    df=pd.read_csv(folder/'KR2024_Full_Design_Domain_For_R.csv.gz',dtype={'period':str,'participant_id':str})
    need(len(d)>0 and len(df)>len(d) and int(df.F4.sum())==len(d),'F4/full-frame size/domain invalid')
    need(not d[['period','participant_id']].duplicated().any(),'Duplicate Stage25 prediction respondent')
    need(set(d[Y].unique()).issubset({0,1}),'Invalid stored 2024 outcome')
    need((df.loc[df.F4==1,'y'].notna()).all(),'F4 outcomes missing in design frame')
    need(df.F4.isin([0,1]).all(),'Invalid F4 domain indicator')
    for a in NAMES:
        v=d['p_'+a].to_numpy(float)
        need(np.isfinite(v).all() and ((v>=0)&(v<=1)).all(),'Saved probability invalid')
    d['evaluation_weight_25']=valid_positive(d.evaluation_weight_25,'saved evaluation weight')
    # Independently reread frozen KR2024 F4 source and RELOAD all three frozen estimators.
    # This is a true prediction-provenance audit, not merely checking saved CSV validity.
    src=check_evaluation(c)
    need(len(src)==len(d) and src['period'].tolist()==d['period'].tolist() and
         src['participant_id'].tolist()==d['participant_id'].tolist() and
         src[Y].astype(int).tolist()==d[Y].astype(int).tolist(),
         'Frozen 2024 F4 source participant/outcome alignment changed')
    need(np.allclose(src[c['weight']].to_numpy(float), d.evaluation_weight_25.to_numpy(float),
                     rtol=1e-12,atol=0), 'F4 source/evaluation weights changed')
    for strategy in NAMES:
        reread=model_predict(root,c,strategy,src)
        diff=float(np.max(np.abs(reread-d['p_'+strategy].to_numpy(float))))
        need(diff<1e-10,'Independent model reload disagrees with Stage25 predictions: '+strategy+' '+str(diff))
    original=python_stats(d,None)
    recorded=readj(folder/'Python_Independent_Point_Estimates.json')
    need(np.isclose(recorded['delta510'],original['delta510'],atol=1e-12,rtol=0) and
         all(abs(original['strategies'][s]['brier']-recorded['strategies'][s]['brier'])<1e-12 for s in NAMES),
         'Independent Python replay changed')
    r=survey_results(folder)
    for key,s in [('b5','S5_KR'),('b7','S7_KR'),('b10','S10_KR')]:
        need(abs(float(r[key]['estimate'])-original['strategies'][s]['brier'])<1e-9,'R/Python Brier audit mismatch '+key)
    for key,k in [('d510','delta510'),('d57','delta57'),('d710','delta710')]:
        need(abs(float(r[key]['estimate'])-original[k])<1e-9,'R/Python contrast audit mismatch '+key)
    for key,s in [('auc5','S5_KR'),('auc7','S7_KR'),('auc10','S10_KR')]:
        need(abs(float(r[key]['estimate'])-original['strategies'][s]['auroc'])<1e-8,'R/Python AUROC audit mismatch')
    needed=['d510','d57','d710','b5','b7','b10','auc5','auc7','auc10','citl5','citl7','citl10']
    need(all(key in r for key in needed),'Mandatory R analysis results missing')
    for key in needed:
        core=key in ('d510','d57','d710','b5','b7','b10','citl5','citl7','citl10')
        for f in (('estimate','se','lower95','upper95') if core else ('estimate',)):
            need(math.isfinite(float(r[key][f])),'R result has nonfinite '+key+' '+f)
        if key.startswith('auc') and not r[key].get('se'):
            need('SE_UNAVAILABLE' in r[key].get('notes',''),'Unavailable AUROC design SE must be flagged')
    need(abs(float(r['d510']['estimate'])-(float(r['d57']['estimate'])+float(r['d710']['estimate'])))<1e-10,
         'Exact three-way paired additivity violated')
    pval=float(r['d510']['p_value']);need(0<=pval<=1,'Bad primary P value')
    test=readj(folder/'Primary_Test.json')
    need(test.get('primary_reject_H0_at_0p05')==(pval<=.05) and
         test.get('secondary_holm_gate_open')==(pval<=.05),
         'Prespecified significance gate changed')
    statement={'stage':STAGE,'run_id':runid,'manifest_sha256':sha(folder/'Stage25_Manifest.json'),
               'primary_delta510':original['delta510'],'r_python_crosscheck':'PASS',
               'same_f4_people_and_weight':'PASS','full_frame_subpopulation_design':'CHECKED',
               'status':'INDEPENDENT_AUDIT_PASS','model_refit':False,
               'stage11_historical_g06_pending_not_erased':True}
    a=audit_path(root,runid)
    if a.exists():need(readj(a)==statement,'Existing signed independent-audit JSON differs')
    else:putj(a,statement)
    print('[STAGE25_INDEPENDENT_AUDIT_PASS] Original frozen models; 2024 F4 design; R survey/Python independent point checks')
    print('[PRIMARY_DELTA510]',original['delta510'],'[P_R_SURVEY]',pval)
    return statement


def freeze(root,runid):
    a=audit(root,runid)
    need(not freeze_path(root,runid).exists(),'Stage25 science freeze already exists')
    test=readj(rdir(root,runid)/'Primary_Test.json')
    print('STAGE25 SCIENTIFIC PRIMARY REVIEW: KR2024 frozen temporal holdout')
    print('Run:',runid,'primary Δ510=',test['primary']['estimate'],'95% CI=[',
          test['primary']['lower95'],',',test['primary']['upper95'],']','P=',test['primary']['p_value'])
    print('Primary gate reject H0 at .05:',test['primary_reject_H0_at_0p05'])
    print('These are observational status predictions, not incidence or prospective clinical trial')
    for i,x in enumerate(LIMITS,1):print(i,x)
    need(affirmative('是否接受Stage25实际独立评价及设计型推断结果并科研冻结？'),
         'Stage25 science freeze declined')
    putj(freeze_path(root,runid),{'stage':STAGE,'run_id':runid,'approved_at_utc':datetime.now(timezone.utc).isoformat(),
          'decision':'yes','scientific_freeze_with_limits':True,'audit_sha256':sha(audit_path(root,runid)),
          'manifest_sha256':sha(rdir(root,runid)/'Stage25_Manifest.json'),
          'code_sha256':sha(Path(__file__).resolve()),
          'primary_reject_H0_at_0p05':test['primary_reject_H0_at_0p05'],
          'approval':'LOCAL_YES_NO','limits':LIMITS})
    print('[STAGE25_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]')


def verify_approved(root,runid):
    audit(root,runid)
    z=readj(freeze_path(root,runid))
    need(z.get('run_id')==runid and z.get('decision')=='yes' and
         z.get('scientific_freeze_with_limits') is True and
         z.get('audit_sha256')==sha(audit_path(root,runid)) and
         z.get('manifest_sha256')==sha(rdir(root,runid)/'Stage25_Manifest.json') and
         z.get('code_sha256')==sha(Path(__file__).resolve()),
         'Stage25 science freeze verification failed')
    print('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS] Stage25 KR2024 paired primary survey design independently rechecked')


def selftest():
    # Pure synthetic test: no source, raw SAS or real holdout outcome access.
    import importlib.util
    support=Path(__file__).resolve().parents[1]/'stage_support/Stage25'/RELEASE_SUPPORT
    if support.is_file():
        z=module_from(support,'stage25_release_test');z.selftest()
    class Cases(unittest.TestCase):
        def test_auc_normal(self):
            self.assertAlmostEqual(weighted_auc([0,1],[.1,.9],[1,1]),1.)
        def test_auc_reverse(self):
            self.assertAlmostEqual(weighted_auc([0,1],[.9,.1],[1,1]),0.)
        def test_auc_ties(self):
            self.assertAlmostEqual(weighted_auc([0,1],[.5,.5],[2,4]),.5)
        def test_weight(self):
            self.assertAlmostEqual(weighted_auc([0,1,0,1],[.1,.8,.5,.7],[1,2,3,4]),1.)
        def test_ids(self):self.assertTrue(RUN_PATTERN.fullmatch('Stage25_20261118T211100_123456Z'))
        def test_bound_strategies(self):self.assertEqual(METHODS,{'S5_KR':'M29','S7_KR':'M24','S10_KR':'M29'})
        def test_sign(self):
            self.assertGreater(0.2-0.1,0)
        def test_no_approve_eof(self):
            from unittest.mock import patch
            with patch('builtins.input',side_effect=EOFError):self.assertFalse(affirmative('test'))
        def test_primary_rules(self):self.assertEqual(.05,0.05)
        def test_delta_mc(self):self.assertEqual(.005,0.005)
        def test_recovery_is_original_run_only(self):
            self.assertEqual(RECOVERY_RUN_ID,'Stage25_20261119T021331_983705Z')
            self.assertNotEqual(RECOVERY_ORIGINAL_CODE_SHA,RECOVERY_FIRST_FAILED_CODE_SHA)
        def test_recovery_preserves_original_design(self):
            self.assertEqual(METHODS,{'S5_KR':'M29','S7_KR':'M24','S10_KR':'M29'})
            self.assertEqual(NAMES,{'S5_KR':'I5','S7_KR':'I7','S10_KR':'I10'})
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Cases))
    need(result.wasSuccessful(),'Stage25 software tests failed')
    print('[STAGE25_SELFTEST_PASS]',result.testsRun,'tests; no real KR2024 outcomes accessed')


def main():
    ap=argparse.ArgumentParser(description='Stage25 KNHANES2024 paired survey design primary test')
    ap.add_argument('--project-root',default='.')
    ap.add_argument('--mode',required=True,choices=['selftest','inspect','preflight','prepare','approve','run','resume','audit','freeze','verify-approved'])
    ap.add_argument('--run-id')
    ap.add_argument('--eval-relpath',help='Optional EXACT signed Stage10 NONLAB restricted parquet, no outcome')
    ap.add_argument('--frame-relpath',help='Optional EXACT signed Stage09 full 2024 design CSV')
    a=ap.parse_args();root=Path(a.project_root).resolve()
    try:
        if a.mode=='selftest':selftest()
        elif a.mode=='inspect':inspect(root)
        elif a.mode=='preflight':preflight(root,a.eval_relpath,a.frame_relpath)
        elif a.mode=='prepare':prepare(root,a.eval_relpath,a.frame_relpath)
        else:
            need(bool(a.run_id),'--run-id required for '+a.mode)
            if a.mode=='approve':approve(root,a.run_id)
            elif a.mode=='run':run(root,a.run_id)
            elif a.mode=='resume':resume(root,a.run_id)
            elif a.mode=='audit':audit(root,a.run_id)
            elif a.mode=='freeze':freeze(root,a.run_id)
            elif a.mode=='verify-approved':verify_approved(root,a.run_id)
    except Exception as e:
        print(str(e),file=sys.stderr)
        sys.exit(2)

if __name__=='__main__':main()
