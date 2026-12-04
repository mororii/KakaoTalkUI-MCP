# snippet for dev/ps.py: what the right-click menu of a message offers (names only). The menu is opened
# with a posted click and closed again; no item is pressed.
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class RowMenuProbe {
 [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
 [DllImport("user32.dll")] static extern bool ScreenToClient(IntPtr h,ref POINT p);
 [StructLayout(LayoutKind.Sequential)] struct POINT {public int X,Y;}
 public static bool RightClick(IntPtr h,int sx,int sy){
  POINT p; p.X=sx; p.Y=sy; if(!ScreenToClient(h,ref p)) return false;
  IntPtr at=new IntPtr((p.Y<<16)|(p.X&0xFFFF));
  return PostMessageW(h,0x204,(IntPtr)2,at) && PostMessageW(h,0x205,IntPtr.Zero,at);
 }
}
'@
$processId=[int]$request.process_id
$room=ReadyRoom $request.room
$hwnd=[IntPtr]$room.Current.NativeWindowHandle
$rows=@(Messages @(ChatItems $room))
# "kind":"text" takes the newest visible message that is plain text; otherwise the newest visible one.
$visible=@(ChatItems $room | Where-Object {(VisibleCenter $room $_) -and $_.Current.Name -notmatch '^날짜 '})
if($request.kind -eq 'text'){$visible=@($visible | Where-Object {$parts=BubbleParts $_; @($parts.Bodies).Count -and -not $parts.Photo -and -not $parts.File -and -not $parts.Video})}
$bubble=$visible | Select-Object -Last 1
$out=[ordered]@{rows=$rows.Count;bubble=[bool]$bubble}
if($bubble){
 $part=@($bubble.FindAll($TS::Descendants,(New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty,$CT::Edit)))) | Select-Object -First 1
 $box=if($part){$part.Current.BoundingRectangle}else{$bubble.Current.BoundingRectangle}
 $out.on_text_part=[bool]$part
 $out.clicked=[RowMenuProbe]::RightClick($hwnd,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))
 $popup=WaitFor {@([KakaoMsg]::ProcessWindows($processId,'Qt6103QWindowPopupSaveBits')) | Select-Object -First 1} 1500
 $out.menu_opened=[bool]$popup
 if($popup){
  $menu=$AE::FromHandle([IntPtr]$popup)
  $out.items=@($menu.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition) | Where-Object {$_.Current.Name} | ForEach-Object {"$($_.Current.Name)|$($_.Current.IsEnabled)"} | Select-Object -Unique -First 24)
  [void][KakaoMsg]::Close([IntPtr]$popup)
  Start-Sleep -Milliseconds 200
 }
}
$out.popups_left=@([KakaoMsg]::ProcessWindows($processId,'Qt6103QWindowPopupSaveBits')).Count
$out
