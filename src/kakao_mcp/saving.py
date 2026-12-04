"""Tidy up what KakaoTalk saved: move the files out of the worker's incoming folders, name them by
day, time and sender, and drop a copy that was saved twice."""
import csv
import hashlib
import html
import json
import os
import re
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from .parser import enrich_messages
from .winenv import documents_folder

_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
GROUP_MINUTES = 5
PHOTO_TYPES = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.heic', '.heif'}
LIST_NAME, GALLERY_NAME = '사진목록.csv', '사진모음.html'
PROGRESS_NAME = '.kakaotalkui-saved.json'


def safe_name(text, fallback='unknown'):
    """A sender or room name as a file name part."""
    cleaned = _UNSAFE.sub('_', (text or '').strip()).rstrip('. ')
    return cleaned[:40] or fallback


def today():
    return date.today().isoformat()


def span(first, last):
    """Every ISO day from first to last."""
    start, end = date.fromisoformat(first), date.fromisoformat(last)
    return [(start + timedelta(days=offset)).isoformat() for offset in range((end - start).days + 1)]


def load_progress(folder, room, what='photos'):
    """What earlier new_only calls saved from this room into this folder: {day: {'done', 'last', 'seen', 'closed'}}."""
    try:
        data = json.loads((Path(folder) / PROGRESS_NAME).read_text(encoding='utf-8'))
        days = data['rooms'][room][what]
        return days if isinstance(days, dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def store_progress(folder, room, days, what='photos'):
    path = Path(folder) / PROGRESS_NAME
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data.get('rooms'), dict):
            raise ValueError
    except (OSError, ValueError, AttributeError):
        data = {'version': 1, 'rooms': {}}
    data['rooms'].setdefault(room, {})[what] = days
    draft = path.with_name(path.name + '.new')
    draft.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(draft, path)


def day(text):
    """'2026-12-02', 'today' or 'yesterday' as an ISO date; None for no date."""
    if text is None or not str(text).strip():
        return None
    word = str(text).strip().lower()
    if word in ('today', '오늘'):
        return today()
    if word in ('yesterday', '어제'):
        return (date.today() - timedelta(days=1)).isoformat()
    try:
        return date.fromisoformat(word.replace('.', '-').replace('/', '-')).isoformat()
    except ValueError:
        raise ValueError("date must look like 2026-12-02 (or 'today', 'yesterday')") from None


def _clock(label):
    """'오후 4:50' -> '16:50'."""
    return enrich_messages([{'time': label}])[0].get('time_24h')


def _free(path):
    """path, or path with (2), (3) ... when that name is taken."""
    candidate, number = path, 1
    while candidate.exists():
        number += 1
        candidate = path.with_name(f'{path.stem} ({number}){path.suffix}')
    return candidate


def _digest(path):
    sha = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            sha.update(block)
    return sha.hexdigest()


def collect(posts, output_dir, *, layout='flat', keep_names=False, seen=None):
    """Move every saved file into output_dir and return (rows, paths, duplicates).

    posts come from the worker in the order they were saved. A row describes one post: date, time,
    sender, status and the files it now has. layout 'folders' puts the files under
    <date>/<HHMM>_<sender>/, one folder for posts the same sender made within a few minutes.
    keep_names keeps the file names KakaoTalk used (for files other than photos).
    seen is the set of messages already saved (it grows); a call that goes on from an earlier one passes its own.
    """
    output = Path(output_dir)
    posts = sorted(posts, key=lambda post: (post.get('date') or '', _clock(post.get('time')) or ''))
    seen = set() if seen is None else seen
    counters = {}
    rows, paths, duplicates = [], [], 0
    group = None  # (date, sender, last clock, folder name)
    for post in posts:
        clock = _clock(post.get('time'))
        sender = safe_name(post.get('sender'), 'me' if post.get('outgoing') else 'unknown')
        iso = post.get('date') or ''
        stem = '_'.join(part for part in (iso.replace('-', ''), (clock or '').replace(':', ''), sender) if part)
        sources = [path for path in map(Path, post.get('files') or []) if path.is_file()]
        if sources:
            # A message the walk saved twice comes back with the very same files. One photo that
            # a sender posted in two messages is kept in both.
            signature = hashlib.sha256(repr((iso, clock, sender, sorted(_digest(path) for path in sources)))
                                       .encode('utf-8')).hexdigest()[:24]
            if signature in seen:
                for path in sources:
                    path.unlink()
                duplicates += len(sources)
                continue
            seen.add(signature)
        folder = output
        if layout == 'folders':
            near = (group and group[0] == iso and group[1] == sender and clock and group[2] and
                    _minutes(clock) - _minutes(group[2]) <= GROUP_MINUTES)
            name = group[3] if near else '_'.join(part for part in ((clock or '').replace(':', ''), sender) if part)
            group = (iso, sender, clock, name)
            folder = output / (iso or 'undated') / name
        names = []
        for source in sources:
            folder.mkdir(parents=True, exist_ok=True)
            if keep_names:
                target = _free(folder / source.name)
            else:
                # Go on after the numbers an earlier call gave to photos of the same minute and sender.
                while True:
                    counters[stem] = counters.get(stem, 0) + 1
                    target = folder / f'{stem}_{counters[stem]:02d}{source.suffix.lower()}'
                    if not target.exists():
                        break
            shutil.move(str(source), str(target))
            names.append(str(target.relative_to(output)))
            paths.append(str(target))
        row = {key: post[key] for key in ('date', 'time', 'sender', 'outgoing', 'status', 'error', 'file_name', 'size')
               if post.get(key)}
        if post.get('kind') in ('photo', 'bundle'):
            row['photo_count'] = post.get('count') or len(names)
        row['files'] = names
        rows.append(row)
    for leftover in output.glob('.incoming-*'):
        try:
            leftover.rmdir()
        except OSError:
            pass
    return rows, paths, duplicates


