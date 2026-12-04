# snippet: apply wheel deltas in order and print row geometry after each (no text).
InitializeMsg
$w=Main
$list=if($request.tab -eq 'friends'){MainTab $w @('친구','Friends') 'ContactList'}else{MainTab $w @('채팅','Chats') 'ChatRoomList'}
$hwnd=[IntPtr]$w.Current.NativeWindowHandle
$view=$list.Current.BoundingRectangle
$x=[int]($view.Left+$view.Width/2);$y=[int]($view.Top+$view.Height/2)
$trace=@()
$show={param($label)
 $rows=ListCapture $list
 $tops=@($rows | ForEach-Object {$_.top})
 "$label rows=$($rows.Count) first=$(if($tops.Count){$tops[0]}) last=$(if($tops.Count){$tops[-1]}) lens=$(@($rows | Select-Object -First 3 | ForEach-Object {$_.name.Length}) -join ',')"
}
$trace+=& $show 'start'
foreach($d in @($request.deltas)){
 $ok=[KakaoMsg]::Wheel($hwnd,$x,$y,[int]$d)
 Start-Sleep -Milliseconds 300
 $trace+=& $show "d=$d@300"
 Start-Sleep -Milliseconds 700
 $trace+=& $show "d=$d@1000"
}
@{trace=$trace;view="$([int]$view.Top),$([int]$view.Height)"}
