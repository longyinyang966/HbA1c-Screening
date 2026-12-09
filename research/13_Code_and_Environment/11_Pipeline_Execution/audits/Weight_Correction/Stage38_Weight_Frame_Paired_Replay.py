#!/usr/bin/env python3
"""Read-only paired Stage38 R replay; exports aggregates only, never replaces a freeze."""
import sys, hashlib, json, tempfile, datetime, subprocess, zipfile, importlib.util
from pathlib import Path
import pandas as pd
import numpy as np

ROOTNAME='HbA1c_Information_Algorithm_Study'
ADD='07_Statistical_Results/US2021_2023_Weight_Provenance_Addendum/20261125T161923_490984Z'
ADD_SHA='b792b75b94c501574fb6b20e58e271bb7e81776bf05fa3738fb7d58e4b924d2d'
MODULE_SHA='d7ef69e29fe013f98e72413e67e4cabc07603cacf2ba83a0d69c8a1ff3b9a08a'
CONFIG_SHA='83004aa601d5b4470c424fd40b60227c8831b72345a27b1bcc15036621aa290f'
KEYS=['target','family','strategy','metric']
QKEY=['target','source']
TABLE='Independent_Replication.csv'
QC='Survey_Design_QC.csv'

def need(ok,msg):
    if not bool(ok): raise RuntimeError(msg)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def load_module():
    p=Path.home()/'Downloads/HbA1c_Weight_Provenance_Correction/Weight_Provenance_Audit.py'
    need(p.is_file() and sha(p)==MODULE_SHA,'Previous checker absent or changed')
    need(sha(p.parent/'Frozen_Source_Pins.json')==CONFIG_SHA,'Previous source pin config changed')
    sys.dont_write_bytecode=True
    spec=importlib.util.spec_from_file_location('prior_weight_audit',p)
    mod=importlib.util.module_from_spec(spec);sys.modules[spec.name]=mod;spec.loader.exec_module(mod)
    return mod

def paired(a,b):
    need(not a.duplicated(KEYS).any() and not b.duplicated(KEYS).any(),'Duplicate result keys')
    x=a.merge(b,on=KEYS,suffixes=('_old','_new'),validate='one_to_one')
    need(len(a)==len(b)==len(x)==1810,'Result matrix mismatch')
    for c in ['estimate','se','lower95','upper95','p_value']:
        v=x[c+'_old'];u=x[c+'_new'];x[c+'_delta']=u-v
        x[c+'_changed']=~np.isclose(v,u,rtol=1e-8,atol=1e-10,equal_nan=True)
    def zero_class(lo,hi):
        return np.where(lo.isna()|hi.isna(),'MISSING',np.where(lo>0,'POSITIVE',np.where(hi<0,'NEGATIVE','INCLUDES_ZERO')))
    def p_class(p):return np.where(p.isna(),'MISSING',np.where(p<.05,'P_LT_0.05','P_GE_0.05'))
    for s in ['old','new']:
        x['ci_class_'+s]=zero_class(x['lower95_'+s],x['upper95_'+s]);x['p_class_'+s]=p_class(x['p_value_'+s])
    x['ci_class_changed']=x.ci_class_old!=x.ci_class_new
    x['p_class_changed']=x.p_class_old!=x.p_class_new
    return x

