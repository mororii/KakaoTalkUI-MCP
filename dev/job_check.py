"""Does a program this package starts "to stay" outlive the AI tool's connection? (real Windows, a stand-in program)

AI tools built on the MCP Python SDK put the server in a Windows job that is ended when the connection closes
(mcp/os/win32/utilities.py: JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, then TerminateJobObject), and the job lets nothing
leave. Whatever the server starts as its child is ended with it - KakaoTalk too, when a tool call moved it.

Here the same is done with a stand-in: a "server" in such a job starts a program with desktops.start(leave_job=True)
- once on the user's desktop with this process's environment (the button, the view), once on another desktop with the
user's environment (KakaoTalk) - then the job is ended the way the SDK ends it.

    python dev/job_check.py [--source src]

Printed: one line per check, then "checks N, failures M". Exit code 1 when a check failed.
"""
import argparse
import ctypes as C
import json
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes as W
from pathlib import Path

k = C.WinDLL('kernel32', use_last_error=True)
k.CreateJobObjectW.restype, k.CreateJobObjectW.argtypes = W.HANDLE, [C.c_void_p, W.LPCWSTR]
k.SetInformationJobObject.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD]
k.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
k.TerminateJobObject.argtypes = [W.HANDLE, W.UINT]
k.IsProcessInJob.argtypes = [W.HANDLE, W.HANDLE, C.POINTER(W.BOOL)]
k.OpenProcess.restype, k.OpenProcess.argtypes = W.HANDLE, [W.DWORD, W.BOOL, W.DWORD]
k.GetExitCodeProcess.argtypes = [W.HANDLE, C.POINTER(W.DWORD)]
k.TerminateProcess.argtypes = [W.HANDLE, W.UINT]
k.CloseHandle.argtypes = [W.HANDLE]
DESKTOP = 'KakaoTalkUiMcpTestJob'
# The interpreter itself: the python.exe of a virtual environment is a launcher that runs it as a child, and then
# neither "in the job" nor "whose child" would be said of the program that does the work.
PYTHON = getattr(sys, '_base_executable', None) or sys.executable


class BASIC(C.Structure):
    _fields_ = [('PerProcessUserTimeLimit', C.c_int64), ('PerJobUserTimeLimit', C.c_int64), ('LimitFlags', W.DWORD),
                ('MinimumWorkingSetSize', C.c_size_t), ('MaximumWorkingSetSize', C.c_size_t), ('ActiveProcessLimit', W.DWORD),
                ('Affinity', C.c_size_t), ('PriorityClass', W.DWORD), ('SchedulingClass', W.DWORD)]


