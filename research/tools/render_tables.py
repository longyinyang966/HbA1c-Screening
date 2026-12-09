#!/usr/bin/env python3
"""Format the archived table aggregates with original document-rendering functions.
This does not recalculate study estimates or run the original input audits.
Review generated Word layout in your installed Word version before submission.
"""
from pathlib import Path
import argparse, importlib.util, json, sys, subprocess, tempfile, shutil, csv
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'09_Final_Figures_and_Tables'
IDS=['01','02']+[f'S{i:02}' for i in range(1,10)]
sys.dont_write_bytecode=True

def render(fid,out):
    name='Table_'+fid
    source=BASE/('04_Supplementary_Tables' if fid.startswith('S') else '03_Main_Tables')/name
    files=sorted(source.glob('*.csv'))
    if not files:raise ValueError('No archived table data')
    path,=list(p for p in (ROOT/'16_Figure_and_Table_Code').rglob(name+'_*.py') if p.name!='Table_S03_Rebuild.py')
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    # Author's revised table scripts expose an archived-aggregate-only path.
    # Use that exact path in a disposable directory; never overwrite archived inputs.
    if fid=='S01':
        # The latest author S1 source validates private frozen inputs and raw
        # weight files. For public aggregates, call its unchanged formatter.
        blocks={}
        for f in files:
            with f.open(encoding='utf-8-sig',newline='') as stream:
                blocks[f.stem.removeprefix(name+'_')]=list(csv.DictReader(stream))
        expected={'Cohort_Flow':88,'Historical_Scoreability':7,'Survey_Design':8,'Final_Populations':6}
        if {k:len(v) for k,v in blocks.items()}!=expected:
            raise ValueError('Unexpected S1 aggregate rows')
        output=out/(name+'.docx')
        m.doc(blocks,output)
        return output
    if fid in ('S02','S04','S09'):
        with tempfile.TemporaryDirectory(prefix='hba1c_table_') as tmp:
            tmp=Path(tmp)
            if fid=='S09':
                args=['--project-root',str(ROOT),'--output-dir',str(tmp)]
                generated=tmp/(name+'.docx')
            else:
                args=['--root',str(tmp)]
                generated=tmp/m.OUT/m.NAME/(name+'.docx')
            subprocess.run([sys.executable,str(path),*args,'--aggregate-only','--aggregate-dir',str(source)],check=True)
            output=out/(name+'.docx')
            shutil.copyfile(generated,output)
            return output
    # Reporting correction: validate exact upstream hashes and author approval first.
    if fid in ('02','S05','S07'):
        frames, _ = m.read(ROOT)
        rows = m.validate(frames) if fid=='02' else m.prepare(frames)
        output=out/(name+'.docx')
        m.doc(rows,output)
        return output
    blocks={}
    for f in files:
        d=pd.read_csv(f,float_precision='round_trip',keep_default_na=False,na_values=[''])
        rows=d.astype(object).where(pd.notna(d),None).to_dict('records')
        # Integer counts stored in columns containing missing values must still print as integers.
        if fid=='01':
            for r in rows:
                if r['unweighted_n'] is not None:r['unweighted_n']=int(r['unweighted_n'])
        blocks[f.stem.removeprefix(name+'_')]=rows
    output=out/(name+'.docx')
    if fid in ('01','02'):m.doc(blocks['Source_Data'],output)
    else:m.doc(blocks,output)
    return output

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--table',nargs='+',choices=IDS,default=IDS);p.add_argument('--output-dir',required=True,type=Path);a=p.parse_args();out=a.output_dir.expanduser().resolve()
    if out.exists() or out.is_relative_to(ROOT):p.error('Output must be a new directory outside the repository.')
    out.mkdir(parents=True);results=[]
    for fid in dict.fromkeys(a.table):
        try: f=render(fid,out); results.append(dict(table=fid,status='PASS_FORMAT',file=f.name));print('PASS',fid)
        except Exception as e:results.append(dict(table=fid,status='FAIL_FORMAT',error=str(e).replace(str(ROOT),'<repository>')));print('FAIL',fid,e)
    (out/'table_format_report.json').write_text(json.dumps(results,indent=2)+'\n');return 0 if all(r['status']=='PASS_FORMAT' for r in results) else 1
if __name__=='__main__':raise SystemExit(main())
