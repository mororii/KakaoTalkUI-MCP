"""dev: does the server speak MCP over stdio when started with pythonw.exe (no console window)?"""
import asyncio, json, subprocess, sys, time
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

exe = sys.argv[1]

async def sdk():
    started = time.perf_counter()
    async with stdio_client(StdioServerParameters(command=exe, args=['-m', 'kakao_mcp'])) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            health = await session.call_tool('kakao_health_check', {})
            data = json.loads(health.content[0].text)
            print('sdk: tools', len(tools), 'health running', data.get('running'), 'backend', data.get('backend'),
                  'version', data.get('mcp_version'), f'{time.perf_counter() - started:.2f}s')

def raw():
    """No stderr pipe at all, like a GUI host that only wires stdin and stdout."""
    child = subprocess.Popen([exe, '-m', 'kakao_mcp'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, creationflags=subprocess.DETACHED_PROCESS)
    def send(message):
        child.stdin.write((json.dumps(message) + '\n').encode()); child.stdin.flush()
    send({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {
        'protocolVersion': '2025-03-26', 'capabilities': {}, 'clientInfo': {'name': 'raw', 'version': '0'}}})
    first = json.loads(child.stdout.readline())
    send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
    send({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})
    second = json.loads(child.stdout.readline())
    print('raw: server', first['result']['serverInfo']['name'], 'tools', len(second['result']['tools']))
    child.stdin.close()
    print('raw: exit', child.wait(timeout=10))

asyncio.run(sdk())
raw()
