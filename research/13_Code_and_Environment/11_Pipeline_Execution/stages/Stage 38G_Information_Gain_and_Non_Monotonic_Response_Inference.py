#!/usr/bin/env python3
"""Stage38G: post-hoc design-based paired inference conditional on frozen fits."""
from __future__ import annotations
import argparse, importlib.util, sys, re, shutil, tempfile, subprocess, itertools, os
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from scipy.stats import t as student

HERE=Path(__file__).resolve()
FP=HERE.with_name('Stage 38F_Five_Level_Bidirectional_Transportability.py')
sp=importlib.util.spec_from_file_location('hb38g_f',FP); F=importlib.util.module_from_spec(sp);sys.modules[sp.name]=F;sp.loader.exec_module(F)
E,D=F.E,F.D
LEVELS=['I3','I5','I7','I9','I10']; METHODS=['M03','M24','M29']; ROLES=['local','cross']; CAPS=[.1,.2,.3,.4]
CELLS=list(itertools.product(ROLES,METHODS,LEVELS)); IDX={k:i for i,k in enumerate(CELLS)}
GRADE='POST_HOC_EXPLORATORY_CONDITIONAL_ON_FROZEN_MODELS'
POLICY=[
 'Previously observed target results: all inference exploratory, no reopening original confirmatory gate.',
 'Four separate signed FULL positive-weight survey designs; F4 domain only; stratified first-stage PSU with replacement Taylor covariance and full-frame df = PSUs minus strata; singleton full strata block. No FPC assumed, consistent with Stage32.',
 'Brier and DCA paired Taylor contrasts; AUROC and exact fractional weighted Top-K paired stratified delete-one PSU JKn, recomputing rank cutoff in every replicate; full-estimate-centered MSE variance. JKn intervals are approximate for nonlinear rank statistics, especially with ties. No model retraining or training-sample uncertainty.',
 'All adjacent comparisons, cross minus local, algorithm gain interactions and cross minus local gain interactions within each target; no pooled independent-period assumption. Gain = earlier Brier minus later Brier, higher-is-better metrics reverse sign. DCA contrasts and cell estimates use nominal CI only; no multiplicity-adjusted intervals.',
 'Rebound intersection-union test: both preceding Brier increase and following Brier decrease required, one-sided max(p1,p2); all 72 triples, not only observed patterns. Holm across each named metric/contrast family over four targets, rebound separate 72 tests. No global FWER claim across families.',
 'Brier decomposition uses fixed probability bins [0,.1,...,1], exact residual for within-bin variation; no claim that grouped reliability is exact calibration error or causal mechanism.',
 'AutoGluon backend and realised ensemble composition, cross-country harmonisation and training weights remain limitations. Source contrast changes fitted models and source populations, not a causal country effect.',
 'No target tuning, no participant-level output/export. R survey independent check of Brier estimates/covariance in audit; nonlinear replicate calculations replayed with same code, not independently validated by R.',
 'AutoGluon saved model artifact inventory is descriptive, not proof of identical candidate search or actual ensemble weights.',
 'All results conditional on original common I10 F4 domain and frozen fits; no equivalence/noninferiority or clinically important minimum difference established.'
]
QC=Path('14_Quality_Control_and_Audit/Stage38G'); RESULT=Path('07_Statistical_Results/Stage38G')
def need(ok,msg):
    if not bool(ok):raise RuntimeError('STAGE38G_STOP: '+str(msg))
def paths(root,rid):
    need(re.fullmatch(r'Stage38G_\d{8}T\d{6}_\d{6}Z',rid or ''),'invalid run id')
    q=root/QC/rid;r=root/RESULT/rid
    return dict(q=q,r=r,plan=q/'Inference_Contract.json',approval=q/'Inference_APPROVED.json',manifest=r/'Result_Manifest.json',audit=q/'Inference_Audit.json',freeze=q/'Scientific_Freeze_APPROVED.json')
def r_runtime():
    exe=shutil.which('Rscript');need(exe is not None,'Rscript not found; existing Stage38 R environment required')
    cp=subprocess.run([exe,'--vanilla','-e','cat(R.version.string,"|",as.character(packageVersion("survey")))'],capture_output=True,text=True)
    need(cp.returncode==0,'R survey package not available: '+cp.stderr[-500:]);return cp.stdout.strip()
