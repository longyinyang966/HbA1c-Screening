#!/usr/bin/env python3
"""Generate Table S9 from pinned aggregate verification records; no model execution."""
import argparse, csv, hashlib, io, json, math, os, shutil, tempfile, zipfile
from pathlib import Path

PINS = {'Local_Deployment_Smoke.json': ('Local_Deployment_Smoke.json', '320853a648a38080493739c42e6e26937018c4f781bf686a6a73ff47347c08ca'), 'Historical_Comparison.csv': ('Private_Approvals/Stage41F2b_Individual_Capacity_20261204T165653_974149Z/Source/Historical_Comparison.csv', '38f6d95f6d5895502a483c9cf210569a68bd7151215d44f36a6b136ebbc9de3b'), 'Historical_Model_Replay.json': ('Private_Approvals/Stage41F3_Reset_Manifest_Recovery_20261204T173326_238977Z/Source/Historical_Model_Replay.json', 'd5ef33e6f4bfc5475281b5d2ac0a11dadcb664e9a54562767a253d4f8a7f669a'), 'Synthetic_Model_Comparison.json': ('Private_Approvals/Stage41F3_Reset_Manifest_Recovery_20261204T173326_238977Z/Source/Synthetic_Model_Comparison.json', '1ab4832739443732e27994f1cb9f55a835b164514b37110bc2797b1980dd2554'), 'Korean_Browser_Regression.json': ('Private_Approvals/Stage41G_Research_Presentation_20261204T180234_392992Z/Source/Korean_Browser_Regression.json', '8d34a3d4127ce880495ab660b8c7bb7270ee505143d39cc509d7619a8e574497'), 'Research_Live_Regression.json': ('Private_Approvals/Stage41G_Research_Presentation_20261204T180234_392992Z/Source/Research_Live_Regression.json', '07252483ba80b75a82a243ba4887e65ac0679d8ce6fec119d1d477be651e7658'), 'Research_Offline_Regression.json': ('Private_Approvals/Stage41G_Research_Presentation_20261204T180234_392992Z/Source/Research_Offline_Regression.json', '7f13e80552e91efbe4231cf9c158eaa0305fe5d6d959475358b0364300cf3c14'), 'US_Regression.json': ('Private_Approvals/Stage41G_Research_Presentation_20261204T180234_392992Z/Source/US_Regression.json', '26e9de4a432492af09cd7168f5bba957733b209626177bb318892172e3b469ce'), 'Visual_Regression.json': ('Private_Approvals/Stage41G_Research_Presentation_20261204T180234_392992Z/Source/Visual/Visual_Regression.json', 'ca61e8fec00bd698b37d3a10096eefc6fc7f4c620ef3f9211c293b5274459a51'), 'Stage41H_Manifest.json': ('Stage41H_Manifest.json', '442783a51feddbc5b424cd79189d7830540c47181a07060f180c4035f250fadc')}
TITLE = 'Table S9. Numerical consistency and software verification of the web-based research implementation.'
NOTE = ('Notes: Maximum absolute prediction differences were 2.22 × 10⁻¹⁶ for the US estimators and '
        '5.96 × 10⁻⁸ for Korean single-case versus batch comparisons. Capacity replay comparisons include '
        'metrics on different scales. Panel A checks are reported separately because numerical and regression '
        'verification can overlap. Panel C evaluates the local service only.')
