#!/usr/bin/env python3
"""Reformat the supplied Table S03 without rerunning model development."""
from pathlib import Path
import argparse, hashlib, re
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


def rows(table):
    return [[c.text for c in r.cells] for r in table.rows]

def element(tag, **attrs):
    el = OxmlElement('w:'+tag)
    for k,v in attrs.items(): el.set(qn('w:'+k),str(v))
    return el

def cell_border(cell, **edges):
    p=cell._tc.get_or_add_tcPr(); b=p.find(qn('w:tcBorders'))
    if b is None: b=element('tcBorders'); p.append(b)
    for edge,val in edges.items():
        old=b.find(qn('w:'+edge))
        if old is not None: b.remove(old)
        b.append(element(edge,val='single' if val else 'nil',sz=val or 0,color='000000'))

def put(cell, value, size, bold=False, center=False):
    cell.text=value; cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
    p=cell.paragraphs[0]; p.alignment=WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_after=Pt(0); p.paragraph_format.space_before=Pt(0)
    p.paragraph_format.line_spacing=1.05
    for r in p.runs:
        r.font.name='Times New Roman';r.font.size=Pt(size);r.font.bold=bold;r.font.color.rgb=RGBColor(0,0,0)

def heading(doc, title):
    p=doc.add_paragraph(); p.paragraph_format.space_after=Pt(5);p.paragraph_format.space_before=Pt(0)
    p.paragraph_format.keep_with_next=True
    r=p.add_run(title);r.bold=True;r.font.name='Times New Roman';r.font.size=Pt(11)