def snap(root,frid):
    F.verify(root,frid);fp=F.paths(root,frid);fl=D.readj(fp['plan']);erid=fl['e_run_id'];ep=E.paths(root,erid);el=D.readj(ep['plan'])
    need(el['target_sources']==fl['target_sources'] and el['d_run_id']==fl['d_run_id'],'E/F source mismatch')
    for target,items in el['target_sources'].items():
        obj=items['full'];f=D.pinned(root,(obj['path'],obj['sha256']));h=set(pd.read_csv(f,nrows=0).columns)
        need({'participant_id','strata','psu','w','F4','y'}.issubset(h) and ('period' in h or target=='US2021_2023'),'signed full-frame header mismatch '+target)
    return dict(f_run_id=frid,e_run_id=erid,d_run_id=fl['d_run_id'],f_freeze_sha256=D.sha(fp['freeze']),e_freeze_sha256=D.sha(ep['freeze']),f_manifest_sha256=D.sha(fp['manifest']),e_manifest_sha256=D.sha(ep['manifest']),code_sha256=D.sha(HERE),environment=D.env_versions(),r_environment=r_runtime(),full={k:v['full'] for k,v in el['target_sources'].items()},policy=POLICY,grade=GRADE)
def checked(root,rid,approved=True):
    p=paths(root,rid);pl=D.readj(p['plan']);need(pl['run_id']==rid and pl['stage']=='Stage38G','plan identity')
    need(all(pl.get(k)==v for k,v in snap(root,pl['f_run_id']).items()),'source or contract drift')
    if approved:
        a=D.readj(p['approval']);need(a.get('run_id')==rid and a.get('decision')=='yes' and a.get('plan_sha256')==D.sha(p['plan']),'approval mismatch')
    return p,pl

def holm(p):
    a=np.asarray(p,float);out=np.full(len(a),np.nan);ix=np.flatnonzero(np.isfinite(a));ix=ix[np.argsort(a[ix],kind='stable')]
    # Count all planned tests, including non-estimable tests (conservative).
    if len(ix):out[ix]=np.minimum(1,np.maximum.accumulate((len(a)-np.arange(len(ix)))*a[ix]))
    return out

def load_target(root,pl,target):
    ep=E.paths(root,pl['e_run_id']);fp=F.paths(root,pl['f_run_id']);cols=D.KEYS+[D.Y,'w_eval','survey_stratum_key','survey_psu_key']; probs=[f'p_{m}_{i}' for m in METHODS for i in LEVELS]
    frames=[pd.read_parquet(p['private']/'F4_Paired'/f'{target}.parquet',columns=cols+probs).sort_values(D.KEYS).reset_index(drop=True) for p in [ep,fp]]
    a,b=frames;pd.testing.assert_frame_equal(a[cols],b[cols],check_exact=True,check_dtype=False)
    fullobj=pl['full'][target];path=D.pinned(root,(fullobj['path'],fullobj['sha256']));header=pd.read_csv(path,nrows=0).columns
    fullcols=['participant_id','strata','psu','w','F4','y'];need(set(fullcols).issubset(header),'full frame lacks required columns '+target)
    if 'period' in header:fullcols+=['period']
    else:need(target=='US2021_2023','unexpected missing period')
    full=pd.read_csv(path,usecols=fullcols,dtype={'period':'string','participant_id':'string','strata':'string','psu':'string'})
    if 'period' not in full:full['period']=target
    full=E.keys(full,target,D.mod(root,'s35'));full=full.reset_index(drop=True)
    for c in ['strata','psu']:full[c]=full[c].str.strip();need(full[c].notna().all() and full[c].str.len().gt(0).all(),'invalid full design codes')
    full['w']=pd.to_numeric(full.w,errors='raise');full['F4']=pd.to_numeric(full.F4,errors='raise');need(np.isfinite(full.w).all() and full.w.gt(0).all() and full.F4.isin([0,1]).all(),'invalid full design weights/domain')
    mask=full.F4.eq(1);need(mask.sum()==len(a)==E.TARGETS[target][1] and (~mask).any(),'F4 size mismatch')
    pos=pd.MultiIndex.from_frame(full[D.KEYS]).get_indexer(pd.MultiIndex.from_frame(a[D.KEYS]));need((pos>=0).all() and full.F4.iloc[pos].eq(1).all(),'F4 key mismatch')
    f=full.iloc[pos];y=a[D.Y].to_numpy(float);w=f.w.to_numpy(float);need(set(y)=={0.,1.} and np.array_equal(y,pd.to_numeric(f.y).to_numpy(float)),'full outcome mismatch')
    need(np.allclose(w,a.w_eval,rtol=1e-8,atol=1e-6),'full weight mismatch')
    for c,d in [('strata','survey_stratum_key'),('psu','survey_psu_key')]:need(np.array_equal(f[c].astype(str).to_numpy(),a[d].astype(str).str.strip().to_numpy()),'full design code mismatch '+c)
    P=np.column_stack([x[probs].to_numpy(float) for x in frames]);need(P.shape==(len(y),30) and np.isfinite(P).all() and ((P>=0)&(P<=1)).all(),'invalid probabilities')
    return full,pos,y,w,P

