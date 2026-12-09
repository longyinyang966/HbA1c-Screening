#!/usr/bin/env python3
"""Aggregate-only supplement table; reads frozen sources without modifying them."""
import argparse,csv,hashlib,json,shutil,tempfile,math
from pathlib import Path
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
OUT=Path('09_Final_Figures_and_Tables/04_Supplementary_Tables')
CODE=Path('16_Figure_and_Table_Code/05_Supplementary_Table_Code')

import ast,itertools
import numpy as np
import pandas as pd
def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def border(c,edge,sz='6'):
 pr=c._tc.get_or_add_tcPr();b=pr.find(qn('w:tcBorders'))
 if b is None:b=OxmlElement('w:tcBorders');pr.append(b)
 e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),sz);e.set(qn('w:color'),'000000');b.append(e)
def doc_start():
 d=Document();s=d.sections[0];s.orientation=WD_ORIENT.LANDSCAPE;s.page_width=Inches(11.69);s.page_height=Inches(8.27);s.left_margin=s.right_margin=Inches(.55);s.top_margin=s.bottom_margin=Inches(.5)
 st=d.styles['Normal'];st.font.name='Arial';st.font.size=Pt(9);st.paragraph_format.space_after=Pt(0);return d
def ctext(c,text,bold=False,left=False,size=9):
 p=c.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.LEFT if left else WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_before=Pt(0);p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=1.04
 r=p.add_run(str(text));r.font.name='Arial';r.font.size=Pt(size);r.font.color.rgb=RGBColor(0,0,0);r.bold=bold;c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
 return p
def table(d,block,headers,rows,widths,size=9,leftcols=(0,)):
 need(len(headers)==len(widths) and sum(widths)<=10.59,'Table width invalid');tb=d.add_table(rows=0,cols=len(headers));tb.autofit=False;tb.alignment=WD_TABLE_ALIGNMENT.CENTER
 for i,w in enumerate(widths):tb.columns[i].width=Inches(w)
 mar=OxmlElement('w:tblCellMar')
 for side,v in [('top',28),('bottom',28),('left',55),('right',55)]:
  e=OxmlElement('w:'+side);e.set(qn('w:w'),str(v));e.set(qn('w:type'),'dxa');mar.append(e)
 tb._tbl.tblPr.append(mar)
 def new():
  rr=tb.add_row();rr._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
  for c,w in zip(rr.cells,widths):c.width=Inches(w)
  return rr
 rr=new();c=rr.cells[0].merge(rr.cells[-1]);ctext(c,block,True,True,size+0.6);border(c,'top','9');rr._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
 rr=new();rr._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
 for j,(c,v) in enumerate(zip(rr.cells,headers)):ctext(c,v,True,j in leftcols,size);border(c,'bottom','6')
 for vals in rows:
  need(len(vals)==len(headers),'Row width mismatch');rr=new()
  for j,(c,v) in enumerate(zip(rr.cells,vals)):ctext(c,v,False,j in leftcols,size)
 for c in tb.rows[-1].cells:border(c,'bottom','9')
 return tb
def gap(d):
 p=d.add_paragraph();p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(7);p.add_run().font.size=Pt(1)
def save(d,p):
 need(not d.element.xpath('.//w:shd') and not d.element.xpath('.//w:drawing'),'Unexpected shading/drawing');need(not any(x.text.strip() for x in d.paragraphs),'External title/legend found');d.save(p)
def csvout(folder,name,rows):
 need(bool(rows),'Empty source table');keys=list(dict.fromkeys(k for r in rows for k in r));p=folder/(NAME+'_'+name+'.csv')
 with p.open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
 return p

def write(data,folder,hashes,mode):
 folder.mkdir(parents=True,exist_ok=True);blocks=prepare(data);doc(blocks,folder/(NAME+'.docx'))
 for name,rows in blocks.items():csvout(folder,name,rows)
 (folder/(NAME+'_QC_Report.json')).write_text(json.dumps({'status':'PASS','mode':mode,'source_hashes':hashes,'row_counts':{k:len(v) for k,v in blocks.items()},'scope':SCOPE,'publication_release':'author review required','table_title_legend':'not generated'},indent=2),encoding='utf-8')
 return blocks

