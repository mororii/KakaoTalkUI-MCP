# dev: close the notice board window a stray click opened.
$boards=@(Windows | Where-Object {$_.Current.ClassName -like 'TalkBoardWindow*'})
foreach($board in $boards){try {$board.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close()} catch {}}
Start-Sleep -Milliseconds 600
@{found=$boards.Count;left=@(Windows | Where-Object {$_.Current.ClassName -like 'TalkBoardWindow*'}).Count;classes=@(Windows | ForEach-Object {$_.Current.ClassName -replace '_QMLTYPE_\d+',''})}
