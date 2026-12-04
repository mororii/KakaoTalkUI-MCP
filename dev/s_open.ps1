# snippet: search the self room, then open with a chosen method. $request.method: real | send | send_move | enter
Add-Type -TypeDefinition @'
using System;using System.Runtime.InteropServices;
public static class DevWindowMessage {
 [StructLayout(LayoutKind.Sequential)] public struct Point{public int X,Y;}
 [DllImport("user32.dll")] public static extern bool ScreenToClient(IntPtr h,ref Point p);
 [DllImport("user32.dll")] public static extern IntPtr SendMessageTimeoutW(IntPtr h,uint m,IntPtr w,IntPtr l,uint flags,uint timeout,out IntPtr result);
 [DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
 public static bool Mouse(IntPtr h,int sx,int sy,uint[] messages,int gapMs){
  var p=new Point{X=sx,Y=sy};if(!ScreenToClient(h,ref p))return false;
  IntPtr l=new IntPtr((p.Y<<16)|(p.X&65535));IntPtr result;
  foreach(uint m in messages){
   IntPtr w=(m==0x201||m==0x203)?new IntPtr(1):IntPtr.Zero;
   if(SendMessageTimeoutW(h,m,w,l,2,500,out result)==IntPtr.Zero)return false;
   if(gapMs>0)System.Threading.Thread.Sleep(gapMs);
  }
  return true;
 }
 public static void Key(IntPtr h,uint vk){PostMessageW(h,0x100,new IntPtr(vk),new IntPtr(1));PostMessageW(h,0x101,new IntPtr(vk),new IntPtr(unchecked((int)0xC0000001)));}
}
'@
$w=Main
ChatTab $w
$findField={[KakaoUia]::FindByClassPrefix($w,'TextField') | Select-Object -First 1}
$field=& $findField
$res=@{field_initial=[bool]$field;method=$request.method}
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
$anyRooms={@([KakaoUia]::GetRooms([int]$request.process_id)).Count}
$res.rooms_before=& $anyRooms
$pattern='^(?:(?:팀채팅|그룹채팅|나와의 채팅), )?'+[regex]::Escape($request.room)+', '
$find={[KakaoUia]::FindMatchingSearchItems($w,$request.room,$pattern,$false)}
$hwnd=[IntPtr]$w.Current.NativeWindowHandle
try {
 $t=[Diagnostics.Stopwatch]::StartNew()
 if($previous -cne $request.room){$value.SetValue($request.room)}
 $rows=@(WaitFor $find 3000)
 $res.match_count=$rows.Count;$res.match_ms=$t.ElapsedMilliseconds
 if($request.settle_ms){Start-Sleep -Milliseconds ([int]$request.settle_ms);$rows=@(& $find);$res.match_count_settled=$rows.Count}
 if($rows.Count -eq 1){
  $item=$rows[0]
  $r=$item.Current.BoundingRectangle
  $res.item_rect=@([int]$r.Left,[int]$r.Top,[int]$r.Width,[int]$r.Height)
  $x=[int]($r.Left+$r.Width/2);$y=[int]($r.Top+$r.Height/2)
  $t.Restart()
  switch($request.method){
   'real' { Front $w; Click $item $true }
   'send' { $res.sent=[DevWindowMessage]::Mouse($hwnd,$x,$y,[uint32[]]@(0x201,0x202,0x203,0x202),0) }
   'send_move' { $res.sent=[DevWindowMessage]::Mouse($hwnd,$x,$y,[uint32[]]@(0x200,0x201,0x202,0x203,0x202),30) }
   'enter' { $res.sent=[DevWindowMessage]::Mouse($hwnd,$x,$y,[uint32[]]@(0x200,0x201,0x202),30); Start-Sleep -Milliseconds 150; [DevWindowMessage]::Key($hwnd,13) }
   'key_only' { [DevWindowMessage]::Key($hwnd,40); Start-Sleep -Milliseconds 120; [DevWindowMessage]::Key($hwnd,13) }
  }
  $opened=WaitFor $lookup 2500
  $res.opened=[bool]$opened;$res.open_ms=$t.ElapsedMilliseconds
 }
} finally {
 try{ if($previous -cne $request.room -and $value.Current.Value -ceq $request.room){$value.SetValue($previous)} }catch{$res.restore_error=$_.Exception.Message}
}
$res.rooms_after=& $anyRooms
$res.fg_is_main=([KakaoInput]::GetForegroundWindow() -eq $hwnd)
$res
