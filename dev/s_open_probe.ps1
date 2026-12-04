# snippet: search the self room from the main window and try open methods in order. Records which works.
$steps=@()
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
 $res.search_button=[bool]$button
 if(TryInvoke $button){$field=WaitFor $findField 1500}
 $res.field_after_invoke=[bool]$field
}
if(-not $field){throw 'Search input not found'}
$field=@($field)[0]
$value=Value $field
$previous=$value.Current.Value
$res.previous_len=if($previous){$previous.Length}else{0}
$lookup={[KakaoUia]::FindChatWindows([int]$request.process_id,$request.room)}
$pattern='^(?:(?:팀채팅|그룹채팅|나와의 채팅), )?'+[regex]::Escape($request.room)+', '
$find={[KakaoUia]::FindMatchingSearchItems($w,$request.room,$pattern,$false)}
try {
 $t=[Diagnostics.Stopwatch]::StartNew()
 $value.SetValue($request.room)
 $matches2=@(WaitFor $find 3000)
 $res.match_count=$matches2.Count;$res.match_ms=$t.ElapsedMilliseconds
 $res.fg_after_setvalue=([KakaoInput]::GetForegroundWindow() -eq [IntPtr]$w.Current.NativeWindowHandle)
 if($matches2.Count -ge 1){
  $item=$matches2[0]
  $res.item=Desc $item
  $r=$item.Current.BoundingRectangle
  $x=[int]($r.Left+$r.Width/2);$y=[int]($r.Top+$r.Height/2)
  $hit=$AE::FromPoint([Windows.Point]::new($x,$y))
  $chain=@();$walker=[System.Windows.Automation.TreeWalker]::RawViewWalker;$same=$false
  $cur=$hit
  for($i=0;$i -lt 8 -and $cur;$i++){
   if([System.Windows.Automation.Automation]::Compare($item,$cur)){$same=$true}
   $d=Desc $cur;$chain+=@{type=$d.type;cls=$d.cls;hwnd=$d.hwnd;pid_match=($cur.Current.ProcessId -eq $request.process_id)}
   $cur=$walker.GetParent($cur)
  }
  $res.hit_chain=$chain;$res.hit_same=$same
  # method A: UIA Invoke
  $t.Restart()
  $okA=TryInvoke $item
  $opened=WaitFor $lookup 1200
  $steps+=@{method='uia_invoke';invoked=$okA;opened=[bool]$opened;ms=$t.ElapsedMilliseconds}
  if(-not $opened){
   # method B: posted double click to the Qt window at the item's client point
   $again=@(& $find)
   $steps+=@{method='refind';count=$again.Count}
   if($again.Count -ge 1){
    $item=$again[0];$r=$item.Current.BoundingRectangle
    $x=[int]($r.Left+$r.Width/2);$y=[int]($r.Top+$r.Height/2)
    $origin=[KakaoInput+Point]::new();$origin.X=0;$origin.Y=0
    $hwnd=[IntPtr]$w.Current.NativeWindowHandle
    [void][KakaoInput]::ClientToScreen($hwnd,[ref]$origin)
    $cx=$x-$origin.X;$cy=$y-$origin.Y
    $lp=[IntPtr](($cy -shl 16) -bor ($cx -band 0xFFFF))
    $t.Restart()
    [void][KakaoInput]::PostMessageW($hwnd,0x200,[IntPtr]::Zero,$lp)
    [void][KakaoInput]::PostMessageW($hwnd,0x201,[IntPtr]1,$lp)
    [void][KakaoInput]::PostMessageW($hwnd,0x202,[IntPtr]::Zero,$lp)
    [void][KakaoInput]::PostMessageW($hwnd,0x203,[IntPtr]1,$lp)
    [void][KakaoInput]::PostMessageW($hwnd,0x202,[IntPtr]::Zero,$lp)
    $opened=WaitFor $lookup 2500
    $steps+=@{method='posted_double_click';opened=[bool]$opened;ms=$t.ElapsedMilliseconds;cx=$cx;cy=$cy}
   }
  }
 }
} finally {
 try{ if($previous -cne $request.room -and $value.Current.Value -ceq $request.room){$value.SetValue($previous)} }catch{$res.restore_error=$_.Exception.Message}
}
$res.steps=$steps
$res.rooms_now=@(& $lookup).Count
$res.fg_is_main=([KakaoInput]::GetForegroundWindow() -eq [IntPtr]$w.Current.NativeWindowHandle)
$res
