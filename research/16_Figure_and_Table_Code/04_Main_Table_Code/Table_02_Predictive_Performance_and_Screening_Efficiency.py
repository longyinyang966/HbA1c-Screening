#!/usr/bin/env python3
"""Table 2: source-pinned aggregate-only manuscript table. --check is read-only."""
import argparse,csv,hashlib,json,math,shutil,tempfile
from pathlib import Path
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
NAME='Table_02'; ROOT=Path('07_Statistical_Results'); CUR=ROOT/'Stage39/Current'; EV=ROOT/'Stage39/Final_Reporting_Evidence/20261127T130124_011989Z'; OUT=Path('09_Final_Figures_and_Tables'); CODE=Path('16_Figure_and_Table_Code/04_Main_Table_Code')/Path(__file__).name
TARGETS=['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']; N=dict(zip(TARGETS,[4369,3993,5887,4572])); DF=dict(zip(TARGETS,[165,15,25,15])); LABELS=dict(zip(TARGETS,['Korea 2024','United States 2015–2016','United States 2017–March 2020','United States 2021–2023']))
PIN={
'KR2024':(ROOT/'Stage25/Stage25_20261119T021331_983705Z/R_Design_Metrics.csv','78bf7337b9c385f7ce2f0b17931546f0eafd0220d0d2cf5098a22191fe8e7074'),
'US2015_2016':(ROOT/'Stage26/Stage26_20261119T043231_137829Z/R_Design_Metrics.csv','6a2f2d4394ac65233cdd68ccb1cdcdc728b703436fff9d9b0b6fceeb165fbba0'),
'US2017_Mar2020':(ROOT/'Stage27/Stage27_20261119T070147_720747Z/R_Design_Metrics.csv','1b785d14623ee0b84e6feeb5a1c70152ab6181cd70f3337f2a25caed1d85f9ac'),
'US2021_2023':(CUR/'Approved/Stage28_Corrected_R_Design_Metrics.csv','73877e53637a88c199b3488f10e227af24326975f1121f2300dc4dd4bf4b3e20'),
'local':(CUR/'Reporting/Stage39_Local_Strategy_Performance.csv','16aec1366a0c6b2be8d6709092459e098cc59fab26ddc85cc62a00d85a884d4e'),
'capacity':(EV/'Age_Benchmark/Capacity_Benchmark.csv','42745f168b786fe09f9cd483f1f57fdb2b016d6591aa32a665025eb0780beac8'),
'screening_ci':(Path('07_Statistical_Results/Stage39/Historical_Weight_Reporting_Correction/20261209T091731_490693Z/Stage38_Corrected.csv'),'9def69a82f5e338e71a00777ed096c9616198a6d52d721c4c9da359e1f8f23c0'),
'capture_ci':(Path('07_Statistical_Results/Stage39/Historical_Weight_Reporting_Correction/20261209T091731_490693Z/Stage38H_Corrected.csv'),'4843f04382b299ecde606eb4c7b690b8631328b39834927926a5f8c20de4f43c'),
}
MODELS={'M03':'Elastic net logistic regression','M24':'Feature Tokenizer + Transformer','M29':'AutoGluon'}
# Frozen selection identities (Figure S1, independent selection by country and information set).
WINNERS={(t,k):('M24' if k==7 else 'M29') if t=='KR2024' else 'M03' for t in TARGETS for k in (5,7,10)}
def need(ok,msg):
 if not ok: raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def eq(a,b,msg,tol=1e-9):
 need(math.isclose(float(a),float(b),rel_tol=0,abs_tol=tol),f'{msg}: {a} != {b}')
def one(rows,**keys):
 q=[r for r in rows if all(str(r.get(k))==str(v) for k,v in keys.items())];need(len(q)==1,f'Expected unique source row {keys}; found {len(q)}');return q[0]

# Historical reporting correction: independent aggregate evidence, not a replacement freeze.
HISTORICAL_EVIDENCE = Path('07_Statistical_Results/Stage39/Historical_Weight_Reporting_Correction/20261209T091731_490693Z')
HISTORICAL_REPORT_SHA = '884d65db9908f96f5f47d6c89f40134276fedccc074d699c3a2b0c99aabf05d7'
def historical_reporting_guard(root):
    p = root / HISTORICAL_EVIDENCE / 'Audit_Report.json'
    a = root / HISTORICAL_EVIDENCE / 'Author_Reporting_Approval.json'
    if not p.is_file() or sha(p) != HISTORICAL_REPORT_SHA:
        raise ValueError('Missing or modified historical audit report')
    d = json.loads(a.read_text(encoding='utf-8'))
    if d.get('decision') != 'APPROVE_REPORTING_CORRECTION' or d.get('audit_report_sha256') != HISTORICAL_REPORT_SHA:
        raise ValueError('Historical reporting correction requires explicit author approval')
    return {str(p.relative_to(root)): HISTORICAL_REPORT_SHA, str(a.relative_to(root)): sha(a)}

