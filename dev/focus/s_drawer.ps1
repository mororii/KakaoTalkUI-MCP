# snippet for dev/ps.py: press the room's participant button with a posted click and watch what opens.
Add-Type -TypeDefinition @'
using System;using System.Collections.Generic;using System.Runtime.InteropServices;using System.Text;
public static class FD {
 delegate bool EnumProc(IntPtr h,IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb,IntPtr l);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h,uint cmd);
 [DllImport("user32.dll")] public static extern IntPtr GetLastActivePopup(IntPtr h);
 public static long[] Owned(int pid,IntPtr room){
  var rows=new List<long>();
  EnumWindows((h,l)=>{uint p;GetWindowThreadProcessId(h,out p);if(p==pid&&h!=room&&IsWindowVisible(h)){
   IntPtr o=h;for(int i=0;i<5;i++){o=GetWindow(o,4);if(o==IntPtr.Zero)break;if(o==room){rows.Add(h.ToInt64());break;}}}return true;},IntPtr.Zero);
  return rows.ToArray();
 }
}
'@
$w=ReadyRoom $request.room
$hwnd=[IntPtr]$w.Current.NativeWindowHandle
$processId=[int]$request.process_id
$before=@([FD]::Owned($processId,$hwnd))
$button=[KakaoUia]::FindDrawerButton($w)
if(-not $button){throw 'no participant button'}
$timeline=New-Object System.Collections.ArrayList
$clock=[Diagnostics.Stopwatch]::StartNew()
$pressed=Press $button
for($i=0;$i -lt 12;$i++){
 $owned=@([FD]::Owned($processId,$hwnd) | Where-Object {$_ -notin $before})
 $popup=OwnedPopup
 [void]$timeline.Add([ordered]@{ms=[int]$clock.ElapsedMilliseconds;new_owned=$owned.Count;last_active_is_room=([FD]::GetLastActivePopup($hwnd) -eq $hwnd)
  owned_popup=[bool]$popup;names_in_room=@([KakaoUia]::FindParticipantNames($w,$true)).Count
  names_in_new=$(if($owned.Count -eq 1){@([KakaoUia]::FindParticipantNames([System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$owned[0]),$false)).Count}else{-1})})
 Start-Sleep -Milliseconds 100
}
$owned=@([FD]::Owned($processId,$hwnd) | Where-Object {$_ -notin $before})
$closed=$null
if($owned.Count -eq 1){
 $element=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$owned[0])
 $class=$element.Current.ClassName
 $pattern=$null
 if($element.TryGetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern,[ref]$pattern)){$pattern.Close()}
 $gone=WaitFor {if(-not @([FD]::Owned($processId,$hwnd) | Where-Object {$_ -notin $before}).Count){$true}} 1500
 $closed=@{class=$class;closed=[bool]$gone}
} elseif(@([KakaoUia]::FindParticipantNames($w,$true)).Count){
 $again=Press $button
 Start-Sleep -Milliseconds 500
 $closed=@{drawer_pressed_again=$again;names_left=@([KakaoUia]::FindParticipantNames($w,$true)).Count}
}
@{pressed=$pressed;timeline=$timeline;close=$closed;front_is_kakao=([KakaoInput]::GetForegroundWindow() -eq $hwnd)}
