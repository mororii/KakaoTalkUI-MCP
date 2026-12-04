"""개발용: 목록 도구의 마지막 결과를 내용 없이 통계로만 보여 준다."""
import collections
import json
import sys
from pathlib import Path

PRIVATE = Path(__file__).resolve().parent / 'private'
tool, key = sys.argv[1], sys.argv[2]
data = json.loads((PRIVATE / f'last-{tool}.json').read_text(encoding='utf-8'))
rows = data.get(key, [])
print({k: data.get(k) for k in ('total', 'partial', 'read_method', 'cache_age_sec', 'error', 'code') if k in data})
field = 'raw_label' if rows and 'raw_label' in rows[0] else 'name'
raw = [row[field] for row in rows]
print('rows', len(raw), '| unique', len(set(raw)), '| empty', sum(not value for value in raw))
print('comma parts', collections.Counter(len(value.split(', ')) for value in raw).most_common(8))
for extra in ('section', 'kind'):
    if rows and extra in rows[0]:
        print(extra, collections.Counter(row.get(extra) for row in rows).most_common(8))
if field == 'raw_label':
    kinds = ('팀채팅', '그룹채팅', '나와의 채팅', '오픈채팅')
    print('prefix', collections.Counter(v.split(', ')[0] if v.split(', ')[0] in kinds else '-' for v in raw).most_common(6))
    print('unique title', len({row['title'] for row in rows}))
