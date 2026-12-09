#!/usr/bin/env python3
"""Render publication figures from supplied aggregates; no training or new inference.
Original source validation is used where available. Else use exact exported plotting tables,
not substitute files for missing historical pins. Never overwrite publication outputs.
"""
from pathlib import Path
import argparse, importlib.util, json, sys, subprocess, os
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'09_Final_Figures_and_Tables/05_Figure_Source_Data'
FIGURES=['02','03','04','05','06','07','S01','S02','S03','S04','S05','S06']
os.environ.setdefault('MPLBACKEND','Agg')
sys.dont_write_bytecode=True

def load_module(fid):
    path,=list((ROOT/'16_Figure_and_Table_Code').rglob(f'Figure_{fid}_*.py'))
    spec=importlib.util.spec_from_file_location('figure_'+fid,path)
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

def render(fid, folder, preview=False):
    import pandas as pd
    source=SOURCE/f'Figure_{fid}'
    def read(suffix):return pd.read_csv(source/f'Figure_{fid}_{suffix}.csv',float_precision='round_trip')
    if fid=='07':
        subprocess.run([sys.executable,str(source/'build_figure7.py'),'--source-dir',str(source),'--output-dir',str(folder)],check=True)
        return 'screenshot_layout'
    m=load_module(fid)
    if fid=='02':m.draw(m.load(ROOT)[0],folder);return 'original_pinned_inputs'
    if fid=='03':m.draw(m.load(ROOT)[0],folder,preview);return 'original_pinned_inputs'
    if fid=='04':m.draw(*m.load(ROOT)[:3],folder,preview);return 'original_pinned_inputs'
    if fid=='05':m.draw(*(read(s) for s in ['Brier_Decomposition','Recalibration','Native_References','Ranking','Update_Parameters']),folder,preview)
    elif fid=='06':
        m.draw(*m.load(ROOT)[:3],folder,preview)
        return 'historical_reporting_overlay_pinned_inputs'
    elif fid=='S01':m.draw(m.validate(read('Source_Data'))[0],folder,preview)
    elif fid=='S02':
        d=read('Candidate_Stability'); assert len(d)==180
        assert d.groupby(['country','information_set'])['count'].sum().eq(1000).all()
        v=m.aggregate(d); stored=read('Displayed_Frequencies');pd.testing.assert_frame_equal(v.reset_index(drop=True),stored.reset_index(drop=True),check_dtype=False,rtol=1e-12,atol=1e-12)
        m.draw(v,folder,preview)
    elif fid=='S03':m.draw(m.validate(read('All_Risk_Deciles'))[1],folder,preview)
    elif fid=='S04':m.draw(read('Discrimination_and_Calibration'),folder,preview)
    elif fid=='S05':m.draw(m.validate(read('All_DCA'))[2],folder,preview)
    elif fid=='S06':m.draw(m.validate(dict(zip(['shap','permutation','subgroup','matched'],[read(s) for s in ['SHAP_Contributions','Permutation_Importance','Subgroup_Metrics','Matched_Performance']]))),folder,preview)
    else:raise ValueError(fid)
    return 'exported_aggregate_layout'

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--figure',nargs='+',choices=FIGURES,default=FIGURES);p.add_argument('--output-dir',type=Path,required=True);p.add_argument('--preview',action='store_true');a=p.parse_args()
    out=a.output_dir.expanduser().resolve()
    if out.exists() or out.is_relative_to(ROOT):p.error('Output must be a new directory outside this repository.')
    out.mkdir(parents=True);results=[]
    for fid in dict.fromkeys(a.figure):
        folder=out/f'Figure_{fid}';folder.mkdir()
        try:
            scope=render(fid,folder,a.preview);outputs=[x.name for x in sorted(folder.iterdir()) if x.is_file()];assert outputs
            results.append(dict(figure=fid,status='PASS_RENDER',scope=scope,outputs=outputs));print('PASS',fid,scope,flush=True)
        except Exception as exc:
            results.append(dict(figure=fid,status='FAIL_RENDER',error=f'{type(exc).__name__}: {exc}'.replace(str(ROOT),'<repository>')));print('FAIL',fid,exc,flush=True)
    (out/'render_report.json').write_text(json.dumps(results,indent=2)+'\n');return 0 if all(x['status']=='PASS_RENDER' for x in results) else 1
if __name__=='__main__':raise SystemExit(main())
