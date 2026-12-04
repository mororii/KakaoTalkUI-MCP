"""개발용: dev/ps.py 결과 JSON을 읽기 쉽게 한 줄씩 출력한다."""
import json
import sys

data = json.load(sys.stdin)
print('error', data.get('error'), '| ms', data.get('ms'), '| dispatched', data.get('dispatched'))
if data.get('where'):
    print(str(data['where'])[:500])
body = data.get('data') or {}
if not isinstance(body, dict):
    print(body)
    sys.exit()
for key, value in body.items():
    if isinstance(value, list) and value and isinstance(value[0], (dict, list)):
        print(key + ':')
        for row in value:
            print('  ', json.dumps(row, ensure_ascii=False))
    elif isinstance(value, list) and len(value) > 6:
        print(key + ':')
        for row in value:
            print('  ', row)
    else:
        print(key, json.dumps(value, ensure_ascii=False))
