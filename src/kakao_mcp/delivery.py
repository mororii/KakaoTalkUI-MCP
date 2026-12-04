"""Open the exact room and send. One call sends once; the result says what KakaoTalk showed afterwards."""
from dataclasses import dataclass
import math
import os
from pathlib import Path
import re
import time

from . import config, controller as legacy, qt_controller as qt
from .qt_bridge import bridge
from .ui_lock import operation


class DeliveryError(RuntimeError):
    def __init__(self, code, message, candidates=None):
        super().__init__(message)
        self.code = code
        self.candidates = candidates


def error_code(error):
    if getattr(error, 'code', None):
        return error.code
    text = str(error).lower()
    if 'multiple open rooms' in text or 'ambiguous' in text:
        return 'room_ambiguous'
    if 'existing draft' in text:
        return 'draft_exists'
    if 'found 0' in text or 'not found' in text:
        return 'not_found'
    if 'busy' in text:
        return 'busy'
    return 'operation_failed'


@dataclass(frozen=True)
class Room:
    name: str
    hwnd: int
    pid: int
    is_qt: bool

    def verify(self):
        impl = qt if self.is_qt else legacy
        if (impl.find_chat_window(self.name) != self.hwnd or
                legacy.win32process.GetWindowThreadProcessId(self.hwnd)[1] != self.pid):
            raise DeliveryError('room_changed', 'The room window changed')

    def arguments(self):
        return dict(room=self.name, hwnd=self.hwnd, process_id=self.pid, qt=self.is_qt)


def resolve(name):
    """Return the open window of the exact room, opening it through KakaoTalk's search when needed."""
    if not name.strip():
        raise DeliveryError('invalid_argument', 'An exact room name is required')
    impl = qt if qt.available() else legacy
    hwnd = impl.find_chat_window(name)
    if not hwnd:
        opened = impl.search_and_open_room(name)
        if not opened['success']:
            raise DeliveryError(opened.get('code', 'room_not_found'), opened['error'], opened.get('candidates'))
        hwnd = opened['hwnd']
    return Room(name, hwnd, legacy.win32process.GetWindowThreadProcessId(hwnd)[1], impl is qt)


def _submit(room, kind, value, mention):
    args = room.arguments()
    if room.is_qt:
        if kind in ('file', 'image'):
            # The room's own file button and the Windows file dialog do the work.
            extra = {'attach_kind': 'image'} if kind == 'image' else {}
            return bridge.request(dict(action='file', path=value, **extra, **args), 45)
        if kind == 'mention':
            return bridge.request(dict(action='mention', text=value, mention=mention, **args), 15)
        return bridge.request(dict(action='send', text=value, verify_bubble=True, **args), 15)
    if kind == 'file':
        return bridge.request(dict(action='file', path=value, **args), 22)
    if kind == 'image':
        return legacy.send_image_to_room(room.name, value, target=room)
    if kind == 'mention':
        return legacy.send_mention_message(room.name, mention, value, target=room)
    return legacy.send_message_to_room(room.name, value, target=room, replace_legacy_hint=True)


def _conversation(room, mode=None):
    """Old KakaoTalk client only: snapshot the room on each side of a submission."""
    from .parser import parse_chat_text
    result = legacy.read_chat_messages(room.name, mode or 'auto', target=room)
    if not result.get('success'):
        return None, mode
    parsed = result.get('parsed') or parse_chat_text(result['raw_text'])
    if parsed.get('room_name') not in (None, room.name):
        return None, mode
    rows = parsed['messages']
    mode = 'background' if result.get('parsed') else 'complete'
    if not rows and not (parsed.get('room_name') == room.name and parsed.get('member_count') is not None):
        return None, mode
    return [(row.get('sender'), row.get('time'), row.get('text'), bool(row.get('is_photo')),
             bool(row.get('is_file')), row.get('outgoing')) for row in rows], mode


def _new_bubble(before, after, kind, value, mention):
    if before is None or after is None or not after:
        return False
    # A shifted viewport may drop older rows. Require the previous tail to
    # overlap uniquely, so a scroll or a repeated old message is not proof.
    if after[:len(before)] == before:
        added = after[len(before):]
    else:
        anchor = before[-1]
        if before.count(anchor) != 1:
            return False
        try:
            overlap = after.index(anchor) + 1
        except ValueError:
            return False
        if overlap < 2 or before[-overlap:] != after[:overlap]:
            return False
        added = after[overlap:]
    expected = ('@' + mention + ' ' + value if kind == 'mention' else value).replace('\r\n', '\n').replace('\r', '\n')
    if len(added) != 1:
        return False
    _, _, body, photo, file, outgoing = added[0]
    if outgoing is False:
        return False
    if kind == 'image':
        return photo
    if kind == 'file':
        name = Path(value).name
        return file and (body == name or bool(re.match(rf'^파일:\s*{re.escape(name)}(?:\s+\([^)]+\))?$', body)))
    return not photo and not file and body == expected


