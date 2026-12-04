# Types the lock-mode code (from the environment, never printed or stored) into KakaoTalk's lock screen with
# window messages, on the desktop this runs on. One key first: nothing more is typed unless the screen reacted.
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class LockMsg { [DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr h, uint m, IntPtr w, IntPtr l); }
'@
$code = $env:KAKAO_LOCK
if ($code -notmatch '^\d{4}$') { 'no code given'; exit 2 }
$ids = @(Get-Process -Name KakaoTalkUI -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
function Main {
  $root = [Windows.Automation.AutomationElement]::RootElement
  foreach ($top in $root.FindAll([Windows.Automation.TreeScope]::Children, [Windows.Automation.Condition]::TrueCondition)) {
    if ($ids -contains $top.Current.ProcessId -and $top.Current.ClassName -like 'MainWindow*') { return $top }
  }
}
function State($w) {
  $all = $w.FindAll([Windows.Automation.TreeScope]::Descendants, [Windows.Automation.Condition]::TrueCondition)
  $edits = @($all | Where-Object { $_.Current.ControlType.ProgrammaticName -eq 'ControlType.Edit' })
  $locked = [bool](@($all | Where-Object { $_.Current.Name -eq '잠금모드 상태입니다' }).Count)
  $lists = @($all | Where-Object { $_.Current.ControlType.ProgrammaticName -match 'List$' }).Count
  $flags = ($edits | ForEach-Object { "$([int]$_.Current.IsEnabled)$([int]$_.Current.HasKeyboardFocus)" }) -join ' '
  [pscustomobject]@{ locked = $locked; lists = $lists; edits = $flags; first = ($edits | Select-Object -First 1) }
}
function Key([IntPtr]$h, [char]$c) { [void][LockMsg]::PostMessageW($h, 0x0102, [IntPtr][int]$c, [IntPtr]1) }
$w = Main
if (-not $w) { 'main window not found'; exit 3 }
$h = [IntPtr]$w.Current.NativeWindowHandle
$before = State $w
"before: locked=$($before.locked) lists=$($before.lists) boxes(enabled,focus)=$($before.edits)"
if (-not $before.locked) { 'not locked: nothing typed'; exit 0 }
Key $h $code[0]; Start-Sleep -Milliseconds 400
$one = State $w
"after one key: boxes=$($one.edits)"
if ($one.edits -eq $before.edits) {
  try { $before.first.SetFocus() } catch { "focus: $($_.Exception.Message)" }
  Start-Sleep -Milliseconds 300
  $focused = State $w
  "after focusing the first box: boxes=$($focused.edits)"
  Key $h $code[0]; Start-Sleep -Milliseconds 400
  $one = State $w
  "after one key again: boxes=$($one.edits)"
  if ($one.edits -eq $focused.edits) { 'the screen does not react to typed keys: stopped after one key'; exit 4 }
}
foreach ($c in $code.Substring(1).ToCharArray()) { Key $h $c; Start-Sleep -Milliseconds 200 }
$deadline = (Get-Date).AddSeconds(8)
do { Start-Sleep -Milliseconds 400; $w = Main; $after = State $w } while ($after.locked -and (Get-Date) -lt $deadline)
"after four keys: locked=$($after.locked) lists=$($after.lists) boxes=$($after.edits)"
