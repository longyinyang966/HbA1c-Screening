#!/usr/bin/env python3
"""Verify frozen Figure 7; optional reproduction only to a new external directory."""
from pathlib import Path
import argparse, hashlib, json, subprocess, sys
PROJECT=Path(__file__).resolve().parents[2]
SRC=PROJECT/'09_Final_Figures_and_Tables'/'05_Figure_Source_Data'/'Figure_07'
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--reproduce-dir',type=Path,help='New directory outside the research project')
a=p.parse_args()
f=json.loads((SRC/'Figure_07_Freeze.json').read_text(encoding='utf-8'))
assert f['status']=='FIGURE_07_FROZEN' and f['figure7_frozen'] is True and f['stage41_freeze'] is False
bad=[]
for rel,digest in f['files_sha256'].items():
    path=(PROJECT/rel).resolve()
    if not path.is_relative_to(PROJECT) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest: bad.append(rel)
if bad: raise SystemExit('FAIL: frozen asset mismatch:\n'+'\n'.join(bad))
print(f"PASS — {len(f['files_sha256'])} frozen Figure 7 assets verified; Stage 41 unchanged.")
if a.reproduce_dir:
    out=a.reproduce_dir.expanduser().resolve()
    if out.is_relative_to(PROJECT) or out.exists(): raise SystemExit('Choose a new directory outside the research project.')
    subprocess.run([sys.executable,str(SRC/'build_figure7.py'),'--source-dir',str(SRC),'--output-dir',str(out)],check=True)
    print('Reproduction written separately: '+str(out))
