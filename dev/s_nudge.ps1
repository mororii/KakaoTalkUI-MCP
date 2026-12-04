# snippet: nudge the main window size by 2 px and back, report list rows before and after.
Add-Type -TypeDefinition @'
using System;using System.Runtime.InteropServices;
public static class DevMove {
 [StructLayout(LayoutKind.Sequential)] public struct RECT{public int left,top,right,bottom;}
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out RECT r);
 [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h,int x,int y,int w,int ht,bool repaint);
 public static bool Nudge(IntPtr h){RECT r;if(!GetWindowRect(h,out r))return false;int w=r.right-r.left,ht=r.bottom-r.top;
  if(!MoveWindow(h,r.left,r.top,w+2,ht,true))return false;return MoveWindow(h,r.left,r.top,w,ht,true);}
}
'@
InitializeMsg
$w=Main
$list=MainTab $w @('채팅','Chats') 'ChatRoomList'
$trace=@()
$trace+="before rows=$((ListCapture $list).Count)"
$ok=[DevMove]::Nudge([IntPtr]$w.Current.NativeWindowHandle)
foreach($ms in 100,300,600){Start-Sleep -Milliseconds $ms;$trace+="nudge=$ok +${ms}ms rows=$((ListCapture $list).Count) fresh_rows=$((ListCapture (MainList $w 'ChatRoomList')).Count)"}
@{trace=$trace}
