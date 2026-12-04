# snippet for dev/ps.py: time TypeInto on the room's input box (the room must be open) and leave it empty.
$room=ReadyRoom $request.room
$field=InputBox $room
if((Value $field).Current.Value){throw 'the room has a draft; nothing was done'}
$hwnd=[IntPtr]$room.Current.NativeWindowHandle
$rows=New-Object System.Collections.ArrayList
foreach($text in @('abc 가나다 123','','[MCP 테스트] 글자 입력 점검 가나다라마바사','')){
 $clock=[Diagnostics.Stopwatch]::StartNew()
 $typed=TypeInto $field $text
 [void]$rows.Add([ordered]@{want_len=$text.Length;typed=[bool]$typed;ms=[int]$clock.ElapsedMilliseconds;now_len=([string](Value $field).Current.Value).Length})
}
@{room_in_front=([KakaoInput]::GetForegroundWindow() -eq $hwnd);rows=$rows}