def read(root):
 frames={}; hashes=historical_reporting_guard(root)
 for k,(rel,h) in PIN.items():
  p=root/rel;need(p.is_file(),f'Missing frozen source: {rel}');need(sha(p)==h,f'Hash mismatch: {rel}')
  with p.open(encoding='utf-8-sig',newline='') as f: frames[k]=list(csv.DictReader(f))
  hashes[str(rel)]=h
 return frames,hashes

def validate(frames):
 need(len(frames['local'])==12 and len(frames['capacity'])==64 and len(frames['capture_ci'])==28,'Source row counts differ')
 need(len(frames['screening_ci'])==1810,'Corrected Stage38 independent replication row count mismatch')
 out=[]
 for t in TARGETS:
  need(len(frames[t])==18,f'{t}: expected 18 design metrics')
  for k in (5,7,10):
   s=f'S{k}'; q=one(frames['local'],target=t,strategy=s+'_LOCAL'); eq(q['n_f4'],N[t],f'{t}/{s} n')
   c=[x for x in frames['capacity'] if x['target']==t and x['strategy']==s and math.isclose(float(x['capacity']),.2)];need(len(c)==1,'Capacity key mismatch');c=c[0]
   eq(c['n_f4'],N[t],'capacity n');eq(c['effective_capacity'],.2,'capacity fraction')
   ci=one(frames['capture_ci'],target=t,metric=s);eq(ci['n_f4'],N[t],'capture CI n');eq(ci['df'],DF[t],'capture CI df');eq(ci['estimate'],c['capture'],'capture CI point');need(float(ci['lower95'])<=float(ci['estimate'])<=float(ci['upper95']),'invalid capture CI')
   row={'target':t,'population':LABELS[t],'n_f4':N[t],'df':DF[t],'strategy':s,'predictors':k,'algorithm_id':WINNERS[t,k],'algorithm':MODELS[WINNERS[t,k]]}
   for metric,prefix in [('brier','b'),('auroc','auc'),('calibration_intercept','cal_int'),('calibration_slope','cal_slope')]:
    z=one(frames[t],metric=prefix+str(k));eq(z['df'],DF[t],f'{t} {metric} df');p,lo,hi=[float(z[a]) for a in ['estimate','lower95','upper95']];need(all(map(math.isfinite,[p,lo,hi])) and lo<=p<=hi,'Invalid CI')
    row[metric]=p;row[metric+'_lower95']=lo;row[metric+'_upper95']=hi;row[metric+'_se']=float(z['se']);row[metric+'_source_key']=prefix+str(k);row[metric+'_method']=z['notes']
   for f,g in [('weighted_brier','brier'),('brier_lower95','brier_lower95'),('brier_upper95','brier_upper95')]:eq(q[f],row[g],t+' '+s+' '+g)
   for f,g in [('top20_capture','capture'),('top20_ppv','PPV'),('top20_nns','NNS')]:eq(q[f],c[g],t+' '+s+' '+g)
   for f in ['capture','PPV','NNS','cases_per_1000']:row[f]=float(c[f]);need(math.isfinite(row[f]),'nonfinite screening metric')
   need(0<=row['brier']<=1 and 0<=row['auroc']<=1 and 0<=row['capture']<=1 and 0<row['PPV']<=1,'Out-of-range estimate')
   eq(row['NNS'],1/row['PPV'],'NNS identity');eq(row['cases_per_1000'],200*row['PPV'],'cases/1000 identity');row['capture_lower95']=float(ci['lower95']);row['capture_upper95']=float(ci['upper95']);row['capture_se']=float(ci['se']);row['effective_capacity']=float(c['effective_capacity']);row['metrics_source']=str(PIN[t][0]);row['capacity_source']=str(PIN['capacity'][0]);row['capture_ci_source']=str(PIN['capture_ci'][0]);
   for field in ('PPV','NNS'):
    z=one(frames['screening_ci'],target=t,family='TOPK_DCA_F4_BOOTSTRAP',strategy=s+'_LOCAL',metric=s+'_LOCAL__top20_'+field.lower())
    need(z['status']=='ESTIMABLE' and z['method']=='R_SURVEY_STRATIFIED_PSU_BOOTSTRAP_RETHRESHOLD','Unexpected screening inference method/status')
    eq(z['n_f4'],N[t],f'{t}/{s} {field} n');eq(z['df'],DF[t],f'{t}/{s} {field} df');eq(z['estimate'],row[field],f'{t}/{s} {field} point')
    lo,hi,se=map(float,[z['lower95'],z['upper95'],z['se']]);need(all(map(math.isfinite,[lo,hi,se])) and lo<=row[field]<=hi and se>=0,'Invalid screening CI')
    row[field+'_lower95']=lo;row[field+'_upper95']=hi;row[field+'_se']=se;row[field+'_method']=z['method'];row[field+'_source_key']=z['metric']
   row['screening_ci_source']=str(PIN['screening_ci'][0]);out.append(row)
 need(len(out)==12,'Expected 12 strategies');return out

