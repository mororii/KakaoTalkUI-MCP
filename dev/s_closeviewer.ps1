# dev: close any open photo viewer and context menu left by a probe.
$closed=0
foreach($v in @(Windows | Where-Object {$_.Current.ClassName -like 'ChatMediaCollection*'})){$v.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close();$closed++}
Start-Sleep -Milliseconds 300
@{closed=$closed;left=@(Windows | Where-Object {$_.Current.ClassName -like 'ChatMediaCollection*' -or $_.Current.ClassName -like 'MenuWindow*'}).Count;dialogs=@([KakaoMsg]::ProcessWindows([int]$request.process_id,'#32770')).Count}
