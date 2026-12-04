# snippet: does laying the room window out again expose its content? (counts only)
InitializeMsg
$w=Room $request.room
$hwnd=[IntPtr]$w.Current.NativeWindowHandle
$count={@(Children $w).Count}
$res=@{before=(& $count);input_before=@([KakaoUia]::FindByClassPrefix($w,'TextObjectTextArea')).Count}
if($request.nudge){$res.nudged=[KakaoMsg]::Nudge($hwnd)}
foreach($ms in 100,400,900){Start-Sleep -Milliseconds ($ms/2);$res["after_$ms"]=(& $count)}
$res.input_after=@([KakaoUia]::FindByClassPrefix($w,'TextObjectTextArea')).Count
$res.items_after=@(ChatItems $w).Count
$res
