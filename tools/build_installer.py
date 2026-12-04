"""Build the setup program from the folder tools/build_bundle.py made.

    python tools/build_installer.py                 -> dist/KakaoTalkUI-MCP-Setup-<version>.exe
    python tools/build_installer.py --trial NAME    -> build/trial/NAME/ : same installer under its own
                                                       identity, for testing next to a real install

The compiler is the pinned Inno Setup 6.4.3 that tools/fetch_inno.py unpacks into build/cache (free for
any use). A compiler that prints a non-commercial notice is refused.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import build_bundle  # noqa: E402
import fetch_inno  # noqa: E402


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description='Build the setup program.')
    parser.add_argument('--iscc', type=Path, help='another Inno Setup compiler (ISCC.exe)')
    parser.add_argument('--trial', metavar='NAME', help='build a separately identified installer for testing')
    options = parser.parse_args()

    version = build_bundle.version()
    payload = ROOT / 'dist' / 'KakaoTalkUI-MCP'
    if (payload / 'VERSION').read_text(encoding='ascii').strip() != version:
        raise SystemExit('dist/KakaoTalkUI-MCP is not this version: run tools/build_bundle.py first')
    compiler = options.iscc
    if compiler is None:
        compiler = fetch_inno.CACHE / f'innosetup-{fetch_inno.VERSION}' / 'tools' / 'ISCC.exe'
        if not compiler.is_file():
            fetch_inno.main()
    output = ROOT / 'dist'
    defines = [f'/DAppVersion={version}', f'/DSourceDir={payload}']
    if options.trial:
        output = ROOT / 'build' / 'trial' / options.trial
        if output.exists():
            raise SystemExit(f'{output} already exists: choose a new trial name')
        defines += ['/DAppId={{' + str(uuid.uuid4()).upper() + '}', f'/DAppName=KakaoTalkUI MCP 시험 {options.trial}',
                    f'/DDirName=KakaoTalkUI-MCP-trial-{options.trial}',
                    f'/DSetupName=KakaoTalkUI-MCP-Trial-{options.trial}']
    output.mkdir(parents=True, exist_ok=True)
    before = set(output.glob('*.exe'))
    result = subprocess.run([str(compiler), *defines, f'/DOutputDir={output}',
                             str(ROOT / 'installer' / 'KakaoTalkUI-MCP.iss')],
                            capture_output=True, text=True, encoding='utf-8', errors='replace')
    log = result.stdout + result.stderr
    (output / 'installer-build.log').write_text(log, encoding='utf-8')
    if result.returncode:
        raise SystemExit('Inno Setup failed:\n' + log[-2000:])
    if 'non-commercial' in log.lower():
        raise SystemExit('this compiler marks its output as non-commercial use only: use the pinned 6.4.3')
    name = f'KakaoTalkUI-MCP-Trial-{options.trial}.exe' if options.trial else f'KakaoTalkUI-MCP-Setup-{version}.exe'
    setup = output / name
    made = [path for path in output.glob('*.exe') if path not in before or path == setup]
    if made != [setup] or not setup.is_file():
        raise SystemExit(f'expected exactly {name}, found {[path.name for path in made]}')

    files = sorted(path for path in payload.rglob('*') if path.is_file() and '__pycache__' not in path.parts)
    if any('__pycache__' in line for line in log.splitlines() if 'Compressing:' in line):
        raise SystemExit('compiled Python files went into the installer')
    digest = sha256(setup)
    (setup.parent / (setup.name + '.sha256.txt')).write_text(f'{digest}  {setup.name}\n', encoding='ascii', newline='\n')
    manifest = {
        'product': 'KakaoTalkUI MCP', 'version': version, 'trial': options.trial,
        'installer': {'file': setup.name, 'bytes': setup.stat().st_size, 'sha256': digest},
        'payload': {'files': len(files), 'bytes': sum(path.stat().st_size for path in files),
                    'program': {path.name: sha256(path) for path in sorted((payload / 'app' / 'kakao_mcp').iterdir())
                                if path.is_file()},
                    'python': build_bundle.PYTHON_VERSION, 'libraries': build_bundle.REQUIREMENTS,
                    'installed': sorted(path.name.removesuffix('.dist-info') for path in
                                        (payload / 'python' / 'Lib' / 'site-packages').glob('*.dist-info'))},
        'compiler': {'banner': next((line.strip() for line in log.splitlines() if line.strip()), ''),
                     'sha256': sha256(compiler),
                     'source': f'{fetch_inno.PACKAGE} {fetch_inno.VERSION} (nuget.org)' if options.iscc is None else str(compiler)},
    }
    (output / 'build-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n',
                                                encoding='utf-8', newline='\n')
    print(f'setup  {setup} ({setup.stat().st_size / 1e6:.0f} MB)')
    print(f'sha256 {digest}')
    print('banner', manifest['compiler']['banner'])


if __name__ == '__main__':
    main()