class Design:
    def __init__(self,full,pos,w):
        groups=pd.MultiIndex.from_frame(full[['strata','psu']]);gi,uni=pd.factorize(groups,sort=True);self.groups=gi[pos];self.n=len(uni);self.w=w
        strata=np.array(uni.get_level_values(0));self.blocks=[np.flatnonzero(strata==s) for s in np.unique(strata)];need(len(self.blocks)>=2 and min(map(len,self.blocks))>=2,'singleton FULL stratum; do not silently adjust')
        self.df=self.n-len(self.blocks);need(self.df>=2,'insufficient design df')
    def taylor(self,X):
        X=np.asarray(X,float);need(X.ndim==2 and X.shape[0]==len(self.w) and np.isfinite(X).all(),'invalid Taylor input')
        w=self.w;est=w@X/w.sum();U=np.zeros((self.n,X.shape[1]));np.add.at(U,self.groups,(X-est)*w[:,None]/w.sum());V=np.zeros((X.shape[1],X.shape[1]))
        for ix in self.blocks:
            a=U[ix]-U[ix].mean(axis=0);V+=len(ix)/(len(ix)-1)*(a.T@a)
        return est,V
    def replicate_weights(self):
        for ix in self.blocks:
            m=len(ix);inside=np.isin(self.groups,ix)
            for j in ix:
                w=self.w.copy();w[inside]*=m/(m-1);w[self.groups==j]=0;yield w,(m-1)/m

def rank_cache(P):
    result=[]
    for p in P.T:
        order=np.argsort(-p,kind='stable');x=p[order];starts=np.r_[0,np.flatnonzero(x[1:]!=x[:-1])+1];result.append((order,starts))
    return result

def rank_metrics(cache,y,w):
    # Exact weighted tied-score groups; zero replicate group weights allowed.
    out=np.empty((5,len(cache)));tot=w.sum();pos=w@y;neg=tot-pos;need(pos>0 and neg>0,'replicate has no cases or controls')
    for k,(order,starts) in enumerate(cache):
        wg=np.add.reduceat(w[order],starts);pg=np.add.reduceat((w*y)[order],starts);ng=wg-pg
        out[0,k]=np.dot(pg,neg-np.cumsum(ng)+.5*ng)/(pos*neg)
        before=np.r_[0,np.cumsum(wg)[:-1]]
        for j,q in enumerate(CAPS,1):
            part=np.divide(np.clip(q*tot-before,0,wg),wg,out=np.zeros_like(wg),where=wg>0);out[j,k]=part@pg/pos
    return out

def rank_cov(des,y,P):
    cache=rank_cache(P);est=rank_metrics(cache,y,des.w);cov=np.zeros((5,30,30))
    for w,scale in des.replicate_weights():
        delta=rank_metrics(cache,y,w)-est;cov+=scale*np.einsum('ij,ik->ijk',delta,delta)
    return est,cov

