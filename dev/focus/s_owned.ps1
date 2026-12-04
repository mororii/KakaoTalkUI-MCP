# snippet for dev/ps.py: the room's state and KakaoTalk's visible top-level windows (classes only, no titles).
Add-Type -TypeDefinition @'
using System;using System.Collections.Generic;using System.Runtime.InteropServices;using System.Text;
public static class FW {
 delegate bool EnumProc(IntPtr h,IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb,IntPtr l);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h,uint cmd);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassNameW(IntPtr h,StringBuilder s,int n);
 public static string[] List(int pid,IntPtr room){
  var rows=new List<string>();
  EnumWindows((h,l)=>{uint p;GetWindowThreadProcessId(h,out p);if(p==pid&&IsWindowVisible(h)){
   var s=new StringBuilder(128);GetClassNameW(h,s,128);IntPtr o=GetWindow(h,4);
   rows.Add(s+" owner="+(o==IntPtr.Zero?"none":o==room?"ROOM":"other")+(h==room?" (the room)":""));}return true;},IntPtr.Zero);
  return rows.ToArray();
 }
}
'@
$w=Room $request.room
$hwnd=[IntPtr]$w.Current.NativeWindowHandle
$popup=OwnedPopup
$inside=@([KakaoUia]::FindParticipantNames($w,$true)).Count
$result=@{enabled=$w.Current.IsEnabled;owned_popup=if($popup){$popup.Current.ClassName}else{$null};names_inside_room=$inside;windows=[FW]::List([int]$request.process_id,$hwnd)}
if($request.close_popup -and $popup){
 $pattern=$null
 if($popup.TryGetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern,[ref]$pattern)){$pattern.Close();Start-Sleep -Milliseconds 400}
 $result.after_close=[FW]::List([int]$request.process_id,$hwnd)
 $result.popup_after=[bool](OwnedPopup)
}
$result
