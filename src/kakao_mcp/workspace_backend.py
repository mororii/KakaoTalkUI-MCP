"""The tools, run on the desktop KakaoTalk is on.

The MCP server stays on the desktop its AI tool started it on. When KakaoTalk is on the workspace desktop the
server starts this helper there (python -m kakao_mcp --backend) and passes each tool call on: one JSON line in,
one JSON line out. Calls may overlap (a wait for monitor events next to a send); answers carry the call's id.
"""
import asyncio
import inspect
import json
import os
import sys
import threading


def unlock():
    """Type the kept lock code into the lock screen. The code comes from this process's own settings; it is
    never part of a request or an answer."""
    from . import workspace
    return workspace.unlock()


def drafts():
    """Which open rooms on this desktop hold text typed and not sent."""
    from . import qt_controller
    if not qt_controller.available():
        return {'open': 0, 'rooms': [], 'unknown': []}
    return qt_controller.call('drafts')


def unread():
    """The chat rows in view with the unread count KakaoTalk shows on each (for the button's notices).
    On this desktop nobody looks at the main window, so the chat list is brought up when it is not showing."""
    from . import qt_controller
    if not qt_controller.available():
        return {'shown': False, 'rows': []}
    return qt_controller.call('unread', select=True)


# asked by the server or the button itself, not tools
INTERNAL = {'__unlock__': 'unlock', '__drafts__': 'drafts', '__unread__': 'unread'}


def _attempt(name, arguments):
    """{'result': ...} or {'error': ..., 'code': ...}: what the tool gave, or how it failed."""
    from . import delivery, server, workspace
    function = globals()[INTERNAL[name]] if name in INTERNAL else server.TOOLS.get(name)
    if function is None:
        return {'error': f'Not a tool: {name}', 'code': 'invalid_argument'}

    def run():
        result = function(**arguments)
        return asyncio.run(result) if inspect.iscoroutine(result) else result

    try:
        # KakaoTalk locks itself after a while, and nobody can type the code into a KakaoTalk nobody sees.
        return {'result': run() if name in INTERNAL else workspace.through_lock(name, run)}
    except Exception as error:
        failure = {'error': str(error), 'code': delivery.error_code(error)}
        if getattr(error, 'candidates', None):
            failure['candidates'] = error.candidates
        return failure


def answer(request):
    return {'id': request.get('id'), **_attempt(request.get('tool'), request.get('arguments') or {})}


def serve(stdin, stdout, wait=False):
    """Until the input ends (the server is gone). wait=True answers each line before reading the next."""
    writing = threading.Lock()

    def work(request):
        line = json.dumps(answer(request), ensure_ascii=True).encode('ascii') + b'\n'
        with writing:
            try:
                stdout.write(line)
                stdout.flush()
            except (OSError, ValueError):
                pass        # the server stopped listening

    for line in stdin:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
        except ValueError:
            continue
        if wait:
            work(request)
        else:
            threading.Thread(target=work, args=(request,), daemon=True).start()


def main():
    """Started by the server as: python -c "... workspace_backend.main()" on the workspace desktop."""
    os.environ.setdefault('KAKAO_MCP_BACKEND', '1')     # this process runs the tools; it never passes them on
    if sys.stderr is None:
        sys.stderr = open(os.devnull, 'w', encoding='utf-8')
    serve(sys.stdin.buffer, sys.stdout.buffer)
