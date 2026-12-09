#!/usr/bin/env python3
"""Read-only project audit. Writes aggregate evidence only to Downloads. No scientific approval."""
import hashlib, json, re, shutil, subprocess, tempfile
from pathlib import Path
from datetime import datetime
import numpy as np
import pandas as pd

ROOT = Path.home() / 'Desktop/科研/HbA1c_Information_Algorithm_Study'
ROOT = ROOT.resolve()
S = ROOT / '07_Statistical_Results'
RUN = S / 'Stage36/Stage36_20261120T083728_339142Z'
MAN = RUN / 'Stage36_Manifest.json'
SRC = ROOT / '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage38/S7_S10_Top20_Addendum/Stage38_S7_S10_Top20_Addendum.R'
OLD = S / 'Stage38/Stage38_S7_S10_Top20_Addendum/POST_HOC_SUPPORTIVE_20261121_S7_S10_Top20/S7_vs_S10_Top20_Paired_Inference.csv'
APP = S / 'Stage39/Current/Approved/Stage38_Independent_Replication.csv'
RAW_SHA = '67aee0353160e2392dc0a33bece99b90764a630c76d82415ac4639105ad9dd03'
TARGETS = ['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']
KEY = 'CONTRAST__S7_LOCAL_MINUS_S10_LOCAL__top20_capture'
KEYS = [KEY, 'CONTRAST__S7_LOCAL_MINUS_S5_LOCAL__top20_capture','CONTRAST__S10_LOCAL_MINUS_S5_LOCAL__top20_capture']
FIELDS = ['estimate','se','df','lower95','upper95','p_value','n_f4']

def need(ok,msg):
    if not ok: raise SystemExit('[STOP] '+str(msg))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''): h.update(b)
    return h.hexdigest()
def pin(p,h):
    need(p.is_file(),f'Missing {p}')
    need(sha(p)==h,f'SHA256 mismatch {p}')
def close(a,b):
    return np.allclose(np.asarray(a,dtype=float),np.asarray(b,dtype=float),rtol=1e-8,atol=1e-10,equal_nan=False)

need(ROOT.is_dir(),'Project directory missing')
need(shutil.which('Rscript') is not None,'Rscript not found on PATH')
pin(MAN,'49bfa03e25ebac0752dfaa1f20b84d5e386ba1e40e87b12b3aad176b64183538')
pin(SRC,'13643c52eae149579fd0e7adb4af95249248fa8fdfa467f1b0559ccb087a7d9d')
pin(OLD,'bdc8f9d784015893be04fb2b79251b2607889bff3cca25ad13b5f7f0a90eb2b3')
pin(APP,'1dba3c5d976900308a1b51d759387e64a910661a8a9462dc7ddac3a38c77a155')
manifest=json.loads(MAN.read_text())
frames={t:RUN/f'{t}_Stage36_Full_Design_For_R.csv.gz' for t in TARGETS}
for t,p in frames.items(): pin(p,manifest['outputs_sha256'][str(p.relative_to(ROOT))])
print('[PIN_PASS] R source, historical contrast, approved reference, all four Stage36 frames',flush=True)
# Find the exact raw lab asset, not a similarly named file or an inferred weight rule.
candidates=[p for p in ROOT.rglob('*') if p.is_file() and ('ghb' in p.name.lower() or p.suffix.lower() in ('.xpt','.sas7bdat'))]
matches=[p for p in candidates if sha(p)==RAW_SHA]
need(matches,'No raw lab file matching the approved SHA256. Locate the exact raw lab asset; do not guess weights.')
rawpath=sorted(matches)[0]
if rawpath.suffix.lower() in ('.xpt','.sas7bdat'):
    raw=pd.read_sas(rawpath,format='xport' if rawpath.suffix.lower()=='.xpt' else 'sas7bdat',encoding='utf-8')
