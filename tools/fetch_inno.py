"""Fetch a pinned Inno Setup compiler for building the installer, without installing anything on this PC.

    python tools/fetch_inno.py

Inno Setup 6.4.3 is the last release whose licence allows any use, including at work, free of charge
(6.5.0 introduced paid commercial licences). The package comes from NuGet (Tools.InnoSetup), is checked
against the SHA-512 that NuGet's own catalogue records for it, and is unpacked into build/cache.
Prints the path of ISCC.exe.
"""
import base64
import gzip
import hashlib
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE, VERSION = 'tools.innosetup', '6.4.3'
CACHE = ROOT / 'build' / 'cache'


def get(url):
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    return gzip.decompress(data) if data[:2] == b'\x1f\x8b' else data


def recorded_hash():
    """The package hash NuGet's catalogue holds, fetched separately from the package itself."""
    leaf = json.loads(get(f'https://api.nuget.org/v3/registration5-gz-semver2/{PACKAGE}/{VERSION}.json'))
    entry = json.loads(get(leaf['catalogEntry']))
    if entry['packageHashAlgorithm'] != 'SHA512' or entry['version'] != VERSION:
        raise SystemExit(f'unexpected catalogue entry: {entry["packageHashAlgorithm"]} {entry["version"]}')
    return entry['packageHash']


def main():
    package = CACHE / f'{PACKAGE}.{VERSION}.nupkg'
    if not package.is_file():
        CACHE.mkdir(parents=True, exist_ok=True)
        print('download', package.name, file=sys.stderr)
        package.write_bytes(get(f'https://api.nuget.org/v3-flatcontainer/{PACKAGE}/{VERSION}/{package.name}'))
    actual = base64.b64encode(hashlib.sha512(package.read_bytes()).digest()).decode()
    expected = recorded_hash()
    if actual != expected:
        package.rename(package.with_suffix('.rejected'))
        raise SystemExit('the downloaded package does not match the hash NuGet records for it')
    folder = CACHE / f'innosetup-{VERSION}'
    compiler = folder / 'tools' / 'ISCC.exe'
    if not compiler.is_file():
        with zipfile.ZipFile(package) as archive:
            archive.extractall(folder)
    licence = next(iter(sorted(folder.rglob('license.txt'))), None)
    text = licence.read_text(encoding='utf-8', errors='replace') if licence else ''
    if 'for any purpose, including commercial' not in ' '.join(text.split()):
        raise SystemExit('the unpacked compiler does not carry the free-for-any-use licence')
    (CACHE / f'innosetup-{VERSION}.json').write_text(json.dumps({
        'package': f'{PACKAGE} {VERSION} (nuget.org)', 'package_sha512_base64': actual,
        'matches_nuget_catalogue': True, 'compiler': str(compiler),
        'compiler_sha256': hashlib.sha256(compiler.read_bytes()).hexdigest(), 'licence_file': str(licence),
    }, indent=2), encoding='utf-8')
    print(compiler)


if __name__ == '__main__':
    main()
