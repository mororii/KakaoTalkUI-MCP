param([string]$Image = 'KakaoTalkUI')
# What screen a program is showing, on the desktop this runs on: control counts, and the names of its
# buttons, check boxes and tabs when they are ordinary interface words. Never text fields, list rows or titles.
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$safe = '^(로그인|QR.{0,12}|자동.{0,8}|친구|채팅|오픈채팅|쇼핑|더보기|설정|잠금.{0,8}|비밀번호.{0,10}|확인|취소|닫기|최소화|최대화|검색|통합검색|계정.{0,10}|카카오계정.{0,12}|새로운 채팅|Login|Log in|Friends|Chats|More|Settings|Close|Minimize|Maximize|Search|OK|Cancel)$'
$pids = @(Get-Process -Name $Image -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$root = [Windows.Automation.AutomationElement]::RootElement
$tops = $root.FindAll([Windows.Automation.TreeScope]::Children, [Windows.Automation.Condition]::TrueCondition)
$out = @()
foreach ($top in $tops) {
  if ($pids -notcontains $top.Current.ProcessId) { continue }
  $box = $top.Current.BoundingRectangle
  $all = $top.FindAll([Windows.Automation.TreeScope]::Descendants, [Windows.Automation.Condition]::TrueCondition)
  $types = @{}; $words = New-Object System.Collections.Generic.List[string]; $other = 0
  foreach ($one in $all) {
    $type = $one.Current.ControlType.ProgrammaticName -replace '^ControlType\.', ''
    $types[$type] = 1 + [int]$types[$type]
    if ($type -in 'Button', 'CheckBox', 'TabItem', 'RadioButton', 'Hyperlink') {
      $name = [string]$one.Current.Name
      if ($name -match $safe) { if (-not $words.Contains($name)) { $words.Add($name) } } elseif ($name) { $other++ }
    }
  }
  $out += [pscustomobject]@{ class = $top.Current.ClassName; size = "$([int]$box.Width)x$([int]$box.Height)"
    offscreen = $top.Current.IsOffscreen; controls = $all.Count; types = $types; interface_words = $words; other_named_buttons = $other }
}
[pscustomobject]@{ programs = $pids.Count; windows = $out } | ConvertTo-Json -Depth 5 -Compress
