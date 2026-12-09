#!/usr/bin/env python3
"""Read a frozen Stage38G run and replay only US2021_2023; never modify its files."""
import argparse
import importlib.util
import itertools
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

T = 'US2021_2023'
LAB = '02_Raw_Data_READ_ONLY/NHANES/2021_2023/GHB_L.xpt'
LAB_SHA = '67aee0353160e2392dc0a33bece99b90764a630c76d82415ac4639105ad9dd03'
FRAME_SHA = '8de30846768feb19c27a86815ab92d749a95645f77eeb6a773f07abdcb69a32b'
FILES = {
    'Paired_Contrasts.csv': (['target','metric','family','contrast'], 1800,450),
    'Joint_Rebound.csv': (['target','role','algorithm','triple'],72,18),
    'Cell_Estimates_CI.csv': (['target','role','algorithm','information_set','metric'],720,180),
    'DCA_Paired_Descriptive_CI.csv': (['target','threshold','family','contrast'],2496,624),
}

def must(ok, msg):
    if not ok:
        raise ValueError(msg)

def numeric_ids(x):
    a = pd.to_numeric(x, errors='raise').to_numpy(float)
    must(np.isfinite(a).all() and np.all((a > 0) & (a < 1e12) & (a == np.floor(a))), 'invalid SEQN')
    ix = pd.Index(a.astype('int64'))
    must(ix.is_unique, 'duplicate SEQN')
    return ix

def correction(full,pos,w,lab):
    raw = pd.Series(pd.to_numeric(lab.WTPH2YR,errors='raise').to_numpy(float),index=numeric_ids(lab.SEQN))
    zero = (raw == 0) | np.isclose(raw,5.397605346934028e-79,atol=0,rtol=1e-12)
    posraw = raw.between(4391.822,241729)
    must((len(raw),int(posraw.sum()),int(zero.sum())) == (7199,6750,449) and (posraw | zero).all(), 'CDC weight distribution did not match')
    keys = numeric_ids(full.participant_id)
    must(keys.sort_values().equals(raw.index.sort_values()), 'signed design SEQN set differs from raw laboratory file')
    keep = posraw.reindex(keys).to_numpy()
    must(len(pos)==4572 and keep[pos].all() and full.F4.eq(1).sum()==len(pos) and full.F4.iloc[pos].eq(1).all(), 'F4 domain changed')
    must(np.allclose(w,raw.reindex(keys).to_numpy()[pos],rtol=1e-12,atol=0), 'Stage38G F4 weights disagree with raw WTPH2YR')
    new = full.loc[keep].reset_index(drop=True)
    newpos = pd.Index(numeric_ids(new.participant_id)).get_indexer(keys[pos])
    must((newpos>=0).all(), 'lost F4 participant')
    pd.testing.assert_frame_equal(full.iloc[pos].reset_index(drop=True),new.iloc[newpos].reset_index(drop=True),check_exact=True)
    pairs = lambda d: set(d[['strata','psu']].itertuples(index=False,name=None))
    must(len(pairs(full)) == 30 and pairs(full) == pairs(new), 'occupied nested PSU set changed')
    return new,newpos

def infer(G, des, y, P):
    L = (P-y[:,None])**2
    be, bc = des.taylor(L)
    re, rc = G.rank_cov(des,y,P)
    metrics = [('brier',be,bc),('auroc',re[0],rc[0])]
    metrics += [(f'capture_{int(q*100)}',re[k+1],rc[k+1]) for k,q in enumerate(G.CAPS)]
    eye = np.eye(30)
    rows, reb, cells, dca = [], [], [], []
    reg = G.contrasts()
    for name,e,c in metrics:
        for fam,label,v in reg:
            u = -v if name != 'brier' and fam != 'cross_minus_local' else v
            rows.append(dict(target=T,metric=name,family=fam,contrast=label,grade=G.GRADE,**G.stats(e,c,u,des.df)))
        for j,(role,m,i) in enumerate(G.CELLS):
            q = G.stats(e,c,eye[j],des.df); q.pop('p')
            cells.append(dict(target=T,role=role,algorithm=m,information_set=i,grade=G.GRADE,metric=name,**q))
    for r,m in itertools.product(G.ROLES,G.METHODS):
        for i,j,k in zip(G.LEVELS,G.LEVELS[1:],G.LEVELS[2:]):
            v = eye[G.IDX[r,m,j]]-eye[G.IDX[r,m,i]]
            u = eye[G.IDX[r,m,j]]-eye[G.IDX[r,m,k]]
            a,b = G.stats(be,bc,v,des.df),G.stats(be,bc,u,des.df)
            p1 = G.student.sf(a['estimate']/a['se'],des.df) if a['se']>0 else np.nan
            p2 = G.student.sf(b['estimate']/b['se'],des.df) if b['se']>0 else np.nan
            reb.append(dict(target=T,role=r,algorithm=m,triple=f'{i}->{j}->{k}',worsening=a['estimate'],worsening_se=a['se'],recovery=b['estimate'],recovery_se=b['se'],p_worsening=p1,p_recovery=p2,p_joint=max(p1,p2) if np.isfinite([p1,p2]).all() else np.nan,point_rebound=a['estimate']>0 and b['estimate']>0,df=des.df,grade=G.GRADE))
    for h in G.E.THRESHOLDS:
        X = (P>=h)*(y[:,None]-(1-y[:,None])*h/(1-h))
        ee,cc = des.taylor(X)
        for fam,label,v in reg:
            if fam in ['adjacent','cross_minus_local']:
                s = G.stats(ee,cc,-v if fam=='adjacent' else v,des.df); s.pop('p')
                dca.append(dict(target=T,threshold=h,family=fam,contrast=label,grade=G.GRADE,**s))
    return dict(zip(FILES,map(pd.DataFrame,(rows,reb,cells,dca)))),(L,be,bc)

