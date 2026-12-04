"""Real-room check over a real MCP connection (stdio): every reading and saving tool on the rooms named in
dev/private/rooms.json, and - only when asked - one bulk message to the four people.

    python dev/real_check.py --server "<...>\\pythonw.exe" [--pythonpath src] --out <folder>
                             [--work-date 2026-12-02] [--send-bulk "text"] [--close]

Printed: statuses, counts, dates and times. Names and message text are masked (dev/rooms.py).
Full results go to dev/private/real-<n>-<tool>.json.
"""
import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = ROOT / 'dev' / 'private'
sys.path.insert(0, str(ROOT / 'dev'))
import rooms  # noqa: E402
from run import brief, message_stats  # noqa: E402

NAMES = rooms.aliases()
PEOPLE = ['R1', 'R2', 'R3', 'R4']


async def run(options):
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    if options.pythonpath:
        env['PYTHONPATH'] = str(Path(options.pythonpath).resolve())
    out = Path(options.out)
    rows, failures, index = [], 0, 0
    started = time.perf_counter()
    async with stdio_client(StdioServerParameters(command=options.server, args=['-m', 'kakao_mcp'], env=env)) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            print(f'connected in {time.perf_counter() - started:.2f}s, tools: {len(tools)}')

            async def call(name, note='', expect_error=False, **kwargs):
                nonlocal failures, index
                index += 1
                real = rooms.substitute(kwargs, NAMES)
                begin = time.perf_counter()
                result = await session.call_tool(name, real)
                seconds = time.perf_counter() - begin
                data = result.structuredContent or json.loads(result.content[0].text)
                (PRIVATE / f'real-{index}-{name}.json').write_text(
                    json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
                ok = bool(result.isError) == expect_error
                failures += not ok
                rows.append((name, seconds, ok))
                shown = brief(data)
                if isinstance(data.get('messages'), list):
                    shown['messages'] = message_stats(data['messages'])
                for key in ('posts', 'files', 'images', 'paths', 'participants', 'links', 'results', 'chats', 'index_files'):
                    if isinstance(data.get(key), list):
                        shown[key] = len(data[key])
                if name.startswith('kakao_send'):
                    shown['results'] = [brief(row) for row in data.get('results', [])]
                for key in ('output_dir', 'path'):
                    shown.pop(key, None)
                arguments = rooms.mask(json.dumps({k: v for k, v in kwargs.items() if k != 'output_dir'}, ensure_ascii=False), NAMES)
                print(f"{'ok  ' if ok else 'FAIL'} {seconds:6.2f}s {name} {arguments[:80]} {note} -> "
                      f"{json.dumps(shown, ensure_ascii=False, default=str)[:420]}")
                return data

            await call('kakao_health_check')
            for alias in PEOPLE + ['WORK']:
                await call('kakao_search', query='@' + alias)
            for alias in PEOPLE:
                room = '@' + alias
                await call('kakao_read_messages', room_name=room)
                await call('kakao_read_messages', room_name=room, max_messages=30)
                await call('kakao_extract_links', room_name=room, max_messages=30)
                await call('kakao_save_messages', room_name=room, max_messages=30, output_dir=str(out / 'messages'))
                await call('kakao_download_files', room_name=room, max_files=2, output_dir=str(out / f'files-{alias}'))
                await call('kakao_download_images', room_name=room, max_images=2, output_dir=str(out / f'photos-{alias}'))
                await call('kakao_list_participants', room_name=room)
            work = '@WORK'
            members = await call('kakao_list_participants', room_name=work)
            day = await call('kakao_read_messages', room_name=work, date=options.work_date)
            await call('kakao_save_messages', room_name=work, date=options.work_date, output_dir=str(out / 'messages'))
            target = {} if options.work_default else {'output_dir': str(out / 'work')}
            saved = await call('kakao_download_images', '(default folder)' if options.work_default else '', room_name=work,
                               date=options.work_date, layout='folders', **target)
            in_room = sum(m.get('photo_count') or 1 for m in day.get('messages', []) if m.get('is_photo'))
            agree = (saved.get('complete') is True and len(saved.get('images', [])) == in_room
                     and all(post.get('photo_count') == len(post.get('files', [])) for post in saved.get('posts', [])))
            failures += not agree
            print(f"{'ok  ' if agree else 'FAIL'}         {options.work_date}: photos the room shows {in_room}, saved "
                  f"{len(saved.get('images', []))} in {len(saved.get('posts', []))} messages, members {members.get('count')}")
            await call('kakao_list_chats', max_chats=20)
            await call('kakao_open_room', 'wrong name gives candidates', expect_error=True, room_name='@R4 zz9')
            if options.send_bulk:
                sent = await call('kakao_send_bulk', room_names=['@' + alias for alias in PEOPLE], message=options.send_bulk)
                for alias in PEOPLE:
                    last = await call('kakao_read_messages', 'after sending', room_name='@' + alias)
                    mine = [m for m in last.get('messages', []) if m.get('outgoing') and m.get('text') == options.send_bulk]
                    print(f"{'ok  ' if len(mine) == 1 else 'FAIL'}         <{alias}> shows the sent message {len(mine)} time(s)")
                    failures += len(mine) != 1
                failures += sent.get('sent_count') != len(PEOPLE)
            if options.close:
                for alias in PEOPLE + ['WORK']:
                    await call('kakao_close_room', room_name='@' + alias)
    total = sum(seconds for _, seconds, _ in rows)
    print(f'calls {len(rows)}, failures {failures}, tool time {total:.1f}s')
    return failures


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--server', required=True)
    parser.add_argument('--pythonpath', default='')
    parser.add_argument('--out', required=True)
    parser.add_argument('--work-date', default='2026-12-02')
    parser.add_argument('--work-default', action='store_true', help="save the work room's photos into the default folder")
    parser.add_argument('--send-bulk', default='')
    parser.add_argument('--close', action='store_true')
    sys.exit(1 if asyncio.run(run(parser.parse_args())) else 0)