def contrasts():
    def unit(r,m,i):
        v=np.zeros(30);v[IDX[r,m,i]]=1;return v
    def gain(r,m,i,j):return unit(r,m,i)-unit(r,m,j)
    out=[]
    def add(fam,label,v):out.append((fam,label,v))
    for r,m in itertools.product(ROLES,METHODS):
        for i,j in zip(LEVELS,LEVELS[1:]):add('adjacent',f'{r}:{m}:{i}->{j}',gain(r,m,i,j))
    for m,i in itertools.product(METHODS,LEVELS):add('cross_minus_local',f'{m}:{i}',unit('cross',m,i)-unit('local',m,i))
    for r,(m,n),(i,j) in itertools.product(ROLES,itertools.combinations(METHODS,2),zip(LEVELS,LEVELS[1:])):add('algorithm_gain_interaction',f'{r}:{m}-{n}:{i}->{j}',gain(r,m,i,j)-gain(r,n,i,j))
    for m,(i,j) in itertools.product(METHODS,zip(LEVELS,LEVELS[1:])):add('cross_minus_local_gain',f'{m}:{i}->{j}',gain('cross',m,i,j)-gain('local',m,i,j))
    need(len(out)==75,'contrast count');return out

def stats(est,cov,v,df):
    x=float(v@est);var=float(v@cov@v);need(var>=-1e-13,'negative variance');se=np.sqrt(max(0,var));crit=student.ppf(.975,df)
    p=2*student.sf(abs(x/se),df) if se>0 else np.nan
    return dict(estimate=x,se=se,df=df,lower95=x-crit*se,upper95=x+crit*se,p=p,status='ESTIMABLE' if se>0 else 'ZERO_VARIANCE_NO_P')

def decomp(y,p,w):
    w=w/w.sum();mu=w@y;bs=w@((y-p)**2);unc=mu*(1-mu);rel=res=0.;g=np.minimum((p*10).astype(int),9)
    for k in range(10):
        ix=g==k;s=w[ix].sum()
        if s>0:
            a=w[ix]@p[ix]/s;b=w[ix]@y[ix]/s;rel+=s*(a-b)**2;res+=s*(b-mu)**2
    return dict(brier=bs,uncertainty=unc,grouped_reliability=rel,grouped_resolution=res,within_bin_residual=bs-(unc-res+rel))

R_CODE='''args <- commandArgs(TRUE)
options(survey.lonely.psu="fail",survey.adjust.domain.lonely=FALSE,digits=17)
suppressPackageStartupMessages(library(survey))
z <- read.csv(args[1],check.names=FALSE,colClasses=c(strata="character",psu="character"))
d <- svydesign(ids=~psu,strata=~strata,weights=~w,nest=TRUE,data=z)
fit <- svymean(as.formula(paste("~ F4 +",paste(paste0("L",0:29),collapse="+"))),d)
a <- as.numeric(coef(fit)); e <- a[-1]/a[1]
J <- cbind(-e/a[1],diag(30)/a[1]); V <- J %*% vcov(fit) %*% t(J)
write.table(cbind(e,V),args[2],sep=",",row.names=FALSE,col.names=FALSE)
cat(degf(d),"\\n")
'''
def r_check(full,pos,L,est,cov,df):
    exe=shutil.which('Rscript');need(exe is not None,'Rscript required for independent Brier audit')
    with tempfile.TemporaryDirectory(prefix='stage38g_private_') as tmp:
        p=Path(tmp);z=full[['strata','psu','w','F4']].copy();x=np.zeros((len(full),30));x[pos]=L
        z=pd.concat([z,pd.DataFrame(x,columns=[f'L{i}' for i in range(30)])],axis=1);z.to_csv(p/'input.csv',index=False);(p/'input.csv').chmod(0o600)
        (p/'check.R').write_text(R_CODE);cp=subprocess.run([exe,'--vanilla',str(p/'check.R'),str(p/'input.csv'),str(p/'out.csv')],capture_output=True,text=True)
        need(cp.returncode==0,'R survey audit failed (check local R/survey installation): '+cp.stderr[-500:]);need(int(cp.stdout.strip().splitlines()[-1])==df,'R full design df mismatch')
        a=np.loadtxt(p/'out.csv',delimiter=',');need(a.shape==(30,31) and np.allclose(a[:,0],est,atol=1e-10,rtol=1e-8) and np.allclose(a[:,1:],cov,atol=1e-11,rtol=1e-6),'R independent Brier mean/covariance mismatch')

