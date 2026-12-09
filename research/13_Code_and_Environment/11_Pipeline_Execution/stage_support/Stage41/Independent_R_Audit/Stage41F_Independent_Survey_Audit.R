# Stage41F-1b independent design-based audit. No Python estimator is called.
# Read the eight frozen CSV.gz files directly. No participant-level output.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==2)
config_path <- args[1]; out <- args[2]
options(digits=17, warn=1, survey.lonely.psu="fail", survey.adjust.domain.lonely=FALSE,
        survey.ultimate.cluster=TRUE)
need <- function(ok, msg) if (!isTRUE(ok)) stop(msg, call.=FALSE)
need(requireNamespace("survey", quietly=TRUE), "BLOCKED: survey package missing")
need(requireNamespace("jsonlite", quietly=TRUE), "BLOCKED: jsonlite package missing")
cfg <- jsonlite::fromJSON(config_path, simplifyVector=FALSE)
env <- list(R=as.character(getRversion()), survey=as.character(packageVersion("survey")),
            jsonlite=as.character(packageVersion("jsonlite")))
writeLines(capture.output(sessionInfo()), file.path(out,"R_Session_Info.txt"))
jsonlite::write_json(env, file.path(out,"R_Environment.json"), auto_unbox=TRUE, pretty=TRUE)
need(identical(env$R,cfg$r_environment$R) && identical(env$survey,cfg$r_environment$survey) &&
     identical(env$jsonlite,cfg$r_environment$jsonlite), "BLOCKED: R or package version differs from archived environment; review before proceeding")
# Full sample retained; numerator and denominator contributions are zero outside domain.
# svyratio uses the survey package variance machinery, with no finite population correction.
ratio <- function(d, num, den) {
  d$variables$num <- as.numeric(num); d$variables$den <- as.numeric(den)
  df <- survey::degf(d)
  need(is.finite(df) && df>0, "Invalid survey df")
  if (sum(d$variables$w*d$variables$den)<=0) {
    return(c(estimate=NA_real_,se=NA_real_,lower95=NA_real_,upper95=NA_real_,df=df))
  }
  rr <- survey::svyratio(~num,~den,d,na.rm=FALSE)
  est <- as.numeric(coef(rr)); se <- as.numeric(survey::SE(rr))
  need(length(est)==1 && length(se)==1 && is.finite(est) && is.finite(se) && se>=0 && est>=-1e-12 && est<=1+1e-12,"Invalid ratio")
  if (se==0 || est==0 || est==1) return(c(estimate=est,se=se,lower95=NA_real_,upper95=NA_real_,df=df))
  # Explicit t-Wald CI and clipping to match the locked evaluation protocol, not default normal CI.
  ci <- as.numeric(confint(rr, level=.95, df=df))
  expected <- est+c(-1,1)*qt(.975,df)*se
  need(length(ci)==2 && max(abs(ci-expected))<1e-12,"survey confint t-Wald mismatch")
  c(estimate=est,se=se,lower95=max(0,ci[1]),upper95=min(1,ci[2]),df=df)
}
# Synthetic fixtures: known stratified variance and domain with zero contribution PSUs.
toy <- data.frame(strata=c("a","a","b","b"),psu=c("1","2","1","2"),w=rep(1,4))
td <- survey::svydesign(ids=~psu,strata=~strata,weights=~w,data=toy,nest=TRUE)
a <- ratio(td,c(1,0,0,1),rep(1,4)); b <- ratio(td,c(1,0,0,0),c(1,1,0,0))
need(abs(a['estimate']-.5)<1e-12 && abs(a['se']-sqrt(.125))<1e-12 && a['df']==2 &&
     abs(b['estimate']-.5)<1e-12 && abs(b['se']-.5)<1e-12,"Synthetic survey selftest failed")
write.csv(rbind(data.frame(test="full_design",t(a)),data.frame(test="zero_domain_psus",t(b))),file.path(out,"R_Synthetic_Selftest.csv"),row.names=FALSE)
cat("R survey synthetic selftest: PASS\n")
allowed <- list(KR2024=c("2024","KNHANES_2024"),US2015_2016=c("2015_2016","2015-2016"),
 US2017_Mar2020=c("2017_Mar2020","2017-Mar2020","2017-2020Mar","2017_2020_03","2017-2020-03","2017-March2020"),
 US2021_2023=c("2021_2023","2021-2023"))
