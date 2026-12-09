#!/usr/bin/env Rscript
# SUPPLEMENTARY ADDENDUM -- UNSIGNED / POST-HOC SUPPORTIVE ANALYSIS
# Original Stage38 R source SHA256: afc95c530605392d8df953a319d6890310157a7e57213f6079c136a26028aca1
# Original frozen Stage38 and Stage39 outputs MUST NOT be overwritten.
# This is a forked read-only rerun with one additional Top-20%% paired contrast.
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
 for(pair in list(c('S7_LOCAL','S5_LOCAL'),c('S10_LOCAL','S5_LOCAL'),
                  c('S7_LOCAL','S10_LOCAL'))){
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
# The only newly requested contrast, exported on its own. No participant rows.
addon_key<-'CONTRAST__S7_LOCAL_MINUS_S10_LOCAL__top20_capture'
addon<-out_rows[out_rows$family=='TOPK_DCA_F4_BOOTSTRAP' & out_rows$metric==addon_key,,drop=FALSE]
expected_targets<-c('KR2024','US2015_2016','US2017_Mar2020','US2021_2023')
if(nrow(addon)!=4L||anyDuplicated(addon$target)||!setequal(addon$target,expected_targets)||
   any(addon$status!='ESTIMABLE')||any(!is.finite(addon$estimate))||
   any(!is.finite(addon$se))||any(!is.finite(addon$p_value))){
 stop('Addendum S7-S10 paired inference missing, invalid or not estimable')
}
addon<-addon[match(expected_targets,addon$target),,drop=FALSE]
write.csv(addon,file.path(outdir,'S7_vs_S10_Top20_Paired_Inference.csv'),row.names=FALSE,na='')
cat('[STAGE38_S7_S10_TOP20_ADDENDUM_COMPLETE]',nrow(addon),'aggregate rows; original signed outputs untouched\n')
cat('[STAGE38_R_INDEPENDENT_REPLICATION_COMPLETE]',nrow(out_rows),'results,',nrow(out_qc),'design checks\n')