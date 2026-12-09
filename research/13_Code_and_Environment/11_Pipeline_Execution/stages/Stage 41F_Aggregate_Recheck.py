#!/usr/bin/env python3
"""Stage41F aggregate-only descriptive re-expression. No subject records or model training."""
import argparse, csv, hashlib, json, math, shutil, zipfile
from pathlib import Path
from datetime import datetime, timezone

SRC = Path('07_Statistical_Results/Stage35/Stage35_20261120T065427_246053Z')
HASH = {'Risk_Stratification.csv':'bb8c13de88b383c8a71ced9149f0efd5fee5ec9c86d6df359a1cf7456a195057','TopK_Capture.csv':'344dc1bd707c83ab4e662a4a9a0b04690e78a1a75df8d5df02b1a577e4577b23'}
TARGETS = {'KR2024':4369,'US2015_2016':3993,'US2017_Mar2020':5887,'US2021_2023':4572}
TOL=1e-10

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def need(c,m):
    if not c: raise RuntimeError('BLOCK: '+m)
def close(a,b): return math.isclose(a,b,rel_tol=0,abs_tol=TOL)
def csvread(p):
    with p.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def writecsv(p, rows):
    with p.open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def analyze(base):
    for name,h in HASH.items():
        p=base/name;need(p.is_file(),str(p)+' missing');need(sha(p)==h,name+' hash mismatch')
    dec=csvread(base/'Risk_Stratification.csv');top=csvread(base/'TopK_Capture.csv')
    out=[]; checks=[]; cap=[]
    for t,n in TARGETS.items():
        ds=sorted([r for r in dec if r['target']==t and r['strategy']=='S5_LOCAL'],key=lambda r:int(r['risk_decile_high_to_low']))
        ts=[r for r in top if r['target']==t and r['strategy']=='S5_LOCAL']
        need([int(r['risk_decile_high_to_low']) for r in ds]==list(range(1,11)),t+' deciles incomplete')
        need(len(ts)==4,t+' capacity rows incomplete')
        need(all(int(r['n_f4'])==n for r in ds+ts),t+' cohort count mismatch')
        w=[float(r['weighted_fraction']) for r in ds]; y=[float(r['observed_event_fraction']) for r in ds]; p=[float(r['mean_prediction']) for r in ds]
        need(all(close(v,.1) for v in w) and close(sum(w),1),t+' invalid weighted fractions')
        need(all(math.isfinite(v) and 0<=v<=1 for v in y+p),t+' invalid aggregate probabilities')
        prev=sum(a*b for a,b in zip(w,y));need(prev>0,t+' zero events')
        for label,lo,hi in [('Higher',0,2),('Middle',2,4),('Lower',4,10)]:
            mass=sum(w[lo:hi]); ev=sum(a*b for a,b in zip(w[lo:hi],y[lo:hi])); pr=sum(a*b for a,b in zip(w[lo:hi],p[lo:hi]))
            out.append(dict(target=t,strategy='S5_LOCAL',relative_band=label,deciles_high_to_low=f'{lo+1}-{hi}',cohort_n_f4=n,weighted_population_fraction=mass,observed_event_fraction=ev/mass,mean_prediction=pr/mass,case_capture_fraction=ev/prev,cases_per_1000_total=1000*ev,evidence='POST_HOC_AGGREGATE_DESCRIPTIVE_NO_CI'))
        for k in range(1,5):
            matches=[r for r in ts if close(float(r['capacity']),k/10)];need(len(matches)==1,t+' capacity key mismatch')
            r=matches[0]; mass=sum(w[:k]);ev=sum(a*b for a,b in zip(w[:k],y[:k])); ppv=ev/mass;capture=ev/prev;need(ppv>0,t+' zero PPV')
            vals={'actual_fraction':mass,'capture':capture,'missed':1-capture,'PPV':ppv,'NNS':1/ppv,'prevalence':prev,'cases_per_1000':1000*ev,'weighted_event_fraction':prev,'baseline_random_expected_capture':k/10,'delta_capture_vs_random':capture-k/10}
            err=max(abs(v-float(r[key])) for key,v in vals.items());need(err<=TOL,t+' capacity mismatch '+str(k))
            checks.append(dict(target=t,capacity=k/10,metrics_compared=len(vals),max_abs_error=err,status='PASS'))
            cap.append(dict(target=t,strategy='S5_LOCAL',capacity=k/10,**vals,evidence='STAGE35_AGGREGATE_IDENTITY_RECHECK_NO_CI'))
    return out,checks,cap

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project-root',required=True,type=Path);a=ap.parse_args();root=a.project_root.resolve()
    need((root/'07_Statistical_Results/Stage41/Stage41_Registration.json').is_file(),'Stage41 registration missing')
    out,checks,cap=analyze(root/SRC)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    dest=root/'07_Statistical_Results/Stage41'/('Stage41F_Aggregate_'+stamp);dest.mkdir(parents=False,exist_ok=False)
    writecsv(dest/'Risk_Bands_S5_Local.csv',out);writecsv(dest/'Capacity_Identity_Check.csv',checks);writecsv(dest/'Capacity_S5_Local.csv',cap)
    shutil.copyfile(Path(__file__).resolve(),dest/'Stage41F_Aggregate_Recheck.py')
    manifest=dict(stage='41F',subtask='aggregate descriptive re-expression',status='PASS_PENDING_REVIEW',source_files={str(SRC/n):h for n,h in HASH.items()},bands='weighted within-target deciles 1-2, 3-4, 5-10; fractional ties inherited',cohorts=TARGETS,checks=len(checks),tolerance=TOL,max_abs_error=max(r['max_abs_error'] for r in checks),limitations=['Post-hoc descriptive analysis; no design CI','No individual band counts: boundary ties fractional','No frozen reference cutoffs or independent threshold validation','No individual-record or web-engine replay; aggregate mathematical identity only','No clinical safety or deferral validation','No public release or scientific freeze approval'],outputs_sha256={p.name:sha(p) for p in sorted(dest.iterdir())})
    (dest/'Stage41F_Aggregate_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    archive=Path.home()/'Downloads'/('Stage41F_Aggregate_Evidence_'+stamp+'.zip')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(dest.iterdir()):z.write(p,p.name)
    print('Stage41F aggregate re-expression: PASS_PENDING_REVIEW')
    print('Risk bands:',len(out),'Capacity identity checks:',len(checks),'Maximum absolute error:',manifest['max_abs_error'])
    print('Result directory:',dest,'\nEvidence ZIP:',archive)
    print('No individual records accessed. No clinical or threshold validation. No historical files modified.')
if __name__=='__main__':main()
