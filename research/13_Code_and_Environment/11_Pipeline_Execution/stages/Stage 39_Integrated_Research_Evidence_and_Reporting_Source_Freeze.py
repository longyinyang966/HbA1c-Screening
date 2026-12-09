#!/usr/bin/env python3
"""Official replacement Stage39. Archive historical Stage39 byte-for-byte; replace active code and data. No training or new inference. Publication/panel QC and Stage40 remain pending."""
import argparse, csv, hashlib, importlib.util, io, json, math, sys, tempfile, shutil, os
from pathlib import Path
from decimal import Decimal

ORIG='HbA1c_Information_Algorithm_Study'
BASE=Path('07_Statistical_Results/Stage39/Stage39_20261121T034343_418004Z')
ADD=Path('07_Statistical_Results/Stage39/Manuscript_Addendum/Stage39_ADDENDUM_20261121T130558_532539Z')
OUT=Path('07_Statistical_Results/Stage39')
QC=Path('14_Quality_Control_and_Audit/Stage39')
DEST=OUT/'Current'
OLD_CODE=Path('13_Code_and_Environment/11_Pipeline_Execution/stages/Stage39_全研究证据集成与表源冻结.py')
CODE=OLD_CODE.with_name('Stage 39_Integrated_Research_Evidence_and_Reporting_Source_Freeze.py')
SUPPORT=Path('13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage39')
ARCHIVE=Path('15_Historical_Archive/Stage39_Pre_Correction_20261121')
VERSION=Path('PROJECT_CURRENT_VERSION.json')
OLD_CODE_HASH='f52639254963ef9da8fb4e2cd8cf4bbd8586d737e14a8f20c8a3bdb0c01f5e18'
RID='Stage39_CORRECTED_20261125T162808_810585Z'
MOVES=(OUT,QC,OLD_CODE,SUPPORT,VERSION)

def archived_rel(rel):
    p=Path(rel)
    return ARCHIVE/p if any(p==v or v in p.parents for v in MOVES) else p

def history(root,rel):
    p=Path(rel)
    return root/(archived_rel(p) if (root/ARCHIVE).is_dir() else p)

REG=Path('14_Quality_Control_and_Audit/Consolidated_Correction_Evidence/20261125T164622_301578Z/HbA1c_Correction_Registry.py')
REG_HASH='43a3fbbbd194073066c517584380b80cb8fef3175201de6ee8ed5a9804520cf9'
TARGET='US2021_2023'
HIST_PINS={'07_Statistical_Results/Stage39/Manuscript_Addendum/Stage39_ADDENDUM_20261121T130558_532539Z/Stage39_Manuscript_Addendum_Manifest.json': '768c363eb1343040baaec1820dee4c9385e08d04aad65e165d96f94e0fea1dc4', '07_Statistical_Results/Stage39/Stage39_20261121T034343_418004Z/Stage39_Manifest.json': '9d7b7bad000fefdd9e725cb39e0adcf5d3476b5ac49af0e67f7f84f5436cbf8f', '14_Quality_Control_and_Audit/Stage39/Independent_Audits/Stage39_20261121T034343_418004Z/Stage39_Independent_Evidence_Audit.json': '545b60f836da9eab0ff81ddfec5b7c4190b3dc498ffea1170e2ef528e29a51af', '14_Quality_Control_and_Audit/Stage39/Manuscript_Addendum/Independent_Audits/Stage39_ADDENDUM_20261121T130558_532539Z/Addendum_Deterministic_Audit.json': '6034e4a827144c0ed67ba6d779a6d565ef2e805b015b327f90c7475248921bce', '14_Quality_Control_and_Audit/Stage39/Manuscript_Addendum/Scientific_Freeze/Stage39_ADDENDUM_20261121T130558_532539Z/Addendum_Scientific_Freeze_APPROVED.json': '711e1cfade75b723cd3e92e2dc82f1decb59b31fd242937db1305c46fc2180c3', '14_Quality_Control_and_Audit/Stage39/Scientific_Freeze/Stage39_20261121T034343_418004Z/Stage39_Scientific_Freeze_APPROVED.json': 'c9ec2a3c8850643cdb07c00a7470867d7a5f939a1a717ce39001c79f87ee1a99'}

