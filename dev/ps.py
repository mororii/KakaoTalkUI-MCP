"""개발용: 제품 PowerShell 정의를 불러온 뒤 조각 스크립트 하나를 실행한다.

사용: python dev/ps.py <snippet.ps1> ['{"extra":"json"}']
요청에는 process_id, room(=나와의 채팅 이름), hwnd(열려 있으면)가 자동으로 들어간다.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = ROOT / 'dev' / 'private'
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'dev'))
from kakao_mcp import qt_controller  # noqa: E402
import rooms  # noqa: E402

name = (PRIVATE / 'self_room.txt').read_text(encoding='utf-8').strip()
snippet = Path(sys.argv[1]).resolve()
extra = rooms.substitute(json.loads(sys.argv[2])) if len(sys.argv) > 2 else {}
pid = qt_controller.is_kakaotalk_running()['pid']
request = {'process_id': pid, 'room': name, 'qt': True, **extra}
request_path = PRIVATE / 'ps-request.json'
output = PRIVATE / f'ps-{snippet.stem}.json'
output.unlink(missing_ok=True)
request_path.write_text(json.dumps(request, ensure_ascii=False), encoding='utf-8')
env = dict(os.environ, KAKAO_MCP_UIA_SCRIPT=str(ROOT / 'src/kakao_mcp/qt_uia.ps1'))
done = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Sta', '-File', str(ROOT / 'dev/ps_run.ps1'),
                       '-RequestPath', str(request_path), '-SnippetPath', str(snippet), '-OutputPath', str(output)],
                      stdin=subprocess.DEVNULL, capture_output=True, env=env, creationflags=0x08000000)
(PRIVATE / 'ps-stderr.log').write_bytes(done.stderr)
if output.is_file():
    text = rooms.mask(output.read_text(encoding='utf-8-sig'))
    print(text)
else:
    print(json.dumps({'exit': done.returncode, 'stderr_bytes': len(done.stderr)}))
