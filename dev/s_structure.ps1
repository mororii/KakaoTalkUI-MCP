# dev probe: what a room's bubbles are made of. Pages up $request.pages pages and lists, for every
# item, the masked end of its label and the classes inside it. No message text leaves this script.
$w=ReadyRoom $request.room
$hwnd=[IntPtr]$w.Current.NativeWindowHandle
ShowQuietly $hwnd
$box=$w.Current.BoundingRectangle
$x=[int]($box.Left+$box.Width/2);$y=[int]($box.Top+$box.Height*0.4)
$step=[int][Math]::Max(240,$box.Height*0.5/0.78)
$seen=@{};$rows=@()
function Shape([string]$s){
 $s=$s -replace '사진','<P>' -replace '동영상','<V>' -replace '파일','<F>' -replace '묶음','<B>' -replace '오전','<am>' -replace '오후','<pm>'
 $s -replace '[가-힣]','k' -replace '[A-Za-z]','a' -replace '\d','9'
}
for($p=0;$p -lt [int]$request.pages;$p++){
 foreach($it in @(ChatItems $w)){
  $label=[string]$it.Current.Name
  if($seen.ContainsKey($label)){continue};$seen[$label]=$true
  $classes=@{}
  foreach($c in $it.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition)){
   $k=($c.Current.ClassName -replace '_QMLTYPE_\d+','' -replace '_QML_\d+','');if(-not $k){$k='(none)'}
   $classes[$k]=1+[int]$classes[$k]
  }
  if($label -match '^날짜 '){$rows+=@{page=$p;date=$label};continue}
  $tail=if($label.Length -gt 34){$label.Substring($label.Length-34)}else{$label}
  $r=$it.Current.BoundingRectangle
  $rows+=@{page=$p;len=$label.Length;tail=(Shape $tail);h=[int]$r.Height;classes=(($classes.Keys|Sort-Object|ForEach-Object {"$_*$($classes[$_])"}) -join ' ')}
 }
 WheelStep $hwnd $x $y $step;Start-Sleep -Milliseconds 300
}
for($i=0;$i -lt 8;$i++){[void][KakaoMsg]::Wheel($hwnd,$x,$y,-30000);Start-Sleep -Milliseconds 60}
[void][KakaoMsg]::Nudge($hwnd)
$rows