class IO(C.Structure):
    _fields_ = [(name, C.c_uint64) for name in ('ReadOperationCount', 'WriteOperationCount', 'OtherOperationCount',
                                                 'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]


class EXTENDED(C.Structure):
    _fields_ = [('BasicLimitInformation', BASIC), ('IoInfo', IO), ('ProcessMemoryLimit', C.c_size_t),
                ('JobMemoryLimit', C.c_size_t), ('PeakProcessMemoryUsed', C.c_size_t), ('PeakJobMemoryUsed', C.c_size_t)]


# The started program: says where it is, then sleeps.
STAND_IN = r'''
import ctypes as C, json, os, sys, time
from ctypes import wintypes as W
u, k = C.WinDLL('user32'), C.WinDLL('kernel32')
u.GetThreadDesktop.restype = W.HANDLE
name, needed = C.create_unicode_buffer(256), W.DWORD()
u.GetUserObjectInformationW(W.HANDLE(u.GetThreadDesktop(k.GetCurrentThreadId())), 2, name, C.sizeof(name), C.byref(needed))
with open(sys.argv[1], 'w', encoding='utf-8') as out:
    json.dump({'desktop': name.value, 'parent': os.getppid(), 'mark': os.environ.get('JOB_CHECK_MARK'), 'folder': os.getcwd()}, out)
time.sleep(120)
'''

# The "server": in the job when it reads the line; starts the stand-in as the package starts a program that stays.
SERVER = r'''
import json, os, sys, time
sys.path.insert(0, sys.argv[1])
from kakao_mcp import desktops
options = json.loads(sys.stdin.readline())
if options['desktop']:
    desktops.make(options['desktop'])
made = desktops.start([options['python'], '-X', 'utf8', '-B', '-c', options['stand_in'], options['says']], desktop=options['desktop'],
                      environment=options['environment'], folder=options['folder'], leave_job=True)
print(os.getpid(), made.pid, flush=True)
made.close()
time.sleep(120)
'''


def alive(handle):
    code = W.DWORD()
    return bool(k.GetExitCodeProcess(handle, C.byref(code))) and code.value == 259


def trial(source, desktop, environment, folder):
    says = Path(tempfile.mkdtemp(prefix='job-check-')) / 'says.json'
    job = k.CreateJobObjectW(None, None)
    limits = EXTENDED()
    limits.BasicLimitInformation.LimitFlags = 0x2000         # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE and nothing else, as the SDK
    if not k.SetInformationJobObject(job, 9, C.byref(limits), C.sizeof(limits)):
        raise OSError(C.get_last_error(), 'SetInformationJobObject')
    server = subprocess.Popen([PYTHON, '-X', 'utf8', '-B', '-c', SERVER, str(source)], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', creationflags=0x08000000,
                              env={**os.environ, 'JOB_CHECK_MARK': 'of the server'})
    report, started = {}, None
    held = k.OpenProcess(0x0001 | 0x0100 | 0x1000, False, server.pid)          # terminate, set quota (to join a job), query
    assert server.stdin and server.stdout and server.stderr
    try:
        if not k.AssignProcessToJobObject(job, held):
            raise OSError(C.get_last_error(), 'AssignProcessToJobObject')
        server.stdin.write(json.dumps({'desktop': desktop, 'environment': environment, 'folder': folder, 'python': PYTHON,
                                       'stand_in': STAND_IN, 'says': str(says)}) + '\n')
        server.stdin.flush()
        line = server.stdout.readline().split()
        if len(line) != 2 or not all(part.isdigit() for part in line):
            report['error'] = (' '.join(line) + server.stderr.read())[-600:]
            return report
        report['server_pid'] = int(line[0])
        inside = W.BOOL()
        k.IsProcessInJob(held, job, C.byref(inside))
        report['server_in_the_job'] = bool(inside.value) and report['server_pid'] == server.pid
        started = k.OpenProcess(0x1000 | 0x0001, False, int(line[1]))          # query, terminate
        k.IsProcessInJob(started, job, C.byref(inside))
        report['in_the_job'] = bool(inside.value)
        deadline = time.monotonic() + 10
        while not says.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        time.sleep(0.2)
        report['said'] = json.loads(says.read_text(encoding='utf-8')) if says.exists() else None
        k.TerminateJobObject(job, 1)                                             # what the SDK does when the connection closes
        time.sleep(1.5)
        report['server_ended'] = server.poll() is not None
        report['alive_after'] = alive(started)
        return report
    finally:
        if started:
            k.TerminateProcess(started, 0)       # the stand-in (a sleeping python) is this check's own to end
            k.CloseHandle(started)
        if server.poll() is None:
            server.kill()
        k.CloseHandle(held)
        k.CloseHandle(job)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default=str(Path(__file__).resolve().parent.parent / 'src'))
    options = parser.parse_args()
    source = Path(options.source).resolve()
    here = str(Path(tempfile.gettempdir()).resolve())
    failures = 0

    def check(name, ok, facts=''):
        nonlocal failures
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name} {facts}")

    cases = [("on the user's desktop, with the server's environment (the button, the view)", None, None, None),
             ('on another desktop, with the user environment and a folder (KakaoTalk)', DESKTOP, 'user', here)]
    count = 0
    for name, desktop, environment, folder in cases:
        report = trial(source, desktop, environment, folder)
        said = report.get('said') or {}
        count += 6
        check(f'{name}: started', 'error' not in report and bool(said), report.get('error', ''))
        check(f'{name}: the server that started it is in the job', report.get('server_in_the_job') is True)
        check(f'{name}: not in the job of the AI tool', report.get('in_the_job') is False)
        check(f'{name}: still running after the job was ended (the server was ended: {report.get("server_ended")})',
              report.get('alive_after') is True and report.get('server_ended') is True)
        check(f'{name}: on the desktop that was asked for', said.get('desktop') == (desktop or 'Default'), json.dumps(said.get('desktop')))
        if environment == 'user':
            check(f'{name}: nothing of the server in its environment, and in the folder asked for',
                  said.get('mark') is None and os.path.normcase(said.get('folder') or '') == os.path.normcase(folder))
        else:
            check(f'{name}: the server\'s environment', said.get('mark') == 'of the server')
        count += 1
        check(f'{name}: not a child of the server', bool(said) and said.get('parent') != report.get('server_pid'))
    print(f'checks {count}, failures {failures}')
    return failures


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
