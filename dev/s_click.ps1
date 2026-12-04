# dev probe: click the newest photo row of a room and say which windows appear (class names only). Closes them.
$w=ReadyRoom $request.room
$band=LogBand $w
ShowQuietly $band.hwnd
$rows=@(LogRows (LogSpans (LogEntries $w) $band $true))
$log=@();$target=$null
for($p=0;$p -lt 12 -and -not $target;$p++){
 $target=@($rows | Where-Object {$_.kind -eq 'photo' -and $_.box.Top -ge $band.top -and $_.box.Bottom -le $band.bottom}) | Select-Object -Last 1
 if($target){break}
 $page=LogPage $w $band $rows 300
 if(-not $page.moved){break}
 $rows=$page.rows
}
if(-not $target){return @{log=@('no photo row fully in view')}}
$before=@(Windows | ForEach-Object {$_.Current.ClassName})
$box=$target.box
$log+="row $($target.time) box=$([int]$box.Left),$([int]$box.Top) $([int]$box.Width)x$([int]$box.Height) band=$([int]$band.top)..$([int]$band.bottom)"
foreach($try in 'center','left17','invoke','double'){
 $x=[int]($box.Left+$box.Width/2);$y=[int]($box.Top+$box.Height/2)
 if($try -eq 'left17'){$x=[int]($box.Left+[Math]::Min($box.Width*0.17,64));$y=[int]($box.Top+30)}
 $sent=$null
 if($try -eq 'invoke'){$sent=TryInvoke $target.element}
 elseif($try -eq 'double'){$sent=[KakaoMsg]::DoubleClick($band.hwnd,$x,$y)}
 else{$sent=[KakaoMsg]::PostClick($band.hwnd,$x,$y)}
 $deadline=[DateTime]::UtcNow.AddMilliseconds(3000);$new=@()
 while([DateTime]::UtcNow -lt $deadline){
  $new=@(Windows | ForEach-Object {$_.Current.ClassName} | Where-Object {$_ -notin $before})
  if($new.Count){break}
  Start-Sleep -Milliseconds 100
 }
 $log+="$try at $x,$y sent=$sent new windows: $($new -join ', ')"
 if($new.Count){
  Start-Sleep -Milliseconds 700
  foreach($viewer in @(Windows | Where-Object {$_.Current.ClassName -notin $before})){
   $info=try {ViewerInfo $viewer} catch {$null}
   $log+="  window $($viewer.Current.ClassName) iso=$($info.iso) total=$($info.total)"
   try {$viewer.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close()} catch {$log+='  close failed'}
  }
  Start-Sleep -Milliseconds 500
  break
 }
}
for($i=0;$i -lt 6;$i++){[void][KakaoMsg]::Wheel($band.hwnd,$band.x,$band.y,-30000);Start-Sleep -Milliseconds 60}
[void][KakaoMsg]::Nudge($band.hwnd)
@{log=$log}
