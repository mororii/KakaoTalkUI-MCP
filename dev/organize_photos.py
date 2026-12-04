"""dev: after kakao_download_images(layout='folders'), write a photo list (CSV) and a browsable page (HTML)
into the day's folder. This is what an AI client would do with the tool's result; it is not shipped.

    python dev/organize_photos.py <result.json>
"""
import csv
import html
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

result = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
base = Path(result['output_dir'])
day = result['date']
folder = base / day
stamp = re.compile(rb'(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})')


def taken(path):
    """Capture time from the photo's EXIF block, when KakaoTalk left one."""
    with open(path, 'rb') as handle:
        head = handle.read(131072)
    start = head.find(b'Exif\x00\x00')
    found = stamp.search(head, start) if start >= 0 else None
    return '{}-{}-{} {}:{}:{}'.format(*(part.decode() for part in found.groups())) if found else ''


rows, groups = [], OrderedDict()
for post in result['posts']:
    for relative in post.get('files', []):
        path = base / relative
        group = path.parent.name
        rows.append([post.get('date'), post.get('time'), post.get('sender'), group, path.name,
                     round(path.stat().st_size / 1024), taken(path)])
        groups.setdefault(group, []).append(path)

with open(folder / '사진목록.csv', 'w', encoding='utf-8-sig', newline='') as handle:
    writer = csv.writer(handle)
    writer.writerow(['게시일', '게시시각', '보낸이', '폴더', '파일명', '크기(KB)', '촬영일시(EXIF)'])
    writer.writerows(rows)

parts = ['<!doctype html><meta charset="utf-8"><title>{0} 사진모음</title>'.format(day),
         '<style>body{font-family:"Malgun Gothic",sans-serif;margin:16px}h2{margin:24px 0 8px;font-size:16px}'
         '.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:6px}'
         'img{width:100%;height:150px;object-fit:cover;border:1px solid #ccc}</style>',
         '<h1>{0} · {1}장</h1>'.format(html.escape(day), len(rows))]
for group, paths in groups.items():
    parts.append('<h2>{0} ({1}장)</h2><div class="g">'.format(html.escape(group), len(paths)))
    for path in paths:
        link = html.escape(f'{group}/{path.name}', quote=True)
        parts.append(f'<a href="{link}" target="_blank"><img loading="lazy" src="{link}" alt=""></a>')
    parts.append('</div>')
(folder / '사진모음.html').write_text('\n'.join(parts), encoding='utf-8')

print('folders', len(groups), 'photos', len(rows), 'with capture time', sum(bool(row[6]) for row in rows),
      'MB', round(sum(row[5] for row in rows) / 1024, 1))
for group, paths in groups.items():
    print(' ', re.sub(r'_.*', '_<sender>', group), len(paths))
