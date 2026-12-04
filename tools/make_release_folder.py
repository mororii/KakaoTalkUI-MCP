"""Put this version on a shared folder for another PC: installer, zip, source and the guide.

    python tools/make_release_folder.py --share "U:\\folder" --name "KakaoTalkUI-MCP_1.1.1_20261204"
                                        [--guide file] [--summary file]

A new folder is made (an existing one is refused, nothing is overwritten). Into it go the installer and
the zip with their hash files, build-manifest.json, the source (the files git takes, without build output,
caches, logs and dev/private) both as a folder and as a zip, and source-manifest.json. Every copy is read back
from the share and its SHA-256 compared with the original.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import build_bundle  # noqa: E402

SKIP_FOLDERS = {'.venv', '__pycache__', '.pytest_cache', 'build', 'dist', 'private', '.claude', 'test_images', '.git'}
SKIP_TYPES = {'.pyc', '.pyo', '.log'}


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def git_takes():
    """The files git would take here (tracked, or new and not ignored); None outside a git checkout."""
    try:
        listed = subprocess.run(['git', '-C', str(ROOT), '-c', 'core.quotepath=off', 'ls-files', '-z', '--cached',
                                 '--others', '--exclude-standard'], capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return {name for name in listed.decode('utf-8').split('\0') if name}


def source_files():
    # What git leaves out stays on this PC: a note kept out of git must not reach the shared folder either.
    taken = git_takes()
    return sorted(path for path in ROOT.rglob('*') if path.is_file() and path.suffix not in SKIP_TYPES
                  and not SKIP_FOLDERS.intersection(path.relative_to(ROOT).parts[:-1])
                  and (taken is None or path.relative_to(ROOT).as_posix() in taken))


def main():
    parser = argparse.ArgumentParser(description='Copy this version to a shared folder.')
    parser.add_argument('--share', required=True, type=Path)
    parser.add_argument('--name', required=True)
    parser.add_argument('--guide', type=Path, help='a text file to put in as 먼저읽기.txt')
    parser.add_argument('--summary', type=Path, help='a JSON file to put in as 검증요약.json')
    options = parser.parse_args()

    version = build_bundle.version()
    dist = ROOT / 'dist'
    setup = dist / f'KakaoTalkUI-MCP-Setup-{version}.exe'
    archive = dist / f'KakaoTalkUI-MCP-{version}-win64.zip'
    manifest = json.loads((dist / 'build-manifest.json').read_text(encoding='utf-8'))
    if manifest['version'] != version or manifest['installer']['sha256'] != sha256(setup):
        raise SystemExit('dist/build-manifest.json does not describe this installer: run tools/build_installer.py')
    if (dist / 'KakaoTalkUI-MCP' / 'VERSION').read_text(encoding='ascii').strip() != version:
        raise SystemExit('dist/KakaoTalkUI-MCP is another version')
    if not options.share.is_dir():
        raise SystemExit(f'{options.share} is not there')
    target = options.share / options.name
    target.mkdir()  # an existing folder stops here

    copied = {}

    def put(source, name=None):
        destination = target / (name or source.name)
        shutil.copyfile(source, destination)
        if sha256(destination) != sha256(source):
            raise SystemExit(f'{destination.name} on the share differs from the original')
        copied[destination.name] = {'bytes': destination.stat().st_size, 'sha256': sha256(destination)}
        return destination

    def hash_file(path):
        (path.parent / (path.name + '.sha256.txt')).write_bytes(f'{sha256(path)}  {path.name}\n'.encode('ascii'))

    hash_file(put(setup))
    hash_file(put(archive))
    put(dist / 'build-manifest.json')

    files = source_files()
    listing = {path.relative_to(ROOT).as_posix(): {'bytes': path.stat().st_size, 'sha256': sha256(path)} for path in files}
    for path in files:
        destination = target / '소스' / path.relative_to(ROOT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)
    wrong = [name for name, fact in listing.items() if sha256(target / '소스' / name) != fact['sha256']]
    if wrong:
        raise SystemExit(f'source copies differ: {wrong[:5]}')
    source_zip = target / f'KakaoTalkUI-MCP-{version}-source.zip'
    with zipfile.ZipFile(source_zip, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for path in files:
            bundle.write(path, Path(f'KakaoTalkUI-MCP-{version}-source') / path.relative_to(ROOT))
    with zipfile.ZipFile(source_zip) as bundle:
        if bundle.testzip() is not None or len(bundle.namelist()) != len(files):
            raise SystemExit('the source zip on the share is damaged')
    hash_file(source_zip)
    copied[source_zip.name] = {'bytes': source_zip.stat().st_size, 'sha256': sha256(source_zip)}
    (target / 'source-manifest.json').write_text(
        json.dumps({'version': version, 'files': len(files), 'bytes': sum(fact['bytes'] for fact in listing.values()),
                    'left_out': sorted(SKIP_FOLDERS) + sorted(SKIP_TYPES), 'listing': listing},
                   ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    if options.guide:
        put(options.guide, '먼저읽기.txt')
    if options.summary:
        put(options.summary, '검증요약.json')

    print(f'folder {target}')
    for name, fact in copied.items():
        print(f"  {name}  {fact['bytes']:,} B  {fact['sha256']}")
    print(f'  소스: {len(files)} files, {sum(fact["bytes"] for fact in listing.values()) // 1024} KB, every copy read back and matched')


if __name__ == '__main__':
    main()
