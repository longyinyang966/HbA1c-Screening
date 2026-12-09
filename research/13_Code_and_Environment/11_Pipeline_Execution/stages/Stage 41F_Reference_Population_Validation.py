#!/usr/bin/env python3
"""Stage41F-1b supplementary reference threshold protocol. No fitting or updating.
Two explicitly separated phases: derive candidate from development scores only;
then evaluate exactly that immutable candidate on frozen temporal cohorts.
"""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, math, re, shutil, sys, tempfile, zipfile, traceback, csv
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal
import numpy as np
import pandas as pd
sys.dont_write_bytecode=True
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution'); STAGES=PIPE/'stages'; SUPPORT=PIPE/'stage_support/Stage41'; QC=Path('14_Quality_Control_and_Audit/Stage41'); STATS=Path('07_Statistical_Results/Stage41')
S10='Stage10_20261116T083038_296643Z'; S09='Stage09_20261116T080947_596931Z'; S17='Stage17_20261117T114840580832Z'; S24='Stage24_20261118T121245_246704Z'
Y='Y_HbA1c_ge_5p7_candidate'; KEYS=['period','participant_id']; FEATURES=['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker']
DEV={'US':('NHANES',8202,{'2011_2012':3942,'2013_2014':4260},'648bbf03f33454a4f4c8f6b448e59e80368c40841a00166032e028df0c2094db'), 'KR':('KNHANES',8243,{'2022':3874,'2023':4369},'b9c291f56d75112c8f64208fab4d7156db5e8f53960bbdaada14dba7645c6955')}
TARGET_N={'KR2024':4369,'US2015_2016':3993,'US2017_Mar2020':5887,'US2021_2023':4572}
PROTOCOL={'stage':'41F-1b','status':'SUPPLEMENTARY_POST_HOC_PROTOCOL_BEFORE_THIS_THRESHOLD_ANALYSIS','endpoint':'Concurrent measured HbA1c >=5.7%; not incident diabetes','reference':'Original country-specific I10-common development cohort, evaluated using corresponding final frozen S5 model; overlaps model training; not independent reference training sample','score':'native unrounded probability from original frozen S5_US or S5_KR, no recalibration, no OOF score substitution','weights':'Stage10 development_weight = 0.5 * evaluation_weight for the two development periods in each country; no use of training-normalized weights','quantiles':'Weighted inverse empirical CDF: smallest observed score with cumulative weight >= q times total weight, q=0.60 or 0.80. No interpolation, no rounding of threshold or probability. Equal scores aggregated.','bands':'low: p < P60; middle: P60 <= p < P80; high: p >= P80. All exact ties assigned upward. Threshold collapse blocks analysis; actual coverage may differ from nominal 60/20/20.','targets':TARGET_N,'evaluation':'Four original frozen later F4 cohorts; no target data selection, refitting, recalibration, or within-target re-quantiling. Coverage conditional on F4 not entire clinical population.','uncertainty':'Conditional on fixed reference thresholds and trained models. Full-frame stratified PSU with-replacement Taylor linearization of ratios, t critical with full design df PSU minus strata; bounded Wald limits clipped to [0,1], no multiplicity inference. Empty denominator or degenerate variance: no CI; singleton full-frame stratum blocks evaluation. Independent R survey reanalysis required before publication-grade inference.','clinical_scope':'Relative ranking reference cutoffs, not guideline thresholds, diagnosis, treatment, timing, or permission to defer indicated testing. No external clinical effectiveness or public release approval.','outcome_access':'No development outcome values read in reference phase; outcomes previously available historically; no prospective/confirmatory claim. Evaluation only after separate explicit acceptance of exact reference manifest SHA.'}

