#!/usr/bin/env python
"""KakaoTalk PC MCP server. It drives the logged-in KakaoTalk app on this PC through Windows UI Automation."""
import asyncio
import inspect
import json
import os
import re
import shutil
import sys
import tempfile
import time
from functools import wraps
from pathlib import Path
from typing import Dict, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from . import __version__, backend as controller, config, delivery, parser, saving, workspace
from .ui_lock import operation

ReadMode = Literal["background", "complete"]
Layout = Literal["flat", "folders"]
Screen = Literal["status", "view", "hide", "show"]

app = FastMCP(
    "kakaotalkui",
    instructions=(
        "Tools act on the KakaoTalk PC app that is running and logged in on this computer. "
        "Use the exact room title (kakao_search finds it); for the chat with yourself pass \"나와의 채팅\". "
        "Send and read tools open the room by themselves, "
        "so there is no need to call kakao_open_room first. Each send call sends once and is never retried: "
        "status 'sent' is done, 'not_sent' means nothing was sent and it is safe to call again, "
        "'unconfirmed' means read the room before sending again. "
        "Use kakao_send_image for photos and kakao_send_file for any other file, with absolute paths. "
        "As installed, KakaoTalk is kept on the Workspace (a second desktop) so that its windows never come in "
        "front of the user's work: the first tool call that works on KakaoTalk moves it there, which restarts "
        "KakaoTalk once (about 15 seconds), and the user watches it in the \"카카오톡 Workspace\" window. "
        "kakao_workspace tells where KakaoTalk is, shows that window (\"view\"), takes KakaoTalk out to the "
        "user's screen (\"show\") or puts it back (\"hide\"). "
        "Never end KakaoTalk's or this server's processes yourself: to restart KakaoTalk, move it with "
        "kakao_workspace."
    ),
)

READ_ONLY = {
    'kakao_health_check', 'kakao_list_open_rooms', 'kakao_list_chats', 'kakao_list_friends', 'kakao_search',
    'kakao_get_monitor_events',
}


_ui_queue = asyncio.Lock()
TOOLS = {}                              # name -> the plain function (what the helper on the workspace runs)
HERE = {'kakao_workspace'}              # tools that run in this process wherever KakaoTalk is
# Tools that only look: KakaoTalk the user took out is not closed and started on the workspace for them.
LOOKS = {'kakao_health_check', 'kakao_list_open_rooms', 'kakao_get_monitor_events', 'kakao_stop_monitor'}
READS = {'kakao_read_messages', 'kakao_save_messages', 'kakao_extract_links'}


def moves(name, arguments):
    """True when this call may take KakaoTalk to the workspace first (the setting asks for it). Not a call that
    only looks, and not a read with the real keyboard and clipboard, which works on the user's screen only."""
    if name in LOOKS:
        return False
    return not (name in READS and (arguments.get('read_mode') or os.environ.get('KAKAO_QT_READ_MODE')) == 'complete')


def run_tool(function, args, kwargs):
    """Run the tool where KakaoTalk is: here, or through the helper on the workspace desktop."""
    name = function.__name__
    arguments = inspect.signature(function).bind(*args, **kwargs).arguments
    there = name not in HERE and workspace.route(move=moves(name, arguments))
    if there:
        result = workspace.forward(name, arguments)
    else:
        result = workspace.through_lock(name, lambda: function(*args, **kwargs))
    if name == 'kakao_health_check' and isinstance(result, dict):
        result['screen'] = 'workspace' if there else 'normal'
        result['workspace'] = workspace.status()['message']     # what the next tool call does about it
    return result


# The chat with yourself has the user's own name for its title, and KakaoTalk's search finds nothing for
# the words people say for it. Those words are taken as its name (spaces and case aside).
_SELF_CHAT = {'나와의채팅', '나와의대화', '나와의채팅방', '나와의대화방', 'mychatroom', 'chatwithmyself'}
_ME: dict = {}


def is_self_chat(name):
    return ''.join(str(name).split()).casefold() in _SELF_CHAT


def my_chat():
    """The title of the chat with yourself: the user's own name, which KakaoTalk shows at the top of the friend
    list. Looked up once in ten minutes (it takes a second or two)."""
    kept = _ME.get('name')
    if kept and time.time() - kept[0] < 600:
        return kept[1]
    qt = _qt()
    if not qt:
        raise delivery.DeliveryError('unsupported_client', 'The chat with yourself is found by these words only with '
                                     "the new (Qt) KakaoTalk for PC. Pass its exact title: the user's own name.")
    rows = qt.list_friends(limit=1).get('friends') or []
    mine = next((str(row.get('name') or '') for row in rows if str(row.get('kind') or '').startswith('ContactMe')), '')
    name = mine.split(', ')[0]
    if not name:
        raise delivery.DeliveryError('room_not_found', "Could not read the user's own profile at the top of the friend "
                                     'list, so the chat with yourself was not found. Pass its exact title: the '
                                     "user's own name as KakaoTalk shows it.")
    _ME['name'] = (time.time(), name)
    return name


def _titled(function):
    """The tool, taking the words for the chat with yourself as room_name (or among room_names)."""
    parameters = inspect.signature(function).parameters
    if 'room_name' not in parameters and 'room_names' not in parameters:
        return function

    def real(args, kwargs):
        bound = inspect.signature(function).bind(*args, **kwargs)
        name, names = bound.arguments.get('room_name'), bound.arguments.get('room_names')
        if isinstance(name, str) and is_self_chat(name):
            bound.arguments['room_name'] = my_chat()
        if isinstance(names, list) and any(isinstance(one, str) and is_self_chat(one) for one in names):
            bound.arguments['room_names'] = [my_chat() if isinstance(one, str) and is_self_chat(one) else one for one in names]
        return bound.args, bound.kwargs

    if inspect.iscoroutinefunction(function):
        @wraps(function)
        async def named(*args, **kwargs):
            args, kwargs = await asyncio.to_thread(real, args, kwargs)
            return await function(*args, **kwargs)
    else:
        @wraps(function)
        def named(*args, **kwargs):
            args, kwargs = real(args, kwargs)
            return function(*args, **kwargs)
    return named


