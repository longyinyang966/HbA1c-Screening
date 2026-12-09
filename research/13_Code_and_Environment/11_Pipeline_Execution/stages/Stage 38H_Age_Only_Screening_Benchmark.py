#!/usr/bin/env python3
"""Post hoc age-descending screening benchmark. Read-only sources; aggregate output only.
Inspect validates frozen inputs; run calculates fixed-capacity results using original R survey helpers.
No training, selection, new outcome release, approval, or Stage39 modification.
"""
import argparse, hashlib, json, re, subprocess, sys, tempfile, zipfile
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd

ST10='04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z'
ST36='07_Statistical_Results/Stage36/Stage36_20261120T083728_339142Z'
APPROVAL='14_Quality_Control_and_Audit/Final_Supplemental_Evidence_Review/20261127T060502_920593Z'
R_SOURCE='13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage38/S7_S10_Top20_Addendum/Stage38_S7_S10_Top20_Addendum.R'
RAW='02_Raw_Data_READ_ONLY/NHANES/2021_2023/GHB_L.xpt'
PINS={ST10+'/Stage10_Manifest.json':'e9f393b174eafeb7034a53d311ede7297b6dd47b1586003275949a66fa9fcd99',ST36+'/Stage36_Manifest.json':'49bfa03e25ebac0752dfaa1f20b84d5e386ba1e40e87b12b3aad176b64183538',R_SOURCE:'13643c52eae149579fd0e7adb4af95249248fa8fdfa467f1b0559ccb087a7d9d',RAW:'67aee0353160e2392dc0a33bece99b90764a630c76d82415ac4639105ad9dd03'}
TARGETS=[('KR2024',6997,4369,27,192,'HOLDOUT_2024_RESTRICTED/KNHANES_2024_NONLAB_AND_DESIGN_ONLY.parquet'),('US2015_2016',9971,3993,15,30,'Evaluation_Features_ONLY/Analysis_NHANES_2015_2016.parquet'),('US2017_Mar2020',15560,5887,24,49,'Evaluation_Features_ONLY/Analysis_NHANES_2017_March2020.parquet'),('US2021_2023',6750,4572,15,30,'Evaluation_Features_ONLY/Analysis_NHANES_2021_2023.parquet')]
Y='Y_HbA1c_ge_5p7_candidate'
CAPS=[.1,.2,.3,.4]

def need(x,msg):
    if not x: raise ValueError(msg)
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def check(root,rel,h):
    p=(root/rel).resolve(); need(p.is_relative_to(root) and p.is_file() and sha(p)==h,'Missing or changed source: '+str(rel)); return p
def same(a,b):return np.allclose(np.asarray(a,float),np.asarray(b,float),rtol=1e-8,atol=1e-10,equal_nan=False)
def normalize_ids(s):
    # Same narrowly scoped rule as Stage38E / Stage38B R4. No suffix guessing.
    return s.astype('string').str.strip().str.replace(r'^([0-9]+)\.0$',r'\1',regex=True)

def age_keys(s, label):
    k=normalize_ids(s)
    need(k.notna().all() and k.str.len().gt(0).all() and not k.duplicated().any(),label+' invalid or duplicate normalized keys')
    return k

def manifest_hash(m,rel):
    # Only use a hash tied to the exact file path or exact basename inside a pinned manifest.
    hits=set(); basename=Path(rel).name
    def walk(x):
        if isinstance(x,dict):
            for k,v in x.items():
                if isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) and Path(k).name==basename:
                    hits.add(v)
                walk(v)
            for k in ('path','file','filename','relative_path','output_file'):
                if isinstance(x.get(k),str) and Path(x[k]).name==basename:
                    for h in ('sha256','file_sha256','output_sha256'):
                        if isinstance(x.get(h),str) and re.fullmatch('[0-9a-f]{64}',x[h]):hits.add(x[h])
        elif isinstance(x,list):
            for v in x:walk(v)
    walk(m);need(len(hits)==1,'No unique signed hash for '+rel+'; do not infer or bypass');return hits.pop()