def align(left,right,keys,want):
    a=left.set_index(keys,verify_integrity=True)
    b=right.set_index(keys,verify_integrity=True)
    must(len(a)==len(b)==want and a.index.isin(b.index).all(), 'keyed result matrix mismatch')
    return a,b.reindex(a.index)

def compare(a,b,rtol,atol):
    must(set(a.columns)==set(b.columns), 'column mismatch')
    findings={}
    for c in a.columns:
        if pd.api.types.is_numeric_dtype(a[c]) and not pd.api.types.is_bool_dtype(a[c]):
            x,z=a[c].to_numpy(float),b[c].to_numpy(float)
            finite=np.isfinite(x)&np.isfinite(z)
            findings[c]=dict(outside_tolerance=int((~np.isclose(x,z,rtol=rtol,atol=atol,equal_nan=True)).sum()),
                             max_abs_delta=float(np.max(np.abs(x[finite]-z[finite]))) if finite.any() else None)
        else:
            eq=a[c].eq(b[c]).fillna(False)|(a[c].isna()&b[c].isna())
            findings[c]=dict(outside_tolerance=int((~eq).sum()))
    return findings

def adjust(G,d,name):
    if name=='Paired_Contrasts.csv':
        d['p_holm']=d.groupby(['metric','family'],sort=False).p.transform(G.holm)
    if name=='Joint_Rebound.csv':
        d['p_holm']=G.holm(d.p_joint)
    return d

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run-id',default='Stage38G_20261125T104952_627996Z')
    args=ap.parse_args()
    root=Path.cwd()
    gs=root/'13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 38G_Information_Gain_and_Non_Monotonic_Response_Inference.py'
    must(gs.is_file(),'run from the project root containing the signed Stage38G code')
    # Reject foreign or edited installed scripts before importing/executing them.
    import hashlib
    must(hashlib.sha256(gs.read_bytes()).hexdigest()=='3f2ba1b756003c8fd60abd893ebdf759b23d70e5c32d308252e3ab938cc7a61f','installed G differs from the inspected Stage38G ZIP; stop and check version')
    sys.dont_write_bytecode=True
    sp=importlib.util.spec_from_file_location('stage38g_readonly_replay',gs)
    G=importlib.util.module_from_spec(sp); sys.modules[sp.name]=G; sp.loader.exec_module(G)
    p, pl, manifest=G.verified(root,args.run_id)
    audit=G.D.readj(p['audit']); freeze=G.D.readj(p['freeze'])
    mh=G.D.sha(p['manifest']); ah=G.D.sha(p['audit'])
    must(audit.get('run_id')==args.run_id and audit.get('status')=='PASS_R_BRIER_COVARIANCE_AND_SAME_CODE_REPLAY' and audit.get('manifest_sha256')==mh,'frozen G audit invalid')
    must(freeze.get('run_id')==args.run_id and freeze.get('decision')=='yes' and freeze.get('manifest_sha256')==mh and freeze.get('audit_sha256')==ah,'G freeze invalid')
    must(pl['full'][T]['sha256']==FRAME_SHA, 'unexpected latest US frame hash')
    lab=pd.read_sas(G.D.pinned(root,(LAB,LAB_SHA)),format='xport')
    full,pos,y,w,P=G.load_target(root,pl,T)
    new,newpos=correction(full,pos,w,lab)
    olddes,newdes=G.Design(full,pos,w),G.Design(new,newpos,w)
    must(olddes.df==newdes.df==15 and olddes.n==newdes.n==30,'design df/PSUs changed')
    must(np.array_equal(olddes.groups,newdes.groups),'F4 PSU mapping changed')
    oldrep,newrep=list(olddes.replicate_weights()),list(newdes.replicate_weights())
    must(len(oldrep)==len(newrep)==30 and all(a==b and np.array_equal(x,z) for (x,a),(z,b) in zip(oldrep,newrep)),'JKn F4 replicate weights changed')
    print('[FRAME_PASS] 7199 -> 6750; F4 4572; PSUs 30; df 15; all 30 JKn weights match',flush=True)
    oldreplay,_=infer(G,olddes,y,P)
    out, (L,be,bc)=infer(G,newdes,y,P)
    G.r_check(new,newpos,L,be,bc,newdes.df)
    print('[R_AUDIT_PASS] corrected Brier estimate and covariance',flush=True)
    results={}; summary={}
    for name,(keys,n,nu) in FILES.items():
        f=p['r']/name
        must(G.D.relative(root,f) in manifest['outputs'],'file is not signed by original G manifest')
        old=pd.read_csv(f,float_precision='round_trip')
        must(len(old)==n,'original result count mismatch '+name)
        us=old.loc[old.target.eq(T)].drop(columns=['p_holm'],errors='ignore')
        a,b=align(us,oldreplay[name],keys,nu)
        baseline=compare(a,b,rtol=1e-9,atol=1e-12)
        must(all(z['outside_tolerance']==0 for z in baseline.values()), 'cannot reproduce the frozen 7199-row result: '+name)
        x,z=align(oldreplay[name],out[name],keys,nu)
        direct=compare(x,z,rtol=0,atol=0)
        must(all(q['outside_tolerance']==0 for q in direct.values()),'frame-only exact replay mismatch: '+name)
        c=old.set_index(keys,verify_integrity=True)
        for col in z.columns:
            c.loc[z.index,col]=z[col].to_numpy()
        c=adjust(G,c.reset_index()[old.columns],name)
        a,b=align(old,c,keys,n)
        delta=compare(a,b,rtol=1e-9,atol=1e-12)
        flips=0
        if 'p_holm' in a:
            flips=int((a.p_holm.lt(.05)!=b.p_holm.lt(.05)).sum()+(a.p_holm.isna()!=b.p_holm.isna()).sum())
        must(flips==0 and all(q['outside_tolerance']==0 for q in delta.values()),'frozen result reconciliation mismatch: '+name)
        summary[name]={'total_rows':n,'latest_US_rows':nu,'holm_decision_or_missing_changes':flips,'reconciliation_to_frozen':delta}
        results[name]=c
        print('[MATCH]', name, f'{nu} latest-US / {n} total; Holm changes: {flips}',flush=True)

    now=datetime.now(timezone.utc)
    dest=root/'07_Statistical_Results/Stage38G_US2021_2023_Weight_Recheck'/now.strftime('%Y%m%dT%H%M%S_%fZ')
    dest.mkdir(parents=True,exist_ok=False)
    sums={}
    for name,d in results.items():
        f=dest/name
        with f.open('xb') as h: h.write(G.csv(d))
        sums[name]=G.D.sha(f)
    doc=dict(status='PASS_FRAME_ONLY_INFERENCE_MATCH',source_run_id=args.run_id,source_manifest_sha256=mh,
             source_freeze_sha256=G.D.sha(p['freeze']),checker_sha256=G.D.sha(Path(__file__)),
             code_sha256=G.D.sha(gs),R_environment=pl['r_environment'],old_frame_sha256=FRAME_SHA,
             raw_lab_sha256=LAB_SHA,old_n=7199,positive_frame_n=6750,F4_n=4572,PSUs=30,df=15,
             r_brier_covariance='PASS',holm_families='recomputed across all four targets',
             output_sha256=sums,tables=summary,scope='US2021_2023 only; no participant records exported; not a new official freeze')
    with (dest/'Weight_Recheck.json').open('x',encoding='utf8') as f: json.dump(doc,f,indent=2,allow_nan=False)
    print('[PASS_FRAME_ONLY_INFERENCE_MATCH]',dest.relative_to(root))
    print('Original frozen files were not modified.')

if __name__=='__main__':
    try:
        main()
    except Exception as e:
        sys.exit('[STOP] '+str(e))
