"""개발용 실앱 호출기: 도구 본체를 직접 한 번 부르고, 원본 결과는 private에 두고 요약만 출력한다.

사용: python dev/call.py <tool_name> '<json kwargs>' [--marker 텍스트]
kwargs 안의 "@SELF" 는 dev/private/self_room.txt 의 방 이름으로 바뀐다.
"""
import asyncio
import inspect
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = ROOT / 'dev' / 'private'
sys.path.insert(0, str(ROOT / 'src'))
SAFE_KEYS = {'status', 'code', 'read_method', 'backend', 'mcp_version', 'confirmation', 'method', 'scope',
             'python', 'kakaotalk_version', 'request_id', 'name_status', 'source_section', 'kind', 'type',
             'date', 'time', 'reason', 'phase', 'section'}


def self_name():
    path = PRIVATE / 'self_room.txt'
    return path.read_text(encoding='utf-8').strip() if path.is_file() else None


def substitute(value, name):
    if isinstance(value, str):
        return value.replace('@SELF', name) if name else value
    if isinstance(value, list):
        return [substitute(item, name) for item in value]
    if isinstance(value, dict):
        return {substitute(key, name): substitute(item, name) for key, item in value.items()}
    return value


def redact(value, name, key=None, depth=0):
    if isinstance(value, str):
        shown = value.replace(name, '<SELF>') if name else value
        if key in SAFE_KEYS or key in ('error', 'message', 'detail_error') or shown == '<SELF>':
            return shown
        return f'<str:{len(value)}>'
    if isinstance(value, dict):
        return {('<SELF>' if name and k == name else k): redact(v, name, k, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        head = [redact(item, name, key, depth + 1) for item in value[:2]]
        return {'count': len(value), 'first': head}
    return value


def main():
    tool, raw = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else '{}'
    marker = sys.argv[sys.argv.index('--marker') + 1] if '--marker' in sys.argv else None
    name = self_name()
    kwargs = substitute(json.loads(raw), name)
    from kakao_mcp import server, delivery
    function = getattr(server, tool)
    started = time.perf_counter()
    try:
        result = function(**kwargs)
        if inspect.isawaitable(result):
            result = asyncio.run(result)
    except Exception as error:  # MCP 래퍼와 같은 모양으로 바꾼다
        result = {'error': str(error), 'code': delivery.error_code(error), 'exception': type(error).__name__}
    seconds = round(time.perf_counter() - started, 2)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    (PRIVATE / f'last-{tool}.json').write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str),
                                               encoding='utf-8')
    summary = {'tool': tool, 'seconds': seconds, 'result': redact(result, name)}
    if marker:
        text = json.dumps(result, ensure_ascii=False, default=str)
        summary['marker_hits'] = text.count(marker)
    print(json.dumps(summary, ensure_ascii=False, default=str))
    try:
        from kakao_mcp.qt_bridge import bridge
        bridge.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
