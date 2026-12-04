; Installer for KakaoTalkUI MCP (per user, no administrator rights).
; Built by tools/build_installer.py, which passes the version and folders:
;   ISCC /DAppVersion=1.1.1 /DSourceDir=<dist\KakaoTalkUI-MCP> /DOutputDir=<dist> installer\KakaoTalkUI-MCP.iss
; A trial build for testing next to a real install passes its own AppId, AppName and DirName.

#ifndef AppVersion
  #error AppVersion is not defined
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\KakaoTalkUI-MCP"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
#ifndef AppId
  #define AppId "{{84B6A2F1-0943-4274-A94E-D8EBD01E871F}"
#endif
#ifndef AppName
  #define AppName "KakaoTalkUI MCP"
#endif
#ifndef DirName
  #define DirName "KakaoTalkUI-MCP"
#endif
#ifndef SetupName
  #define SetupName "KakaoTalkUI-MCP-Setup-" + AppVersion
#endif
#define Python "{app}\python\pythonw.exe"
#define Report "{app}\연결결과.txt"

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=KakaoTalkUI MCP
DefaultDirName={localappdata}\Programs\{#DirName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename={#SetupName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\python\python.exe
; An AI tool that is running keeps this server's Python open: close it so the files can be replaced.
CloseApplications=force
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Messages]
korean.WelcomeLabel2=이 PC의 카카오톡 PC판을 AI 도구(Herdoca, Hermes, Claude, Codex)가 다룰 수 있게 해 주는 MCP 서버를 설치합니다.%n%n관리자 권한이 필요 없고, Python이나 인터넷도 필요 없습니다.%n%n카카오톡 PC판은 따로 설치되어 로그인되어 있어야 합니다.

[Tasks]
Name: "connect"; Description: "이 PC에 설치된 AI 도구(Herdoca, Hermes, Claude Code, Claude Desktop, Codex)에 연결"; GroupDescription: "AI 도구 연결:"

[InstallDelete]
; Leave nothing of an older version behind.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\python"

[Files]
; Compiled files Python left behind while the folder was being tested are not shipped.
Source: "{#SourceDir}\*"; DestDir: "{app}"; Excludes: "__pycache__,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\AI 도구에 연결"; Filename: "{#Python}"; Parameters: "-m kakao_mcp --connect all-detected --report ""{#Report}"" --show"; WorkingDir: "{app}"
Name: "{group}\연결 상태 보기"; Filename: "{#Python}"; Parameters: "-m kakao_mcp --clients --report ""{#Report}"" --show"; WorkingDir: "{app}"
Name: "{group}\사용 안내"; Filename: "{app}\사용안내.txt"
Name: "{group}\{#AppName} 제거"; Filename: "{uninstallexe}"

[Run]
Filename: "{#Python}"; Parameters: "-m kakao_mcp --connect all-detected --report ""{#Report}"""; WorkingDir: "{app}"; StatusMsg: "AI 도구에 연결하는 중..."; Flags: runhidden waituntilterminated; Tasks: connect
Filename: "{#Report}"; Description: "AI 도구 연결 결과 보기"; Flags: postinstall shellexec nowait skipifsilent; Tasks: connect
Filename: "{app}\사용안내.txt"; Description: "사용 안내 보기"; Flags: postinstall shellexec nowait skipifsilent unchecked

[UninstallRun]
Filename: "{#Python}"; Parameters: "-m kakao_mcp --disconnect all --only-ours"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "DisconnectAITools"

[UninstallDelete]
; Python writes compiled files next to the program while it runs.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\python"
Type: files; Name: "{#Report}"
