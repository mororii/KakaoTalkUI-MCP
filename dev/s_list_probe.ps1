# snippet: measure a main-window list (friends or chats): classes, rows, timing and wheel step. No names printed.
Add-Type -TypeDefinition @'
using System;using System.Runtime.InteropServices;
public static class DevWheel {
 [DllImport("user32.dll")] static extern IntPtr SendMessageTimeoutW(IntPtr h,uint m,IntPtr w,IntPtr l,uint flags,uint timeout,out IntPtr result);
 public static bool Wheel(IntPtr h,int sx,int sy,int delta){IntPtr r;return SendMessageTimeoutW(h,0x20A,new IntPtr(delta<<16),new IntPtr(unchecked((int)(((uint)(sy&0xFFFF)<<16)|(uint)(sx&0xFFFF)))),2,1000,out r)!=IntPtr.Zero;}
}
'@
$w=Main
$hwnd=[IntPtr]$w.Current.NativeWindowHandle
$res=@{}
$t=[Diagnostics.Stopwatch]::StartNew()
$tabs=@(Children $w | Where-Object {$_.Current.ClassName -like 'TabMenuButton*'})
$res.tabs=@($tabs | ForEach-Object {$sel=$null;$s=if($_.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern,[ref]$sel)){$sel.Current.IsSelected}else{$null};"$($_.Current.Name)|sel=$s"})
$wanted=if($request.tab -eq 'friends'){'친구','Friends'}else{'채팅','Chats'}
$tab=@($tabs | Where-Object {$_.Current.Name -in $wanted})[0]
if(-not $tab){throw 'tab not found'}
$sel=$null
if($tab.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern,[ref]$sel) -and -not $sel.Current.IsSelected){Invoke $tab;Start-Sleep -Milliseconds 300;$res.switched=$true}
$res.tab_ms=$t.ElapsedMilliseconds
$counts=@{}
foreach($e in @(Children $w)){$k=$e.Current.ControlType.ProgrammaticName.Replace('ControlType.','')+'|'+($e.Current.ClassName -replace '_QMLTYPE_\d+(_QML_\d+)?','')+'|off='+$e.Current.IsOffscreen;$counts[$k]=1+[int]$counts[$k]}
$res.classes=@($counts.Keys | Sort-Object | ForEach-Object {"$_ = $($counts[$_])"})
function Rows {
 $cond=[System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,$CT::ListItem)
 $cache=[System.Windows.Automation.CacheRequest]::new()
 $cache.Add($AE::NameProperty);$cache.Add($AE::ClassNameProperty);$cache.Add($AE::BoundingRectangleProperty);$cache.Add($AE::IsOffscreenProperty)
 $scope=$cache.Activate()
 try{ @($w.FindAll($TS::Descendants,$cond)) } finally { $scope.Dispose() }
}
$t.Restart()
$rows=@(Rows)
$res.rows_ms=$t.ElapsedMilliseconds
$res.row_count=$rows.Count
$res.row_classes=@($rows | Group-Object {$_.Cached.ClassName -replace '_QMLTYPE_\d+(_QML_\d+)?',''} | ForEach-Object {"$($_.Name)=$($_.Count)"})
$vis=@($rows | Where-Object {-not $_.Cached.IsOffscreen})
$res.visible=$vis.Count
if($vis.Count -ge 2){
 $r0=$vis[0].Cached.BoundingRectangle;$r1=$vis[-1].Cached.BoundingRectangle
 $res.first_rect=@([int]$r0.Left,[int]$r0.Top,[int]$r0.Width,[int]$r0.Height)
 $res.last_rect=@([int]$r1.Left,[int]$r1.Top,[int]$r1.Width,[int]$r1.Height)
 $res.name_lens=@($vis | Select-Object -First 5 | ForEach-Object {$_.Cached.Name.Length})
 if($request.wheel){
  $anchor=$vis[[int]($vis.Count/2)];$an=$anchor.Cached.Name;$ay=$anchor.Cached.BoundingRectangle.Top
  $x=[int]($r0.Left+$r0.Width/2);$y=[int](($r0.Top+$r1.Bottom)/2)
  $t.Restart()
  $res.wheel_sent=[DevWheel]::Wheel($hwnd,$x,$y,[int]$request.wheel)
  Start-Sleep -Milliseconds 250
  $after=@(Rows)
  $res.wheel_ms=$t.ElapsedMilliseconds
  $same=@($after | Where-Object {$_.Cached.Name -ceq $an})
  $res.anchor_found=$same.Count
  if($same.Count -ge 1){$res.moved_px=[int]($same[0].Cached.BoundingRectangle.Top-$ay)}
  $res.after_visible=@($after | Where-Object {-not $_.Cached.IsOffscreen}).Count
  # scroll back
  [void][DevWheel]::Wheel($hwnd,$x,$y,-[int]$request.wheel)
 }
}
$wr=$w.Current.BoundingRectangle
$res.window=@([int]$wr.Left,[int]$wr.Top,[int]$wr.Width,[int]$wr.Height)
$res
