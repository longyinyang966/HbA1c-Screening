#!/usr/bin/env python3
"""Local-only Linux replay of the approved private candidate. No model uploads."""
import importlib.metadata as md
import argparse, datetime as dt, hashlib, json, os, platform, re, shutil, subprocess, sys
from pathlib import Path

CANDIDATE = Path.home()/ 'Downloads/Stage42_Work/Stage42_Private_Deployment_20261212T154853_436342Z'
HTML_SHA = '7fdd738bf4bcc9f97da58f0ec1ac7eb050ec2a7b04788b31280bcd96e2af1886'
BASE_IMAGE = 'hba1c-stage42-private-linux:arm64-516117z'
KNOWN_IDS = {'sha256:8e1abe90f2c6260b226eee0adf5f26c15820d067e26a51ab1c836a51f3f7a884', 'sha256:5d65cb21a2c936eaf81d5e48663db4e8b885b1918e98a454910eeea43422b510', 'sha256:0ffb1d804f5f64a7e118edad3e16f5a5bcf67eff07a26ad974986e9821090b45'}
META = "import importlib.metadata as m,json,re; print(json.dumps({re.sub(r'[-_.]+','-',d.metadata['Name']).lower():d.version for d in m.distributions()},sort_keys=True))"


def need(ok, message):
    if not ok: raise RuntimeError(message)

def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def read(p): return json.loads(p.read_text(encoding='utf-8'))

def capture(args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs).strip()

def run_log(args, path):
    print('RUN:', ' '.join(map(str,args)), flush=True)
    with path.open('w',encoding='utf-8') as log:
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace', bufsize=1)
        for line in p.stdout:
            print(line,end='',flush=True); log.write(line); log.flush()
        rc=p.wait()
    need(rc==0, f'Command failed ({rc}); see {path}')

def verify_candidate(root):
    m=read(root/'Manifest.json'); r=read(root/'Runtime_Verification.json')
    need(m['public_release'] is False and m['status']=='PRIVATE_DEPLOYMENT_CANDIDATE', 'Expected private candidate')
    need(m['final_html_sha256']==HTML_SHA and m['model_count']==42, 'Unexpected candidate identity')
    need(r['status']=='PASS_PRIVATE_RUNTIME' and r['passed']==r['total']==44 and len(r['checks'])==44 and all(x['pass'] for x in r['checks']), 'Local 44-check replay not passed')
    files=m['files_sha256']; need(sum(n.startswith('Models/') for n in files)==42, 'Wrong model count')
    need({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}==set(files)|{'Manifest.json','Runtime_Verification.json'},'Unexpected candidate files; inspect before running')
    for n,h in files.items():
        p=root/n; need(p.resolve().is_relative_to(root) and p.is_file() and not p.is_symlink() and sha(p)==h,'Asset changed: '+n)
    need(not any(p.is_symlink() for p in root.rglob('*')),'Symlink found')
    pins=m['runtime_pins']; need(len(pins)>=15,'Missing runtime pins')
    for k,v in pins.items(): need(re.fullmatch(r'[A-Za-z0-9_.-]+',k) and re.fullmatch(r'[A-Za-z0-9_.+!-]+',v),'Unexpected dependency pin')
    expected=''.join(f'{k}=={v}\n' for k,v in sorted(pins.items()))
    need((root/'requirements-core.txt').read_text()==expected,'Requirements differ from manifest')
    return m,r

DOCKERFILE='''FROM BASE_IMAGE_PLACEHOLDER
COPY requirements-extra.txt constraints.txt /tmp/stage42-extra/
RUN python -m pip install --timeout 180 --retries 5 --only-binary=:all: -c /tmp/stage42-extra/constraints.txt -r /tmp/stage42-extra/requirements-extra.txt --report /tmp/skorch-install-report.json && python -m pip check && python -c "import skorch; import pytabkit.models.nn_models.rtdl_resnet"
'''
# The source candidate is read-only. Replay runs on a disposable local copy.
REPLAY='''set -eu
python -VV
uname -m
ldd --version | head -n 1
python -m pip check
python -m pip freeze --all > /reports/Linux_Pip_Freeze.txt
cp /tmp/install-report.json /reports/Linux_Install_Report.json
cp /tmp/skorch-install-report.json /reports/Linux_Skorch_Install_Report.json
mkdir /work
cp -a /candidate/. /work/
cd /work
rm Runtime_Verification.json
python run_private.py --verify
cp Runtime_Verification.json /reports/Linux_Runtime_Verification.json
'''