RELEASE = Path('14_Quality_Control_and_Audit/Stage41/Final_Delivery/Stage41H_Local_Release')
OUT = Path('09_Final_Figures_and_Tables/04_Supplementary_Tables/Table_S09')

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def collect(read):
    data = {}
    for key, (path, expected) in PINS.items():
        raw = read(path)
        require(sha(raw) == expected, 'Evidence hash mismatch: '+path)
        data[key] = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))) if key.endswith('.csv') else json.loads(raw)
    manifest = data['Stage41H_Manifest.json']
    for key, (path, expected) in PINS.items():
        if key != 'Stage41H_Manifest.json':
            require(manifest['outputs_sha256'][path] == expected, 'Manifest hash mismatch: '+path)
    require(manifest['local_web_release_frozen'] is True and manifest['no_training'] is True and manifest['no_new_statistical_inference'] is True, 'Unexpected release scope')
    results = []
    def add(panel, label, key, checks, passed, expected, basis, max_error=None):
        require(checks == expected and passed == checks, f'{label}: {passed}/{checks}, expected {expected}')
        results.append(dict(panel=panel, verification_component=label, checks_n=checks, passed_n=passed,
                            evidence_path=PINS[key][0], evidence_sha256=PINS[key][1], counting_basis=basis,
                            maximum_absolute_difference=max_error))
    def count(items, flag='pass'):
        return len(items), sum(x[flag] is True for x in items)
    us = data['US_Regression.json']; us_checks = [x for group in us['groups'].values() for x in group]
    synthetic = [x for x in us_checks if x['name'] == 'built-in 396 predictions']
    require(len(synthetic)==1 and synthetic[0]['pass'] is True, 'US synthetic aggregate check failed')
    require(us['max_prediction_error'] == 2.220446049250313e-16, 'US reported error changed')
    # The source records a successful aggregate check, not 396 individually logged outcomes.
    add('A','US model prediction comparisons','US_Regression.json',us['prediction_count'],us['prediction_count'],396,'Reported synthetic comparison count; aggregate built-in prediction check passed',us['max_prediction_error'])
    key='Historical_Model_Replay.json'; rows=data[key]
    require({r['model'] for r in rows}=={'S5_KR','S7_KR','S10_KR'} and all(r['n']==8243 for r in rows), 'Historical model scope mismatch')
    add('A','Korean historical prediction fingerprints',key,len(rows),sum(r['passed'] is True and r['expected']==r['actual'] for r in rows),3,'One development-prediction fingerprint per model (8243 predictions each)')
    key='Synthetic_Model_Comparison.json'; rows=data[key]['rows']; err=max(float(r['abs_error']) for r in rows)
    require(err==5.960464477539063e-08 and all(math.isfinite(float(r['abs_error'])) for r in rows), 'Korean error changed')
    add('A','Korean single-case versus batch comparisons',key,*count(rows,'passed'),18,'Synthetic singleton versus batch comparison rows',err)
    key='Historical_Comparison.csv'; rows=data[key]
    require(len({(r['target'],r['capacity'],r['source'],r['metric']) for r in rows})==320 and len({(r['target'],r['capacity']) for r in rows})==16 and len({r['source'] for r in rows})==2 and len({r['metric'] for r in rows})==10,'Capacity grid mismatch')
    add('A','Native S5 capacity replay comparisons',key,len(rows),sum(r['status']=='PASS' and 0<=float(r['abs_error'])<=float(r['tolerance']) for r in rows),320,'16 cohort-capacity combinations × 10 metrics × 2 sources (mixed scales)',max(float(r['abs_error']) for r in rows))
    add('B','US browser regression','US_Regression.json',*count(us_checks),92,'All recorded check objects across three groups')
    for label,key,expected in [('Korean browser regression','Korean_Browser_Regression.json',77),('Research interface regression','Research_Offline_Regression.json',166),('Live recalibration regression','Research_Live_Regression.json',13),('Desktop and mobile layout checks','Visual_Regression.json',26)]:
        add('B',label,key,*count(data[key]['checks']),expected,'Recorded check objects')
    key='Local_Deployment_Smoke.json'; smoke=data[key]; lookup={r['name']:r for r in smoke['checks']}
    groups=[('Web asset and HTTP policy consistency',['Approved HTML byte identity','CSP same-origin and no-store']),('Korean model readiness',['Three Korean models ready']),('Korean hypothetical prediction examples',['S5_KR signed hypothetical example','S7_KR signed hypothetical example','S10_KR signed hypothetical example']),('Request and private-file access restrictions',['Foreign origin rejected','Private file route rejected'])]
    require(len(lookup)==len(smoke['checks'])==8 and set(lookup)=={n for _,names in groups for n in names} and smoke['status']=='PASS', 'Deployment check names or status changed')
    for label,names in groups:
        add('C',label,key,*count([lookup[n] for n in names]),len(names),'Named local deployment checks: '+'; '.join(names))
    require(sum(r['checks_n'] for r in results if r['panel']=='B')==manifest['recorded_prior_software_checks']==374,'Regression subtotal mismatch')
    require(sum(r['checks_n'] for r in results if r['panel']=='C')==manifest['new_local_smoke_checks']==8,'Deployment subtotal mismatch')
    return results, manifest

def display_rows(results):
    rows=[('Verification component','Checks, n','Passed, n','header')]
    for panel,label in [('A','Numerical consistency and capacity replay'),('B','Final software regression testing'),('C','Local deployment verification')]:
        rows.append((panel+'. '+label,'','','section'))
        selected=[r for r in results if r['panel']==panel]
        rows.extend((r['verification_component'],str(r['checks_n']),str(r['passed_n']),'data') for r in selected)
        if panel!='A':
            rows.append(('Subtotal',str(sum(r['checks_n'] for r in selected)),str(sum(r['passed_n'] for r in selected)),'subtotal'))
    return rows