def dispatch(room, kind, value, mention):
    """Send one item. Returns {'sent': True, 'confirmation': ...} or a failure dict."""
    if room.is_qt:
        # The worker sends and then looks for the new bubble itself.
        outcome = _submit(room, kind, value, mention)
        if outcome.get('sent') or outcome.get('success'):
            return {'sent': True, 'confirmation': outcome.get('confirmation', 'room_ui')}
        return outcome

    # Old KakaoTalk client: read the room before and after to see the new bubble.
    before, mode = None, None
    try:
        before, mode = _conversation(room)
    except Exception:
        before = None  # No baseline only means the result cannot say "new bubble seen".
    try:
        room.verify()
        legacy.find_chat_input(room.hwnd)
    except Exception as error:
        error.before_send = True
        raise
    outcome = _submit(room, kind, value, mention)
    if not (outcome.get('success') or outcome.get('sent')):
        return outcome
    if before is not None:
        deadline = time.monotonic() + (3.0 if mode == 'complete' else 2.0)
        attempts = 0
        while True:
            attempts += 1
            try:
                after, _ = _conversation(room, mode)
            except Exception:
                after = None
            if _new_bubble(before, after, kind, value, mention):
                return {'sent': True, 'confirmation': 'new_room_bubble'}
            if time.monotonic() >= deadline or (mode == 'complete' and attempts >= 4):
                break
            time.sleep(.35 if mode == 'complete' else .12)
    return {'success': False, 'status': 'unconfirmed', 'code': 'send_unconfirmed',
            'error': 'Submitted, but the new bubble was not seen. Look at the room before sending again.'}


def send_policy():
    """Optional limits the PC owner sets through environment variables. Nothing is limited by default."""
    def names(key):
        return [name.strip() for name in os.environ.get(key, '').replace('\n', ';').split(';') if name.strip()]

    raw = os.environ.get('KAKAO_MCP_MAX_BULK_ROOMS', '').strip()
    if raw and (not raw.isascii() or not raw.isdecimal() or int(raw) < 1):
        raise DeliveryError('invalid_policy', 'KAKAO_MCP_MAX_BULK_ROOMS must be a positive integer')
    return dict(read_only=os.environ.get('KAKAO_MCP_READ_ONLY', '').strip().lower() not in
                {'', '0', 'false', 'no', 'off'}, allowed_rooms=names('KAKAO_MCP_ALLOWED_ROOMS'),
                blocked_rooms=names('KAKAO_MCP_BLOCKED_ROOMS'), max_bulk_rooms=int(raw) if raw else None)


def _summary(rows):
    sent = sum(row['status'] == 'sent' for row in rows)
    result = dict(success=sent == len(rows), sent_count=sent, results=rows)
    if result['success']:
        result['message'] = f'Sent {sent} item(s)'
    else:
        failure = next(row for row in rows if row['status'] != 'sent')
        result.update(code=failure.get('code', 'not_attempted'),
                      error=f"Sent {sent} of {len(rows)}. First problem: {failure.get('error', 'not attempted')}")
    return result


def deliver(kind, entries, *, mention=None, interval=0):
    """Send every (room, content) entry in order and report each one.

    Item status: 'sent', 'not_sent' (nothing left this PC, safe to send again), 'unconfirmed'
    (KakaoTalk was told to send but the result was not seen; look at the room first) or
    'not_attempted'. A room is opened once. When an item fails, the rest of that room is
    skipped and the next room goes on. Nothing is retried.
    """
    if kind in {'image', 'file'}:
        entries = [(room, os.fspath(value)) for room, value in entries]
    if (not entries or any(not name.strip() or not value.strip() for name, value in entries)
            or (kind == 'mention' and not (mention or '').strip()) or not math.isfinite(interval)):
        raise DeliveryError('invalid_argument', 'Room name and content cannot be empty')
    if kind in {'image', 'file'}:
        files = [Path(value) for _, value in entries]
        if any(not p.is_absolute() for p in files):
            raise DeliveryError('invalid_argument', 'Use absolute attachment paths')
        if kind == 'image' and any(p.suffix.lower() not in config.SUPPORTED_IMAGE_EXTENSIONS for p in files):
            raise DeliveryError('invalid_argument', 'Not an image file; use kakao_send_file for other files')
        missing = [str(p) for p in files if not p.is_file()]
        if missing:
            raise DeliveryError('invalid_argument', f'Attachment file not found: {missing[0]}')
        entries = [(room, str(path.resolve())) for (room, _), path in zip(entries, files)]
    entries = list(dict.fromkeys(entries))  # the same content to the same room goes once per call
    rules = send_policy()
    rooms = list(dict.fromkeys(room for room, _ in entries))
    if rules['read_only'] or set(rooms).intersection(rules['blocked_rooms']) or (
            rules['allowed_rooms'] and set(rooms).difference(rules['allowed_rooms'])):
        raise DeliveryError('policy_denied', 'Sending to one or more requested rooms is disabled on this PC')
    if rules['max_bulk_rooms'] and len(rooms) > rules['max_bulk_rooms']:
        raise DeliveryError('policy_denied', 'More rooms than this PC allows in one call')

    rows = [dict(room=name, status='not_attempted') for name, _ in entries]
    if kind in {'image', 'file'}:
        for row, (_, value) in zip(rows, entries):
            row['file'] = Path(value).name
    opened, failed_rooms = {}, set()
    with operation():
        for index, ((name, value), row) in enumerate(zip(entries, rows)):
            if name in failed_rooms:
                continue
            dispatched = False
            try:
                if name not in opened:
                    opened[name] = resolve(name)
                dispatched = True
                outcome = dispatch(opened[name], kind, value, mention)
                if not (outcome.get('sent') or outcome.get('success')):
                    raise DeliveryError(outcome.get('code', 'send_unconfirmed'),
                                        outcome.get('error', 'Send not confirmed'))
                row.update(status='sent', confirmation=outcome.get('confirmation', 'room_ui'))
            except Exception as error:
                before_send = getattr(error, 'before_send', not dispatched)
                row.update(status='not_sent' if before_send else 'unconfirmed',
                           code=error_code(error), error=str(error))
                if getattr(error, 'candidates', None):
                    row['candidates'] = error.candidates
                failed_rooms.add(name)
                continue
            if interval and index + 1 < len(rows):
                time.sleep(interval)
    return _summary(rows)
