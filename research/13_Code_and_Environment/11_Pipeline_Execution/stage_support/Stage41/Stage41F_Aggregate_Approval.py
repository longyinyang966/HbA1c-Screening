#!/usr/bin/env python3
"""Explicit human approval recording; never rewrites historical audit or freezes Stage41."""
import argparse, getpass, sys
from pathlib import Path
sys.dont_write_bytecode=True
from stage41_checks import approve

def main():
    p=argparse.ArgumentParser();p.add_argument('--project-root',type=Path,required=True);p.add_argument('--approve-aggregate',action='store_true',required=True,help='Explicit authorization limited to 41F-1a and 41F-2a');p.add_argument('--operator',default=getpass.getuser(),help='Self-attested operator label');p.add_argument('--export-dir',type=Path,default=Path.home()/'Downloads');a=p.parse_args()
    if not a.operator.strip():raise SystemExit('STOP: operator label empty')
    try:approve(a.project_root.resolve(),a.operator,a.export_dir,Path(__file__).resolve())
    except Exception as exc:raise SystemExit('STOP: approval NOT recorded: '+str(exc))
if __name__=='__main__':main()