AGGREGATE_COUNTS={'Selection_Summary':6}
AGGREGATE_FLOATS={'Selection_Summary':('winner_brier','runner_brier','brier_gap','winner_percent','top2_percent')}
def validate_aggregate(b):
 rows=b['Selection_Summary']
 need({(r['country'],r['information_set']):r['winner_id'] for r in rows}==WINNERS,'Frozen selected strategies differ')
 need(all(int(r['valid_replicates'])==1000 for r in rows),'Frozen resample counts differ')

def aggregate_render(root, args):
 # Display-only rebuild from existing aggregate CSV exports. No prepare(), raw records,
 # model execution, or statistical inference. The full pinned-source route is unchanged.
 import os, io
 folder=root/OUT/NAME
 source_dir=args.aggregate_dir.resolve() if args.aggregate_dir else folder
 need(not args.install,'Install these same-name scripts directly; --install is not supported in aggregate mode')
 blocks={}; snapshots={}
 for key, count in AGGREGATE_COUNTS.items():
  p=source_dir/(NAME+'_'+key+'.csv');need(p.is_file(),f'Missing aggregate CSV: {p}')
  raw=p.read_bytes();snapshots[p]=hashlib.sha256(raw).hexdigest()
  reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')));rows=list(reader)
  need(len(rows)==count and all(None not in r and None not in r.values() for r in rows),f'Unexpected aggregate CSV structure: {p}')
  for r in rows:
   for field in AGGREGATE_FLOATS.get(key,()):
    r[field]=float(r[field]);need(math.isfinite(r[field]),f'Nonfinite display field: {p}/{field}')
  blocks[key]=rows
  print('[AGGREGATE SHA256]',p.name,snapshots[p])
 validate_aggregate(blocks)
 if args.check:
  print('[PASS] Aggregate input check; no files changed.');return
 target=folder/(NAME+'.docx');need(args.replace or not target.exists(),'Existing DOCX; use --replace')
 need(not target.is_symlink(),'Refusing symlink output')
 folder.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='.aggregate_render_',dir=folder) as tmp:
  p=Path(tmp)/target.name;doc(blocks,p)
  need(bool(Document(p).tables),'Missing generated Word tables')
  need(all(hashlib.sha256(q.read_bytes()).hexdigest()==h for q,h in snapshots.items()),'Aggregate source changed during build')
  os.replace(p,target)
 print('[PASS]',target,'; aggregate CSVs unchanged; original pinned evidence not independently verified in this mode')

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--replace',action='store_true');p.add_argument('--install',action='store_true');p.add_argument('--aggregate-only',action='store_true',help='Render Word from existing aggregate CSVs only');p.add_argument('--aggregate-dir',type=Path,help='Optional alternative aggregate input folder');a=p.parse_args();root=a.root.resolve()
 if a.aggregate_only:return aggregate_render(root,a)
 need(a.aggregate_dir is None,'--aggregate-dir requires --aggregate-only');data,h=read(root);blocks=prepare(data);print('[PASS]',NAME,{k:len(v) for k,v in blocks.items()});[print('[SOURCE]',k,v) for k,v in h.items()]
 if a.check:print('[PASS] Read-only check; no files changed.');return
 dest=root/OUT/NAME
 with tempfile.TemporaryDirectory(prefix='.supp_table_',dir=root) as td:
  td=Path(td);write(data,td,h,'local_frozen_sources');targets={p:dest/p.name for p in td.iterdir() if p.is_file()}
  if a.install:targets[Path(__file__)]=root/CODE/Path(__file__).name
  need(a.replace or not any(p.exists() for p in targets.values()),'Existing output; use --replace');need(all(sha(root/k)==v for k,v in h.items()),'Frozen source changed during build')
  backups={};done=[]
  try:
   for i,(src,dst) in enumerate(targets.items()):
    dst.parent.mkdir(parents=True,exist_ok=True)
    if dst.exists():b=td/f'backup_{i}';shutil.copy2(dst,b);backups[dst]=b
    done.append(dst);shutil.copy2(src,dst)
  except Exception:
   for dst in reversed(done):
    if dst in backups:shutil.copy2(backups[dst],dst)
    else:dst.unlink(missing_ok=True)
   raise
 print('[PASS]',NAME,'published; original sources unchanged');[print(str(p.relative_to(root))) for p in targets.values()]


