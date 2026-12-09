#!/usr/bin/env python3
"""Read-only historical + corrected Stage36/37 descriptive replay.
Uses pinned original compute functions. Only aggregate evidence leaves memory.
No approval, no replacement of Current, no training, no new design-based inference.
"""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, importlib.util, io, json, gzip, sys, zipfile
import numpy as np
import pandas as pd

ROOT = (Path.home()/'Desktop/科研/HbA1c_Information_Algorithm_Study').resolve()
S = ROOT/'07_Statistical_Results'
Q = ROOT/'14_Quality_Control_and_Audit'
C = ROOT/'13_Code_and_Environment/11_Pipeline_Execution/stages'
T = 'US2021_2023'
RAW_SHA = '67aee0353160e2392dc0a33bece99b90764a630c76d82415ac4639105ad9dd03'
PINS = {
 36: ('Stage36_20261120T083728_339142Z','Stage 36_Subgroup_Fairness_and_HbA1c_Phenotype.py','fce766839159f8d732e38edc8164a40fc2fd4456d6190f831f539c0c173dcc1e','49bfa03e25ebac0752dfaa1f20b84d5e386ba1e40e87b12b3aad176b64183538','29a4d4d189237ff4c7601133e68f1e34b3af289b052cfa28905fcb3d10776e49'),
 37: ('Stage37_20261120T090827_548411Z','Stage 37_Missingness_Fallback_and_Measurement_Robustness.py','9a025ecee226dcefdc72a0a7540379461f6d1f7aab683f831e465dae2bf99408','fbd3046399718ab4de110abdf7e281dfe18bf98f93262b0fdeca78afab92c8e7','dd69f1aee6ab9e22a22c8fa92d67dbb526771326739f407b5cc55c426d1a5a92')}
CURRENT = S/'Stage39/Current/Reporting/Approved_Reporting_Sources.json'
CURRENT_SHA = 'ca5c03e3faec6482d1ff2796ccfb1e7e2632ee818d16f28cdb527555145eb17d'

def need(ok,msg):
    if not ok: raise RuntimeError(str(msg))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''): h.update(b)
    return h.hexdigest()
def digest(b): return hashlib.sha256(b).hexdigest()
def pin(p,h):
    need(p.is_file(),f'Missing file: {p}')
    need(sha(p)==h,f'Frozen hash mismatch: {p}')
def readj(p): return json.loads(p.read_text(encoding='utf-8'))
def close(a,b): return np.allclose(a,b,rtol=1e-8,atol=1e-10,equal_nan=False)
def load(stage):
    rid,name,ch,mh,fh=PINS[stage]; base=S/f'Stage{stage}'/rid
    src=C/name; man=base/f'Stage{stage}_Manifest.json'
    freeze=Q/f'Stage{stage}/Scientific_Freeze'/rid/f'Stage{stage}_Scientific_Freeze_APPROVED.json'
    pin(src,ch); pin(man,mh); pin(freeze,fh)
    m=readj(man); f=readj(freeze)
    need(m['code_sha256']==ch and f['code_sha256']==ch and f['manifest_sha256']==mh and f['decision']=='yes','Freeze binding mismatch')
    for rel,h in m['outputs_sha256'].items(): pin(ROOT/rel,h)
    spec=importlib.util.spec_from_file_location(f'frozen_stage{stage}',src)
    mod=importlib.util.module_from_spec(spec)
    # Avoid writing __pycache__ in project.
    sys.dont_write_bytecode=True
    spec.loader.exec_module(mod)
    mod.verify_approved(ROOT,rid)
    return mod,base,m