ST35='07_Statistical_Results/Stage35/Stage35_20261120T065427_246053Z/'
ST38='07_Statistical_Results/Stage38/Stage38_20261120T102330_872824Z/'
KEYS35={'Risk_Stratification':['target','strategy','risk_decile_high_to_low'],'Clinical_Utility':['target'],'TopK_Capture':['target','strategy','capacity'],'DCA_Data':['target','strategy','threshold'],'Guideline_Comparison':['target','guideline'],'Coverage_and_Burden':['target','information_set'],'Screening_Comparisons':['target','strategy','reference','capacity']}

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def digest(b): return hashlib.sha256(b).hexdigest()
def jb(x): return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def rows(b):
    r=csv.DictReader(io.StringIO(b.decode('utf-8-sig')));a=list(r)
    need(r.fieldnames and len(set(r.fieldnames))==len(r.fieldnames) and all(None not in x and all(v is not None for v in x.values()) for x in a),'CSV schema invalid')
    return r.fieldnames,a
def cb(fields,a):
    b=io.StringIO(newline='');w=csv.DictWriter(b,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(a);return b.getvalue().encode()
def indexed(a,keys):
    def key(r):
        return tuple(str(Decimal(r[k]).quantize(Decimal('0.000000000001'))) if k in ('capacity','threshold','risk_decile_high_to_low') else r[k] for k in keys)
    d={key(r):r for r in a};need(len(d)==len(a),'Duplicate keys '+str(keys));return d

def equalnum(a,b):
    if a==b:return True
    try:return math.isclose(float(a),float(b),rel_tol=1e-8,abs_tol=1e-10)
    except (ValueError,TypeError):return False

def merge35(old,new,keys):
    f,a=rows(old);g,b=rows(new);need(set(f)==set(g),'Stage35 schema mismatch');need(all(r['target']==TARGET for r in b),'Correction scope mismatch')
    x=indexed(a,keys);y=indexed(b,keys);us={k:v for k,v in x.items() if v['target']==TARGET};need(us.keys()==y.keys(),'Stage35 US key mismatch')
    for k,r in us.items():
        need(all(equalnum(r[c],y[k][c]) for c in f),'Stage35 corrected descriptive result outside tolerance '+str(k))
    return cb(f,[y.get(k,r) for k,r in x.items()])

def load_registry(root):
    p=root/REG;need(p.is_file() and sha(p)==REG_HASH,'Archived registry code missing/changed')
    sys.dont_write_bytecode=True
    spec=importlib.util.spec_from_file_location('approved_registry',p);r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
    reg=r.evidence(root);r.verify_archive(root,root/r.DEST_REL,reg)
    return r,reg

def build_data(root):
    r,reg=load_registry(root);pins={};out={};routes={};sources={}
    def take(rel,h):
        p=history(root,rel);need(p.resolve().is_relative_to(root) and p.is_file() and not p.is_symlink() and sha(p)==h,'Missing or changed source '+str(rel));pins[archived_rel(rel).as_posix()]=h;return p
    def put(n,b):
        need(n not in out,'duplicate output '+n);out[n]=b;return {'path':(DEST/n).as_posix(),'sha256':digest(b)}
    for p,h in HIST_PINS.items():take(p,h)
    m=read(history(root,BASE/'Stage39_Manifest.json'));a=read(history(root,ADD/'Stage39_Manuscript_Addendum_Manifest.json'))
    take(OLD_CODE,OLD_CODE_HASH)
    for v in m['source_snapshot'].values():take(v['path'],v['sha256'])
    need(len(m['source_snapshot'])==51,'Historical evidence count mismatch')
    for name,expected in [('Stage39_20_Signed_Evidence_References.csv',20),('Stage39_43_Verified_Figure_Sources.csv',43)]:
        _,rr=rows(history(root,ADD/name).read_bytes());need(len(rr)==expected,'Historical reference count mismatch');
        for v in rr:take(v.get('path') or v['relative_path'],v['sha256'])
    for p,h in m['outputs_sha256'].items():take(p,h)
    for p,h in a['outputs_sha256'].items():take(ADD/p,h)
    for p in (REG, r.DEST_REL/'Approved_Result_Sources.json',r.APPROVAL_REL/'Correction_Contract.json',r.APPROVAL_REL/'Correction_APPROVED.json'):
        pins[str(p)]=sha(root/p)
    for k,v in sorted(reg['sources'].items()):
        p=take(v['path'],v['sha256']);sources[k]=put('Approved/'+k+'.csv',p.read_bytes())
    # Full Stage35 tables: preserve all other periods, replace only verified latest-US rows.
    c=read(root/r.APPROVAL_REL/'Correction_Contract.json');m35rel=ST35+'Stage35_Manifest.json'
    h35=next(v['sha256'] for v in c['pins'] if v['project']==ORIG and v['path']==m35rel)
    m35=read(take(m35rel,h35));om=m35.get('outputs_sha256') or m35.get('output_sha256')
    for name,keys in KEYS35.items():
        old=ST35+name+'.csv';hits=[(p,h) for p,h in om.items() if Path(p).name==name+'.csv'];need(len(hits)==1 and hits[0][0]==old,'Stage35 signed source path mismatch')
        orig=take(*hits[0]);k='Stage35_Corrected_US_'+name
        v=reg['sources'][k];new=take(v['path'],v['sha256']);b=merge35(orig.read_bytes(),new.read_bytes(),keys)
        s=put('Reporting/Stage35_'+name+'.csv',b);sources['Stage35_Full_'+name]=s;routes[old]=([s],'LATEST_US_ROWS_REPLACED; OTHER PERIODS RETAINED')
    for name in ('Independent_Replication','Survey_Design_QC'):
        routes[ST38+name+'.csv']=([sources['Stage38_'+name]],'APPROVED_CORRECTED_FULL_TABLE')
    # Regenerate two historical Stage39 summaries, from the approved Stage38 and merged Stage35 sources.
    _,rep=rows(out['Approved/Stage38_Independent_Replication.csv']);need(len(rep)==1810,'Stage38 row count')
    rp=sources['Stage38_Independent_Replication'];tp=sources['Stage35_Full_TopK_Capture'];_,top=rows(out['Reporting/Stage35_TopK_Capture.csv'])
    keypath=(BASE/'Key_Results_Frozen.csv').as_posix();f,oldkey=rows(history(root,keypath).read_bytes());newkey=[]
    for row in oldkey:
        k=dict(i.split('=',1) for i in row['source_row_key'].split(';'))
        q=[x for x in rep if all(x[j]==v for j,v in k.items())];need(len(q)==1,'Stage39 key row missing/ambiguous');x=q[0]
        for col,src in [('estimate','estimate'),('lower95','lower95'),('upper95','upper95'),('p_value_nominal','p_value'),('n_f4','n_f4'),('method','method')]:row[col]=x[src]
        row['source_relative_path']=rp['path'];row['source_sha256']=rp['sha256'];newkey.append(row)
    need(len(newkey)==6,'Stage39 key count');primary=[x for x in newkey if x['target']=='KR2024' and x['metric']=='d510'];need(len(primary)==1 and math.isclose(float(primary[0]['p_value_nominal']),.316946101527228,rel_tol=1e-8,abs_tol=1e-10) and math.isclose(float(primary[0]['estimate']),-.000694124354990598,rel_tol=1e-8,abs_tol=1e-10),'Primary gate changed')
    s=put('Reporting/Stage39_Key_Results.csv',cb(f,newkey));sources['Stage39_Key_Results']=s;routes[keypath]=([s],'REGENERATED_FROM_CORRECTED_STAGE38')
    perfpath=(BASE/'Local_Strategy_Performance_Frozen.csv').as_posix();f,oldperf=rows(history(root,perfpath).read_bytes());newperf=[]
    for row in oldperf:
        q=[x for x in rep if x['target']==row['target'] and x['strategy']==row['strategy'] and x['family']=='LOCAL_FOREIGN_BRIER_TAYLOR' and x['metric']=='brier'];t=[x for x in top if x['target']==row['target'] and x['strategy']==row['strategy'] and math.isclose(float(x['capacity']),.2)]
        need(len(q)==len(t)==1 and q[0]['n_f4']==t[0]['n_f4'],'Stage39 performance row mismatch');x,z=q[0],t[0]
        for col,src in [('weighted_brier','estimate'),('brier_lower95','lower95'),('brier_upper95','upper95'),('n_f4','n_f4')]:row[col]=x[src]
        for col,src in [('top20_capture','capture'),('top20_ppv','PPV'),('top20_nns','NNS')]:row[col]=z[src]
        row.update(stage38_csv=rp['path'],stage38_sha256=rp['sha256'],stage35_csv=tp['path'],stage35_sha256=tp['sha256']);newperf.append(row)
    need(len(newperf)==12,'Stage39 performance count');s=put('Reporting/Stage39_Local_Strategy_Performance.csv',cb(f,newperf));sources['Stage39_Local_Strategy_Performance']=s;routes[perfpath]=([s],'REGENERATED_FROM_CORRECTED_STAGE38_AND_STAGE35')
    # New fixed-algorithm point estimates: bind original E/F signed aggregate manifests through the signed G plan.
    gr='Stage38G_20261125T104952_627996Z';gbase=f'07_Statistical_Results/Stage38G/{gr}/';gqc=f'14_Quality_Control_and_Audit/Stage38G/{gr}/'
    gc=read(root/r.APPROVAL_REL/'Stage38G_Original/Weight_Recheck.json');gm=take(gbase+'Result_Manifest.json',gc['source_manifest_sha256']);gf=take(gqc+'Scientific_Freeze_APPROVED.json',gc['source_freeze_sha256']);gmd=read(gm);gfd=read(gf);need(gfd['decision']=='yes' and gfd['manifest_sha256']==sha(gm),'G freeze binding');ga=take(gqc+'Inference_Audit.json',gfd['audit_sha256']);need(read(ga)['manifest_sha256']==sha(gm),'G audit binding');gp=take(gqc+'Inference_Contract.json',gmd['plan_sha256']);gplan=read(gp)
    for name,n in [('Brier_Decomposition_Calibration.csv',120),('M29_Saved_Artifact_Inventory.csv',10)]:
        path=gbase+name;b=take(path,gmd['outputs'][path]).read_bytes();need(len(rows(b)[1])==n,'G auxiliary row count');sources['Stage38G_'+Path(name).stem]=put('Exploratory/Stage38G_'+name,b)
    for st,typ,want in [('E','Local_Five_Level_Performance.csv',60),('F','Cross_National_Five_Level_Performance.csv',60)]:
        rid=gplan[st.lower()+'_run_id'];p=f'07_Statistical_Results/Stage38{st}/{rid}/';q=f'14_Quality_Control_and_Audit/Stage38{st}/{rid}/';mf=take(p+'Result_Manifest.json',gplan[st.lower()+'_manifest_sha256']);fr=take(q+'Scientific_Freeze_APPROVED.json',gplan[st.lower()+'_freeze_sha256']);md=read(mf);fd=read(fr);need(fd['decision']=='yes' and fd['result_manifest_sha256']==sha(mf),'E/F freeze binding');au=take(q+'Independent_Replay_Audit.json',fd['audit_sha256']);need(read(au)['result_manifest_sha256']==sha(mf),'E/F audit binding')
        for name,n in [(typ,want),('TopK_Capture.csv',240),('DCA_Data.csv',960)]:
            hits=[(x,h) for x,h in md['aggregate_sha256'].items() if Path(x).name==name];need(len(hits)==1,'E/F aggregate missing '+name);b=take(*hits[0]).read_bytes();need(len(rows(b)[1])==n,'E/F aggregate row count');sources['Stage38'+st+'_'+Path(name).stem]=put('Exploratory/Stage38'+st+'_'+name,b)
    # Historical transport / sensitivity tables have different schemas from corrected R tables.
    # Keep historical signed columns for unaffected scope and attach mandatory corrected R evidence; never pretend schemas are interchangeable.
    side={'Transport_Loss.csv':['Stage32_Corrected_US2021_2023_R_Design_Contrasts'], 'Update_Validation.csv':['Stage33_Corrected_US2021_2023_Stage33_R_Design_Metrics'], 'I9_Transport.csv':['Stage34_Corrected_US2021_2023_Stage34_R_Survey_Contrasts'], 'Same_Algorithm_I7_I9_I10_Performance.csv':['Stage34_Corrected_US2021_2023_Stage34_R_Survey_Contrasts']}
    def select(p,h):
        take(p,h);name=Path(p).name
        items,note=routes.get(p,([{'path':archived_rel(p).as_posix(),'sha256':h}],'HISTORICAL_SIGNED_REPORTING_SOURCE'))
        if name in side:
            items=items+[sources[k] for k in side[name]];note='HISTORICAL TABLE PLUS REQUIRED CORRECTED R SIDECAR; USE CORRECTED US2021_2023 INFERENCE; PANEL_QC_REQUIRED'
        elif '/Stage28/' in p or '/Stage31/' in p:
            k='Stage28_Corrected_R_Design_Metrics' if '/Stage28/' in p else 'Stage31_Corrected_R_Design_Metrics';items=items+[sources[k]];note='HISTORICAL SOURCE PLUS APPROVED CORRECTED DESIGN METRICS; PANEL_QC_REQUIRED'
        elif '/Stage36/' in p or '/Stage37/' in p:note='FRAME_WEIGHT_CHECK_ONLY; NO FULL DESCRIPTIVE_REPLAY; PANEL_QC_REQUIRED'
        elif name in ('Eight_Period_Survey_Contract.csv','Denominator_Manifest.csv','Cohort_Flow.csv'):
            note='HISTORICAL COHORT CONTEXT; USE APPROVED DESIGN COUNTS FOR POSITIVE PHLEBOTOMY FRAME';items=items+[sources['Stage28_Corrected_R_Design_Metadata']]
        elif '/Stage38B/' in p or '/Stage38C/' in p:note='HISTORICAL EXPLORATORY SOURCE; NOT FIVE_LEVEL FIXED_ALGORITHM; PANEL_QC_REQUIRED'
        elif name=='Figure_Table_Contracts.csv':note='ARCHIVED LAYOUT CONTEXT ONLY; NOT CURRENT NUMERIC SOURCE'
        elif name=='Numeric_Reconciliation.csv' and '/Stage38/' in p:note='HISTORICAL AUDIT ONLY; CORRECTED STAGE38 TABLE REQUIRED';items=items+[sources['Stage38_Independent_Replication']]
        return items,note
    route_rows=[]
    def reroute(name,n,level):
        f,contracts=rows(history(root,ADD/name).read_bytes());need(len(contracts)==n,'Historical contract count mismatch '+name)
        for c0 in contracts:
            ps=c0['source_paths'].split('|');hs=c0['source_sha256'].split('|');need(len(ps)==len(hs),'Contract path/hash length mismatch');selected={};notes=[]
            for p,h in zip(ps,hs):
                items,note=select(p,h);notes.append(note)
                for v in items:
                    selected[v['path']]=v['sha256'];route_rows.append(dict(level=level,artifact_id=c0['artifact_id'],panel_id=c0.get('panel_id',''),historical_source=p,selected_path=v['path'],selected_sha256=v['sha256'],scope=note,release='NOT_RELEASED_PANEL_QC_REQUIRED'))
            c0['historical_source_ids']=c0.pop('source_ids');c0['source_paths']='|'.join(selected);c0['source_sha256']='|'.join(selected.values());c0['source_scope']='; '.join(sorted(set(notes)))
            c0['publication_release']='NOT_APPROVED'
        fields=[x for x in f if x!='source_ids']+['historical_source_ids','source_scope','publication_release']
        put(name,cb(fields,contracts));return contracts
    contracts=reroute('Stage39_22_Figure_Table_Contracts.csv',22,'artifact')
    panels=reroute('Stage39_Panel_Level_Source_Contracts.csv',42,'panel')
    put('Reporting/Corrected_Artifact_Panel_Source_Routing.csv',cb(list(route_rows[0]),route_rows))
    d=reg['design'];need(sum(x['n_full'] for x in d)==39278 and sum(x['n_f4'] for x in d)==18821,'Approved design count mismatch');put('Reporting/Approved_Positive_Weight_Design.csv',cb(list(d[0]),d))
    gates=[dict(artifact_id=x['artifact_id'],source_integrity='HASH_CHECKED',panel_source_contract='REBOUND_WITH_LIMITATIONS',plot_generated='NO',manual_panel_qc='PENDING',clinical_interpretation_qc='PENDING',publication_release='NOT_APPROVED') for x in contracts]
    put('Stage39_22_Figure_Release_Gates.csv',cb(list(gates[0]),gates))
    # Full-F4 SHAP summary is unchanged as a descriptive historical source, not new inference.
    shp=(BASE/'Stage38A_SHAP_Top3_Frozen.csv').as_posix();f,sh=rows(history(root,shp).read_bytes());need(len(sh)==18,'SHAP summary count')
    for x in sh:take(x['source_csv'],x['source_sha256'])
    sources['Stage38A_SHAP_Top3']=put('Reporting/Stage38A_SHAP_Top3_Descriptive.csv',cb(f,sh))
    # Rebuild evidence inventory; old Stage39 paths are archival context only.
    ix=[dict(logical_key=k,path=v['path'],sha256=v['sha256'],role='CURRENT_SELECTED_AGGREGATE') for k,v in sorted(sources.items())]
    for role,v in sorted(m['source_snapshot'].items()):
        items,note=select(v['path'],v['sha256'])
        for item in items:ix.append(dict(logical_key=role,path=item['path'],sha256=item['sha256'],role=note))
    for z in route_rows:
        ix.append(dict(logical_key=z['artifact_id']+' / '+z['panel_id'],path=z['selected_path'],sha256=z['selected_sha256'],role=z['scope']))
    put('Master_Evidence_Index.csv',cb(list(ix[0]),ix))
    # Carry limitations, not historical release assertions. Keep numerical claims linked to current tables.
    _,limits=rows(history(root,BASE/'Limitations_Register.csv').read_bytes());_,more=rows(history(root,ADD/'Stage39_Scientific_Limitations.csv').read_bytes())
    lim=[dict(code=x['code'],description=x['description']) for x in limits]+[dict(code=x['limitation_id'],description=x['limitation']) for x in more]+[dict(code='CORRECTION_'+str(i+1),description=v) for i,v in enumerate(reg['limitations'])]
    lim += [dict(code='FIXED_ALGORITHM',description='Stage38D-G post hoc; not independently selected S5/S7/S10. Same survey data; 18 reused assets, 12 refits; no new independent population validation.'),dict(code='RELEASE',description='All 22 artifacts and 42 panels require manual QC; heterogeneous historical table schemas require corrected R sidecars for latest US inference. Stage40 pending.')]
    put('Limitations_Register.csv',cb(list(lim[0]),lim))
    claims=[]
    for x in newkey:
        claims.append(dict(target=x['target'],metric=x['metric'],estimate=x['estimate'],lower95=x['lower95'],upper95=x['upper95'],nominal_p=x['p_value_nominal'],grade=x['evidence_layer'],interpretation=x['interpretation'],source=rp['path']))
    put('Stage39_Key_Claims.csv',cb(list(claims[0]),claims))
    # Summarise the five-level exploratory evidence without creating new tests.
    levels=['I3','I5','I7','I9','I10'];rr=[]
    for role,n in [('local','Exploratory/Stage38E_Local_Five_Level_Performance.csv'),('cross','Exploratory/Stage38F_Cross_National_Five_Level_Performance.csv')]:
        _,data=rows(out[n]);groups={}
        for x in data:
            k=(x['target'],x['algorithm']);t=groups.setdefault(k,{});need(x['information_set'] not in t,'Duplicate fixed algorithm level');t[x['information_set']]=Decimal(x['brier'])
        need(len(groups)==12,'Fixed-algorithm route count')
        for (target,alg),t in sorted(groups.items()):
            need(set(t)==set(levels) and all(t[v].is_finite() for v in levels),'Incomplete route');v=[t[l] for l in levels];diff=[v[i+1]-v[i] for i in range(4)]
            rr.append(dict(role=role,target=target,algorithm=alg,**{l:str(t[l]) for l in levels},I3_I5_improved=v[1]<v[0],non_monotonic=any(x<0 for x in diff) and any(x>0 for x in diff),rebound_triples=sum(diff[i]>0 and diff[i+1]<0 for i in range(3)),best_brier='|'.join(l for l in levels if t[l]==min(v)),grade='POST_HOC_FIXED_ALGORITHM'))
    put('Exploratory/Five_Level_Route_Summary.csv',cb(list(rr[0]),rr))
    _,paired=rows(out['Approved/Stage38G_Paired_Contrasts.csv']);_,reb=rows(out['Approved/Stage38G_Joint_Rebound.csv']);need(len(paired)==1800 and len(reb)==72,'Inference count mismatch')
    holm={}
    for x in paired:
        k=(x['metric'],x['family']);d0=holm.setdefault(k,[0,0]);d0[0]+=1
        try:d0[1]+=int(float(x['p_holm'])<.05)
        except ValueError:pass
    hrows=[dict(metric=k[0],family=k[1],n=v[0],holm_significant=v[1]) for k,v in sorted(holm.items())]
    for role in ('local','cross'):
        sub=[x for x in reb if x['role']==role];need(len(sub)==36,'Rebound group count');hrows.append(dict(metric='brier_rebound',family=role,n=len(sub),holm_significant=sum(float(x['p_holm'])<.05 for x in sub if x['p_holm'])))
    put('Exploratory/Holm_Descriptive_Summary.csv',cb(list(hrows[0]),hrows))
    text0='''# Stage39 current manuscript evidence (not publication approval)

- Prespecified primary: KR2024 paired S5 minus S10 Brier; see Stage39_Key_Claims.csv. The secondary confirmatory gate remains closed. No equivalence or noninferiority conclusion.
- US2021–2023: 6,750 valid positive phlebotomy weights, F4 4,572; 563 Stage38 bootstrap uncertainty records changed, no point estimates or nominal P classifications changed; one nominal DCA interval now includes zero. Use the corrected Stage38 source.
- Five-level fixed algorithm analyses are exploratory and distinct from independent strategy selection. Use the fixed-algorithm route summary and Holm family summary; no new confirmatory inference or clinical equivalence claim.
- Stage36/37: frame/weight verification only. Figure/panel QC and Stage40 remain pending. Historical source paths and corrected R sidecars must not be interchanged mechanically.
'''
    put('Manuscript_Claims_Draft.md',text0.encode())
    put('Stage39_Review_Summary.json',jb({'run_id':RID,'status':'CORRECTED_REPORTING_SOURCES_WITH_LIMITATIONS','positive_weight_total':39278,'F4_total':18821,'latest_US_positive_weight':6750,'latest_US_F4':4572,'primary_gate':'CLOSED','primary_p_value':float(primary[0]['p_value_nominal']),'corrected_Stage38_rows':1810,'Stage38_changed_rows':563,'Stage38_nominal_P_class_changes':0,'Stage38_CI_zero_class_changes':1,'artifact_count':22,'panel_count':42,'publication_release':'NOT_APPROVED','stage40':'PENDING'}))
    put('Reporting/Approved_Reporting_Sources.json',jb({'status':'CORRECTED_REPORTING_SOURCES_ONLY','sources':sources,'design':d,'limitations':reg['limitations'],'primary_gate':'CLOSED','historical_22_artifacts_panel_QC_pending':22,'new_exploratory_sources_not_assigned_figure_numbers':True,'publication_release':'NOT_APPROVED'}))
    out['Stage39_Manifest.json']=jb({'run_id':RID,'status':'CORRECTED_REPORTING_SOURCES_WITH_LIMITATIONS','code_sha256':sha(Path(__file__)),'input_sha256':pins,'outputs_sha256':{(DEST/k).as_posix():digest(v) for k,v in sorted(out.items())},'publication_release':'NOT_APPROVED','notes':['No retraining or new inference','Stage28/38G historical executable sources unchanged','Stage36/37 frame/weight checks only','22 artifact / 42 panel routes require manual QC; corrected R sidecars are not schema-identical replacements']})
    print('[REPORTING_SOURCE_PRECHECK_PASS]',len(pins),'pinned sources;',len(sources),'selected tables; 22 artifacts; 42 panels')
    return out


def tree_hash(base, rels):
    result={}
    for rel in rels:
        p=base/rel
        need(p.exists() and not p.is_symlink(),'Missing/symlink historical path '+str(p))
        files=[p] if p.is_file() else sorted(p.rglob('*'))
        for f in files:
            need(not f.is_symlink(),'Symlink in archive scope '+str(f))
            if f.is_file():result[f.relative_to(base).as_posix()]=sha(f)
    return result

def verify(root):
    archive=root/ARCHIVE;idx=read(archive/'Archive_Inventory.json');need(idx['status']=='HISTORICAL_STAGE39_RELOCATED','Archive index status')
    need(tree_hash(archive,[Path(x) for x in idx['moved_paths']])==idx['files_sha256'],'Historical archive inventory/hash mismatch')
    need(sha(root/CODE)==sha(Path(__file__)),'Installed Stage39 code differs')
    outputs=build_data(root);dest=root/DEST
    need({p.relative_to(dest).as_posix() for p in dest.rglob('*') if p.is_file()}==set(outputs),'Current data inventory differs')
    for n,b in outputs.items():need((dest/n).read_bytes()==b,'Current output mismatch '+n)
    a=read(root/QC/'Current_Approval.json');need(a['decision']=='yes' and a['manifest_sha256']==sha(dest/'Stage39_Manifest.json') and a['archive_index_sha256']==sha(archive/'Archive_Inventory.json') and a['code_sha256']==sha(root/CODE),'Current approval binding differs')
    v=read(root/VERSION);need(v['active_script_sha256'][CODE.name]==sha(root/CODE),'Current version index mismatch')
    need(read(root/OUT/'CURRENT.json')['manifest_sha256']==sha(dest/'Stage39_Manifest.json'),'Current pointer mismatch')
    print('[VERIFIED_STAGE39_CURRENT_WITH_LIMITATIONS]',dest)
    print('[HISTORICAL_STAGE39_ARCHIVED; PANEL_QC_AND_STAGE40_PENDING]')

def replace(root):
    if (root/ARCHIVE).exists():verify(root);return
    need(not (root/DEST).exists(),'Unexpected current Stage39; stop')
    need((root/OLD_CODE).is_file() and sha(root/OLD_CODE)==OLD_CODE_HASH,'Historical Stage39 code missing or changed; stop')
    need(not (root/CODE).exists() and not (root/CODE).is_symlink(),'New English Stage39 path already exists; stop')
    for x in (OUT,QC,SUPPORT,VERSION):need((root/x).exists(),'Historical path missing '+str(x))
    v=read(root/VERSION);need(v.get('active_script_sha256',{}).get(OLD_CODE.name)==OLD_CODE_HASH,'Historical version index mismatch')
    outputs=build_data(root);old=tree_hash(root,MOVES)
    print('[REPLACEMENT_PREFLIGHT_PASS]',len(old),'historical files; current output files',len(outputs))
    print('Archive historical Stage39 data/QC/code/support and snapshot; replace official script and active data. Existing figure scripts with hardcoded old paths require migration. No release or Stage40 approval.')
    need(input('Replace active Stage39 and preserve historical archive? Type yes: ').strip()=='yes','Cancelled')
    need(tree_hash(root,MOVES)==old,'Source changed after preflight')
    archive=root/ARCHIVE;archive.parent.mkdir(parents=True,exist_ok=True)
    # Stage all new files on the project filesystem; rename old trees into archive; rollback on ordinary exceptions.
    with tempfile.TemporaryDirectory(prefix='.stage39-replacement-',dir=root) as tmp:
        t=Path(tmp);new=t/'new';dest=new/DEST;dest.mkdir(parents=True)
        for n,b in outputs.items():p=dest/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        code=new/CODE;code.parent.mkdir(parents=True);shutil.copyfile(Path(__file__),code)
        ix={'status':'HISTORICAL_STAGE39_RELOCATED','moved_paths':[x.as_posix() for x in MOVES],'files_sha256':old,'notice':'Historical manifests retain original relative paths; restore original layout in separate audit workspace to run old verification. Do not use old data for manuscript.'}
        ib=jb(ix);mh=sha(dest/'Stage39_Manifest.json');q=new/QC;q.mkdir(parents=True)
        (q/'Current_Approval.json').write_bytes(jb({'decision':'yes','run_id':RID,'status':'CURRENT_REPORTING_SOURCE_REPLACEMENT_APPROVED_WITH_LIMITATIONS','manifest_sha256':mh,'archive_index_sha256':digest(ib),'code_sha256':sha(code),'publication_release':'NOT_APPROVED'}))
        (new/OUT/'CURRENT.json').write_bytes(jb({'run_id':RID,'directory':DEST.as_posix(),'manifest_sha256':mh,'status':'CURRENT_REPORTING_SOURCES_WITH_LIMITATIONS'}))
        del v['active_script_sha256'][OLD_CODE.name];v['active_script_sha256'][CODE.name]=sha(code);v['stage39_current_manifest']=(DEST/'Stage39_Manifest.json').as_posix();v['stage39_current_manifest_sha256']=mh;v['stage39_historical_snapshot']=(ARCHIVE/VERSION).as_posix();(new/VERSION).write_bytes(jb(v))
        archive.mkdir(exist_ok=False);moved=[];installed=[]
        try:
            for rel in MOVES:
                a=archive/rel;a.parent.mkdir(parents=True,exist_ok=True);(root/rel).rename(a);moved.append(rel)
            (archive/'Archive_Inventory.json').write_bytes(ib)
            for rel in (OUT,QC,CODE,VERSION):
                (root/rel).parent.mkdir(parents=True,exist_ok=True);need(not (root/rel).exists(),'Destination unexpectedly exists '+str(rel));(new/rel).rename(root/rel);installed.append(rel)
            verify(root)
        except BaseException:
            # Preserve the failed candidate in a named directory, and restore historical paths.
            failed=t/'failed';failed.mkdir()
            for rel in reversed(installed):
                p=failed/rel;p.parent.mkdir(parents=True,exist_ok=True);(root/rel).rename(p)
            for rel in reversed(moved):
                (root/rel).parent.mkdir(parents=True,exist_ok=True);(archive/rel).rename(root/rel)
            if archive.exists():archive.rename(root/ARCHIVE.parent/(ARCHIVE.name+'_failed_'+t.name))
            # Move staged/failed evidence outside temporary directory before its cleanup.
            failed.rename(root/ARCHIVE.parent/('Stage39_Failed_Candidate_'+t.name))
            raise
    print('[STAGE39_DIRECT_REPLACEMENT_COMPLETE]')

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--mode',required=True,choices=['inspect','preflight','replace','verify','verify-approved']);ap.add_argument('--run-id');args=ap.parse_args();root=Path.cwd().resolve();need(root.name==ORIG,'Run in original project');need(args.run_id in (None,RID),'Old run IDs are archived; use current Stage39')
    if args.mode in ('inspect','preflight'):
        build_data(root);print('[INSPECT_ONLY_NO_FILES_MODIFIED]')
    elif args.mode=='replace':replace(root)
    else:verify(root)

if __name__=='__main__':
    try:main()
    except Exception as e:sys.exit('[STOP] '+str(e))
