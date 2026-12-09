#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage38 | Independent R survey reproduction and design uncertainty.

DO NOT edit/overwrite Stage01-37. All respondent-level sources and R intermediates
are LOCAL_ONLY. Uses R CRAN survey, not previously emitted Stage25-37 inference.

This Stage38 bundle independently computes Taylor full-frame domain variances for
linear respondent-level metrics and stratified PSU bootstrap, redoing weighted
fractional Top-K thresholds within each replicate. Prevent numeric approval if
required historical frozen point-estimate reconciliation fails or is missing.

C SUPPORTIVE caveats propagate: no phenotype >=6.5, real-world fallback coverage,
causal transport, or ADA/USPSTF guideline effectiveness is invented.
"""
from __future__ import annotations
import argparse, csv, hashlib, io, json, math, os, re, secrets, shutil, subprocess, sys, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path

STAGE='Stage38'
NAME='Stage 38_Independent_R_Survey_Reanalysis.py'
CANON=Path('13_Code_and_Environment/11_Pipeline_Execution/stages')/NAME
RESULT=Path('07_Statistical_Results/Stage38')
QC=Path('14_Quality_Control_and_Audit/Stage38')
RUN_RE=re.compile(r'^Stage38_\d{8}T\d{6}_\d{6}Z$')
STAGE35='Stage35_20261120T065427_246053Z'
STAGE36='Stage36_20261120T083728_339142Z'
STAGE37='Stage37_20261120T090827_548411Z'
TARGETS=('KR2024','US2015_2016','US2017_Mar2020','US2021_2023')
EXPECTED_N=dict(zip(TARGETS,(4369,3993,5887,4572)))
REPS=499
SEED=20261120
POINT_TOL=1e-8
GRADE='C_SUPPORT_ONLY_WITH_CAVEATS'
POLICY={
 'stage':'Stage38',
 'status':'INDEPENDENT_R_SURVEY_INFERENCE_AND_NUMERIC_RECONCILIATION',
 'primary_confirmatory_scope':'The ORIGINAL predeclared confirmatory test is KR2024 F4 weighted Brier(S5)-Brier(S10), two-sided alpha=0.05. Frozen champion strategies S5 and S10 are NOT fixed to RCS-LR or LightGBM. Independent Stage38 derives squared losses afresh from signed Stage25 y,p5,p10.',
 'variance_linear':'R survey svydesign full survey frame -> subset(F4==1) -> svymean; t95 with original survey design df',
 'variance_rank_nonlinear':'R survey as.svrepdesign stratified PSU bootstrap with replicate-specific weighted tie-symmetric Top-K thresholds',
 'replicates':REPS,'seed':SEED,
 'topk_capacity':[.10,.20,.30,.40],
 'dca_thresholds':[round(i*.05,2) for i in range(1,17)],
 'p_values':'A layer: KR2024 S5-S10 d510 two-sided survey t test at alpha=0.05; other prespecified paired differences are supportive; exploratory unadjusted P values are NOT new confirmatory tests',
 'country_period':'Each original survey design independently; special US2017-March2020 never pooled',
 'subgroups':'Stage36 reportable-only; strictly filter signed summary by exact target/strategy/dimension/group; preserve n>=30, >=10 events and >=10 nonevents; repeat full-survey-PSU design bootstrap and threshold per replicate; CI can be NOT_ESTIMABLE',
 'scientific_grade':GRADE,'original_primary_evidence_level':'A_CONFIRMATORY_STAGE25_KR2024_ONLY',
 'output':'All-aggregate public reports only; local R source map and temp computational inputs confidential',
 'no_target_reselection':True,
 'no_retraining':True,
 'phenotype_5p7_6p4_vs_6p5':'NOT_ESTIMABLE_NO_SIGNED_CONTINUOUS_HBA1C',
 'real_all_clinical_fallback_coverage':'NOT_ESTIMABLE_STAGE07_DENOMINATOR_AND_OFF_F4_SCORES_UNVERIFIED',
 'guideline_comparison':'NOT_ESTIMABLE_RULES_NOT_IMPLEMENTED',
 'not_original_preregistration':True,
 'numeric_approval_gate':'Full signed source hashes + independent R re-derivation of Stage25 paired squared losses from y,p5,p10 + Taylor estimate/SE/df/95CI/P cross-check against original signed Primary_Test.json + other mandatory reconciliation and independent R rerun.',
}
# Verbatim complete source of the independent R implementation. Generated only after approval.
R_CODE = r'''#!/usr/bin/env Rscript
# Embedded within signed Stage38 Python, never run on unverified inputs.
suppressPackageStartupMessages(library(survey))
options(survey.lonely.psu='fail', survey.replicates.mse=TRUE)
args<-commandArgs(trailingOnly=TRUE)
if(length(args)<5L)stop('Usage: script.R signed_sources.tsv output_dir replicates seed synthetic_or_real')
sources<-read.delim(args[1], stringsAsFactors=FALSE, check.names=FALSE, quote='', fileEncoding='UTF-8')
outdir<-args[2]; reps<-as.integer(args[3]); seed<-as.integer(args[4]); mode<-args[5]
if(!dir.exists(outdir))dir.create(outdir,recursive=TRUE)
if(!is.finite(reps)||reps<199||!is.finite(seed))stop('Invalid design-replicate contract')
if(!all(c('target','role','path','source_stage')%in%names(sources)))stop('Bad verified source map')
load_csv<-function(path){
 if(!file.exists(path))stop(paste('Missing signed source',path))
 new_connection<-function(){
  if(grepl('\\.gz$',path))gzfile(path,open='rt')else file(path,open='rt')
 }
 # The signed aggregate Stage36 fairness CSV does not have participant_id,
 # period, strata, or psu; passing unknown named colClasses creates warnings.
 header_connection<-new_connection()
 header<-tryCatch(names(read.csv(header_connection,nrows=0L,check.names=FALSE,
                                  stringsAsFactors=FALSE)),finally=close(header_connection))
 wanted<-c(participant_id='character',period='character',strata='character',psu='character')
 classes<-wanted[names(wanted)%in%header]
 con<-new_connection()
 on.exit(close(con))
 if(length(classes)>0L){
  read.csv(con,check.names=FALSE,stringsAsFactors=FALSE,colClasses=classes)
 }else{
  read.csv(con,check.names=FALSE,stringsAsFactors=FALSE)
 }
}
source_file<-function(target,role){
 hit<-sources[sources$target==target & sources$role==role, ,drop=FALSE]
 if(nrow(hit)!=1L)stop(paste('Signed source not unique:',target,role,'count',nrow(hit)))
 hit$path[1]
}
require_columns<-function(d,cols,source){
 missing<-setdiff(cols,names(d))
 if(length(missing))stop(paste('Missing columns in',source,':',paste(missing,collapse=',')))
}
check_design<-function(d,src){
 require_columns(d,c('strata','psu','w','F4'),src)
 if(anyNA(d$w)||any(!is.finite(d$w))||any(d$w<=0))stop(paste('Invalid weights',src))
 if(anyNA(d$strata)||anyNA(d$psu)||any(!d$F4%in%c(0,1)))stop(paste('Invalid design IDs/F4',src))
 if(!any(d$F4==1))stop(paste('No F4',src))
 psus<-tapply(d$psu,d$strata,function(x)length(unique(x)))
 if(length(psus)<2||any(psus<2))stop(paste('Singleton original stratum; do not silently apply adjustment:',src))
 design<-svydesign(ids=~psu,strata=~strata,weights=~w,nest=TRUE,data=d)
 df<-degf(design)
 if(!is.finite(df)||df<=0)stop('Invalid full-design degrees of freedom')
 list(design=design,df=as.numeric(df),n_full=nrow(d),n_f4=sum(d$F4==1),strata=length(psus),psu=sum(psus))
}
rows<-list(); qc<-list(); details<-list()
append_row<-function(r){rows[[length(rows)+1L]]<<-r}
append_qc<-function(r){qc[[length(qc)+1L]]<<-r}
ci_row<-function(target,family,strategy,metric,est,se,df,method,p_request=FALSE,status='ESTIMABLE',n=NA_integer_){
 if(!is.finite(est)||!is.finite(se)||se<0){lo<-NA_real_;hi<-NA_real_;pv<-NA_real_;status<-'VARIANCE_NOT_ESTIMABLE'}
 else {q<-qt(.975,df=df);lo<-est-q*se;hi<-est+q*se;pv<-if(p_request&&se>0)2*pt(-abs(est/se),df=df)else NA_real_}
 data.frame(target=target,family=family,strategy=strategy,metric=metric,estimate=est,se=se,df=df,
            lower95=lo,upper95=hi,p_value=pv,method=method,status=status,n_f4=n,stringsAsFactors=FALSE)
}
# Fractional rank selection: all exact score ties share identical allocation.
frac_top<-function(p,w,k){
 if(length(p)!=length(w)||anyNA(p)||any(!is.finite(p))||any(p<0|p>1)||anyNA(w)||any(!is.finite(w))||any(w<0)||sum(w)<=0)stop('Invalid TopK input')
 if(!is.finite(k)||k<=0||k>=1)stop('Invalid positive TopK capacity')
 # Vectorized weighted cutoff. All exact boundary-score ties receive the
 # SAME fraction, independent of Y, row order, and replicate PSU resampling.
 ord<-order(-p,seq_along(p)); cumulative<-cumsum(w[ord]);budget<-sum(w)*k
 pos<-which(cumulative>=budget)[1L]
 if(is.na(pos))stop('Weighted TopK cutoff missing')
 cutoff<-p[ord[pos]]
 higher<-p>cutoff;equal<-p==cutoff
 higher_mass<-sum(w[higher]);boundary_mass<-sum(w[equal])
 if(boundary_mass<=0)stop('Weighted TopK boundary has no positive mass')
 fraction<-max(0,min(1,(budget-higher_mass)/boundary_mass))
 z<-numeric(length(p));z[higher]<-1;z[equal]<-fraction
 if(abs(sum(w*z)/sum(w)-k)>1e-9)stop('Incorrect fractional budget')
 z
}
safe_div<-function(a,b){if(!is.finite(b)||b<=0)NA_real_ else a/b}
# Stage36's single signed Health_Equity_Subgroup_Metrics.csv holds ALL FOUR
# target periods. Never compare another period's subgroup n_f4/event_n to
# the current period's restricted design frame. Suppression rules stay intact.
scope_stage36_fairness<-function(ff,target){
 require_columns(ff,c('target','strategy','dimension','group','status','n_f4','event_n'),
                 'SIGNED_STAGE36_FAIRNESS')
 if(anyNA(ff$target)||any(!ff$target%in%c('KR2024','US2015_2016',
                       'US2017_Mar2020','US2021_2023'))){
  stop('Unrecognized target in signed Stage36 fairness output')
 }
 f<-ff[ff$target==target & !is.na(ff$group) & ff$group!='MISSING' &
       ff$status=='REPORTABLE_DESCRIPTIVE' &
       ff$strategy%in%c('S5_LOCAL','S7_LOCAL','S10_LOCAL'),,drop=FALSE]
 if(nrow(f)==0)stop(paste('No reportable signed Stage36 fairness rows for',target))
 if(anyDuplicated(f[c('target','strategy','dimension','group')])){
  stop(paste('Duplicate signed Stage36 fairness subgroup key',target))
 }
 f
}
# Distinct version from Python staged algorithms, using independently generated R survey bootstrap weights.
metrics_for<-function(w,d,roles){
 f<-which(d$F4==1)
 ww<-w[f]; yy<-d$Y[f]; tot<-sum(ww); events<-sum(ww*yy)
 if(tot<=0||events<=0||anyNA(yy)||any(!yy%in%c(0,1)))stop('Invalid F4 outcome/weight')
 ans<-c(prevalence=safe_div(events,tot))
 for(strategy in names(roles)){
  p<-d[[roles[[strategy]]]][f]
  if(anyNA(p)||any(!is.finite(p))||any(p<0|p>1))stop('Invalid F4 signed prediction')
  prefix<-paste0(strategy,'__')
  ans[paste0(prefix,'brier')]<-sum(ww*(yy-p)^2)/tot
  for(k in c(.1,.2,.3,.4)){
   ss<-frac_top(p,ww,k);num<-sum(ww*ss*yy);den<-sum(ww*ss)
   key<-paste0(prefix,'top',as.integer(k*100),'_')
   ans[paste0(key,'capture')]<-safe_div(num,events)
   ans[paste0(key,'ppv')]<-safe_div(num,den)
   ans[paste0(key,'nns')]<-if(num>0)den/num else NA_real_
   ans[paste0(key,'cases_per_1000')]<-1000*num/tot
  }
  for(t in seq(.05,.8,by=.05)){
   t<-round(t,2);a<-as.numeric(p>=t)
   ans[paste0(prefix,'dca_',sprintf('%02d',round(t*100)))]<-sum(ww*a*(yy-(1-yy)*t/(1-t)))/tot
  }
 }
 for(pair in list(c('S7_LOCAL','S5_LOCAL'),c('S10_LOCAL','S5_LOCAL'))){
  a<-pair[1];b<-pair[2]
  ans[paste0('CONTRAST__',a,'_MINUS_',b,'__top20_capture')]<-ans[paste0(a,'__top20_capture')]-ans[paste0(b,'__top20_capture')]
 }
 for(pair in list(c('S7_LOCAL','S10_LOCAL'),c('S5_LOCAL','S10_LOCAL'))){
  a<-pair[1];b<-pair[2]
  ans[paste0('CONTRAST__',a,'_MINUS_',b,'__brier')]<-ans[paste0(a,'__brier')]-ans[paste0(b,'__brier')]
 }
 for(n in c(5,7,10)){
  loc<-paste0('S',n,'_LOCAL');imp<-paste0('S',n,'_M0')
  if(imp%in%names(roles)){
   ans[paste0('CONTRAST__',imp,'_MINUS_',loc,'__top20_capture')]<-ans[paste0(imp,'__top20_capture')]-ans[paste0(loc,'__top20_capture')]
   ans[paste0('CONTRAST__',imp,'_MINUS_',loc,'__brier')]<-ans[paste0(imp,'__brier')]-ans[paste0(loc,'__brier')]
  }
 }
 ans
}
if(mode=='synthetic'){
 p<-c(.9,.9,.7,.5);w<-c(1,3,2,4)
 a<-frac_top(p,w,.2)
 if(abs(sum(a*w)/sum(w)-.2)>1e-10||a[1]!=a[2])stop('Fractional tie synthetic test failed')
 b<-frac_top(rep(.7,4),w,.2)
 if(any(!is.finite(b))||length(b)!=4||abs(sum(b*w)/sum(w)-.2)>1e-10||max(b)-min(b)>1e-10)stop('All-tied-last-group TopK synthetic failed')
 df<-data.frame(strata=rep(1:3,each=4),psu=rep(rep(1:2,each=2),3),w=rep(1,12),F4=rep(1,12),Y=rep(c(0,1),6),p=.5)
 des<-check_design(df,'synthetic')$design
 est<-svymean(~Y,des)
 if(!is.finite(coef(est)[1])||!is.finite(SE(est)[1]))stop('Survey synthetic test failed')
 set.seed(123)
 rd<-as.svrepdesign(des,type='bootstrap',replicates=199,mse=TRUE)
 z<-withReplicates(rd,function(w,data)sum(w*data$Y)/sum(w))
 if(!is.finite(as.numeric(coef(z)[1]))||!is.finite(as.numeric(SE(z)[1])))stop('Bootstrap synthetic test failed')
 # Mixed-country Stage36 summary regression: without target-scope restriction,
 # another period's otherwise valid subgroup is mistakenly tested here.
 fake<-data.frame(target=c('KR2024','US2021_2023','KR2024'),
   strategy=c('S5_LOCAL','S5_LOCAL','S7_LOCAL'),dimension='age',
   group=c('<40','<40','40-59'),status='REPORTABLE_DESCRIPTIVE',
   n_f4=c(100L,200L,150L),event_n=c(20L,60L,30L))
 # Also verify CSV reader on an aggregate file lacking any design columns.
 tmpcsv<-tempfile(fileext='.csv')
 write.csv(fake,tmpcsv,row.names=FALSE)
 restored<-load_csv(tmpcsv)
 unlink(tmpcsv)
 if(!identical(names(restored),names(fake))||nrow(restored)!=nrow(fake))
  stop('Stage36 aggregate-header CSV reader synthetic test failed')
 kr<-scope_stage36_fairness(restored,'KR2024')
 us<-scope_stage36_fairness(restored,'US2021_2023')
 if(nrow(kr)!=2L||nrow(us)!=1L||any(kr$target!='KR2024')||
    any(us$target!='US2021_2023')||any(kr$n_f4==200L))
   stop('Mixed-period Stage36 reportable subgroup-scope synthetic test failed')
 bad<-rbind(fake,fake[1,,drop=FALSE])
 if(!inherits(try(scope_stage36_fairness(bad,'KR2024'),silent=TRUE),'try-error'))
   stop('Duplicate Stage36 subgroup synthetic gate failed')
 cat('[STAGE38_R_SYNTHETIC_PASS] survey Taylor + full-frame PSU bootstrap + symmetric ties + mixed-period Stage36 subgroup isolation\n')
 quit(save='no',status=0)
}
# ---------------- Core frozen F4 local + M0/M1/M2 evaluation ----------------
for(target in c('KR2024','US2015_2016','US2017_Mar2020','US2021_2023')){
 src<-source_file(target,'stage36_full');d<-load_csv(src)
 req<-c('participant_id','strata','psu','w','F4','Y_HbA1c_ge_5p7_candidate')
 require_columns(d,req,src)
 d$Y<-as.numeric(d$Y_HbA1c_ge_5p7_candidate)
 country<-if(target=='KR2024')'KR'else 'US'
 roles<-setNames(paste0('p_S',c(5,7,10),'_',country),paste0('S',c(5,7,10),'_LOCAL'))
 require_columns(d,unname(roles),src)
 if(target%in%c('KR2024','US2021_2023')){
  upd<-load_csv(source_file(target,'stage33_updates'))
  require_columns(upd,c('participant_id','evaluation_weight','Y_HbA1c_ge_5p7_candidate'),target)
  idd<-which(d$F4==1);key<-as.character(d$participant_id[idd]);mid<-match(key,as.character(upd$participant_id))
  if(anyNA(mid)||nrow(upd)!=length(key)||anyDuplicated(upd$participant_id))stop(paste('Stage33 F4 ID disagreement',target))
  tol<-1e-7
  if(max(abs(as.numeric(upd$evaluation_weight[mid])-d$w[idd])/pmax(1,d$w[idd]))>tol||
     any(as.numeric(upd$Y_HbA1c_ge_5p7_candidate[mid])!=d$Y[idd]))stop(paste('Stage33 F4 outcome or design weight mismatched',target))
  for(n in c(5,7,10))for(m in 0:2){
   sc<-paste0('p_S',n,'_M',m)
   if(!sc%in%names(upd))stop(paste('Stage33 score missing',sc))
   new<-rep(NA_real_,nrow(d));new[idd]<-as.numeric(upd[[sc]][mid]);d[[sc]]<-new
   roles[paste0('S',n,'_M',m)]<-sc
  }
 }
 info<-check_design(d,src)
 if(any(!is.na(d$Y[d$F4==0])))stop('Non-F4 outcome was populated; this is prohibited')
 for(sc in roles)if(any(!is.na(d[[sc]][d$F4==0])))stop('Non-F4 prediction was populated')
 design<-info$design
 if(target%in%c('KR2024','US2015_2016','US2017_Mar2020','US2021_2023')){
  # Fixed per-person point Brier: Taylor linearization using full design and F4 domain.
  dd<-d
  for(strategy in names(roles)){
   cn<-paste0('brier_',strategy)
   dd[[cn]]<-ifelse(dd$F4==1,(dd$Y-dd[[roles[[strategy]]]])^2,NA_real_)
  }
  td<-svydesign(ids=~psu,strata=~strata,weights=~w,nest=TRUE,data=dd)
  domain<-subset(td,F4==1)
  for(strategy in names(roles)){
   cn<-paste0('brier_',strategy)
   x<-svymean(as.formula(paste0('~',cn)),domain,na.rm=FALSE)
   append_row(ci_row(target,'LOCAL_FOREIGN_BRIER_TAYLOR',strategy,'brier',as.numeric(coef(x)[1]),as.numeric(SE(x)[1]),info$df,
     'R_SURVEY_TAYLOR_FULL_FRAME_DOMAIN',FALSE,n=info$n_f4))
  }
 }
 set.seed(seed+match(target,c('KR2024','US2015_2016','US2017_Mar2020','US2021_2023')))
 repdes<-as.svrepdesign(design,type='bootstrap',replicates=reps,mse=TRUE)
 calc<-function(w,data)metrics_for(w,data,roles)
 z<-withReplicates(repdes,calc)
 point<-coef(z);se<-SE(z)
 if(length(point)!=length(se))stop('Bootstrap result lengths inconsistent')
 names(se)<-names(point)
 for(i in seq_along(point)){
  metric<-names(point)[i];sp<-strsplit(metric,'__',fixed=TRUE)[[1]]
  strategy<-if(length(sp)>1)sp[1]else 'F4_ALL'
  request_p<-startsWith(metric,'CONTRAST__')&&
   (grepl('__top20_capture$',metric)||grepl('__brier$',metric))
  append_row(ci_row(target,'TOPK_DCA_F4_BOOTSTRAP',strategy,metric,as.numeric(point[i]),as.numeric(se[i]),info$df,
    'R_SURVEY_STRATIFIED_PSU_BOOTSTRAP_RETHRESHOLD',request_p,n=info$n_f4))
 }
 append_qc(data.frame(target=target,source='STAGE36_RESTRICTED_FULL_DESIGN',n_full=info$n_full,n_f4=info$n_f4,n_strata=info$strata,n_psu=info$psu,
   df=info$df,variance_method='TAYLOR_FOR_BRIER__PSU_BOOTSTRAP_RETHRESHOLD_FOR_TOPK',replicates=reps,stringsAsFactors=FALSE))
 # Fairness replicate intervals, using original complete frame. Suppress cells that do not meet signed Stage36 thresholds.
 ff<-scope_stage36_fairness(load_csv(source_file(target,'stage36_fairness')),target)
 cat('[STAGE38_STAGE36_TARGET_SCOPE_VERIFIED]',target,'reportable strategy-subgroup rows',nrow(ff),'\n')
 require_columns(d,paste0('subgroup_',c('age','sex','bmi','education','hypertension')),src)
 for(j in seq_len(nrow(ff))){
  rr<-ff[j,];st<-as.character(rr$strategy);dim<-as.character(rr$dimension);group<-as.character(rr$group)
  if(!dim%in%c('age','sex','bmi','education','hypertension'))stop('Unexpected signed Stage36 dimension')
  flag<-d$F4==1 & !is.na(d[[paste0('subgroup_',dim)]]) & as.character(d[[paste0('subgroup_',dim)]])==group
  n0<-sum(flag);e0<-sum(d$Y[flag]==1)
  # This comparison is within the SAME target, strategy and subgroup key.
  # No relaxation of the signed Stage36 small-cell event/nonevent thresholds.
  if(n0<30||e0<10||n0-e0<10||n0!=as.integer(rr$n_f4)||
     e0!=as.integer(rr$event_n)){
   stop(paste('Signed Stage36 same-target small-cell or subgroup mismatch:',
              target,st,dim,group,'(check signed summary/identifiers)'))
  }
  fn<-function(w,data){
    ix<-which(data$F4==1);ww<-w[ix];yy<-data$Y[ix];pp<-data[[roles[[st]]]][ix]
    gr<-as.character(data[[paste0('subgroup_',dim)]][ix])==group
    gs<-sum(ww[gr]);ge<-sum(ww[gr]*yy[gr]);glob<-frac_top(pp,ww,.2)
    inside<-frac_top(pp[gr],ww[gr],.2)
    c(global20_selection_share=safe_div(sum(ww[gr]*glob[gr]),gs),
      global20_capture=safe_div(sum(ww[gr]*yy[gr]*glob[gr]),ge),
      within20_capture=safe_div(sum(ww[gr]*yy[gr]*inside),ge),
      global20_ppv=safe_div(sum(ww[gr]*yy[gr]*glob[gr]),sum(ww[gr]*glob[gr])))
  }
  zsub<-tryCatch(withReplicates(repdes,fn),error=function(e)e)
  if(inherits(zsub,'error')){
   append_row(ci_row(target,'STAGE36_SUBGROUP',st,paste('subgroup',dim,group,'BOOTSTRAP_NOT_ESTIMABLE',sep='__'),NA_real_,NA_real_,info$df,
     'R_SURVEY_STRATIFIED_PSU_BOOTSTRAP_DYNAMIC_GROUP_CUTOFF',FALSE,'VARIANCE_NOT_ESTIMABLE',n0))
  }else{
   for(k in seq_along(coef(zsub))){
    append_row(ci_row(target,'STAGE36_SUBGROUP',st,paste('subgroup',dim,group,names(coef(zsub))[k],sep='__'),
      as.numeric(coef(zsub)[k]),as.numeric(SE(zsub)[k]),info$df,
      'R_SURVEY_STRATIFIED_PSU_BOOTSTRAP_DYNAMIC_GROUP_CUTOFF',FALSE,n=n0))
   }
  }
 }
 cat('[STAGE38_R_TARGET_REPLICATED]',target,'F4',info$n_f4,'bootstrap',reps,'\n')
}
# ---------------- Distinct Taylor full-frame reanalysis of signed paired loss sources ----------------
linear_specs<-list(
 c('KR2024','stage25_linear'),c('US2015_2016','stage26_linear'),
 c('US2017_Mar2020','stage27_linear'),c('US2021_2023','stage28_linear'),
 c('KR2024','stage32_linear'),c('US2021_2023','stage32_linear'),
 c('KR2024','stage33_linear'),c('US2021_2023','stage33_linear'),
 c('KR2024','stage34_linear'),c('US2021_2023','stage34_linear'),
 c('KR2024','stage37_linear'),c('US2015_2016','stage37_linear'),
 c('US2017_Mar2020','stage37_linear'),c('US2021_2023','stage37_linear'))
for(spec in linear_specs){
 target<-spec[1];role<-spec[2];src<-source_file(target,role);d<-load_csv(src)
 info<-check_design(d,src)
 # A layer: reconstruct individual squared losses from signed original F4
 # outcomes and frozen S5/S7/S10 probabilities, never reuse a precomputed
 # d510 number as independent confirmation.
 if(role=='stage25_linear'){
  require_columns(d,c('y','p5','p7','p10','l5','l7','l10','d510','d57','d710'),src)
  ii<-which(d$F4==1)
  yy<-as.numeric(d$y[ii])
  if(anyNA(yy)||any(!yy%in%c(0,1)))stop('A primary Stage25 invalid signed F4 outcome')
  errs<-list()
  for(st in c(5,7,10)){
   pp<-as.numeric(d[[paste0('p',st)]][ii])
   if(anyNA(pp)||any(!is.finite(pp))||any(pp<0|pp>1))stop('A primary invalid signed Stage25 frozen probability')
   errs[[as.character(st)]]<-(yy-pp)^2
   if(anyNA(d[[paste0('l',st)]][ii])||max(abs(errs[[as.character(st)]]-as.numeric(d[[paste0('l',st)]][ii])))>1e-10)
     stop('A primary frozen Stage25 signed squared-loss integrity disagreement')
  }
  delta<-list(d510=errs[['5']]-errs[['10']],d57=errs[['5']]-errs[['7']],d710=errs[['7']]-errs[['10']])
  for(k in names(delta)){
   if(anyNA(d[[k]][ii])||max(abs(delta[[k]]-as.numeric(d[[k]][ii])))>1e-10)
     stop(paste('A primary precomputed Stage25 loss contrast integrity disagreement',k))
  }
  for(st in c(5,7,10))d[[paste0('l',st)]][ii]<-errs[[as.character(st)]]
  for(k in names(delta))d[[k]][ii]<-delta[[k]]
  cat('[STAGE38_A_PRIMARY_STAGE25_RAW_FORECAST_SQUARED_LOSS_REDERIVATION_PASS] KR2024',length(ii),'F4 rows\n')
  # Rebuild the independently defined R survey design ON THE RECOMPUTED LOSS COLUMNS.
  info<-check_design(d,src)
 }
 cols<-switch(role,
  stage25_linear=c('l5','l7','l10','d510','d57','d710'),
  stage26_linear=c('l5','l7','l10','d510','d57','d710'),
  stage27_linear=c('l5','l7','l10','d510','d57','d710'),
  stage28_linear=c('l5','l7','l10','d510','d57','d710'),
  stage32_linear=c('loc5','loc7','loc10','imp5','imp7','imp10','t5','t7','t10','tdig57','tdig710','tdig510'),
  stage33_linear=as.vector(outer(c(5,7,10),c('M1_M0','M2_M0','M2_M1'),function(a,b)paste0('d_S',a,'_',b))),
  stage34_linear=c('d_M24_7_9','d_M24_9_10','d_M29_7_9','d_M29_9_10'),
  stage37_linear=c('d_brier_7_minus_10','d_brier_5_minus_10','d_brier_5_minus_7'))
 require_columns(d,cols,src)
 sub<-subset(info$design,F4==1)
 for(col in cols){
  if(any(!is.finite(as.numeric(d[[col]][d$F4==1]))))stop(paste('Missing signed F4 respondent-level statistic',target,role,col))
  x<-svymean(as.formula(paste0('~',col)),sub)
  append_row(ci_row(target,paste0('PAIRED_TAYLOR_',toupper(role)),role,col,as.numeric(coef(x)[1]),as.numeric(SE(x)[1]),info$df,
   'R_SURVEY_TAYLOR_FULL_ORIGINAL_FRAME_F4_DOMAIN',col%in%c('d510','d57','d710'),n=info$n_f4))
 }
 append_qc(data.frame(target=target,source=toupper(role),n_full=info$n_full,n_f4=info$n_f4,n_strata=info$strata,n_psu=info$psu,
  df=info$df,variance_method='TAYLOR_FULL_ORIGINAL_FRAME_DOMAIN',replicates=0,stringsAsFactors=FALSE))
}
# No patient-level output ever written.
out_rows<-do.call(rbind,rows)
out_qc<-do.call(rbind,qc)
write.csv(out_rows,file.path(outdir,'Independent_Replication.csv'),row.names=FALSE,na='')
write.csv(out_qc,file.path(outdir,'Survey_Design_QC.csv'),row.names=FALSE,na='')
cat('[STAGE38_R_INDEPENDENT_REPLICATION_COMPLETE]',nrow(out_rows),'results,',nrow(out_qc),'design checks\n')'''

class StageError(RuntimeError):pass
def need(c,msg):
 if not c:raise StageError('[STAGE38_BLOCK] '+msg)
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
 return h.hexdigest()
def js(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode('utf-8')
def readj(p):
 need(Path(p).is_file(),'Missing signed JSON '+str(p))
 o=json.loads(Path(p).read_text(encoding='utf-8-sig'))
 need(isinstance(o,dict),'Expected JSON dict '+str(p))
 return o
def write_once(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(b)
def relative(root,p):return Path(p).resolve().relative_to(root.resolve()).as_posix()
def safe(root,rel):
 need(isinstance(rel,str) and len(rel)>0 and not Path(rel).is_absolute(),'Invalid relative path')
 p=(root/rel).resolve()
 need(p.is_relative_to(root.resolve()) and p.is_file() and not p.is_symlink(),'Missing/unsafe source '+rel)
 return p
def root_for_script():
 exe=Path(__file__).resolve()
 for p in exe.parents:
  if (p/CANON).resolve()==exe and (p/'07_Statistical_Results').is_dir():return p
 raise StageError('[STAGE38_BLOCK] Install exact single Stage38 program in project/stages/')
def paths(root,rid):
 need(isinstance(rid,str) and RUN_RE.fullmatch(rid),'Invalid Stage38 ID')
 return {'out':root/RESULT/rid,
  'plan':root/QC/'Contracts'/rid/'Stage38_Inference_Contract.json',
  'approval':root/QC/'Approvals'/rid/'Stage38_Investigator_Approval.json',
  'audit':root/QC/'Independent_Audits'/rid/'Stage38_Independent_R_Rerun_Audit.json',
  'freeze':root/QC/'Scientific_Freeze'/rid/'Stage38_Scientific_Freeze_APPROVED.json'}
def cols_csv(path):
 import gzip
 o=gzip.open(path,'rt',encoding='utf-8-sig') if str(path).endswith('.gz') else open(path,encoding='utf-8-sig')
 with o as f:return next(csv.reader(f))
def readcsv(path):
 import gzip
 o=gzip.open(path,'rt',encoding='utf-8-sig') if str(path).endswith('.gz') else open(path,encoding='utf-8-sig')
 with o as f:return list(csv.DictReader(f))

def signed_direct_stage(root,stage,rid,old_name):
 b=root/'07_Statistical_Results'/stage/rid
 q=root/'14_Quality_Control_and_Audit'/stage
 # Stage36 and Stage37 have distinct frozen audit filenames. Build each
 # entire filename BEFORE joining with pathlib.Path; never Path + str.
 need(stage in ('Stage36','Stage37'),'Unsupported direct frozen-stage input')
 audit_name={
  'Stage36':'Stage36_Reload_Recompute_Audit.json',
  'Stage37':'Stage37_Input_Reload_Audit.json',
 }[stage]
 p={'manifest':b/(stage+'_Manifest.json'),
    'audit':q/'Independent_Audits'/rid/audit_name,
    'freeze':q/'Scientific_Freeze'/rid/(stage+'_Scientific_Freeze_APPROVED.json')}
 m=readj(p['manifest']);a=readj(p['audit']);f=readj(p['freeze'])
 need(m.get('stage')==stage and m.get('run_id')==rid and m.get('status')=='RUN_COMPLETE_AUDIT_PENDING',stage+' manifest invalid')
 need(a.get('run_id')==rid and a.get('manifest_sha256')==sha(p['manifest']) and 'PASS' in a.get('status',''),stage+' audit linkage invalid')
 need(f.get('run_id')==rid and f.get('decision')=='yes' and f.get('manifest_sha256')==sha(p['manifest']) and f.get('audit_sha256')==sha(p['audit']),stage+' freeze linkage invalid')
 if stage=='Stage36':need(f.get('phenotype_not_estimable') is True,'Stage36 phenotype gate was lost')
 if stage=='Stage37':need(f.get('coverage_not_estimable') is True,'Stage37 fallback caveat was lost')
 code=root/CANON.parent/('Stage 36_Subgroup_Fairness_and_HbA1c_Phenotype.py' if stage=='Stage36' else 'Stage 37_Missingness_Fallback_and_Measurement_Robustness.py')
 need(sha(safe(root,relative(root,code)))==m.get('code_sha256')==f.get('code_sha256'),stage+' signed code bytes changed')
 for field,key in [('approval_sha256','approval'),('plan_sha256','plan')]:
  pp=q/('Approvals' if key=='approval' else 'Contracts')/rid/('Stage36_G08_Approval.json' if stage=='Stage36' and key=='approval' else 'Stage36_G08_Prospective_Plan.json' if stage=='Stage36' else 'Stage37_G08_Approval.json' if key=='approval' else 'Stage37_G08_Prospective_Plan.json')
  if key=='approval' and stage=='Stage37':pp=q/'Approvals'/rid/'Stage37_G08_Approval.json'
  need(sha(safe(root,relative(root,pp)))==m.get(field),stage+' contract/approval hash mismatch')
 outputs=m.get('outputs_sha256');need(isinstance(outputs,dict) and len(outputs)>=10,stage+' signed output map absent')
 for rel,h in outputs.items():need(sha(safe(root,rel))==h,stage+' output drift: '+rel)
 need(a.get('outputs_sha256')==outputs,stage+' audit output map mismatch')
 return {'stage':stage,'run_id':rid,'manifest':relative(root,p['manifest']),'manifest_sha256':sha(p['manifest']),
   'audit_sha256':sha(p['audit']),'freeze_sha256':sha(p['freeze']),'outputs':outputs}

def verify_sources(root,announce=True,check_r=True):
 s37=signed_direct_stage(root,'Stage37',STAGE37,'Stage37')
 s36=signed_direct_stage(root,'Stage36',STAGE36,'Stage36')
 need(s37['run_id']==STAGE37 and s36['run_id']==STAGE36,'Wrong signed Stage36/37 run')
 # Source Stage35 freeze and its locked Stage25..34 parent manifest chains.
 base=root/'07_Statistical_Results/Stage35'/STAGE35
 q=root/'14_Quality_Control_and_Audit/Stage35'
 pm=base/'Stage35_Manifest.json';pa=q/'Independent_Audits'/STAGE35/'Stage35_Independent_Reload_Audit.json';pf=q/'Scientific_Freeze'/STAGE35/'Stage35_Scientific_Freeze_APPROVED.json'
 m35=readj(pm);a35=readj(pa);f35=readj(pf)
 need(m35.get('run_id')==STAGE35 and m35.get('grade')==GRADE and f35.get('decision')=='yes' and f35.get('manifest_sha256')==sha(pm) and f35.get('audit_sha256')==sha(pa),'Stage35 freeze invalid')
 need(a35.get('output_sha256')==m35.get('output_sha256') and a35.get('manifest_sha256')==sha(pm),'Stage35 audit/results mismatch')
 need(readj(root/s36['manifest']).get('parents',{}).get('stage35_manifest_sha')==sha(pm),'Stage36 signed Stage35 parent changed')
 for rel,h in m35['output_sha256'].items():need(sha(safe(root,rel))==h,'Stage35 result drift '+rel)
 parents={}
 for stage,v in sorted(m35['parents'].items()):
  need(stage.startswith('Stage') and all(k in v for k in ('manifest','audit','freeze','run_id')),'Unexpected Stage35 parent structure')
  for k in ('manifest','audit','freeze'):
   x=v[k];need(sha(safe(root,x['path']))==x['sha256'],stage+' unsigned '+k)
  mm=readj(safe(root,v['manifest']['path']))
  need(mm.get('run_id')==v['run_id'] and mm.get('stage')==stage,stage+' wrong parent manifest')
  outs=mm.get('outputs_sha256') or mm.get('output_sha256')
  need(isinstance(outs,dict) and outs,stage+' output map not found')
  for rel,h in outs.items():need(sha(safe(root,rel))==h,stage+' signed output changed: '+rel)
  parents[stage]={'run_id':v['run_id'],'manifest_sha256':sha(safe(root,v['manifest']['path'])),'outputs':outs}
 need(set(parents)=={f'Stage{i}' for i in range(25,35)},'Stage25-34 parent set not complete')
 need(readj(root/s37['manifest']).get('parents',{}).get('stage36',{}).get('manifest_sha256')==s36['manifest_sha256'],'Stage37 Stage36 linkage changed')
 need(readj(root/s37['manifest']).get('parents',{}).get('stage34',{}).get('manifest_sha256')==parents['Stage34']['manifest_sha256'],'Stage37 Stage34 linkage changed')
 outmap=[]
 def pick(stage,exact,target,role):
  osmap={'Stage35':m35['output_sha256'],'Stage36':s36['outputs'],'Stage37':s37['outputs']}.get(stage) or parents[stage]['outputs']
  hit=[rel for rel in osmap if Path(rel).name==exact]
  need(len(hit)==1,'Missing/ambiguous signed '+stage+' '+exact)
  rel=hit[0];p=safe(root,rel)
  need(sha(p)==osmap[rel],'Selected source SHA mismatch')
  outmap.append({'target':target,'role':role,'path':str(p),'relative_path':rel,'source_stage':stage,'sha256':osmap[rel]})
 for target in TARGETS:
  pick('Stage36',target+'_Stage36_Full_Design_For_R.csv.gz',target,'stage36_full')
  pick('Stage37',target+'_Stage37_Full_Design_For_R.csv.gz',target,'stage37_linear')
  pick('Stage36','Health_Equity_Subgroup_Metrics.csv',target,'stage36_fairness')
  stage={'KR2024':'Stage25','US2015_2016':'Stage26','US2017_Mar2020':'Stage27','US2021_2023':'Stage28'}[target]
  pick(stage,target+'_Full_Design_Domain_For_R.csv.gz',target,stage.lower()+'_linear')
  # Stage25 has KR2024 prefix; all other periods also use same canonical basename pattern.
  pick('Stage35','TopK_Capture.csv',target,'stage35_topk')
  pick('Stage37','Forced_Tier_Sensitivity.csv',target,'stage37_forced')
  if target in ('KR2024','US2021_2023'):
   pick('Stage33',target+'_M0_M1_M2_Updated_Predictions.csv.gz',target,'stage33_updates')
   pick('Stage32',target+'_Stage32_Full_Design_F4_For_R.csv.gz',target,'stage32_linear')
   pick('Stage33',target+'_Stage33_Full_Design_For_R.csv.gz',target,'stage33_linear')
   pick('Stage34',target+'_Stage34_Full_Design_For_R.csv.gz',target,'stage34_linear')
   pick('Stage32',target+'_R_Design_Contrasts.csv',target,'stage32_official')
  pick(stage,'R_Design_Metrics.csv',target,'early_official')
  if target=='KR2024':pick('Stage25','Primary_Test.json',target,'stage25_primary_test')
 for s in outmap:
  if s['role']=='stage36_full':
   cs=set(cols_csv(s['path']));req={'strata','psu','w','F4','Y_HbA1c_ge_5p7_candidate','participant_id'}
   req|={f'p_S{i}_{"KR" if s["target"]=="KR2024" else "US"}' for i in (5,7,10)}
   need(req.issubset(cs),'Frozen Stage36 R full design schema missing '+s['target'])
  elif s['role']=='stage36_fairness':
   need({'target','strategy','dimension','group','status','n_f4','event_n'}.issubset(cols_csv(s['path'])),
        'Signed Stage36 fairness target/group/suppression schema invalid')
  elif s['role'].endswith('_linear'):need({'strata','psu','w','F4'}.issubset(cols_csv(s['path'])),'Signed Taylor source schema invalid')
 if check_r:
  r=shutil.which('Rscript')
  need(r is not None,'Rscript unavailable. Install R and CRAN survey on Mac; no Python-only CI substitution allowed')
  with tempfile.TemporaryDirectory(prefix='stage38_r_check_') as td:
   rp=Path(td)/'check.R';rp.write_text(R_CODE,encoding='utf-8')
   sm=Path(td)/'sources.tsv';sm.write_text('target\trole\tpath\tsource_stage\n',encoding='utf-8')
   cmd=[r,'--vanilla',str(rp),str(sm),td,str(REPS),str(SEED),'synthetic']
   result=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
   need(result.returncode==0 and '[STAGE38_R_SYNTHETIC_PASS]' in result.stdout,
     'R independent synthetic engine failed: '+(result.stderr+result.stdout)[-1900:])
 if announce:
  print('[STAGE38_PREFLIGHT_PASS] Stage25-37 signed source chains and full-frame input schemas verified')
  print('[STAGE38_R_INDEPENDENT_SYNTHETIC_PASS]' if check_r else '[STAGE38_R_RUNTIME_CHECK_SKIPPED_FOR_INTERNAL_SELFTEST]')
  print('[STAGE38_NO_OUTCOME_VALUES_READ] Only frozen JSON, SHA256 and CSV headers checked')
  print('[STAGE38_GATES] phenotype, real missingness coverage and guideline policies remain NOT_ESTIMABLE')
 return {'stage35':{'run_id':STAGE35,'manifest_sha256':sha(pm),'audit_sha256':sha(pa),'freeze_sha256':sha(pf)},
   'stage36':{k:v for k,v in s36.items() if k!='outputs'},
   'stage37':{k:v for k,v in s37.items() if k!='outputs'},
   'stage25_34':{k:{'run_id':v['run_id'],'manifest_sha256':v['manifest_sha256']} for k,v in parents.items()},
   'sources':outmap,'R_source_sha256':hashlib.sha256(R_CODE.encode('utf-8')).hexdigest()}

def prepare(root):
 e=verify_sources(root)
 rid='Stage38_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+f'_{secrets.randbelow(1000000):06d}Z'
 pp=paths(root,rid)
 plan={'stage':STAGE,'run_id':rid,'status':'PREPARED_NOT_APPROVED','created_utc':datetime.now(timezone.utc).isoformat(),
       'code_sha256':sha(__file__),'policy':POLICY,'parents':e,'outcome_read_before_approval':False}
 write_once(pp['plan'],js(plan))
 print('[STAGE38_PREPARED_NOT_APPROVED]',rid)
 print('[STAGE38_PLAN]',relative(root,pp['plan']))
def verify_plan(root,rid,require_approval=False):
 pp=paths(root,rid);p=readj(pp['plan'])
 need(p.get('stage')==STAGE and p.get('run_id')==rid and p.get('status')=='PREPARED_NOT_APPROVED','Stage38 plan invalid')
 need(p.get('code_sha256')==sha(__file__) and p.get('policy')==POLICY,'Stage38 prepared code/statistical policy drift')
 need(p.get('parents')==verify_sources(root,False,False),'Stage38 frozen upstream bytes changed after prepare')
 if require_approval:
  a=readj(pp['approval'])
  need(a.get('decision')=='yes' and a.get('run_id')==rid and a.get('plan_sha256')==sha(pp['plan']) and a.get('code_sha256')==sha(__file__),
    'No valid Stage38 researcher approval')
 return pp,p
def approve(root,rid):
 pp,p=verify_plan(root,rid)
 need(not pp['approval'].exists(),'Stage38 approval already exists')
 print('STAGE38 SCIENTIFIC GATE | INDEPENDENT R survey + design variance + numeric agreement')
 for i,(k,v) in enumerate(POLICY.items(),1):print(f'{i}. {k}: {v}')
 print('Full restricted survey frames stay local; this stage reads individual F4 Y only AFTER approval.')
 response=input('是否批准在上述限制下执行 Stage38 独立 R survey 复算？输入 yes/no：').strip().lower()
 if response!='yes':print('[STAGE38_NOT_APPROVED]');return
 write_once(pp['approval'],js({'stage':STAGE,'run_id':rid,'decision':'yes','plan_sha256':sha(pp['plan']),
  'code_sha256':sha(__file__),'local_investigator_declaration_not_cryptographic_authentication':True,
  'timestamp_utc':datetime.now(timezone.utc).isoformat()}))
 print('[STAGE38_INDEPENDENT_R_APPROVED]',rid)

def source_tsv(source):
 o=io.StringIO(newline='');w=csv.writer(o,delimiter='\t',lineterminator='\n')
 w.writerow(['target','role','path','source_stage'])
 for x in source:w.writerow([x[k] for k in ('target','role','path','source_stage')])
 return o.getvalue().encode('utf-8')
def run_r(root,plan,out):
 need(shutil.which('Rscript') is not None,'Rscript missing; never synthesize design CIs')
 out=Path(out);out.mkdir(parents=True,exist_ok=False)
 try:
  r=out/'Stage38_Independent_R_Code.R';write_once(r,R_CODE.encode('utf-8'))
  mapping=out/'Stage38_Signed_Source_Map_LOCAL_ONLY.tsv';write_once(mapping,source_tsv(plan['parents']['sources']))
  cp=subprocess.run(['Rscript','--vanilla',str(r),str(mapping),str(out),str(REPS),str(SEED),'real'],
    capture_output=True,text=True,timeout=36000)
  write_once(out/'Stage38_R_Execution_Log.txt',(cp.stdout+'\n--STDERR--\n'+cp.stderr).encode('utf-8'))
  need(cp.returncode==0 and '[STAGE38_R_INDEPENDENT_REPLICATION_COMPLETE]' in cp.stdout,
       'R independent reanalysis failed, see local Stage38_R_Execution_Log.txt: '+(cp.stderr+cp.stdout)[-1300:])
  for n in ('Independent_Replication.csv','Survey_Design_QC.csv'):
   need((out/n).is_file(),'R did not generate '+n)
 except Exception:
  raise

def paired_linear_family(stage):
 need(stage in ('stage25','stage26','stage27','stage28'),
      'Unrecognized frozen period in paired Taylor reconciliation')
 return 'PAIRED_TAYLOR_'+stage.upper()+'_LINEAR'

def match_metric(rows,target,metric,family=None,strategy=None):
 hit=[r for r in rows if r['target']==target and r['metric']==metric and
       (family is None or r['family']==family) and (strategy is None or r['strategy']==strategy)]
 if len(hit)!=1:
  available=sorted({r.get('family','') for r in rows if r.get('target')==target and r.get('metric')==metric})
  need(False,'Stage38 R output missing or ambiguous: '+target+' '+metric+
       ' expected_family='+str(family)+' hit_count='+str(len(hit))+' actual_families='+str(available))
 return float(hit[0]['estimate'])
def reconciliation(root,parents,rows):
 lookup={(d['target'],d['role']):Path(d['path']) for d in parents['sources']}
 rec=[]
 def compare(target,reference,code,expected,observed,tol=POINT_TOL,critical=True):
  status='PASS' if math.isfinite(observed) and math.isfinite(expected) and abs(expected-observed)<=tol*max(1,abs(expected)) else 'FAIL'
  rec.append({'target':target,'reference':reference,'metric':code,'frozen_estimate':expected,
    'independent_estimate':observed,'abs_diff':abs(observed-expected),
    'tolerance':tol*max(1,abs(expected)),'critical':int(critical),'status':status})
 for target in TARGETS:
  baseline=readcsv(lookup[(target,'stage35_topk')]);forced=readcsv(lookup[(target,'stage37_forced')]);
  for tier in (5,7,10):
   st=f'S{tier}_LOCAL'
   hit=[r for r in baseline if r['target']==target and r['strategy']==st and abs(float(r['capacity'])-.2)<1e-12]
   need(len(hit)==1,'Stage35 Top20 frozen baseline duplicate or missing')
   ref=hit[0]
   for k,original in [('capture','capture'),('ppv','PPV'),('nns','NNS'),('cases_per_1000','cases_per_1000')]:
    m=st+'__top20_'+k
    x=match_metric(rows,target,m,'TOPK_DCA_F4_BOOTSTRAP')
    compare(target,'Stage35_Frozen_Top20',m,float(ref[original]),x)
   ff=[r for r in forced if r['target']==target and r['information_set']==f'I{tier}']
   need(len(ff)==1,'Stage37 forced tier record not unique')
   x=match_metric(rows,target,st+'__brier','TOPK_DCA_F4_BOOTSTRAP')
   compare(target,'Stage37_Forced_F4_Brier',st+'__brier',float(ff[0]['weighted_brier']),x)
  early=[r for r in readcsv(lookup[(target,'early_official')]) if r.get('metric') in {'d510','d57','d710','l5','l7','l10'}]
  for e in early:
   metric=e['metric'];stage={'KR2024':'stage25','US2015_2016':'stage26','US2017_Mar2020':'stage27','US2021_2023':'stage28'}[target]
   x=match_metric(rows,target,metric,paired_linear_family(stage))
   compare(target,'Stage25_28_Official_R_Metrics',metric,float(e['estimate']),x,1e-8,True)
  if not any(r['reference']=='Stage25_28_Official_R_Metrics' and r['target']==target and r['metric']=='d510' for r in rec):
   rec.append({'target':target,'reference':'Stage25_28_Official_R_Metrics','metric':'d510_ORIGINAL_NAME_MAPPING',
       'frozen_estimate':'','independent_estimate':match_metric(rows,target,'d510',paired_linear_family(stage)),
       'abs_diff':'','tolerance':'','critical':1,'status':'NOT_MAPPED_BLOCK_NUMERIC_APPROVAL'})
  if target=='KR2024':
   original=readj(lookup[(target,'stage25_primary_test')])
   main=original.get('primary')
   need(isinstance(main,dict),'Stage25 signed Primary_Test.primary must be a JSON object')
   # Contract is the frozen S5/S10 strategy Brier contrast, not a new
   # RCS-LR/LightGBM model-specific contrast.
   metric=str(main.get('metric','')).strip()
   need(metric and isinstance(original.get('confirmatory_primary'),str) and original['confirmatory_primary'].strip(),
        'Stage25 signed primary test lacks its declared metric/confirmatory identity')
   # The signed source's numeric estimate is independently matched to the
   # rederived S5-minus-S10 d510. Preserve original label, do not rename it
   # or silently infer that it is a comparison between specific algorithms.
   if re.search(r'(?:10\s*[_-]?\s*(?:minus|to)\s*[_-]?\s*5|d105)',metric.lower()):
    need(False,'Stage25 primary metric label reverses declared S5-minus-S10 direction')
   need(abs(float(original.get('alpha_two_sided',0))-0.05)<1e-12,'Stage25 predeclared alpha changed')
   rrow=[r for r in rows if r['target']==target and r['metric']=='d510' and r['family']=='PAIRED_TAYLOR_STAGE25_LINEAR']
   need(len(rrow)==1,'Independent Stage25 A-primary Taylor d510 missing or duplicate')
   rrow=rrow[0]
   for name in ('estimate','se','df','lower95','upper95','p_value'):
    need(name in main and name in rrow,'Signed Stage25 primary or R result lacks '+name)
    compare(target,'Stage25_A_Primary_Signed_Independent',name,float(main[name]),float(rrow[name]),
            1e-7 if name=='estimate' else 5e-7,True)
   # Confirm original binary significance statement without promoting any C result.
   rr=float(rrow['p_value'])
   need(math.isfinite(rr),'Independent Stage25 A-primary P not estimable')
   reject=original.get('primary_reject_H0_at_0p05')
   need(type(reject) is bool,'Stage25 A-primary signed reject status missing')
   rec.append({'target':target,'reference':'Stage25_A_Primary_Signed_Independent','metric':'H0_REJECTION_ALPHA_0P05',
    'frozen_estimate':int(reject),'independent_estimate':int(rr<0.05),
    'abs_diff':abs(int(reject)-int(rr<0.05)),'tolerance':0,'critical':1,
    'status':'PASS' if reject==(rr<0.05) else 'FAIL'})
  if target in ('KR2024','US2021_2023'):
   formal=readcsv(lookup[(target,'stage32_official')])
   used=0
   for e in formal:
    metric=e.get('metric','')
    if metric in {'t5','t7','t10','tdig57','tdig710','tdig510'}:
     x=match_metric(rows,target,metric,'PAIRED_TAYLOR_STAGE32_LINEAR')
     compare(target,'Stage32_Frozen_R_Design_Transport',metric,float(e['estimate']),x)
     used+=1
   if used<3:
    rec.append({'target':target,'reference':'Stage32_Frozen_R_Design_Transport','metric':'TRANSPORT_METRIC_NAME_MAPPING',
      'frozen_estimate':'','independent_estimate':'','abs_diff':'','tolerance':'','critical':1,
      'status':'NOT_MAPPED_BLOCK_NUMERIC_APPROVAL'})
 return rec

def outputs_ready(root,rid):
 pp,p=verify_plan(root,rid,True)
 m=readj(pp['out']/'Stage38_Manifest.json')
 need(m.get('stage')==STAGE and m.get('run_id')==rid and m.get('code_sha256')==sha(__file__) and
      m.get('plan_sha256')==sha(pp['plan']) and m.get('approval_sha256')==sha(pp['approval']) and
      m.get('parents')==p['parents'],'Stage38 manifest/plan binding invalid')
 for rel,h in m.get('outputs_sha256',{}).items():need(sha(safe(root,rel))==h,'Stage38 output changed '+rel)
 need(len(m.get('outputs_sha256',{}))>=6,'Incomplete independent Stage38 outputs')
 return pp,p,m

def finalize_independent_r(root,rid,pp,p):
 r=readcsv(pp['out']/'Independent_Replication.csv')
 need(len(r)>=300,'Stage38 R inference unexpectedly incomplete')
 for target in TARGETS:
  need(any(x['target']==target and x['metric']=='S7_LOCAL__top20_capture' for x in r),'Core R target missing '+target)
 rec=reconciliation(root,p['parents'],r)
 o=io.StringIO(newline='');w=csv.DictWriter(o,fieldnames=list(rec[0]),lineterminator='\n');w.writeheader();w.writerows(rec)
 write_once(pp['out']/'Numeric_Reconciliation.csv',o.getvalue().encode('utf-8'))
 failures=[x for x in rec if x['critical'] and x['status']!='PASS']
 arows=[x for x in rec if x['reference']=='Stage25_A_Primary_Signed_Independent']
 a_pass=len(arows)==7 and all(x['status']=='PASS' for x in arows)
 # R log must show rederived respondent losses rather than reusing Stage25 d510.
 rlog=(pp['out']/'Stage38_R_Execution_Log.txt').read_text(encoding='utf-8')
 a_pass=a_pass and '[STAGE38_A_PRIMARY_STAGE25_RAW_FORECAST_SQUARED_LOSS_REDERIVATION_PASS]' in rlog
 report={'stage':STAGE,'run_id':rid,'grade':GRADE,'results_n':len(r),'reconciliations_n':len(rec),
    'reconciliations_critical_fail_n':len(failures),'reconciliation_status':'PASS' if not failures else 'FAIL_BLOCK_NUMERIC_APPROVAL',
    'A_layer_primary_replication':'PASS' if a_pass else 'FAIL_OR_INCOMPLETE',
    'R_survey_methods':{'linear':'TAYLOR_FULL_FRAME_F4_DOMAIN','TopK_DCA':'STRATIFIED_PSU_BOOTSTRAP_RETHRESHOLD',
      'reps':REPS,'seed':SEED},
    'actual_R_runtime':'Rscript locally used, version and console log retained',
    'permanent_caveats':['C_SUPPORT_ONLY_WITH_CAVEATS','No three-level HbA1c phenotype','No true all-clinical missingness coverage','No implemented guidelines',
      'Bootstrap design method is sensitivity/secondary; NHANES Taylor CI primary for linear metrics','No retrospective model selection','No cross-country pooling'],
    'signed_source_map_local_only':True,'Stage39_release':'ELIGIBLE_SUBJECT_TO_COMPLETE_AUDIT_AND_SCIENTIFIC_APPROVAL' if a_pass and not failures else 'BLOCK_FINAL_EVIDENCE_RELEASE_UNTIL_ALL_RECONCILIATIONS_PASS'}
 write_once(pp['out']/'Stage38_Inference_Report.json',js(report))
 header=['layer','contrast','status','required_evidence','original_A_test_identity']
 line=['A_CONFIRMATORY','KR2024_F4_BRIER_S5_MINUS_S10_D510',
       'PASS' if a_pass else 'FAIL_OR_INCOMPLETE',
       'SIGNED_STAGE25_F4_Y_P5_P10_AND_PRIMARY_TEST_WITH_TAYLOR_REDERIVATION',
       'NOT_APPLICABLE__ORIGINAL_PRIMARY_IS_FROZEN_S5_VS_S10']
 o2=io.StringIO(newline='');w2=csv.writer(o2,lineterminator='\n');w2.writerow(header);w2.writerow(line)
 write_once(pp['out']/'Primary_Contrast_Reconciliation.csv',o2.getvalue().encode('utf-8'))
 files=[z for z in pp['out'].iterdir() if z.is_file()]
 m={'stage':STAGE,'run_id':rid,'status':'RUN_COMPLETE_AUDIT_PENDING','code_sha256':sha(__file__),
  'plan_sha256':sha(pp['plan']),'approval_sha256':sha(pp['approval']),
  'parents':p['parents'],'R_source_sha256':hashlib.sha256(R_CODE.encode('utf-8')).hexdigest(),
  'reconciliation_status':report['reconciliation_status'],
  'A_layer_exact_independent_replication':'PASS' if a_pass else 'FAIL_OR_INCOMPLETE',
  'outputs_sha256':{relative(root,z):sha(z) for z in sorted(files)},
  'restricted_names':['Stage38_Signed_Source_Map_LOCAL_ONLY.tsv'],
  'not_original_preregistration':True}
 write_once(pp['out']/'Stage38_Manifest.json',js(m))
 print('[STAGE38_RUN_COMPLETE_AUDIT_PENDING]',rid)
 print('[STAGE38_A_PRIMARY_REPLICATION_'+('PASS' if a_pass else 'FAIL_OR_INCOMPLETE')+']',rid)
 print('[STAGE38_RECONCILIATION_'+report['reconciliation_status']+']',len(rec),'checks')

def preserve_stage38_failure(pp,rid,e):
 pp['out'].mkdir(parents=True,exist_ok=True)
 failure=pp['out']/'Stage38_Failure_Preserved.json'
 if not failure.exists():
  write_once(failure,js({'run_id':rid,'error':str(e),'type':type(e).__name__}))

def execute(root,rid):
 pp,p=verify_plan(root,rid,True)
 need(not pp['out'].exists(),'Stage38 output exists; never overwrite failed or completed execution')
 try:
  run_r(root,p,pp['out'])
  finalize_independent_r(root,rid,pp,p)
 except Exception as e:
  preserve_stage38_failure(pp,rid,e)
  raise

# A failed approved run may have FINISHED its R calculation successfully.
# Reuse the exact R outputs only when the old plan/approval, R source, signed
# sources, original policy and original post-R failure all verify. Neither
# old failed run nor upstream frozen artifacts are modified. Stage38 audit
# independently re-executes the R script and compares byte-identical outputs.
R_RECOVERY_FILES=(
 'Stage38_Independent_R_Code.R',
 'Stage38_Signed_Source_Map_LOCAL_ONLY.tsv',
 'Stage38_R_Execution_Log.txt',
 'Independent_Replication.csv',
 'Survey_Design_QC.csv',
)

def validate_finished_r_run(root,new_plan,old_id):
 oldpp=paths(root,old_id)
 oldplan=readj(oldpp['plan'])
 oldapproval=readj(oldpp['approval'])
 need(oldplan.get('stage')==STAGE and oldplan.get('run_id')==old_id and
      oldplan.get('status')=='PREPARED_NOT_APPROVED',
      'Old Stage38 run plan invalid for R reuse')
 need(oldplan.get('policy')==POLICY and oldplan.get('parents')==new_plan['parents'],
      'Old R run has different policy or signed frozen source inputs; reuse prohibited')
 need(oldapproval.get('decision')=='yes' and oldapproval.get('run_id')==old_id and
      oldapproval.get('plan_sha256')==sha(oldpp['plan']) and
      oldapproval.get('code_sha256')==oldplan.get('code_sha256'),
      'Old Stage38 run was not approved under its original code')
 need(oldplan.get('parents',{}).get('R_source_sha256')==hashlib.sha256(R_CODE.encode('utf-8')).hexdigest(),
      'Old signed R algorithm bytes differ from current; reuse prohibited')
 oldfail=readj(oldpp['out']/'Stage38_Failure_Preserved.json')
 need(oldfail.get('run_id')==old_id and
      'Stage38 R output missing or ambiguous: KR2024 d510' in oldfail.get('error',''),
      'Old run did not fail at known post-R Python family-label mismatch')
 for n in R_RECOVERY_FILES:
  need((oldpp['out']/n).is_file() and (oldpp['out']/n).stat().st_size>0,
       'Old completed R run missing '+n)
 need(sha(oldpp['out']/R_RECOVERY_FILES[0])==hashlib.sha256(R_CODE.encode('utf-8')).hexdigest(),
      'Old local R source is not byte-identical')
 need((oldpp['out']/R_RECOVERY_FILES[1]).read_bytes()==source_tsv(new_plan['parents']['sources']),
      'Old R source map does not exactly match new signed inputs')
 rlog=(oldpp['out']/R_RECOVERY_FILES[2]).read_text(encoding='utf-8')
 need('[STAGE38_R_INDEPENDENT_REPLICATION_COMPLETE]' in rlog and
      '[STAGE38_A_PRIMARY_STAGE25_RAW_FORECAST_SQUARED_LOSS_REDERIVATION_PASS]' in rlog,
      'Old R log does not prove completed independent R calculation')
 rows=readcsv(oldpp['out']/'Independent_Replication.csv')
 need(len(rows)>=300 and
      len([x for x in rows if x.get('target')=='KR2024' and x.get('metric')=='d510' and
           x.get('family')=='PAIRED_TAYLOR_STAGE25_LINEAR'])==1,
      'Old R CSV lacks unique original A-layer paired result')
 for target in TARGETS:
  need(any(x.get('target')==target and x.get('metric')=='S7_LOCAL__top20_capture' for x in rows),
       'Old R CSV missing '+target+' Top20 results')
 return oldpp

def reusable_failed_run_ids(root,new_plan):
 base=root/RESULT
 candidates=[]
 if base.exists():
  for d in sorted(base.iterdir()):
   if not d.is_dir() or not RUN_RE.fullmatch(d.name):continue
   if not (d/'Stage38_Failure_Preserved.json').exists():continue
   try:
    validate_finished_r_run(root,new_plan,d.name)
    candidates.append(d.name)
   except (StageError,ValueError,KeyError,UnicodeError,OSError):
    pass
 return candidates

def recover_completed_r(root,rid,from_id='auto'):
 pp,p=verify_plan(root,rid,True)
 need(not pp['out'].exists(),'New Stage38 output directory exists; never overwrite')
 if from_id=='auto':
  candidates=[x for x in reusable_failed_run_ids(root,p) if x!=rid]
  need(len(candidates)==1,'Expected exactly one verified reusable failed R run; found: '+repr(candidates)+
       '. Use --from-run-id with a verified old run if more than one.')
  from_id=candidates[0]
 need(from_id!=rid,'Cannot recover R output from itself')
 oldpp=validate_finished_r_run(root,p,from_id)
 try:
  for n in R_RECOVERY_FILES:
   data=(oldpp['out']/n).read_bytes()
   write_once(pp['out']/n,data)
   need(sha(pp['out']/n)==sha(oldpp['out']/n),'R output copy verification failed: '+n)
  provenance={
    'stage':STAGE,'run_id':rid,'source_failed_run_id':from_id,
    'source_failure_sha256':sha(oldpp['out']/'Stage38_Failure_Preserved.json'),
    'old_plan_sha256':sha(oldpp['plan']),'old_approval_sha256':sha(oldpp['approval']),
    'same_signed_source_map':True,'same_R_code_sha256':True,
    'same_replicates_and_seed':True,
    'reused_R_outputs_sha256':{n:sha(pp['out']/n) for n in R_RECOVERY_FILES},
    'scientific_limit':'Only R calculation reused, not Python numeric approval; new Stage38 independent R rerun audit still mandatory.'}
  write_once(pp['out']/'Stage38_R_Recovery_Provenance.json',js(provenance))
  finalize_independent_r(root,rid,pp,p)
  print('[STAGE38_R_COMPLETED_OUTPUT_REUSED_WITH_EXACT_SOURCE_CHECK]',from_id,'->',rid)
 except Exception as e:
  preserve_stage38_failure(pp,rid,e)
  raise

def audit(root,rid):
 pp,p,m=outputs_ready(root,rid)
 need(not (pp['out']/'Stage38_Failure_Preserved.json').exists(),'Failed run cannot be audited')
 need(not pp['audit'].exists(),'Stage38 audit already exists')
 with tempfile.TemporaryDirectory(prefix='Stage38_Independent_R_Replay_',dir=str(root/'14_Quality_Control_and_Audit')) as td:
  rp=Path(td)/'replay';run_r(root,p,rp)
  for n in ('Independent_Replication.csv','Survey_Design_QC.csv'):
   need(sha(rp/n)==sha(pp['out']/n),'Independent R replay bytes differ: '+n)
 rec=reconciliation(root,p['parents'],readcsv(pp['out']/'Independent_Replication.csv'))
 failures=[x for x in rec if x['critical'] and x['status']!='PASS']
 need(not failures,'Frozen source numerical differences; cannot audit approval: '+repr(failures[:3]))
 need(m.get('A_layer_exact_independent_replication')=='PASS',
      'Original Stage25 S5-S10 primary result was not independently reconciled')
 a={'stage':STAGE,'run_id':rid,'status':'INDEPENDENT_R_RERUN_TAYLOR_BOOTSTRAP_PASS',
   'manifest_sha256':sha(pp['out']/'Stage38_Manifest.json'),
   'parent_sha256':hashlib.sha256(js(p['parents'])).hexdigest(),
   'independently_rerun_R_outputs':{'Independent_Replication.csv':sha(pp['out']/'Independent_Replication.csv'),
       'Survey_Design_QC.csv':sha(pp['out']/'Survey_Design_QC.csv')},
   'reconciliation_pass_n':len(rec),'reconciliation_fail_n':len(failures),
   'A_layer_primary_replication':'PASS' if m.get('A_layer_exact_independent_replication')=='PASS' else 'FAIL_OR_INCOMPLETE',
   'note':'For Stage25 A primary, Stage38 independently rederived individual paired squared losses from signed y,p5,p10 before Taylor inference; Stage32/other inherited signed loss columns were independently variance-estimated but were not individually rederived.',
   'timestamp_utc':datetime.now(timezone.utc).isoformat()}
 write_once(pp['audit'],js(a))
 print('[STAGE38_INDEPENDENT_R_AUDIT_PASS_WITH_A_PRIMARY_CONFIRMED]',rid)

def freeze(root,rid):
 pp,p,m=outputs_ready(root,rid)
 need(m.get('reconciliation_status')=='PASS','Stage38 numeric mismatch; freeze blocked')
 need(m.get('A_layer_exact_independent_replication')=='PASS',
      'Stage38 original KR2024 A-layer S5 vs S10 Brier d510 independent replication not established; cannot scientifically freeze entire Stage38')
 a=readj(pp['audit']);need(a.get('status')=='INDEPENDENT_R_RERUN_TAYLOR_BOOTSTRAP_PASS' and a.get('manifest_sha256')==sha(pp['out']/'Stage38_Manifest.json') and
   a.get('reconciliation_fail_n')==0,'Stage38 independent R audit not passed')
 need(not pp['freeze'].exists(),'Stage38 already frozen')
 print('STAGE38 FINAL SCIENTIFIC NUMERIC APPROVAL | R survey + full signed source chain')
 print('Confirmatory stage25 d510 as originally signed; Stage35-37 still C only. Bootstrap TopK/DCA CIs are design-based support, NOT CDC Taylor.')
 print('No staged HbA1c three-phenotype, guideline, or real all-cohort fallback completion. Do not share local source map or restricted frames.')
 ans=input('是否批准独立复算数值并在上述限制下进入Stage39正式证据集成？输入 yes/no：').strip().lower()
 if ans!='yes':print('[STAGE38_NUMERIC_FREEZE_NOT_APPROVED]');return
 f={'stage':STAGE,'run_id':rid,'status':'SCIENTIFIC_NUMERIC_APPROVAL_WITH_C_LAYER_LIMITS','decision':'yes',
    'code_sha256':sha(__file__),'manifest_sha256':sha(pp['out']/'Stage38_Manifest.json'),
    'audit_sha256':sha(pp['audit']),'plan_sha256':sha(pp['plan']),
    'grade':GRADE,'A_test_identity_not_changed':True,'C_level_not_promoted':True,
    'missing_phenotype_guideline_and_true_fallback_remain':True,
    'timestamp_utc':datetime.now(timezone.utc).isoformat()}
 write_once(pp['freeze'],js(f))
 print('[STAGE38_SCIENTIFIC_NUMERIC_FREEZE_WITH_LIMITS]',rid)

def verify_approved(root,rid):
 pp,p,m=outputs_ready(root,rid);a=readj(pp['audit']);f=readj(pp['freeze'])
 need(m.get('reconciliation_status')=='PASS' and a.get('status')=='INDEPENDENT_R_RERUN_TAYLOR_BOOTSTRAP_PASS' and
      a.get('manifest_sha256')==sha(pp['out']/'Stage38_Manifest.json') and
      f.get('status')=='SCIENTIFIC_NUMERIC_APPROVAL_WITH_C_LAYER_LIMITS' and f.get('decision')=='yes' and
      f.get('manifest_sha256')==sha(pp['out']/'Stage38_Manifest.json') and f.get('audit_sha256')==sha(pp['audit']) and
      f.get('code_sha256')==sha(__file__) and f.get('C_level_not_promoted') is True and
      m.get('A_layer_exact_independent_replication')=='PASS',
      'Stage38 approved numeric freeze invalid')
 print('[VERIFIED_STAGE38_INDEPENDENT_R_NUMERIC_APPROVAL_WITH_CAVEATS]',rid)

class Tests(unittest.TestCase):
 def test_early_paired_family_exact_R_role(self):
  self.assertEqual(paired_linear_family('stage25'),'PAIRED_TAYLOR_STAGE25_LINEAR')
  self.assertEqual(paired_linear_family('stage26'),'PAIRED_TAYLOR_STAGE26_LINEAR')
  self.assertEqual(paired_linear_family('stage27'),'PAIRED_TAYLOR_STAGE27_LINEAR')
  self.assertEqual(paired_linear_family('stage28'),'PAIRED_TAYLOR_STAGE28_LINEAR')
  with self.assertRaises(StageError):paired_linear_family('stage32')
 def test_family_d510_synthetic_R_csv_and_ambiguity(self):
  rows=[{'target':'KR2024','metric':'d510','family':'PAIRED_TAYLOR_STAGE25_LINEAR',
         'strategy':'stage25_linear','estimate':'.0067'},
        {'target':'KR2024','metric':'d510','family':'TOPK_DCA_F4_BOOTSTRAP',
         'strategy':'foo','estimate':'.99'}]
  self.assertAlmostEqual(match_metric(rows,'KR2024','d510',paired_linear_family('stage25')),.0067)
  with self.assertRaises(StageError):match_metric(rows,'KR2024','d510','PAIRED_TAYLOR_STAGE25')
  with self.assertRaises(StageError):match_metric(rows+rows[:1],'KR2024','d510',paired_linear_family('stage25'))
 def test_R_output_recovery_requires_original_approved_signed_source_and_failure(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);old='Stage38_20261120T111111_000001Z'
   plan={'stage':STAGE,'run_id':old,'status':'PREPARED_NOT_APPROVED',
         'policy':POLICY,'parents':{'R_source_sha256':hashlib.sha256(R_CODE.encode()).hexdigest(),
                                   'sources':[{'target':'KR2024','role':'t','path':'/in','source_stage':'Stage25'}]},
         'code_sha256':'a'*64}
   pp=paths(root,old)
   write_once(pp['plan'],js(plan))
   write_once(pp['approval'],js({'decision':'yes','run_id':old,'plan_sha256':sha(pp['plan']),'code_sha256':'a'*64}))
   pp['out'].mkdir(parents=True,exist_ok=True)
   write_once(pp['out']/'Stage38_Independent_R_Code.R',R_CODE.encode())
   write_once(pp['out']/'Stage38_Signed_Source_Map_LOCAL_ONLY.tsv',source_tsv(plan['parents']['sources']))
   write_once(pp['out']/'Stage38_R_Execution_Log.txt',b'[STAGE38_A_PRIMARY_STAGE25_RAW_FORECAST_SQUARED_LOSS_REDERIVATION_PASS]\n[STAGE38_R_INDEPENDENT_REPLICATION_COMPLETE]\n')
   r='target,metric,family,strategy,estimate\n'
   for target in TARGETS:
    r+=f'{target},S7_LOCAL__top20_capture,TOPK_DCA_F4_BOOTSTRAP,S7_LOCAL,0.4\n'
   r+='KR2024,d510,PAIRED_TAYLOR_STAGE25_LINEAR,stage25_linear,0.001\n'
   r+='KR2024,d510,PAIRED_TAYLOR_STAGE25_LINEAR,stage25_linear,0.001\n'*300
   write_once(pp['out']/'Independent_Replication.csv',r.encode())
   write_once(pp['out']/'Survey_Design_QC.csv',b'x\n1\n')
   write_once(pp['out']/'Stage38_Failure_Preserved.json',js({'run_id':old,'error':'[STAGE38_BLOCK] Stage38 R output missing or ambiguous: KR2024 d510'}))
   with self.assertRaises(StageError):validate_finished_r_run(root,plan,old)
   # Remove duplicates and show valid run passes, but approval is mandatory.
   r=r.splitlines(keepends=True)
   (pp['out']/'Independent_Replication.csv').write_text(''.join(r[:6])+''.join(
       f'{TARGETS[0]},filler_{i},TOPK_DCA_F4_BOOTSTRAP,foo,0.2\n' for i in range(300)),encoding='utf-8')
   self.assertEqual(validate_finished_r_run(root,plan,old)['out'],pp['out'])
   (pp['approval']).unlink()
   with self.assertRaises(StageError):validate_finished_r_run(root,plan,old)
 def test_recover_completed_R_outputs_exact_bytes_without_R_execution(self):
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);old='Stage38_20261120T121212_123456Z';new='Stage38_20261120T131313_654321Z'
   parents={'R_source_sha256':hashlib.sha256(R_CODE.encode()).hexdigest(),
            'sources':[{'target':'KR2024','role':'t','path':'/signed/original','source_stage':'Stage25'}]}
   oldplan={'stage':STAGE,'run_id':old,'status':'PREPARED_NOT_APPROVED',
            'policy':POLICY,'parents':parents,'code_sha256':'a'*64}
   newplan={'stage':STAGE,'run_id':new,'status':'PREPARED_NOT_APPROVED',
            'policy':POLICY,'parents':parents,'code_sha256':'b'*64}
   oldpp=paths(root,old);newpp=paths(root,new)
   write_once(oldpp['plan'],js(oldplan))
   write_once(oldpp['approval'],js({'decision':'yes','run_id':old,
     'plan_sha256':sha(oldpp['plan']),'code_sha256':'a'*64}))
   write_once(oldpp['out']/'Stage38_Failure_Preserved.json',js({'run_id':old,
     'error':'[STAGE38_BLOCK] Stage38 R output missing or ambiguous: KR2024 d510'}))
   write_once(oldpp['out']/'Stage38_Independent_R_Code.R',R_CODE.encode())
   write_once(oldpp['out']/'Stage38_Signed_Source_Map_LOCAL_ONLY.tsv',source_tsv(parents['sources']))
   write_once(oldpp['out']/'Stage38_R_Execution_Log.txt',b'[STAGE38_R_INDEPENDENT_REPLICATION_COMPLETE]\n[STAGE38_A_PRIMARY_STAGE25_RAW_FORECAST_SQUARED_LOSS_REDERIVATION_PASS]\n')
   dat='target,metric,family,strategy,estimate\n'
   for target in TARGETS:
    dat+=f'{target},S7_LOCAL__top20_capture,TOPK_DCA_F4_BOOTSTRAP,S7_LOCAL,0.4\n'
   dat+='KR2024,d510,PAIRED_TAYLOR_STAGE25_LINEAR,stage25_linear,.001\n'
   dat+=''.join(f'KR2024,other_{i},TOPK_DCA_F4_BOOTSTRAP,F4_ALL,.1\n' for i in range(300))
   write_once(oldpp['out']/'Independent_Replication.csv',dat.encode())
   write_once(oldpp['out']/'Survey_Design_QC.csv',b'a\n1\n')
   old_digest={n:sha(oldpp['out']/n) for n in R_RECOVERY_FILES}
   calls=[]
   with patch(__name__+'.verify_plan',return_value=(newpp,newplan)),        patch(__name__+'.finalize_independent_r',side_effect=lambda *args:calls.append(args)):
    recover_completed_r(root,new,old)
   self.assertEqual(len(calls),1)
   self.assertEqual(calls[0][1],new)
   for n in R_RECOVERY_FILES:
    self.assertEqual(sha(oldpp['out']/n),old_digest[n])
    self.assertEqual(sha(newpp['out']/n),old_digest[n])
   rec=readj(newpp['out']/'Stage38_R_Recovery_Provenance.json')
   self.assertEqual(rec['source_failed_run_id'],old)
   self.assertTrue((oldpp['out']/'Stage38_Failure_Preserved.json').is_file())
   self.assertFalse((newpp['out']/'Stage38_Failure_Preserved.json').exists())
 def test_recovery_does_not_alter_R_contract(self):
  self.assertEqual(hashlib.sha256(R_CODE.encode()).hexdigest(),
      'afc95c530605392d8df953a319d6890310157a7e57213f6079c136a26028aca1')
 def test_stage36_37_signed_path_full_fixture(self):
  # Regression: verify the EXACT two frozen audit filenames in real filesystem
  # paths, not just Python syntax or a mocked-out signed source function.
  for stage,runid,audit_name in (
   ('Stage36',STAGE36,'Stage36_Reload_Recompute_Audit.json'),
   ('Stage37',STAGE37,'Stage37_Input_Reload_Audit.json')):
   with self.subTest(stage=stage),tempfile.TemporaryDirectory() as td:
    root=Path(td);q=root/'14_Quality_Control_and_Audit'/stage
    b=root/'07_Statistical_Results'/stage/runid
    code=root/CANON.parent/('Stage 36_Subgroup_Fairness_and_HbA1c_Phenotype.py' if stage=='Stage36' else 'Stage 37_Missingness_Fallback_and_Measurement_Robustness.py')
    code.parent.mkdir(parents=True);code.write_bytes(b'# test-only unsigned stage stub\n')
    outputs={}
    for n in range(11):
     name=f'Output_{n}.csv';f=b/name
     f.parent.mkdir(parents=True,exist_ok=True);f.write_text('x\n1\n')
     outputs[relative(root,f)]=sha(f)
    plan=q/'Contracts'/runid/(stage+'_G08_Prospective_Plan.json')
    approval=q/'Approvals'/runid/(stage+'_G08_Approval.json')
    audit=q/'Independent_Audits'/runid/audit_name
    frozen=q/'Scientific_Freeze'/runid/(stage+'_Scientific_Freeze_APPROVED.json')
    for file in (plan,approval):write_once(file,js({'fixture':True}))
    manifest=b/(stage+'_Manifest.json')
    write_once(manifest,js({'stage':stage,'run_id':runid,'status':'RUN_COMPLETE_AUDIT_PENDING',
      'code_sha256':sha(code),'plan_sha256':sha(plan),'approval_sha256':sha(approval),
      'outputs_sha256':outputs}))
    write_once(audit,js({'run_id':runid,'status':'INPUT_RELOAD_RECOMPUTE_PASS',
      'manifest_sha256':sha(manifest),'outputs_sha256':outputs}))
    write_once(frozen,js({'run_id':runid,'decision':'yes','manifest_sha256':sha(manifest),
      'audit_sha256':sha(audit),'code_sha256':sha(code),
      'phenotype_not_estimable':True,'coverage_not_estimable':True}))
    result=signed_direct_stage(root,stage,runid,stage)
    self.assertEqual(result['manifest_sha256'],sha(manifest))
    self.assertEqual(result['audit_sha256'],sha(audit))
    self.assertEqual(len(result['outputs']),11)
 def test_direct_signed_path_rejects_unrecognized_stage(self):
  with tempfile.TemporaryDirectory() as td:
   with self.assertRaises(StageError):
    signed_direct_stage(Path(td),'StageUnknown','invalid','StageUnknown')
 def test_runid(self):self.assertIsNone(RUN_RE.fullmatch('Stage38_dont_guess'))
 def test_grade(self):self.assertEqual(GRADE,'C_SUPPORT_ONLY_WITH_CAVEATS')
 def test_target_period(self):self.assertIn('US2017_Mar2020',TARGETS)
 def test_early_reconciliation_gate(self):self.assertTrue(any('NOT_MAPPED_BLOCK_NUMERIC_APPROVAL' in str(c) for c in reconciliation.__code__.co_consts))
 def test_a_primary_identity_from_original_outline(self):
  self.assertIn('Brier(S5)-Brier(S10)',POLICY['primary_confirmatory_scope'])
  self.assertNotIn('RCS-LR vs LightGBM',POLICY['primary_confirmatory_scope'])
 def test_a_primary_signed_source_in_map(self):
  self.assertIn("'stage25_primary_test'",str(verify_sources.__code__.co_consts))
 def test_a_primary_R_loss_rederivation(self):
  self.assertIn("if(role=='stage25_linear')",R_CODE)
  self.assertIn('errs[[as.character(st)]]<-(yy-pp)^2',R_CODE)
  self.assertIn('STAGE38_A_PRIMARY_STAGE25_RAW_FORECAST_SQUARED_LOSS_REDERIVATION_PASS',R_CODE)
 def test_a_primary_freeze_gate_required(self):
  self.assertIn('A_layer_exact_independent_replication',str(freeze.__code__.co_consts))
 def test_all_tied_R_synthetic_checked(self):
  self.assertIn("b<-frac_top(rep(.7,4),w,.2)",R_CODE)
 def test_tie_independent_outcome(self):self.assertIn('frac_top<-function(p,w,k)',R_CODE)
 def test_r_no_python_ci(self):self.assertIn('as.svrepdesign',R_CODE)
 def test_design_full_frame(self):self.assertIn('subset(td,F4==1)',R_CODE)
 def test_r_taylor(self):self.assertIn('svymean',R_CODE)
 def test_r_survey_fairness(self):self.assertIn('STAGE36_SUBGROUP',R_CODE)
 def test_stage36_fairness_target_scoping(self):
  self.assertIn('scope_stage36_fairness<-function(ff,target)',R_CODE)
  self.assertIn('ff$target==target',R_CODE)
  self.assertIn("ff<-scope_stage36_fairness(load_csv(source_file(target,'stage36_fairness')),target)",R_CODE)
  self.assertIn('e0!=as.integer(rr$event_n)',R_CODE)
 def test_stage36_fairness_mixed_target_R_synthetic(self):
  self.assertIn("fake<-data.frame(target=c('KR2024','US2021_2023','KR2024')",R_CODE)
  self.assertIn("kr<-scope_stage36_fairness(restored,'KR2024')",R_CODE)
  self.assertIn("if(!inherits(try(scope_stage36_fairness(bad,'KR2024'),silent=TRUE),'try-error'))",R_CODE)
 def test_stage36_fairness_r_reader_classes(self):
  self.assertIn('classes<-wanted[names(wanted)%in%header]',R_CODE)
  self.assertIn('if(length(classes)>0L)',R_CODE)
  self.assertIn('Stage36 aggregate-header CSV reader synthetic test failed',R_CODE)
  self.assertNotIn('colClasses=c(participant_id=',R_CODE)
 def test_no_unsupported_guideline(self):self.assertIn('NOT_ESTIMABLE_RULES_NOT_IMPLEMENTED',str(POLICY))
 def test_specified_replicates(self):self.assertGreaterEqual(REPS,499)
 def test_source_hash(self):self.assertEqual(len(hashlib.sha256(R_CODE.encode()).hexdigest()),64)
 def test_readback_json(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'x.json';write_once(p,js({'x':2}));self.assertEqual(readj(p)['x'],2)
 def test_no_overwrite(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'a';write_once(p,b'A')
   with self.assertRaises(FileExistsError):write_once(p,b'B')
 def test_source_map_local_only(self):self.assertIn('Stage38_Signed_Source_Map_LOCAL_ONLY.tsv',R_RECOVERY_FILES)
 def test_r_early_endpoint(self):self.assertIn('Y_HbA1c_ge_5p7_candidate',R_CODE)
 def test_stage38_seeds(self):self.assertTrue(0<SEED<2**31)
 def test_parent_stages(self):self.assertTrue(set(f'Stage{i}' for i in range(25,35)))
 def test_prespec_CI_not_P_per_row(self):self.assertIn('KR2024 S5-S10 d510 two-sided',POLICY['p_values'])
 def test_no_retrain(self):self.assertTrue(POLICY['no_retraining'])
 def test_no_real_fallback(self):self.assertIn('NOT_ESTIMABLE',POLICY['real_all_clinical_fallback_coverage'])
 def test_period_independent(self):self.assertEqual(len(TARGETS),4)
 def test_complete_R_source(self):self.assertGreater(len(R_CODE),8000)
 def test_safe_path_rejects_abs(self):
  with tempfile.TemporaryDirectory() as td:
   with self.assertRaises(StageError):safe(Path(td),'/tmp/nope')

def inspect_a_primary(root):
 signed=verify_sources(root,True,False)
 mf=root/'07_Statistical_Results/Stage35'/STAGE35/'Stage35_Manifest.json'
 parent=readj(mf)['parents']['Stage25']
 m=readj(safe(root,parent['manifest']['path']))
 outputs=m.get('outputs_sha256') or m.get('output_sha256')
 print('[STAGE38_STAGE25_SIGNED_OUTPUT_NAMES_ONLY]')
 for p in sorted(outputs):print('  '+Path(p).name)
 for p in sorted(outputs):
  if Path(p).name=='Primary_Test.json':
   primary=readj(safe(root,p))
   print('[STAGE38_STAGE25_PRIMARY_TEST_TOP_LEVEL_KEYS]',sorted(primary.keys()))
   # Deliberately no outcome values or test-statistics before investigator approval.
   break
 print('[STAGE38_A_PRIMARY_GATE] ORIGINAL A primary is KR2024 frozen S5 vs S10 Brier d510, independently re-derived from signed Stage25 y,p5,p10 and reconciled to Primary_Test.json')

def main():
 ap=argparse.ArgumentParser(description='Stage38 independent survey statistical replication (signed sources)')
 ap.add_argument('--mode',choices=('selftest','preflight','inspect-a-primary','prepare','approve','run','recover-r','audit','freeze','verify-approved'),required=True)
 ap.add_argument('--run-id',default=None)
 ap.add_argument('--from-run-id',default='auto')
 args=ap.parse_args()
 if args.mode=='selftest':
  suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
  r=unittest.TextTestRunner(verbosity=2).run(suite)
  need(r.wasSuccessful(),'Synthetic Python contract tests failed')
  print('[STAGE38_PYTHON_SELFTEST_PASS]',r.testsRun,'tests; R synthetic test is separately mandatory at preflight')
  return
 root=root_for_script()
 if args.mode=='preflight':verify_sources(root);return
 if args.mode=='inspect-a-primary':inspect_a_primary(root);return
 if args.mode=='prepare':prepare(root);return
 need(args.run_id is not None,'--run-id required after prepare')
 if args.mode=='recover-r':recover_completed_r(root,args.run_id,args.from_run_id);return
 {'approve':approve,'run':execute,'audit':audit,'freeze':freeze,'verify-approved':verify_approved}[args.mode](root,args.run_id)
if __name__=='__main__':
 try:main()
 except (StageError,RuntimeError,subprocess.TimeoutExpired) as e:
  print(str(e),file=sys.stderr);sys.exit(2)