def make_docx(path, rows):
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    d=Document(); s=d.sections[0]; s.page_width=Inches(8.268); s.page_height=Inches(11.693)
    s.left_margin=s.right_margin=Inches(.68); s.top_margin=s.bottom_margin=Inches(.8)
    normal=d.styles['Normal']; normal.font.name='Times New Roman'; normal.font.size=Pt(10)
    p=d.add_paragraph(); p.paragraph_format.space_after=Pt(6); p.paragraph_format.keep_with_next=True
    r=p.add_run(TITLE); r.bold=True; r.font.name='Times New Roman'; r.font.size=Pt(11)
    t=d.add_table(rows=len(rows), cols=3); t.autofit=False; t.alignment=WD_TABLE_ALIGNMENT.CENTER
    # Traditional three-line table: top, header separator and bottom only.
    borders=OxmlElement('w:tblBorders')
    for edge in ('top','left','bottom','right','insideH','insideV'):
        b=OxmlElement('w:'+edge)
        b.set(qn('w:val'),'single' if edge in ('top','bottom') else 'nil')
        if edge in ('top','bottom'):
            b.set(qn('w:sz'),'8'); b.set(qn('w:color'),'000000')
        borders.append(b)
    t._tbl.tblPr.append(borders)
    for col,w in zip(t.columns,(4.75,1.02,1.02)): col.width=Inches(w)
    for i,(label,n,passed,kind) in enumerate(rows):
        row=t.rows[i]; trpr=row._tr.get_or_add_trPr(); trpr.append(OxmlElement('w:cantSplit'))
        if kind=='header': trpr.append(OxmlElement('w:tblHeader'))
        for j,value in enumerate((label,n,passed)):
            c=row.cells[j]; c.width=Inches((4.75,1.02,1.02)[j]); c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if kind=='header':
                cb=OxmlElement('w:tcBorders'); b=OxmlElement('w:bottom')
                b.set(qn('w:val'),'single'); b.set(qn('w:sz'),'4'); b.set(qn('w:color'),'000000')
                cb.append(b); c._tc.get_or_add_tcPr().append(cb)
            p=c.paragraphs[0]; p.alignment=WD_ALIGN_PARAGRAPH.LEFT if j==0 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before=Pt(1); p.paragraph_format.space_after=Pt(1); p.paragraph_format.line_spacing=1.05
            r=p.add_run(value); r.font.name='Times New Roman'; r.font.size=Pt(9); r.bold=kind!='data'
            r.font.color.rgb=RGBColor.from_string('000000')
    p=d.add_paragraph(); p.paragraph_format.space_before=Pt(7); p.paragraph_format.line_spacing=1.05
    r=p.add_run(NOTE); r.font.name='Times New Roman'; r.font.size=Pt(9)
    d.core_properties.title=TITLE; d.core_properties.author=''; d.core_properties.comments=''
    d.save(path)

def make_png(path, rows):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import textwrap
    plt.rcParams['font.family']=['Times New Roman','Liberation Serif','DejaVu Serif']
    fig,ax=plt.subplots(figsize=(7.15,6.5),dpi=300); fig.patch.set_facecolor('white'); ax.axis('off'); ax.set_position([.03,.03,.94,.94])
    ax.text(0,1,TITLE,transform=ax.transAxes,fontsize=10.5,weight='bold',va='top',wrap=True)
    top=.90; height=.036
    for y,lw in [(top,1.0),(top-height,.5),(top-len(rows)*height,1.0)]:
        ax.plot([0,1],[y,y],transform=ax.transAxes,color='black',lw=lw,clip_on=False)
    for i,(label,n,passed,kind) in enumerate(rows):
        y=top-i*height
        for x,value,align in [(0.008,label,'left'),(.775,n,'center'),(.925,passed,'center')]:
            ax.text(x,y-height/2,value,transform=ax.transAxes,ha=align,va='center',fontsize=9,weight='bold' if kind!='data' else 'normal',color='black')
    ax.text(0,top-len(rows)*height-.025,textwrap.fill(NOTE,width=109),transform=ax.transAxes,va='top',fontsize=8.5,linespacing=1.35)
    fig.savefig(path,dpi=300,facecolor='white'); plt.close(fig)