def read(root):
 data={}; hashes={}
 for k,(rel,expected) in PIN.items():
  p=(root/rel).resolve();need(p.is_relative_to(root) and p.is_file(),f'Missing frozen source: {rel}')
  raw=p.read_bytes();actual=hashlib.sha256(raw).hexdigest()
  need(actual==expected,f'Source hash mismatch: {rel}\n  expected: {expected}\n  observed: {actual}')
  hashes[rel]=actual
  data[k]=decode(rel,raw)
 return data,hashes

def decode(rel,raw):
 import io
 if rel.endswith('.json'):return json.loads(raw)
 if rel.endswith('.py'):return raw.decode('utf-8-sig')
 return pd.read_csv(io.BytesIO(raw),float_precision='round_trip')

def compact_json(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))

NAME="Table_S04"
SCOPE="Six independently selected strategies, 180 candidates; conditional fixed-OOF PSU resampling, not repeated training or evidence of external superiority."
KR=Path('05_Modeling_and_Validation/01_Korea_Experiments')
US=Path('05_Modeling_and_Validation/02_US_Experiments')
SOURCES={
 'registry':(KR/'Stage12_20261116T103638_549956Z/KR_Model_Registry.csv','1c956a8aef9315cc6693060629a95dcd01f778672cb271e87ef5337b050017ab'),
 'I5':(KR/'Stage13_20261116T124559_774436Z/KR_I5_Thirty_Model_Status.csv','53508bed5a184363ae4f22b374a2c6827d2bb8fb82430bd93d45bdda906d606f'),
 'I7':(KR/'Stage14_20261116T160727_292441Z/KR_I7_Thirty_Model_Status.csv','40d0341a853462bb599358a27a30e7c9789b402410c5be6ed686b93431dae730'),
 'I10':(KR/'Stage15_20261117T044605_373246Z/KR_I10_Thirty_Model_Status.csv','f0f64ab4395d5d15d60956d4b63782c3f042c818ac6085538ea05c12c722da5a'),
 'US':(US/'Stage23_20261118T114530_223474Z/US_All_90_Methods_Scores.csv','b829bb6569711697665acd85ecd946140bf47039d436a203f04a134f1c286dea')}
LEVELS=['I5','I7','I10']; COUNTRIES=['KR','US']; IDS=[f'M{i:02d}' for i in range(1,31)]
# Rank-key digest is independently derived from the final electronic supplementary data (M02).
# This is an audit reference, NOT the source used to populate the figure.
RANK_DIGEST='88c76d3ca34b518da2652864684129b915e69990cb1dcacf27cb63364c159fd7'
WINNERS={('KR','I5'):'M29',('KR','I7'):'M24',('KR','I10'):'M29',**{('US',x):'M03' for x in LEVELS}}
# Readable, unambiguous display forms of registry algorithm names; IDs retain exact identities.
LABELS=['Logistic regression','Ridge logistic regression','Elastic net logistic regression','Restricted cubic spline logistic regression','Generalized additive model','Explainable boosting machine','Classification and regression tree','Bagging','Random forest','Extremely randomized trees','AdaBoost','Histogram gradient boosting','XGBoost','LightGBM','CatBoost','NGBoost','Linear support vector machine','Radial basis function support vector machine','K-nearest neighbors','Linear discriminant analysis','Small multilayer perceptron','RealMLP','TabM','Feature Tokenizer + Transformer','LASSO logistic regression (L1)','Weighted Gaussian naive Bayes','Shrinkage quadratic discriminant analysis','TabR','AutoGluon','FLAML']
def require(ok,msg):
 if not ok: raise ValueError(msg)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()
