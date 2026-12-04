# snippet: bring the room to the front, then hand the front back in different ways and watch the content.
InitializeInput
InitializeMsg
$w=Room $request.room
$inputs={@([KakaoUia]::FindByClassPrefix($w,'TextObjectTextArea')).Count}
$previous=[KakaoInput]::GetForegroundWindow()
$res=@{before=(& $inputs);how=$request.how}
Front $w
Start-Sleep -Milliseconds ([int]$request.hold)
$res.in_front=(& $inputs)
switch($request.how){
 'plain' { $res.set=[KakaoInput]::SetForegroundWindow($previous) }
 'alt' {
  [KakaoInput]::keybd_event(18,0,0,[UIntPtr]::Zero);[KakaoInput]::keybd_event(18,0,2,[UIntPtr]::Zero)
  $res.set=[KakaoInput]::SetForegroundWindow($previous)
 }
 'alt_only' { [KakaoInput]::keybd_event(18,0,0,[UIntPtr]::Zero);[KakaoInput]::keybd_event(18,0,2,[UIntPtr]::Zero) }
}
$trace=@()
$clock=[Diagnostics.Stopwatch]::StartNew()
while($clock.ElapsedMilliseconds -lt 3000){
 $trace+="$($clock.ElapsedMilliseconds):$(& $inputs)"
 Start-Sleep -Milliseconds 250
}
$res.trace=($trace -join ' ')
$res.fg_is_previous=([KakaoInput]::GetForegroundWindow() -eq $previous)
$res.fg_is_room=([KakaoInput]::GetForegroundWindow() -eq [IntPtr]$w.Current.NativeWindowHandle)
$res