def tool(function):
    runs = _titled(function)        # (what the helper on the workspace runs too)

    @wraps(function)
    async def invoke(*args, **kwargs):
        try:
            if inspect.iscoroutinefunction(function):
                name = function.__name__
                if name not in HERE and await asyncio.to_thread(workspace.route, moves(name, kwargs)):
                    result = await asyncio.to_thread(workspace.forward, name, kwargs)
                else:
                    result = await runs(*args, **kwargs)
            else:
                # UI work runs off the server loop, one call at a time in arrival order,
                # so parallel tool calls wait their turn instead of failing as "busy".
                async with _ui_queue:
                    result = await asyncio.to_thread(run_tool, runs, args, kwargs)
        except Exception as error:
            result = {"error": str(error), "code": delivery.error_code(error)}
            if getattr(error, "candidates", None):
                result["candidates"] = error.candidates
        failed = "error" in result or result.get("success") is False
        if failed:
            result.setdefault("code", delivery.error_code(result.get("error", "")))
        return CallToolResult(isError=failed, structuredContent=result,
                              content=[TextContent(type="text", text=json.dumps(result, ensure_ascii=False))])
    annotations = ToolAnnotations(readOnlyHint=True, openWorldHint=False) if function.__name__ in READ_ONLY else None
    app.tool(structured_output=False, annotations=annotations)(invoke)
    TOOLS[function.__name__] = runs
    return function


def _qt():
    from . import qt_controller
    return qt_controller if qt_controller.available() else None


# ---------------------------------------------------------------- status and lists

@tool
def kakao_health_check() -> Dict:
    """Check that KakaoTalk is running on this PC and report its version, whether it is in lock mode
    ("locked"), the open chat rooms count, and where it is ("screen", with "workspace" saying what the next
    tool call does about it). A lock screen is opened with the lock code kept in the settings ("unlocked").
    This check never moves KakaoTalk."""
    from . import qt_controller, controller as legacy
    report = {"mcp_version": __version__}
    impl = qt_controller if qt_controller.available() else legacy
    status = impl.is_kakaotalk_running()
    running = bool(status.get("running"))
    report.update(running=running, backend=("qt_uia" if impl is qt_controller else "win32") if running else None,
                  message="KakaoTalk is running" if running else
                  "KakaoTalk is not running. Start KakaoTalk for PC and log in.")
    if not running:
        return report
    try:
        import win32api
        import win32process
        handle = win32api.OpenProcess(0x1000, False, status["pid"])
        try:
            version = win32api.GetFileVersionInfo(win32process.GetModuleFileNameEx(handle, 0), "\\")
            ms, ls = version["FileVersionMS"], version["FileVersionLS"]
            report["kakaotalk_version"] = f"{ms >> 16}.{ms & 65535}.{ls >> 16}.{ls & 65535}"
        finally:
            handle.Close()
    except Exception as error:  # the version is only extra information
        report["version_error"] = str(error)
    if impl is qt_controller:
        try:
            report["locked"] = bool(qt_controller.call("health").get("locked"))
        except Exception as error:  # the lock state is only extra information
            report["lock_check_error"] = str(error)
        if report.get("locked") and workspace.lock_code():
            try:
                opened = workspace.unlock()
                if opened.get("error"):
                    report["unlock_error"] = opened["error"]
                else:
                    report.update(locked=bool(opened.get("locked")), unlocked=True)
            except Exception as error:  # a code KakaoTalk refused: typed once, said here, not typed again
                report["unlock_error"] = str(error)
        if report.get("locked"):
            report["message"] = ("KakaoTalk is in lock mode; the other tools do not work until it is opened. "
                                 "The user types the lock code in the KakaoTalk window, or keeps it in "
                                 '"카카오톡 Workspace 설정" so that it is opened for them.')
    report["open_room_count"] = len(impl.list_chat_windows())
    return report


@tool
def kakao_workspace(action: Screen = "status", discard_drafts: bool = False) -> Dict:
    """Where KakaoTalk runs, and the way to move or restart it.

    As installed (setting "hidden") the tools work on the Workspace: a second Windows desktop, where
    KakaoTalk's windows cannot come in front of what the user is doing. KakaoTalk's own windows are not on the
    user's screen then; the user watches and uses it in the "카카오톡 Workspace" window, a live picture of it
    that opens by itself while a tool works. With the setting "normal" (the user turned the Workspace off in
    "카카오톡 Workspace 설정") the tools work on the user's screen and nothing is moved unless it is asked for.

    action "status": where KakaoTalk is and what the next tool call will do about it.
    "view": open the 카카오톡 Workspace window, or bring it up. Use it when the user wants to see or watch
    KakaoTalk while it is hidden ("보여줘"): nothing is restarted and the tools go on working on the Workspace.
    "show": take KakaoTalk out to the user's own screen ("카카오톡 꺼내줘").
    "hide": put it on the Workspace ("숨겨줘").

    A move closes KakaoTalk and starts it again: about 15 seconds, and open chat rooms close. That goes for
    "show", for "hide", and for the first tool call that works on KakaoTalk while it is on the user's screen
    with the setting "hidden": KakaoTalk that was taken out goes back at that call, unless the user is in it
    then (its window in front, or text typed and not sent). kakao_health_check and this tool never move it.
    Text typed in a room and not sent would be lost by a move, so "show" and "hide" stop with code
    "draft_exists" and the room names; ask the user, then call again with discard_drafts=true.

    To restart KakaoTalk, move it ("hide", or "show" and then "hide"). Never end KakaoTalk or
    KakaoTalkWorkspace.exe yourself (Stop-Process, taskkill, the task manager).
    Lock mode is opened with the lock code the user keeps in "카카오톡 Workspace 설정", on either screen.
    On the Workspace every tool works but one: reading with read_mode 'complete' needs the real keyboard,
    so it answers "needs_users_screen" there; "show" first when the user wants that (that read does not
    move KakaoTalk back)."""
    if action == "status":
        return workspace.status()
    if action == "view":
        return workspace.look()
    if action == "hide":
        answer = workspace.hide(discard_drafts=discard_drafts)
        workspace._show_view()      # the user sees where KakaoTalk went, now and not at the next tool call
        return answer
    if action == "show":
        return workspace.show(discard_drafts=discard_drafts)
    return {"error": 'action must be "status", "view", "hide" or "show"', "code": "invalid_argument"}