def field(df, options, name):
 hits=[x for x in options if x in df.columns]
 require(len(hits)>0,f'Missing {name}; observed columns: {list(df.columns)}')
 # If more than one explicitly supported field exists, require agreement before choosing.
 if len(hits)>1:
  for x in hits[1:]:
   a,b=df[hits[0]],df[x]
   try: same=np.allclose(pd.to_numeric(a),pd.to_numeric(b),rtol=0,atol=1e-12,equal_nan=True)
   except (ValueError,TypeError): same=a.astype(str).str.strip().equals(b.astype(str).str.strip())
   require(same,f'Ambiguous {name} columns: {hits}')
 return hits[0]
def parse_eligible(v):
 s=v.astype(str).str.strip().str.lower(); require(s.isin(['true','false','1','0','yes','no']).all(),'Unrecognized eligibility flag');return s.isin(['true','1','yes'])
def normalize(raw,country,level,src,hashval):
 idcol=field(raw,['method_id','algorithm_id'],'method identifier')
 # Korean Stage13–15 status tables use an information-set-specific score field.
 # Only accept the field corresponding to the expected information set.
 score_options=['weighted_oof_brier','best_weighted_oof_brier','oof_weighted_brier','oof_brier_weighted','weighted_oof_brier_full_precision','best_oof_weighted_brier','weighted_brier_oof','brier_weighted_oof']
 if country=='KR':
  require(level in LEVELS,'Missing expected Korean information set')
  score_options.insert(0,f'{level}_oof_weighted_brier')
 scorecol=field(raw,score_options,'weighted out-of-fold Brier score')
 print(f'[SCHEMA PASS] {country} {level or "all sets"}: {scorecol}')
 eligcol=field(raw,['selection_eligible','eligible_for_selection','selection_eligibility','eligible_for_stage16','eligible_for_stage23'],'selection eligibility')
 r=pd.DataFrame({'country':country,'information_set':level if level else raw[field(raw,['information_set'],'information set')], 'method_id':raw[idcol].astype(str),'weighted_oof_brier':pd.to_numeric(raw[scorecol],errors='coerce'),'selection_eligible':parse_eligible(raw[eligcol]),'source_relative_path':str(src),'source_sha256':hashval,'score_field':scorecol,'eligibility_field':eligcol})
 for c in ['status','training_weight_modes','training_weight_mode','official_method_name','method_name']:
  if c in raw: r[c]=raw[c]
 return r

def validate(d):
 from itertools import product
 keys=['country','information_set','method_id']
 require(len(d)==180 and len(d.drop_duplicates(keys))==180 and set(d[keys].itertuples(index=False,name=None))==set(product(COUNTRIES,LEVELS,IDS)),'Expected all 180 unique candidate keys')
 d=d.copy(); d['rank']=np.nan; d['selected']=False
 for (c,l),g in d.groupby(['country','information_set']):
  eligible=g[g.selection_eligible]
  require(len(eligible)==30,'Frozen release expected 30 eligible candidates per country/information set')
  v=eligible.weighted_oof_brier.to_numpy();require(np.isfinite(v).all() and ((v>=0)&(v<=1)).all(),'Invalid eligible score')
  order=eligible.sort_values('weighted_oof_brier');require((np.diff(order.weighted_oof_brier.to_numpy())>1e-12).all(),'Near tie: consult original selection tie protocol; no automatic ranking')
  d.loc[order.index,'rank']=np.arange(1,31);d.loc[order.index[0],'selected']=True
  require(order.iloc[0].method_id==WINNERS[c,l],f'Unexpected selected algorithm {c} {l}')
 d=d.sort_values(keys).reset_index(drop=True);d['rank']=d['rank'].astype(int)
 digest=hashlib.sha256('\n'.join(f'{r.country},{r.information_set},{r.method_id},{int(r.rank)}' for r in d.itertuples()).encode()).hexdigest()
 require(digest==RANK_DIGEST,'180-rank digest differs from final electronic supplement; stop before publishing')
 return d,digest