readcols <- function(path,cols) {
  z <- read.csv(gzfile(path), colClasses="character", check.names=FALSE, na.strings=c("","NA","NaN"),
                strip.white=FALSE, stringsAsFactors=FALSE)
  need(!anyDuplicated(names(z)) && all(cols %in% names(z)),"Frozen file schema mismatch")
  z[,cols,drop=FALSE]
}
num <- function(x) {v <- suppressWarnings(as.numeric(x));need(all(is.finite(v)),"Nonfinite numeric input");v}
keycheck <- function(z,target) {
  need(all(!is.na(z$period) & trimws(z$period) %in% allowed[[target]]),"Invalid period")
  need(all(!is.na(z$participant_id) & nzchar(z$participant_id)) && !anyDuplicated(z$participant_id),"Invalid or duplicate participant key")
}
Y <- "Y_HbA1c_ge_5p7_candidate"
results <- list(); qc <- list()
for (target in names(cfg$targets)) {
  spec <- cfg$targets[[target]]; ctry <- spec$country
  pn <- paste0("p_S5_",ctry); wn <- if(ctry=="KR") "evaluation_weight_25" else "evaluation_weight"
  lo <- cfg$thresholds[[ctry]]$P60; hi <- cfg$thresholds[[ctry]]$P80
  need(is.finite(lo) && is.finite(hi) && lo>=0 && hi<=1 && lo<hi,"Invalid locked thresholds")
  d <- readcols(spec$predictions,c("period","participant_id",Y,pn,wn,"survey_stratum_key","survey_psu_key"))
  f <- readcols(spec$full_design,c("period","participant_id","strata","psu","w","F4"))
  keycheck(d,target); keycheck(f,target)
  need(nrow(d)==spec$n && nrow(f)==spec$full_n,"Cohort size mismatch")
  f$w <- num(f$w); f$F4 <- num(f$F4)
  y <- num(d[[Y]]); p <- num(d[[pn]]); w2 <- num(d[[wn]])
  need(all(f$F4 %in% c(0,1)) && all(y %in% c(0,1)) && all(p>=0 & p<=1) && all(f$w>0) && all(w2>0),"Invalid outcome, probability, weight or domain")
  need(all(!is.na(f$strata) & nzchar(trimws(f$strata))) && all(!is.na(f$psu) & nzchar(trimws(f$psu))),"Invalid survey keys")
  idx <- match(f$participant_id,d$participant_id); domain <- f$F4==1
  need(identical(!is.na(idx),domain) && sum(domain)==spec$n,"F4 membership mismatch")
  ii <- idx[domain]
  need(all(abs(f$w[domain]-w2[ii]) <= 1e-6+1e-8*abs(w2[ii])) &&
       all(trimws(f$strata[domain])==trimws(d$survey_stratum_key[ii])) &&
       all(trimws(f$psu[domain])==trimws(d$survey_psu_key[ii])),"Weight or design key mismatch")
  f$y <- f$p <- numeric(nrow(f)); f$y[domain] <- y[ii]; f$p[domain] <- p[ii]
  band <- rep("outside",nrow(f)); band[domain] <- ifelse(p[ii]<lo,"low",ifelse(p[ii]<hi,"middle","high"))
  keys <- unique(f[,c("strata","psu")]); n_psu <- table(keys$strata)
  need(all(n_psu>=2),"Singleton full-frame stratum")
  design <- survey::svydesign(ids=~psu,strata=~strata,weights=~w,data=f,nest=TRUE)
  df <- survey::degf(design)
  need(df==nrow(keys)-length(n_psu) && df==spec$df,"Design df mismatch")
  qc[[target]] <- data.frame(target=target,n_f4=sum(domain),full_frame_n=nrow(f),strata_n=length(n_psu),psu_n=nrow(keys),df=df,
     weight_sum_f4=sum(f$w[domain]),equal_p60=sum(p==lo),equal_p80=sum(p==hi),near_p60_1e15=sum(abs(p-lo)<=1e-15),near_p80_1e15=sum(abs(p-hi)<=1e-15))
  for (bname in c("low","middle","high")) {
    s <- as.numeric(band==bname); e <- as.numeric(domain)*f$y
    defs <- list(coverage=list(s,domain),observed_prevalence=list(s*f$y,s),case_capture=list(s*f$y,e),mean_prediction=list(s*f$p,s))
    for (metric in names(defs)) {
      x <- ratio(design,defs[[metric]][[1]],defs[[metric]][[2]])
      status <- if(is.na(x['estimate'])) "EMPTY_DENOMINATOR" else if(is.na(x['lower95'])) "DEGENERATE_OR_BOUNDARY" else "CONDITIONAL_TAYLOR_WALD"
      results[[length(results)+1]] <- data.frame(target=target,model_id=paste0("S5_",ctry),band=bname,n_band=sum(s),metric=metric,P60=lo,P80=hi,t(x),ci_status=status)
    }
  }
  cat(target,": n=",sum(domain)," full=",nrow(f)," df=",df,"\n",sep="")
}
write.csv(do.call(rbind,results),file.path(out,"R_Independent_Results.csv"),row.names=FALSE,na="")
write.csv(do.call(rbind,qc),file.path(out,"R_Survey_Design_QC.csv"),row.names=FALSE)
cat("R independent statistics generated; comparison pending.\n")