def raw_weights():
    matches=[]
    for p in ROOT.rglob('*'):
        if not p.is_file() or any(x in p.parts for x in ('.venv','.git','__pycache__')): continue
        if ('ghb' in p.name.lower() or p.suffix.lower() in ('.xpt','.sas7bdat')) and sha(p)==RAW_SHA: matches.append(p)
    need(bool(matches),'Exact approved raw HbA1c lab asset not found')
    p=sorted(matches)[0]
    if p.suffix.lower() in ('.xpt','.sas7bdat'):
        d=pd.read_sas(p,format='xport' if p.suffix.lower()=='.xpt' else 'sas7bdat',encoding='utf-8')
    elif p.name.lower().endswith(('.csv','.csv.gz')): d=pd.read_csv(p)
    elif p.suffix.lower()=='.parquet': d=pd.read_parquet(p)
    else: raise RuntimeError('Unsupported exact raw asset format')
    d.columns=d.columns.str.upper(); seq=pd.to_numeric(d.SEQN,errors='raise'); w=pd.to_numeric(d.WTPH2YR,errors='raise')
    need(seq.notna().all() and (seq==seq.round()).all() and not seq.duplicated().any(),'Invalid raw SEQN')
    need(w.notna().all() and np.isfinite(w).all() and (w>=0).all(),'Invalid raw weights')
    zero=(w==0)|np.isclose(w,5.397605346934028e-79,atol=0,rtol=1e-12)
    pos=w.between(4391.822,241729)
    need((len(d),int(pos.sum()),int(zero.sum()))==(7199,6750,449) and (pos|zero).all(),'Approved raw weight classification mismatch')
    return pd.Series(w.to_numpy(),index=seq.astype('int64')),pd.Series(pos.to_numpy(),index=seq.astype('int64'))

def correct(full,weights,positive):
    ids=full.participant_id.astype(str).str.extract(r'(\d+)$',expand=False)
    need(ids.notna().all(),'Cannot map participant ID to SEQN'); ids=ids.astype('int64')
    need(len(full)==7199 and not ids.duplicated().any() and set(ids)==set(weights.index),'Full-frame/raw membership mismatch')
    keep=positive.reindex(ids).to_numpy(dtype=bool); w=weights.reindex(ids).to_numpy(dtype=float)
    f4=pd.to_numeric(full.F4,errors='raise').eq(1).to_numpy(); fw=pd.to_numeric(full.w,errors='raise').to_numpy()
    need((int(keep.sum()),int(f4.sum()))==(6750,4572) and not (f4&~keep).any(),'F4 membership changed')
    need(close(fw[keep],w[keep]),'Retained weights changed')
    out=full.loc[keep].copy()
    need(set(zip(full.strata,full.psu))==set(zip(out.strata,out.psu)),'PSU membership changed')
    need(out.strata.nunique()==15 and out[['strata','psu']].drop_duplicates().shape[0]==30,'Corrected PSU/strata mismatch')
    pd.testing.assert_frame_equal(full.loc[f4].reset_index(drop=True),out.loc[pd.to_numeric(out.F4).eq(1)].reset_index(drop=True),check_exact=True)
    return out

def compare_csv(a,b):
    # Preserve order and labels; only permit floating serialization roundoff.
    aa=pd.read_csv(io.BytesIO(a),keep_default_na=False); bb=pd.read_csv(io.BytesIO(b),keep_default_na=False)
    pd.testing.assert_frame_equal(aa,bb,check_dtype=False,check_exact=False,rtol=1e-8,atol=1e-10)
    return len(aa)

def same_json(a,b):
    aa=json.loads(a); bb=json.loads(b)
    need(aa==bb,'JSON differs beyond explicitly allowed frame metadata')

def verify_historical(stage,base,m,outputs):
    names={Path(k).name for k in m['outputs_sha256']}
    need(set(outputs)==names,f'Stage{stage} output inventory changed')
    comparisons=[]
    for name,b in outputs.items():
        old=(base/name).read_bytes(); identical=b==old
        if name.endswith('.csv'):
            n=compare_csv(old,b)
        elif name.endswith('.csv.gz'):
            n=compare_csv(gzip.decompress(old),gzip.decompress(b))
        elif name.endswith('.json'):
            same_json(old,b); n=None
        else: raise RuntimeError('Unexpected output format')
        comparisons.append({'stage':stage,'file':name,'rows':n,'byte_identical':identical,'historical_match':True})
    print(f'[HISTORICAL_REPLAY_PASS] Stage{stage}: {len(comparisons)} outputs',flush=True)
    return comparisons