STABILITY={
 'KR':(KR/'Stage16_20261117T083025745168Z/Winner_Stability.csv','556a45ef80446ee79efa0b4680a0ff61053cc2140126a332b7a2d320f4a88587'),
 'US':(US/'Stage23_20261118T114530_223474Z/US_PSU_Rank_Stability.csv','ae2bc3e638a0850336e31423ade387e227fcb8e8fb735384337985f3291a69da'),
 'US_summary':(US/'Stage23_20261118T114530_223474Z/US_Winner_Stability.csv','1271031467dde387cb550e384f13eb26af6b2bda0dc133a5c2904430a1f28a66'),
 'US_draws':(US/'Stage23_20261118T114530_223474Z/US_PSU_Bootstrap_Winner_Draws.csv','447bc1960972de87f0e79daaa16ec50f022256df37afede1ab76bf408409528d')}
CAPTION=('Supplementary Figure S2. Conditional stability of development algorithm selection. '
 'Panels show the frequency with which each of the five highest-ranked candidates in the original survey-weighted out-of-fold Brier ranking attained rank 1 over primary sampling unit resamples, separately by development country and information set. Left column (A, C, E): Korea, 2022–2023; right column (B, D, F): United States, 2011–2014. Rows correspond to five, seven and ten predictors. The five candidates are fixed by their original full-precision Brier ranking and are displayed in descending order of rank-1 frequency, with ties resolved by original rank. The remaining 25 candidates are pooled as Other algorithms and always displayed last. Coloured bars identify the algorithm independently selected using the original development out-of-fold Brier scores; grey bars denote the other candidates and the pooled category. Frequencies are based on 1,000 primary sampling unit bootstrap resamples in each group (all 1,000 valid). '
 'Resampling was conditional on the frozen out-of-fold predictions, without repeating training or hyperparameter selection. Frequencies quantify conditional selection stability, not the probability of external superiority. The full candidate-level records and original rankings accompany this figure.')
KEYS=['country','information_set','method_id']
EXPECTED={('KR','I5'):810,('KR','I7'):500,('KR','I10'):582,('US','I5'):470,('US','I7'):432,('US','I10'):568}
# Verified from the electronic supplement; calculated independently of the original CSVs.
FREQUENCY_DIGEST='c93dbe19f6263c7278d85edea0c2b3056944ad84ccbf1f57b72d8412ffa76a67'