def border(cell,edge,val='single',size='6'):
 pr=cell._tc.get_or_add_tcPr(); b=pr.find(qn('w:tcBorders'))
 if b is None:b=OxmlElement('w:tcBorders');pr.append(b)
 tag=OxmlElement('w:'+edge);tag.set(qn('w:val'),val);tag.set(qn('w:sz'),size);tag.set(qn('w:color'),'000000');b.append(tag)
def celltext(cell,text,bold=False,size=8.6,left=False):
 p=cell.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.LEFT if left else WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_after=Pt(0);p.paragraph_format.space_before=Pt(0);p.paragraph_format.line_spacing=1.04
 r=p.add_run(text);r.font.name='Arial';r.font.size=Pt(size);r.bold=bold;r.font.color.rgb=RGBColor(0,0,0);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER

def doc(rows,path):
 d=Document();s=d.sections[0];s.orientation=WD_ORIENT.PORTRAIT;s.page_width=Inches(8.27);s.page_height=Inches(11.69);s.left_margin=s.right_margin=Inches(.55);s.top_margin=Inches(.50);s.bottom_margin=Inches(.50)
 sty=d.styles['Normal'];sty.font.name='Arial';sty.font.size=Pt(9);sty.paragraph_format.space_after=Pt(0)
 widths=[.68,1.36,1.28,1.28,1.28,1.28];need(sum(widths)<=7.17,'Table too wide')
 tb=d.add_table(rows=0,cols=6);tb.alignment=WD_TABLE_ALIGNMENT.CENTER;tb.autofit=False
 for i,w in enumerate(widths):tb.columns[i].width=Inches(w)
 margins=OxmlElement('w:tblCellMar')
 for side,v in [('top',0),('bottom',0),('left',45),('right',45)]:
  e=OxmlElement('w:'+side);e.set(qn('w:w'),str(v));e.set(qn('w:type'),'dxa');margins.append(e)
 tb._tbl.tblPr.append(margins)
 def newrow():
  rr=tb.add_row()
  for c,w in zip(rr.cells,widths):c.width=Inches(w)
  rr._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'));return rr
 def span(text,top=False,bottom=False,size=9):
  rr=newrow();c=rr.cells[0].merge(rr.cells[-1]);celltext(c,text,True,size)
  c.paragraphs[0].paragraph_format.space_before=Pt(2)
  c.paragraphs[0].paragraph_format.space_after=Pt(1)
  if top:border(c,'top',size='9')
  if bottom:border(c,'bottom',size='5')
 def interval(r,k,scale=1,digits=3):
  return f'{r[k]*scale:.{digits}f}\n({r[k+"_lower95"]*scale:.{digits}f}–{r[k+"_upper95"]*scale:.{digits}f})'
 for block in ('performance','screening'):
  span('Predictive performance' if block=='performance' else 'Screening at 20% capacity',top=True,size=9.5)
  rr=newrow()
  if block=='performance':
   cells=rr.cells;heads=['Strategy','Selected algorithm','Brier score\n(95% CI)','AUROC\n(95% CI)','Intercept\n(95% CI)','Slope\n(95% CI)']
  else:
   c=rr.cells[0].merge(rr.cells[1]);cells=[c]+list(rr.cells[2:]);heads=['Strategy','Case capture, %\n(95% CI)','PPV, %\n(95% CI)','NNS\n(95% CI)','Cases per 1000']
  for c,h in zip(cells,heads):celltext(c,h,True,9);border(c,'bottom',size='7')
  for t in TARGETS:
   span(LABELS[t]+f' (n = {N[t]})',size=9.2)
   for r in [x for x in rows if x['target']==t]:
    rr=newrow()
    if block=='performance':
     cells=rr.cells;values=[r['strategy'],r['algorithm'],interval(r,'brier'),interval(r,'auroc'),interval(r,'calibration_intercept'),interval(r,'calibration_slope')]
    else:
     c=rr.cells[0].merge(rr.cells[1]);cells=[c]+list(rr.cells[2:]);values=[r['strategy'],interval(r,'capture',100,1),interval(r,'PPV',100,1),interval(r,'NNS',1,1),f"{r['cases_per_1000']:.1f}"]
    for j,(c,v) in enumerate(zip(cells,values)):celltext(c,v,size=9,left=(block=='performance' and j==1))
 for c in tb.rows[-1].cells:border(c,'bottom',size='9')
 need(len(d.tables)==1 and not any(p.text.strip() for p in d.paragraphs),'DOCX must contain only the editable table')
 need(not d.element.xpath('.//w:shd') and not d.element.xpath('.//w:drawing'),'Shading or drawing found in table document')
 d.save(path)

