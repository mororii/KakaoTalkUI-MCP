# snippet for dev/ps.py: is the window that takes an input box's messages the room's own top-level window?
# (EnterDraft compares it with the window in front to decide between typing and setting.) Nothing is typed.
$room=ReadyRoom $request.room
$field=InputBox $room
$own=OwnWindow $field
$top=[IntPtr]$room.Current.NativeWindowHandle
@{own_is_room_window=($own -eq $top);own_is_zero=($own -eq [IntPtr]::Zero);in_front_now=(InFront $own)
  room_is_front_now=([KakaoInput]::GetForegroundWindow() -eq $top)}