def main():
    a=argparse.ArgumentParser(); a.add_argument('--candidate',type=Path,default=CANDIDATE); a.add_argument('--platform',choices=['linux/arm64'],default='linux/arm64'); a.add_argument('--base-image',choices=[BASE_IMAGE],default=BASE_IMAGE,help='Exact historical patch by default; alternate 3.12 image only by explicit choice'); args=a.parse_args()
    print('Stage42B3.4 - skorch dependency recovery',flush=True)
    root=args.candidate.resolve(); need(root.is_dir(),'Candidate not found: '+str(root)); m, local=verify_candidate(root)
    print('PASS_PRIVATE_CANDIDATE_INTEGRITY',len(m['files_sha256']),'manifest-pinned files',flush=True)
    need(platform.system()=='Darwin','This launcher is intended for the author Mac')
    docker=shutil.which('docker'); need(docker,'DOCKER_NOT_INSTALLED: install/start Docker Desktop for Apple silicon first')
    need(not os.environ.get('DOCKER_HOST') and not os.environ.get('DOCKER_CONTEXT') and not os.environ.get('BUILDX_BUILDER'),'Remove Docker endpoint/builder environment overrides before private replay')
    ctx=capture([docker,'context','show']); endpoint=json.loads(capture([docker,'context','inspect',ctx]))[0]['Endpoints']['docker']['Host']; need(endpoint.startswith('unix://'),'Remote Docker endpoint refused')
    need(ctx in {'desktop-linux','default'},'Use local Docker Desktop context')
    info=json.loads(capture([docker,'--context',ctx,'info','--format','{{json .}}'])); need(info.get('OSType')=='linux','Docker Linux engine required'); need('docker desktop' in (str(info.get('OperatingSystem',''))+' '+str(info.get('Name',''))).lower(),'Local Docker Desktop engine required')
    print('DOCKER_CONTEXT:',ctx,'ENGINE_ARCH:',info.get('Architecture'),'RAM_GiB:',round(info.get('MemTotal',0)/2**30,2),flush=True)
    out=root.parent/('Stage42B3_4_Skorch_Recovery_'+args.platform.split('/')[1]+'_'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')); out.mkdir(mode=0o700); build=out/'Dependency_Build_Context'; build.mkdir(mode=0o700); reports=out/'Reports'; reports.mkdir(mode=0o700)
    snap={}
    for line in (root/'Local_Environment_Snapshot_PRIVATE.txt').read_text().splitlines():
        match=re.fullmatch(r'([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+!-]+)',line.strip())
        if match:
            k,v=match.groups(); snap[re.sub(r'[-_.]+','-',k).lower()]=v
    need('skorch' in snap,'No skorch pin in historical snapshot; stop')
    version=snap['skorch']; need(md.version('skorch')==version,'Original interpreter skorch differs from snapshot')
    print('FROZEN_SKORCH_PIN',version,flush=True)
    (build/'Dockerfile').write_text(DOCKERFILE.replace('BASE_IMAGE_PLACEHOLDER',BASE_IMAGE))
    (build/'requirements-extra.txt').write_text(f'skorch=={version}\n')
    (build/'.dockerignore').write_text('*\n!Dockerfile\n!requirements-extra.txt\n!constraints.txt\n')
    print('BUILD_CONTEXT: dependency configuration only; no model files',flush=True)
    tag='hba1c-stage42-private-linux:'+args.platform.split('/')[1]+'-'+out.name.rsplit('_',1)[-1].lower()
    d=[docker,'--context',ctx]; summary={'status':'FAIL_OR_BLOCKED','target_platform':args.platform,'base_image':args.base_image,'candidate_manifest_sha256':sha(root/'Manifest.json'),'public_release':False,'image_tag':tag,'local_test_count':44}
    try:
        base=json.loads(capture(d+['image','inspect',args.base_image]))[0]
        need(base['Os']+'/'+base['Architecture']==args.platform,'Parent architecture mismatch')
        need(base['Id'] in KNOWN_IDS,'Parent image ID differs from recorded build: '+base['Id'])
        before=json.loads(capture(d+['run','--rm','--platform',args.platform,'--network','none',BASE_IMAGE,'python','-c',META]))
        need('skorch' not in before,'Unexpected existing skorch in parent')
        for k,v in m['runtime_pins'].items():
            need(before.get(re.sub(r'[-_.]+','-',k).lower())==v,'Parent pin mismatch: '+k)
        constraints={**snap,**before}
        need(all(re.fullmatch(r'[A-Za-z0-9_.-]+',k) and re.fullmatch(r'[A-Za-z0-9_.+!-]+',v) for k,v in constraints.items()),'Unsupported constraints')
        (build/'constraints.txt').write_text(''.join(f'{k}=={v}\n' for k,v in sorted(constraints.items())))
        (reports/'Parent_Package_Versions.json').write_text(json.dumps(before,indent=2)+'\n')
        summary.update(parent_id=base['Id'],skorch_version=version,force_pull=False)
        print('PASS_EXISTING_LINUX_IMAGE',base['Id'],flush=True)
        run_log(d+['build','--platform',args.platform,'--pull=false','--progress=plain','--tag',tag,str(build)],out/'Docker_Build.log')
        image=json.loads(capture(d+['image','inspect',tag]))[0]; need(image['Os']+'/'+image['Architecture']==args.platform,'Built image platform mismatch'); summary['image_id']=image['Id']; summary['image_repo_digests']=image.get('RepoDigests',[])
        after=json.loads(capture(d+['run','--rm','--platform',args.platform,'--network','none',tag,'python','-c',META]))
        (reports/'Child_Package_Versions.json').write_text(json.dumps(after,indent=2)+'\n')
        changed={k:[v,after.get(k)] for k,v in before.items() if after.get(k)!=v}
        added={k:v for k,v in after.items() if k not in before}
        summary.update(changed_existing_packages=changed,added_packages=added)
        need(not changed,'Existing Linux versions changed: '+str(changed))
        need(after.get('skorch')==version,'skorch pin mismatch')
        print('PASS_EXISTING_LINUX_VERSIONS_UNCHANGED',len(before),flush=True)
        print('ADDED_PACKAGES',json.dumps(added,sort_keys=True),flush=True)
        run_log(d+['run','--rm','--platform',args.platform,'--network','none','--mount',f'type=bind,source={root},target=/candidate,readonly','--mount',f'type=bind,source={reports},target=/reports',tag,'sh','-c',REPLAY],out/'Linux_Replay.log')
        r=read(reports/'Linux_Runtime_Verification.json'); need(r['platform']=='linux' and r['python'].startswith('3.12.'),'Unexpected runtime'); need(r['status']=='PASS_PRIVATE_RUNTIME' and r['passed']==r['total']==44 and len(r['checks'])==44 and all(x['pass'] for x in r['checks']),'Linux replay incomplete')
        need([x['name'] for x in r['checks']]==[x['name'] for x in local['checks']],'Linux/local test identity mismatch')
        verify_candidate(root); summary.update(status='PASS_STAGE42B3_4_LINUX_RUNTIME',linux_passed=44,linux_total=44,python=r['python'],report_sha256=sha(reports/'Linux_Runtime_Verification.json'))
        print(summary['status'],flush=True)
    except Exception as e:
        summary['error']=str(e); raise
    finally:
        (out/'Linux_Verification_Summary.json').write_text(json.dumps(summary,indent=2)+'\n'); print('EVIDENCE_DIR:',out,flush=True); print('No model files included in image build. No model uploads or Git changes. Original project and model environment untouched by launcher.',flush=True)

if __name__=='__main__':
    try: main()
    except Exception as e: print('STAGE42B3_4_BLOCKED:',e,file=sys.stderr); sys.exit(1)
