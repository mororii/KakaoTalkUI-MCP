"""개발용: 나와의 채팅에 파일을 붙여넣은 뒤 화면 변화를 기록한다."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = ROOT / 'dev' / 'private'
sys.path.insert(0, str(ROOT / 'src'))
from kakao_mcp import delivery  # noqa: E402

name = (PRIVATE / 'self_room.txt').read_text(encoding='utf-8').strip()
path = str(Path(sys.argv[1]).resolve())
script = sys.argv[2] if len(sys.argv) > 2 else 'probe_file_paste.ps1'
room = delivery.resolve(name)
room.verify()
request = PRIVATE / 'probe-request.json'
output = PRIVATE / 'probe-output.json'
output.unlink(missing_ok=True)
with delivery.file_clipboard(path) as sequence:
    request.write_text(json.dumps(dict(room.arguments(), path=path, sequence=sequence), ensure_ascii=False),
                       encoding='utf-8')
    env = dict(os.environ, KAKAO_MCP_UIA_SCRIPT=str(ROOT / 'src/kakao_mcp/qt_uia.ps1'))
    done = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Sta', '-File', str(ROOT / 'dev' / script),
                           '-RequestPath', str(request), '-OutputPath', str(output)],
                          stdin=subprocess.DEVNULL, capture_output=True, env=env, creationflags=0x08000000)
(PRIVATE / 'probe-stderr.log').write_bytes(done.stderr)
(PRIVATE / 'probe-stdout.log').write_bytes(done.stdout)
print(json.dumps({'exit': done.returncode, 'output_exists': output.is_file(), 'stderr_bytes': len(done.stderr)}))
delivery.bridge.close()
