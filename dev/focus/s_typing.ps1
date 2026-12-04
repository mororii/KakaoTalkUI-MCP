# snippet for dev/ps.py: type texts of given shapes into the room's input box with TypeInto, time them, check what
# the box then holds, and leave it empty (the room must be open and have no draft). Nothing is sent.
#   request.shapes = [[lines, characters per line], ...]   default: 8x40, 32x40, 105x40
#   request.front = true: do it again with the room put in front (takes the keyboard for those seconds;
#                         only for a PC nobody is typing on)
# For each text also the time to set it through UI Automation instead. The box is emptied that way too,
# with the guard on while the room is meant to stay behind. "covered" says whether the window in front
# hides the whole room.
Add-Type -TypeDefinition @'
using System;using System.Runtime.InteropServices;
public static class TypingProbe {
 [StructLayout(LayoutKind.Sequential)] struct RECT{public int l,t,r,b;}
 [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h,out RECT r);
 public static bool Covers(IntPtr top,IntPtr under){
  RECT a,b;if(top==under||!GetWindowRect(top,out a)||!GetWindowRect(under,out b))return false;
  return a.l<=b.l&&a.t<=b.t&&a.r>=b.r&&a.b>=b.b;
 }
}
'@
$room=ReadyRoom $request.room
$field=InputBox $room
if((Value $field).Current.Value){throw 'the room has a draft; nothing was done'}
$hwnd=[IntPtr]$room.Current.NativeWindowHandle
$processId=[int]$request.process_id
$user=[KakaoInput]::GetForegroundWindow()
$shapes=if($request.shapes){@($request.shapes)}else{@(@(8,40),@(32,40),@(105,40))}
$states=@('behind');if($request.front){$states+='front'}
$rows=New-Object System.Collections.ArrayList
try {
 foreach($state in $states){
  if($state -eq 'front'){[void][KakaoMsg]::Unguard();[void][KakaoMsg]::ToFront($hwnd);Start-Sleep -Milliseconds 400}
  else{[KakaoMsg]::Guard($user,$processId)}
  foreach($shape in $shapes){
   $lines=[int]$shape[0];$width=[int]$shape[1]
   $text=(@(1..$lines) | ForEach-Object {("$_ 가나다라마바사아자차카타파하 0123456789 abcdefghij "*40).Substring(0,$width)}) -join "`n"
   $front=[KakaoInput]::GetForegroundWindow()
   $row=[ordered]@{state=$state;in_front=($front -eq $hwnd);covered=[TypingProbe]::Covers($front,$hwnd);lines=$lines;chars=$text.Length}
   $clock=[Diagnostics.Stopwatch]::StartNew()
   $row.typed=[bool](TypeInto $field $text)
   $row.type_ms=[int]$clock.ElapsedMilliseconds
   $row.same=([string](Value $field).Current.Value -ceq $text)
   (Value $field).SetValue('');Start-Sleep -Milliseconds 250
   $clock.Restart()
   (Value $field).SetValue($text)
   $row.set_ms=[int]$clock.ElapsedMilliseconds
   $row.set_same=([string](Value $field).Current.Value -ceq $text)
   (Value $field).SetValue('');Start-Sleep -Milliseconds 250
   [void]$rows.Add($row)
  }
 }
} finally {
 [void][KakaoMsg]::Unguard()
 if(([string](Value $field).Current.Value).Length){(Value $field).SetValue('')}
 [void][KakaoMsg]::GiveBack($user,$processId)
}
@{rows=$rows;left_at_end=([string](Value $field).Current.Value).Length;room_in_front_at_end=([KakaoInput]::GetForegroundWindow() -eq $hwnd)}