def aggregate_render(root, out, args):
    source_dir=args.aggregate_dir.resolve() if args.aggregate_dir else root/OUT
    path=source_dir/'Table_S09_Source_Data.csv'
    require(path.is_file(),f'Missing aggregate CSV: {path}')
    raw=path.read_bytes(); digest=sha(raw)
    results=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    expected={'A':[396,3,18,320],'B':[92,77,166,13,26],'C':[2,1,3,2]}
    require(len(results)==13 and all(None not in r and None not in r.values() for r in results),'Unexpected S9 aggregate structure')
    for r in results:
        r['checks_n']=int(r['checks_n']);r['passed_n']=int(r['passed_n'])
        require(r['checks_n']==r['passed_n'],'S9 check/pass mismatch')
    require(all([r['checks_n'] for r in results if r['panel']==p]==v for p,v in expected.items()),'S9 frozen component counts/order differ')
    print('[AGGREGATE SHA256]',path.name,digest)
    if args.check:
        print('[PASS] Aggregate input check; no files changed.');return
    target=out/'Table_S09.docx'
    require(args.replace or not target.exists(),'Existing DOCX; use --replace')
    require(not target.is_symlink(),'Refusing symlink output')
    out.mkdir(parents=True,exist_ok=True)
    rows=display_rows(results)
    with tempfile.TemporaryDirectory(prefix='.aggregate_render_',dir=out) as tmp:
        p=Path(tmp)/target.name;make_docx(p,rows)
        from docx import Document
        require([tuple(c.text for c in r.cells) for r in Document(p).tables[0].rows]==[r[:3] for r in rows],'DOCX round-trip check failed')
        require(sha(path.read_bytes())==digest,'Aggregate source changed during build')
        os.replace(p,target)
    print('[PASS]',target,'; aggregate CSV unchanged; original pinned evidence not independently verified in this mode')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-root',type=Path,default=Path(__file__).resolve().parents[2]); parser.add_argument('--evidence-zip',type=Path,help='Alternative to pinned local release directory')
    parser.add_argument('--output-dir',type=Path,help='Optional output directory; existing outputs require --replace')
    parser.add_argument('--replace',action='store_true',help='Replace only the four generated Table S9 files after successful verification')
    parser.add_argument('--aggregate-only',action='store_true',help='Render Word from existing aggregate CSV only')
    parser.add_argument('--aggregate-dir',type=Path,help='Optional alternative aggregate input folder')
    parser.add_argument('--check',action='store_true',help='Check aggregate input without writing files')
    args=parser.parse_args(); root=args.project_root.resolve(); out=args.output_dir.resolve() if args.output_dir else root/OUT
    if args.aggregate_only:
        require(args.evidence_zip is None,'--evidence-zip is incompatible with --aggregate-only')
        return aggregate_render(root,out,args)
    require(args.aggregate_dir is None and not args.check,'--aggregate-dir and --check require --aggregate-only')
    if out.exists() and not args.replace: raise SystemExit(f'Refusing to overwrite existing output directory: {out}; use --replace')
    require(not out.exists() or out.is_dir(),'Output path is not a directory')
    if args.evidence_zip:
        with zipfile.ZipFile(args.evidence_zip) as z: results, manifest=collect(z.read)
    else: results, manifest=collect(lambda path:(root/RELEASE/path).read_bytes())
    rows=display_rows(results); out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.Table_S09_',dir=out.parent) as tmp:
        p=Path(tmp)/'Table_S09'; p.mkdir()
        with (p/'Table_S09_Source_Data.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(results[0])); w.writeheader(); w.writerows(results)
        make_docx(p/'Table_S09.docx',rows); make_png(p/'Table_S09.png',rows)
        from docx import Document
        actual=[tuple(c.text for c in r.cells) for r in Document(p/'Table_S09.docx').tables[0].rows]
        require(actual==[r[:3] for r in rows],'DOCX round-trip check failed')
        qc={'table':'S9','table_style':'monochrome_three_line','source_release':manifest['run_id'],'status':'PASS','evidence_files_hash_verified':len(PINS),'component_rows':len(results),'display_rows':len(rows),'docx_cell_text_match':True,'regression_checks':374,'deployment_checks':8,'us_count_basis':'Successful aggregate synthetic check; individual outcomes not independently re-executed','no_grand_total_due_to_overlap':True,'no_model_execution_or_new_inference':True,'output_sha256':{x.name:sha(x.read_bytes()) for x in p.iterdir()}}
        (p/'Table_S09_QC_Report.json').write_text(json.dumps(qc,indent=2)+'\n',encoding='utf-8')
        if not out.exists():
            p.rename(out)
        else:
            require(args.replace,'Output appeared during generation; use --replace')
            require(out.is_dir(),'Output path is not a directory')
            names=('Table_S09_Source_Data.csv','Table_S09.docx','Table_S09.png','Table_S09_QC_Report.json')
            backup=Path(tmp)/'backup'; backup.mkdir()
            existed=set(); done=[]
            for name in names:
                dst=out/name
                require(not dst.is_symlink() and (not dst.exists() or dst.is_file()),f'Unexpected output target: {dst}')
                if dst.exists():
                    shutil.copy2(dst,backup/name); existed.add(name)
            try:
                for name in names:
                    os.replace(p/name,out/name); done.append(name)
            except Exception:
                for name in reversed(done):
                    if name in existed: os.replace(backup/name,out/name)
                    else: (out/name).unlink(missing_ok=True)
                raise
    print('PASS:',out); print('374 regression checks; 8 local deployment checks; 13 component rows.')

if __name__=='__main__':
    main()