def table(doc, headers, data, widths, centers=(), size=9.5, pad=50):
    t=doc.add_table(rows=1, cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    for col,w in zip(t.columns,widths): col.width=Inches(w)
    props=t._tbl.tblPr
    b=element('tblBorders');
    for e in ['top','left','bottom','right','insideH','insideV']: b.append(element(e,val='nil'))
    props.append(b)
    m=element('tblCellMar')
    for e,v in [('top',pad),('bottom',pad),('left',65),('right',65)]:m.append(element(e,w=v,type='dxa'))
    props.append(m)
    for i, vals in enumerate([headers]+data):
        r=t.rows[0] if i==0 else t.add_row()
        r._tr.get_or_add_trPr().append(element('cantSplit'))
        if i==0:r._tr.get_or_add_trPr().append(element('tblHeader'))
        for j,(c,v,w) in enumerate(zip(r.cells,vals,widths)):
            c.width=Inches(w);put(c,v,10 if i==0 else size,i==0,j in centers)
            cell_border(c,top=8 if i==0 else 0,bottom=6 if i==0 else (8 if i==len(data) else 0),left=0,right=0)
    return t

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--replace',action='store_true');a=p.parse_args()
    if a.output.exists() and not a.replace: p.error('Output exists; use --replace to replace it.')
    src=Document(a.input)
    assert len(src.tables)==4
    a1,shared,a2,fixed=map(rows,src.tables)
    raw=a1[2:]+a2[2:]
    assert [r[0] for r in raw]==[f'M{i:02d}' for i in range(1,31)]
    assert len(shared)==5 and len(fixed)==8
    assert [r[0] for r in fixed[2:]]==['Korea']*3+['US']*3
    # Exact presentation-only changes, except the RCS knot quantiles and budget definitions
    # verified in Stage 12 and Stage 19 of the supplied experiment-code archive.
    budget={'1':'Core reference','2':'Bounded inner CV','3':'Resource-limited'}
    cleaned=[]
    for id_,alg,pkg,prep,settings,weights,tier in raw:
        pkg=pkg.replace('sklearn (','scikit-learn (')
        prep=prep.replace('Linear transform','Linear preprocessing').replace('Native missing mode','Native missing-value handling').replace('Spline (4 knots)','Restricted cubic spline (4 knots)')
        settings=re.sub(r'\b(max_iter|learning_rate|min_samples_leaf|n_cv|n_refit) (\d+(?:\.\d+)?)',r'\1 = \2',settings)
        settings=settings.replace('No penalty','No regularization penalty').replace('No grid search; No','No grid search; no').replace('no penalty','no regularization penalty')
        settings=settings.replace('200 trees','n_estimators = 200').replace('150 estimators','n_estimators = 150').replace('200 estimators','n_estimators = 200').replace('200 iterations','iterations = 200')
        settings=settings.replace('4 training quantile knots','training quantile knots at 5%, 35%, 65%, 95%')
        settings=settings.replace('1e-12, 1e-09, 1e-06','10⁻¹², 10⁻⁹, 10⁻⁶')
        settings=settings.replace('time_limit = 120; 120 s per fit','time_limit = 120 s per fit').replace('time_budget = 120; 120 s budget','time_budget = 120 s')
        weights={'Weighted fit':'Weighted','Unweighted':'Unweighted','API forwarded; backend unverified':'Weights supplied; backend use not verified'}[weights]
        cleaned.append([id_,alg,pkg,prep,settings,weights,budget[tier]])
    doc=Document(); sec=doc.sections[0];sec.orientation=WD_ORIENT.LANDSCAPE;sec.page_width=Inches(11.69);sec.page_height=Inches(8.27)
    sec.left_margin=sec.right_margin=Inches(.55);sec.top_margin=sec.bottom_margin=Inches(.5)
    normal=doc.styles['Normal'];normal.font.name='Times New Roman';normal.font.size=Pt(9.5);normal.paragraph_format.space_after=Pt(0)
    heads=['ID','Candidate algorithm','Software package (version detected)','Fold-specific preprocessing','Hyperparameter search space and fixed settings','Survey weights in model fitting','Computational budget']
    widths=[.44,1.78,1.12,1.25,3.53,1.43,1.04]
    heading(doc,'A. Candidate algorithms and development settings')
    table(doc,heads,cleaned[:15],widths,centers=(0,),size=9.5,pad=48)
    doc.add_page_break()
    heading(doc,'A. Candidate algorithms and development settings (continued)')
    table(doc,heads,cleaned[15:],widths,centers=(0,),size=9.5,pad=48)
    doc.add_page_break()
    heading(doc,'Shared development settings')
    shared_rows=shared[2:]
    shared_rows[1]=['Fold-specific transformations','Training-fold median imputation for continuous variables, mode imputation for categorical variables, standardisation and fixed education indicators']
    shared_rows[2]=['Internal model tuning','Explicit group-disjoint primary sampling unit (PSU) holdout (20% of groups) for deep learning and AutoML backends']
    shared_rows.append(['Computational budget categories','Core reference: predefined core reference runs; bounded inner CV: bounded inner cross-validation search; resource-limited: bounded resources and required failure logging.'])
    table(doc,['Setting','Specification'],shared_rows,[2.8,7.79],size=10,pad=90)
    pspace=doc.add_paragraph();pspace.paragraph_format.space_after=Pt(0);pspace.paragraph_format.line_spacing=1;pspace.add_run(' ').font.size=Pt(8)
    heading(doc,'B. Fixed-family model configurations')
    fix=[]
    for row in fixed[2:]:
        r=row.copy();r[0]='United States' if r[0]=='US' else r[0];fix.append(r)
    t=table(doc,['Development cohort','Algorithm','Fixed hyperparameter settings','Reused models','Refitted models'],fix,[1.45,2.5,3.25,1.7,1.69],size=10,pad=90)
    for start,end in [(1,3),(4,6)]:
        value=t.cell(start,0).text;c=t.cell(start,0).merge(t.cell(end,0));put(c,value,10,False,True);cell_border(c,top=0,bottom=8 if end==6 else 0,left=0,right=0)
        for i in range(start+1,end+1):
            tc=t.rows[i]._tr.tc_lst[0];pr=tc.get_or_add_tcPr();b=pr.find(qn('w:tcBorders'))
            if b is not None:pr.remove(b)
            b=element('tcBorders');b.append(element('top',val='nil'));b.append(element('bottom',val='single' if i==6 else 'nil',sz=8,color='000000'));pr.append(b)
    # No overall table title, caption or footnote: these are maintained separately.
    a.output.parent.mkdir(parents=True,exist_ok=True);doc.save(a.output)
    print('PASS: 30 candidate algorithms, 6 fixed-family records, 3 planned pages; source SHA-256:',hashlib.sha256(a.input.read_bytes()).hexdigest())
    print(a.output)
if __name__=='__main__':main()
