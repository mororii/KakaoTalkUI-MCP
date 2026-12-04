#requires -Version 5.1
<#
  KakaoTalk MCP 설치 / 제거

  install.cmd 를 두 번 누르면 이 파일이 실행됩니다. 직접 실행할 때:
    powershell -ExecutionPolicy Bypass -File install.ps1 [-Target 폴더] [-Register ask|all|none|claude-code,claude-desktop,codex,hermes] [-InPlace] [-Uninstall]

  관리자 권한이 필요 없고, 이 PC에 Python이나 인터넷이 없어도 됩니다.
#>
param(
    [string]$Target = (Join-Path $env:LOCALAPPDATA 'Programs\KakaoTalk-MCP'),
    [string]$Register = 'ask',
    [switch]$InPlace,
    [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
$Name = 'kakaotalk'
$Source = $PSScriptRoot

function Say([string]$text, [string]$color = 'Gray') { Write-Host $text -ForegroundColor $color }
function Ask([string]$question) {
    $answer = Read-Host "$question [Y/n]"
    return ($answer -eq '' -or $answer -match '^[yY]')
}
function Run([string]$command, [string[]]$arguments) {
    # 연결 도구의 출력은 그대로 보여 주고, 성공 여부만 돌려준다.
    try { & $command @arguments 2>&1 | ForEach-Object { Say "    $_" 'DarkGray' }; return ($LASTEXITCODE -eq 0) }
    catch { Say "    $($_.Exception.Message)" 'DarkGray'; return $false }
}
function StopServers([string]$folder) {
    $python = Join-Path $folder 'python\python.exe'
    Get-Process -Name python -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and ($_.Path -ieq $python) } |
        ForEach-Object { try { $_ | Stop-Process -Force } catch {} }
}
function DesktopConfigPath { Join-Path $env:APPDATA 'Claude\claude_desktop_config.json' }
function SetDesktopEntry($entry) {
    # Claude Desktop 설정 파일: 다른 연결은 그대로 두고 이 항목만 넣거나 뺀다. 고치기 전 파일은 옆에 남긴다.
    $path = DesktopConfigPath
    $config = [pscustomobject]@{}
    if (Test-Path -LiteralPath $path) {
        $text = [IO.File]::ReadAllText($path)
        if ($text.Trim()) { $config = $text | ConvertFrom-Json }
        Copy-Item -LiteralPath $path -Destination "$path.before-kakaotalk-$(Get-Date -Format yyyyMMdd-HHmmss)"
    } elseif ($null -eq $entry) { return $true }
    if (-not $config.PSObject.Properties['mcpServers']) {
        $config | Add-Member -NotePropertyName mcpServers -NotePropertyValue ([pscustomobject]@{})
    }
    $config.mcpServers.PSObject.Properties.Remove($Name)
    if ($null -ne $entry) { $config.mcpServers | Add-Member -NotePropertyName $Name -NotePropertyValue $entry }
    New-Item -ItemType Directory -Force -Path (Split-Path $path) | Out-Null
    [IO.File]::WriteAllText($path, ($config | ConvertTo-Json -Depth 30), [Text.UTF8Encoding]::new($false))
    return $true
}
function Clients {
    # 이 PC에서 찾은 AI 도구만 돌려준다.
    $found = @()
    if (Get-Command claude -ErrorAction SilentlyContinue) { $found += @{ id = 'claude-code'; label = 'Claude Code' } }
    if (Test-Path -LiteralPath (Join-Path $env:APPDATA 'Claude')) { $found += @{ id = 'claude-desktop'; label = 'Claude Desktop' } }
    if (Get-Command codex -ErrorAction SilentlyContinue) { $found += @{ id = 'codex'; label = 'Codex' } }
    if (Get-Command hermes -ErrorAction SilentlyContinue) { $found += @{ id = 'hermes'; label = 'Hermes' } }
    return $found
}
function Wanted($client, [string]$verb) {
    if ($Register -eq 'none') { return $false }
    if ($Register -eq 'all') { return $true }
    if ($Register -eq 'ask') { return (Ask "  $($client.label)$verb") }
    return (($Register -split ',') | ForEach-Object { $_.Trim() }) -contains $client.id
}
function Connect($client, [string]$python) {
    switch ($client.id) {
        'claude-code' {
            Run 'claude' @('mcp', 'remove', '--scope', 'user', $Name) | Out-Null
            return (Run 'claude' @('mcp', 'add', '--scope', 'user', $Name, '--', $python, '-m', 'kakao_mcp'))
        }
        'claude-desktop' {
            return (SetDesktopEntry ([pscustomobject]@{ command = $python; args = @('-m', 'kakao_mcp') }))
        }
        'codex' {
            Run 'codex' @('mcp', 'remove', $Name) | Out-Null
            return (Run 'codex' @('mcp', 'add', $Name, '--', $python, '-m', 'kakao_mcp'))
        }
        'hermes' {
            Run 'hermes' @('mcp', 'remove', $Name) | Out-Null
            return (Run 'hermes' @('mcp', 'add', $Name, '--command', $python, '--args', '-m', 'kakao_mcp'))
        }
    }
}
function Disconnect($client) {
    switch ($client.id) {
        'claude-code' { return (Run 'claude' @('mcp', 'remove', '--scope', 'user', $Name)) }
        'claude-desktop' { return (SetDesktopEntry $null) }
        'codex' { return (Run 'codex' @('mcp', 'remove', $Name)) }
        'hermes' { return (Run 'hermes' @('mcp', 'remove', $Name)) }
    }
}

# ---------------------------------------------------------------- 제거
if ($Uninstall) {
    Say "KakaoTalk MCP 제거" 'Cyan'
    foreach ($client in (Clients)) {
        if (Wanted $client ' 연결을 지울까요?') {
            if (Disconnect $client) { Say "  $($client.label): 연결을 지웠습니다." 'Green' }
            else { Say "  $($client.label): 지울 연결이 없거나 지우지 못했습니다." 'Yellow' }
        }
    }
    if (-not $InPlace -and (Test-Path -LiteralPath $Target)) {
        StopServers $Target
        Set-Location $env:TEMP
        Remove-Item -LiteralPath $Target -Recurse -Force
        Say "  설치 폴더를 지웠습니다: $Target" 'Green'
    }
    Say "끝났습니다. 열려 있는 AI 도구는 다시 시작해야 반영됩니다."
    exit 0
}

# ---------------------------------------------------------------- 설치
Say "KakaoTalk MCP 설치" 'Cyan'
if (-not (Test-Path -LiteralPath (Join-Path $Source 'python\python.exe')) -or
    -not (Test-Path -LiteralPath (Join-Path $Source 'app\kakao_mcp\server.py'))) {
    Say "이 폴더에 python 폴더와 app 폴더가 없습니다. 압축을 모두 푼 뒤 그 안의 install.cmd 를 실행해 주세요." 'Red'
    exit 1
}
if ($InPlace) { $Target = $Source }
$Target = [IO.Path]::GetFullPath($Target)
if ($Target -ine [IO.Path]::GetFullPath($Source)) {
    Say "1. 파일 복사: $Target"
    StopServers $Target
    New-Item -ItemType Directory -Force -Path $Target | Out-Null
    foreach ($folder in 'python', 'app') {
        & robocopy.exe (Join-Path $Source $folder) (Join-Path $Target $folder) /MIR /NFL /NDL /NJH /NJS /NP /R:2 /W:1 | Out-Null
        if ($LASTEXITCODE -ge 8) { Say "복사하지 못했습니다 ($folder). AI 도구를 모두 닫고 다시 실행해 주세요." 'Red'; exit 1 }
    }
    Get-ChildItem -LiteralPath $Source -File | Copy-Item -Destination $Target -Force
} else {
    Say "1. 이 폴더를 그대로 씁니다: $Target"
}
$python = Join-Path $Target 'python\python.exe'

Say "2. 실행 확인"
$version = (& $python -m kakao_mcp --version 2>&1 | Select-Object -First 1)
if ($LASTEXITCODE -ne 0) { Say "프로그램이 시작되지 않습니다: $version" 'Red'; exit 1 }
Say "  버전 $version" 'Green'
$report = (& $python -m kakao_mcp --diagnose 2>&1) -join "`n"
if ($LASTEXITCODE -eq 0) {
    $kakao = try { ($report | ConvertFrom-Json).kakaotalk_version } catch { '' }
    Say "  카카오톡 PC판을 찾았습니다. $kakao" 'Green'
} else {
    Say "  지금은 카카오톡 PC판이 켜져 있지 않습니다. 쓸 때는 카카오톡을 켜고 로그인해 두세요." 'Yellow'
}

Say "3. AI 도구에 연결"
$clients = @(Clients)
if (-not $clients.Count) { Say "  이 PC에서 Claude Code, Claude Desktop, Codex, Hermes 를 찾지 못했습니다." 'Yellow' }
foreach ($client in $clients) {
    if (Wanted $client '에 연결할까요?') {
        if (Connect $client $python) { Say "  $($client.label): 연결했습니다." 'Green' }
        else { Say "  $($client.label): 연결하지 못했습니다. 아래 직접 연결 방법을 써 주세요." 'Yellow' }
    }
}

Say ""
Say "직접 연결할 때 넣는 값 (다른 AI 도구도 같습니다)" 'Cyan'
Say "  이름   : $Name"
Say "  명령   : $python"
Say "  인자   : -m kakao_mcp"
Say ""
Say "끝났습니다. 열려 있는 AI 도구는 다시 시작해야 새 연결이 보입니다." 'Cyan'
exit 0