def backend_inventory(root,pl):
    dp=D.paths(root,pl['d_run_id']);m=D.readj(dp['manifest']);rows=[]
    for e in m['entries']:
        if '_M29_' not in e['task']:continue
        names=sorted({x.group(1) for k in e['files'] if (x:=re.search(r'/autogluon/models/([^/]+)/model\.pkl$',k))})
        # Saved model files, not an assertion about training attempts or ensemble membership.
        need(names,'cannot identify saved AutoGluon model artifacts '+e['task'])
        rows.append(dict(task=e['task'],action=e['action'],family=e['family'],saved_model_count=len(names),saved_model_names=';'.join(names),fastai_artifact_present=any('fastai' in x.lower() for x in names),scope='SAVED_ARTIFACTS_ONLY_NOT_ENSEMBLE_MEMBERSHIP_OR_TRAINING_ATTEMPTS'))
    need(len(rows)==10,'M29 inventory incomplete');return pd.DataFrame(rows)

def calculate(root,pl,independent=False):
    ep=E.paths(root,pl['e_run_id']);fp=F.paths(root,pl['f_run_id']);refs=[]
    for r,p,n in [('local',ep,'Local_Five_Level_Performance.csv'),('cross',fp,'Cross_National_Five_Level_Performance.csv')]:refs.append(pd.read_csv(p['result']/n).assign(role=r))
    ref=pd.concat(refs).set_index(['target','role','algorithm','information_set']);need(len(ref)==120 and ref.index.is_unique,'bad frozen aggregate matrix')
    rows=[];reb=[];dec=[];quality=[];dca=[];summary=[]
    for target in E.TARGETS:
        full,pos,y,w,P=load_target(root,pl,target);des=Design(full,pos,w);L=(P-y[:,None])**2;be,bc=des.taylor(L);re,rc=rank_cov(des,y,P)
        if independent:r_check(full,pos,L,be,bc,des.df)
        for j,(role,m,i) in enumerate(CELLS):
            rr=ref.loc[(target,role,m,i)];need(np.allclose([be[j],re[0,j],re[2,j]],[rr.brier,rr.auroc,rr.capture_at_20],atol=2e-8,rtol=0),'frozen metric point discrepancy '+target+' '+str((role,m,i)))
            ids=dict(target=target,role=role,algorithm=m,information_set=i,grade=GRADE)
            dec.append({**ids,**decomp(y,P[:,j],w),**{k:rr[k] for k in ['calibration_in_large_intercept','joint_calibration_intercept','calibration_slope','calibration_status','mean_prediction','weighted_prevalence']}})
            for name,e,c in [('brier',be,bc),('auroc',re[0],rc[0])]+[(f'capture_{int(q*100)}',re[k+1],rc[k+1]) for k,q in enumerate(CAPS)]:
                v=np.eye(30)[j];s=stats(e,c,v,des.df);s.pop('p');summary.append({**ids,'metric':name,**s})
        metrics=[('brier',be,bc),('auroc',re[0],rc[0])]+[(f'capture_{int(q*100)}',re[k+1],rc[k+1]) for k,q in enumerate(CAPS)]
        for name,e,c in metrics:
            for fam,label,v in contrasts():
                if name!='brier' and fam!='cross_minus_local':v=-v
                rows.append(dict(target=target,metric=name,family=fam,contrast=label,grade=GRADE,**stats(e,c,v,des.df)))
        for r,m in itertools.product(ROLES,METHODS):
            for i,j,k in zip(LEVELS,LEVELS[1:],LEVELS[2:]):
                v=np.eye(30)[IDX[r,m,j]]-np.eye(30)[IDX[r,m,i]];u=np.eye(30)[IDX[r,m,j]]-np.eye(30)[IDX[r,m,k]];a=stats(be,bc,v,des.df);b=stats(be,bc,u,des.df)
                p1=student.sf(a['estimate']/a['se'],des.df) if a['se']>0 else np.nan;p2=student.sf(b['estimate']/b['se'],des.df) if b['se']>0 else np.nan
                reb.append(dict(target=target,role=r,algorithm=m,triple=f'{i}->{j}->{k}',worsening=a['estimate'],worsening_se=a['se'],recovery=b['estimate'],recovery_se=b['se'],p_worsening=p1,p_recovery=p2,p_joint=max(p1,p2) if np.isfinite([p1,p2]).all() else np.nan,point_rebound=a['estimate']>0 and b['estimate']>0,df=des.df,grade=GRADE))
        for h in E.THRESHOLDS:
            X=(P>=h)*(y[:,None]-(1-y[:,None])*h/(1-h));ee,cc=des.taylor(X)
            for fam,label,v in contrasts():
                if fam not in ['adjacent','cross_minus_local']:continue
                s=stats(ee,cc,-v if fam=='adjacent' else v,des.df);s.pop('p');dca.append(dict(target=target,threshold=h,family=fam,contrast=label,grade=GRADE,**s))
        quality.append(dict(target=target,full_n=len(full),F4_n=len(y),full_strata=len(des.blocks),full_psus=des.n,df=des.df,full_weight_sha256=pl['full'][target]['sha256']))
        print('[TARGET_PASS]',target,'full_n',len(full),'F4_n',len(y),'df',des.df,flush=True)
    a=pd.DataFrame(rows);a['p_holm']=a.groupby(['metric','family'],sort=False).p.transform(holm);b=pd.DataFrame(reb);b['p_holm']=holm(b.p_joint);need(len(a)==1800 and len(b)==72 and len(dec)==120 and len(summary)==720 and len(dca)==2496,'output matrix incomplete')
    return {'Paired_Contrasts.csv':a,'Joint_Rebound.csv':b,'Brier_Decomposition_Calibration.csv':pd.DataFrame(dec),'Cell_Estimates_CI.csv':pd.DataFrame(summary),'DCA_Paired_Descriptive_CI.csv':pd.DataFrame(dca),'Full_Design_Audit.csv':pd.DataFrame(quality),'M29_Saved_Artifact_Inventory.csv':backend_inventory(root,pl)}

