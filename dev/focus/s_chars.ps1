# snippet for dev/ps.py: which characters, sent as WM_CHAR, end up in the room's input box (the room must be open).
# Tries line-break candidates and an emoji; reports the code points the box then holds, and leaves it empty.
$room=ReadyRoom $request.room
$field=InputBox $room
$value=Value $field
if($value.Current.Value){throw 'the room has a draft; nothing was done'}
$hwnd=OwnWindow $field
if(-not (Press $field)){throw 'could not press the input box'}
Start-Sleep -Milliseconds 150
function Empty {
 for($round=0;$round -lt 4;$round++){
  $left=([string]$value.Current.Value).Length
  if(-not $left){return}
  [void](PostKey $hwnd 0x23 1);[void](PostKey $hwnd 8 ($left+2))
  Start-Sleep -Milliseconds 250
 }
}
$rows=New-Object System.Collections.ArrayList
$cases=[ordered]@{
 'U+2028 line separator'="A$([char]0x2028)B"
 'U+2029 paragraph separator'="A$([char]0x2029)B"
 'U+000A line feed'="A`nB"
 'U+000D carriage return'="A`rB"
 'emoji as two surrogates'="A$([char]::ConvertFromUtf32(0x1F600))B"
}
foreach($name in $cases.Keys){
 [void](PostText $hwnd $cases[$name])
 Start-Sleep -Milliseconds 500
 $now=[string]$value.Current.Value
 [void]$rows.Add([ordered]@{case=$name;holds=(@($now.ToCharArray() | ForEach-Object {'{0:X4}' -f [int]$_}) -join ' ')})
 Empty
}
@{rows=$rows;left_len=([string]$value.Current.Value).Length;room_in_front=([KakaoInput]::GetForegroundWindow() -eq [IntPtr]$room.Current.NativeWindowHandle)}
