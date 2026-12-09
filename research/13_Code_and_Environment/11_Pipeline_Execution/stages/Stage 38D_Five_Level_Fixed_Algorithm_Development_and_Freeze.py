#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage38D: post-hoc fixed-algorithm five-information-set development.

Run from project root. prepare -> approve -> run -> audit -> freeze -> verify.
Never opens target datasets. Reuses only pinned approved historical model bundles
whose feature, parameter, preprocessing and PSU split contracts match. New fits
use the actual signed Stage13 model backend, not replacement implementations.
All 30 cells (2 countries x 3 methods x 5 sets) must pass before Stage38E.
"""
from __future__ import annotations
import argparse, hashlib, importlib.util, importlib.metadata, json, os, re, subprocess, sys, types
from datetime import datetime, timezone
from pathlib import Path

SOURCES = {'s12': ('Stage 12_Korea_Foldwise_Preprocessing_and_30_Algorithm_Registry.py',
         '03ffad69d8dc437ee227b22a51eaa8fdf186d742d0584245e77af819d965dc76'),
 's13': ('Stage 13_Korea_I5_30_Algorithm_Development.py',
         'cab9cd8a46f1a081e8b795fdea670b1b30abd1636afdc2987802a2b3f15489a2'),
 's14': ('Stage 14_Korea_I7_30_Algorithm_Development.py',
         '65924ff1fb8a8b865ecf44dee875eeaf4195afa1b5f95563531fa596a3c7ef3c'),
 's15': ('Stage 15_Korea_I10_30_Algorithm_Development.py',
         '66060191f5a686a92b14da88d9d75b56b8bd1e67c3edd49c4905f243c5c23bdc'),
 's19': ('Stage 19_US_Foldwise_Preprocessing_30_Methods_and_Eligibility.py',
         '1f5fee287ce21af8307a0d8a3c9576b24c5aceae9ad320ddb20ffd64388ccf55'),
 's24': ('Stage 24_US_Champion_Bridge_Refit_and_Transfer_Update_Freeze.py',
         '9a4e6ef3f0d11100f76a045d1177dfade0cc0d562c5b2d981547120bcbfcaef2'),
 's30': ('Stage 30_US_to_KR_Direct_Transfer_M0.py', 'f37037a4404d8032e6cdde9bca756eb3d7017ad5f127e01604c1c08ef760ebb9'),
 's31': ('Stage 31_KR_to_US_Direct_Transfer_M0.py', 'a06169e7b9ea464853ace05c210f6f6b8f908c39b9f8bb51e2621effb7da5313'),
 's34': ('Stage 34_Cross_National_Measurement_Overlap_and_I9_Sensitivity.py',
         '4d231f96ba1e17b520349c3c8f18f0f021031933181f866a38697a6d1fc9e4be'),
 's35': ('Stage 35_Risk_Stratification_and_Clinical_Utility.py',
         'b2719b8e8bb37d30a612407030cd09e427ff3c29583a368baea0cc59247fab7c'),
 's38b': ('Stage 38B_Three_Predictor_Champion_Refit_and_Evaluation.py',
          'b5e8e4b81f740e7fdaffec411c690f41940c357d0420c87d36ed6b9966cca2de')}
PARENTS = {'KR17': {'manifest': ('05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Freeze_Manifest.json',
                       'b0b3f7cd7895bc751c5c60db0d86073769f93282c0f9c2a4fa79acd74a70c729'),
          'approval': ('14_Quality_Control_and_Audit/Stage17/Approvals/Scientific_Freeze/Stage17_20261117T114840580832Z/Stage17_Scientific_Freeze_APPROVED_20261117T115732395460Z.json',
                       'd7fdf6ed6d09a0a42ddebd588bec2dcc7e6af0d4409ba5771aea37acd6d2bee6'),
          'field': 'files_sha256'},
 'I3': {'manifest': ('05_Modeling_and_Validation/Stage38B/Stage38B_20261121T054621_547431Z/Stage38B_Model_Manifest.json',
                     '63ec43e432dfa9691485f6d2fe569d08474cfad46b1d6ed9d6b737e74a9273ba'),
        'approval': ('14_Quality_Control_and_Audit/Stage38B/Model_Freeze/Stage38B_20261121T054621_547431Z/Stage38B_Model_Freeze_APPROVED.json',
                     'd232337564904d660085ef446795304508487123830e550814930bb9c58e1b8e'),
        'field': 'model_files_sha256'},
 'US24': {'manifest': ('05_Modeling_and_Validation/02_US_Experiments/Stage24_20261118T121245_246704Z/Stage24_Manifest.json',
                       '93ede1489b4b7c793de243e3f3f8bf2ee0fafd20926a589755283dfcf25c30be'),
          'approval': ('14_Quality_Control_and_Audit/Stage24/Approvals/Stage24_20261118T121245_246704Z/Stage24_Scientific_Freeze_APPROVED.json',
                       '691c121a61411db3a9bc9ba36bede4d72b9e91482b00dd21b0afad6c774fc55c'),
          'field': 'outputs_sha256'},
 'I9': {'manifest': ('14_Quality_Control_and_Audit/Stage24A/Contracts/Stage24A_20261118T133119_982876Z/Stage24A_Freeze_Manifest.json',
                     'a87335d279d7deff66e730eaec6a1134de4167c5ef1ed757002d8fe5cd1b9512'),
        'approval': ('14_Quality_Control_and_Audit/Stage24A/Scientific_Freeze/Stage24A_20261118T133119_982876Z/Stage24A_Scientific_Freeze_APPROVED.json',
                     'e2226cbf264e8bb7b1e45efda1b31d6e51449e2420cd08091e277a1c496fee32'),
        'field': 'output_sha256'},
 'US24B': {'manifest': ('05_Modeling_and_Validation/02_US_Experiments/Stage24B_20261119T171207_601427Z_US/Stage24B_Freeze_Manifest.json',
                        'a568d54e209501c05af6773cd137e28ed63357cabbae27b41ebf8e036336eea4'),
           'approval': ('14_Quality_Control_and_Audit/Stage24B/Scientific_Freeze/Stage24B_20261119T171207_601427Z/Stage24B_Scientific_Freeze_APPROVED.json',
                        '4ba7ae91ba070b1a4aaac2db8a604fbcb04fc2728bcec95ec9bc8190cd425db8'),
           'field': 'output_sha256'}}
STAGE10 = ('04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z/Stage10_Manifest.json',
 'e9f393b174eafeb7034a53d311ede7297b6dd47b1586003275949a66fa9fcd99')
DEV = {'KR': '04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z/Development/KNHANES_DEVELOPMENT_I10_COMMON.parquet',
 'US': '04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z/Development/NHANES_DEVELOPMENT_I10_COMMON.parquet'}

CODE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
QC = Path('14_Quality_Control_and_Audit/Stage38D')
MODEL = Path('05_Modeling_and_Validation/Stage38D')
RESULT = Path('07_Statistical_Results/Stage38D')
Y = 'Y_HbA1c_ge_5p7_candidate'
KEYS = ['period','participant_id']
FEATURES = ['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker','I7_education_3level','I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
SETS = {'I3':[FEATURES[i] for i in (0,2,3)], **{f'I{i}':FEATURES[:i] for i in (5,7,9,10)}}
PARAMS = {'M03':{'C':0.1,'l1_ratio':0.5,'penalty':'elasticnet','solver':'saga'},'M24':{'n_epochs':64},'M29':{'time_limit':120}}
COUNTRIES = ('KR','US')
METHODS = tuple(PARAMS)
TASKS = tuple(f'{c}_{m}_{i}' for c in COUNTRIES for m in METHODS for i in SETS)
GRADE = 'POST_HOC_EXPLORATORY_C_ONLY'
THREADS = {k:'1' for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS']}
THREADS['TOKENIZERS_PARALLELISM']='false'
LIMITS = [
 'Previously viewed targets: post-hoc exploratory only; no original confirmatory gate reopening.',
 'Fixed parameters across five sets; not a new independent 30-algorithm selection.',
 'Stage12 preprocessing for KR and US M24/M29; signed Stage19 for US M03. US historical Stage24A I9 complex models are NOT reused because their Stage19 preprocessing differs from Stage24B.',
 'M24 explicitly unweighted; M29 weight API forwarded, internal weight consumption unverified; M03 mean-one development weights.',
 'US complex algorithms use Stage24B group-key representation; KR uses Stage11 representation. Within-country PSU split contract fixed across information sets.',
 'AutoGluon time-budget training need not be bitwise reproducible across environments. Reload audit is not retraining replication.',
 'All results are conditional on the frozen I10 common development and evaluation domains; no wider coverage or causal variable effect inferred.',
 'No target outcome or target predictors opened in Stage38D; no historical artifacts modified.'
]

def need(ok,msg):
    if not ok: raise RuntimeError('STAGE38D_STOP: '+str(msg))
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def readj(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def utc():return datetime.now(timezone.utc).isoformat()
def rid_new():return 'Stage38D_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def putj(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False);f.write('\n')
def relative(root,p):return Path(p).resolve().relative_to(root.resolve()).as_posix()
def safe(root,rel):
    p=Path(rel);need(not p.is_absolute() and '..' not in p.parts,'unsafe relative path '+str(rel))
    q=root/p;need(q.resolve().is_relative_to(root.resolve()),'path escapes project '+str(rel));return q

def pinned(root,pair):
    p=safe(root,pair[0]);need(p.is_file() and sha(p)==pair[1],'missing or SHA256 drift: '+pair[0]);return p

def source(root,key):
    name,digest=SOURCES[key];return pinned(root,((CODE/name).as_posix(),digest))
def mod(root,key,alias=None):
    p=source(root,key);alias=alias or 'hb38de_'+key
    if alias in sys.modules:
        m=sys.modules[alias];need(Path(m.__file__).resolve()==p.resolve(),'module alias conflict '+alias);return m
    spec=importlib.util.spec_from_file_location(alias,p);need(spec and spec.loader,'source import failed '+key)
    m=importlib.util.module_from_spec(spec);sys.modules[alias]=m;spec.loader.exec_module(m);return m

def paths(root,rid):
    need(re.fullmatch(r'Stage38D_\d{8}T\d{6}_\d{6}Z',rid or '') is not None,'invalid run ID')
    q=root/QC/rid;m=root/MODEL/rid;r=root/RESULT/rid
    return {'qc':q,'model':m,'result':r,'plan':q/'Study_Contract.json','approval':q/'Execution_APPROVED.json','manifest':m/'Model_Manifest.json','audit':q/'Independent_Reload_Audit.json','freeze':q/'Scientific_Freeze_APPROVED.json'}

def env_versions():
    out={'python':sys.version.split()[0]}
    for k in ('numpy','pandas','pyarrow','scipy','scikit-learn','joblib','torch','pytabkit','autogluon.tabular'):
        try:out[k]=importlib.metadata.version(k)
        except importlib.metadata.PackageNotFoundError:out[k]='NOT_INSTALLED'
    return out

def candidate(task):
    c,m,i=task.split('_')
    if c=='KR' and m in ('M24','M29'):
        if i=='I3':return ('I3', 'KR_I3_M24_FROM_S7' if m=='M24' else 'KR_I3_M29_FROM_S5')
        if i=='I9':return ('I9',m)
        return ('KR17',{('M24','I5'):'BR_M24_I5',('M24','I7'):'S7_KR',('M24','I10'):'BR_M24_I10',('M29','I5'):'S5_KR',('M29','I7'):'BR_M29_I7',('M29','I10'):'S10_KR'}[(m,i)])
    if c=='US' and m=='M03':
        if i=='I3':return ('I3','US_I3_M03_FROM_S5')
        if i in ('I5','I7','I10'):return ('US24','S'+i[1:]+'_US')
    if c=='US' and m in ('M24','M29') and i in ('I7','I10'):return ('US24B',m+'_'+i)
    return None

def parent_assets(root,task):
    cand=candidate(task)
    if not cand:return None
    family,name=cand;parent=PARENTS[family]
    manifest=pinned(root,parent['manifest']);approval=pinned(root,parent['approval'])
    a=readj(approval);d=readj(manifest)
    rules={
        'KR17': ('Stage17','STAGE17_SCIENTIFIC_FREEZE_APPROVED_WITH_LIMITATIONS','run_manifest_sha256'),
        'I3': ('Stage38B','STAGE38B_I3_MODEL_FREEZE_WITH_LIMITS','model_manifest_sha256'),
        'US24': ('Stage24','STAGE24_US_3_CHAMPIONS_3_BRIDGES_FULL_REFIT_AUDITED_WITH_LIMITS_PASS','manifest_sha256'),
        'I9': ('Stage24A','STAGE24A_SCIENTIFIC_FREEZE_WITH_LIMITS','manifest_sha256'),
        'US24B': ('Stage24B','STAGE24B_SCIENTIFIC_FREEZE_WITH_LIMITS','manifest_sha256'),
    }
    stage,status,link=rules[family]
    need(a.get('stage')==stage and d.get('stage')==stage and a.get('status')==status and bool(a.get('run_id')) and a['run_id']==d.get('run_id') and a.get(link)==sha(manifest), 'historical approval/manifest mismatch: '+family+' '+task)
    if family=='KR17':
        need(a.get('approval_type')=='EXPLICIT_TERMINAL_DECLARATION_NOT_CRYPTOGRAPHIC_SIGNATURE' and a.get('KR2024_accessed') is False and a.get('known_weight_limitations_retained') is True and name in (a.get('frozen_champion_models',[])+a.get('frozen_bridge_models',[])), 'Stage17 historical freeze scope mismatch: '+task)
    else:
        need(a.get('decision')=='yes','historical model approval absent: '+family+' '+task)
    mapping=d[parent['field']]
    if family=='I9':folder=safe(root,d['country_model_directories']['KR'])/'Models'/name
    else:folder=manifest.parent/'Models'/name
    prefix=relative(root,folder)+'/'
    members={k:v for k,v in mapping.items() if k.startswith(prefix)}
    need(members,'no signed model assets '+task)
    # Missing or changed historically frozen bytes are integrity failures, not silent refits.
    for k,v in members.items():pinned(root,(k,v))
    # Every file in an approved native artifact directory must be covered by the pinned manifest.
    present={relative(root,p) for p in folder.rglob('*') if p.is_file()}
    need(present==set(members),'unexpected or missing files inside historical bundle '+task)
    meta_name={'KR17':'Fit_Complete.json','I3':'Fit_Meta.json','I9':'Model_Descriptor.json','US24':'Model_Spec.json','US24B':'Model_Descriptor.json'}[family]
    need(prefix+meta_name in members,'unsigned model metadata '+task)
    return {'family':family,'folder':relative(root,folder),'meta':prefix+meta_name,'files':members}

def plan_snapshot(root):
    s10=pinned(root,STAGE10);d=readj(s10);need(d.get('development_only_labels') is True and d.get('holdout_outcome_read') is False,'Stage10 development contract invalid')
    import pyarrow.parquet as pq
    inputs={}
    for c,p in DEV.items():
        f=pinned(root,(p,d['outputs'][p]));pf=pq.ParquetFile(f)
        need(pf.metadata.num_rows=={'KR':8243,'US':8202}[c],'development n mismatch')
        need(set(KEYS+FEATURES+[Y,'survey_stratum_key','survey_psu_key','development_weight']).issubset(pf.schema_arrow.names),'development schema mismatch')
        inputs[p]=d['outputs'][p]
    # D uses no evaluation source or outcome files. E verifies those separately.
    for k in ('s12','s13','s14','s15','s19','s24','s34'):
        f=source(root,k);inputs[relative(root,f)]=sha(f)
    inputs[STAGE10[0]]=STAGE10[1]
    return {'input_sha256':inputs,'policy':LIMITS,'grade':GRADE,'features':SETS,'parameters':PARAMS,'tasks':list(TASKS),'environment':env_versions(),'code_sha256':sha(__file__), 'candidate_sources':{t:list(candidate(t)) if candidate(t) else None for t in TASKS}}

def prepare(root):
    snap=plan_snapshot(root)
    # Read-only validation of all existing candidate bundles before approval.
    # Compatibility with exact development PSU split is checked after approval.
    for t in TASKS:
        if candidate(t):parent_assets(root,t)
    rid=rid_new();p=paths(root,rid)
    putj(p['plan'],{'stage':'Stage38D','run_id':rid,'created_utc':utc(),**snap})
    print('[PREPARED_NO_TARGET_ACCESS]',rid);print('Plan SHA256:',sha(p['plan']))
    print('Historical candidates:',sum(candidate(t) is not None for t in TASKS),'planned direct fits:',sum(candidate(t) is None for t in TASKS))
    print('Incompatible contracts will be refitted using fixed rules; integrity failure blocks. No target values used.')
    print('Next: --mode approve --run-id',rid)

def checked(root,rid,approved=True):
    p=paths(root,rid);pl=readj(p['plan']);need(pl['run_id']==rid,'plan identity mismatch')
    snap=plan_snapshot(root)
    need(all(pl.get(k)==v for k,v in snap.items()),'plan/source/environment drift; inspect before new run')
    if approved:
        a=readj(p['approval']);need(a.get('decision')=='yes' and a.get('plan_sha256')==sha(p['plan']),'approval missing or mismatched')
    return p,pl

def approve(root,rid):
    p,pl=checked(root,rid,False)
    print('\n'.join(LIMITS));print('Contract SHA256:',sha(p['plan']))
    if input('Approve post-hoc development contract? Type yes: ').strip()!='yes':return
    putj(p['approval'],{'decision':'yes','run_id':rid,'plan_sha256':sha(p['plan']),'time_utc':utc(),'local_researcher_declaration':True})

def development(root,c,m):
    import pandas as pd,numpy as np
    s=readj(pinned(root,STAGE10));p=pinned(root,(DEV[c],s['outputs'][DEV[c]]))
    cols=KEYS+FEATURES+[Y,'survey_stratum_key','survey_psu_key','development_weight']
    d=pd.read_parquet(p,columns=cols)
    need(len(d)=={'KR':8243,'US':8202}[c],'development sample mismatch')
    for k in KEYS+['survey_stratum_key','survey_psu_key']:
        d[k]=d[k].astype('string');need(d[k].notna().all(),'missing development key '+k)
        if c=='US':d[k]=d[k].str.strip()
        need(d[k].str.len().gt(0).all(),'empty development key '+k)
    if c=='US':d['period']=d['period'].str.replace('-','_',regex=False)
    need(set(d.period)==({'2022','2023'} if c=='KR' else {'2011_2012','2013_2014'}),'development period drift')
    need(not d.duplicated(KEYS).any(),'duplicate development keys')
    for k in FEATURES+[Y,'development_weight']:d[k]=pd.to_numeric(d[k],errors='raise')
    need(np.isfinite(d[FEATURES+[Y,'development_weight']].to_numpy(float)).all(),'nonfinite development data')
    need(set(d[Y])=={0,1} and int(d[Y].sum())=={'KR':2058,'US':2593}[c],'development outcome drift')
    need(d.development_weight.gt(0).all(),'invalid weights')
    sep='||' if c=='US' and m!='M03' else '::'
    d['group_key']=d['period']+sep+d['survey_stratum_key']+sep+d['survey_psu_key']
    return d.sort_values(KEYS,kind='mergesort').reset_index(drop=True)

def backend(root,c,m,i):
    s12=mod(root,'s12');s13=mod(root,'s13');s19=mod(root,'s19')
    # Only this worker-local module is changed. For US M03 retain Stage19's actual
    # preprocessor, with the feature list altered before training (as Stage38B did).
    if c=='US' and m=='M03':
        def transform(proxy,mid,tr):
            pp=s19.FoldwisePreprocessor('I5','linear');pp.information_set=i;pp.features=list(SETS[i]);return pp.fit(tr[SETS[i]].copy())
        s13.prepare_transform=transform
    else:
        def transform(proxy,mid,tr):return s12.FoldwiseTransform(SETS[i],'linear').fit(tr[SETS[i]])
        s13.prepare_transform=transform
    proxy=types.SimpleNamespace(SETS={'I5':SETS[i]},FoldwiseTransform=s12.FoldwiseTransform,BINARY=s12.BINARY,EDU=s12.EDU)
    return s13,proxy

def prob(raw,n):
    import numpy as np
    a=np.asarray(raw,float)
    if a.ndim==2:need(a.shape==(n,2),'binary probability shape');a=a[:,1]
    need(a.shape==(n,) and np.isfinite(a).all() and (a>=0).all() and (a<=1).all(),'invalid probability vector')
    return a

def fingerprint(p):
    import numpy as np
    return hashlib.sha256(np.ascontiguousarray(np.round(p,8),dtype='<f8').tobytes()).hexdigest()

def compatibility(root,task,old,d):
    """Protocol mismatch -> planned new fit, integrity mismatch -> STOP."""
    c,m,i=task.split('_');a=readj(safe(root,old['meta']));f=old['family'];expected=PARAMS[m]
    if f=='US24':
        params=a.get('trained_grid_params',{});features=a.get('features');n=a.get('refit_training_sample_n');weight=a.get('weight_policy')
        ok=(all(params.get(k)==v for k,v in expected.items() if k in ('C','l1_ratio')) and a.get('estimator_parameters',{}).get('penalty')=='elasticnet' and a.get('estimator_parameters',{}).get('solver')=='saga' and features==SETS[i] and n==len(d) and weight=='DEVELOPMENT_WEIGHT_NORMALIZED_MEAN_ONE_FULL_SAMPLE' and a.get('no_target_label_access') is True)
        return ok,'Stage24 M03 native spec protocol'
    params=a.get('parameters',a.get('frozen_params',a.get('fit_params',{})));n=a.get('development_pool_n',a.get('n_development',a.get('development_n')))
    if m=='M03':
        ok=(params==expected and a.get('features')==SETS[i] and n==len(d) and a.get('training_weight_policy')=='MEAN_ONE_FULL_DEVELOPMENT')
        return ok,'Stage38B M03 matched refit protocol'
    # Historical Stage17 feature membership comes from its pinned strategy and bridge registry;
    # validate the deserialized preprocessor feature order again before reuse.
    features=a.get('features',SETS[i] if f=='KR17' and a.get('information_set')==i else None)
    mid=a.get('method_id');weight=a.get('weight_policy',a.get('training_weight_policy'))
    s13=mod(root,'s13');_,_,split=s13.prospective_backend_psu_holdout(d)
    historical=a.get('internal_validation_evidence',a.get('internal_psu_validation'))
    wexpect='UNWEIGHTED_EXPLICIT' if m=='M24' else 'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED'
    ok=(mid==m and params==expected and features==SETS[i] and n==len(d) and historical==split and weight==wexpect)
    return ok,'feature, fixed parameters, n, exact PSU split fingerprints and weight policy'

def model_files(root,folder):return {relative(root,p):sha(p) for p in sorted(folder.rglob('*')) if p.is_file()}

def load_preprocessor(root,path):
    import joblib
    # Existing Stage34 has an explicit signed alias allowlist. Register our two
    # newly written module aliases separately; never accept arbitrary aliases.
    mod(root,'s12');mod(root,'s19');s34=mod(root,'s34')
    return s34.score_load_joblib(path,source(root,'s12'),source(root,'s19'))

def predict(root,entry,frame):
    """Requires caller to verify immutable manifest and all asset bytes first."""
    import joblib
    c,m,i=entry['task'].split('_');folder=safe(root,entry['folder']);family=entry['family']
    f=SETS[i];x=frame[f].copy()
    if family=='US24':
        return prob(mod(root,'s24').predict_reload(folder,x,mod(root,'s19')),len(x))
    if family=='I3' and m=='M03':
        spec=readj(folder/'Model_Spec.json');need(spec['features']==f,'I3 spec features mismatch')
        p19=mod(root,'s19');pp=p19.FoldwisePreprocessor('I5','linear');pp.features=list(f);pp.parameters=spec['stage19_parameters']
        xx=pp.transform(x);need(list(xx.columns)==spec['stage19_features_after_transform'],'I3 transformed feature mismatch')
        est=joblib.load(folder/'Estimator.joblib')
        import numpy as np
        need(list(est.classes_)==[0,1] and np.array_equal(est.coef_,np.array(spec['coefficients'])) and np.array_equal(est.intercept_,np.array(spec['intercept'])),'I3 coefficient mismatch')
        return prob(est.predict_proba(xx),len(x))
    legacy=family in ('KR17','I3')
    prep=folder/('fitted_preprocessor.joblib' if legacy else 'Preprocessor.joblib')
    pp=load_preprocessor(root,prep)
    actual=getattr(pp,'columns',getattr(pp,'features',None))
    need(actual is not None and list(actual)==f,'frozen raw feature order mismatch '+entry['task'])
    required='FoldwisePreprocessor' if c=='US' and m=='M03' else 'FoldwiseTransform'
    need(type(pp).__name__==required,'preprocessing class mismatch '+entry['task'])
    xx=pp.transform(x)
    if m=='M29':
        from autogluon.tabular import TabularPredictor
        est=TabularPredictor.load(str(folder/('autogluon' if legacy else 'Fit_Workspace/autogluon')))
        raw=est.predict_proba(xx,as_multiclass=False)
    else:
        est=load_preprocessor(root,folder/('fitted_estimator.joblib' if legacy else 'Estimator.joblib'))
        need(list(est.classes_)==[0,1] if hasattr(est,'classes_') else m=='M24','unexpected model classes')
        raw=est.predict_proba(xx)
    return prob(raw,len(x))

def worker(root,rid,task):
    import numpy as np,joblib
    p,pl=checked(root,rid);need(task in TASKS,'unknown task');c,m,i=task.split('_')
    status=p['model']/'Registry'/f'{task}.json';need(not status.exists(),'task already registered')
    d=development(root,c,m);old=parent_assets(root,task)
    reason='no protocol-matched historical candidate'
    if old:
        ok,reason=compatibility(root,task,old,d)
        if ok:
            entry={'task':task,'action':'REUSED','family':old['family'],'folder':old['folder'],'files':old['files'],'reason':reason,'features':SETS[i],'params':PARAMS[m]}
            pred=predict(root,entry,d);entry['development_probe_sha256']=fingerprint(pred)
            need(model_files(root,safe(root,entry['folder']))==entry['files'],'historical model modified on reload')
            putj(status,entry);print('[REUSED]',task,flush=True);return
    s13,proxy=backend(root,c,m,i)
    folder=p['model']/'Models'/task;folder.mkdir(parents=True,exist_ok=False)
    state=s13.model_fit(proxy,m,PARAMS[m],d,folder/'Fit_Workspace',{'allow_unweighted':True,'allow_automl_exploratory':True,'allow_pytabkit_wrapper':True})
    wp={'M03':'WEIGHTED_FIT','M24':'UNWEIGHTED_EXPLICIT','M29':'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED'}[m]
    need(state['weight_policy']==wp and state['trained_weight_applied']==(m!='M24'),'backend weight routing drift')
    if m!='M03':
        _,_,expected=s13.prospective_backend_psu_holdout(d)
        need(state['internal_validation_evidence']==expected and expected['overlap_psu_count']==0,'internal split contract drift')
        need(state['internal_split']==('GROUPED_PSU_EXPLICIT_VAL_IDXS' if m=='M24' else 'GROUPED_PSU_EXPLICIT_TUNING_DATA'),'backend split type changed')
    if m=='M29':need(state['backend_internal_weight_consumption_verified'] is False,'unexpected weight evidence change')
    pred=prob(s13.model_predict(state,m,d,proxy),len(d))
    joblib.dump(state['prep'],folder/'Preprocessor.joblib')
    if m!='M29':joblib.dump(state['model'],folder/'Estimator.joblib')
    putj(folder/'Model_Descriptor.json',{'task':task,'features':SETS[i],'params':PARAMS[m],'development_n':len(d),'development_sha256':pl['input_sha256'][DEV[c]],'weight_policy':wp,'internal_validation_evidence':state['internal_validation_evidence'],'internal_split':state['internal_split'],'target_accessed':False,'grade':GRADE})
    entry={'task':task,'action':'REFIT','family':'Stage38D','folder':relative(root,folder),'reason':reason,'features':SETS[i],'params':PARAMS[m]}
    reload=predict(root,entry,d);need(np.max(np.abs(pred-reload))<=1e-8,'model reload drift')
    entry.update(files=model_files(root,folder),development_probe_sha256=fingerprint(reload));putj(status,entry);print('[REFIT]',task,flush=True)

def launch(root,rid,mode,task):
    p=paths(root,rid);log=p['qc']/'Logs'/f'{mode}_{task}_{datetime.now(timezone.utc).strftime("%H%M%S_%f")}.log';log.parent.mkdir(parents=True,exist_ok=True)
    print('[WORKER]',mode,task,flush=True)
    with log.open('x') as f:
        cp=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--root',str(root),'--mode',mode,'--run-id',rid,'--task',task],cwd=root,env={**os.environ,**THREADS},stdout=f,stderr=subprocess.STDOUT)
    print(log.read_text(errors='replace')[-2500:],flush=True);need(cp.returncode==0,'worker failed; inspect '+str(log))

def verify_entry(root,entry):
    t=entry['task'];need(t in TASKS and entry['features']==SETS[t.split('_')[2]] and entry['params']==PARAMS[t.split('_')[1]],'registry mismatch')
    need(model_files(root,safe(root,entry['folder']))==entry['files'],'model artifact hash drift '+t)
    if entry['action']=='REUSED':
        old=parent_assets(root,t);need(old and old['files']==entry['files'] and old['folder']==entry['folder'],'reuse provenance drift')
    else:need(entry['action']=='REFIT' and entry['family']=='Stage38D','unrecognized fit action')

def run(root,rid):
    p,pl=checked(root,rid);need(not p['manifest'].exists(),'already sealed')
    missing=[k for k,v in pl['environment'].items() if v=='NOT_INSTALLED'];need(not missing,'required modeling dependencies unavailable: '+str(missing))
    p['model'].mkdir(parents=True,exist_ok=True,mode=0o700);p['model'].chmod(0o700)
    for task in TASKS:
        status=p['model']/'Registry'/f'{task}.json'
        if status.exists():verify_entry(root,readj(status));continue
        need(not (p['model']/'Models'/task).exists(),'partial model folder exists; preserve and investigate '+task)
        launch(root,rid,'worker',task)
    entries=[readj(p['model']/'Registry'/f'{t}.json') for t in TASKS]
    for e in entries:verify_entry(root,e)
    putj(p['manifest'],{'run_id':rid,'status':'COMPLETE_AWAIT_RELOAD_AUDIT','grade':GRADE,'plan_sha256':sha(p['plan']),'approval_sha256':sha(p['approval']),'entries':entries,'registry_sha256':{t:sha(p['model']/'Registry'/f'{t}.json') for t in TASKS},'target_accessed':False})
    p['result'].mkdir(parents=True,exist_ok=False)
    import csv
    with (p['result']/'Training_Reuse_Inventory.csv').open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['task','action','family','reason','folder']);w.writeheader();w.writerows({k:e[k] for k in w.fieldnames} for e in entries)
    print('[COMPLETE]',rid,'reused',sum(e['action']=='REUSED' for e in entries),'refit',sum(e['action']=='REFIT' for e in entries))

def verified_manifest(root,rid):
    p,pl=checked(root,rid);m=readj(p['manifest'])
    need(m['run_id']==rid and m['plan_sha256']==sha(p['plan']) and m['approval_sha256']==sha(p['approval']) and m['target_accessed'] is False,'manifest chain invalid')
    need([e['task'] for e in m['entries']]==list(TASKS),'incomplete or repeated tasks')
    for e in m['entries']:
        t=e['task'];need(sha(p['model']/'Registry'/f'{t}.json')==m['registry_sha256'][t] and readj(p['model']/'Registry'/f'{t}.json')==e,'registry hash mismatch');verify_entry(root,e)
    return p,m

def audit_worker(root,rid,task):
    p,pl=checked(root,rid);m=readj(p['manifest'])
    need(m['run_id']==rid and m['plan_sha256']==sha(p['plan']) and m['approval_sha256']==sha(p['approval']),'manifest chain invalid')
    e=next(x for x in m['entries'] if x['task']==task);verify_entry(root,e);c,method,_=task.split('_')
    d=development(root,c,method);v=predict(root,e,d)
    need(fingerprint(v)==e['development_probe_sha256'],'fresh-process probability replay mismatch '+task)
    verify_entry(root,e)
    putj(p['qc']/'Replay'/f'{task}.json',{'task':task,'status':'PASS','manifest_sha256':sha(p['manifest']),'development_probe_sha256':fingerprint(v)})

def audit(root,rid):
    p,m=verified_manifest(root,rid);need(not p['audit'].exists(),'audit already sealed')
    for t in TASKS:
        a=p['qc']/'Replay'/f'{t}.json'
        if not a.exists():launch(root,rid,'audit-worker',t)
        q=readj(a);need(q['status']=='PASS' and q['task']==t and q['manifest_sha256']==sha(p['manifest']),'stale replay record')
    putj(p['audit'],{'status':'PASS_FRESH_PROCESS_RELOAD_NOT_RETRAIN','run_id':rid,'manifest_sha256':sha(p['manifest']),'records':{t:sha(p['qc']/'Replay'/f'{t}.json') for t in TASKS},'n_pass':len(TASKS),'grade':GRADE})
    print('[AUDIT_PASS]',len(TASKS))

def freeze(root,rid):
    p,m=verified_manifest(root,rid);a=readj(p['audit']);need(a['status']=='PASS_FRESH_PROCESS_RELOAD_NOT_RETRAIN' and a['n_pass']==30 and a['manifest_sha256']==sha(p['manifest']),'audit gate closed')
    for t,h in a['records'].items():need(sha(p['qc']/'Replay'/f'{t}.json')==h,'audit record drift')
    print('\n'.join(LIMITS))
    if input('Freeze all 30 post-hoc model cells? Type yes: ').strip()!='yes':return
    putj(p['freeze'],{'status':'STAGE38D_SCIENTIFIC_FREEZE_WITH_LIMITS','decision':'yes','run_id':rid,'manifest_sha256':sha(p['manifest']),'audit_sha256':sha(p['audit']),'code_sha256':sha(__file__),'grade':GRADE,'time_utc':utc()});print('[FROZEN]',rid)

def verify(root,rid):
    p,m=verified_manifest(root,rid);a=readj(p['audit']);f=readj(p['freeze'])
    need(f['status']=='STAGE38D_SCIENTIFIC_FREEZE_WITH_LIMITS' and f['decision']=='yes' and f['manifest_sha256']==sha(p['manifest']) and f['audit_sha256']==sha(p['audit']) and f['code_sha256']==sha(__file__),'scientific freeze invalid')
    need(a['n_pass']==30 and a['manifest_sha256']==sha(p['manifest']) and set(a['records'])==set(TASKS),'audit coverage invalid')
    for t,h in a['records'].items():need(sha(p['qc']/'Replay'/f'{t}.json')==h,'audit record drift')
    return p,m

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',type=Path,default=Path.cwd());ap.add_argument('--mode',choices=['inspect','prepare','approve','run','worker','audit','audit-worker','freeze','verify','selftest'],default='inspect');ap.add_argument('--run-id');ap.add_argument('--task');a=ap.parse_args();root=a.root.resolve()
    if a.mode=='selftest':
        assert len(TASKS)==30 and len(set(TASKS))==30 and sum(candidate(t) is not None for t in TASKS)==18
        assert all(set(x).issubset(y) for x,y in zip(SETS.values(),list(SETS.values())[1:]));print('Stage38D structural selftest PASS (no real models/data read)');return
    if a.mode=='inspect':
        snap=plan_snapshot(root);print('[SOURCE_SCHEMA_PASS_NO_TARGET_READ]');print('ENV',snap['environment'])
        for t in TASKS:
            old=parent_assets(root,t) if candidate(t) else None
            print(t,'SIGNED_CANDIDATE_ASSETS_PASS' if old else 'NEW_FIXED_FIT',candidate(t) or '')
        return
    if a.mode=='prepare':prepare(root);return
    need(a.run_id,'--run-id required')
    if a.mode in ('worker','audit-worker'):
        need(a.task in TASKS,'--task required');(worker if a.mode=='worker' else audit_worker)(root,a.run_id,a.task);return
    {'approve':approve,'run':run,'audit':audit,'freeze':freeze,'verify':verify}[a.mode](root,a.run_id)
    if a.mode=='verify':print('[VERIFIED_STAGE38D_FREEZE]',a.run_id)
if __name__=='__main__':main()