def main():
    root=Path.cwd().resolve();need(root.name==ROOTNAME,'Run from original project root')
    W=load_module();addfile=W.pin(root,ADD+'/Weight_Provenance_Addendum.json',ADD_SHA);add=W.j(addfile)
    need(add['status']=='DIFFERENCE_REVIEW_REQUIRED' and add['source_pins']==W.PINS,'Unexpected addendum')
    oldpins=W.PINS['38'];p={n:W.pin(root,r['path'],r['sha256']) for n,r in oldpins.items()};m=W.j(p['manifest']);f=W.j(p['freeze']);need(f['decision']=='yes' and f['manifest_sha256']==sha(p['manifest']) and f['audit_sha256']==sha(p['audit']) and f['run_id']==m['run_id'],'Stage38 freeze binding invalid')
    r=W.pick(root,m,'Stage38_Independent_R_Code.R');need(sha(r)==m['R_source_sha256'],'R code mismatch')
    historical=W.pick(root,m,TABLE);historical_qc=W.pick(root,m,QC)
    prior=W.pin(root,ADD+'/Stage38_Corrected_Independent_Replication.csv',add['output_sha256']['Stage38_Corrected_Independent_Replication.csv']);prior_qc=W.pin(root,ADD+'/Stage38_Corrected_Survey_Design_QC.csv',add['output_sha256']['Stage38_Corrected_Survey_Design_QC.csv'])
    raw=W.raw_weights(root);sources=m['parents']['sources'];need(len(sources)==39,'Unexpected source count');ref=None;ref_full=None;corrected_sources=[];pinned=[]
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    with tempfile.TemporaryDirectory(prefix='stage38_frame_pair_') as td:
        t=Path(td);oldmap=[];newmap=[];frames={}
        for s in sources:
            q=W.pin(root,s['relative_path'],s['sha256']);pinned.append((s['relative_path'],s['sha256']));z=q
            if s['target']==W.TARGET and (s['role'].endswith('_linear') or s['role']=='stage36_full'):
                d,fx,rep=W.fix(W.frame_read(q),raw,ref);ref=fx if ref is None else ref
                full=d[['participant_id','strata','psu']].copy();full['participant_id']=W.ids(full.participant_id);full=full.set_index('participant_id').sort_index();need(ref_full is None or full.equals(ref_full),'Positive-frame PSU mapping differs');ref_full=full if ref_full is None else ref_full
                if q not in frames:
                    z=t/f'corrected_{len(frames)}.csv.gz';d.to_csv(z,index=False,compression='gzip',float_format='%.17g');frames[q]=z
                else:z=frames[q]
                corrected_sources.append({'role':s['role'],'source_stage':s['source_stage'],'frame':rep})
            row={k:s[k] for k in ('target','role','source_stage')};oldmap.append(dict(**row,path=str(q)));newmap.append(dict(**row,path=str(z)))
        need(len(corrected_sources)==6,'Expected six US2021_2023 design roles')
        print('[FRAME_PAIR_PASS]',len(corrected_sources),'US full-frame roles; 39 signed sources',flush=True)
        env=subprocess.check_output(['Rscript','--vanilla','-e','cat(R.version.string," | survey ",as.character(packageVersion("survey")),"\\n"); print(RNGkind()); print(sessionInfo())'],text=True)
        results={};qcs={}
        for label,rows in [('OldFrame',oldmap),('CorrectedFrame',newmap)]:
            mp=t/(label+'.tsv');pd.DataFrame(rows,columns=['target','role','path','source_stage']).to_csv(mp,sep='\t',index=False);dd=t/label;dd.mkdir()
            print('[R_REPLAY_START]',label,'reps=499 seed=20261120',flush=True)
            W.rrun(r,[mp,dd,499,20261120,'real']);results[label]=pd.read_csv(dd/TABLE);qcs[label]=pd.read_csv(dd/QC)
            print('[R_REPLAY_COMPLETE]',label,len(results[label]),flush=True)
        # All source files are checked again; only temporary copies were modified.
        for rel,h in pinned:W.pin(root,rel,h)
        for rec in oldpins.values():W.pin(root,rec['path'],rec['sha256'])
        W.pick(root,m,TABLE);W.pick(root,m,QC);W.pick(root,m,'Stage38_Independent_R_Code.R');W.pin(root,ADD+'/Weight_Provenance_Addendum.json',ADD_SHA)
        h=pd.read_csv(historical);hq=pd.read_csv(historical_qc);old=results['OldFrame'];new=results['CorrectedFrame']
        exp=hq.copy();exp.loc[exp.target.eq(W.TARGET),'n_full']=6750
        comp={'historical_vs_old_frame':W.compare(h,old,KEYS),'prior_corrected_vs_new_frame':W.compare(pd.read_csv(prior),new,KEYS),'historical_qc_vs_old':W.compare(hq,qcs['OldFrame'],QKEY),'expected_qc_vs_new':W.compare(exp,qcs['CorrectedFrame'],QKEY),'prior_corrected_qc_vs_new':W.compare(pd.read_csv(prior_qc),qcs['CorrectedFrame'],QKEY),'old_vs_new':W.compare(old,new,KEYS)}
        delta=paired(old,new);changed=delta[['estimate_changed','se_changed','lower95_changed','upper95_changed','p_value_changed']].any(axis=1)
        outside=int((changed&~delta.target.eq(W.TARGET)).sum());linear=int((changed&delta.method_old.str.contains('TAYLOR',na=False)).sum());point=int(delta.estimate_changed.sum());pflip=int(delta.p_class_changed.sum());ciflip=int(delta.ci_class_changed.sum())
        baseline=all(comp[k]['match'] for k in comp if k!='old_vs_new');schema_stable=all(comp['old_vs_new']['columns'][c]['mismatch']==0 for c in ['df','method','status','n_f4'])
        status='FRAME_CHANGE_ISOLATED_REVIEW_REQUIRED' if baseline and outside==linear==point==0 and schema_stable else 'ATTRIBUTION_UNRESOLVED_REVIEW_REQUIRED'
        dest=root/'07_Statistical_Results/Stage38_Weight_Frame_Paired_Replay'/stamp;dest.mkdir(parents=True,exist_ok=False)
        tables={'Old_Frame_Independent_Replication.csv':old,'Corrected_Frame_Independent_Replication.csv':new,'Old_Frame_Survey_Design_QC.csv':qcs['OldFrame'],'Corrected_Frame_Survey_Design_QC.csv':qcs['CorrectedFrame'],'Paired_Result_Differences.csv':delta,'CI_or_P_Classification_Changes.csv':delta.loc[delta.ci_class_changed|delta.p_class_changed]}
        hashes={}
        for name,df in tables.items():
            path=dest/name;df.to_csv(path,index=False);hashes[name]=sha(path)
        doc={'status':status,'source_run_id':m['run_id'],'source_manifest_sha256':sha(p['manifest']),'source_freeze_sha256':sha(p['freeze']),'prior_addendum_sha256':ADD_SHA,'checker_sha256':sha(Path(__file__)),'R_source_sha256':sha(r),'R_runtime':env,'replicates':499,'seed':20261120,'comparisons':comp,'corrected_sources':corrected_sources,'changed_rows':int(changed.sum()),'outside_latest_US_changed_rows':outside,'Taylor_changed_rows':linear,'point_estimate_changed_rows':point,'nominal_p_class_changes':pflip,'CI_zero_class_changes':ciflip,'output_sha256':hashes,'scope':'Same signed R code, seed and inputs except corrected latest-US full design files; no mechanism attribution beyond changed input frame/serialization; no model retraining; not a new scientific freeze.'}
        record=dest/'Paired_Replay_Report.json';record.write_text(json.dumps(doc,indent=2,allow_nan=False))
        archive=Path.home()/'Downloads'/f'HbA1c_Stage38_Weight_Frame_Paired_Replay_{stamp}.zip'
        with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as zz:
            for name in [record.name,*hashes]:zz.write(dest/name,name)
        for k,v in comp.items():print('[COMPARE]',k,v['match'],flush=True)
        print('[DIFFERENCES]',int(changed.sum()),'outside_US',outside,'Taylor',linear,'points',point,'P_class',pflip,'CI_class',ciflip,flush=True)
        print('['+status+']',dest,flush=True);print('[AGGREGATE_ONLY_ZIP]',archive,flush=True)
        if not baseline or outside or linear or point or not schema_stable:sys.exit(2)
if __name__=='__main__':
    try:main()
    except Exception as exc:sys.exit('[STOP] '+str(exc))
