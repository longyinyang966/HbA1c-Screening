#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage24A | Supporting I9 sensitivity: two countries x M24/M29.

I9 = I7 + SBP + DBP, excluding sedentary minutes.  This is NOT a fourth
champion, a re-selection exercise or validation of target-period outcomes.

Workflow: selftest -> preflight -> prepare -> approve (yes/no) -> run/resume
          -> audit -> freeze (yes/no) -> verify-approved.

Controlled correction of probability reload validation and native-process diagnostics.
The Stage08 and Stage17 source files are inspected/hashes pinned on the actual
Mac project. Stage24 US independently re-verifies its approved parent.
Model failures are logged without substitutions.  Historical frozen files are
never edited or relocated.  Model reload probes are full-development
RESUBSTITUTION predictions, not OOF/validation metrics.
"""
from __future__ import annotations
import argparse, csv, hashlib, importlib.util, json, os, re, subprocess, sys, time, traceback, types, unittest, faulthandler
from datetime import datetime, timezone
from pathlib import Path
faulthandler.enable(all_threads=True)
import numpy as np
import pandas as pd

STAGE = 'Stage24A'
NAME = 'Stage 24A_I9_Sensitivity_Model_Refit_and_Freeze.py'
CODE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
KR = Path('05_Modeling_and_Validation/01_Korea_Experiments')
US = Path('05_Modeling_and_Validation/02_US_Experiments')
QC = Path('14_Quality_Control_and_Audit/Stage24A')
S17 = 'Stage17_20261117T114840580832Z'
S23 = 'Stage23_20261118T114530_223474Z'
S24 = 'Stage24_20261118T121245_246704Z'
S08 = 'Stage08_20261116T072454_674530Z'
S10 = 'Stage10_20261116T083038_296643Z'
S12 = 'Stage12_20261116T103638_549956Z'
Y = 'Y_HbA1c_ge_5p7_candidate'
METHODS = ('M24','M29')
COUNTRIES = ('KR','US')
RUN_RE = re.compile(r'^Stage24A_\d{8}T\d{6}_\d{6}Z$')
SOURCE = {
    'stage13': 'Stage 13_Korea_I5_30_Algorithm_Development.py',
    'stage19': 'Stage 19_US_Foldwise_Preprocessing_30_Methods_and_Eligibility.py',
    'stage24': 'Stage 24_US_Champion_Bridge_Refit_and_Transfer_Update_Freeze.py',
}
# These are BEFORE-target-outcome decisions, not claims of original preregistration.
LIMITS = [
  'Stage24A was added 2026-11-17 after Korean development; it is supporting C-layer analysis, not original prospective preregistration.',
  'Exactly four tasks, KR/US each M24 FT-Transformer and M29 AutoGluon, I9=I7+SBP+DBP with NO sedentary feature.',
  'Use only frozen KR2022-2023 (N=8243) and US2011-2014 (N=8202) development cohorts, never KR2024 or US target-period labels.',
  'Carry pre-existing signed country-specific M24/M29 single-entry hyperparameter grids without I9 target performance search.',
  'Reuse signed Stage12 Korean / Stage19 US training-only transformations and Stage13 backend; no silent algorithm replacement.',
  'M24 uses explicit unweighted pytabkit fit with PSU-disjoint internal validation indices; never claim weighted training.',
  'M29 API receives normalized development weights and explicit PSU-disjoint internal tuning; actual internal estimator weight consumption is NOT independently verified.',
  'Backend 20-percent internal PSU validation need not be described as a full 100-percent estimator fit; document fit-group sizes.',
  'Individual failures are preserved with status/log; a failed item is never invented as successful or replaced.',
  'Development reload probes are resubstitution checks only, not OOF or external validation performance.',
  'Stage08 measurement admission/harmonization limitations remain; an I9 contrast is not the causal effect of sedentary behavior.',
  'No I5/I7/I10 champions, Stage13-17/20-24 signed artifacts or 38 official figures may be modified by this stage.',
  'Scientific yes/no is a local audit declaration rather than an authenticated identity signature.',
]

def need(test, reason):
    if not test: raise RuntimeError('[STAGE24A_BLOCK] '+str(reason))

def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for b in iter(lambda:stream.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def stamp(): return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')

def jsonbytes(obj):
    return (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False,default=str)+'\n').encode('utf8')

def write_once(path,data):
    path = Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f: f.write(data)

def dumpj(path,obj): write_once(path,jsonbytes(obj))

def loadj(path):
    p=Path(path);need(p.is_file(),'Missing JSON '+str(p))
    obj=json.loads(p.read_text(encoding='utf-8-sig'))
    need(isinstance(obj,dict),'Expected JSON dict: '+str(p))
    return obj

def rel(root,path):
    p=Path(path).resolve();need(p.is_relative_to(root.resolve()),'Path outside project: '+str(path))
    return p.relative_to(root.resolve()).as_posix()

def import_mod(path,tag):
    need(path.is_file(),'Missing code '+str(path))
    sp=importlib.util.spec_from_file_location(tag,path)
    need(sp is not None and sp.loader is not None,'Cannot load '+str(path))
    module=importlib.util.module_from_spec(sp)
    sys.modules[tag]=module
    sp.loader.exec_module(module)
    return module

def approved(parent):
    # This function is called only from the executable .py, not a heredoc.
    try: return input(parent+' 输入 yes/no：').strip().lower()=='yes'
    except (EOFError,KeyboardInterrupt): return False

def fixed_path(root,runid):
    need(bool(RUN_RE.fullmatch(runid or '')),'Invalid/missing --run-id')
    return root/QC/'Contracts'/runid

def folders(root,runid):
    fixed_path(root,runid)
    return {c:root/(KR if c=='KR' else US)/(runid+'_'+c) for c in COUNTRIES}

def source_paths(root):
    # Signed Stage08 I9 contract source is identified explicitly. No 'latest' search.
    stage08=root/'03_Joint_Data_Harmonization/08_Measurement_Equivalence/Outputs'/S08
    contract=stage08/'I9_Sensitivity_Contract.json'
    matrix=stage08/'Measurement_Equivalence_Matrix.csv'
    admission=root/'03_Joint_Data_Harmonization/08_Measurement_Equivalence/Outputs/I9_Prespecified_Admission.csv'
    kr17=root/KR/S17
    appls=sorted((root/'14_Quality_Control_and_Audit/Stage17/Approvals/Scientific_Freeze'/S17).glob('Stage17_Scientific_Freeze_APPROVED*.json'))
    need(len(appls)==1,'Need exactly one signed Stage17 scientific approval')
    a17=loadj(appls[0]);need(S17 in json.dumps(a17,ensure_ascii=False),'KR Stage17 approval does not identify expected run')
    m17_file=kr17/'Freeze_Manifest.json'
    for k,v in a17.items():
        if ('manifest' in k.lower() and 'sha' in k.lower() and
                isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v)):
            need(v==sha(m17_file),'KR Stage17 signed manifest SHA changed: '+k)
    need((kr17/'Freeze_Manifest.json').is_file(),'KR Stage17 Freeze_Manifest missing')
    need((kr17/'KR_Frozen_S5_S7_S10.json').is_file(),'KR Stage17 champion registry missing')
    have={m:any(m in p.name for p in (kr17/'Models').iterdir()) for m in METHODS}
    need(all(have.values()),'KR Stage17 frozen algorithm provenance M24/M29 missing')
    p24=root/US/S24
    a24=root/'14_Quality_Control_and_Audit/Stage24/Approvals'/S24/'Stage24_Scientific_Freeze_APPROVED.json'
    for p in (contract,matrix,admission,kr17/'Freeze_Manifest.json',kr17/'KR_Frozen_S5_S7_S10.json',a24):
        need(p.is_file(),'Missing I9/signed parent evidence '+str(p))
    i9=loadj(contract)
    claim=json.dumps(i9,ensure_ascii=False).upper()
    need(not any(x in claim for x in ('I9_NOT_ADMITTED','I9_REJECTED','I9_DO_NOT_USE')),
         'Stage08 contract explicitly blocks I9 measurement admission')
    # No assumption about undocumented contract JSON field names. Retain exact hash;
    # human acceptance of Stage08 conditions is part of prospective yes/no protocol.
    need(i9 and ('I9' in json.dumps(i9,ensure_ascii=False).upper() or 'SENSITIVITY' in json.dumps(i9,ensure_ascii=False).upper()),
         'Stage08 I9 contract missing its sensitivity designation')
    with admission.open('r',encoding='utf-8-sig',newline='') as f:
        entries=list(csv.DictReader(f))
    relevant=[r for r in entries if 'I9' in json.dumps(r,ensure_ascii=False).upper()]
    need(entries and relevant,'Stage08 I9 prespecified admission contains no I9 evidence')
    need(not any(any(token in json.dumps(r,ensure_ascii=False).upper()
                         for token in ('NOT_ADMITTED','REJECTED','DO_NOT_USE')) for r in relevant),
         'Stage08 prespecified admission expressly rejects I9')
    result={'Stage08_I9_Contract':contract,'Stage08_Measurement_Matrix':matrix,
            'Stage08_I9_Admission':admission,'Stage17_KR_Freeze_Manifest':kr17/'Freeze_Manifest.json',
            'Stage17_KR_Approval':appls[0],'Stage17_KR_Frozen_Strategies':kr17/'KR_Frozen_S5_S7_S10.json',
            'Stage24_US_Approval':a24,'Stage24_US_Manifest':p24/'Stage24_Manifest.json'}
    result.update({'Code_'+key:root/CODE/f for key,f in SOURCE.items()})
    for p in result.values():need(p.is_file(),'Source absent: '+str(p))
    return result

def context(root,verify=True):
    path=root/CODE/NAME
    need(path.is_file() and path.resolve()==Path(__file__).resolve(),'Unique ACTIVE Stage24A entrypoint invalid')
    need(len(list((root/CODE).glob('Stage 24A*.py')))==1,'Multiple Stage24A ACTIVE scripts detected')
    paths=source_paths(root)
    stage24=import_mod(paths['Code_stage24'],'stage24_signed_stage24a')
    if verify:
        stage24.verify_approved(root,S24,S23)
        print('[PASS] Signed US Stage24 freeze independently verified')
    stage13=import_mod(paths['Code_stage13'],'stage13_signed_stage24a')
    stage12,krdata,_,_,krinputs=stage13.upstream(root,need_data=True,do_full_audit=verify)
    sys.modules[stage12.__name__]=stage12
    parent=stage24.signed_parent(root,S23,verify=False,data=True)
    usdata=parent['data']
    m19=parent['info']['m19'];sys.modules[m19.__name__]=m19
    krfeat=list(stage12.SETS['I10'])
    usfeat=list(m19.I10)
    need(len(krfeat)==10 and len(usfeat)==10,'Both signed I10 sets must have ten variables')
    need(krfeat[-1].lower().find('sedentary')>=0 or krfeat[-1].lower().find('sit')>=0,
         'KR I10 last variable not confirmed as sedentary; manual schema review required')
    need(usfeat[-1]=='I10_sedentary_min_day','US I10 last feature is not sedentary')
    featuremap={'KR':krfeat[:-1],'US':usfeat[:-1]}
    need(len(featuremap['KR'])==len(featuremap['US'])==9,'I9 must have nine variables')
    for c,data,N,events in [('KR',krdata,8243,2058),('US',usdata,8202,2593)]:
        need(len(data)==N and int(data[Y].sum())==events,'Signed '+c+' development cohort changed')
        need(all(x in data.columns for x in featuremap[c]),'I9 features missing in '+c)
        need(set(('period','participant_id','development_weight','group_key',Y)).issubset(data.columns),
             c+' missing frozen IDs/weights/PSU')
        need(not data[['period','participant_id']].duplicated().any(),c+' duplicate respondents')
        w=data.development_weight.to_numpy(float)
        need(np.isfinite(w).all() and (w>0).all(),c+' invalid development weights')
        need(data.group_key.astype(str).nunique()>=5,c+' insufficient internal PSU groups')
    usgrids=parent['info']['grids']
    hyper=loadj(root/KR/S12/'KR_Hyperparameter_Protocol.json')
    krgrids=stage13.param_grids(hyper)
    params={}
    for c,grids in [('KR',krgrids),('US',usgrids)]:
        params[c]={}
        for m in METHODS:
            need(len(grids[m])==1,'I9 '+c+' '+m+' grid is not singleton: cannot choose tuning without new approved rule')
            params[c][m]=grids[m][0]
    hashes={rel(root,p):sha(p) for p in paths.values()}
    hashes[rel(root,root/'04_Analysis_Ready_Data'/S10/'Development/KNHANES_DEVELOPMENT_I10_COMMON.parquet')]=sha(root/'04_Analysis_Ready_Data'/S10/'Development/KNHANES_DEVELOPMENT_I10_COMMON.parquet')
    hashes[rel(root,parent['info']['frozen'])]=sha(parent['info']['frozen'])
    for p in krinputs:
        if p.is_file():hashes[rel(root,p)]=sha(p)
    return {'root':root,'paths':paths,'stage13':stage13,'stage12':stage12,'stage24':stage24,
            'parent':parent,'data':{'KR':krdata,'US':usdata},'features':featuremap,
            'params':params,'hashes':dict(sorted(hashes.items())),'m19':m19}

def preflight(root):
    c=context(root,verify=True)
    for country in COUNTRIES:
        print('[I9]',country,'N',len(c['data'][country]),'features:',c['features'][country])
        for method in METHODS:print('[GRID]',country,method,c['params'][country][method])
    print('[STAGE24A_PREFLIGHT_PASS] Signed development inputs, Stage08 evidence and M24/M29 singleton grids checked')
    print('[LIMIT] Stage08 I9 evidence is source-hashed, but not proof of full construct equivalence')
    print('[LIMIT] Korea Stage17 approval/manifest is checked; direct replay of Stage17 verifier is not performed by this substage')
    print('[NO_FIT] Preflight did not train I9 models')

def plan_path(root,runid):return fixed_path(root,runid)/'Stage24A_Prospective_Plan.json'

def approval_path(root,runid):
    return root/QC/'Approvals'/runid/'Stage24A_Prospective_Approval.json'

def audit_path(root,runid):
    return root/QC/'Independent_Audits'/runid/'Stage24A_Independent_Audit.json'

def prepare(root):
    c=context(root,verify=True)
    runid='Stage24A_'+stamp();home=fixed_path(root,runid)
    need(not home.exists(),'Stage24A run ID collision')
    p={'stage':STAGE,'run_id':runid,'created_utc':datetime.now(timezone.utc).isoformat(),
       'scope':'C_LAYER_SUPPORTING_I9_SENSITIVITY','parent_KR_Stage17':S17,'parent_US_Stage24':S24,
       'development_n':{'KR':8243,'US':8202},'method_ids':list(METHODS),'countries':list(COUNTRIES),
       'features':c['features'],'fixed_params':c['params'], 'source_sha256':c['hashes'],
       'source_code_sha256':sha(Path(__file__).resolve()),'limitations':LIMITS,
       'no_external_target_outcomes':True,'status':'PREPARED_NOT_APPROVED'}
    dumpj(plan_path(root,runid),p)
    dumpj(root/QC/'PreExecution'/runid/'Stage24A_PreExecution_Source_Gate.json',{
       'stage':STAGE,'run_id':runid,'source_sha256':c['hashes'],
       'stage08_i9_contract_hash':sha(c['paths']['Stage08_I9_Contract']),
       'stage08_measurement_limits_preserved':True,
       'scope':'INDEPENDENT_KR_US_I9_SUPPORTING_SENSITIVITY',
       'all_four_models_unfitted_at_preexecution':True,
       'file_presence_not_a_claim_of_measurement_equivalence':True})
    print('[PREPARED_NOT_APPROVED] I9 protocol written; no I9 models fitted')
    print('[RUN_ID]',runid)
    print('[RUN_DIRECTORY]',rel(root,home))
    print('[NEXT] --mode approve --run-id',runid)

def check_plan(root,runid,require_approval=False,verify_context=True):
    p=loadj(plan_path(root,runid))
    need(p.get('stage')==STAGE and p.get('run_id')==runid and p.get('status')=='PREPARED_NOT_APPROVED',
         'I9 prospective plan missing or invalid')
    need(p.get('source_code_sha256')==sha(Path(__file__).resolve()),'Stage24A ACTIVE code changed after preparation')
    c=context(root,verify=verify_context)
    need(p['features']==c['features'] and p['fixed_params']==c['params'] and p['source_sha256']==c['hashes'],
         'I9 source data/code/measurements or fixed parameters changed after plan')
    if require_approval:
        a=loadj(approval_path(root,runid))
        need(a.get('decision')=='yes' and a.get('run_id')==runid and
             a.get('plan_sha256')==sha(plan_path(root,runid)) and
             a.get('source_code_sha256')==sha(Path(__file__).resolve()) and
             a.get('limitations')==LIMITS,'Stage24A prospective approval invalid')
    return c,p

def approve(root,runid):
    c,p=check_plan(root,runid)
    dest=approval_path(root,runid)
    need(not dest.exists(),'Stage24A approval already recorded')
    for country in COUNTRIES:
        for mid in METHODS:print('[CONTRACT]',country,mid,'I9 features',c['features'][country], 'fixed params',c['params'][country][mid])
    for n,line in enumerate(LIMITS,1):print(n,line)
    if not approved('是否接受Stage24A双国I9四模型训练合同及限制？'):
        print('[NO] Stage24A training NOT approved');return
    a={'stage':STAGE,'run_id':runid,'decision':'yes',
       'status':'STAGE24A_PROSPECTIVE_APPROVED_WITH_LIMITS',
       'approved_utc':datetime.now(timezone.utc).isoformat(),
       'plan_sha256':sha(plan_path(root,runid)),
       'source_code_sha256':sha(Path(__file__).resolve()),'limitations':LIMITS,
       'local_yes_no_only':True}
    dumpj(dest,a)
    print('[PROSPECTIVE_APPROVED_WITH_LIMITS] Stage24A four sensitivity refits authorized')

def adapter(c,country):
    stage13=c['stage13']
    feats=c['features'][country]
    if country=='KR':
        m=c['stage12']
        return types.SimpleNamespace(SETS={'I5':feats},BINARY=m.BINARY,EDU=m.EDU,
                  FoldwiseTransform=m.FoldwiseTransform,
                  WeightedShrinkageQDA=m.WeightedShrinkageQDA)
    m19=c['m19']
    def transform(mod,mid,tr):
        need(mid in METHODS,'Unknown I9 algorithm')
        # Real SIGNED Stage19 implementation; only its nine-feature declaration
        # is changed on this local instance. No training statistics from I10.
        pp=m19.FoldwisePreprocessor('I10','linear')
        pp.information_set='I9';pp.features=list(feats)
        return pp.fit(tr[feats])
    stage13.prepare_transform=transform
    return types.SimpleNamespace(SETS={'I5':feats},BINARY=m19.BINARY,EDU=m19.EDUCATION,
                     WeightedShrinkageQDA=c['parent']['info']['kr12'].WeightedShrinkageQDA)

def taskfolder(root,runid,country,method):
    need(country in COUNTRIES and method in METHODS,'Unknown country/method')
    return folders(root,runid)[country]/'Models'/method

def task_status(root,runid,country,method):
    return folders(root,runid)[country]/('Status_'+method+'.json')

def valid_probs(probs,n):
    # Signed Stage13.validate_prob() selects the class-1 column of an N x 2
    # probability matrix. The original Stage24A flattened N x 2 -> 2N,
    # falsely invalidating genuine pytabkit M24 reload predictions.
    arr=np.asarray(probs,dtype=float)
    if arr.ndim==2:
        need(arr.shape==(n,2),'Invalid binary probability matrix shape: '+str(arr.shape))
        arr=arr[:,1]
    elif arr.ndim==1:
        need(arr.shape==(n,),'Invalid probability vector shape: '+str(arr.shape))
    else:
        need(False,'Invalid probability dimensionality: '+str(arr.shape))
    need(np.isfinite(arr).all() and ((0<=arr)&(arr<=1)).all(),
         'Invalid refit probability vector (non-finite or outside [0,1])')
    return arr

def probe_reload(c,folder,country,method,frame):
    import joblib
    sys.modules[c['stage12'].__name__]=c['stage12']
    sys.modules[c['m19'].__name__]=c['m19']
    prep=joblib.load(folder/'Preprocessor.joblib')
    X=prep.transform(frame[c['features'][country]])
    if method=='M24':
        predictor=joblib.load(folder/'Estimator.joblib')
        p=predictor.predict_proba(X)
    else:
        from autogluon.tabular import TabularPredictor
        predictor=TabularPredictor.load(str(folder/'Fit_Workspace'/'autogluon'))
        p=predictor.predict_proba(X,as_multiclass=False)
    return valid_probs(p,len(frame))

def fit_task(root,runid,country,method):
    import joblib
    # run() and audit() execute complete independent upstream verification.
    # A separately spawned model worker validates the immutable plan, approval,
    # signed parent pointers and all source hashes, without repeating the full
    # 90-OOF independent audit in the same process as native AutoML libraries.
    # This resource-isolation change must not be interpreted as weakening the
    # run-level or post-fit science gate.
    c,p=check_plan(root,runid,require_approval=True,verify_context=False)
    folder=taskfolder(root,runid,country,method)
    need(not folder.exists(),'Task folder exists; refusing overwrite')
    folder.mkdir(parents=True,exist_ok=False)
    data=c['data'][country]
    mod=adapter(c,country)
    options={'allow_unweighted':True,'allow_automl_exploratory':True,'allow_pytabkit_wrapper':True}
    state=c['stage13'].model_fit(mod,method,p['fixed_params'][country][method],data,
                                 folder/'Fit_Workspace',options)
    expected='UNWEIGHTED_EXPLICIT' if method=='M24' else 'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED'
    need(state['weight_policy']==expected,'I9 weight mode differs from signed Stage13')
    evidence=state['internal_validation_evidence']
    need(isinstance(evidence,dict) and evidence.get('overlap_psu_count')==0,
         'I9 backend internal PSU leakage/absent evidence')
    pred=c['stage13'].model_predict(state,method,data,mod)
    pred=valid_probs(pred,len(data))
    joblib.dump(state['prep'],folder/'Preprocessor.joblib')
    if method=='M24':joblib.dump(state['model'],folder/'Estimator.joblib')
    new=probe_reload(c,folder,country,method,data)
    diff=float(np.max(np.abs(pred-new)))
    need(diff<=1e-10,'Reloaded model prediction mismatch: '+str(diff))
    pd.DataFrame({'period':data['period'].astype(str),
                  'participant_id':data['participant_id'].astype(str),
                  'p_development_resubstitution_probe':new}).to_csv(folder/'Reload_Probe.csv',index=False,float_format='%.17g')
    desc={'stage':STAGE,'country':country,'method_id':method,
          'algorithm':('FT_Transformer' if method=='M24' else 'AutoGluon'),
          'n_development':len(data),'features':c['features'][country],
          'frozen_params':p['fixed_params'][country][method],
          'weight_policy':expected,'trained_weight_applied':state['trained_weight_applied'],
          'backend_internal_weight_consumption_verified':state['backend_internal_weight_consumption_verified'],
          'internal_split':state['internal_split'], 'internal_validation_evidence':evidence,
          'reload_max_abs_probability_difference':diff,
          'predictions_are_only_development_resubstitution':True,
          'target_outcomes_accessed':False,'stage08_measurement_caveats_persist':True}
    dumpj(folder/'Model_Descriptor.json',desc)
    hashes={rel(root,x):sha(x) for x in folder.rglob('*') if x.is_file()}
    status={'stage':STAGE,'run_id':runid,'country':country,'method_id':method,
            'status':'SUCCEEDED','model_dir':rel(root,folder),'model_artifact_sha256':hashes,
            'reload_max_abs_probability_difference':diff,'no_external_labels_used':True}
    dumpj(task_status(root,runid,country,method),status)
    print('[I9_REFIT_COMPLETE]',country,method,'reload_diff',diff,flush=True)

def worker(root,runid,country,method):
    print('[WORKER_DIAGNOSTICS] faulthandler=ON; worker verified source hashes; full upstream audited by parent process',flush=True)
    try:fit_task(root,runid,country,method)
    except Exception as e:
        print('[WORKER_ERROR]',country,method,str(e),file=sys.stderr,flush=True)
        traceback.print_exc();sys.exit(1)

def run(root,runid,resume=False,timeout=14400):
    _,p=check_plan(root,runid,require_approval=True)
    need(not (fixed_path(root,runid)/'Stage24A_Freeze_Manifest.json').exists(),
         'Stage24A already sealed; cannot rerun')
    for country in COUNTRIES:
        for method in METHODS:
            status=task_status(root,runid,country,method)
            if status.is_file():
                print('[EXISTING_TASK]',country,method,loadj(status).get('status'))
                continue
            folder=taskfolder(root,runid,country,method)
            if folder.exists():
                print('[PARTIAL_TASK_BLOCKED]',country,method,'Incomplete task directory retained; no automatic overwrite')
                need(False,'Manual independent investigation required before any retry')
            cmd=[sys.executable,str(root/CODE/NAME),'--mode','worker','--project-root',str(root),
                 '--run-id',runid,'--country',country,'--method',method]
            log=folders(root,runid)[country]/('Worker_'+method+'.log')
            log.parent.mkdir(parents=True,exist_ok=True)
            print('[I9_START]',country,method,flush=True)
            workdir=folders(root,runid)[country]/'Backend_Runtime_Workspace'
            workdir.mkdir(parents=True,exist_ok=True)
            env=os.environ.copy()
            # Diagnostic, pre-specified resource isolation for native C/Fortran
            # and AutoML libraries on Mac; does not alter estimator identity.
            env.update({'PYTHONFAULTHANDLER':'1','OMP_NUM_THREADS':'1',
                        'OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1',
                        'VECLIB_MAXIMUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1',
                        'TOKENIZERS_PARALLELISM':'false'})
            with log.open('xb') as f:
                try:
                    result=subprocess.run(cmd,cwd=workdir,env=env,
                                          stdout=f,stderr=subprocess.STDOUT,
                                          timeout=timeout,check=False)
                    rc=result.returncode
                except subprocess.TimeoutExpired: rc=124
            if not status.exists():
                reason=('NATIVE_SIGNAL_'+str(-rc)+'_SEE_FAULTHANDLER_LOG' if rc<0
                        else 'WORKER_TIMEOUT' if rc==124
                        else 'WORKER_EXCEPTION_EXIT_'+str(rc))
                dumpj(status,{'stage':STAGE,'run_id':runid,'country':country,'method_id':method,
                         'status':'FAILED','reason':reason,
                         'worker_return_code':rc,'worker_log':rel(root,log),
                         'faulthandler_enabled':True,'native_threads_capped':True,
                         'no_external_labels_used':True})
            print('[I9_STATUS]',country,method,loadj(status)['status'],flush=True)
    # Deterministic seal after 4/4 real success or recorded failure.
    states={c:{m:loadj(task_status(root,runid,c,m))['status'] for m in METHODS} for c in COUNTRIES}
    manifest={'stage':STAGE,'run_id':runid,'parent_KR_Stage17':S17,'parent_US_Stage24':S24,
        'source_code_sha256':sha(Path(__file__).resolve()),
        'plan_sha256':sha(plan_path(root,runid)),
        'prospective_approval_sha256':sha(approval_path(root,runid)),
        'source_sha256':p['source_sha256'],
        'statuses':states,'supporting_I9_only':True,'external_target_outcomes_accessed':False,
        'material_training_weight_limits':True,
        'country_model_directories':{c:rel(root,folders(root,runid)[c]) for c in COUNTRIES},
        'output_sha256':{}}
    outputs=[]
    for c in COUNTRIES:
        outputs.extend(f for f in folders(root,runid)[c].rglob('*') if f.is_file())
    outputs.extend(f for f in fixed_path(root,runid).rglob('*') if f.is_file())
    manifest['output_sha256']={rel(root,x):sha(x) for x in sorted(outputs)}
    dumpj(fixed_path(root,runid)/'Stage24A_Freeze_Manifest.json',manifest)
    success=sum(states[c][m]=='SUCCEEDED' for c in COUNTRIES for m in METHODS)
    print('[STAGE24A_TASKS_RECORDED]',states,flush=True)
    if success==4:
        print('[STAGE24A_RUN_COMPLETE] 4/4 I9 refits succeeded',flush=True)
    else:
        print('[STAGE24A_RUN_INCOMPLETE] only',success,'/4 succeeded; inspect failed Worker logs',flush=True)
    print('[BLOCK] Independent audit required; scientific SUCCESS freeze requires 4/4',flush=True)

def audit(root,runid):
    c,p=check_plan(root,runid,require_approval=True)
    manfile=fixed_path(root,runid)/'Stage24A_Freeze_Manifest.json'
    m=loadj(manfile)
    need(m.get('stage')==STAGE and m.get('run_id')==runid and
         m.get('source_code_sha256')==sha(Path(__file__).resolve()) and
         m.get('plan_sha256')==sha(plan_path(root,runid)) and
         m.get('prospective_approval_sha256')==sha(approval_path(root,runid)) and
         m.get('source_sha256')==p['source_sha256'] and
         m.get('external_target_outcomes_accessed') is False,
         'Stage24A manifest/parent/source mismatch')
    for path,h in m['output_sha256'].items():
        source=root/path
        need(source.is_file() and sha(source)==h,'Stage24A output hash mismatch '+path)
    counts={'SUCCEEDED':0,'FAILED':0}
    for country in COUNTRIES:
        for method in METHODS:
            s=loadj(task_status(root,runid,country,method))
            need(s.get('country')==country and s.get('method_id')==method and
                 s.get('run_id')==runid and s.get('status') in counts,
                 'Invalid task status')
            counts[s['status']]+=1
            if s['status']=='SUCCEEDED':
                folder=taskfolder(root,runid,country,method)
                for f,h in s['model_artifact_sha256'].items():
                    need(sha(root/f)==h,'Model binary changed '+f)
                desc=loadj(folder/'Model_Descriptor.json')
                need(desc['features']==c['features'][country] and
                     desc['frozen_params']==p['fixed_params'][country][method] and
                     desc['internal_validation_evidence']['overlap_psu_count']==0 and
                     desc['target_outcomes_accessed'] is False,
                     'Model schema or PSU internal split changed')
                data=c['data'][country]
                prob=probe_reload(c,folder,country,method,data)
                saved=pd.read_csv(folder/'Reload_Probe.csv',dtype={'period':str,'participant_id':str})
                need(len(saved)==len(data) and
                     saved.period.tolist()==data.period.astype(str).tolist() and
                     saved.participant_id.tolist()==data.participant_id.astype(str).tolist() and
                     np.allclose(saved.p_development_resubstitution_probe.to_numpy(float),prob,rtol=0,atol=1e-10),
                     'Reopened I9 model probabilities or participant IDs differ')
    need(sum(counts.values())==4,'Four tasks must have verified status')
    audit_file=audit_path(root,runid)
    statement={'stage':STAGE,'run_id':runid,'counts':counts,
        'manifest_sha256':sha(manfile),
        'source_code_sha256':sha(Path(__file__).resolve()),
        'external_target_outcomes_accessed':False,
        'verification':'SOURCE_HASHES_AND_SUCCESSFUL_MODELS_DISK_RELOADED'}
    if audit_file.is_file():
        need(loadj(audit_file)==statement,'Existing independent-audit statement changed')
    else:
        dumpj(audit_file,statement)
    if counts['FAILED']:
        print('[STAGE24A_FAILURE_AUDIT_PASS] Failure evidence/hash verified; refits INCOMPLETE')
    else:
        print('[STAGE24A_INDEPENDENT_AUDIT_PASS] 4/4 real I9 refits/hash/reload independently checked')
    print('[REAL_I9_REFITS]',counts,'; no target-period outcomes or I9 champion selection')
    return counts

def freeze(root,runid):
    counts=audit(root,runid)
    need(counts=={'SUCCEEDED':4,'FAILED':0},
         'Cannot scientifically freeze Stage24A as successful with incomplete/failed I9 tasks')
    print('Stage24A I9 supporting four-task results:',counts)
    for i,line in enumerate(LIMITS,1): print(i,line)
    if not approved('是否接受Stage24A实际成功/失败记录及科研限制并科学冻结？'):
        print('[NO] Stage24A science freeze not approved');return
    ap=root/QC/'Scientific_Freeze'/runid/'Stage24A_Scientific_Freeze_APPROVED.json'
    need(not ap.exists(),'Stage24A already approved')
    a={'stage':STAGE,'run_id':runid,'decision':'yes',
       'status':'STAGE24A_SCIENTIFIC_FREEZE_WITH_LIMITS',
       'manifest_sha256':sha(fixed_path(root,runid)/'Stage24A_Freeze_Manifest.json'),
       'source_code_sha256':sha(Path(__file__).resolve()),
       'counts':counts,'limitations':LIMITS,'approved_utc':datetime.now(timezone.utc).isoformat(),
       'local_yes_no_only':True}
    dumpj(ap,a)
    print('[STAGE24A_SCIENTIFIC_FREEZE_DECLARED_WITH_LIMITS]')
    print('[APPROVAL]',rel(root,ap))

def verify_approved(root,runid):
    counts=audit(root,runid)
    need(counts=={'SUCCEEDED':4,'FAILED':0},
         'Cannot verify scientific SUCCESS freeze with incomplete/failed I9 tasks')
    a=loadj(root/QC/'Scientific_Freeze'/runid/'Stage24A_Scientific_Freeze_APPROVED.json')
    need(a.get('status')=='STAGE24A_SCIENTIFIC_FREEZE_WITH_LIMITS' and a.get('run_id')==runid and
         a.get('decision')=='yes' and a.get('counts')==counts and
         a.get('manifest_sha256')==sha(fixed_path(root,runid)/'Stage24A_Freeze_Manifest.json') and
         a.get('source_code_sha256')==sha(Path(__file__).resolve()) and
         a.get('limitations')==LIMITS,'Stage24A scientific signature invalid')
    print('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS] Stage24A two-country M24/M29 I9 sensitivity independently rechecked')
    print('[NEXT] Stage25 KR2024 primary temporal validation; I9 only Stage34/37 C-layer')

def selftest():
    class Tests(unittest.TestCase):
        def test_i9_definition(self):
            kr=['x'+str(k) for k in range(9)]+['I10_sedentary_min_day']
            self.assertEqual(len(kr[:-1]),9)
            self.assertNotIn('I10_sedentary_min_day',kr[:-1])
        def test_method_contract(self):self.assertEqual(METHODS,('M24','M29'))
        def test_countries(self):self.assertEqual(COUNTRIES,('KR','US'))
        def test_run_id(self):
            self.assertTrue(RUN_RE.fullmatch('Stage24A_20261118T121245_246704Z'))
            self.assertFalse(RUN_RE.fullmatch('../Stage24A_fake'))
        def test_sha_known(self):
            import tempfile
            with tempfile.NamedTemporaryFile() as f:
                f.write(b'test');f.flush()
                self.assertEqual(sha(f.name),hashlib.sha256(b'test').hexdigest())
        def test_probability_validation(self):
            self.assertEqual(valid_probs([0,1,0.5],3).tolist(),[0,1,0.5])
            with self.assertRaises(RuntimeError):valid_probs([0,1.2],2)
        def test_two_class_matrix_selects_positive_column(self):
            q=np.array([[0.75,0.25],[0.1,0.9],[0.5,0.5]])
            self.assertEqual(valid_probs(q,3).tolist(),[0.25,0.9,0.5])
        def test_two_class_matrix_signed_backend_parity(self):
            q=np.array([[0.7,0.3],[0.25,0.75]])
            self.assertTrue(np.array_equal(valid_probs(q,2),q[:,1]))
        def test_invalid_shapes(self):
            for q,n in [(np.ones((3,3))/3,3),(np.ones((3,1)),3),
                        (np.ones((2,2)),3),(np.ones((2,2,2)),2)]:
                with self.subTest(shape=q.shape,n=n):
                    with self.assertRaises(RuntimeError):valid_probs(q,n)
        def test_invalid_probability_nonfinite(self):
            with self.assertRaises(RuntimeError):valid_probs([0.5,np.nan],2)
        def test_failures_not_successful_freeze(self):
            from unittest.mock import patch
            failed={'SUCCEEDED':0,'FAILED':4}
            with patch.object(sys.modules[__name__],'audit',return_value=failed):
                with self.assertRaisesRegex(RuntimeError,'Cannot scientifically freeze'):
                    freeze(Path('.'),'Stage24A_20261118T125527_950926Z')
                with self.assertRaisesRegex(RuntimeError,'Cannot verify scientific SUCCESS'):
                    verify_approved(Path('.'),'Stage24A_20261118T125527_950926Z')
        def test_approval_eof(self):
            from unittest.mock import patch
            with patch('builtins.input',side_effect=EOFError()):self.assertFalse(approved('no input'))
        def test_no_external(self):
            self.assertTrue(any('never KR2024' in x for x in LIMITS))
            self.assertTrue(any('not OOF' in x for x in LIMITS))
        def test_two_country_four_task(self):self.assertEqual(len(COUNTRIES)*len(METHODS),4)
        def test_safe_write_once(self):
            import tempfile
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'q';write_once(p,b'test')
                with self.assertRaises(FileExistsError):write_once(p,b'new')
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    need(result.wasSuccessful(),'Stage24A selftests failed')
    print('[STAGE24A_SELFTEST_PASS] Synthetic/legal-protocol tests, NO real model fitted')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',required=True,
      choices=['selftest','preflight','prepare','approve','run','resume','worker','audit','freeze','verify-approved'])
    parser.add_argument('--project-root',default='.')
    parser.add_argument('--run-id',default='')
    parser.add_argument('--country',choices=COUNTRIES)
    parser.add_argument('--method',choices=METHODS)
    parser.add_argument('--per-method-timeout',type=int,default=14400)
    a=parser.parse_args()
    if a.mode=='selftest':return selftest()
    root=Path(a.project_root).resolve()
    need((root/CODE/NAME).is_file(),'Stage24A official program is not installed in project root')
    if a.mode=='preflight':return preflight(root)
    if a.mode=='prepare':return prepare(root)
    need(a.run_id,'Exact --run-id required')
    if a.mode=='approve':return approve(root,a.run_id)
    if a.mode in ('run','resume'):return run(root,a.run_id,a.mode=='resume',a.per_method_timeout)
    if a.mode=='worker':
        need(a.country and a.method,'Worker country/method required')
        return worker(root,a.run_id,a.country,a.method)
    if a.mode=='audit':
        counts=audit(root,a.run_id)
        need(counts=={'SUCCEEDED':4,'FAILED':0},
             'Stage24A failure records audited; only successful 4/4 can proceed to freeze')
        return
    if a.mode=='freeze':return freeze(root,a.run_id)
    if a.mode=='verify-approved':return verify_approved(root,a.run_id)

if __name__=='__main__':
    try:main()
    except Exception as ex:
        print('[STAGE24A_STOP]',type(ex).__name__,str(ex),file=sys.stderr,flush=True)
        sys.exit(2)