def preflight(root):
    pins=dict(PINS)
    for p,h in pins.items():check(root,p,h)
    approval=root/APPROVAL
    c=json.loads((approval/'Supplemental_Contract.json').read_text());a=json.loads((approval/'Supplemental_APPROVED.json').read_text())
    need(a['status']=='APPROVED_WITH_LIMITATIONS' and a['decision']=='yes' and a['contract_sha256']==sha(approval/'Supplemental_Contract.json') and c['primary_gate']=='CLOSED','Supplemental approval invalid')
    for rel,h in c['archive_files_sha256'].items():check(approval,rel,h)
    for rel,h in c['parent_source_pins'].items():check(root,rel,h);pins[rel]=h
    for name in ['Supplemental_Contract.json','Supplemental_APPROVED.json']:pins[APPROVAL+'/'+name]=sha(approval/name)
    ref=next(x for x in c['packet_sha256'] if x.startswith('HbA1c_S7_S10_'))
    with zipfile.ZipFile(check(approval,'Evidence/'+ref,c['packet_sha256'][ref])) as z:
        import io
        reference=pd.read_csv(io.BytesIO(z.read('S7_vs_S10_Top20_Recheck.csv')))
    m10=json.loads((root/(ST10+'/Stage10_Manifest.json')).read_text());m36=json.loads((root/(ST36+'/Stage36_Manifest.json')).read_text())
    raw=pd.read_sas(root/RAW,format='xport'); raw.columns=raw.columns.str.upper()
    ids=pd.to_numeric(raw.SEQN,errors='raise'); w=pd.to_numeric(raw.WTPH2YR,errors='raise')
    need(ids.notna().all() and (ids==ids.round()).all() and not ids.duplicated().any() and np.isfinite(w).all(),'Invalid raw keys/weights')
    pos=w.between(4391.822,241729); zero=(w==0)|np.isclose(w,5.397605346934028e-79,atol=0,rtol=1e-12)
    need((len(w),int(pos.sum()),int(zero.sum()))==(7199,6750,449) and (pos|zero).all(),'Raw weight classification changed')
    mask=pd.Series(pos.to_numpy(),index=ids.astype('int64')); rw=pd.Series(w.to_numpy(),index=ids.astype('int64'))
    frames=[]
    for t,n,nf,ns,np_,f in TARGETS:
        frel=ST36+'/'+t+'_Stage36_Full_Design_For_R.csv.gz'; arel=ST10+'/'+f
        fh=m36['outputs_sha256'][frel]; ah=manifest_hash(m10,arel)
        fp=check(root,frel,fh); ap=check(root,arel,ah);pins.update({frel:fh,arel:ah})
        d=pd.read_csv(fp,dtype={'participant_id':str,'strata':str,'psu':str},low_memory=False)
        age=pd.read_parquet(ap,columns=['participant_id','I5_age_years','evaluation_weight'])
        need(d.participant_id.notna().all() and not d.participant_id.duplicated().any() and age.participant_id.notna().all(),t+' missing/duplicate keys')
        age['participant_id']=age_keys(age.participant_id,t+' age source');age=age.set_index('participant_id')
        design_keys=age_keys(d.participant_id,t+' design source')
        need(d.F4.isin([0,1]).all() and d.F4.sum()==nf,t+' F4 mismatch')
        keep=np.ones(len(d),bool)
        if t=='US2021_2023':
            k=design_keys.str.extract(r'(\d+)$',expand=False);need(k.notna().all(),t+' cannot map SEQN'); k=k.astype('int64')
            need(len(d)==7199 and not k.duplicated().any() and set(k)==set(mask.index),t+' raw membership mismatch')
            keep=mask.reindex(k).to_numpy(bool);need(not (d.F4.eq(1).to_numpy() & ~keep).any() and same(d.w[keep],rw.reindex(k).to_numpy()[keep]),t+' weight mismatch')
        d=d.loc[keep].reset_index(drop=True);f4=d.F4.eq(1);sub=d.loc[f4];need(len(d)==n and len(sub)==nf and d.strata.nunique()==ns and d[['strata','psu']].drop_duplicates().shape[0]==np_,t+' design mismatch')
        need(d[['strata','psu']].notna().all().all() and np.isfinite(d.w).all() and (d.w>0).all(),t+' invalid design')
        raw_keys=sub.participant_id.astype('string'); keys=age_keys(raw_keys,t+' F4')
        matched=keys.isin(age.index); need(matched.all(),t+' age key missing after Stage38B/38E normalization: '+str(int((~matched).sum()))+' of '+str(nf))
        v=age.reindex(keys)
        print('[AGE_KEY_NORMALIZATION_PASS]',t,'F4 unique',len(keys),'design IDs normalized',int((raw_keys!=keys).sum()),flush=True)
        av=pd.to_numeric(v.I5_age_years,errors='raise').to_numpy(float);need(np.isfinite(av).all() and (av>=20).all() and (av<=120).all(),t+' invalid age')
        need(same(sub.w,v.evaluation_weight),t+' age feature weights differ from frozen evaluation weights')
        # Age group consistency validates linkage without using any outcomes.
        groups=np.where(av<40,'<40',np.where(av<60,'40-59','>=60'))
        need(np.array_equal(groups,sub.subgroup_age.astype(str).to_numpy()),t+' age subgroup mismatch')
        country='KR' if t=='KR2024' else 'US'; scores=[f'p_S{s}_{country}' for s in [5,7,10]]
        need(sub[Y].isin([0,1]).all() and sub[scores].notna().all().all() and ((sub[scores]>=0)&(sub[scores]<=1)).all().all(),t+' invalid F4 predictions/outcomes')
        need(d.loc[~f4,[Y]+scores].isna().all().all(),t+' unexpected non-F4 release')
        # Pass age vector and retained row indices only to private temporary R directory.
        frames.append((t,n,nf,np_-ns,fp,np.flatnonzero(keep)+1,av))
        print('[AGE_SOURCE_PASS]',t,'full',n,'F4',nf,'age match',nf,flush=True)
    return pins,frames,reference

