# snippet: search the self room, then open by synchronous client mouse messages (no UIA invoke first).
Add-Type -TypeDefinition @'
using System;using System.Runtime.InteropServices;
public static class DevWindowMessage {
 [StructLayout(LayoutKind.Sequential)] public struct Point{public int X,Y;}
 [DllImport("user32.dll")] public static extern bool ScreenToClient(IntPtr h,ref Point p);
 [DllImport("user32.dll")] public static extern IntPtr SendMessageTimeoutW(IntPtr h,uint m,IntPtr w,IntPtr l,uint flags,uint timeout,out IntPtr result);
 public static bool DoubleClick(IntPtr h,int sx,int sy){
  var p=new Point{X=sx,Y=sy};if(!ScreenToClient(h,ref p))return false;
  IntPtr l=new IntPtr((p.Y<<16)|(p.X&65535));IntPtr result;
  foreach(uint m in new uint[]{0x201,0x202,0x203,0x202}){
   if(SendMessageTimeoutW(h,m,m==0x202?IntPtr.Zero:new IntPtr(1),l,2,500,out result)==IntPtr.Zero)return false;
  }
  return true;
 }
}
'@
$w=Main
ChatTab $w
$findField={[KakaoUia]::FindByClassPrefix($w,'TextField') | Select-Object -First 1}
$field=& $findField
$res=@{field_initial=[bool]$field}
if(-not $field){
 $cond=[System.Windows.Automation.OrCondition]::new(
  [System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,'통합검색 Ctrl+F'),
  [System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,'Search Ctrl+F'))
 $button=$w.FindFirst($TS::Descendants,$cond)
 if(TryInvoke $button){$field=WaitFor $findField 1500}
}
if(-not $field){throw 'Search input not found'}
$field=@($field)[0]
$value=Value $field
$previous=$value.Current.Value
$lookup={[KakaoUia]::FindChatWindows([int]$request.process_id,$request.room)}
$pattern='^(?:(?:팀채팅|그룹채팅|나와의 채팅), )?'+[regex]::Escape($request.room)+', '
$find={[KakaoUia]::FindMatchingSearchItems($w,$request.room,$pattern,$false)}
try {
 $t=[Diagnostics.Stopwatch]::StartNew()
 if($previous -cne $request.room){$value.SetValue($request.room)}
 $rows=@(WaitFor $find 3000)
 $res.match_count=$rows.Count;$res.match_ms=$t.ElapsedMilliseconds
 if($rows.Count -eq 1){
  $r=$rows[0].Current.BoundingRectangle
  $x=[int]($r.Left+$r.Width/2);$y=[int]($r.Top+$r.Height/2)
  $t.Restart()
  $res.sent=[DevWindowMessage]::DoubleClick([IntPtr]$w.Current.NativeWindowHandle,$x,$y)
  $opened=WaitFor $lookup 2500
  $res.opened=[bool]$opened;$res.open_ms=$t.ElapsedMilliseconds
 }
} finally {
 try{ if($previous -cne $request.room -and $value.Current.Value -ceq $request.room){$value.SetValue($previous)} }catch{$res.restore_error=$_.Exception.Message}
}
$res.rooms_now=@(& $lookup).Count
$res.fg_is_main=([KakaoInput]::GetForegroundWindow() -eq [IntPtr]$w.Current.NativeWindowHandle)
$res
