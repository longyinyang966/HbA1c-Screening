"""Read-only deployment inventory. Does not import or execute project code."""
import ast
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

root = Path.home() / 'Desktop/科研/HbA1c_Information_Algorithm_Study'
repo = Path.home() / 'Research/HbA1c-GitHub'
support = Path('13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41')
qc = Path('14_Quality_Control_and_Audit/Stage41')
figure = Path('09_Final_Figures_and_Tables/05_Figure_Source_Data/Figure_07')
release = root / qc / 'Final_Delivery/Stage41H_Local_Release'
print('Stage42B3.2 - Release Asset and Runtime Contract Audit')
if not root.is_dir() or not repo.is_dir():
    raise SystemExit('BLOCKED: project or repository missing')

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()

def inventory(path, limit=180):
    print('\n===== INVENTORY:', path, '=====')
    if not path.is_dir():
        print('MISSING_DIRECTORY'); return
    total = 0; count = 0; links = 0
    for here, dirs, names in os.walk(path, followlinks=False):
        dirs.sort(); names.sort()
        for d in list(dirs):
            if (Path(here)/d).is_symlink():
                print('SYMLINK_DIRECTORY:', (Path(here)/d).relative_to(path)); links += 1; dirs.remove(d)
        for name in names:
            p = Path(here)/name
            if p.is_symlink():
                print('SYMLINK_FILE:', p.relative_to(path)); links += 1; continue
            if not p.is_file(): continue
            size = p.stat().st_size; total += size; count += 1
            if count <= limit:
                print(f'{size/1024**2:10.3f} MiB | {p.relative_to(path)}')
    print(f'FILES={count} TOTAL_MiB={total/1024**2:.3f} SYMLINKS={links}')
    if count > limit: print('DISPLAY_TRUNCATED:', count-limit)

inventory(release/'Approved_Web')
inventory(root/figure)
inventory(root/support/'Final_Web_Application')
for p in sorted((root/qc/'Final_Web_Acceptance').glob('Stage41_Final_Visual_*')):
    inventory(p, 60)

print('\n===== SOURCE / REPOSITORY HASH COMPARISON =====')
rels = [support/'Final_Web_Application'/n for n in ['README.txt','final_web.py','serve_visual.py','tests/final_live.py','tests/korean_regression.py','tests/us_regression.py']]
rels += [support/'Korean_Integration'/n for n in ['kr_engine.py','kr_web.py']]
rels += [figure/'Final_Web_Acceptance.json',figure/'requirements.txt']
for rel in rels:
    a=root/rel; b=repo/'research'/rel
    if not a.is_file() or not b.is_file() or a.is_symlink() or b.is_symlink():
        print('MISSING_OR_LINK:', rel, 'source=',a.is_file(),'repo=',b.is_file()); continue
    ha=digest(a); hb=digest(b)
    print('MATCH' if ha==hb else 'DIFF',rel,'SHA256_SOURCE=',ha,'SHA256_REPO=',hb if ha!=hb else 'same')

print('\n===== DOCUMENTED RUNTIME =====')
for p in [root/support/'Final_Web_Application/README.txt',repo/'docs/STAGE41_REPRODUCTION.md',root/figure/'requirements.txt',repo/'research/environment/2026-12-09/Stage41_Web_Runtime.txt',repo/'research/environment/2026-12-09/Stage41_Web_Packages.txt']:
    print('\n---',p.name,'---')
    if p.is_file() and not p.is_symlink():
        # These are named documentation files, not data or model contents.
        print(p.read_text(encoding='utf-8',errors='replace')[:14000])
    else: print('MISSING_OR_LINK')

print('\n===== RUNTIME SOURCE REFERENCES (STATIC ONLY) =====')
pattern=re.compile(r'argparse|add_argument|__main__|\bmain\(|\bserve\b|server|host|port|bind|Path\(|\.resolve\(|\.parent|\.joinpath\(|\.glob\(|\.rglob\(|\.load\(|load_model|TabularPredictor|joblib|pickle|manifest|\.json|\.csv|\.parquet|\.html|\.js|\.css|\.pkl|\.pt\b|\.cbm|\.onnx|Stage41|Stage42|\bROOT\b|\bBASE\b|environ|subprocess|do_POST|do_GET|log_message|open\(',re.I)
for rel in [support/'Final_Web_Application/serve_visual.py',support/'Final_Web_Application/final_web.py',support/'Korean_Integration/kr_engine.py',support/'Korean_Integration/kr_web.py',support/'Final_Web_Application/tests/final_live.py']:
    p=root/rel; print('\n---',rel,'---')
    if not p.is_file() or p.is_symlink(): print('MISSING_OR_LINK'); continue
    src=p.read_text(encoding='utf-8',errors='replace')
    try:
        tree=ast.parse(src)
        imports=[ast.get_source_segment(src,n) for n in ast.walk(tree) if isinstance(n,(ast.Import,ast.ImportFrom))]
        print('IMPORTS:', ' | '.join(s.replace('\n',' ') for s in imports if s))
    except SyntaxError as e: print('AST_PARSE_ERROR:',e)
    for i,line in enumerate(src.splitlines(),1):
        if pattern.search(line):
            if re.search(r'password|secret|api[_-]?key|token|authorization',line,re.I):
                print(f'{i:4}: [sensitive-pattern line omitted]'); continue
            print(f'{i:4}: {line[:500]}')

print('\n===== ACCEPTANCE RECORD STRUCTURE =====')
p=root/figure/'Final_Web_Acceptance.json'
if p.is_file() and not p.is_symlink():
    obj=json.loads(p.read_text(encoding='utf-8'))
    if isinstance(obj,dict):
        print('TOP_LEVEL_KEYS:', sorted(obj))
        # Print only status, path and digest metadata; no row-level records.
        for k,v in obj.items():
            if re.search(r'status|verdict|pass|fail|count|timestamp|date|path|directory|sha256|hash|source|release',k,re.I) and isinstance(v,(str,int,float,bool,type(None))):
                print(k, '=', str(v)[:1200])
            elif isinstance(v,dict): print('NESTED_KEYS:', k, sorted(v)[:50])
            elif isinstance(v,list): print('LIST_LENGTH:', k,len(v))
    else: print('JSON_ROOT_TYPE:',type(obj).__name__)
else: print('MISSING_OR_LINK')

print('\n===== GIT TRACKING =====')
p=subprocess.run(['git','--no-optional-locks','ls-files','-z'],cwd=repo,capture_output=True,check=True)
tracked=set(os.fsdecode(s) for s in p.stdout.split(b'\0') if s)
for rel in [figure,support/'Final_Web_Application',qc/'Final_Delivery/Stage41H_Local_Release/Approved_Web']:
    prefix='research/'+rel.as_posix()+'/'
    matched=sorted(s for s in tracked if s.startswith(prefix))
    print(prefix,'TRACKED_COUNT=',len(matched))
    for s in matched[:50]: print('TRACKED:',s)
    if len(matched)>50: print('DISPLAY_TRUNCATED:',len(matched)-50)
print('\nSTAGE42B3_2_INVENTORY_COMPLETED')
print('Release selection, model distribution authorization, cloud target and actual Linux execution: PENDING')
print('No packages installed. No project files modified. No model loaded or uploaded. No Git changes. No money spent.')