R_BODY=r'''
map<-read.delim(args[1],stringsAsFactors=FALSE,check.names=FALSE)
points<-list(); contrasts<-list(); refs<-list()
for(i in seq_len(nrow(map))){
 t<-map$target[i]; con<-gzfile(map$frame[i],'rt'); d<-read.csv(con,stringsAsFactors=FALSE,check.names=FALSE,colClasses=c(participant_id='character',strata='character',psu='character')); close(con)
 d<-d[scan(map$keep[i],what=integer(),quiet=TRUE),,drop=FALSE]
 d$Y<-as.numeric(d$Y_HbA1c_ge_5p7_candidate); info<-check_design(d,t); f<-which(d$F4==1)
 if(info$n_full!=map$n[i]||info$n_f4!=map$nf[i]||info$df!=map$df[i])stop('Design mismatch')
 ages<-scan(map$age[i],quiet=TRUE);if(length(ages)!=length(f)||anyNA(ages))stop('Age length mismatch')
 # Strictly increasing encoding for age ordering; age ties remain exact; NOT a probability.
 d$age_rank<-NA_real_; d$age_rank[f]<-rank(ages,ties.method='min')/length(ages)
 country<-if(t=='KR2024')'KR'else'US'; cols<-setNames(c('age_rank',paste0('p_S',c(5,7,10),'_',country)),c('AGE_ONLY','S5','S7','S10'))
 for(q in c(.1,.2,.3,.4)){
   for(k in names(cols)){
    w<-d$w[f]; y<-d$Y[f]; z<-frac_top(d[[cols[k]]][f],w,q); cap<-sum(w*z*y)/sum(w*y); ppv<-sum(w*z*y)/sum(w*z)
    points[[length(points)+1]]<-data.frame(target=t,strategy=k,capacity=q,n_f4=length(f),capture=cap,PPV=ppv,NNS=if(ppv>0)1/ppv else NA_real_,cases_per_1000=1000*sum(w*z*y)/sum(w),effective_capacity=sum(w*z)/sum(w))
   }
 }
 calc<-function(w,data){
  j<-which(data$F4==1); ww<-w[j]; yy<-data$Y[j]
  if(sum(ww*yy)<=0)stop('Zero replicate event weight')
  cap<-sapply(cols,function(sc)sum(ww*yy*frac_top(data[[sc]][j],ww,.2))/sum(ww*yy))
  c(cap,setNames(unname(cap[c('S5','S7','S10')]-cap['AGE_ONLY']),c('S5_MINUS_AGE','S7_MINUS_AGE','S10_MINUS_AGE')),S7_MINUS_S10=unname(cap['S7']-cap['S10']))
 }
 # Add age before creating design so the replicate callback has the rank column.
 # info$design was constructed before age_rank, so rebuild with unchanged original rows and weights.
 info<-check_design(d,t);set.seed(20261120L+i);repdes<-as.svrepdesign(info$design,type='bootstrap',replicates=499,mse=TRUE)
 z<-withReplicates(repdes,calc); p<-coef(z); se<-SE(z)
 for(k in names(p)){
  e<-unname(p[k]); s<-unname(se[k]); df<-info$df; q<-qt(.975,df); v<-if(s>0)2*pt(-abs(e/s),df)else NA_real_
  row<-data.frame(target=t,metric=k,estimate=e,se=s,df=df,lower95=e-q*s,upper95=e+q*s,p_value=if(grepl('MINUS',k))v else NA_real_,n_f4=length(f))
  if(k=='S7_MINUS_S10')refs[[length(refs)+1]]<-row else contrasts[[length(contrasts)+1]]<-row
 }
 cat('[AGE_BENCHMARK_R_PASS]',t,info$n_full,info$n_f4,'\n')
}
write.csv(do.call(rbind,points),args[2],row.names=FALSE,na='')
write.csv(do.call(rbind,contrasts),args[3],row.names=FALSE,na='')
write.csv(do.call(rbind,refs),args[4],row.names=FALSE,na='')
cat(R.version.string,' | survey ',as.character(packageVersion('survey')),'\n')
'''

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--mode',choices=['inspect','run'],required=True);args=parser.parse_args()
    root=Path.cwd().resolve();need(root.name=='HbA1c_Information_Algorithm_Study','Run from original project root')
    pins,frames,reference=preflight(root)
    print('[PLAN] Post hoc; F4; q=10/20/30/40%; 20% contrasts; Holm across 12 model-minus-age contrasts; no model fit; no Brier/DCA for age rank')
    if args.mode=='inspect':print('[INSPECT_PASS_NOT_ANALYSIS]');return
    # Reuse the exact signed R helper extraction employed by the approved S7/S10 replay.
    lines=(root/R_SOURCE).read_text().splitlines();helpers='\n'.join(lines[40:56]+lines[59:83]);need('frac_top<-function' in helpers and 'check_design<-function' in helpers,'R helper layout differs')
    prefix="suppressPackageStartupMessages(library(survey))\noptions(survey.lonely.psu='fail', survey.replicates.mse=TRUE)\nargs<-commandArgs(trailingOnly=TRUE)\n"
    with tempfile.TemporaryDirectory(prefix='hba1c_age_local_') as temp:
        td=Path(temp); mapping=[]
        for t,n,nf,df,frame,keep,age in frames:
            kp=td/(t+'_keep.txt');ag=td/(t+'_age.txt');np.savetxt(kp,keep,fmt='%d');np.savetxt(ag,age,fmt='%.17g');mapping.append(dict(target=t,n=n,nf=nf,df=df,frame=str(frame),keep=str(kp),age=str(ag)))
        mp=td/'map.tsv';pd.DataFrame(mapping).to_csv(mp,sep='\t',index=False);rs=td/'run.R';rs.write_text(prefix+helpers+'\n'+R_BODY)
        names=['Capacity_Benchmark.csv','Top20_Inference.csv','S7_S10_Reference_Check.csv']; paths=[td/x for x in names]
        proc=subprocess.run(['Rscript','--vanilla',str(rs),str(mp),*map(str,paths)],capture_output=True,text=True);print(proc.stdout,flush=True);need(proc.returncode==0,'R failed: '+proc.stderr)
        p,c,r=[pd.read_csv(x) for x in paths];need(len(p)==64 and len(c)==28 and len(r)==4,'Unexpected output counts')
        need(same(p.effective_capacity,p.capacity),'Capacity mismatch')
        need(same(p.cases_per_1000,1000*p.capacity*p.PPV),'PPV identity mismatch')
        need(not p.duplicated(['target','strategy','capacity']).any() and not c.duplicated(['target','metric']).any(),'Duplicate output keys')
        need(set(r.target)==set(reference.target),'Reference target mismatch')
        a=r.set_index('target').sort_index();b=reference.set_index('target').sort_index()
        for f in ['estimate','se','df','lower95','upper95','p_value','n_f4']:need(same(a[f],b[f]),'Approved S7/S10 reference mismatch: '+f)
        print('[APPROVED_REFERENCE_PASS] four approved S7-S10 contrasts match')
        for row in c.itertuples():
            if row.metric in ['AGE_ONLY','S5','S7','S10']:
                v=p.loc[(p.target==row.target)&(p.strategy==row.metric)&np.isclose(p.capacity,.2),'capture'];need(len(v)==1 and same(v,[row.estimate]),'Top20 point mismatch')
        sel=c.metric.str.endswith('_MINUS_AGE');need(sel.sum()==12 and c.loc[sel,'p_value'].notna().all(),'Unestimable model-minus-age contrast')
        pv=c.loc[sel,'p_value'].to_numpy();order=np.argsort(pv);adj=np.empty(len(pv));adj[order]=np.minimum(1,np.maximum.accumulate(pv[order]*np.arange(len(pv),0,-1)));c['p_holm']=np.nan;c.loc[sel,'p_holm']=adj
        from scipy.stats import t as student_t
        for row in c.itertuples():
            q=student_t.ppf(.975,row.df);need(same([row.lower95,row.upper95],[row.estimate-q*row.se,row.estimate+q*row.se]),'CI arithmetic mismatch')
        for rel,h in pins.items():check(root,rel,h)
        dest=Path.home()/'Downloads'/('HbA1c_Age_Only_Benchmark_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'))
        dest.mkdir(exist_ok=False);p.to_csv(dest/names[0],index=False);c.to_csv(dest/names[1],index=False);r.to_csv(dest/names[2],index=False)
        qc={'status':'POST_HOC_BENCHMARK_PASS_PENDING_SCIENTIFIC_REVIEW','publication_release':'NOT_APPROVED','source_sha256':pins,'script_sha256':sha(Path(__file__)),'runtime':proc.stdout.strip().splitlines()[-1],'reference_matches':4,'id_normalization':'Stage38B/38E: strip whitespace and trailing .0 only for entirely numeric keys; uniqueness and complete F4 linkage required; original frames unchanged','replicates':499,'seed_base':20261120,'holm_family':'12 Top20 model-minus-age contrasts across 4 periods','limits':['Same F4 population; no general-population coverage','Age descending is a ranking rule, not a probability model or guideline','Conditional on frozen models; nominal confidence intervals','No model training or original project modifications'],'output_sha256':{n:sha(dest/n) for n in names}}
        (dest/'QC.json').write_text(json.dumps(qc,indent=2,ensure_ascii=False)+'\n');out=dest.with_suffix('.zip')
        with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(dest.iterdir()):z.write(f,f.name)
        print(c.loc[sel,['target','metric','estimate','lower95','upper95','p_value','p_holm']].to_string(index=False));print('[AGE_BENCHMARK_PASS_PENDING_REVIEW]',out)
if __name__=='__main__':
    try:main()
    except Exception as exc:raise SystemExit('[STOP] '+str(exc))
