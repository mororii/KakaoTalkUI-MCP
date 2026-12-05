; Installer for KakaoTalkUI MCP (per user, no administrator rights).
; Built by tools/build_installer.py, which passes the version and folders:
;   ISCC /DAppVersion=1.4.0 /DSourceDir=<dist\KakaoTalkUI-MCP> /DOutputDir=<dist> installer\KakaoTalkUI-MCP.iss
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
; What the user sees of this program runs in this copy of pythonw.exe (tools/brand_exe.py): Windows names a
; program's notices and its taskbar button after the program file, and that would be "Python".
#define Workspace "{app}\python\KakaoTalkWorkspace.exe"
#define Report "{app}\연결결과.txt"
#define Icon "{app}\app\kakao_mcp\button.ico"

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
; The mark, drawn by tools/make_art.py: Setup's own icon, the corner picture and the side picture (one for each
; screen scaling; Setup takes the one that fits).
SetupIconFile=..\src\kakao_mcp\button.ico
WizardSmallImageFile=wizard-small-55.bmp,wizard-small-69.bmp,wizard-small-83.bmp,wizard-small-110.bmp,wizard-small-138.bmp
WizardImageFile=wizard-panel-164.bmp,wizard-panel-246.bmp,wizard-panel-328.bmp
UninstallDisplayName={#AppName}
UninstallDisplayIcon={#Icon}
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
; Ticked unless the user unticks it: the workspace is how this program works. What the page says is written
; both ways ([Run]). On an update the page shows what is set now, and a setup nobody watches leaves it ([Code]).
Name: "workspace"; Description: "카카오톡 Workspace 켜기 - 카카오톡을 숨긴 화면에 두고 씁니다. AI 도구가 일할 때 카카오톡 창이 앞으로 나오지 않습니다. 끄면 쓰던 화면의 카카오톡을 그대로 씁니다"; GroupDescription: "카카오톡 Workspace (나중에 '카카오톡 Workspace 설정'에서 바꿀 수 있습니다):"
Name: "desktopicon"; Description: "바탕 화면에 '카카오톡 숨기기·꺼내기' 바로가기 만들기"; GroupDescription: "카카오톡 Workspace (나중에 '카카오톡 Workspace 설정'에서 바꿀 수 있습니다):"; Flags: unchecked

[InstallDelete]
; Leave nothing of an older version behind.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\python"

[Files]
; Compiled files Python left behind while the folder was being tested are not shipped.
Source: "{#SourceDir}\*"; DestDir: "{app}"; Excludes: "__pycache__,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\AI 도구에 연결"; Filename: "{#Python}"; Parameters: "-m kakao_mcp --connect all-detected --report ""{#Report}"" --show"; WorkingDir: "{app}"; IconFilename: "{#Icon}"
Name: "{group}\연결 상태 보기"; Filename: "{#Python}"; Parameters: "-m kakao_mcp --clients --report ""{#Report}"" --show"; WorkingDir: "{app}"; IconFilename: "{#Icon}"
Name: "{group}\카카오톡 숨기기·꺼내기"; Filename: "{#Workspace}"; Parameters: "-m kakao_mcp --workspace toggle"; WorkingDir: "{app}"; IconFilename: "{#Icon}"
Name: "{group}\카카오톡 Workspace (시계 옆 아이콘)"; Filename: "{#Workspace}"; Parameters: "-m kakao_mcp --tray"; WorkingDir: "{app}"; IconFilename: "{#Icon}"
Name: "{group}\카카오톡 Workspace 설정"; Filename: "{#Workspace}"; Parameters: "-m kakao_mcp --workspace settings"; WorkingDir: "{app}"; IconFilename: "{#Icon}"
Name: "{autodesktop}\카카오톡 숨기기·꺼내기"; Filename: "{#Workspace}"; Parameters: "-m kakao_mcp --workspace toggle"; WorkingDir: "{app}"; IconFilename: "{#Icon}"; Tasks: desktopicon
Name: "{group}\사용 안내"; Filename: "{#Python}"; Parameters: "-m kakao_mcp --guide"; WorkingDir: "{app}"; IconFilename: "{#Icon}"
Name: "{group}\{#AppName} 제거"; Filename: "{uninstallexe}"; IconFilename: "{#Icon}"

[Run]
Filename: "{#Python}"; Parameters: "-m kakao_mcp --connect all-detected --report ""{#Report}"""; WorkingDir: "{app}"; StatusMsg: "AI 도구에 연결하는 중..."; Flags: runhidden waituntilterminated; Tasks: connect
Filename: "{#Python}"; Parameters: "-m kakao_mcp --workspace use hidden"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated; Tasks: workspace; Check: ApplyScreen
Filename: "{#Python}"; Parameters: "-m kakao_mcp --workspace use normal"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated; Tasks: not workspace; Check: ApplyScreen
; Setup closed the button with the other programs of this folder. KakaoTalk that is hidden gets it back.
Filename: "{#Workspace}"; Parameters: "-m kakao_mcp --workspace resume"; WorkingDir: "{app}"; Flags: runhidden nowait
; Nothing here is opened as a .txt file by Setup: that depends on the PC's program for .txt files, and where
; Windows cannot start it Setup ends with "ShellExecuteEx failed; code 1753". The connection result is shown
; on a wizard page ([Code]) and the guide is opened by the program, which says where the file is if it cannot.
Filename: "{#Python}"; Parameters: "-m kakao_mcp --guide"; WorkingDir: "{app}"; Description: "사용 안내 보기"; Flags: postinstall nowait skipifsilent unchecked
Filename: "{#Workspace}"; Parameters: "-m kakao_mcp --workspace settings"; WorkingDir: "{app}"; Description: "카카오톡 Workspace 설정 열기 (카카오톡 잠금모드를 쓰면 암호를 넣어 두세요)"; Flags: postinstall nowait skipifsilent; Tasks: workspace

[UninstallRun]
; KakaoTalk is not left on a screen nobody sees, and the button lets go of this folder's files.
Filename: "{#Python}"; Parameters: "-m kakao_mcp --workspace leave"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "LeaveWorkspace"
Filename: "{#Python}"; Parameters: "-m kakao_mcp --disconnect all --only-ours"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "DisconnectAITools"

[UninstallDelete]
; Python writes compiled files next to the program while it runs.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\python"
Type: files; Name: "{#Report}"
#if DirName == "KakaoTalkUI-MCP"
; The settings window's file (with the lock code, sealed) and where KakaoTalk's window was. A trial build
; leaves them: they belong to the real install.
Type: filesandordirs; Name: "{localappdata}\KakaoTalkUI-MCP"
#endif

[Code]
var
  ResultPage: TOutputMsgMemoWizardPage;
  ScreenShown: Boolean;

{ What the settings window says now: 'hidden', 'normal', or '' when nothing was ever chosen. }
function ScreenNow: String;
var
  Kept: AnsiString;
  Folder: String;
begin
  Result := '';
  { where the program keeps it: under LOCALAPPDATA as this process has it, which is what the program reads }
  Folder := GetEnv('LOCALAPPDATA');
  if Folder = '' then
    Folder := ExpandConstant('{localappdata}');
  if LoadStringFromFile(Folder + '\KakaoTalkUI-MCP\settings.json', Kept) then
  begin
    if Pos('"screen": "normal"', String(Kept)) > 0 then
      Result := 'normal'
    else if Pos('"screen": "hidden"', String(Kept)) > 0 then
      Result := 'hidden';
  end;
end;

{ The choice of the tasks page is written when a person saw the page. A setup nobody watches (an update run
  silently) writes it only when nothing was chosen before: it does not undo what the settings window says. }
function ApplyScreen: Boolean;
begin
  Result := (not WizardSilent) or (ScreenNow = '');
end;

procedure InitializeWizard;
begin
  ResultPage := CreateOutputMsgMemoPage(wpInfoAfter, 'AI 도구 연결 결과',
    '이 PC에 설치된 AI 도구에 연결한 결과입니다.',
    '[연결됨]으로 나온 도구를 다시 시작하면 카카오톡 도구가 보입니다.', '');
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if PageID = ResultPage.ID then
  begin
    Result := True;
    if WizardIsTaskSelected('connect') then
      Result := not FileExists(ExpandConstant('{#Report}'));
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
var
  Lines: TArrayOfString;
  I: Integer;
begin
  if (CurPageID = wpSelectTasks) and not ScreenShown then
  begin
    { the page shows what is set now, not what was ticked at the last install }
    ScreenShown := True;
    if ScreenNow = 'normal' then
      WizardSelectTasks('!workspace')
    else if ScreenNow = 'hidden' then
      WizardSelectTasks('workspace');
  end;
  if CurPageID = ResultPage.ID then
  begin
    ResultPage.RichEditViewer.Lines.Clear;
    if LoadStringsFromFile(ExpandConstant('{#Report}'), Lines) then
      for I := 0 to GetArrayLength(Lines) - 1 do
        ResultPage.RichEditViewer.Lines.Add(Lines[I]);
    { adding lines leaves the view at the last one: show it from the top (WM_VSCROLL, SB_TOP) }
    SendMessage(ResultPage.RichEditViewer.Handle, $0115, 6, 0);
  end;
end;
