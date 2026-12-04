# dev probe: label layout of media bubbles. Fields that are not KakaoTalk's own words are masked.
$w=ReadyRoom $request.room
$hwnd=[IntPtr]$w.Current.NativeWindowHandle
ShowQuietly $hwnd
$box=$w.Current.BoundingRectangle
$x=[int]($box.Left+$box.Width/2);$y=[int]($box.Top+$box.Height*0.4)
$step=[int][Math]::Max(240,$box.Height*0.5/0.78)
$known='^(사진|동영상|파일|이모티콘|묶어보내기 \d+장|읽지 않음 \d+|(오전|오후) \d{1,2}:\d{2}|용량 .+|유효기간 .+|저장|열기|폴더 열기|다른 이름으로 저장|만료|삭제된 메시지입니다\.?|\d+(\.\d+)? ?(KB|MB|GB|B))$'
$seen=@{};$rows=@()
for($p=0;$p -lt [int]$request.pages;$p++){
 foreach($it in @(ChatItems $w)){
  $label=[string]$it.Current.Name
  if($seen.ContainsKey($label)){continue};$seen[$label]=$true
  $kids=@($it.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition))
  $media=@($kids | Where-Object {$_.Current.ClassName -match 'ChatLogContent'})
  if(-not $media.Count -and -not $request.all){continue}
  $fields=@($label -split ', ' | ForEach-Object {if($_ -cmatch $known){$_}else{'<'+$_.Length+'>'}})
  $inner=@($kids | ForEach-Object {$c=$_.Current;$n=[string]$c.Name;($c.ClassName -replace '_QMLTYPE_\d+','')+'='+$(if($n -cmatch $known){$n}else{'<'+$n.Length+'>'})})
  $rows+=@{label=($fields -join ' | ');inner=($inner -join ' ; ')}
 }
 if($p+1 -lt [int]$request.pages){WheelStep $hwnd $x $y $step;Start-Sleep -Milliseconds 300}
}
if([int]$request.pages -gt 1){for($i=0;$i -lt 8;$i++){[void][KakaoMsg]::Wheel($hwnd,$x,$y,-30000);Start-Sleep -Milliseconds 60};[void][KakaoMsg]::Nudge($hwnd)}
$rows
