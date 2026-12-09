#!/usr/bin/env Rscript
# Stage28 US2021-2023 independent R/survey temporal evaluation after approval.
# I10 common cohort is a DOMAIN of Stage09 signed PSU/strata and original GHB_L WTPH2YR; no fitting/recalibration.
suppressPackageStartupMessages(library(survey))
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==2)
input <- args[[1]]; out <- args[[2]]
stopifnot(file.exists(input),dir.exists(out))
# Stage09 signed contract: adjust lonely PSU with explicit full-frame checks.
options(survey.lonely.psu='adjust',survey.adjust.domain.lonely=TRUE)
z <- read.csv(gzfile(input), stringsAsFactors=FALSE, check.names=FALSE)
required <- c('period','participant_id','w','strata','psu','F4','y',
              'p5','p7','p10','l5','l7','l10','d510','d57','d710',
              'c5','c7','c10','logit5','logit7','logit10')
stopifnot(all(required %in% names(z)),nrow(z)>0,
          all(is.finite(z$w)),all(z$w>0),all(z$F4 %in% c(0,1)),
          length(unique(z$strata))>=2,any(z$F4==0),any(z$F4==1))
q <- z[z$F4==1,,drop=FALSE]
stopifnot(all(q$y %in% c(0,1)),length(unique(q$y))==2,
          all(is.finite(as.matrix(q[,c('l5','l7','l10','d510','d57','d710')]))),
          max(abs(q$d510-q$d57-q$d710))<1e-10)
psus <- aggregate(z$psu,list(strata=z$strata),function(x)length(unique(x)))
stopifnot(all(psus$x>=2))
# Strata-specific original PSU counts determine full-frame design degrees of freedom.
design <- svydesign(ids=~psu,strata=~strata,weights=~w,nest=TRUE,data=z)
f4 <- subset(design,F4==1) # F4 denotes common I10 eligibility in this R interface, not Korean F4
DF <- degf(design)
stopifnot(is.finite(DF),DF>=2)

# Estimation: means and paired loss differences use the same F4 domain, same weights.
results <- list()
add <- function(metric,family,estimate,se,df=DF,pvalue=NA_real_,holm=NA_real_,notes='') {
  stopifnot(length(estimate)==1)
  if(family %in% c('BRIER','TEMPORAL_EXPLORATORY_PAIRED_DIFF','AUROC','CALIBRATION_IN_THE_LARGE'))
    stopifnot(is.finite(estimate))
  if(family %in% c('BRIER','TEMPORAL_EXPLORATORY_PAIRED_DIFF'))
     stopifnot(length(se)==1,is.finite(se),se>=0)
  if(length(se)!=1||!(is.finite(se)&&se>=0)) se<-NA_real_
  ci <- if(is.finite(se)) estimate+c(-1,1)*qt(.975,df)*se else c(NA_real_,NA_real_)
  results[[length(results)+1]] <<- data.frame(metric=metric,family=family,
     estimate=estimate,se=se,df=df,lower95=ci[[1]],upper95=ci[[2]],
     p_value=pvalue,holm_p_value=holm,notes=notes,stringsAsFactors=FALSE)
}
meanstat <- function(variable) {
  obj <- svymean(as.formula(paste0('~',variable)),f4,na.rm=FALSE)
  c(estimate=unname(coef(obj)[[1]]),se=unname(SE(obj)[[1]]))
}
for (x in c('l5','l7','l10')) {
  r <- meanstat(x)
  add(sub('^l','b',x),'BRIER',r[1],r[2],notes='SURVEY_US_I10_COMMON_DOMAIN_WEIGHTED_MEAN')
}
contrasts <- c('d510','d57','d710')
cr <- lapply(contrasts,meanstat)
names(cr) <- contrasts
pval <- vapply(cr, function(v) {
  est <- as.numeric(v[[1]])
  se <- as.numeric(v[[2]])

  stopifnot(
    length(est)==1,
    length(se)==1,
    is.finite(est),
    is.finite(se),
    se>=0
  )

  if (se==0) {
    return(ifelse(abs(est)<1e-15,1,0))
  }

  unname(2*pt(-abs(est/se),DF))
}, FUN.VALUE=numeric(1))

