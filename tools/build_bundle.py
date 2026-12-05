"""Build the copy-and-run folder for another PC: its own Python, the two libraries and this program.

    python tools/build_bundle.py

Result: dist/KakaoTalkUI-MCP/ and dist/KakaoTalkUI-MCP-<version>-win64.zip
The target PC needs no Python and no internet. Downloads are kept in build/cache for the next build.
"""
import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON_VERSION = '3.12.10'
PYTHON_TAG = '312'
EMBED_URL = f'https://www.python.org/ftp/python/{PYTHON_VERSION}/python-{PYTHON_VERSION}-embed-amd64.zip'
REQUIREMENTS = ['mcp==1.30.0', 'pywin32==312']
# Parts of the libraries the server never loads.
PRUNE_DIRS = ['pythonwin', 'pip', 'setuptools', 'wheel', '_distutils_hack', 'pkg_resources', 'bin']
PRUNE_GLOBS = ['*.chm', '**/__pycache__', '**/tests', '**/test']


def version():
    text = (ROOT / 'src/kakao_mcp/__init__.py').read_text(encoding='utf-8')
    return text.split('__version__ = "')[1].split('"')[0]


def fetch(url, target):
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        print('download', url)
        with urllib.request.urlopen(url, timeout=120) as response, target.open('wb') as stream:
            shutil.copyfileobj(response, stream)
    return target


def main():
    out = ROOT / 'dist' / 'KakaoTalkUI-MCP'
    if out.exists():
        shutil.rmtree(out)
    python = out / 'python'
    with zipfile.ZipFile(fetch(EMBED_URL, ROOT / 'build/cache' / EMBED_URL.rsplit('/', 1)[1])) as archive:
        archive.extractall(python)
    site = python / 'Lib' / 'site-packages'
    site.mkdir(parents=True)
    # The embedded Python reads only this file for its search path. "import site" makes it honour
    # the .pth file pywin32 needs; ..\app is this program.
    (python / f'python{PYTHON_TAG}._pth').write_text(
        f'python{PYTHON_TAG}.zip\n.\nLib\\site-packages\n..\\app\nimport site\n', encoding='ascii')
    subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-warn-script-location',
                    '--target', str(site), '--only-binary=:all:', '--platform', 'win_amd64',
                    '--python-version', PYTHON_VERSION, '--implementation', 'cp', '--abi', f'cp{PYTHON_TAG}',
                    *REQUIREMENTS], check=True)
    for name in PRUNE_DIRS:
        shutil.rmtree(site / name, ignore_errors=True)
    for pattern in PRUNE_GLOBS:
        for path in sorted(site.glob(pattern), reverse=True):
            shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink()

    package = out / 'app' / 'kakao_mcp'
    package.mkdir(parents=True)
    for source in sorted((ROOT / 'src/kakao_mcp').iterdir()):
        if source.suffix in {'.py', '.ps1', '.ico', '.png'}:
            shutil.copy2(source, package / source.name)
    # The program's windows run in a copy of pythonw.exe that Windows shows under this program's name and mark
    # (tools/brand_exe.py says why and what is changed).
    sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]
    import brand_exe
    from kakao_mcp import dialogs, looks
    brand_exe.brand(python / 'pythonw.exe', python / dialogs.PROGRAM, looks.ico(), description=dialogs.name(True),
                    english=dialogs.name(False), product='KakaoTalkUI MCP', version=version())
    shutil.copy2(ROOT / 'README.md', out / 'README.md')
    # The same guide under a name that opens in Notepad from the Start menu.
    (out / '사용안내.txt').write_bytes(b'\xef\xbb\xbf' + (ROOT / 'README.md').read_bytes().removeprefix(b'\xef\xbb\xbf'))
    shutil.copy2(ROOT / 'LICENSE', out / 'LICENSE')
    (out / 'VERSION').write_text(version() + '\n', encoding='ascii')

    # The bundle must start on its own: no PATH, no PYTHONPATH from this PC.
    # -B: leave no compiled files behind, they would carry this PC's folder names into the zip.
    for program in ('python.exe', dialogs.PROGRAM):
        check = subprocess.run([str(python / program), '-B', '-m', 'kakao_mcp', '--version'],
                               capture_output=True, text=True, env={'SystemRoot': 'C:\\Windows'}, cwd=str(out))
        if check.returncode or check.stdout.strip() != version():
            raise SystemExit(f'bundle self-check failed ({program}): {check.stdout!r} {check.stderr[-800:]!r}')

    files = sorted(path for path in out.rglob('*') if path.is_file())
    size = sum(path.stat().st_size for path in files)
    print(f'folder {out} ({len(files)} files, {size / 1e6:.0f} MB)')
    archive_path = ROOT / 'dist' / f'KakaoTalkUI-MCP-{version()}-win64.zip'
    archive_path.unlink(missing_ok=True)
    with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            archive.write(path, Path('KakaoTalkUI-MCP') / path.relative_to(out))
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    (archive_path.with_suffix('.zip.sha256')).write_text(f'{digest}  {archive_path.name}\n', encoding='ascii')
    print(f'zip    {archive_path} ({archive_path.stat().st_size / 1e6:.0f} MB)')
    print(f'sha256 {digest}')


if __name__ == '__main__':
    main()