elif rawpath.name.lower().endswith(('.csv','.csv.gz')): raw=pd.read_csv(rawpath)
elif rawpath.suffix.lower()=='.parquet': raw=pd.read_parquet(rawpath)
else: raise SystemExit('[STOP] Exact raw asset found but file format not supported: '+str(rawpath))
raw.columns=raw.columns.str.upper()
need({'SEQN','WTPH2YR'}<=set(raw.columns),'Missing SEQN/WTPH2YR')
seq=pd.to_numeric(raw.SEQN,errors='raise')
need(seq.notna().all() and (seq==seq.round()).all() and not seq.duplicated().any(),'Invalid raw SEQN')
rw=pd.to_numeric(raw.WTPH2YR,errors='raise'); need(rw.notna().all() and np.isfinite(rw).all() and (rw>=0).all(),'Invalid raw weights')
# Apply the exact previously verified Stage38G raw weight classification.
zero=(rw==0)|np.isclose(rw,5.397605346934028e-79,atol=0,rtol=1e-12)
positive=rw.between(4391.822,241729)
need((len(raw),int(positive.sum()),int(zero.sum()))==(7199,6750,449) and (positive|zero).all(),'Raw weight classification differs from the approved 7199/6750/449 contract')
weights=pd.Series(rw.to_numpy(),index=seq.astype('int64'))
mask=pd.Series(positive.to_numpy(),index=seq.astype('int64'))
d=pd.read_csv(frames[TARGETS[-1]],dtype={'participant_id':str,'strata':str,'psu':str},low_memory=False)
ids=d.participant_id.astype(str)
need(not ids.duplicated().any(),'Duplicate participant IDs')
# The trailing numerical SEQN mapping is accepted only after a complete bijection and weight validation.
ex=ids.str.extract(r'(\d+)$',expand=False)
need(ex.notna().all(),'Cannot map participant_id to SEQN')
ix=ex.astype('int64')
need(len(d)==7199 and not ix.duplicated().any() and set(ix)==set(weights.index),'Stage36 and raw lab membership differ')
keep=mask.reindex(ix).to_numpy(dtype=bool); validw=weights.reindex(ix).to_numpy(dtype=float)
f4=d.F4.eq(1).to_numpy(); w=pd.to_numeric(d.w,errors='raise').to_numpy()
need(f4.sum()==4572 and keep.sum()==6750 and not (f4 & ~keep).any(),'F4/positive frame mismatch')
need(close(w[keep],validw[keep]),'Retained weights do not match approved raw lab weights')
need(close(w[f4],validw[f4]),'F4 weights changed')
need(set(zip(d.strata,d.psu))==set(zip(d.loc[keep,'strata'],d.loc[keep,'psu'])),'PSU membership changed')
need(d.loc[keep,'strata'].nunique()==15 and d.loc[keep,['strata','psu']].drop_duplicates().shape[0]==30,'Design dimension mismatch')
print('[FRAME_PASS] 7199 -> 6750; F4 4572; 15 strata; 30 PSUs; unchanged retained weights',flush=True)
# Use exact verified fractional selection and original design/CI functions, not a new estimator.
source_lines=SRC.read_text().splitlines()
functions='\n'.join(source_lines[40:56]+source_lines[59:83])
R= r'''
suppressPackageStartupMessages(library(survey))
options(survey.lonely.psu='fail', survey.replicates.mse=TRUE)
args<-commandArgs(trailingOnly=TRUE)
''' + '\n'+functions+r'''
map<-read.delim(args[1],stringsAsFactors=FALSE,check.names=FALSE)
keep<-scan(args[2],what=integer(),quiet=TRUE)
read_frame<-function(path){
  con<-gzfile(path,'rt'); on.exit(close(con))
  read.csv(con,stringsAsFactors=FALSE,check.names=FALSE,colClasses=c(participant_id='character',strata='character',psu='character'))
}
res<-list(); ages<-list()
for(i in seq_len(nrow(map))){
  target<-map$target[i]; version<-map$version[i]; d<-read_frame(map$path[i])
  if(version=='corrected') d<-d[keep,,drop=FALSE]
  country<-if(target=='KR2024')'KR'else'US'
  scores<-paste0('p_S',c(5,7,10),'_',country)
  require_columns(d,c('Y_HbA1c_ge_5p7_candidate',scores,'subgroup_age'),target)
  d$Y<-as.numeric(d$Y_HbA1c_ge_5p7_candidate)
  info<-check_design(d,target)
  if(info$n_full!=map$n_full[i] || info$n_f4!=map$n_f4[i] || info$df!=map$df[i]) stop('Design count discrepancy')
  if(any(!is.na(d$Y[d$F4==0])))stop('Non-F4 outcomes present')
  for(sc in scores)if(any(!is.na(d[[sc]][d$F4==0])))stop('Non-F4 predictions present')
  calc<-function(w,data){
    f<-which(data$F4==1); ww<-w[f]; yy<-data$Y[f]
    if(sum(ww*yy)<=0||anyNA(yy)||any(!yy%in%c(0,1)))stop('Invalid F4 event weights/outcomes')
    cap<-sapply(scores,function(sc)sum(ww*yy*frac_top(data[[sc]][f],ww,.2))/sum(ww*yy))
    c(S5_LOCAL__top20_capture=unname(cap[1]),S7_LOCAL__top20_capture=unname(cap[2]),S10_LOCAL__top20_capture=unname(cap[3]),
      CONTRAST__S7_LOCAL_MINUS_S10_LOCAL__top20_capture=unname(cap[2]-cap[3]),
      CONTRAST__S7_LOCAL_MINUS_S5_LOCAL__top20_capture=unname(cap[2]-cap[1]),
      CONTRAST__S10_LOCAL_MINUS_S5_LOCAL__top20_capture=unname(cap[3]-cap[1]))
  }
  set.seed(20261120L+match(target,c('KR2024','US2015_2016','US2017_Mar2020','US2021_2023')))
  repdes<-as.svrepdesign(info$design,type='bootstrap',replicates=499,mse=TRUE)
  z<-withReplicates(repdes,calc); point<-coef(z); se<-SE(z)
  for(j in seq_along(point)){
    metric<-names(point)[j]; req<-startsWith(metric,'CONTRAST__')
    row<-ci_row(target,'TOPK_DCA_F4_BOOTSTRAP',if(req)'CONTRAST'else strsplit(metric,'__',fixed=TRUE)[[1]][1],metric,as.numeric(point[j]),as.numeric(se[j]),info$df,'R_SURVEY_STRATIFIED_PSU_BOOTSTRAP_RETHRESHOLD',req,n=info$n_f4)
    row$version<-version; res[[length(res)+1L]]<-row
  }
  f<-which(d$F4==1); ww<-d$w[f]; pp<-d[[scores[1]]][f]
  sel<-frac_top(pp,ww,.2); age<-as.character(d$subgroup_age[f])
  for(g in sort(unique(age[!is.na(age)]))){
    flag<-!is.na(age)&age==g
    if(sum(ww[flag])>0) ages[[length(ages)+1L]]<-data.frame(target=target,version=version,group=g,n=sum(flag),global20_selection_share=sum(ww[flag]*sel[flag])/sum(ww[flag]))
  }
  cat('[R_REPLAY]',target,version,info$n_full,info$n_f4,'\n')
}
write.csv(do.call(rbind,res),args[3],row.names=FALSE,na='')
write.csv(do.call(rbind,ages),args[4],row.names=FALSE,na='')
cat(R.version.string,' | survey ',as.character(packageVersion('survey')),'\n')
'''
# Full participant rows never written. Temporary directory contains R code, frame paths,
# and row indices only; none of these are copied into the aggregate result folder.
with tempfile.TemporaryDirectory(prefix='hba1c_top20_') as tmp:
    td=Path(tmp); rfile=td/'replay.R'; rfile.write_text(R)
    mp=pd.DataFrame([dict(target=t,version='historical',path=str(frames[t]),n_full=n,n_f4=f,df=df) for t,n,f,df in zip(TARGETS,[6997,9971,15560,7199],[4369,3993,5887,4572],[165,15,25,15])]+[dict(target=TARGETS[-1],version='corrected',path=str(frames[TARGETS[-1]]),n_full=6750,n_f4=4572,df=15)])
    mp.to_csv(td/'map.tsv',sep='\t',index=False)
    (td/'keep.txt').write_text('\n'.join(map(str,np.flatnonzero(keep)+1)))
    proc=subprocess.run(['Rscript','--vanilla',str(rfile),str(td/'map.tsv'),str(td/'keep.txt'),str(td/'res.csv'),str(td/'age.csv')],capture_output=True,text=True)
    print(proc.stdout,flush=True)
    if proc.returncode: raise SystemExit('[STOP] R replay failed:\n'+proc.stderr)
    result=pd.read_csv(td/'res.csv'); ages=pd.read_csv(td/'age.csv')
    old=pd.read_csv(OLD); approved=pd.read_csv(APP)
    def one(df,**kv):
        x=df
        for k,v in kv.items(): x=x[x[k].eq(v)]
        need(len(x)==1,f'Expected one reference row: {kv}; got {len(x)}')
        return x.iloc[0]
    for t in TARGETS:
        a=one(result,target=t,version='historical',metric=KEY); b=one(old,target=t,metric=KEY)
        need(close(a[FIELDS],b[FIELDS]),f'Historical addendum replay differs for {t}; use original environment and exact ordering')
    print('[HISTORICAL_REPLAY_PASS] All four S7-S10 original contrasts match',flush=True)
    for t in TARGETS:
        ver='corrected' if t==TARGETS[-1] else 'historical'
        for key in KEYS[1:]:
            a=one(result,target=t,version=ver,metric=key)
            b=one(approved,target=t,family='TOPK_DCA_F4_BOOTSTRAP',metric=key)
            need(close(a[FIELDS],b[FIELDS]),f'Approved bootstrap reference differs for {t} {key}; do not use new contrast')
    print('[APPROVED_REFERENCE_PASS] 8 existing paired contrasts match corrected approved reference',flush=True)
    a=one(result,target=TARGETS[-1],version='corrected',metric=KEY); b=one(old,target=TARGETS[-1],metric=KEY)
    need(close(a['estimate'],b['estimate']),'Corrected Top20 point estimate changed unexpectedly')
    ag=ages[(ages.target==TARGETS[-1]) & (ages.version=='historical')].sort_values('group')
    ac=ages[(ages.target==TARGETS[-1]) & (ages.version=='corrected')].sort_values('group')
    need(list(ag.group)==list(ac.group) and list(ag.n)==list(ac.n) and close(ag.global20_selection_share,ac.global20_selection_share),'Age selection point estimate changed unexpectedly')
    print('[AGE_POINT_REPLAY_PASS] Latest-US S5 age selection shares unchanged',flush=True)
    final=result[(result.metric==KEY)&(((result.target!=TARGETS[-1])&(result.version=='historical'))|((result.target==TARGETS[-1])&(result.version=='corrected')))].copy()
    final['evidence_status']='POST_HOC_REPLAY_PASS_PENDING_SCIENTIFIC_APPROVAL'
    out=Path.home()/'Downloads'/('HbA1c_S7_S10_Recheck_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    out.mkdir(parents=True,exist_ok=False)
    final.to_csv(out/'S7_vs_S10_Top20_Recheck.csv',index=False)
    result.to_csv(out/'Bootstrap_Reference_Replay.csv',index=False)
    ages.to_csv(out/'S5_Age_Selection_Point_Recheck.csv',index=False)
    qc={'status':'NUMERIC_REPLAY_PASS_PENDING_SCIENTIFIC_APPROVAL','publication_release':'NOT_APPROVED','not_scientifically_frozen':True,'scope':'Four post hoc S7-S10 contrasts; latest US corrected frame; S5 age selection point estimates only, not complete Stage36/37 replay','raw_lab_sha256':RAW_SHA,'source_manifest_sha256':sha(MAN),'original_r_sha256':sha(SRC),'approved_reference_sha256':sha(APP),'historical_reference_sha256':sha(OLD),'replicates':499,'base_seed':20261120,'latest_us_seed':20261124,'old_n':7199,'positive_n':6750,'n_f4':4572,'n_strata':15,'n_psu':30,'df':15,'historical_matches':4,'approved_reference_matches':8,'runtime':proc.stdout.strip().splitlines()[-1],'output_sha256':{p.name:sha(p) for p in out.glob('*.csv')}}
    (out/'Recheck_QC.json').write_text(json.dumps(qc,indent=2,ensure_ascii=False))
    print(final[['target','estimate','se','lower95','upper95','p_value']].to_string(index=False))
    print('[RECHECK_PASS_PENDING_APPROVAL]',out)
    print('Original project files unchanged. No publication release issued.')