@tool
def kakao_list_open_rooms() -> Dict:
    """List the chat room windows that are open right now."""
    if not controller.is_kakaotalk_running()["running"]:
        return {"error": "KakaoTalk is not running", "code": "not_running"}
    rooms = [room["title"] for room in controller.list_chat_windows()]
    return {"message": f"{len(rooms)} open chat room(s)", "rooms": rooms}


_CHAT_KINDS = ("나와의 채팅", "오픈채팅", "팀채팅", "그룹채팅")
_LIST_TIME = re.compile(r"^(?:(?:오전|오후) \d{1,2}:\d{2}|\d{1,2}:\d{2}(?: ?[AaPp][Mm])?|어제|Yesterday"
                        r"|\d{2,4}\. ?\d{1,2}\. ?\d{1,2}\.?|\d{1,2}월 \d{1,2}일)$")
_MEMBERS = re.compile(r"^(\d+)명$")


def _chat_row(label: str) -> Dict:
    """Split KakaoTalk's row text: [kind, ]title, [N명, ]last message, time."""
    parts = label.split(", ")
    kind = parts.pop(0) if len(parts) > 1 and parts[0] in _CHAT_KINDS else None
    time_text = parts.pop() if len(parts) > 1 and _LIST_TIME.match(parts[-1]) else None
    members = next((i for i, part in enumerate(parts) if i and _MEMBERS.match(part)), None)
    if members is not None:  # group titles may contain commas; the member count ends the title
        title, count, rest = ", ".join(parts[:members]), int(parts[members][:-1]), parts[members + 1:]
    else:
        title, count, rest = parts[0], None, parts[1:]
    row = {"title": title, "last_message": ", ".join(rest) or None, "time": time_text}
    if kind:
        row["kind"] = kind
    if count:
        row["member_count"] = count
    return row


_LIST_CACHE: dict = {}
_LIST_CACHE_SECONDS = 600


def _walked_list(kind, refresh, collect):
    """A full walk takes tens of seconds, so the last complete one is kept for ten minutes."""
    cached = _LIST_CACHE.get(kind)
    if cached and not refresh and time.time() - cached[0] < _LIST_CACHE_SECONDS:
        return cached[1], round(time.time() - cached[0])
    data = collect()
    if data.get("complete"):
        _LIST_CACHE[kind] = (time.time(), data)
    return data, 0


def _with_moved_rooms(labels, head):
    """A room that gets a message during the walk jumps to the top, past the rows still to be read.
    head is the top of the list after the walk; rooms seen only there are put in front."""
    def key(label):
        row = _chat_row(label)
        return row.get("kind"), row["title"], row.get("member_count")
    seen = {key(label) for label in labels}
    return [label for label in head if key(label) not in seen] + list(labels)


@tool
def kakao_list_chats(max_chats: int = 30, all_chats: bool = False, refresh: bool = False) -> Dict:
    """List chat rooms from the Chats tab, most recent first, with the last message and its time.
    Default reads the newest max_chats rooms (about 1 s per 10 rooms). all_chats=true walks the whole
    list (about 4 s per 100 rooms) and is kept for 10 minutes; refresh=true walks again.
    To find one room by name use kakao_search, which takes about a second."""
    if max_chats < 1:
        return {"error": "max_chats must be positive", "code": "invalid_argument"}
    qt = _qt()
    if not qt:
        from . import controller as legacy
        with operation():
            data = legacy.list_chats_legacy(max_chats)
        if data.get("success") is False:
            return data
        chats = data.get("chats", [])
        return {"message": f"Found {len(chats)} chat(s)", "chats": chats, "partial": True}
    if all_chats:
        data, age = _walked_list("chats", refresh, lambda: qt.list_chats(True))
        labels = _with_moved_rooms(data.get("chats", []), data.get("head", []))
    else:
        data, age = qt.list_chats(False, max_chats), 0
        labels = data.get("chats", [])[:max_chats]
    result = {"message": f"Found {len(labels)} chat(s)", "total": len(labels),
              "chats": [_chat_row(label) for label in labels],
              "partial": not data.get("complete", False)}
    if all_chats:
        result["cache_age_sec"] = age
    return result


@tool
def kakao_list_friends(max_friends: Optional[int] = None, refresh: bool = False) -> Dict:
    """List every friend from the Friends tab (new Qt KakaoTalk only).
    Walks the whole list (about 3 s per 100 friends) and keeps it for 10 minutes; refresh=true walks again.
    section is the heading the row was under (a favorite also appears under the main heading).
    To find one person use kakao_search."""
    if max_friends is not None and max_friends < 1:
        return {"error": "max_friends must be positive", "code": "invalid_argument"}
    qt = _qt()
    if not qt:
        return {"error": "The friend list needs the new (Qt) KakaoTalk for PC", "code": "unsupported_client"}
    data, age = _walked_list("friends", refresh, qt.list_friends)
    rows = []
    for entry in data.get("friends", []):
        name, _, status = (entry.get("name") or "").partition(", ")
        row = {"name": name, "section": (entry.get("section") or "").split(", ")[0] or None}
        if status:
            row["status_message"] = status
        if entry.get("kind", "").startswith("ContactMe"):
            row["is_me"] = True
        rows.append(row)
    return {"message": f"Found {len(rows)} friend row(s)", "total": len(rows),
            "friends": rows[:max_friends] if max_friends else rows,
            "partial": not data.get("complete", False), "cache_age_sec": age}


@tool
def kakao_search(query: str) -> Dict:
    """Find friends and chat rooms by name with KakaoTalk's own search box (about a second).
    type is 'chat' or 'friend'; a chat's title is the exact name to pass to the other tools.
    The chat with yourself needs no search: pass "나와의 채팅" as room_name to any tool (its title is the
    user's own name, which a search for "나와의 채팅" looks up too)."""
    if not query.strip():
        return {"error": "query cannot be empty", "code": "invalid_argument"}
    qt = _qt()
    if not qt:
        return {"error": "Search needs the new (Qt) KakaoTalk for PC", "code": "unsupported_client"}
    if is_self_chat(query):
        query = my_chat()       # KakaoTalk's search finds nothing for the words themselves
    results = []
    for entry in qt.search(query).get("results", []):
        label, kind = entry.get("name") or "", entry.get("kind") or ""
        if kind.startswith("ChatRoom"):
            results.append({"type": "chat", **_chat_row(label)})
        elif kind.startswith("Contact"):
            name, _, status = label.partition(", ")
            results.append({"type": "friend", "name": name, **({"status_message": status} if status else {})})
        else:
            results.append({"type": "other", "label": label, "section": entry.get("section")})
    return {"message": f"Found {len(results)} result(s) for '{query}'", "results": results}


