# dev probe: what the newest photo rows of a room are made of (class names and sizes only).
$w=ReadyRoom $request.room
$band=LogBand $w
ShowQuietly $band.hwnd
$rows=@(LogRows (LogSpans (LogEntries $w) $band $true))
$found=@();$seen=@{}
for($p=0;$p -lt [int]$request.pages;$p++){
 foreach($row in $rows){
  if($row.kind -notin 'photo','bundle','video'){continue}
  $key="$($row.time)|$([int]$row.box.Width)x$([int]$row.box.Height)|$($row.label.Length)"
  if($seen[$key]){continue};$seen[$key]=1
  $all=@($row.item.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition))
  $classes=@($all | ForEach-Object {"$($_.Current.ClassName -replace '_QMLTYPE_\d+','')/$($_.Current.ControlType.ProgrammaticName -replace 'ControlType\.','')"} | Group-Object | ForEach-Object {"$($_.Name)*$($_.Count)"}) -join ' '
  $names=@($all | Where-Object {$_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button -or $_.Current.ClassName -like '*Button*'} | ForEach-Object {$_.Current.Name}) -join '|'
  $invoke=$null;$can=$row.element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$invoke)
  $found+="$($row.time) $($row.kind) count=$($row.count) me=$($row.outgoing) box=$([int]$row.box.Left),$([int]$row.box.Top) $([int]$row.box.Width)x$([int]$row.box.Height) enabled=$($row.element.Current.IsEnabled) offscreen=$($row.element.Current.IsOffscreen) invoke=$can buttons=[$names] :: $classes"
 }
 $page=LogPage $w $band $rows $band.page
 if(-not $page.moved){break}
 $rows=$page.rows
}
for($i=0;$i -lt 6;$i++){[void][KakaoMsg]::Wheel($band.hwnd,$band.x,$band.y,-30000);Start-Sleep -Milliseconds 60}
[void][KakaoMsg]::Nudge($band.hwnd)
@{band="$([int]$band.top)..$([int]$band.bottom)";rows=$found}