def verify_corrected(stage,old,new):
    need(set(old)==set(new),'Corrected output inventory mismatch')
    report=[]
    for name,b in new.items():
        a=old[name]; note='UNCHANGED'; n=None
        if name.endswith('.csv'):
            n=compare_csv(a,b)
            if stage==37 and name in ('Sensitivity_Forest.csv','Measurement_Robustness.csv'):
                note='UNCHANGED_INCLUDING_INHERITED_STAGE34_ROWS_NOT_NEW_INFERENCE'
        elif name.endswith('.csv.gz'):
            x=pd.read_csv(io.BytesIO(gzip.decompress(a)),dtype={'participant_id':str,'period':str,'strata':str,'psu':str},keep_default_na=False)
            y=pd.read_csv(io.BytesIO(gzip.decompress(b)),dtype={'participant_id':str,'period':str,'strata':str,'psu':str},keep_default_na=False)
            if name.startswith(T+'_'):
                need((len(x),len(y))==(7199,6750),'Corrected restricted frame count mismatch')
                idx=x.set_index(['period','participant_id'],drop=False)
                keys=pd.MultiIndex.from_frame(y[['period','participant_id']]); sub=idx.loc[keys].reset_index(drop=True)
                pd.testing.assert_frame_equal(sub,y.reset_index(drop=True),check_dtype=False,check_exact=False,rtol=1e-8,atol=1e-10)
                pd.testing.assert_frame_equal(x[x.F4==1].reset_index(drop=True),y[y.F4==1].reset_index(drop=True),check_dtype=False,check_exact=False,rtol=1e-8,atol=1e-10)
                note='FRAME_ONLY_7199_TO_6750_F4_IDENTICAL'
            else: compare_csv(gzip.decompress(a),gzip.decompress(b))
            n=len(y)
        elif name.endswith('.json'):
            x=json.loads(a); y=json.loads(b)
            if stage==36 and name=='Stage36_Limits.json':
                need(x['targets'][T]['n_original_full_frame']==7199 and y['targets'][T]['n_original_full_frame']==6750,'Stage36 metadata count mismatch')
                x['targets'][T]['n_original_full_frame']=6750; note='FRAME_METADATA_ONLY'
            elif stage==37 and name=='Stage37_Robustness_Report.json':
                need(x['target_summary'][T]['full_original_survey_n']==7199 and y['target_summary'][T]['full_original_survey_n']==6750,'Stage37 metadata count mismatch')
                x['target_summary'][T]['full_original_survey_n']=6750; note='FRAME_METADATA_ONLY'
            need(x==y,'Unexpected metadata or limitation change: '+name)
        else: raise RuntimeError('Unexpected output format')
        report.append({'stage':stage,'file':name,'rows':n,'corrected_status':note})
    print(f'[CORRECTED_DESCRIPTIVE_REPLAY_PASS] Stage{stage}: all aggregate CSV values unchanged; only full-frame count changes',flush=True)
    return report

