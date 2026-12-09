#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage26 US2015–16 original GHB_I.XPT HbA1c release AFTER run-specific approval.

Preapproval entry points inspect raw file or ZIP *names, sizes, timestamps and
central directory entries only*. The lab payload is parsed only after approval.
Raw HbA1c values are never written to the analysis release.
"""
from __future__ import annotations
import hashlib, io, json, re, zipfile
from pathlib import Path
import numpy as np
import pandas as pd

Y='Y_HbA1c_ge_5p7_candidate'
RELEASE_FILENAME='Stage26_US2015_2016_Clinical_With_Frozen_Y.parquet'
FRAME_FILENAME='Stage26_US2015_2016_Original_Design_Frame.parquet'
STAGE02_REL='13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 02 — HbA1c Laboratory Outcome Harmonization.py'
STAGE02_SHA='501632d63208f2188dfdbd9cab82c744c9288f83f07c116bf398c5e22c592cd4'


def need(ok,msg):
    if not bool(ok):raise RuntimeError('[STAGE26_RELEASE_BLOCK] '+str(msg))

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def rel(root,p):
    p=Path(p).resolve();need(p.is_relative_to(Path(root).resolve()),'Outside project raw source')
    return p.relative_to(Path(root).resolve()).as_posix()

def lab_locator(root):
    """No source label payload is read before pre-outcome signoff."""
    root=Path(root).resolve(); base=root/'02_Raw_Data_READ_ONLY'
    need(base.is_dir(),'02_Raw_Data_READ_ONLY directory missing')
    # Prefer the original imported NHANES archive when available.
    archives=[]
    for p in base.rglob('*.zip'):
        if not p.is_file() or p.is_symlink():continue
        if ('nhanes' not in p.name.lower() and '美国' not in p.name):continue
        try:
            with zipfile.ZipFile(p) as z:
                entries=[x for x in z.infolist() if not x.is_dir() and
                         re.search(r'(^|[/\\])2015[-_]2016[/\\]GHB_I\.XPT$',x.filename,re.I)]
                for x in entries:
                    archives.append((p,x.filename,x.file_size,x.CRC))
        except zipfile.BadZipFile:continue
    if len(archives)==1:
        p,member,size,crc=archives[0]
        return {'kind':'original_zip','path':rel(root,p),'member':member,
                'member_size':size,'member_crc32':crc,'file_size':p.stat().st_size,
                'file_mtime_ns':p.stat().st_mtime_ns}
    if len(archives)>1:
        need(False,'Multiple original US archive GHB_I candidates: '+str([(rel(root,p),m) for p,m,_,_ in archives]))
    # Stage01 may have imported original module files under NHANES/2015-2016.
    matches=[p for p in base.rglob('*') if p.is_file() and not p.is_symlink()
             and p.name.lower()=='ghb_i.xpt' and
             any(q.lower() in ('2015-2016','2015_2016') for q in p.parts)]
    preferred=[p for p in matches if 'NHANES' in p.parts or 'nhanes' in p.parts]
    if len(preferred)==1:matches=preferred
    need(len(matches)==1,'Expected one signed read-only GHB_I.XPT source under '+str(base)+
         '; candidates='+str([rel(root,p) for p in matches]))
    p=matches[0]
    return {'kind':'direct_xpt','path':rel(root,p),'file_size':p.stat().st_size,
            'file_mtime_ns':p.stat().st_mtime_ns}

def source_metadata(root,locator):
    fresh=lab_locator(root)
    need(fresh==locator,'Original GHB_I lab source metadata changed since preapproval')
    return fresh

def stage02_rules(root):
    """Load Stage02's signed public numeric rule constants as Stage25 does.

    Some original Stage02 declarations are not plain AST Assign nodes, so
    scanning only top-level ``NAME = literal`` can incorrectly omit valid
    REVIEW_LOWER/REVIEW_UPPER bindings.  Verify the exact signed source
    SHA *before* importing the module and enforce every value exactly.
    This reads only the Python rule source, never survey/lab data.
    """
    p = Path(root) / STAGE02_REL
    need(p.is_file() and sha(p) == STAGE02_SHA,
         'Original signed Stage02 HbA1c rule source changed')
    import importlib.util
    spec = importlib.util.spec_from_file_location('stage02_stage26_contract', p)
    need(spec is not None and spec.loader is not None,
         'Cannot import exact signed Stage02 HbA1c outcome rules')
    mod = importlib.util.module_from_spec(spec)
    # Execute the exact source bytes already SHA-verified; do not accept a
    # potentially stale __pycache__ entry with the same timestamp/size.
    exec(compile(p.read_bytes(), str(p), "exec"), mod.__dict__)
    values = {}
    for name in ('THRESHOLD', 'REVIEW_LOWER', 'REVIEW_UPPER'):
        value = getattr(mod, name, None)
        need(value is not None and isinstance(value, (int, float, np.number))
             and np.isfinite(value),
             'Signed Stage02 numeric rule missing or invalid: ' + name)
        values[name] = float(value)
    need(values == {'THRESHOLD': 5.7,
                    'REVIEW_LOWER': 2.0,
                    'REVIEW_UPPER': 20.0},
         'Signed Stage02 HbA1c numeric validity contract mismatch: ' + str(values))
    return values

def normalize_id(s):
    if pd.isna(s):return ''
    if isinstance(s,bytes):s=s.decode('utf8')
    q=str(s).strip()
    if re.fullmatch(r'\d+\.0',q):q=q[:-2]
    return q

def labels(raw):
    # Exactly the Stage02 5.7 threshold and Stage02 2..20 review band.
    text=raw.astype('string').str.strip()
    numeric=pd.to_numeric(text,errors='coerce')
    valid=numeric.notna() & numeric.ge(2.0) & numeric.le(20.0)
    result=pd.Series(pd.NA,index=raw.index,dtype='Int64')
    result.loc[valid]=numeric.loc[valid].ge(5.7).astype('int64')
    return result

def read_original_lab_after_approval(root,locator):
    source_metadata(root,locator)
    path=Path(root)/locator['path']
    if locator['kind']=='original_zip':
        with zipfile.ZipFile(path) as z:
            with z.open(locator['member']) as f:raw_bytes=f.read()
        d=pd.read_sas(io.BytesIO(raw_bytes),format='xport')
        del raw_bytes
    else:
        d=pd.read_sas(path,format='xport')
    need({'SEQN','LBXGH'}.issubset(d.columns),'GHB_I lacks canonical SEQN/LBXGH columns')
    ids=d['SEQN'].map(normalize_id)
    need(ids.ne('').all() and not ids.duplicated().any(),'Duplicated/missing US2015–16 GHB SEQN')
    out=pd.DataFrame({'participant_id':ids,Y:labels(d['LBXGH']).astype('Float64')})
    need(len(out)>0 and out[Y].notna().any(),'US2015–16 GHB contains no usable HbA1c')
    return out

def audited_release(root,features,frame,runfolder,locator):
    root=Path(root).resolve();runfolder=Path(runfolder)
    stage02_rules(root);source_metadata(root,locator)
    out=runfolder/'Controlled_Release'
    need(not out.exists(),'Controlled_Release exists; do not overwrite or re-release outcomes')
    f=pd.read_parquet(features) if str(features).endswith('.parquet') else pd.read_csv(features,dtype={'participant_id':str})
    d=pd.read_parquet(frame) if str(frame).endswith('.parquet') else pd.read_csv(frame,dtype={'participant_id':str})
    need(Y not in f.columns and Y not in d.columns,'Upstream non-lab sources cannot already include Y')
    for tab,label in ((f,'Stage10'),(d,'Stage09')):
        need('participant_id' in tab,'Missing '+label+' respondent ID')
        tab['participant_id']=tab['participant_id'].map(normalize_id)
        need(tab.participant_id.ne('').all() and not tab.participant_id.duplicated().any(),
             label+' invalid/duplicate respondent ID')
    need(set(f.participant_id).issubset(set(d.participant_id)),
         'Stage10 clinical IDs are not subset of signed Stage09 frame')
    lab=read_original_lab_after_approval(root,locator)
    # Laboratory rows can include respondents outside an adult/clinical survey frame.
    # Match by SEQN without requiring the source module's full ID universe to equal Stage09.
    need(len(set(lab.participant_id)&set(d.participant_id))>0,
         'Original GHB_I laboratory source has no respondent overlap with Stage09')
    f=f.merge(lab,on='participant_id',how='left',validate='one_to_one',indicator=True)
    found=f['_merge'].eq('both');f=f.drop(columns='_merge')
    score='I10_scoreable' if 'I10_scoreable' in f else 'common_I10_eligible'
    need(score in f,'Missing signed I10 scoreability flag')
    yes=f[score].astype(str).str.lower().str.strip().isin(['true','1','yes','eligible'])
    cli=f.in_clinical.astype(str).str.lower().str.strip().isin(['true','1','yes','eligible'])
    positive=pd.to_numeric(f.evaluation_weight,errors='coerce')
    legal=np.isfinite(positive.to_numpy(float)) & positive.gt(0).to_numpy()
    valid=f[Y].isin([0.,1.]).fillna(False)
    f4=cli & yes & legal & valid
    need(f4.sum()>0,'No I10-scoreable clinical US2015-16 outcome participants')
    need(set(f.loc[f4,'participant_id']).issubset(set(lab.participant_id)),
         'US I10 labeled ID outside original GHB_I')
    f[Y]=f[Y].where(f4).astype('Float64')
    out.mkdir(parents=False,exist_ok=False)
    fp=out/RELEASE_FILENAME;dp=out/FRAME_FILENAME
    f.to_parquet(fp,index=False);d.to_parquet(dp,index=False)
    manifest={'source':'NHANES2015-2016 original GHB_I XPORT',
              'raw_lab_locator':locator,'raw_lab_source_sha256':sha(root/locator['path']),
              'stage02_sha256':STAGE02_SHA,'full_design_n':len(d),'clinical_feature_n':len(f),
              'lab_SEQN_n':len(lab),'clinical_lab_matched_n':int(found.sum()),
              'F4_n':int(f4.sum()),'F4_events':int(f.loc[f4,Y].sum()),
              'definition':'clinical & signed I10 scoreable & valid Stage02 HbA1c & positive Stage09 weight',
              'raw_hba1c_values_persisted':False,'positive_label_fraction_is_not_prescreened':True,
              'release_feature_sha256':sha(fp),'release_design_sha256':sha(dp)}
    (out/'Stage26_Release_Denominator_Manifest.json').write_text(
        json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    return {'source':fp,'frame':dp,'meta':manifest}

def verify_release(root,features,frame,runfolder,locator):
    """Independently verify saved label release against original GHB after approval."""
    root=Path(root).resolve();out=Path(runfolder)/'Controlled_Release'
    m=json.loads((out/'Stage26_Release_Denominator_Manifest.json').read_text(encoding='utf8'))
    need(m['raw_lab_locator']==locator and m['raw_lab_source_sha256']==sha(root/locator['path']),
         'Original lab source signature mismatch')
    fp=out/RELEASE_FILENAME;dp=out/FRAME_FILENAME
    need(sha(fp)==m['release_feature_sha256'] and sha(dp)==m['release_design_sha256'],
         'Controlled release bytes changed')
    released=pd.read_parquet(fp);original=pd.read_parquet(features) if str(features).endswith('.parquet') else pd.read_csv(features,dtype={'participant_id':str})
    lab=read_original_lab_after_approval(root,locator)
    original['participant_id']=original.participant_id.map(normalize_id)
    expected=original[['participant_id']].merge(lab,on='participant_id',how='left',validate='one_to_one')
    v1=released[Y].astype('Float64')
    v2=expected[Y].astype('Float64')
    # Released data contains labels only for signed F4 respondents.
    present=v1.notna();need(int(present.sum())==m['F4_n'],'Released F4 count mismatch')
    need(v2.loc[present].notna().all() and (v1.loc[present].to_numpy(dtype=float)==v2.loc[present].to_numpy(dtype=float)).all(),
         'Saved F4 HbA1c labels differ from original GHB_I.XPT')
    need(int(v1.loc[present].sum())==m['F4_events'],'F4 event count mismatch')
    return {'source':fp,'frame':dp,'meta':m}

def selftest():
    z=pd.Series([5.69,5.7,6.5,None,0,1.9,20.1,20.0])
    v=labels(z)
    need(v.iloc[0]==0 and v.iloc[1]==1 and v.iloc[2]==1 and v.iloc[7]==1,
         'HbA1c 5.7 classification failed')
    need(v.iloc[3:7].isna().all(),'Invalid HbA1c values cannot become 0')
    print('[STAGE26_LAB_RELEASE_SELFTEST_PASS]')