def need(x,m):
    if not x:raise RuntimeError(m)
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def write(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def rel(root,p):return Path(p).resolve().relative_to(root.resolve()).as_posix()
def verify(root,p,h,bound):
    p=root/p;need(p.resolve().is_relative_to(root) and p.is_file() and not p.is_symlink(),'Missing/unsafe '+str(p));need(sha(p)==h,'Hash mismatch '+str(p));bound[rel(root,p)]=h;return p
def bind(root,p,bound):
    p=root/p;need(p.resolve().is_relative_to(root) and p.is_file() and not p.is_symlink(),'Missing/unsafe '+str(p));bound[rel(root,p)]=sha(p);return p
def module(p,name):
    spec=importlib.util.spec_from_file_location(name,p);need(spec is not None and spec.loader is not None,'Cannot import '+str(p));m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def assert_bound(root,bound):
    for p,h in list(bound.items()):verify(root,p,h,{})

def approvals(root,bound):
    p=QC/'Approvals/Stage41A_E_20261204T134911_031091Z';f=QC/'Approvals/Stage41F_Aggregate_20261204T114808_461503Z'
    for folder,name,status,scope in [(p,'Stage41AE_Human_Approval.json','APPROVED_TECHNICAL_ONLY',['41A','41B','41C','41D','41E']),(f,'Stage41F_Aggregate_Human_Approval.json','APPROVED_AGGREGATE_ONLY',['41F-1a','41F-2a'])]:
        h=load(bind(root,folder/'Approval_File_Hashes.json',bound));need(name in h,'Approval missing hash');verify(root,folder/name,h[name],bound);r=load(root/folder/name)
        need(r['status']==status and r['human_approval'] is True and r['approval_scope']==scope and all(r[k] is False for k in ('clinical_validation_completed','scientific_freeze_approved','public_release_approved')),'Approval invalid '+name)
        for n,d in h.items():verify(root,folder/n,d,bound)
        for n,d in r['evidence_sha256'].items():verify(root,n,d,bound)

def dev_files(root,bound):
    base=Path('04_Analysis_Ready_Data')/S10;mp=bind(root,base/'Stage10_Manifest.json',bound);ap=bind(root,Path('14_Quality_Control_and_Audit/Stage10/Approvals')/S10/'Stage10_Scientific_Freeze_APPROVED.json',bound);m=load(mp);a=load(ap)
    need(m['run_id']==a['run_id']==S10 and m['stage09_signed_run']==S09 and a['status']=='STAGE10_SCIENTIFIC_ANALYSIS_DATA_FREEZE_WITH_LIMITS_PASS' and a['stage10_manifest_sha256']==sha(mp) and a['output_sha256']==m['outputs'],'Stage10 signed chain invalid')
    paths={}
    for c,(country,n,periods,h) in DEV.items():
        p=base/'Development'/f'{country}_DEVELOPMENT_I10_COMMON.parquet';need(m['outputs'].get(p.as_posix())==h,'Reference file differs from historical exact reproduction '+c);paths[c]=verify(root,p,h,bound)
    return paths

def read_dev(path,c):
    _,n,periods,_=DEV[c];d=pd.read_parquet(path,columns=KEYS+FEATURES+['development_weight','evaluation_weight']);d['period']=d.period.astype(str);d['participant_id']=d.participant_id.astype('string')
    need(len(d)==n and d[KEYS].notna().all().all() and not d.duplicated(KEYS).any() and d.period.value_counts().to_dict()==periods,'Reference cohort keys/counts mismatch '+c)
    w=d.development_weight.to_numpy(float);e=d.evaluation_weight.to_numpy(float)
    need(np.isfinite(w).all() and (w>0).all() and np.isfinite(e).all() and np.allclose(w,e*.5,rtol=1e-12,atol=0),'Pooling weights mismatch '+c)
    for f in FEATURES:need(np.isfinite(pd.to_numeric(d[f],errors='coerce').to_numpy(float)).all(),'Common development predictor missing/invalid '+f)
    for f in ('I5_female','I5_current_smoker'):need(d[f].isin([0,1]).all(),'Binary feature invalid '+f)
    return d,w

def us_score(root,d,bound):
    base=Path('05_Modeling_and_Validation/02_US_Experiments')/S24;mp=bind(root,base/'Stage24_Manifest.json',bound);ap=bind(root,Path('14_Quality_Control_and_Audit/Stage24/Approvals')/S24/'Stage24_Scientific_Freeze_APPROVED.json',bound);m=load(mp);a=load(ap)
    need(m['run_id']==a['run_id']==S24 and a['decision']=='yes' and a['status']=='STAGE24_US_3_CHAMPIONS_3_BRIDGES_FULL_REFIT_AUDITED_WITH_LIMITS_PASS' and a['manifest_sha256']==sha(mp) and m['external_target_outcomes_accessed'] is False,'Stage24 approval invalid')
    code=STAGES/'Stage 24_US_Champion_Bridge_Refit_and_Transfer_Update_Freeze.py';h='9a4e6ef3f0d11100f76a045d1177dfade0cc0d562c5b2d981547120bcbfcaef2';need(a['code_sha256']==m['code_sha256']==h,'Stage24 code mismatch');p24=verify(root,code,h,bound)
    code19=STAGES/'Stage 19_US_Foldwise_Preprocessing_30_Methods_and_Eligibility.py';p19=verify(root,code19,m['source_sha256'][code19.as_posix()],bound)
    folder=base/'Models/S5_US';hashes={}
    for n,h in [('Estimator.joblib','05ae6c02452b0ec69efa6938b8c005c398e070d9eaeea553e6eeb333f7dec9a9'),('Model_Spec.json','03f885c058471e142edc9f1a716b41026faa2e0fb40c068c593daa8868b60dc4')]:
        p=folder/n;need(m['outputs_sha256'].get(p.as_posix())==h,'Stage24 output mismatch '+n);verify(root,p,h,bound);hashes[n]=h
    spec=load(root/folder/'Model_Spec.json');need(spec['features']==FEATURES and spec['method_id']=='M03','US S5 identity')
    s24=module(p24,'stage24_stage41_reference');s19=module(p19,'stage19_stage41_reference')
    return s24.predict_reload(root/folder,d[FEATURES],s19,verify_hashes=hashes)

def kr_score(root,d,bound):
    base=Path('05_Modeling_and_Validation/01_Korea_Experiments')/S17;mp=bind(root,base/'Freeze_Manifest.json',bound);m=load(mp)
    aps=list((root/'14_Quality_Control_and_Audit/Stage17/Approvals/Scientific_Freeze'/S17).glob('Stage17_Scientific_Freeze_APPROVED*.json'));need(len(aps)==1,'Unique Stage17 approval required');ap=bind(root,aps[0].relative_to(root),bound);a=load(ap)
    need(m['run_id']==a['run_id']==S17 and a['status']=='STAGE17_SCIENTIFIC_FREEZE_APPROVED_WITH_LIMITATIONS' and a['run_manifest_sha256']==sha(mp) and a['KR2024_accessed'] is False and m['KR2024_accessed'] is False and 'S5_KR' in a['frozen_champion_models'],'Stage17 approval invalid')
    p=base/'KR_Frozen_S5_S7_S10.json';verify(root,p,m['files_sha256'][p.as_posix()],bound);r=load(root/p)['frozen_winners']['S5_KR'];need(r['method_id']=='M29' and r['information_set']=='I5','KR S5 identity')
    folder=base/'Models/S5_KR';signed={n:h for n,h in m['files_sha256'].items() if n.startswith(folder.as_posix()+'/')};actual={rel(root,p) for p in (root/folder).rglob('*') if p.is_file()};need(set(signed)==actual and len(signed)>0,'KR model inventory changed')
    for n,h in signed.items():verify(root,n,h,bound)
    p13=verify(root,STAGES/'Stage 13_Korea_I5_30_Algorithm_Development.py','cab9cd8a46f1a081e8b795fdea670b1b30abd1636afdc2987802a2b3f15489a2',bound)
    # Reuse the approved Stage13->Stage12 metadata-only loader and original pickle alias, as Stage25 did.
    s13=module(p13,'stage13_stage41_reference');stage12,_,inputs=s13.upstream(root,need_data=False,do_full_audit=False)
    for p in inputs:bind(root,Path(p).relative_to(root),bound)
    need(list(stage12.SETS['I5'])==FEATURES,'KR features changed');sys.modules['stage12_frozen_for_stage17']=stage12;sys.modules[stage12.__name__]=stage12
    import joblib
    from autogluon.tabular import TabularPredictor
    # Work on a temporary verified copy; protect historical AutoGluon artifacts from runtime logging.
    with tempfile.TemporaryDirectory(prefix='stage41_kr_readonly_') as tmp:
        copy=Path(tmp)/'S5_KR';shutil.copytree(root/folder,copy)
        for p,h in signed.items():need(sha(copy/Path(p).relative_to(folder))==h,'KR temporary copy mismatch')
        tr=joblib.load(copy/'fitted_preprocessor.joblib');x=tr.transform(d[FEATURES]);est=TabularPredictor.load(str(copy/'autogluon'));v=np.asarray(est.predict_proba(x,as_multiclass=False),dtype=float)
        if v.ndim==2:need(v.shape==(len(d),2),'KR probability shape');v=v[:,1]
        return v

def weighted_cut(p,w,q):
    # Decimal(str(weight)) makes cumulative comparisons deterministic, including exact tied scores.
    need(len(p)==len(w)>0 and np.isfinite(p).all() and ((p>=0)&(p<=1)).all() and np.isfinite(w).all() and (w>0).all(),'Invalid score/weight')
    groups={}
    for x,v in zip(p,w):groups[float(x)]=groups.get(float(x),Decimal(0))+Decimal(str(float(v)))
    total=sum(groups.values(),Decimal(0));target=total*Decimal(str(q));below=Decimal(0)
    for x,v in sorted(groups.items()):
        if below+v>=target:
            need(below<target<=below+v,'CDF check');return float(x),{'weight_fraction_strictly_below':float(below/total),'weight_fraction_at_cutoff':float(v/total),'weight_fraction_at_or_below':float((below+v)/total)}
        below+=v
    raise RuntimeError('Quantile not found')

def bands(p,lo,hi):
    need(0<=lo<hi<=1,'Collapsed/invalid cutoffs');return np.where(p>=hi,'high',np.where(p>=lo,'middle','low'))

def package(out,export,prefix):
    export.mkdir(parents=True,exist_ok=True);zpath=export/(prefix+'_Evidence.zip')
    with zipfile.ZipFile(zpath,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(out.iterdir()):
            if p.is_file():z.write(p,p.name)
    print('Evidence ZIP:',zpath);return zpath

def reference(root,export):
    run='Stage41F_Reference_'+stamp();out=root/STATS/run;out.mkdir(parents=True,exist_ok=False);bound={};write(out/'Analysis_Protocol.json',PROTOCOL);shutil.copyfile(Path(__file__),out/Path(__file__).name)
    try:
        approvals(root,bound);paths=dev_files(root,bound);result={}
        for c in ('US','KR'):
            print('Reference scoring:',c,flush=True);d,w=read_dev(paths[c],c);p=np.asarray((us_score if c=='US' else kr_score)(root,d,bound),float);need(p.shape==(len(d),),'Prediction row count mismatch')
            lo,diaglo=weighted_cut(p,w,.6);hi,diaghi=weighted_cut(p,w,.8);b=bands(p,lo,hi)
            # Independent inverse-CDF check using sorted individual float weights; not the grouped Decimal implementation.
            idx=np.argsort(p,kind='stable');cs=np.cumsum(w[idx]);check=[float(p[idx[min(np.searchsorted(cs,q*cs[-1],side='left'),len(p)-1)]]) for q in (.6,.8)]
            need(check==[lo,hi],'Independent quantile computation disagrees (possible numerical boundary); manual review required')
            res={'model_id':'S5_'+c,'n':len(d),'period_counts':d.period.value_counts().to_dict(),'P60':lo,'P80':hi,'P60_cdf':diaglo,'P80_cdf':diaghi,'weight_sum':float(w.sum()),'bands':{v:{'n':int((b==v).sum()),'weighted_fraction':float(w[b==v].sum()/w.sum())} for v in ('low','middle','high')},'score_fingerprint_sha256':hashlib.sha256(np.asarray(p,dtype='<f8').tobytes()).hexdigest(),'independent_quantile_check':'PASS','development_outcome_values_read':False}
            need(abs(sum(v['weighted_fraction'] for v in res['bands'].values())-1)<1e-12,'Reference coverage closure');result[c]=res;print(c,'n=',len(d),'P60=',repr(lo),'P80=',repr(hi),flush=True)
        assert_bound(root,bound);write(out/'Reference_Thresholds_CANDIDATE.json',result)
        manifest={'stage':'41F-1b','run_id':run,'status':'REFERENCE_CANDIDATE_PASS_PENDING_REVIEW','phase':'reference_only','inputs_sha256':bound,'outputs_sha256':{p.name:sha(p) for p in out.iterdir() if p.is_file()},'target_rows_accessed':False,'clinical_validation_completed':False,'scientific_freeze_approved':False,'public_release_approved':False,'reference_is_training_overlapping':True}
        write(out/'Reference_Manifest.json',manifest);print('Stage41F-1b:',manifest['status']);print('Reference run:',run);print('Reference manifest SHA256:',sha(out/'Reference_Manifest.json'));package(out,export,run)
    except Exception as exc:
        write(out/'Failure.json',{'status':'FAIL_OR_BLOCKED','error':str(exc),'traceback':traceback.format_exc(),'target_rows_accessed':False,'input_hashes_recorded':bound});package(out,export,run);raise

# Fixed-threshold evaluation: full-frame design-based ratio inference, not iid inference.
def ratio(a,b,w,strata,psu):
    from scipy.stats import t
    a=np.asarray(a,float);b=np.asarray(b,float);w=np.asarray(w,float);den=float(np.dot(w,b));dfg=pd.DataFrame({'strata':strata,'psu':psu});sizes=dfg.drop_duplicates().groupby('strata').size();need((sizes>=2).all(),'Singleton full-frame PSU stratum; stop');df=int(sizes.sum()-len(sizes));need(df>0,'Nonpositive survey df')
    if den<=0:return {'estimate':None,'se':None,'lower95':None,'upper95':None,'df':df,'ci_status':'EMPTY_DENOMINATOR'}
    est=float(np.dot(w,a)/den);need(-1e-12<=est<=1+1e-12,'Ratio outside [0,1]');u=w*(a-est*b)/den;dfg['u']=u;g=dfg.groupby(['strata','psu'],sort=False).u.sum();variance=0.0
    for _,z in g.groupby(level=0):
        arr=z.to_numpy(float);variance+=len(arr)/(len(arr)-1)*float(np.dot(arr-arr.mean(),arr-arr.mean()))
    se=math.sqrt(max(0,variance));crit=float(t.ppf(.975,df))
    if se==0 or est==0 or est==1:return {'estimate':est,'se':se,'lower95':None,'upper95':None,'df':df,'ci_status':'DEGENERATE_OR_BOUNDARY'}
    return {'estimate':est,'se':se,'lower95':max(0,est-crit*se),'upper95':min(1,est+crit*se),'df':df,'ci_status':'CONDITIONAL_TAYLOR_WALD'}

def evaluate(root,export,run,expected):
    need(re.fullmatch(r'Stage41F_Reference_\d{8}T\d{6}_\d{6}Z',run) is not None,'Exact reference run required');base=root/STATS/run;mp=base/'Reference_Manifest.json';need(sha(mp)==expected,'Reference manifest mismatch');m=load(mp)
    need(m['run_id']==run and m['status']=='REFERENCE_CANDIDATE_PASS_PENDING_REVIEW' and m['target_rows_accessed'] is False,'Reference candidate not eligible');need(load(base/'Analysis_Protocol.json')==PROTOCOL,'Protocol changed');assert_bound(root,m['inputs_sha256'])
    for n,h in m['outputs_sha256'].items():need(Path(n).name==n and sha(base/n)==h,'Reference output changed '+n)
    need(sha(Path(__file__))==m['outputs_sha256'][Path(__file__).name],'Reference analysis code changed')
    thresholds=load(base/'Reference_Thresholds_CANDIDATE.json');need(set(thresholds)=={'US','KR'},'Threshold set invalid')
    rid='Stage41F_FixedThreshold_Evaluation_'+stamp();out=root/STATS/rid;out.mkdir(parents=True,exist_ok=False);shutil.copyfile(Path(__file__),out/Path(__file__).name)
    write(out/'Reference_Lock.json',{'reference_run':run,'reference_manifest_sha256':expected,'thresholds':thresholds,'lock_scope':'Computational fixed threshold lock only; separate explicit evaluation flag, not scientific freeze','created_utc':stamp(),'target_rows_accessed_at_lock':False})
    bound={};rows=[];design=[];opened=False
    try:
        s35path=verify(root,STAGES/'Stage 35_Risk_Stratification_and_Clinical_Utility.py','b2719b8e8bb37d30a612407030cd09e427ff3c29583a368baea0cc59247fab7c',bound);s35=module(s35path,'stage35_stage41_reference');src=s35.preflight(root,announce=False)
        # Stage35 preflight checks signed parent manifests and outputs, only schema and byte hashing.
        for v in src['parents'].values():
            for key in ('manifest','audit','freeze'):
                x=v[key];verify(root,x['path'],x['sha256'],bound)
        verify(root,s35.REPORT,s35.REPORT_HASH,bound)
        for target,n in TARGET_N.items():
            ps=src['paths'][target];c=ps['country'];lo=thresholds[c]['P60'];hi=thresholds[c]['P80'];pn='p_S5_'+c;wn='evaluation_weight_25' if c=='KR' else 'evaluation_weight'
            stage=s35.TARGETS[target][0];signed=src['source']['signed'][stage]
            pp=verify(root,Path(ps['local']),signed[ps['local']],bound);fp=verify(root,Path(ps['full']),signed[ps['full']],bound);opened=True
            d=s35.canonical_period(pd.read_csv(pp,usecols=KEYS+[Y,pn,wn,'survey_stratum_key','survey_psu_key'],dtype={k:'string' for k in KEYS+['survey_stratum_key','survey_psu_key']}),target)
            f=s35.canonical_period(pd.read_csv(fp,usecols=KEYS+['strata','psu','w','F4'],dtype={k:'string' for k in KEYS+['strata','psu']}),target)
            for z in (d,f):need(z[KEYS].notna().all().all() and not z.duplicated(KEYS).any(),'Invalid keys '+target)
            need(len(d)==n and len(f)>n and d[Y].isin([0,1]).all() and f.F4.isin([0,1]).all(),'Invalid cohort/domain '+target)
            need(np.isfinite(d[pn]).all() and d[pn].between(0,1).all() and np.isfinite(d[wn]).all() and (d[wn]>0).all(),'Invalid predictions/weights')
            need(np.isfinite(f.w).all() and (f.w>0).all() and f[['strata','psu']].notna().all().all() and not f[['strata','psu']].apply(lambda x:x.str.strip().eq('')).any().any(),'Invalid full design')
            f=f.merge(d,on=KEYS,how='left',validate='one_to_one',indicator=True);domain=f.F4.eq(1).to_numpy();need(np.array_equal(domain,f['_merge'].eq('both').to_numpy()) and domain.sum()==n,'F4 mismatch')
            x=f.loc[domain];need(np.allclose(x.w,x[wn],rtol=1e-8,atol=1e-6) and x.strata.str.strip().eq(x.survey_stratum_key.str.strip()).all() and x.psu.str.strip().eq(x.survey_psu_key.str.strip()).all(),'Survey design mismatch')
            b=np.full(len(f),'outside',dtype=object);b[domain]=bands(x[pn].to_numpy(float),lo,hi);y=f[Y].fillna(0).to_numpy(float);p=f[pn].fillna(0).to_numpy(float);w=f.w.to_numpy(float);events=domain*y
            design.append({'target':target,'n_f4':n,'full_frame_n':len(f),'strata_n':int(f.strata.nunique()),'psu_n':int(f[['strata','psu']].drop_duplicates().shape[0]),'weight_sum_f4':float(w[domain].sum())})
            for name in ('low','middle','high'):
                sel=(b==name).astype(float);defs={'coverage':(sel,domain),'observed_prevalence':(sel*y,sel),'case_capture':(sel*y,events),'mean_prediction':(sel*p,sel)}
                for metric,(num,den) in defs.items():rows.append({'target':target,'model_id':'S5_'+c,'band':name,'n_band':int(sel.sum()),'metric':metric,'P60':lo,'P80':hi,**ratio(num,den,w,f.strata.to_numpy(),f.psu.to_numpy())})
            for metric in ('coverage','case_capture'):
                vals=[r['estimate'] for r in rows if r['target']==target and r['metric']==metric];need(all(v is not None for v in vals) and abs(sum(vals)-1)<1e-10,'Ratio closure '+target+' '+metric)
        assert_bound(root,bound);assert_bound(root,m['inputs_sha256']);need(sha(mp)==expected,'Reference manifest changed mid-run')
        with (out/'Fixed_Threshold_Results.csv').open('x',newline='',encoding='utf-8') as f:wr=csv.DictWriter(f,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
        write(out/'Survey_Design_QC.json',design);write(out/'Evaluation_Manifest.json',{'stage':'41F-1b','run_id':rid,'status':'PASS_PENDING_INDEPENDENT_REVIEW','reference_manifest_sha256':expected,'target_rows_accessed':True,'inputs_sha256':bound,'outputs_sha256':{p.name:sha(p) for p in out.iterdir() if p.is_file()},'clinical_validation_completed':False,'scientific_freeze_approved':False,'public_release_approved':False,'ci_limits':PROTOCOL['uncertainty']});print('Stage41F-1b evaluation: PASS_PENDING_INDEPENDENT_REVIEW');package(out,export,rid)
    except Exception as exc:
        write(out/'Failure.json',{'status':'FAIL_OR_BLOCKED','error':str(exc),'traceback':traceback.format_exc(),'target_rows_accessed':opened,'input_hashes_recorded':bound});package(out,export,rid);raise

def selftest():
    p=np.array([.1,.2,.2,.3,.9]);w=np.array([2.,1.,3.,2.,2.]);lo,_=weighted_cut(p,w,.6);hi,_=weighted_cut(p,w,.8);need((lo,hi)==(.2,.3),'Toy weighted CDF');need(bands(p,lo,hi).tolist()==['low','middle','middle','high','high'],'Tie rule');need(weighted_cut(p[::-1],w[::-1],.6)[0]==lo,'Permutation invariance')
    r=ratio([1,0,0,1],[1,1,1,1],[1,1,1,1],['a','a','b','b'],['1','2','1','2']);need(abs(r['estimate']-.5)<1e-12 and abs(r['se']-math.sqrt(.125))<1e-12 and r['df']==2,'Toy survey ratio')
    r=ratio([1,0,0,0],[1,1,0,0],[1,1,1,1],['a','a','b','b'],['1','2','1','2']);need(abs(r['estimate']-.5)<1e-12 and abs(r['se']-.5)<1e-12,'Toy zero domain contribution')
    print('Synthetic numerical selftest: PASS')

def main():
    p=argparse.ArgumentParser();p.add_argument('--project-root',type=Path);p.add_argument('--mode',choices=['selftest','reference','evaluate'],required=True);p.add_argument('--export-dir',type=Path,default=Path.home()/'Downloads');p.add_argument('--reference-run');p.add_argument('--reference-manifest-sha');p.add_argument('--accept-fixed-reference',action='store_true');a=p.parse_args()
    if a.mode=='selftest':selftest();return
    need(a.project_root is not None,'Project root required');root=a.project_root.resolve();need((root/STAGES/Path(__file__).name).resolve()==Path(__file__).resolve(),'Run only installed canonical stage entry');selftest()
    if a.mode=='reference':reference(root,a.export_dir)
    else:
        need(a.accept_fixed_reference and a.reference_run and a.reference_manifest_sha and re.fullmatch('[a-f0-9]{64}',a.reference_manifest_sha),'Explicit reference lock acceptance required');evaluate(root,a.export_dir,a.reference_run,a.reference_manifest_sha)
if __name__=='__main__':main()
