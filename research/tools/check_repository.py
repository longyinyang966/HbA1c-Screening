#!/usr/bin/env python3
"""Verify packaged bytes and Python syntax. No training, private input, or network required."""
from pathlib import Path
import ast, hashlib, json, sys
ROOT=Path(__file__).resolve().parents[1]
def main():
    manifest=json.loads((ROOT/'REPOSITORY_MANIFEST.json').read_text(encoding='utf-8'))
    bad=[]; syntax=0
    for rel,want in manifest['files_sha256'].items():
        f=ROOT/rel
        if not f.is_file() or f.is_symlink() or not f.resolve().is_relative_to(ROOT) or hashlib.sha256(f.read_bytes()).hexdigest()!=want:
            bad.append(rel);continue
        if f.suffix.lower()=='.py':
            try:ast.parse(f.read_bytes(),filename=rel);syntax+=1
            except SyntaxError as e:bad.append(f'{rel}: {e}')
    if bad:print('\n'.join(bad));return 1
    print(f'PASS — {len(manifest["files_sha256"])} packaged files match SHA-256; {syntax} Python files parse.')
    print('Scope: packaged-file integrity and Python syntax only. Not a full model or clinical validation.')
    return 0
if __name__=='__main__':raise SystemExit(main())