@tool
def kakao_self_check(room_name: Optional[str] = None, try_photo: bool = False) -> Dict:
    """Try the main parts once and say which work. Run it after KakaoTalk has updated itself, or when
    a tool starts failing: an update can move things on KakaoTalk's screen. Nothing is sent.
    Tried: status, the chat list, search, and in one room reading messages and finding the message box
    and the file button. That room is room_name, or else the first chat room that is open now.
    failed names the parts that did not work, not_checked the parts that were not tried.

    Args:
        room_name: Exact title of the chat room to check reading in (it is opened if needed).
        try_photo: Also save that room's newest photo into a temporary folder and delete it again.
    """
    health = kakao_health_check()
    if not health.get("running"):
        return {"error": health.get("message") or "KakaoTalk is not running", "code": "not_running"}
    if health.get("locked"):
        return {"error": health["message"], "code": "kakaotalk_locked"}
    version = health.get("kakaotalk_version")
    checks = [{"check": "kakaotalk", "ok": True, "detail": f"running, version {version or 'unknown'}"}]
    not_checked = ["sending messages, files and mentions (this check sends nothing)"]

    def answer(result):
        if result.get("error"):
            raise RuntimeError(result["error"])
        return result

    def attempt(name, action):
        started = time.monotonic()
        entry = {"check": name, "ok": True}
        try:
            entry["detail"] = action()
        except Exception as error:
            entry.update(ok=False, error=str(error), code=delivery.error_code(error))
        entry["sec"] = round(time.monotonic() - started, 1)
        checks.append(entry)
        return entry["ok"]

    titles, rooms = [], []

    def chat_list():
        rows = answer(kakao_list_chats(max_chats=5))["chats"]
        if not rows:
            raise RuntimeError("The chat list came back empty")
        titles.extend(row["title"] for row in rows if row.get("title"))
        return f"{len(rows)} room(s) read"

    def open_rooms():
        rooms.extend(answer(kakao_list_open_rooms())["rooms"])
        return f"{len(rooms)} open"

    attempt("chat list", chat_list)
    attempt("open rooms", open_rooms)
    room = room_name or (rooms[0] if rooms else None)
    query = titles[0] if titles else room

    def search():
        if not answer(kakao_search(query))["results"]:
            raise RuntimeError("Search found nothing for the name of a room that exists")
        return "a room was found by its name"

    if query:
        attempt("search", search)
    else:
        not_checked.append("search (no room name to search for)")
    qt = _qt()

    def controls():
        with operation():
            found = qt.call("room_check", room=room, hwnd=qt.find_chat_window(room))
        missing = [label for key, label in (("message_box", "message box"), ("file_button", "file button"))
                   if not found.get(key)]
        if missing:
            raise RuntimeError("Not found in the room: " + ", ".join(missing))
        return f"message box and file button found, {found.get('rows', 0)} row(s) shown"

    def photo():
        folder = tempfile.mkdtemp(prefix="kakaotalkui-check-")
        try:
            with operation():
                data = qt.save_media(room, folder, ("photo", "bundle"), limit=1, budget_sec=30)
            posts = [post for post in data.get("posts", []) if post.get("kind") in ("photo", "bundle")]
            saved = sum(len(post.get("files") or []) for post in posts)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        if posts and not saved:
            raise RuntimeError(posts[0].get("error") or f"The photo was not saved ({posts[0].get('status')})")
        return saved

    if room:
        attempt("read messages", lambda: f"{len(answer(kakao_read_messages(room, max_messages=20))['messages'])} "
                                         "message(s) read")
        if qt:
            attempt("room controls", controls)
            if try_photo:
                attempt("save a photo", photo)
                if checks[-1]["ok"] and not checks[-1]["detail"]:
                    checks.pop()
                    not_checked.append("saving a photo (no photo among the room's newest messages)")
                elif checks[-1]["ok"]:
                    checks[-1]["detail"] = "one photo saved and deleted again"
        if not try_photo:
            not_checked.append("saving photos and files (pass try_photo=true to save one photo)")
    else:
        not_checked.append("reading messages and the room's controls (open a chat room, or pass room_name)")
    failed = [entry["check"] for entry in checks if not entry["ok"]]
    result = {"mcp_version": __version__, "kakaotalk_version": version, "checks": checks, "failed": failed,
              "not_checked": not_checked}
    if room:
        result["room"] = room
    if failed:
        result["message"] = f"{len(failed)} of {len(checks)} checks failed: {', '.join(failed)}"
        result["error"] = (result["message"] + ". KakaoTalk may have changed with an update; "
                           "checks says what each part answered.")
        result["code"] = "self_check_failed"
    else:
        result["message"] = f"All {len(checks)} checks passed"
    return result


# ---------------------------------------------------------------- rooms

@tool
def kakao_open_room(room_name: str, focus: bool = False) -> Dict:
    """Open a chat room window by its exact name (a friend's name opens the chat with that friend).
    Other tools open rooms themselves; use this when the user wants to see the room (focus=true)."""
    with operation():
        room = delivery.resolve(room_name)
        if focus:
            controller.bring_window_to_front(room.hwnd)
    return {"message": f"Opened '{room_name}'"}


@tool
def kakao_close_room(room_name: str) -> Dict:
    """Close an open chat room window. This does not leave the chat room."""
    if not room_name.strip():
        return {"error": "room_name cannot be empty", "code": "invalid_argument"}
    qt = _qt()
    if qt:
        if not qt.find_chat_window(room_name):
            return {"message": f"'{room_name}' is not open"}
        qt.close_chat_window(room_name)
        return {"message": f"Closed '{room_name}'"}
    from . import controller as legacy
    with operation():
        return legacy.close_chat_window(room_name)


