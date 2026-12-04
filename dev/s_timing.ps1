# snippet: after one wheel, nudge and capture every 50 ms to see when the page is fully exposed.
InitializeMsg
$w=Main
$list=FullList $w @('채팅','Chats') 'ChatRoomList'
$hwnd=[IntPtr]$w.Current.NativeWindowHandle
$view=$list.Current.BoundingRectangle
$x=[int]($view.Left+$view.Width/2);$y=[int]($view.Top+$view.Height/2)
$rows=ListCaptureStable $list
$anchor=ListAnchor $rows
$trace=@("start rows=$($rows.Count) anchorTop=$($anchor.top) viewBottom=$([int]$view.Bottom)")
$clock=[Diagnostics.Stopwatch]::StartNew()
[void][KakaoMsg]::Wheel($hwnd,$x,$y,[int]$request.delta)
for($i=0;$i -lt 9;$i++){
 Start-Sleep -Milliseconds ([int]$request.gap)
 if($request.nudge){[void][KakaoMsg]::Nudge($hwnd)}
 $now=ListCapture $list
 $moved=ListMove $anchor $now
 $last=if($now.Count){$now[-1].top+$now[-1].height}else{0}
 $trace+="t=$($clock.ElapsedMilliseconds) rows=$($now.Count) moved=$moved lastBottom=$last"
}
[void][KakaoMsg]::Wheel($hwnd,$x,$y,-[int]$request.delta)
Start-Sleep -Milliseconds 200
[void][KakaoMsg]::Nudge($hwnd)
@{trace=$trace}
