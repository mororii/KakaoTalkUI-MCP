"""Write the pictures that are kept as files, from the drawing code in src/kakao_mcp/looks.py.

    python tools/make_art.py

    src/kakao_mcp/button.ico            the shortcuts' and the installer's icon
    src/kakao_mcp/button.png            the picture Windows shows on the program's notices
    installer/wizard-small-<size>.bmp   the installer's corner picture, one for each screen scaling
    installer/wizard-panel-<width>.bmp  the installer's side picture

Run it again after the mark changes; tests/test_looks.py fails while the files are not the drawn ones.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))
from kakao_mcp import looks  # noqa: E402


def main():
    written = {ROOT / 'src' / 'kakao_mcp' / 'button.ico': looks.ico(),
               ROOT / 'src' / 'kakao_mcp' / 'button.png': looks.png(looks.mark('normal', 256), 256, 256)}
    for size in looks.WIZARD_SMALL:
        written[ROOT / 'installer' / f'wizard-small-{size}.bmp'] = looks.bmp(looks.tile(size), size, size)
    for width, height in looks.WIZARD_PANEL:
        written[ROOT / 'installer' / f'wizard-panel-{width}.bmp'] = looks.bmp(looks.panel(width, height), width, height)
    for path, data in written.items():
        path.write_bytes(data)
        print(f'{len(data):>8} {path.relative_to(ROOT).as_posix()}')


if __name__ == '__main__':
    main()
