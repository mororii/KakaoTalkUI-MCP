"""Where a tool call spends its time in the UI worker: every wait of the worker script is written down.

install(log) makes the worker start with a Start-Sleep of its own that notes the time, the script line that
waits and for how long, before it sleeps. The product script runs unchanged. summary(log, start, end) adds
up what fell between two moments (epoch milliseconds): the waits by line, and the longest stretches between
two waits (time spent in UI Automation itself).
"""
import os
import subprocess
from collections import defaultdict
from pathlib import Path

PROXY = ("function global:Start-Sleep { param([int]$Milliseconds,[int]$Seconds) "
         "$ms=if($PSBoundParameters.ContainsKey('Seconds')){$Seconds*1000}else{$Milliseconds}; "
         "[IO.File]::AppendAllText($env:KAKAO_TRACE,\"$([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()) "
         "$($MyInvocation.ScriptLineNumber) $ms`n\"); [Threading.Thread]::Sleep($ms) }; ")


def install(log):
    from kakao_mcp import qt_bridge
    script = str(Path(qt_bridge.__file__).with_name('qt_uia.ps1'))

    def start(self):
        command = ("[Console]::InputEncoding=[Console]::OutputEncoding=[Text.UTF8Encoding]::new();" + PROXY +
                   "& ([scriptblock]::Create([IO.File]::ReadAllText($env:KAKAO_MCP_UIA_SCRIPT)))")
        return subprocess.Popen(
            [str(Path(os.environ['SystemRoot'], 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')),
             '-NoLogo', '-NoProfile', '-Sta', '-NonInteractive', '-Command', command],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env={**os.environ, 'KAKAO_MCP_UIA_SCRIPT': script, 'KAKAO_TRACE': str(log)},
            creationflags=subprocess.CREATE_NO_WINDOW)

    qt_bridge.Bridge.start = start


def read(log):
    rows = []
    try:
        for line in Path(log).read_text(encoding='utf-8', errors='replace').splitlines():
            parts = line.split()
            if len(parts) == 3 and all(part.lstrip('-').isdigit() for part in parts):
                rows.append(tuple(int(part) for part in parts))
    except OSError:
        pass
    return sorted(rows)


def summary(log, start, end, top=4):
    rows = [row for row in read(log) if start <= row[0] <= end]
    by_line = defaultdict(lambda: [0, 0])
    for _, line, ms in rows:
        by_line[line][0] += 1
        by_line[line][1] += ms
    gaps, at, last = [], start, 'start'
    for when, line, ms in rows:
        gaps.append([f'{last}>{line}', max(0, when - at)])
        at, last = when + ms, line
    gaps.append([f'{last}>end', max(0, end - at)])
    slept = sum(ms for _, _, ms in rows)
    return {'ms': end - start, 'waits': len(rows), 'waited_ms': slept, 'other_ms': max(0, end - start - slept),
            'lines': sorted(([line, count, ms] for line, (count, ms) in by_line.items()), key=lambda row: -row[2])[:top],
            'longest_between': sorted(gaps, key=lambda row: -row[1])[:top]}
