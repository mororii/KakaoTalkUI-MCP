"""What the KakaoTalkUI MCP answered to Codex and to Claude Code this evening, call by call (read only).

    python transcripts.py <repo root> <codex rollout .jsonl> <claude transcript .jsonl>

Printed per call: local time, tool, a few arguments (room as its alias, a message as its length), then the facts of
the answer (state words, codes, error text with names masked). Message bodies, room titles and lists are not printed.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT / 'dev'))
import rooms  # noqa: E402

KST = timezone(timedelta(hours=9))
FACTS = ('screen', 'setting', 'taken_out', 'locked', 'window_restored', 'seconds', 'code', 'error', 'status', 'success',
         'sent_count', 'running', 'lock_check_error', 'confirmation', 'open_room_count', 'mcp_version', 'lock_code_set',
         'ok', 'name', 'detail', 'isError', 'is_error')


def clock(stamp):
    try:
        return datetime.fromisoformat(str(stamp).replace('Z', '+00:00')).astimezone(KST).strftime('%H:%M:%S')
    except ValueError:
        return '??:??:??'


def opened(node):
    """Strings that hold JSON are opened, however deep."""
    if isinstance(node, str):
        text = node.strip()
        if text[:1] in '{[':
            try:
                return opened(json.loads(text))
            except ValueError:
                return node
        return node
    if isinstance(node, dict):
        return {key: opened(value) for key, value in node.items()}
    if isinstance(node, list):
        return [opened(value) for value in node]
    return node


def facts(node, found=None, depth=0):
    found = [] if found is None else found
    if isinstance(node, dict):
        for key, value in node.items():
            if key in FACTS and not isinstance(value, (dict, list)):
                found.append(f'{key}={rooms.mask(str(value))[:170]}')
            elif key not in ('candidates', 'messages', 'chats', 'rooms', 'participants', 'links', 'text'):
                facts(value, found, depth + 1)
    elif isinstance(node, list):
        for value in node[:12]:
            facts(value, found, depth + 1)
    return found


def arguments(node):
    shown = []
    for key, value in (node or {}).items():
        if key in ('message', 'query', 'text'):
            shown.append(f'{key}=<{len(str(value))} chars>')
        elif key in ('room_name', 'room', 'mention_name'):
            shown.append(f'{key}={rooms.mask(str(value))}')
        else:
            shown.append(f'{key}={str(value)[:40]}')
    return ', '.join(shown)


def codex(path):
    print(f'=== Codex ({path.name[:28]}...)')
    calls = {}
    for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        payload = row.get('payload') or {}
        kind = payload.get('type') or row.get('type')
        text = json.dumps(payload, ensure_ascii=False)
        if kind == 'user_message' or (kind == 'message' and payload.get('role') == 'user'):
            print(clock(row.get('timestamp')), 'USER SPOKE')
        if 'kakao' not in text:
            continue
        item = payload.get('item') if kind == 'item_completed' else None
        if isinstance(item, dict) and item.get('server'):
            began = datetime.fromtimestamp(payload.get('started_at_ms', 0) / 1000, KST).strftime('%H:%M:%S')
            took = round((payload.get('completed_at_ms', 0) - payload.get('started_at_ms', 0)) / 1000, 1)
            given = opened(item.get('arguments') or {})
            print(began, f'{took:>5}s', item.get('status'), item.get('tool'), '|', arguments(given if isinstance(given, dict) else {}),
                  '|', '; '.join(facts(opened(item.get('result'))))[:620])
            continue
        if kind in ('function_call', 'mcp_tool_call_begin'):
            name = payload.get('name') or (payload.get('invocation') or {}).get('tool') or ''
            given = opened(payload.get('arguments') or (payload.get('invocation') or {}).get('arguments') or {})
            calls[payload.get('call_id')] = (name, row.get('timestamp'))
            print(clock(row.get('timestamp')), 'CALL  ', name.replace('mcp__kakaotalkui__', ''), '|', arguments(given if isinstance(given, dict) else {}))
        elif kind in ('function_call_output', 'mcp_tool_call_end'):
            name, began = calls.get(payload.get('call_id'), ('?', None))
            body = opened(payload.get('output') if 'output' in payload else payload.get('result'))
            print(clock(row.get('timestamp')), 'ANSWER', name.replace('mcp__kakaotalkui__', ''), '|', '; '.join(facts(body))[:700])


def claude(path):
    print(f'=== Claude Code ({path.name[:13]}...)')
    names = {}
    for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        content = (row.get('message') or {}).get('content')
        if isinstance(content, str) and row.get('type') == 'user':
            print(clock(row.get('timestamp')), 'USER SPOKE')
            continue
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'tool_use':
                names[block.get('id')] = block.get('name', '')
                name = block.get('name', '')
                if 'kakao' in name:
                    print(clock(row.get('timestamp')), 'CALL  ', name.replace('mcp__kakaotalkui__', ''), '|', arguments(block.get('input')))
                elif name in ('Bash', 'PowerShell'):
                    command = str((block.get('input') or {}).get('command', ''))
                    words = [word for word in ('Stop-Process', 'Start-Process', 'taskkill', 'Get-Process', 'KakaoTalkWorkspace', 'KakaoTalkUI') if word in command]
                    print(clock(row.get('timestamp')), 'SHELL ', name, '| words in it:', ', '.join(words), f'| {len(command)} chars')
            elif block.get('type') == 'tool_result':
                name = names.get(block.get('tool_use_id'), '?')
                if 'kakao' in name:
                    print(clock(row.get('timestamp')), 'ANSWER', name.replace('mcp__kakaotalkui__', ''), '|', '; '.join(facts(opened(block.get('content'))))[:700])
            elif block.get('type') == 'text' and row.get('type') == 'user':
                print(clock(row.get('timestamp')), 'USER SPOKE')


codex(Path(sys.argv[2]))
claude(Path(sys.argv[3]))
