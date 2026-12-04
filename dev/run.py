"""Run several tool calls in one process and print one masked line per call.

    python dev/run.py '[["kakao_search", {"query": "@R1"}], ["kakao_open_room", {"room_name": "@R1"}]]'

"@SELF", "@R1" ... come from dev/private (see dev/rooms.py). Full results go to dev/private/run-<n>-<tool>.json.
Printed: statuses, counts, dates and times. Names and message text are shown as lengths only.
"""
import asyncio
import collections
import inspect
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = ROOT / 'dev' / 'private'
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'dev'))
import rooms  # noqa: E402

SAFE = {'status', 'code', 'read_method', 'backend', 'mcp_version', 'confirmation', 'kakaotalk_version', 'kind',
        'type', 'date', 'time', 'time_24h', 'error', 'message', 'warning', 'keyword', 'section', 'scope'}
NAMES = rooms.aliases()


def brief(value, key=None):
    if isinstance(value, str):
        shown = rooms.mask(value, NAMES)
        if key in SAFE:
            return shown[:200]
        if shown != value:
            # Show a name only when it is an alias plus decoration; other people's names stay hidden.
            marks = ''.join(re.findall(r'<[A-Z0-9]+>', shown))
            return shown if not re.search(r'\w', re.sub(r'<[A-Z0-9]+>', '', shown)) else f'<str:{len(value)} with {marks}>'
        return f'<str:{len(value)}>'
    if isinstance(value, dict):
        return {k: brief(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return {'count': len(value), 'first': brief(value[0], key) if value else None}
    return value


def message_stats(messages):
    dates = collections.Counter((m.get('date') or '?') for m in messages)
    photos = collections.Counter((m.get('date') or '?') for m in messages if m.get('is_photo'))
    return {'count': len(messages), 'by_date': dict(dates), 'photos_by_date': dict(photos),
            'files': sum(bool(m.get('is_file')) for m in messages),
            'outgoing': sum(m.get('outgoing') is True for m in messages),
            'senders': len({m.get('sender') for m in messages if m.get('sender')}),
            'no_sender_incoming': sum(1 for m in messages if not m.get('sender') and m.get('outgoing') is False),
            'no_time': sum(1 for m in messages if not m.get('time')),
            'empty_text': sum(1 for m in messages if not (m.get('text') or '').strip()
                              and not m.get('is_photo') and not m.get('is_file') and not m.get('is_video'))}


def main():
    from kakao_mcp import server, delivery
    calls = rooms.substitute(json.loads(sys.argv[1]), NAMES)
    failures = 0
    for index, (tool, kwargs) in enumerate(calls, 1):
        started = time.perf_counter()
        try:
            result = getattr(server, tool)(**kwargs)
            if inspect.isawaitable(result):
                result = asyncio.run(result)
        except Exception as error:  # the MCP wrapper turns these into the same shape
            result = {'error': str(error), 'code': delivery.error_code(error), 'exception': type(error).__name__}
            if getattr(error, 'candidates', None):
                result['candidates'] = error.candidates
        seconds = time.perf_counter() - started
        (PRIVATE / f'run-{index}-{tool}.json').write_text(
            json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
        failed = 'error' in result or result.get('success') is False
        failures += failed
        shown = brief(result)
        if isinstance(result.get('messages'), list):
            shown['messages'] = message_stats(result['messages'])
        if isinstance(result.get('results'), list) and tool == 'kakao_search':
            shown['results'] = [{k: brief(v, k) for k, v in row.items() if k in ('type', 'title', 'name', 'kind', 'member_count')}
                                for row in result['results'][:8]]
        if isinstance(result.get('results'), list) and tool.startswith('kakao_send'):
            shown['results'] = [brief(row) for row in result['results']]
        if isinstance(result.get('candidates'), list):
            shown['candidates'] = [{k: brief(v, k) for k, v in row.items()} for row in result['candidates'][:8]]
        arguments = rooms.mask(json.dumps(kwargs, ensure_ascii=False), NAMES)[:90]
        print(f"{'FAIL' if failed else 'ok  '} {seconds:6.2f}s {tool} {arguments} -> {json.dumps(shown, ensure_ascii=False, default=str)[:700]}")
    print(f'calls {len(calls)}, failures {failures}')
    try:
        from kakao_mcp.qt_bridge import bridge
        bridge.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
