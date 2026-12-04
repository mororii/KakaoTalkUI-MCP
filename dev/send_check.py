"""Real sending check over a real MCP connection (stdio).

    python dev/send_check.py --server "<...>\\pythonw.exe" --assets <folder with photo.png and a .txt>
                             [--real "text"]    also: one bulk message to the four people, one photo and one
                                                file to the first of them

Without --real only the self chat is written to. Nothing is sent twice: an 'unconfirmed' result is
reported and left alone. Printed: statuses, counts and times; names and message text are masked.
Full results go to dev/private/send-<n>-<tool>.json.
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
from run import brief  # noqa: E402

NAMES = rooms.aliases()
PEOPLE = ['R1', 'R2', 'R3', 'R4']


async def run(options):
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    assets = Path(options.assets)
    photo = next(iter(sorted(assets.glob('*.png'))))
    document = next(iter(sorted(assets.glob('*.txt'))))
    failures, index, total = 0, 0, 0.0
    stamp = time.strftime('%m/%d %H:%M:%S')
    async with stdio_client(StdioServerParameters(command=options.server, args=['-m', 'kakao_mcp'], env=env)) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()

            async def call(name, note='', **kwargs):
                nonlocal index, total
                index += 1
                begin = time.perf_counter()
                result = await session.call_tool(name, rooms.substitute(kwargs, NAMES))
                seconds = time.perf_counter() - begin
                total += seconds
                data = result.structuredContent or json.loads(result.content[0].text)
                (PRIVATE / f'send-{index}-{name}.json').write_text(
                    json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
                shown = brief(data)
                for key in ('results', 'rooms', 'friends', 'chats', 'events', 'messages'):
                    if isinstance(data.get(key), list):
                        shown[key] = len(data[key])
                if name.startswith('kakao_send'):
                    shown['results'] = [{k: row.get(k) for k in ('status', 'code', 'confirmation') if row.get(k)}
                                        for row in data.get('results', [])]
                shown.pop('status', None)
                arguments = rooms.mask(json.dumps({k: v for k, v in kwargs.items() if k not in ('message', 'image_paths', 'file_paths')},
                                                  ensure_ascii=False), NAMES)
                print(f"{'ERR ' if result.isError else '    '}{seconds:6.2f}s {name} {arguments[:70]} {note} -> "
                      f"{rooms.mask(json.dumps(shown, ensure_ascii=False, default=str), NAMES)[:330]}")
                return data

            def check(ok, text):
                nonlocal failures
                failures += not ok
                print(f"{'ok  ' if ok else 'FAIL'}         {text}")

            async def shows(room, text):
                last = await call('kakao_read_messages', 'after sending', room_name=room)
                return sum(1 for m in last.get('messages', []) if m.get('outgoing') and m.get('text') == text)

            before = (await call('kakao_list_open_rooms')).get('rooms', [])

            # The self chat: text, photo, file, and the keyword monitor.
            own = f'[MCP 테스트] 나와의 채팅 보내기 시험 ({stamp})'
            sent = await call('kakao_send_message', room_name='@SELF', message=own)
            check(sent.get('sent_count') == 1, 'self chat: text sent')
            check(await shows('@SELF', own) == 1, 'self chat: the text shows once')
            sent = await call('kakao_send_image', room_name='@SELF', image_paths=[str(photo)])
            check(sent.get('sent_count') == 1, 'self chat: photo sent')
            sent = await call('kakao_send_file', room_name='@SELF', file_paths=[str(document)])
            check(sent.get('sent_count') == 1, 'self chat: file sent')
            word = 'MCP감시' + time.strftime('%H%M%S')
            started = await call('kakao_start_monitor', room_name='@SELF', keywords=[word], poll_interval_sec=3)
            check('error' not in started, 'monitor started')
            await asyncio.sleep(4)
            await call('kakao_send_message', room_name='@SELF', message=f'[MCP 테스트] {word} 낱말 지켜보기 시험')
            events = await call('kakao_get_monitor_events', wait_sec=20, room_name='@SELF')
            check(events.get('event_count', 0) >= 1, f"monitor saw the keyword ({events.get('event_count')} event)")
            stopped = await call('kakao_stop_monitor', room_name='@SELF')
            check('error' not in stopped, 'monitor stopped')
            if failures:
                print('self chat failed: nothing is sent to other people')
                return failures

            if options.real:
                text = f'{options.real} ({stamp[:11]})'
                targets = ['@R1', '@R2', '@R4 zz9', '@R3', '@R4']
                sent = await call('kakao_send_bulk', room_names=targets, message=text)
                rows = sent.get('results', [])
                check(sent.get('sent_count') == 4, f"bulk: sent to {sent.get('sent_count')} of the 4 people")
                check(len(rows) == 5 and rows[2].get('status') == 'not_sent' and rows[2].get('code') == 'room_not_found',
                      'bulk: the wrong name is not_sent (room_not_found) and the rooms after it still got the message')
                for alias, row in zip(['R1', 'R2', None, 'R3', 'R4'], rows):
                    if alias and row.get('status') in ('sent', 'unconfirmed'):
                        count = await shows('@' + alias, text)
                        check(count == 1, f'<{alias}> {row.get("status")}: the room shows the message {count} time(s)')
                sent = await call('kakao_send_image', room_name='@R1', image_paths=[str(photo)])
                check(sent.get('sent_count') == 1, '<R1> photo sent')
                sent = await call('kakao_send_file', room_name='@R1', file_paths=[str(document)])
                check(sent.get('sent_count') == 1, '<R1> file sent')

            if not options.no_lists:
                friends = await call('kakao_list_friends')
                check(len(friends.get('friends', [])) > 100, f"friends listed: {len(friends.get('friends', []))}")
                chats = await call('kakao_list_chats', all_chats=True)
                check(len(chats.get('chats', [])) > 100 and not chats.get('partial'), f"all chats listed: {len(chats.get('chats', []))}")
            # close_room and open_room on one room, back to how it was.
            if options.real:
                closed = await call('kakao_close_room', room_name='@R2')
                during = (await call('kakao_list_open_rooms')).get('rooms', [])
                check('error' not in closed and len(during) == len(before) - 1, 'close_room closed one room window')
                await call('kakao_open_room', room_name='@R2')
            # Close the rooms this check opened; leave the ones that were open before.
            now = (await call('kakao_list_open_rooms')).get('rooms', [])
            opened = [room for room in now if room not in before]
            for room in opened:
                closed = await call('kakao_close_room', room_name=room)
                check('error' not in closed, 'closed a room this check opened')
            after = (await call('kakao_list_open_rooms')).get('rooms', [])
            check(sorted(after) == sorted(before), f'open rooms as before ({len(before)})')
    print(f'calls {index}, failures {failures}, tool time {total:.1f}s')
    return failures


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--server', required=True)
    parser.add_argument('--assets', required=True)
    parser.add_argument('--real', default='')
    parser.add_argument('--no-lists', action='store_true')
    raise SystemExit(1 if asyncio.run(run(parser.parse_args())) else 0)
