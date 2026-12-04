"""End-to-end timing through Hermes: each instruction is one fresh `hermes chat` run that answers and exits.

    python dev/hermes_time.py --out <new folder> [--only 2,5] [--assets <folder with a png>]

Only the 'kakaotalkui' MCP server is offered to the model (-t kakaotalkui). Messages are sent to the self chat only.
Printed per instruction: seconds for start-up, the model and each tool call, and a short masked answer.
Room names come from dev/private (dev/rooms.py); the full event streams go to dev/private/hermes-<n>.jsonl.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = ROOT / 'dev' / 'private'
sys.path.insert(0, str(ROOT / 'dev'))
import rooms  # noqa: E402

NAMES = rooms.aliases()
DROP = ('HERMES_SESSION_', 'HERMES_CRON_SESSION', 'HERMES_UI_SESSION_ID', 'HERMES_GATEWAY_DETACHED', 'HERMES_QUIET',
        'HERMES_AGENT', 'HERMES_TURN_LEASE_TIMEOUT')


def instructions(out, assets):
    stamp = time.strftime('%H:%M')
    photo = next(iter(sorted(Path(assets).glob('*.png'))), None) if assets else None
    rows = [
        ('상태 확인', '카카오톡 상태를 확인해서 카카오톡 버전만 한 줄로 알려줘.'),
        ('이름으로 찾기', "카카오톡에서 '@R2' 이름으로 대화방과 친구를 찾아서 결과가 몇 건인지 숫자만 알려줘."),
        ('최근 대화 30개 읽기', "카카오톡 '@R4' 방의 최근 대화 30개를 읽고, 읽은 개수와 가장 마지막 메시지의 시각만 알려줘. 대화 내용은 답에 쓰지 마."),
        ('하루치 읽기', "카카오톡 '@WORK' 방에 2026-12-02에 사진이 모두 몇 장 올라왔는지 숫자만 알려줘."),
        ('참가자', "카카오톡 '@WORK' 방 참가자가 몇 명인지 숫자만 알려줘."),
        ('하루치 사진 저장·정리', f"카카오톡 '@WORK' 방에 2026-12-02에 올라온 사진을 전부 '{out / 'photos'}' 폴더에 저장하고 "
                          "보낸 사람·시각별 폴더로 정리해줘. 저장한 장수와 끝까지 받았는지만 알려줘."),
        ('파일 저장', f"카카오톡 '@R4' 방에 올라온 파일 중 받을 수 있는 가장 최근 것 1개를 '{out / 'files'}' 폴더에 저장해줘. 저장된 개수만 알려줘."),
        ('글 보내기 (나와의 채팅)', f"카카오톡 '@SELF' 방(나와의 채팅)에 '[MCP 테스트] Hermes 지시 시험 {stamp}' 라고 한 번만 보내줘. 보냈는지만 알려줘."),
    ]
    if photo:
        rows.append(('사진 보내기 (나와의 채팅)', f"카카오톡 '@SELF' 방(나와의 채팅)에 '{photo}' 사진을 한 번만 보내줘. 보냈는지만 알려줘."))
    return rows


def run(index, prompt, hermes, env, work):
    query = work / f'q{index}.txt'
    query.write_text(rooms.substitute(prompt, NAMES), encoding='utf-8')
    started = time.perf_counter()
    done = subprocess.run([hermes, 'chat', '-Q', '--format', 'stream-json', '--max-turns', '12', '-t', 'kakaotalkui',
                           '--query-file', str(query)], cwd=str(work), env=env, capture_output=True, timeout=480)
    wall = time.perf_counter() - started
    query.unlink()
    (PRIVATE / f'hermes-{index}.jsonl').write_bytes(done.stdout)
    events = []
    for line in done.stdout.decode('utf-8', 'replace').split('\n'):  # not splitlines(): names can hold U+2028
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
    result = next((event for event in reversed(events) if event.get('type') == 'result'), {})
    tools = [(event['name'].replace('mcp__kakaotalkui__kakao_', ''), event.get('duration_ms', 0) / 1000, bool(event.get('is_error')))
             for event in events if event.get('type') == 'tool_result']
    inside = result.get('duration_ms', 0) / 1000
    return {'wall': wall, 'inside': inside, 'tools': tools, 'exit': done.returncode,
            'tokens': result.get('tokens', {}), 'answer': result.get('text', '')}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--assets')
    parser.add_argument('--only', default='')
    options = parser.parse_args()
    out = options.out.resolve()
    work = out / 'work'
    work.mkdir(parents=True, exist_ok=True)
    hermes = shutil.which('hermes')
    env = {key: value for key, value in os.environ.items() if not key.startswith(DROP)}
    env.pop('PYTHONPATH', None)
    only = {int(part) for part in options.only.split(',') if part}
    rows = []
    for index, (label, prompt) in enumerate(instructions(out, options.assets), 1):
        if only and index not in only:
            continue
        fact = run(index, prompt, hermes, env, work)
        kakao = sum(seconds for name, seconds, _ in fact['tools'] if name != 'tool_describe')
        other = sum(seconds for name, seconds, _ in fact['tools'] if name == 'tool_describe')
        model = fact['inside'] - kakao - other
        calls = ', '.join(f"{name} {seconds:.1f}s{' ERR' if failed else ''}" for name, seconds, failed in fact['tools']
                          if name != 'tool_describe')
        answer = ' '.join(rooms.mask(fact['answer'], NAMES).split())[:110]
        print(f"{index}. {label}: total {fact['wall']:.1f}s = start {fact['wall'] - fact['inside']:.1f} + model {model:.1f} "
              f"({len(fact['tools']) + 1} turns) + tools {kakao:.1f} | {calls} | exit {fact['exit']} | "
              f"tokens in {fact['tokens'].get('input')} out {fact['tokens'].get('output')}")
        print(f'     answer: {answer}')
        rows.append({'n': index, 'label': label, 'wall': round(fact['wall'], 1), 'start': round(fact['wall'] - fact['inside'], 1),
                     'model': round(model, 1), 'tools': round(kakao, 1), 'calls': fact['tools'], 'exit': fact['exit']})
    (out / 'hermes-time.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    photos = [path for path in (out / 'photos').rglob('*') if path.is_file() and path.suffix.lower() in ('.jpg', '.jpeg', '.png')]
    files = [path for path in (out / 'files').rglob('*') if path.is_file()] if (out / 'files').is_dir() else []
    lists = [path.name for path in (out / 'photos').rglob('*') if path.suffix.lower() in ('.csv', '.html')]
    print(f'on disk: photos {len(photos)}, list files {len(lists)}, saved files {len(files)}')


if __name__ == '__main__':
    main()
