# KakaoTalkUI MCP

이 PC에서 켜 두고 로그인한 **카카오톡 PC판**을 AI 도구(Herdoca, Hermes, Claude Code, Claude Desktop, Codex 등 MCP를 쓰는 도구)가 대신 다루게 해 주는 MCP 서버입니다.

사람이 하듯 카카오톡 창을 읽고 누르는 방식(Windows 접근성 기능)으로 동작합니다. 카카오 서버에 따로 접속하지 않고, 로그인 정보나 카카오톡의 저장 파일을 건드리지 않습니다.

버전 1.3.0 · 확인한 카카오톡 PC판: 26.10.0.492 (신형 Qt판, 한국어 화면)

카카오와 관계없는 비공식 프로그램입니다. 설치 파일은 [Releases](https://github.com/mororii/KakaoTalkUI-MCP/releases)에서 받습니다.

## 필요한 것

- Windows 10 또는 11 (64비트)
- 카카오톡 PC판이 켜져 있고 로그인되어 있을 것 (잠금 화면이면 동작하지 않습니다)
- Python도 인터넷도 필요 없습니다 (설치 파일 안에 다 들어 있습니다)

## 설치

### 설치 파일로 (권장)

1. `KakaoTalkUI-MCP-Setup-1.3.0.exe`를 실행합니다. 관리자 권한은 필요 없습니다.
   서명이 없는 설치 파일이라 Windows가 막으면 [추가 정보] → [실행]을 누릅니다.
2. "이 PC에 설치된 AI 도구에 연결"을 켜 둔 채로 설치하면, 설치된 도구(Herdoca, Hermes, Claude Code, Claude Desktop, Codex)를 찾아 연결하고 결과를 설치 창에 보여 줍니다.
3. AI 도구를 다시 시작합니다. (Herdoca·Claude Desktop은 프로그램을 껐다 켜고, Hermes·Claude Code·Codex는 새 대화부터 적용됩니다.)
4. AI 도구에서 "카카오톡 상태 확인해줘"라고 하면 `kakao_health_check`가 실행됩니다.

설치 위치는 `%LOCALAPPDATA%\Programs\KakaoTalkUI-MCP`입니다. 시작 메뉴 "KakaoTalkUI MCP"에 다음이 생깁니다.

| 시작 메뉴 | 하는 일 |
|---|---|
| AI 도구에 연결 | AI 도구를 나중에 설치했을 때 다시 연결합니다. 결과가 창으로 뜹니다 |
| 연결 상태 보기 | 도구별로 연결되어 있는지 보여 줍니다 |
| 사용 안내 | 이 안내문 |
| KakaoTalkUI MCP 제거 | AI 도구의 연결을 지우고 프로그램을 지웁니다 |

새 버전은 같은 방법으로 위에 덮어 설치합니다.

### 폴더째 복사해서 (설치 없이)

`KakaoTalkUI-MCP-1.3.0-win64.zip`을 원하는 곳에 풀고 아래를 실행합니다.

```
C:\KakaoTalkUI-MCP\python\python.exe -m kakao_mcp --diagnose               동작 확인 ("running": true 면 정상)
C:\KakaoTalkUI-MCP\python\python.exe -m kakao_mcp --connect all-detected   설치된 AI 도구에 연결
C:\KakaoTalkUI-MCP\python\python.exe -m kakao_mcp --clients                연결 상태 보기
C:\KakaoTalkUI-MCP\python\python.exe -m kakao_mcp --disconnect all         연결 지우기
```

### 연결을 직접 할 때

`--connect` 뒤에 도구 이름을 줄 수 있습니다: `herdoca`, `hermes`, `claude-code`, `claude-desktop`, `codex`.

- Herdoca는 설치 폴더의 `data\config.yaml`에 연결합니다. 찾지 못하면 `--herdoca-home "D:\Herdoca\data"`처럼 폴더를 알려 줍니다.
- 연결은 각 도구 설정 파일의 `kakaotalkui` 항목 하나만 쓰고 지웁니다. 나머지 내용은 그대로 두고, 바꾸기 전 파일을 같은 폴더에 `.bak-kakaotalk-mcp-날짜` 이름으로 남깁니다(최근 3개).
- 다른 도구에 손으로 넣을 때: 명령은 `python\pythonw.exe`의 전체 경로, 인자는 `-m kakao_mcp` 두 개입니다. `pythonw.exe`는 검은 명령 창을 띄우지 않습니다.

## 할 수 있는 일

걸리는 시간은 대화방 713개, 친구 835명인 계정에서 잰 값입니다.

| 도구 | 하는 일 | 걸리는 시간 |
|---|---|---|
| `kakao_health_check` | 카카오톡 실행 여부와 버전, 잠금모드인지(`locked`) | 1초 안쪽 |
| `kakao_self_check` | 주요 기능을 한 번씩 해 보고 안 되는 부분을 알려 줌. 아무것도 보내지 않음 | 약 9초 |
| `kakao_search` | 이름으로 대화방·친구 찾기 | 1~2초 |
| `kakao_list_chats` | 최근 대화방 목록(마지막 글, 시각). `all_chats=true`면 전체 | 20개 약 3초, 전체 713개 약 30초 |
| `kakao_list_friends` | 친구 전체 목록 | 837행 약 26초 |
| `kakao_list_open_rooms` | 지금 열려 있는 대화방 창 | 바로 |
| `kakao_open_room` / `kakao_close_room` | 대화방 창 열기 / 닫기 (나가기 아님) | 약 2초 / 1초 안쪽 |
| `kakao_list_participants` | 단체방 참가자 | 15명 방 약 4초 |
| `kakao_read_messages` | 대화 읽기. 보낸 사람·글·날짜로 거르기 | 지금 보이는 약 10개는 1초 안쪽, 30개 1~4초, 이틀 전 하루치 약 8초 |
| `kakao_save_messages` | 대화 내용을 글 파일(.txt)로 저장 | 읽기와 같음 |
| `kakao_extract_links` | 대화에 올라온 주소 모으기 | 읽기와 같음 |
| `kakao_download_images` | 대화방 사진 저장. 날짜를 주면 그날 올라온 사진 전부, `new_only=true`면 지난번 뒤에 올라온 것만 | 낱장 2~4초, 묶음은 한 장에 약 0.3초 (이틀 전 하루치 183장 60초) |
| `kakao_download_files` | 대화방에 올라온 파일 저장 | 하나에 2~8초 |
| `kakao_send_message` | 글 보내기 | 1~2초 |
| `kakao_send_bulk` | 같은 글을 여러 방에 차례로 보내기 | 방마다 1~3초 |
| `kakao_send_file` / `kakao_send_image` | 파일 / 사진 보내기 (전체 경로) | 하나에 약 2초 |
| `kakao_send_mention` | 단체방에서 한 사람을 @로 불러 보내기 | 약 2.5초 (4명 방에서 한 번 잰 값) |
| `kakao_start_monitor` / `kakao_get_monitor_events` / `kakao_stop_monitor` | 대화방에 낱말이 올라오는지 지켜보기 | 3초 이상 간격으로 확인 |

전체 목록 두 가지는 한 번 읽으면 10분 동안 보관해 두고 바로 돌려줍니다(`refresh=true`면 다시 읽음).

## 알아 둘 점

**방 이름은 정확한 제목으로.** 모르면 `kakao_search`로 먼저 찾습니다. 친구 이름을 주면 그 친구와의 1:1 방이 열립니다. 이름이 맞지 않으면 열지 않고 비슷한 이름들을 `candidates`로 돌려줍니다(제목, 인원, 종류). 읽기·저장·보내기 도구는 방을 스스로 열기 때문에 미리 열어 둘 필요가 없습니다.

**보내기는 한 번 부르면 한 번 보냅니다.** 스스로 다시 보내지 않습니다. 결과는 항목마다 다음 중 하나입니다.

| 결과 | 뜻 | 다음에 할 일 |
|---|---|---|
| `sent` | 보낸 뒤 방에 새 말풍선이 생긴 것을 확인 | 없음 |
| `not_sent` | 아무것도 나가지 않음 (방을 못 찾음, 입력창에 쓰던 글이 있음 등) | 원인을 고치고 다시 보내도 됨 |
| `unconfirmed` | 보내라고 했지만 새 말풍선을 보지 못함 | 방을 읽어 본 뒤에 다시 보낼지 정함 |
| `not_attempted` | 같은 방의 앞 항목이 실패해 시도하지 않음 | 앞 항목부터 해결 |

여러 방에 보낼 때 한 방이 실패해도 나머지 방은 계속 보냅니다. 입력창에 쓰다 만 글이 있는 방에는 보내지 않습니다(`draft_exists`).

**읽기.** 개수를 주지 않으면 방에 지금 보이는 만큼만 읽습니다. `max_messages`를 주면 그만큼 될 때까지, `date`(`2026-12-02`, `today`, `yesterday`)를 주면 그날 첫 글이 나올 때까지 위로 넘기며 읽습니다. 사진을 묶어 보낸 것은 한 메시지로 나오고 `photo_count`에 장수가 들어 있습니다. 날짜 줄이 아직 화면에 나오지 않은 오래된 글은 `date`가 비어 있을 수 있습니다. 긴 대화를 한 번에 가져오려면 `read_mode="complete"`를 씁니다. 이때는 방이 잠깐 앞으로 나오고 클립보드를 씁니다(복사해 둔 것이 글이었으면 되돌려 놓습니다).

**사진 저장.** 카카오톡 사진 보기 창의 저장 기능을 써서 받습니다. 받은 사진은 다시 압축하지 않습니다.

- 날짜 없이 부르면 최신 사진부터 `max_images`장(기본 10장)을 받습니다.
- `date`를 주면 그날 올라온 사진을 전부 받습니다. 묶어 보낸 사진은 "묶음사진 전체 저장"으로 한 번에 받고, 메시지에 적힌 장수와 받은 파일 수를 견줍니다(`posts`의 `photo_count`와 `files`).
- 파일 이름은 `날짜_시각_보낸이_번호`입니다. `layout="folders"`면 `날짜\시각_보낸이\` 폴더로 나누고(같은 사람이 5분 안에 이어 올린 것은 한 폴더), 날짜 폴더에 **`사진목록.csv`**(게시일·게시시각·보낸이·폴더·파일명·크기·촬영일시·같은 사진 표시)와 **`사진모음.html`**(작게 모아 보기, 누르면 원본)을 만듭니다.
- 하루치가 많아 `time_limit_sec`(기본 90초) 안에 못 끝내면 `complete=false`와 `next_skip_posts`를 돌려줍니다. 같은 폴더로 `skip_posts=next_skip_posts`를 주어 다시 부르면 이어서 받습니다.
- `new_only=true`를 주면 같은 방을 같은 폴더로 지난번에 받은 뒤에 올라온 사진만 받습니다. 처음에는 `date`의 날(없으면 오늘)을 받고, 그다음부터 날짜 없이 부르면 그 뒤의 날들을 오늘까지 차례로 받습니다(`days`에 날마다 받은 수). `complete=false`면 같은 인자로 다시 부릅니다. 어디까지 받았는지는 저장 폴더의 `.kakaotalkui-saved.json`에 있으니 지우지 마십시오(지우면 그날을 처음부터 다시 받습니다). "매일 저녁 현장 사진을 날짜 폴더로 정리" 같은 되풀이 작업에 씁니다. 새 사진이 없어도 그날 대화를 처음부터 훑으므로 대화가 많은 날은 10~25초가 걸립니다.
- 같은 사진을 두 메시지로 올린 것은 지우지 않고 둘 다 받습니다(사진목록에 같은 사진이라고 표시).
- 동영상은 받지 않고 개수만 알려 줍니다(`videos_not_saved`).
- 기본 저장 위치는 문서 폴더의 `KakaoMCP_Images\방 이름`입니다.

**파일 저장.** 말풍선의 "다른 이름으로 저장"으로 원래 이름 그대로 받습니다. 카카오톡에서 이미 받아 둔 파일은 카카오톡 받은 파일 폴더에서 복사합니다. 내가 보낸 파일(`sent_from_this_pc`)과 받을 수 있는 기간이 지난 파일(`not_available`)은 받지 못하고 그렇게 알려 줍니다. 기본 저장 위치는 문서 폴더의 `KakaoMCP_Files\방 이름`, 대화 글 파일은 `KakaoMCP_Messages`입니다.

**다른 프로그램을 쓰는 동안.** 누르기와 글 입력을 카카오톡 창에 메시지로 보냅니다. 그래서 대화방 열기·읽기·찾기·글 보내기·참가자 보기는 카카오톡 창을 앞으로 가져오지 않습니다.

다음은 카카오톡이 스스로 창을 앞으로 내보내는 경우입니다. 0.04초 뒤에 쓰던 창으로 돌려보내지만, 그 사이에 친 글자는 빠지거나 카카오톡 창으로 들어갈 수 있습니다.

- 파일·사진 보내기, 사진·파일 저장: Windows 파일 창과 사진 보기 창
- 그림 글자(이모지)나 `@`가 든 글 보내기: 대화방 창
- 가끔, 새로 열리는 대화방 창

초당 25타로 계속 치는 시험 프로그램으로 잰 값입니다. 방 열기·읽기·찾기·글 세 가지·파일 보내기·참가자 보기를 한 바퀴 도는 동안 686타 중 2타가 빠졌습니다(1.1.2는 700타 중 140타).

- 도구가 일하는 도중에 직접 카카오톡 창을 누르면(마우스, Alt, Windows 키) 그 호출이 끝날 때까지는 돌려보내지 않습니다. 호출이 끝날 때 한 번 원래 창으로 돌아갑니다.
- 멘션 보내기도 창 메시지로 합니다(`@`를 쳐서 뜨는 목록에서 이름을 골라 넣음). 다만 보낼 글에 그림 글자(이모지)나 `@`가 들어 있으면 그 글은 붙여넣기로 넣으므로 방이 앞으로 나오고 클립보드를 씁니다.
- `complete` 읽기는 방이 앞으로 나오고 진짜 키보드와 클립보드를 씁니다.

**화면에 보이는 것.**

- 대화방 창이 새로 열립니다(끝나도 닫지 않습니다).
- 날짜로 읽거나 저장할 때, 전체 목록을 읽을 때 창 안의 내용이 저절로 넘어갑니다. 끝나면 맨 아래로 되돌립니다. 최소화되어 있으면 창을 다시 띄웁니다.
- 파일·사진을 보낼 때 파일 고르는 창이, 사진·파일을 저장할 때 사진 보기 창과 저장 창이 잠깐 떴다 닫힙니다.

도구가 일하는 동안 그 방이나 목록을 직접 만지면 그 호출은 실패할 수 있습니다.

## 한계

- 카카오톡 화면 구조에 맞춰 만든 것이라, **카카오톡이 업데이트되어 화면이 바뀌면 일부 기능이 멈출 수 있습니다.** 그때는 `kakao_self_check`로 어느 부분이 안 되는지 확인합니다(보내기와 멘션은 이 점검이 해 보지 않습니다).
- 카카오톡이 잠금모드이면 상태 확인만 되고 다른 도구는 `kakaotalk_locked`로 답합니다(열려 있는 방 목록은 0개로 나옵니다). 암호는 카카오톡 창에 직접 입력해야 합니다.
- 한국어 화면 기준입니다. 영어 화면은 탭 이름 등 일부만 맞춰 두었습니다.
- 멘션은 4명 단체방에서 나 자신을 부르는 글 한 번으로 확인했습니다. 다른 사람을 부르는 것, 사람이 많은 방, 그림 글자가 든 글의 멘션은 확인하지 못했습니다. `mention_name`은 방의 멘션 목록에 보이는 이름과 정확히 같아야 하고, 같은 이름이 둘이면 보내지 않습니다(`member_ambiguous`).
- 타자를 치는 중에 키가 빠지는지는 시험 프로그램으로만 쟀습니다. 한글을 조합해 입력하는 도중과 다른 PC에서는 확인하지 못했습니다.
- 구형(Qt 이전) 카카오톡용 코드는 남아 있지만 이번 판에서 실제로 돌려 보지 못했습니다. 친구 목록, 이름 찾기, 날짜로 읽기, 사진·파일 저장은 신형에서만 됩니다.
- 이틀 전 사진을 받을 때 그날까지 올라가는 데 약 10초가 걸렸습니다. 더 오래된 날짜일수록 올라가는 시간이 늘어납니다. 몇 주 이상 지난 날짜는 확인하지 못했습니다.
- 전체 목록을 읽는 30초 사이에 새 글이 온 방은 맨 위에서 다시 확인해 넣지만, 같은 제목의 방이 여럿이면 구분하지 못할 수 있습니다.
- 카카오톡 창을 닫아 알림 영역(트레이)에만 내려 둔 상태에서는 확인하지 못했습니다. 카카오톡 창을 열어 두거나 최소화해 둔 상태로 쓰는 것을 권합니다.
- 회사 PC에서 PowerShell 사용이 제한되어 있으면(제한된 언어 모드, AppLocker) 동작하지 않습니다. Windows에 들어 있는 PowerShell 5.1을 씁니다.
- 카카오 운영정책은 허용하지 않은 프로그램으로 서비스를 쓰는 것을 제한할 수 있습니다. 화면을 대신 누르는 방식이라도 위험이 0은 아니므로, 짧은 시간에 많은 방으로 보내는 식의 사용은 피하십시오.

## 선택 설정

AI 도구의 MCP 설정에서 환경 변수로 줍니다. 주지 않으면 아무 제한이 없습니다.

| 환경 변수 | 뜻 |
|---|---|
| `KAKAO_MCP_READ_ONLY=1` | 보내기를 모두 막고 읽기만 허용 |
| `KAKAO_MCP_ALLOWED_ROOMS` | 보내도 되는 방 제목(세미콜론으로 구분). 주면 그 밖의 방에는 보내지 않음 |
| `KAKAO_MCP_BLOCKED_ROOMS` | 보내면 안 되는 방 제목(세미콜론으로 구분) |
| `KAKAO_MCP_MAX_BULK_ROOMS` | 한 번에 보낼 수 있는 방 수 |
| `KAKAO_MCP_HERDOCA_HOME` | (연결할 때) Herdoca 설정 폴더를 직접 지정 |

## 소스에서 쓰기 · 고치기

```
python -m pip install -e .        # Python 3.10 이상, 의존 패키지는 mcp 와 pywin32
python -m kakao_mcp               # MCP 서버 실행 (표준 입출력)
python -m pytest                  # 자동 시험
powershell -ExecutionPolicy Bypass -File tests/test_qt_ui.ps1    # 화면 작업기 시험
python tools/build_bundle.py      # Python 3.12와 라이브러리를 넣은 폴더와 zip -> dist/
python tools/build_installer.py   # 설치 파일 -> dist/KakaoTalkUI-MCP-Setup-<버전>.exe
```

설치 파일은 Inno Setup 6.4.3으로 만듭니다(어떤 용도로든 무료로 쓸 수 있는 마지막 판). `tools/fetch_inno.py`가 NuGet에서 받아 NuGet 목록에 기록된 확인값과 맞춰 본 뒤 `build/cache`에 풀어 쓰며, PC에 설치하지 않습니다.

| 파일 | 맡은 일 |
|---|---|
| `src/kakao_mcp/server.py` | MCP 도구 22개 |
| `src/kakao_mcp/delivery.py` | 방 열기와 보내기, 결과 정리 |
| `src/kakao_mcp/saving.py` | 저장한 사진·파일 정리(이름, 폴더, 사진목록, 대화 글 파일) |
| `src/kakao_mcp/clients.py` | AI 도구 연결 (`--connect`, `--disconnect`, `--clients`) |
| `src/kakao_mcp/qt_controller.py`, `qt_bridge.py` | 화면 작업기(PowerShell)를 띄워 두고 일을 시킴 |
| `src/kakao_mcp/qt_uia.ps1` | 카카오톡 창을 읽고 누르는 화면 작업기 |
| `src/kakao_mcp/controller.py` | 구형 카카오톡용, 낱말 지켜보기 |
| `src/kakao_mcp/winenv.py` | AI 도구가 줄여 넘긴 환경 변수 되살리기 |
| `installer/KakaoTalkUI-MCP.iss` | 설치 파일 구성 |
| `tools/` | 묶음·설치 파일 만들기 |

## 라이선스

[MIT License](LICENSE). [Kwon-Sungeon/kakaotalk-mcp](https://github.com/Kwon-Sungeon/kakaotalk-mcp) 0.8.0을 바탕으로 했습니다. 구형 입력란 식별, 검색어 보존, 창 영역 OCR 구현은 [Kakao-Bridge](https://github.com/contentriumkorea/Kakao-Bridge)를 참고했습니다. 설치 파일은 [Inno Setup](https://jrsoftware.org/isinfo.php)으로 만들었습니다.