def write(rows,folder,hashes,mode):
 folder.mkdir(parents=True,exist_ok=True);doc(rows,folder/f'{NAME}.docx')
 with (folder/f'{NAME}_Source_Data.csv').open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 (folder/f'{NAME}_QC_Report.json').write_text(json.dumps({'status':'PASS','mode':mode,'reporting_correction':'Historical Stage38 audit 20261209T091731_490693Z; author-approved reporting overlay; historical freezes retained','rows':len(rows),'populations':N,'source_hashes':hashes,'model_selection':'Frozen S1 identities','checks':['Brier and intervals match Stage39','capture, PPV, NNS match Stage39','capacity and capture CI sample/point agreement','NNS and cases/1000 identities'],'display':'Brier, AUROC, calibration intercept and slope: 3 decimals; capture, PPV, NNS and cases/1000: 1 decimal; nominal 95% intervals for all except cases/1000','screening_interval_source':'Corrected Stage38 independent stratified PSU bootstrap with rethresholding; PPV and NNS estimates verified against capacity records','publication_release':'author review required'},indent=2),encoding='utf-8')

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--replace',action='store_true');p.add_argument('--install',action='store_true');a=p.parse_args();root=a.root.resolve();frames,h=read(root);rows=validate(frames);print('[PASS] 12 local strategies, Brier/AUROC/calibration intervals and 20% screening metrics validated.');[print('[SOURCE]',k,v) for k,v in h.items()]
 if a.check:return
 dest=OUT/'03_Main_Tables'/NAME; targets={f'{NAME}.docx':dest/f'{NAME}.docx',f'{NAME}_Source_Data.csv':dest/f'{NAME}_Source_Data.csv',f'{NAME}_QC_Report.json':dest/f'{NAME}_QC_Report.json'}
 if a.install:targets[Path(__file__).name]=CODE
 need(a.replace or not any((root/x).exists() for x in targets.values()),'Existing outputs; use --replace');need((root/OUT).is_dir(),'Project output root missing')
 with tempfile.TemporaryDirectory(prefix='.table02_',dir=root/OUT) as tmp:
  tmp=Path(tmp);write(rows,tmp,h,'local_frozen_sources');
  if a.install:shutil.copy2(__file__,tmp/Path(__file__).name)
  need(all(sha(root/k)==v for k,v in h.items()),'Source changed during build')
  old={};done=[]
  try:
   for j,(src,rel) in enumerate(targets.items()):
    dst=root/rel;dst.parent.mkdir(parents=True,exist_ok=True)
    if dst.exists():backup=tmp/f'backup_{j}';shutil.copy2(dst,backup);old[dst]=backup
    done.append(dst);shutil.copy2(tmp/src,dst)
  except Exception:
   for dst in reversed(done):
    if dst in old:shutil.copy2(old[dst],dst)
    else:dst.unlink(missing_ok=True)
   raise
 print('[PASS] Table 2 published; frozen sources unchanged.');[print(x) for x in targets.values()]
if __name__=='__main__':
 try:main()
 except Exception as exc:raise SystemExit('[STOP] '+str(exc))
