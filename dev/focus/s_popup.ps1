# snippet for dev/ps.py: KakaoTalk's open popup menus (a count), closed with a posted Esc and, failing that, WM_CLOSE.
$processId=[int]$request.process_id
$class='Qt6103QWindowPopupSaveBits'
$before=@([KakaoMsg]::ProcessWindows($processId,$class))
foreach($h in $before){[void][KakaoMsg]::Close([IntPtr]$h)}
Start-Sleep -Milliseconds 400
@{before=$before.Count;after=@([KakaoMsg]::ProcessWindows($processId,$class)).Count;room_ready=[bool](ReadyRoom $request.room)}