@tool
def kakao_list_participants(room_name: str) -> Dict:
    """List the members of a group chat room (opens the room's member panel for a moment)."""
    if not room_name.strip():
        return {"error": "room_name cannot be empty", "code": "invalid_argument"}
    with operation():
        delivery.resolve(room_name)
        data = controller.list_participants(room_name)
    participants = [{"name": p.get("name"), **({"role": p["role"]} if p.get("role") else {})}
                    for p in data.get("participants", [])]
    result = {"message": f"Found {len(participants)} participant(s) in '{room_name}'",
              "count": len(participants), "participants": participants}
    expected = data.get("expected")
    if expected and expected != len(participants):
        # The room's header says how many members it has; say so when the list came out shorter.
        result.update(partial=True, member_count=expected)
    return result


# ---------------------------------------------------------------- reading

NEEDS_SCREEN = (
    "read_mode 'complete' copies the conversation with the real keyboard and clipboard, and those do not reach "
    "KakaoTalk while it is on the workspace. Nothing was read. Read again without read_mode (the default reads in "
    "the background; max_messages or date reads further back). If the user wants the complete copy: tell them "
    "KakaoTalk will close and start again, call kakao_workspace with action \"show\" to bring it to their screen, "
    "then read with read_mode 'complete'."
)


def _read(room_name, read_mode, max_messages, since=None):
    if os.environ.get(workspace.BACKEND) and (read_mode or os.environ.get('KAKAO_QT_READ_MODE')) == 'complete':
        # This process is the helper on the workspace. Said before the room is opened: nothing is tried there.
        raise delivery.DeliveryError("needs_users_screen", NEEDS_SCREEN)
    if since and not _qt():
        raise delivery.DeliveryError("unsupported_client", "Reading by date needs the new (Qt) KakaoTalk for PC")
    with operation():
        delivery.resolve(room_name)
        result = controller.read_chat_messages(room_name, read_mode, max_messages, **({"since": since} if since else {}))
    if not result["success"]:
        raise delivery.DeliveryError(result.get("code", "read_failed"), result["error"])
    return result.get("parsed") or parser.parse_chat_text(result["raw_text"])


def _day(text):
    try:
        return saving.day(text)
    except ValueError as error:
        raise delivery.DeliveryError("invalid_argument", str(error)) from None


def _messages(room_name, max_messages, sender, contains, read_mode, date):
    """The room's newest messages, or with date every message of that day, oldest first."""
    day = _day(date)
    parsed = _read(room_name, read_mode, max_messages, day)
    if "ocr_lines" in parsed:
        return parsed, None
    messages = parser.enrich_messages(parsed["messages"])
    if day:
        messages = [m for m in messages if parser.date_to_iso(m.get("date")) == day]
    messages = parser.filter_messages(messages, sender, contains)
    if max_messages is not None:
        messages = messages[-max_messages:]
    return parsed, messages


@tool
def kakao_read_messages(room_name: str, max_messages: Optional[int] = None, sender: Optional[str] = None,
                        contains: Optional[str] = None, read_mode: Optional[ReadMode] = None,
                        date: Optional[str] = None) -> Dict:
    """Read the newest messages of a chat room, oldest first. The room is opened if needed.
    Without max_messages it returns what the room shows now (about 10 messages, under a second).
    With max_messages it pages up through the room until that many are loaded (about 4 s per 100).
    With date it returns that day's messages (pages up to the day's first message).
    Each message has sender (null for my own messages), time, date, text and is_photo / is_file flags;
    a bundle of photos sent together is one message with photo_count. date is null for messages above
    the first date line reached: pass date to get one day's messages exactly.
    read_mode 'background' (default) does not use the keyboard or clipboard. 'complete' copies the whole
    loaded conversation through the clipboard: one fast step for long histories, but the room comes to
    the front for a moment. 'complete' cannot be done while KakaoTalk is on the workspace (code
    "needs_users_screen"): read in the background there, or bring KakaoTalk to the user's screen first
    with kakao_workspace "show".

    Args:
        room_name: Exact chat room title.
        max_messages: How many of the newest messages to return.
        sender: Only messages from this sender.
        contains: Only messages containing this text.
        date: Only this day's messages: YYYY-MM-DD, 'today' or 'yesterday'.
    """
    if max_messages is not None and max_messages < 1:
        return {"error": "max_messages must be positive", "code": "invalid_argument"}
    parsed, messages = _messages(room_name, max_messages, sender, contains, read_mode, date)
    if messages is None:
        lines = [line for line in parsed["ocr_lines"] if not contains or contains.casefold() in line.casefold()]
        return {"message": "Screen text only; senders are unknown", "room_name": room_name,
                "ocr_lines": lines[-max_messages:] if max_messages else lines, "partial": True}
    result = {"message": f"Read {len(messages)} message(s) from '{room_name}'", "room_name": room_name,
              "messages": messages, "read_method": parsed.get("read_method", "clipboard")}
    if parsed.get("notices"):
        result["notices"] = parsed["notices"]
    return result


