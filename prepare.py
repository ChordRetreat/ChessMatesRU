#!/usr/bin/env python3
"""Materialize the Xcode resource folders from the verified v1.1.1 release IPA."""
import hashlib
from pathlib import Path, PurePosixPath
import shutil
import sys
import zipfile

HOME = Path(__file__).resolve().parent
DIGEST = '3a0bac5d66a141905794bea15c086e3aca33695e224b4141b37ab60219c04327'
APP = 'Payload/ChessMatesRU.app/'

def main():
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python3 prepare.py /path/to/ChessMatesRU-test.ipa')
    ipa = Path(sys.argv[1]).expanduser()
    h = hashlib.sha256()
    with ipa.open('rb') as f:
        for part in iter(lambda: f.read(1024 * 1024), b''):
            h.update(part)
    if h.hexdigest() != DIGEST:
        raise SystemExit('SHA-256 mismatch. Use the original release v1.1.1 IPA before re-signing.')
    written = 0
    kept = 0
    with zipfile.ZipFile(ipa) as z:
        for item in z.infolist():
            if not item.filename.startswith(APP) or item.is_dir():
                continue
            p = PurePosixPath(item.filename[len(APP):])
            if len(p.parts) == 1 and p.suffix.lower() == '.png':
                p = PurePosixPath('Artwork') / p
            elif not p.parts or p.parts[0] != 'GameData':
                continue
            out = HOME.joinpath(*p.parts)
            if HOME not in out.resolve().parents:
                raise ValueError('Unsafe output path')
            if out.exists():
                kept += 1
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(item) as src, out.open('xb') as dst:
                shutil.copyfileobj(src, dst)
            written += 1
    print(f'OK. {written} files unpacked, {kept} existing files kept.')

if __name__ == '__main__':
    main()
