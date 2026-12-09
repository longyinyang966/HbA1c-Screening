#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage27 US2017–March2020 original P_GHB.XPT HbA1c release AFTER run-specific approval.

Preapproval entry points inspect raw file or ZIP *names, sizes, timestamps and
central directory entries only*, selecting a complete paired original source. The lab payload is parsed only after approval.
Raw HbA1c values are never written to the analysis release.
"""
from __future__ import annotations
import hashlib, io, json, re, zipfile
from pathlib import Path
import numpy as np
import pandas as pd

Y='Y_HbA1c_ge_5p7_candidate'
RELEASE_FILENAME='Stage27_US2017_Mar2020_Clinical_With_Frozen_Y.parquet'
FRAME_FILENAME='Stage27_US2017_Mar2020_Original_Design_Frame.parquet'
STAGE02_REL='13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 02 — HbA1c Laboratory Outcome Harmonization.py'
STAGE02_SHA='501632d63208f2188dfdbd9cab82c744c9288f83f07c116bf398c5e22c592cd4'


def need(ok,msg):
    if not bool(ok):raise RuntimeError('[STAGE27_RELEASE_BLOCK] '+str(msg))

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def rel(root,p):
    p=Path(p).resolve();need(p.is_relative_to(Path(root).resolve()),'Outside project raw source')
    return p.relative_to(Path(root).resolve()).as_posix()

def _period_path(parts):
    """Accept legitimate original 2017--Mar2020 directory spellings only."""
    for part in parts:
        t=re.sub(r'[^a-z0-9]', '', str(part).lower())
        if '2017' in t and '2020' in t and '2018' not in t and '2019' not in t:
            return True
    return False

def _pair_locators(root):
    """Find one ORIGINAL P_GHB/P_DEMO pair via metadata, without reading HbA1c.

    Prefer a co-located direct original pair. Otherwise accept exactly one pair
    within one original archive; no archive-name whitelist, because the original
    upload may be named in Chinese or a user-chosen name.
    """
    root=Path(root).resolve()
    base=root/'02_Raw_Data_READ_ONLY'
    need(base.is_dir(), '02_Raw_Data_READ_ONLY directory missing')
    pair=('P_GHB.XPT','P_DEMO.XPT')

    direct={}
    for p in base.rglob('*'):
        if not p.is_file() or p.is_symlink() or p.name.upper() not in pair:
            continue
        if not _period_path(p.relative_to(base).parts[:-1]):
            continue
        direct.setdefault(p.parent.resolve(),{})[p.name.upper()]=p
    matching_direct=[d for d in direct.values() if all(x in d for x in pair)]
    need(len(matching_direct)<=1,
         'Ambiguous ORIGINAL direct P_GHB/P_DEMO pairs: '+
         str([[rel(root,d[x]) for x in pair] for d in matching_direct]))
    if matching_direct:
        d=matching_direct[0]
        def metadata(x):
            p=d[x];st=p.stat()
            return {'kind':'direct_xpt','path':rel(root,p),
                    'file_size':st.st_size,'file_mtime_ns':st.st_mtime_ns}
        return metadata(pair[0]), metadata(pair[1])

    archived=[]
    for zpath in base.rglob('*'):
        if not zpath.is_file() or zpath.is_symlink() or zpath.suffix.lower()!='.zip':
            continue
        try:
            with zipfile.ZipFile(zpath) as z:
                members={}
                for x in z.infolist():
                    if x.is_dir():continue
                    path=x.filename.replace('\\','/')
                    parts=path.split('/')
                    if parts[-1].upper() not in pair:continue
                    if not (_period_path(parts[:-1]) or
                            (len(parts)==1 and _period_path([zpath.stem]))):
                        continue
                    key='/'.join(parts[:-1]).casefold()
                    slot=members.setdefault(key,{})
                    need(parts[-1].upper() not in slot,
                         'Duplicate raw ZIP member for '+str(zpath)+': '+path)
                    slot[parts[-1].upper()]=x
                for memberpair in members.values():
                    if all(x in memberpair for x in pair):
                        archived.append((zpath, memberpair))
        except zipfile.BadZipFile:
            # Other invalid archives must not be selected as data sources.
            continue
    need(len(archived)<=1,
         'Ambiguous ORIGINAL P_GHB/P_DEMO pairs within source archives: '+
         str([rel(root,p) for p,_ in archived]))
    need(len(archived)==1,
         'Original US2017-March2020 P_GHB.XPT and P_DEMO.XPT pair absent '
         'from 02_Raw_Data_READ_ONLY; no outcome access performed')
    zpath, m=archived[0]
    st=zpath.stat()
    def metadata(x):
        v=m[x]
        return {'kind':'original_zip','path':rel(root,zpath),
                'member':v.filename,'member_size':v.file_size,'member_crc32':v.CRC,
                'file_size':st.st_size,'file_mtime_ns':st.st_mtime_ns}
    return metadata(pair[0]),metadata(pair[1])

def lab_locator(root):return _pair_locators(root)[0]
def demo_locator(root):return _pair_locators(root)[1]

def read_original_xpt(root,locator):
 """Must be called only after prospective target release approval."""
 path=Path(root)/locator['path']
 if locator['kind']=='original_zip':
  with zipfile.ZipFile(path) as z:
   with z.open(locator['member']) as f:raw_bytes=f.read()
  d=pd.read_sas(io.BytesIO(raw_bytes),format='xport')
  del raw_bytes
 else:
  d=pd.read_sas(path,format='xport')
 return d

def verify_special_weight(root,stage09_frame,demo):
 """Verify Stage09 exact respondent weights = special official WTMECPRP, not naive 2-year weights."""
 need(demo_locator(root)==demo,'P_DEMO metadata changed since preapproval')
 raw=read_original_xpt(root,demo)
 need({'SEQN','WTMECPRP'}.issubset(raw.columns),'Pre-pandemic P_DEMO missing WTMECPRP')
 ids=raw.SEQN.map(normalize_id)
 need(ids.ne('').all() and not ids.duplicated().any(),'P_DEMO invalid duplicate SEQN')
 w=pd.to_numeric(raw.WTMECPRP,errors='coerce')
 mapw=pd.Series(w.to_numpy(float),index=ids)
 d=pd.read_parquet(stage09_frame) if str(stage09_frame).endswith('.parquet') else pd.read_csv(stage09_frame,dtype={'participant_id':str})
 need({'participant_id','evaluation_weight'}.issubset(d.columns),'Stage09 survey design missing weight/ID')
 did=d.participant_id.map(normalize_id)
 legal=pd.to_numeric(d.evaluation_weight,errors='coerce')
 matched=did.map(mapw)
 used=np.isfinite(legal.to_numpy(float)) & (legal.to_numpy(float)>0)
 need(used.any(),'Stage09 has no positive-weight respondents')
 need(matched.loc[used].notna().all(),'Stage09 signed positive-weight respondents absent from P_DEMO')
 equal=np.isclose(legal.loc[used].to_numpy(float),matched.loc[used].to_numpy(float),rtol=1e-9,atol=1e-9)
 need(equal.all(), 'Stage09 weights differ from official 3.2-year WTMECPRP: do not substitute/scale without prior signed design amendment; n_mismatch='+str(int((~equal).sum())))
 need((matched.loc[used]>0).all(),'Signed Stage09 positive-weight domain not legal WTMECPRP')
 return {'official_weight':'WTMECPRP','period_years':3.2,'source':'P_DEMO.XPT',
         'stage09_positive_weight_n':int(used.sum()),'exact_matching_weights_n':int(equal.sum()),
         'raw_demo_sha256':sha(Path(root)/demo['path']),'weight_validation':'ALL_STAGE09_POSITIVE_WEIGHTS_MATCH_OFFICIAL_WTMECPRP',
         'no_2017_2018_or_2019_2020_isolation':True}

def source_metadata(root,locator):
    fresh=lab_locator(root)
    need(fresh==locator,'Original P_GHB lab source metadata changed since preapproval')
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
    spec = importlib.util.spec_from_file_location('stage02_stage27_contract', p)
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
 d=read_original_xpt(root,locator)
 need({'SEQN','LBXGH'}.issubset(d.columns),'P_GHB lacks canonical SEQN/LBXGH columns')
 ids=d['SEQN'].map(normalize_id)
 need(ids.ne('').all() and not ids.duplicated().any(),'Duplicated/missing pre-pandemic GHB SEQN')
 out=pd.DataFrame({'participant_id':ids,Y:labels(d['LBXGH']).astype('Float64')})
 need(len(out)>0 and out[Y].notna().any(),'Pre-pandemic P_GHB has no usable HbA1c')
 return out

def audited_release(root,features,frame,runfolder,locator,demo):
    root=Path(root).resolve();runfolder=Path(runfolder)
    stage02_rules(root);source_metadata(root,locator)
    need(demo_locator(root)==demo,"P_DEMO source changed")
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
         'Original P_GHB laboratory source has no respondent overlap with Stage09')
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
    need(f4.sum()>0,'No I10-scoreable clinical US2017-March2020 outcome participants')
    need(set(f.loc[f4,'participant_id']).issubset(set(lab.participant_id)),
         'US I10 labeled ID outside original P_GHB')
    f[Y]=f[Y].where(f4).astype('Float64')
    out.mkdir(parents=False,exist_ok=False)
    fp=out/RELEASE_FILENAME;dp=out/FRAME_FILENAME
    f.to_parquet(fp,index=False);d.to_parquet(dp,index=False)
    manifest={'source':'NHANES2017-March2020 original P_GHB XPORT',
              'raw_lab_locator':locator,'raw_lab_source_sha256':sha(root/locator['path']),
              'raw_demo_locator':demo,'raw_demo_source_sha256':sha(root/demo['path']),
              'survey_period_years':3.2,'required_weight':'WTMECPRP',
              'stage02_sha256':STAGE02_SHA,'full_design_n':len(d),'clinical_feature_n':len(f),
              'lab_SEQN_n':len(lab),'clinical_lab_matched_n':int(found.sum()),
              'F4_n':int(f4.sum()),'F4_events':int(f.loc[f4,Y].sum()),
              'definition':'clinical & signed I10 scoreable & valid Stage02 HbA1c & positive Stage09 weight',
              'raw_hba1c_values_persisted':False,'positive_label_fraction_is_not_prescreened':True,
              'release_feature_sha256':sha(fp),'release_design_sha256':sha(dp)}
    (out/'Stage27_Release_Denominator_Manifest.json').write_text(
        json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    return {'source':fp,'frame':dp,'meta':manifest}

def verify_release(root,features,frame,runfolder,locator,demo):
    """Independently verify saved label release against original GHB after approval."""
    root=Path(root).resolve();out=Path(runfolder)/'Controlled_Release'
    m=json.loads((out/'Stage27_Release_Denominator_Manifest.json').read_text(encoding='utf8'))
    need(m['raw_demo_locator']==demo and m['raw_demo_source_sha256']==sha(root/demo['path'])
         and m['required_weight']=='WTMECPRP' and m['survey_period_years']==3.2,
         'Pre-pandemic survey weight/Demo provenance altered')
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
         'Saved F4 HbA1c labels differ from original P_GHB.XPT')
    need(int(v1.loc[present].sum())==m['F4_events'],'F4 event count mismatch')
    return {'source':fp,'frame':dp,'meta':m}

def selftest():
    z=pd.Series([5.69,5.7,6.5,None,0,1.9,20.1,20.0])
    v=labels(z)
    need(v.iloc[0]==0 and v.iloc[1]==1 and v.iloc[2]==1 and v.iloc[7]==1,
         'HbA1c 5.7 classification failed')
    need(v.iloc[3:7].isna().all(),'Invalid HbA1c values cannot become 0')
    print('[STAGE27_LAB_RELEASE_SELFTEST_PASS]')
