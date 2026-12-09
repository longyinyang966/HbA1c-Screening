#!/usr/bin/env python3
"""Stage41C supplemental verification, not the historical execution script."""
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'stage_support/Stage41'))
from stage41_checks import stage_main
if __name__=='__main__':sys.exit(stage_main('C',Path(__file__).resolve()))