def csv(df):return df.to_csv(index=False,float_format='%.15g',lineterminator='\n').encode()
def verified(root,rid):
    p,pl=checked(root,rid);m=D.readj(p['manifest']);need(m['run_id']==rid and m['plan_sha256']==D.sha(p['plan']) and m['approval_sha256']==D.sha(p['approval']),'result manifest binding')
    for k,v in m['outputs'].items():D.pinned(root,(k,v))
    return p,pl,m

def selftest():
    # Full stratum B has an entire PSU outside F4; it must still count.
    full=pd.DataFrame({'strata':['a','a','a','a','b','b','b','b'],'psu':['1','1','2','2','1','1','2','2']});pos=np.array([0,1,2,3,4,5]);w=np.ones(6);y=np.array([0,1,1,0,0,1.]);p=np.array([.2,.8,.8,.3,.2,.7]);P=np.tile(p[:,None],(1,30));des=Design(full,pos,w);need(des.df==2 and des.n==4,'full df test');est,cov=des.taylor((P-y[:,None])**2);need(np.allclose(est,np.mean((y-p)**2)) and cov[0,0]>0,'Taylor test');r,rc=rank_cov(des,y,P);need(abs(r[0,0]-1)<1e-12 and np.isfinite(rc).all(),'AUC test');need(np.allclose(holm([.01,.03,.04]),[.03,.06,.06]),'Holm test');need(len(contrasts())==75,'matrix');need(abs(decomp(y,p,w)['brier']-est[0])<1e-12,'decomposition');
    from sklearn.metrics import roc_auc_score
    q=np.array([.1,.7,.7,.4,.4,.2]);ww=np.array([1.,2.,3.,4.,2.,1.]);rr=rank_metrics(rank_cache(q[:,None]),y,ww);need(abs(rr[0,0]-roc_auc_score(y,q,sample_weight=ww))<1e-12,'weighted tied AUC cross-check')
    # Top 20%: 2.6 weighted units drawn from the tied highest group, both cases.
    need(abs(rr[2,0]-2.6/(ww@y))<1e-12,'fractional weighted tie capture test');print('[STAGE38G_SYNTHETIC_SELFTEST_PASS] not real-data or R validation')

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',type=Path,default=Path.cwd());ap.add_argument('--mode',required=True,choices=['selftest','inspect','prepare','approve','run','audit','freeze','verify']);ap.add_argument('--f-run-id');ap.add_argument('--run-id');a=ap.parse_args();root=a.root.resolve()
    if a.mode=='selftest':selftest();return
    if a.mode in ['inspect','prepare']:
        s=snap(root,a.f_run_id);print('[FROZEN_SOURCE_CHAIN_PASS] 120 cells; four FULL designs pinned; no participant values parsed by Stage38G')
        print('Rscript:',shutil.which('Rscript') or 'NOT FOUND (required for audit)')
        if a.mode=='prepare':
            rid='Stage38G_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ');p=paths(root,rid);D.putj(p['plan'],dict(stage='Stage38G',run_id=rid,created_utc=D.utc(),**s));print('[PREPARED]',rid,'Plan SHA256:',D.sha(p['plan']))
        return
    rid=a.run_id
    if a.mode=='approve':
        p,pl=checked(root,rid,False);need(not p['approval'].exists(),'already approved; do not overwrite');print('\n'.join(POLICY));print('Plan SHA256:',D.sha(p['plan']));
        if input('Approve post-hoc statistical inference? Type yes: ').strip()=='yes':D.putj(p['approval'],dict(run_id=rid,decision='yes',plan_sha256=D.sha(p['plan']),time_utc=D.utc()));print('[APPROVED]',rid)
        return
    if a.mode=='run':
        p,pl=checked(root,rid);need(not p['r'].exists(),'result folder exists; preserve partial results');tables=calculate(root,pl);p['r'].mkdir(parents=True,exist_ok=False);out={}
        for n,d in tables.items():
            f=p['r']/n
            with f.open('xb') as h:h.write(csv(d))
            out[D.relative(root,f)]=D.sha(f)
        D.putj(p['manifest'],dict(run_id=rid,plan_sha256=D.sha(p['plan']),approval_sha256=D.sha(p['approval']),outputs=out,grade=GRADE));print('[STAGE38G_COMPLETE]',rid);return
    p,pl,m=verified(root,rid)
    if a.mode=='audit':
        need(not p['audit'].exists(),'audit exists');tables=calculate(root,pl,True)
        for n,d in tables.items():need((p['r']/n).read_bytes()==csv(d),'aggregate replay differs '+n)
        D.putj(p['audit'],dict(run_id=rid,status='PASS_R_BRIER_COVARIANCE_AND_SAME_CODE_REPLAY',manifest_sha256=D.sha(p['manifest']),time_utc=D.utc()));print('[AUDIT_PASS]',rid);return
    au=D.readj(p['audit']);need(au['run_id']==rid and au['status']=='PASS_R_BRIER_COVARIANCE_AND_SAME_CODE_REPLAY' and au['manifest_sha256']==D.sha(p['manifest']),'audit gate closed')
    if a.mode=='freeze':
        need(not p['freeze'].exists(),'already frozen; use verify');print('\n'.join(POLICY))
        if input('Freeze exploratory inference with limitations? Type yes: ').strip()=='yes':D.putj(p['freeze'],dict(run_id=rid,decision='yes',manifest_sha256=D.sha(p['manifest']),audit_sha256=D.sha(p['audit']),grade=GRADE,time_utc=D.utc()));print('[FROZEN]',rid)
    else:
        f=D.readj(p['freeze']);need(f['run_id']==rid and f['decision']=='yes' and f['manifest_sha256']==D.sha(p['manifest']) and f['audit_sha256']==D.sha(p['audit']),'freeze mismatch');print('[VERIFIED_STAGE38G_FREEZE]',rid)
if __name__=='__main__':main()