def stability_frames(rank,kr,us,summary,draws):
 require(len(kr)==90 and len(us)==90 and len(summary)==3 and len(draws)==3000,'Unexpected stability record counts')
 for f in (kr,us):
  require(not f.duplicated(['information_set','method_id']).any(),'Duplicate candidate stability keys')
 require(set(summary.information_set)==set(LEVELS) and not summary.information_set.duplicated().any(),'Invalid United States summary keys')
 require(pd.to_numeric(kr.attempted_replicates).eq(1000).all() and pd.to_numeric(kr.valid_replicates).eq(1000).all(),'Korea valid/attempted denominator changed')
 require(pd.to_numeric(summary.bootstrap_repetitions).eq(1000).all(),'United States attempted denominator changed')
 require(parse_eligible(us.resampling_conditional_on_fixed_oof).all(),'United States resampling scope changed')
 require(draws.winner_method_id.isin(IDS).all() and draws.runner_up_method_id.isin(IDS).all(),'Invalid United States bootstrap winner identifiers')
 require(draws.winner_method_id.ne(draws.runner_up_method_id).all(),'Winner and runner-up match')
 require(not draws.duplicated(['information_set','replicate']).any(),'Duplicate United States bootstrap draws')
 for lev in LEVELS:
  g=draws[draws.information_set.eq(lev)];require(len(g)==1000 and set(pd.to_numeric(g.replicate))==set(range(1,1001)),f'Missing United States valid resamples: {lev}')
 a=kr.copy();a['country']='KR';a['frequency']=pd.to_numeric(a.winner_frequency_valid_only);a['count']=pd.to_numeric(a.winner_count);a['valid_replicates']=pd.to_numeric(a.valid_replicates);a['attempted_replicates']=pd.to_numeric(a.attempted_replicates)
 require(np.allclose(a.frequency,a['count']/a.valid_replicates,rtol=0,atol=1e-12),'Korea counts/frequencies mismatch')
 require(np.allclose(a.winner_frequency_all_attempted,a['count']/a.attempted_replicates,rtol=0,atol=1e-12),'Korea attempted frequency mismatch')
 b=us.copy();b['country']='US';b['frequency']=pd.to_numeric(b.psu_resample_winner_frequency);b['valid_replicates']=1000;b['attempted_replicates']=1000
 counts=draws.groupby(['information_set','winner_method_id']).size().to_dict();b['count']=[counts.get((r.information_set,r.method_id),0) for r in b.itertuples()]
 require(np.allclose(b.frequency,b['count']/1000,rtol=0,atol=1e-12),'United States draw frequencies mismatch')
 a['top2_count']=pd.to_numeric(a.top2_count); a['top2_frequency']=a.top2_count/1000
 require(np.allclose(a.top2_frequency,a.top2_frequency_valid_only,rtol=0,atol=1e-12),'Korea top-two frequencies mismatch')
 runners=draws.groupby(['information_set','runner_up_method_id']).size().to_dict();b['top2_count']=[int(r.count)+runners.get((r.information_set,r.method_id),0) for r in b.itertuples()];b['top2_frequency']=b.top2_count/1000
 require(a.groupby('information_set').top2_count.sum().eq(2000).all() and b.groupby('information_set').top2_count.sum().eq(2000).all(),'Top-two counts must total 2,000 per group')
 a['stability_source']=str(STABILITY['KR'][0]);b['stability_source']=str(STABILITY['US'][0]);a['stability_sha256']=STABILITY['KR'][1];b['stability_sha256']=STABILITY['US'][1]
 require(set(a[KEYS].itertuples(index=False,name=None))==set(rank[rank.country.eq('KR')][KEYS].itertuples(index=False,name=None)),'Korea stability keys mismatch')
 require(set(b[KEYS].itertuples(index=False,name=None))==set(rank[rank.country.eq('US')][KEYS].itertuples(index=False,name=None)),'United States stability keys mismatch')
 d=rank.merge(pd.concat([a,b],ignore_index=True),on=KEYS,validate='one_to_one',suffixes=('','_stability'))
 require(len(d)==180,'Incomplete stability join')
 require(np.array_equal(parse_eligible(d.loc[d.country.eq('KR'),'is_original_winner']).to_numpy(),d.loc[d.country.eq('KR'),'selected'].to_numpy()),'Korea original selection mismatch')
 mask=d.country.eq('US');require(np.array_equal(pd.to_numeric(d.loc[mask,'primary_point_estimate_rank']).to_numpy(),d.loc[mask,'rank'].to_numpy()),'United States original rank mismatch')
 for r in summary.itertuples():
  require(r.primary_winner_method_id==WINNERS['US',r.information_set] and abs(float(r.conditional_psu_winner_frequency)-EXPECTED['US',r.information_set]/1000)<1e-12,'United States summary mismatch')
 require(d.frequency.between(0,1).all() and np.allclose(d['count'],np.round(d['count'])),'Invalid frequencies or counts')
 require(d.groupby(['country','information_set'])['count'].sum().eq(1000).all(),'Group counts do not total 1,000')
 require(all(int(r.count)==EXPECTED[r.country,r.information_set] for r in d[d.selected].itertuples()),'Original winner count mismatch')
 digest=hashlib.sha256('\n'.join(f'{r.country},{r.information_set},{r.method_id},{int(r.count)}' for r in d.sort_values(KEYS).itertuples()).encode()).hexdigest()
 require(digest==FREQUENCY_DIGEST,'Winner-frequency digest differs from electronic supplement')
 return d,digest