def main():
    need(ROOT.is_dir(),'Project directory missing')
    pin(CURRENT,CURRENT_SHA); cur=readj(CURRENT)
    need(cur['publication_release']=='NOT_APPROVED' and cur['primary_gate']=='CLOSED','Current governance state differs')
    # Verify original reporting source inventory as pinned; do not edit.
    for item in cur['sources'].values(): pin(ROOT/item['path'],item['sha256'])
    s36,b36,m36=load(36); s37,b37,m37=load(37)
    print('[PIN_PASS] Stage36/37 frozen code, manifests, freezes, outputs, parents and Current reporting sources',flush=True)
    weights,positive=raw_weights()
    old={}; new={}; checks=[]; diffs=[]
    for stage,mod,base,m,reader in [(36,s36,b36,m36,'target_data'),(37,s37,b37,m37,'read_cohort')]:
        parents=m['parents']; original=getattr(mod,reader)
        # Original functions perform all signed F4, clinical and scoreability validation.
        old[stage]=mod.compute(ROOT,parents)
        checks.extend(verify_historical(stage,base,m,old[stage]))
        def corrected_reader(root,target,source,_original=original):
            f4,full=_original(root,target,source)
            if target==T:
                full=correct(full,weights,positive)
                print('[FRAME_PASS]',stage,target,'7199 -> 6750; F4 4572; strata 15; PSU 30',flush=True)
            return f4,full
        setattr(mod,reader,corrected_reader)
        try: new[stage]=mod.compute(ROOT,parents)
        finally: setattr(mod,reader,original)
        diffs.extend(verify_corrected(stage,old[stage],new[stage]))
    # Recheck frozen input/output pins after replay. No participant-level exports.
    pin(CURRENT,CURRENT_SHA)
    for item in cur['sources'].values(): pin(ROOT/item['path'],item['sha256'])
    for stage in (36,37):
        rid,name,ch,mh,fh=PINS[stage]; base=S/f'Stage{stage}'/rid
        pin(C/name,ch); pin(base/f'Stage{stage}_Manifest.json',mh)
        pin(Q/f'Stage{stage}/Scientific_Freeze'/rid/f'Stage{stage}_Scientific_Freeze_APPROVED.json',fh)
        for rel,h in (m36 if stage==36 else m37)['outputs_sha256'].items(): pin(ROOT/rel,h)
    print('[ORIGINAL_PINS_UNCHANGED]',flush=True)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    folder=Path.home()/'Downloads'/f'Stage36_37_Descriptive_Recheck_{stamp}'
    folder.mkdir(exist_ok=False)
    pd.DataFrame(checks).to_csv(folder/'Historical_Replay_Check.csv',index=False)
    pd.DataFrame(diffs).to_csv(folder/'Corrected_Descriptive_Comparison.csv',index=False)
    for stage in (36,37):
        for name,b in new[stage].items():
            if name.endswith('.csv.gz'): continue
            # Historical Stage34 inherited inference is not a newly approved source;
            # exclude that entire table from the output evidence packet to avoid misuse.
            if stage==37 and name=='Sensitivity_Forest.csv': continue
            (folder/f'Stage{stage}_{name}').write_bytes(b)
    qc={'status':'DESCRIPTIVE_REPLAY_PASS_PENDING_SCIENTIFIC_APPROVAL','scope':'same frozen compute functions, historical replay then corrected full frame; no independent statistical implementation or new inference',
        'source_code_sha256':{str(k):v[2] for k,v in PINS.items()},'source_manifest_sha256':{str(k):v[3] for k,v in PINS.items()},'raw_lab_sha256':RAW_SHA,'current_reporting_sources_sha256':CURRENT_SHA,
        'US2021_2023':{'historical_full_n':7199,'corrected_full_n':6750,'F4':4572,'strata':15,'PSU':30,'df':15},
        'all_aggregate_csv_values_unchanged_with_tolerance':True,'historical_stage34_inherited_inference_not_reapproved':True,'sensitivity_forest_checked_but_not_exported':True,
        'phenotype_not_estimable':True,'education_only_not_estimable':True,'true_missingness_coverage_not_estimable':True,'publication_release':'NOT_APPROVED','original_files_modified':False,
        'output_sha256':{p.name:sha(p) for p in folder.iterdir() if p.is_file()}}
    (folder/'Recheck_QC.json').write_text(json.dumps(qc,ensure_ascii=False,indent=2),encoding='utf-8')
    archive=folder.with_suffix('.zip')
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.iterdir()): z.write(p,p.name)
    print('[DESCRIPTIVE_RECHECK_PASS_PENDING_APPROVAL]',archive,flush=True)
    print('No respondent-level files exported. No scientific approval or publication release issued.',flush=True)

if __name__=='__main__':
    try: main()
    except Exception as e:
        print('[STOP]',type(e).__name__,str(e),file=sys.stderr)
        sys.exit(2)
