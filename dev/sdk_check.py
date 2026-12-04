"""실제 MCP 연결(stdio)로 서버를 띄워 도구를 차례로 불러 보고, 걸린 시간과 결과 요약만 출력한다.

사용:
  python dev/sdk_check.py --server "<python.exe>" [--pythonpath src] [--mode read|full]
    read : 보내지 않는 도구만 (목록·검색·읽기·방 열고 닫기)
    full : 나와의 채팅으로 글·파일·사진 보내기와 키워드 감시까지

나와의 채팅 방 이름은 dev/private/self_room.txt 에서 읽고, 이름·본문은 출력하지 않는다.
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
SELF = (PRIVATE / 'self_room.txt').read_text(encoding='utf-8').strip()


def brief(value, key=None):
    """Counts, statuses and lengths only."""
    if isinstance(value, dict):
        return {k: brief(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return {'count': len(value), 'first': brief(value[0], key) if value else None}
    if isinstance(value, str):
        shown = value.replace(SELF, '<SELF>')
        if key in {'status', 'code', 'confirmation', 'backend', 'mcp_version', 'kakaotalk_version', 'type', 'kind',
                   'read_method', 'time', 'date', 'error', 'message', 'warning', 'keyword'} or shown == '<SELF>':
            return shown[:160]
        return f'<str:{len(value)}>'
    return value


async def run(arguments):
    env = dict(os.environ)
    if arguments.pythonpath:
        env['PYTHONPATH'] = str(Path(arguments.pythonpath).resolve())
    else:
        env.pop('PYTHONPATH', None)
    server = StdioServerParameters(command=arguments.server, args=['-m', 'kakao_mcp'], env=env,
                                   cwd=arguments.cwd or None)
    rows, failures = [], 0
    started = time.perf_counter()
    async with stdio_client(server) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            print(f'connected in {time.perf_counter() - started:.2f}s, tools: {len(tools)}')
            print(' '.join(tool.name for tool in tools))

            async def call(name, expect_error=False, **kwargs):
                nonlocal failures
                begin = time.perf_counter()
                result = await session.call_tool(name, kwargs)
                seconds = time.perf_counter() - begin
                data = result.structuredContent or json.loads(result.content[0].text)
                ok = bool(result.isError) == expect_error
                failures += not ok
                rows.append((name, seconds, ok))
                text = json.dumps(brief(data), ensure_ascii=False)
                print(f"{'ok  ' if ok else 'FAIL'} {seconds:6.2f}s {name} {text[:230]}")
                return data

            await call('kakao_health_check')
            await call('kakao_close_room', room_name=SELF)
            await call('kakao_search', query=SELF)
            await call('kakao_open_room', room_name=SELF)
            await call('kakao_list_open_rooms')
            await call('kakao_read_messages', room_name=SELF)
            await call('kakao_read_messages', room_name=SELF, max_messages=40)
            await call('kakao_extract_links', room_name=SELF, max_messages=40)
            await call('kakao_list_chats', max_chats=20)
            await call('kakao_list_participants', room_name=SELF)
            if arguments.lists:
                await call('kakao_list_chats', all_chats=True)
                await call('kakao_list_chats', all_chats=True)  # second call comes from the 10-minute cache
                await call('kakao_list_friends')
            if arguments.mode == 'full':
                payload = PRIVATE / 'payload'
                stamp = time.strftime('%H%M%S')
                await call('kakao_close_room', room_name=SELF)
                await call('kakao_send_message', room_name=SELF, message=f'[MCP 설치 확인] 글 {stamp}')
                await call('kakao_send_file', room_name=SELF, file_paths=[str(payload / 'mcp-test-file-T12.txt')])
                await call('kakao_send_image', room_name=SELF, image_paths=[str(payload / 'mcp-test-image-T8.png')])
                await call('kakao_send_bulk', expect_error=True, room_names=['없는방-MCP-확인용-zz9', SELF],
                           message=f'[MCP 설치 확인] 여러 방 {stamp}')
                await call('kakao_start_monitor', room_name=SELF, keywords=['감시낱말'], poll_interval_sec=3)
                await asyncio.sleep(4)  # the first check only records what is already in the room
                await call('kakao_send_message', room_name=SELF, message=f'[MCP 설치 확인] 감시낱말 {stamp}')
                events = await call('kakao_get_monitor_events', wait_sec=12, room_name=SELF)
                if not events.get('event_count'):
                    failures += 1
                    print('FAIL monitor saw no event')
                await call('kakao_stop_monitor')
                out = PRIVATE / 'out-sdk'
                out.mkdir(exist_ok=True)
                await call('kakao_download_images', room_name=SELF, output_dir=str(out), max_images=1)
                await call('kakao_read_messages', room_name=SELF, read_mode='complete')
                # two calls at once: the second must wait its turn, not fail as busy
                both = await asyncio.gather(session.call_tool('kakao_read_messages', {'room_name': SELF}),
                                            session.call_tool('kakao_list_open_rooms', {}))
                parallel_ok = not any(result.isError for result in both)
                failures += not parallel_ok
                print(f"{'ok  ' if parallel_ok else 'FAIL'}         two calls at the same time")
    total = sum(seconds for _, seconds, _ in rows)
    print(f'calls {len(rows)}, failures {failures}, tool time {total:.1f}s')
    return failures


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--server', required=True, help='python.exe that runs the server')
    parser.add_argument('--pythonpath', default='')
    parser.add_argument('--cwd', default='')
    parser.add_argument('--mode', choices=['read', 'full'], default='read')
    parser.add_argument('--lists', action='store_true', help='also walk the whole chat and friend lists')
    sys.exit(1 if asyncio.run(run(parser.parse_args())) else 0)