PIN={'registry': ('05_Modeling_and_Validation/01_Korea_Experiments/Stage12_20261116T103638_549956Z/KR_Model_Registry.csv', '1c956a8aef9315cc6693060629a95dcd01f778672cb271e87ef5337b050017ab'), 'US': ('05_Modeling_and_Validation/02_US_Experiments/Stage23_20261118T114530_223474Z/US_All_90_Methods_Scores.csv', 'b829bb6569711697665acd85ecd946140bf47039d436a203f04a134f1c286dea'), 'kr_stab': ('05_Modeling_and_Validation/01_Korea_Experiments/Stage16_20261117T083025745168Z/Winner_Stability.csv', '556a45ef80446ee79efa0b4680a0ff61053cc2140126a332b7a2d320f4a88587'), 'us_stab': ('05_Modeling_and_Validation/02_US_Experiments/Stage23_20261118T114530_223474Z/US_PSU_Rank_Stability.csv', 'ae2bc3e638a0850336e31423ade387e227fcb8e8fb735384337985f3291a69da'), 'us_summary': ('05_Modeling_and_Validation/02_US_Experiments/Stage23_20261118T114530_223474Z/US_Winner_Stability.csv', '1271031467dde387cb550e384f13eb26af6b2bda0dc133a5c2904430a1f28a66'), 'draws': ('05_Modeling_and_Validation/02_US_Experiments/Stage23_20261118T114530_223474Z/US_PSU_Bootstrap_Winner_Draws.csv', '447bc1960972de87f0e79daaa16ec50f022256df37afede1ab76bf408409528d'), 'kr_winners': ('05_Modeling_and_Validation/01_Korea_Experiments/Stage16_20261117T083025745168Z/Winner_RunnerUp.csv', '1e15cab3ebb7e3c5552a0059d381492b4ae9f7ce4dd959660e1a04f7606ffed2'), 'us_winners': ('05_Modeling_and_Validation/02_US_Experiments/Stage23_20261118T114530_223474Z/US_Winner_RunnerUp.csv', 'f7776ae63bf2070554191ed5c766eb29ac768f8b5647cf876d6724acacfe2b46'), 'fixed': ('05_Modeling_and_Validation/Stage38D/Stage38D_20261125T065532_200660Z/Model_Manifest.json', 'f552cf7079952b85cbc6da477b54bcd406957e6f9c4b952015e66f44b076ac20'), 'I5': ('05_Modeling_and_Validation/01_Korea_Experiments/Stage13_20261116T124559_774436Z/KR_I5_Thirty_Model_Status.csv', '53508bed5a184363ae4f22b374a2c6827d2bb8fb82430bd93d45bdda906d606f'), 'I7': ('05_Modeling_and_Validation/01_Korea_Experiments/Stage14_20261116T160727_292441Z/KR_I7_Thirty_Model_Status.csv', '40d0341a853462bb599358a27a30e7c9789b402410c5be6ed686b93431dae730'), 'I10': ('05_Modeling_and_Validation/01_Korea_Experiments/Stage15_20261117T044605_373246Z/KR_I10_Thirty_Model_Status.csv', 'f0f64ab4395d5d15d60956d4b63782c3f042c818ac6085538ea05c12c722da5a')}