@tool
def kakao_save_messages(room_name: str, output_dir: Optional[str] = None, max_messages: Optional[int] = None,
                        date: Optional[str] = None) -> Dict:
    """Save a chat room's messages to a text file and return its path. Reads like kakao_read_messages:
    the newest max_messages (default 100), or with date every message of that day.

    Args:
        room_name: Exact chat room title.
        output_dir: Folder to write into. Default: Documents/KakaoMCP_Messages.
        date: YYYY-MM-DD, 'today' or 'yesterday'.
    """
    if max_messages is not None and max_messages < 1:
        return {"error": "max_messages must be positive", "code": "invalid_argument"}
    if max_messages is None and not date:
        max_messages = 100
    parsed, messages = _messages(room_name, max_messages, None, None, None, date)
    if messages is None:
        return {"error": "This KakaoTalk shows screen text only; messages cannot be saved", "code": "unsupported_client"}
    folder = Path(output_dir or config.DEFAULT_MESSAGE_OUTPUT_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    label = _day(date) or time.strftime("%Y%m%d-%H%M%S")
    path = folder / f"{saving.safe_name(room_name)}_{label}.txt"
    path.write_text(saving.transcript(room_name, messages), encoding="utf-8-sig")
    return {"message": f"Saved {len(messages)} message(s) from '{room_name}'", "path": str(path),
            "count": len(messages), "first": messages[0].get("timestamp") if messages else None,
            "last": messages[-1].get("timestamp") if messages else None}


@tool
def kakao_extract_links(room_name: str, max_messages: Optional[int] = None, unique: bool = True,
                        contains: Optional[str] = None, read_mode: Optional[ReadMode] = None) -> Dict:
    """Collect the URLs in a chat room's newest messages, with sender and time.
    Reads like kakao_read_messages: the messages shown now, or the newest max_messages.

    Args:
        room_name: Exact chat room title.
        contains: Only URLs containing this text.
    """
    if max_messages is not None and max_messages < 1:
        return {"error": "max_messages must be positive", "code": "invalid_argument"}
    parsed = _read(room_name, read_mode, max_messages)
    if "ocr_lines" in parsed:
        found = parser.find_urls("\n".join(parsed["ocr_lines"]))
        links = [{"url": url} for url in (dict.fromkeys(found) if unique else found)]
    else:
        links = parser.extract_urls_from_messages(parser.enrich_messages(parsed["messages"]), unique=unique)
    if contains:
        links = [row for row in links if contains.casefold() in row["url"].casefold()]
    return {"message": f"Found {len(links)} URL(s) in '{room_name}'", "links": links}


def _save(room_name, output_dir, kinds, default_dir, *, limit, date, skip, time_limit_sec, layout, keep_names,
          row_limit=0):
    """Run the worker's save walk and tidy what it saved. Returns (rows, paths, facts)."""
    return _walk(room_name, output_dir, kinds, default_dir, limit=limit, date=date, skip=skip,
                 time_limit_sec=time_limit_sec, layout=layout, keep_names=keep_names, row_limit=row_limit)[:3]


def _walk(room_name, output_dir, kinds, default_dir, *, limit, date, skip, time_limit_sec, layout, keep_names,
          row_limit=0, seen=None):
    """The save walk itself. Returns (rows, paths, facts, what the worker answered)."""
    qt = _qt()
    if not qt:
        raise delivery.DeliveryError("unsupported_client", "Saving from a room needs the new (Qt) KakaoTalk for PC")
    day = _day(date)
    folder = Path(output_dir) if output_dir else Path(default_dir) / saving.safe_name(room_name)
    folder.mkdir(parents=True, exist_ok=True)
    budget = max(20, min(int(time_limit_sec), 900))
    with operation():
        delivery.resolve(room_name)
        data = qt.save_media(room_name, str(folder), kinds, limit=limit, row_limit=row_limit, date=day, skip=skip,
                             budget_sec=budget)
    rows, paths, duplicates = saving.collect(data.get("posts", []), folder, layout=layout, keep_names=keep_names,
                                             seen=seen)
    facts = {"output_dir": str(folder), "elapsed_sec": round(data.get("elapsed_ms", 0) / 1000, 1)}
    if day:
        facts["date"] = day
        facts["complete"] = bool(data.get("complete"))
        if not facts["complete"]:
            # The day is walked in order, so a later call can pass over what this one handled.
            facts["next_skip_posts"] = skip + int(data.get("handled", 0))
    if data.get("stopped") and data["stopped"] != "limit":
        facts["stopped"] = data["stopped"]
    if data.get("unmatched_scrolls"):
        facts["warning"] = "The room jumped while scrolling; compare the saved count with the room"
        if day:
            facts["complete"] = False
    if duplicates:
        facts["duplicates_removed"] = duplicates
    return rows, paths, facts, data


_DONE = ("saved", "partial", "other_date")  # a message with one of these is not looked at again


def _mark(post):
    """What tells one message of a day from another without opening it."""
    return [post.get("kind"), post.get("time"), int(post.get("count") or 0)]


def _save_new(room_name, output_dir, kinds, default_dir, *, limit, date, time_limit_sec, layout, keep_names):
    """Save what came since the last such call into the same folder, day by day up to today.
    Returns (rows, paths, facts). The folder remembers, for every day, how many messages are done."""
    folder = Path(output_dir) if output_dir else Path(default_dir) / saving.safe_name(room_name)
    today, only = saving.today(), _day(date)
    known = saving.load_progress(folder, room_name)
    if only:
        days = [only]
    else:
        last = max(known, default=None)
        fresh = saving.span(last, today)[1:] if last and last < today else []
        days = sorted({day for day, entry in known.items() if not entry.get("closed") and day <= today}
                      | set(fresh) | {today})
    rows, paths, summary, notes = [], [], [], []
    facts = {"output_dir": str(folder), "new_only": True, "complete": True, "elapsed_sec": 0.0}
    for index, day in enumerate(days):
        if index and (time_limit_sec - facts["elapsed_sec"] < 20 or (limit and len(paths) >= limit)):
            facts.update(complete=False, days_left=days[index:])
            break
        entry = known.get(day) or {}
        seen = set(entry.get("seen") or [])
        done, last = int(entry.get("done") or 0), entry.get("last")
        new_rows, new_paths, counted, finished = [], [], 0, True
        for start in ([done, 0] if done else [0]):
            day_rows, day_paths, day_facts, data = _walk(
                room_name, str(folder), kinds, default_dir, limit=max(0, limit - len(paths)) if limit else 0,
                date=day, skip=start, time_limit_sec=max(20, time_limit_sec - facts["elapsed_sec"]),
                layout=layout, keep_names=keep_names, seen=seen)
            new_rows += day_rows
            new_paths += day_paths
            facts["elapsed_sec"] = round(facts["elapsed_sec"] + day_facts["elapsed_sec"], 1)
            for key in ("stopped", "warning"):
                if day_facts.get(key):
                    facts[key] = day_facts[key]
            if day_facts.get("duplicates_removed"):
                facts["duplicates_removed"] = facts.get("duplicates_removed", 0) + day_facts["duplicates_removed"]
            mine = [post for post in data.get("posts", []) if post.get("kind") in kinds]
            counted = next((at for at, post in enumerate(mine) if post.get("status") not in _DONE), len(mine))
            finished = bool(day_facts.get("complete")) and counted == len(mine)
            passed = data.get("skipped")
            moved = start and passed is not None and (passed != start or data.get("skipped_last") is None
                                                      or _mark(data["skipped_last"]) != last)
            if not moved:
                done = start + counted
                last = _mark(mine[counted - 1]) if counted else (last if start else None)
                break
            # The messages passed over are not the ones saved last time (one was deleted, perhaps):
            # the day is walked again from its start, and what is already in the folder is dropped.
            notes.append(day)
        known[day] = {"done": done, "last": last, "closed": finished and day < today, "seen": sorted(seen)}
        saving.store_progress(folder, room_name, known)
        rows += new_rows
        paths += new_paths
        facts["complete"] = facts["complete"] and finished
        summary.append({"date": day, "new_messages": sum(bool(row["files"]) for row in new_rows),
                        "new_photos": len(new_paths), "complete": finished})
    facts["days"] = summary
    if only:
        facts["date"] = only
    if notes:
        facts["note"] = (f"{', '.join(notes)}: the messages saved last time were not where they were, so the day was "
                         "walked again from its start; photos already in the folder were not saved twice")
    return rows, paths, facts


@tool
def kakao_download_images(room_name: str, output_dir: Optional[str] = None, max_images: Optional[int] = None,
                          date: Optional[str] = None, layout: Layout = "flat", skip_posts: int = 0,
                          time_limit_sec: int = 90, new_only: bool = False) -> Dict:
    """Save photos from a chat room through KakaoTalk's own photo viewer (original files).
    Without date: the newest photos, newest first, until max_images (default 10) are saved.
    With date: every photo sent that day. A bundle of photos sent together is saved whole, about
    0.5 s per photo. Files are named <date>_<time>_<sender>_<n>; posts lists what each message held.
    A long day stops after time_limit_sec with complete=false: call again with
    skip_posts=next_skip_posts and the same output_dir to continue.
    new_only=true saves only what came since the last new_only call with the same room and output_dir
    (the folder keeps a small file that remembers where it stopped). The first call takes the day in
    date (default today); later calls without date go on from there, day by day up to today. When
    complete is false, call again the same way. Use it for a repeated job such as "every evening,
    save the day's site photos into date folders" (layout='folders').

    Args:
        room_name: Exact chat room title.
        output_dir: Folder to save into. Default: Documents/KakaoMCP_Images/<room>.
        max_images: Stop once this many photos are saved (a bundle is never split).
        date: YYYY-MM-DD, 'today' or 'yesterday'.
        layout: 'flat' puts every file in output_dir. 'folders' makes <date>/<time>_<sender>/ folders and
            writes a photo list (CSV) and a thumbnail page (HTML) into each day folder (index_files).
        new_only: Save only the photos that came since the last new_only call into this folder.
    """
    if max_images is not None and max_images < 1:
        return {"error": "max_images must be positive", "code": "invalid_argument"}
    if skip_posts < 0:
        return {"error": "skip_posts cannot be negative", "code": "invalid_argument"}
    if new_only and skip_posts:
        return {"error": "skip_posts is not used with new_only; the folder remembers where it stopped",
                "code": "invalid_argument"}
    if new_only:
        rows, paths, facts = _save_new(room_name, output_dir, ("photo", "bundle"), config.DEFAULT_IMAGE_OUTPUT_DIR,
                                       limit=max_images or 0, date=date, time_limit_sec=time_limit_sec,
                                       layout=layout, keep_names=False)
    else:
        limit = max_images if max_images is not None else (0 if date else 10)
        rows, paths, facts = _save(room_name, output_dir, ("photo", "bundle"), config.DEFAULT_IMAGE_OUTPUT_DIR,
                                   limit=limit, date=date, skip=skip_posts, time_limit_sec=time_limit_sec,
                                   layout=layout, keep_names=False)
    videos = sum(row.get("status") == "video_skipped" for row in rows)
    posts = [row for row in rows if row.get("status") not in ("video_skipped", "other_date")]
    problems = [row for row in posts if row.get("status") != "saved"]
    result = {"message": f"Saved {len(paths)} photo(s) from {sum(bool(row['files']) for row in posts)} message(s) "
                         f"to {facts['output_dir']}", **facts, "images": paths, "posts": posts}
    if layout == "folders" and paths:
        base = Path(facts["output_dir"])
        days = sorted({Path(path).relative_to(base).parts[0] for path in paths})
        result["index_files"] = [str(file) for day in days for file in saving.write_index(base / day)]
    if videos:
        result["videos_not_saved"] = videos
    if problems and not paths:
        result["error"] = problems[0].get("error") or f"Photos could not be saved ({problems[0].get('status')})"
    elif problems:
        result["warning"] = f"{len(problems)} message(s) were not saved completely; see posts"
    return result


@tool
def kakao_download_files(room_name: str, output_dir: Optional[str] = None, max_files: Optional[int] = None,
                         date: Optional[str] = None, skip_posts: int = 0, time_limit_sec: int = 90) -> Dict:
    """Save files (documents, archives ...) sent in a chat room, under their own names.
    Without date: the newest files, newest first, until max_files (default 5). With date: that day's files.
    A file already downloaded in KakaoTalk is copied from KakaoTalk's received-files folder; a file whose
    download period is over is reported as not_available.

    Args:
        room_name: Exact chat room title.
        output_dir: Folder to save into. Default: Documents/KakaoMCP_Files/<room>.
        date: YYYY-MM-DD, 'today' or 'yesterday'.
    """
    if max_files is not None and max_files < 1:
        return {"error": "max_files must be positive", "code": "invalid_argument"}
    if skip_posts < 0:
        return {"error": "skip_posts cannot be negative", "code": "invalid_argument"}
    rows, paths, facts = _save(room_name, output_dir, ("file",), config.DEFAULT_FILE_OUTPUT_DIR,
                               limit=0, row_limit=max_files if max_files is not None else (0 if date else 5),
                               date=date, skip=skip_posts, time_limit_sec=time_limit_sec,
                               layout="flat", keep_names=True)
    folder = Path(facts["output_dir"])
    files = []
    for row in rows:
        entry = {key: row[key] for key in ("date", "time", "sender", "file_name", "size") if row.get(key)}
        if row["files"]:
            entry.update(status="saved", path=str(folder / row["files"][0]))
        elif row.get("status") == "already_downloaded":
            source = saving.received_file(row.get("file_name"))
            if source:
                entry.update(status="saved", path=str(saving.copy_into(source, folder)), copied_from=str(source))
            elif row.get("outgoing"):
                entry.update(status="sent_from_this_pc", note="You sent this file; KakaoTalk keeps no separate copy")
            else:
                entry.update(status="already_downloaded",
                             note="Downloaded in KakaoTalk before, but not found in its received-files folder")
        else:
            entry.update(status=row.get("status") or "failed", **({"error": row["error"]} if row.get("error") else {}))
        files.append(entry)
    saved = [entry["path"] for entry in files if entry.get("path")]
    result = {"message": f"Saved {len(saved)} of {len(files)} file(s) to {facts['output_dir']}", **facts,
              "paths": saved, "files": files}
    failed = [entry for entry in files if entry["status"] == "failed"]
    if failed and not saved:
        result["error"] = failed[0].get("error") or "The file could not be saved"
    return result


# ---------------------------------------------------------------- sending

@tool
def kakao_send_message(room_name: str, message: str) -> Dict:
    """Send a text message to one chat room (exact room title or a friend's name). Sends once."""
    return delivery.deliver('text', [(room_name, message)])


@tool
def kakao_send_bulk(room_names: list[str], message: str, interval_sec: float = 0.3) -> Dict:
    """Send the same text message to several chat rooms, one after another.
    A room that cannot be opened is reported as 'not_sent' and the remaining rooms still get the message."""
    return delivery.deliver('text', [(room, message) for room in room_names], interval=max(0.0, interval_sec))


@tool
def kakao_send_file(room_name: str, file_paths: list[str]) -> Dict:
    """Send files of any type to a chat room by absolute path (about 2 s per file)."""
    return delivery.deliver('file', [(room_name, path) for path in file_paths])


@tool
def kakao_send_image(room_name: str, image_paths: list[str]) -> Dict:
    """Send photos (jpg, png, gif, bmp, webp) to a chat room by absolute path so they show as pictures."""
    return delivery.deliver('image', [(room_name, path) for path in image_paths])


@tool
def kakao_send_mention(room_name: str, mention_name: str, message: str) -> Dict:
    """Send a message that mentions (@) one member of a group chat. mention_name is the member's exact name
    as the room's mention list shows it (your own name works too). The room stays behind the program in use;
    only a message with an emoji or '@' in it is pasted, which brings the room to the front for a moment.
    Codes: member_not_found, member_ambiguous (two members of that name); nothing is sent then."""
    return delivery.deliver('mention', [(room_name, message)], mention=mention_name)


# ---------------------------------------------------------------- keyword monitor

@tool
def kakao_start_monitor(room_name: str, keywords: list[str], poll_interval_sec: float = 5.0) -> Dict:
    """Watch a chat room for new messages containing any of the keywords ("*" matches every new message).
    The room window must stay open. Collect matches with kakao_get_monitor_events.

    Args:
        room_name: Exact chat room title.
        keywords: Words to watch for (case-insensitive).
        poll_interval_sec: Seconds between checks (minimum 3).
    """
    if not keywords:
        return {"error": "keywords cannot be empty", "code": "invalid_argument"}
    with operation():
        delivery.resolve(room_name)
    result = controller._chat_monitor.start(room_name, keywords, poll_interval_sec, None)
    if not result["success"]:
        return {"error": result["error"]}
    return {"message": result["message"], "baseline_ready": result["baseline_ready"]}


@tool
def kakao_stop_monitor(room_name: Optional[str] = None) -> Dict:
    """Stop watching one chat room, or every watched room when room_name is omitted."""
    monitor = controller._chat_monitor
    result = monitor.stop(room_name) if room_name is not None else monitor.stop()
    if not result["success"]:
        return {"error": result["error"]}
    return {"message": result["message"], **({"stopped_rooms": result["stopped_rooms"]}
                                             if "stopped_rooms" in result else {})}


@tool
async def kakao_get_monitor_events(wait_sec: float = 0, room_name: Optional[str] = None) -> Dict:
    """Return keyword matches found since the last call, for one room or all watched rooms.
    Each event has the keyword, the matching message and the last 10 messages for context.
    wait_sec (up to 45) waits for a new event instead of returning at once."""
    monitor = controller._chat_monitor
    arguments = (wait_sec,) if room_name is None else (wait_sec, room_name)
    events = await asyncio.to_thread(monitor.get_events, *arguments) if wait_sec > 0 else monitor.get_events(*arguments)
    status = monitor.status() if room_name is None else monitor.status(room_name)
    running = monitor.is_running if room_name is None else bool(status.get("monitoring"))
    return {"monitoring": running, "event_count": len(events), "events": events, "status": status}


def workspace_command(words):
    """python -m kakao_mcp --workspace <verb>: what the shortcuts, the installer and the uninstaller run.
    toggle | hide | show | status   move KakaoTalk, the way the button does (asks before typed text is lost)
    settings                        the settings window
    use hidden | use normal         the setting, without a window (the installer)
    resume                          the button again, when KakaoTalk is hidden (the installer, after an update)
    leave                           KakaoTalk back to the screen and the button closed (the uninstaller)"""
    verb = (words[:1] or ["status"])[0]
    if verb == "settings":
        from . import tray
        return 0 if tray.settings_window() else 1
    if verb == "resume":
        if workspace.place() == "workspace":
            workspace._show_button()
        return 0
    if verb == "use":
        if words[1:] not in (["hidden"], ["normal"]):
            return 2
        workspace.save_settings(screen=words[1])
        return 0
    report = workspace.leave() if verb == "leave" else workspace.button(verb)
    if sys.stdout is not None:
        print(json.dumps(report, ensure_ascii=True))
    return 1 if "error" in report else 0


def main():
    if sys.stderr is None:
        # Started without a console and without an error pipe: give the logging somewhere to go.
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if sys.argv[1:] == ["--version"]:
        print(__version__)
        return
    if sys.argv[1:2] and sys.argv[1] in ("--clients", "--connect", "--disconnect", "--guide"):
        from . import clients
        raise SystemExit(clients.main(sys.argv[1:]))
    if sys.argv[1:] == ["--diagnose"]:
        report = kakao_health_check()
        print(json.dumps(report, indent=2, ensure_ascii=True))
        raise SystemExit(0 if report.get("running") else 1)
    if sys.argv[1:] == ["--tray"]:
        # The button next to the clock: where KakaoTalk is, hide and take out, settings, notices.
        from . import tray
        tray.main()
        return
    if sys.argv[1:2] == ["--view"]:
        from . import view
        view.main(sys.argv[2:])
        return
    if sys.argv[1:2] == ["--workspace"]:
        raise SystemExit(workspace_command(sys.argv[2:]))
    app.run(transport="stdio")


if __name__ == "__main__":
    main()