def _minutes(clock):
    hours, minutes = clock.split(':')
    return int(hours) * 60 + int(minutes)


def received_file(name):
    """A file KakaoTalk already downloaded, looked up by name in its received-files folder."""
    if not name:
        return None
    documents = Path(documents_folder())
    found = [folder / name for folder in (documents / '카카오톡 받은 파일', documents / 'KakaoTalk Downloads')
             if (folder / name).is_file()]
    return max(found, key=lambda path: path.stat().st_mtime) if found else None


def copy_into(source, folder):
    folder.mkdir(parents=True, exist_ok=True)
    target = _free(folder / source.name)
    shutil.copy2(source, target)
    return target


def transcript(room_name, messages):
    """Messages as plain text, one line each, with a line for every new day."""
    lines = [f'{room_name} ({len(messages)} messages, saved {datetime.now():%Y-%m-%d %H:%M})', '']
    current = object()
    for message in messages:
        if message.get('date') != current:
            current = message.get('date')
            lines += ['', f'--- {current or "date unknown"} ---']
        sender = message.get('sender') or ('나' if message.get('outgoing') else '?')
        text = (message.get('text') or '').replace('\r\n', '\n').replace('\n', '\n    ')
        lines.append(f'[{message.get("time") or ""}] {sender}: {text}')
    return '\n'.join(lines) + '\n'


def taken(path):
    """When a JPEG was taken (EXIF DateTimeOriginal) as 'YYYY-MM-DD HH:MM:SS'; '' when it does not say.
    KakaoTalk removes this from photos that were not sent as originals."""
    try:
        with open(path, 'rb') as handle:
            head = handle.read(1 << 17)
        at = 2
        while head[:2] == b'\xff\xd8' and at + 4 <= len(head) and head[at] == 0xFF and head[at + 1] != 0xDA:
            size = int.from_bytes(head[at + 2:at + 4], 'big')
            if head[at + 1] == 0xE1 and head[at + 4:at + 10] == b'Exif\x00\x00':
                return _exif_time(head[at + 10:at + 2 + size])
            at += 2 + size
    except (OSError, IndexError, ValueError):
        pass
    return ''


def _exif_time(tiff):
    if tiff[:2] not in (b'II', b'MM'):
        return ''
    little = tiff[:2] == b'II'

    def number(at, size):
        return int.from_bytes(tiff[at:at + size], 'little' if little else 'big')

    def entries(at):
        return {number(at + 2 + 12 * index, 2): at + 2 + 12 * index for index in range(number(at, 2))}

    first = entries(number(4, 4))
    if 0x8769 not in first:
        return ''
    exif = entries(number(first[0x8769] + 8, 4))
    entry = exif.get(0x9003) or exif.get(0x9004)  # DateTimeOriginal, DateTimeDigitized
    if not entry:
        return ''
    count = number(entry + 4, 4)
    start = number(entry + 8, 4) if count > 4 else entry + 8
    text = tiff[start:start + count].split(b'\x00')[0].decode('ascii', 'replace').strip()
    found = re.fullmatch(r'(\d{4}):(\d{2}):(\d{2}) (\d{2}:\d{2}:\d{2})', text)
    return f'{found[1]}-{found[2]}-{found[3]} {found[4]}' if found else ''


def write_index(folder):
    """For a day folder made by collect(layout='folders'): write a photo list (CSV, one line per photo)
    and a page of thumbnails that open the originals. Both are rebuilt from what is on disk, so they
    also cover photos saved by earlier calls. Returns the two paths."""
    folder = Path(folder)
    rows, first, groups = [], {}, []
    for group in sorted(path for path in folder.iterdir() if path.is_dir()):
        photos = sorted(path for path in group.iterdir() if path.suffix.lower() in PHOTO_TYPES)
        if photos:
            groups.append((group.name, photos))
        for path in photos:
            stamp = re.fullmatch(r'\d{8}_(\d{2})(\d{2})_(.+)_\d+', path.stem)
            digest = _digest(path)
            rows.append([folder.name, f'{stamp[1]}:{stamp[2]}' if stamp else '',
                         stamp[3] if stamp else group.name.partition('_')[2], group.name, path.name,
                         round(path.stat().st_size / 1024), taken(path), first.get(digest, '')])
            first.setdefault(digest, f'{group.name}/{path.name}')
    listing, gallery = folder / LIST_NAME, folder / GALLERY_NAME
    with open(listing, 'w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['게시일', '게시시각', '보낸이', '폴더', '파일명', '크기(KB)', '촬영일시(EXIF)',
                         '같은 사진(먼저 나온 파일)'])
        writer.writerows(rows)
    parts = [f'<!doctype html><meta charset="utf-8"><title>{html.escape(folder.name)} 사진모음</title>',
             '<style>body{font-family:"Malgun Gothic",sans-serif;margin:16px}h2{margin:24px 0 8px;font-size:16px}'
             '.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:6px}'
             'img{width:100%;height:150px;object-fit:cover;border:1px solid #ccc}</style>',
             f'<h1>{html.escape(folder.name)} · {len(rows)}장</h1>']
    for name, photos in groups:
        parts.append(f'<h2>{html.escape(name)} ({len(photos)}장)</h2><div class="g">')
        for path in photos:
            link = quote(f'{name}/{path.name}')
            parts.append(f'<a href="{link}" target="_blank"><img loading="lazy" src="{link}" alt=""></a>')
        parts.append('</div>')
    gallery.write_text('\n'.join(parts) + '\n', encoding='utf-8')
    return listing, gallery