def prepare(x):
 registry=x['registry'];need(len(registry)==30 and set(registry.method_id)==set(IDS),'Candidate registry mismatch')
 rank=pd.concat([normalize(x[l],'KR',l,*SOURCES[l]) for l in LEVELS]+[normalize(x['US'],'US',None,*SOURCES['US'])],ignore_index=True);rank,digest=validate(rank)
 rank['display_name']=rank.method_id.map(dict(zip(IDS,LABELS)));rank['registry_name']=rank.method_id.map(registry.set_index('method_id').official_method_name)
 d,fdigest=stability_frames(rank,x['kr_stab'],x['us_stab'],x['us_summary'],x['draws'])
 need(len(d)==180,'Candidate count differs');fixed={r['task']:r for r in x['fixed']['entries']};need(len(fixed)==30,'Frozen configurations incomplete')
 winners=[]
 for c in COUNTRIES:
  for l in LEVELS:
   g=d[(d.country==c)&(d.information_set==l)].sort_values('rank');a,b=g.iloc[0],g.iloc[1]
   ref=x['kr_winners' if c=='KR' else 'us_winners'];t=ref.loc[ref.information_set==l];need(len(t)==1,'Winner source not unique');t=t.iloc[0];wc='winner_brier_full_precision' if c=='KR' else 'winner_weighted_oof_brier';rc='runner_up_brier_full_precision' if c=='KR' else 'runner_up_weighted_oof_brier';gc='runner_minus_winner_brier_gap' if c=='KR' else 'runner_minus_winner_signed_brier_difference';
   need(t.winner_method_id==a.method_id and t.runner_up_method_id==b.method_id,'Winner and runner-up disagree with signed summary')
   gap=float(b.weighted_oof_brier-a.weighted_oof_brier);need(np.allclose([a.weighted_oof_brier,b.weighted_oof_brier,gap],[float(t[wc]),float(t[rc]),float(t[gc])],rtol=0,atol=1e-12),'Winner scores/gap disagree with signed summary')
   f=fixed[f'{c}_{a.method_id}_{l}'];need(f['action']=='REUSED' and f['family']==('KR17' if c=='KR' else 'US24'),'Selected model freeze identity differs')
   winners.append(dict(country=c,information_set=l,winner_id=a.method_id,winner_name=a.display_name,winner_brier=float(t[wc]),runner_id=b.method_id,runner_name=b.display_name,runner_brier=float(t[rc]),brier_gap=float(t[gc]),winner_count=int(a['count']),top2_count=int(a.top2_count),winner_percent=100*float(a.frequency),top2_percent=100*float(a.top2_frequency),valid_replicates=int(a.valid_replicates),attempted_replicates=int(a.attempted_replicates),weight_policy=str(t.winner_weight_category if c=='KR' else t.winner_training_weight_modes),configuration=compact_json(f['params']),frozen_model_folder=f['folder'],freeze_family=f['family']))
 cols=['country','information_set','method_id','registry_name','display_name','weighted_oof_brier','rank','selected','selection_eligible','count','frequency','top2_count','top2_frequency','valid_replicates','attempted_replicates','source_relative_path','source_sha256','stability_source','stability_sha256']
 return {'Selection_Summary':winners,'All_180_Candidates':d[cols].to_dict('records')}

def doc(b,path):
 d=doc_start();w=b['Selection_Summary'];v=[]
 for r in w:
  v.append(['Korea' if r['country']=='KR' else 'US',r['information_set'].replace('I','S'),r['winner_id']+' '+r['winner_name'],f"{r['winner_brier']:.6f}",r['runner_id']+' '+r['runner_name'],f"{r['runner_brier']:.6f}",f"{1000*r['brier_gap']:.4f}",f"{r['winner_percent']:.1f}",f"{r['top2_percent']:.1f}",str(r['valid_replicates'])])
 table(d,'A. Development ranking and conditional selection stability',['Population','Strategy','Selected algorithm','Weighted OOF Brier','Runner-up algorithm','Weighted OOF Brier','Gap (×1000)','Rank 1 (%)','Top 2 (%)','Valid resamples'],v,[.75,.55,1.95,1.05,1.95,1.05,.82,.76,.80,.91],8.7,leftcols=(0,2,4))
 gap(d);v=[]
 for r in w:
  p=json.loads(r['configuration']);policy=r['weight_policy'];policy={'WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED':'API forwarded; backend unverified','WEIGHTED_FIT':'Weighted fit','WEIGHTED_FIT_API':'Weighted fit','UNWEIGHTED_EXPLICIT':'Unweighted','EXPLICIT_UNWEIGHTED':'Unweighted','API_FORWARDED_BACKEND_UNVERIFIED':'API forwarded; backend unverified','MIXED_WEIGHT_SUPPORT':'Mixed weight support','AUTOML_WEIGHT_API_FORWARDED_BACKEND_UNVERIFIED':'API forwarded; backend unverified'}.get(policy,policy)
  v.append(['Korea' if r['country']=='KR' else 'US',r['information_set'].replace('I','S'),r['winner_id'], '; '.join(k+' = '+str(x)+(' s' if k=='time_limit' else '') for k,x in p.items()),policy])
 table(d,'B. Frozen configuration and development weight status',['Population','Strategy','Algorithm ID','Frozen parameters','Development weight status'],v,[1.10,.80,1.15,3.80,3.74],9,leftcols=(0,3,4));save(d,path)
if __name__=='__main__':
 try:main()
 except Exception as e:raise SystemExit('[STOP] '+str(e))