stopifnot(identical(names(pval),contrasts))
stopifnot(is.finite(pval['d510']), pval['d510']>=0,pval['d510']<=1)
secondary_holm_open <- FALSE # US Stage28 is NONCONFIRMATORY; Stage25 is the only primary confirmatory test
h <- if (secondary_holm_open) p.adjust(pval[c('d57','d710')],method='holm') else c(NA_real_,NA_real_)
for (i in seq_along(contrasts)) {
  k<-contrasts[[i]];v<-cr[[k]]
  add(k,'TEMPORAL_EXPLORATORY_PAIRED_DIFF',v[1],v[2],
      pvalue=pval[[k]],holm=if(k=='d510') NA_real_ else h[[i-1]],
      notes=if(k=='d510') 'US_TEMPORAL_DESCRIPTIVE_NOT_CONFIRMATORY' else
        'US_TEMPORAL_DESCRIPTIVE_ONLY_NO_HOLM_GATE')
}
# Weighted AUROC, independent R ranking implementation; tie-half-credit.
weighted_auc <- function(y,p,w) {
  o<-order(p);y<-y[o];p<-p[o];w<-w[o]
  W1<-sum(w[y==1]);W0<-sum(w[y==0]);if(W1<=0||W0<=0)return(NA_real_)
  ends<-c(which(diff(p)!=0),length(p))
  st<-1;prevneg<-0;score<-0
  for (end in ends) {
    range<-st:end
    yes<-sum(w[range][y[range]==1]);no<-sum(w[range][y[range]==0])
    score<-score+yes*(prevneg+.5*no);prevneg<-prevneg+no;st<-end+1
  }
  score/(W1*W0)
}
# JKn replicates (survey design based) compute AUROC variance independently.
repfull <- as.svrepdesign(design,type='JKn',mse=TRUE)
repf4 <- subset(repfull,F4==1)
for (x in c(5,7,10)) {
  name<-paste0('p',x)
  point<-weighted_auc(q$y,q[[name]],q$w)
  stopifnot(is.finite(point),point>=0,point<=1)
  f<-function(weights,data) weighted_auc(data$y,data[[name]],weights)
  a<-tryCatch(withReplicates(repf4,theta=f,return.replicates=FALSE),error=function(e)e)
  if(inherits(a,'error')) {
    add(paste0('auc',x),'AUROC',point,NA_real_,notes='SURVEY_JKn_SE_UNAVAILABLE_NO_CI')
  } else {
    v<-as.numeric(coef(a)[1]);se<-as.numeric(SE(a)[1])
    stopifnot(is.finite(v),abs(v-point)<1e-8)
    add(paste0('auc',x),'AUROC',point,se,notes=if(is.finite(se)) 'SURVEY_JKn_REPLICATE_CI' else 'SURVEY_JKn_SE_UNAVAILABLE_NO_CI')
  }
}
for(x in c(5,7,10)) {
  citl<-meanstat(paste0('c',x))
  add(paste0('citl',x),'CALIBRATION_IN_THE_LARGE',citl[1],citl[2],
      notes='SURVEY_MEAN_Y_MINUS_P')
  # Diagnostic only: no actual predictions or frozen model are updated.
  co<-tryCatch(svyglm(as.formula(paste0('y ~ offset(logit',x,')')),
                      design=f4,family=quasibinomial()),error=function(e)e)
  if(inherits(co,'error')) {
     add(paste0('cal_int',x),'DIAGNOSTIC_CALIBRATION_INTERCEPT',NA_real_,NA_real_,
         notes='NOT_ESTIMABLE_NO_CI_NO_UPDATE')
  } else {
     se<-sqrt(diag(vcov(co)))
     add(paste0('cal_int',x),'DIAGNOSTIC_CALIBRATION_INTERCEPT',as.numeric(coef(co)[1]),
         as.numeric(se[1]),notes='SURVEY_GLM_DIAGNOSTIC_ONLY_NO_UPDATE')
  }
  sl<-tryCatch(svyglm(as.formula(paste0('y ~ logit',x)),design=f4,
                      family=quasibinomial()),error=function(e)e)
  if(inherits(sl,'error')) {
     add(paste0('cal_slope',x),'DIAGNOSTIC_CALIBRATION_SLOPE',NA_real_,NA_real_,
         notes='NOT_ESTIMABLE_NO_CI_NO_UPDATE')
  } else {
     cs<-as.numeric(coef(sl));ses<-sqrt(diag(vcov(sl)))
     if(length(cs)==2&&length(ses)==2&&is.finite(cs[2])) {
       add(paste0('cal_slope',x),'DIAGNOSTIC_CALIBRATION_SLOPE',cs[2],ses[2],
           notes='SURVEY_GLM_SLOPE_DIAGNOSTIC_ONLY_NO_UPDATE')
     } else {
       add(paste0('cal_slope',x),'DIAGNOSTIC_CALIBRATION_SLOPE',NA_real_,NA_real_,
           notes='NOT_ESTIMABLE_NO_CI_NO_UPDATE')
     }
  }
}
res<-do.call(rbind,results)
stopifnot(length(unique(res$metric))==nrow(res),
          abs(res$estimate[res$metric=='d510']-res$estimate[res$metric=='d57']-res$estimate[res$metric=='d710'])<1e-12)
write.csv(res,file.path(out,'R_Design_Metrics.csv'),row.names=FALSE,na='')
meta<-data.frame(full_frame_n=nrow(z),f4_n=nrow(q),
                 n_full_psu=length(unique(paste(z$strata,z$psu,sep='::'))),
                 n_strata=length(unique(z$strata)),design_df=DF,
                 f4_weight_sum=sum(q$w),
                 primary_gate_open=secondary_holm_open,
                 variance_method='SURVEY_DOMAIN_LINEARIZATION_PLUS_JKn_AUROC',
                 survey_version=as.character(packageVersion('survey')),
                 stringsAsFactors=FALSE)
write.csv(meta,file.path(out,'R_Design_Metadata.csv'),row.names=FALSE)
cat('[R_SURVEY_DESIGN_PASS] nUS_I10_common=',nrow(q),'df=',DF,'\n')
cat('[US_LATE_DELTA510]',pval[['d510']], 'P two-sided; delta=',cr[['d510']][[1]],'\n')
