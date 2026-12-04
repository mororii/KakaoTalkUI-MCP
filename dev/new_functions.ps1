function InitializeMsg {
 if('KakaoMsg' -as [type]){return}
 Add-Type -TypeDefinition @'
using System;using System.Collections.Generic;using System.Runtime.InteropServices;using System.Text;using System.Threading;
public static class KakaoMsg {
 [StructLayout(LayoutKind.Sequential)] struct Point{public int X,Y;}
 delegate bool EnumProc(IntPtr h,IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb,IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent,EnumProc cb,IntPtr l);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int cmd);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassNameW(IntPtr h,StringBuilder s,int n);
 [DllImport("user32.dll")] static extern bool ScreenToClient(IntPtr h,ref Point p);
 [DllImport("user32.dll")] static extern IntPtr SendMessageTimeoutW(IntPtr h,uint m,IntPtr w,IntPtr l,uint flags,uint timeout,out IntPtr result);
 [DllImport("user32.dll",CharSet=CharSet.Unicode,EntryPoint="SendMessageTimeoutW")] static extern IntPtr SendTextTimeout(IntPtr h,uint m,IntPtr w,string l,uint flags,uint timeout,out IntPtr result);
 [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
 [DllImport("user32.dll")] static extern IntPtr GetDlgItem(IntPtr h,int id);
 static string Class(IntPtr h){var s=new StringBuilder(128);GetClassNameW(h,s,128);return s.ToString();}
 static IntPtr ClientPoint(IntPtr h,int sx,int sy){var p=new Point{X=sx,Y=sy};if(!ScreenToClient(h,ref p))throw new InvalidOperationException("Window point unavailable");return new IntPtr((p.Y<<16)|(p.X&65535));}
 static bool Send(IntPtr h,uint m,IntPtr w,IntPtr l){IntPtr r;return SendMessageTimeoutW(h,m,w,l,2,1000,out r)!=IntPtr.Zero;}
 // Mouse messages go straight to the Qt window: no real cursor, works while another app is in front.
 public static bool DoubleClick(IntPtr h,int sx,int sy){
  IntPtr l=ClientPoint(h,sx,sy);
  foreach(uint m in new uint[]{0x200,0x201,0x202,0x203,0x202}){
   if(!Send(h,m,(m==0x201||m==0x203)?new IntPtr(1):IntPtr.Zero,l))return false;
   Thread.Sleep(30);
  }
  return true;
 }
 // Posted (not sent) so a click that opens a modal dialog cannot block the caller.
 public static bool PostClick(IntPtr h,int sx,int sy){
  IntPtr l=ClientPoint(h,sx,sy);
  return PostMessageW(h,0x200,IntPtr.Zero,l)&&PostMessageW(h,0x201,new IntPtr(1),l)&&PostMessageW(h,0x202,IntPtr.Zero,l);
 }
 public static bool Wheel(IntPtr h,int sx,int sy,int delta){
  return Send(h,0x20A,new IntPtr(delta<<16),new IntPtr(unchecked((int)(((uint)(sy&0xFFFF)<<16)|(uint)(sx&0xFFFF)))));
 }
 public static long[] ProcessWindows(int pid,string cls){
  var found=new List<long>();
  EnumWindows((h,l)=>{uint p;GetWindowThreadProcessId(h,out p);if(p==pid&&IsWindowVisible(h)&&Class(h)==cls)found.Add(h.ToInt64());return true;},IntPtr.Zero);
  return found.ToArray();
 }
 // Standard Windows file dialog: file name edit lives in combo 0x47C, Open is IDOK.
 public static bool PickFile(IntPtr dialog,string path){
  IntPtr combo=GetDlgItem(dialog,0x47C),edit=IntPtr.Zero,result;
  EnumChildWindows(combo==IntPtr.Zero?dialog:combo,(h,l)=>{if(Class(h)=="Edit"){edit=h;return false;}return true;},IntPtr.Zero);
  IntPtr ok=GetDlgItem(dialog,1);
  if(edit==IntPtr.Zero||ok==IntPtr.Zero)return false;
  if(SendTextTimeout(edit,0x0C,IntPtr.Zero,path,2,2000,out result)==IntPtr.Zero)return false;
  return PostMessageW(ok,0xF5,IntPtr.Zero,IntPtr.Zero);
 }
 public static bool Close(IntPtr h){return PostMessageW(h,0x10,IntPtr.Zero,IntPtr.Zero);}
}
'@
}
function StableBox($element,[int]$timeout=1500){
 # A row keeps moving while the list lays out; wait until its box holds still.
 $deadline=[DateTime]::UtcNow.AddMilliseconds($timeout);$last=$null;$same=0
 while($true){
  $box=$element.Current.BoundingRectangle
  if($null -ne $last -and -not $box.IsEmpty -and $box.Equals($last)){$same++;if($same -ge 4){return $box}}else{$same=0}
  $last=$box
  if([DateTime]::UtcNow -ge $deadline){return $box}
  Start-Sleep -Milliseconds 60
 }
}
function ShowQuietly([IntPtr]$hwnd){
 if([KakaoMsg]::IsIconic($hwnd)){[void][KakaoMsg]::ShowWindow($hwnd,4);Start-Sleep -Milliseconds 250}
}
function OpenRowByMessage($w,$item,$lookup){
 $hwnd=[IntPtr]$w.Current.NativeWindowHandle
 ShowQuietly $hwnd
 $box=StableBox $item 1500
 if($box.IsEmpty -or $item.Current.IsOffscreen){return $null}
 if(-not [KakaoMsg]::DoubleClick($hwnd,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))){return $null}
 WaitFor $lookup 2500
}
function MainList($w,[string]$prefix){
 @([KakaoUia]::FindByClassPrefix($w,$prefix) | Where-Object {$_.Current.ControlType -eq [System.Windows.Automation.ControlType]::List}) | Select-Object -First 1
}
function MainTab($w,[string[]]$names,[string]$listPrefix){
 $list=MainList $w $listPrefix
 if($list){return $list}
 $tab=@(Children $w | Where-Object {$_.Current.ClassName -like 'TabMenuButton*' -and $_.Current.Name -in $names}) | Select-Object -First 1
 if(-not $tab){throw 'KakaoTalk main tab not found'}
 Invoke $tab
 $list=WaitFor {MainList $w $listPrefix} 2500
 if(-not $list){throw 'KakaoTalk list did not open'}
 @($list)[0]
}
function SearchField($w,[bool]$open){
 $find={[KakaoUia]::FindByClassPrefix($w,'TextField') | Select-Object -First 1}
 $field=& $find
 if($field -or -not $open){return $field}
 $cond=[System.Windows.Automation.OrCondition]::new(
  [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'통합검색 Ctrl+F'),
  [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'Search Ctrl+F'))
 $button=$w.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$cond)
 if(TryInvoke $button){$field=WaitFor $find 1500}
 if($field){@($field)[0]}
}
function ListCapture($list){
 $AE=[System.Windows.Automation.AutomationElement];$CT=[System.Windows.Automation.ControlType]
 $cond=[System.Windows.Automation.OrCondition]::new(
  [System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,$CT::ListItem),
  [System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,$CT::Button))
 $cache=[System.Windows.Automation.CacheRequest]::new()
 foreach($p in $AE::NameProperty,$AE::ClassNameProperty,$AE::BoundingRectangleProperty,$AE::IsOffscreenProperty,$AE::ControlTypeProperty){$cache.Add($p)}
 $scope=$cache.Activate()
 try {$all=@($list.FindAll([System.Windows.Automation.TreeScope]::Descendants,$cond))} finally {$scope.Dispose()}
 $rows=foreach($e in $all){
  $c=$e.Cached;$r=$c.BoundingRectangle
  if($c.IsOffscreen -or $r.IsEmpty){continue}
  $item=$c.ControlType -eq $CT::ListItem
  $header=(-not $item) -and $c.ClassName.StartsWith('ContactSectionHeaderDelegate')
  if(-not $item -and -not $header){continue}
  [pscustomobject]@{name=[string]$c.Name;cls=($c.ClassName -replace '_QMLTYPE_\d+(_QML_\d+)?$','');top=[int]$r.Top;left=[int]$r.Left;height=[int]$r.Height;header=$header}
 }
 ,@($rows | Sort-Object top,left)
}
function ListSignature($rows){(@($rows | ForEach-Object {"$($_.top)|$($_.left)|$($_.name)"}) -join "`n")}
function ListCaptureStable($list,[int]$timeout=900){
 $deadline=[DateTime]::UtcNow.AddMilliseconds($timeout);$previous=$null
 while($true){
  Start-Sleep -Milliseconds 70
  $rows=ListCapture $list;$signature=ListSignature $rows
  if($signature -ceq $previous -or [DateTime]::UtcNow -ge $deadline){return ,$rows}
  $previous=$signature
 }
}
function ListMove($before,$after){
 # How far the list moved, measured on one row that is unique in both captures.
 for($i=$before.Count-1;$i -ge 0;$i--){
  $row=$before[$i]
  if(-not $row.name -or @($before | Where-Object {$_.name -ceq $row.name -and $_.cls -ceq $row.cls}).Count -ne 1){continue}
  $same=@($after | Where-Object {$_.name -ceq $row.name -and $_.cls -ceq $row.cls})
  if($same.Count -eq 1){return ($same[0].top-$row.top)}
 }
 $null
}
function CollectMainList($w,$list,[string[]]$rowPrefixes,[int]$max,[int]$budgetMs){
 # Walk a virtualized QML list from top to bottom with wheel messages and return every row once.
 $hwnd=[IntPtr]$w.Current.NativeWindowHandle
 ShowQuietly $hwnd
 $view=$list.Current.BoundingRectangle
 $x=[int]($view.Left+$view.Width/2);$y=[int]($view.Top+$view.Height/2)
 $clock=[Diagnostics.Stopwatch]::StartNew()
 $rows=ListCaptureStable $list 400
 for($i=0;$i -lt 12;$i++){
  [void][KakaoMsg]::Wheel($hwnd,$x,$y,30000)
  $next=ListCaptureStable $list 500
  $done=(ListSignature $next) -ceq (ListSignature $rows)
  $rows=$next
  if($done){break}
 }
 $entries=[System.Collections.ArrayList]::new();$section=$null;$pages=1;$complete=$false;$gaps=$false;$ends=0;$delta=-600
 $known=[System.Collections.Generic.HashSet[string]]::new()
 $take={param($row)
  if($row.header){Set-Variable -Name section -Value $row.name -Scope 1;return}
  if(-not @($rowPrefixes | Where-Object {$row.cls.StartsWith($_)}).Count){return}
  [void]$known.Add($row.cls+'|'+$row.name)
  [void]$entries.Add(@{name=$row.name;section=(Get-Variable -Name section -Scope 1 -ValueOnly);kind=$row.cls})
 }
 foreach($row in $rows){& $take $row}
 while($entries.Count -lt $max -and $clock.ElapsedMilliseconds -lt $budgetMs){
  [void][KakaoMsg]::Wheel($hwnd,$x,$y,$delta)
  $next=ListCaptureStable $list
  if(-not $next.Count){break}
  if((ListSignature $next) -ceq (ListSignature $rows)){$ends++;if($ends -ge 2){$complete=$true;break};continue}
  $ends=0;$pages++
  $moved=ListMove $rows $next
  if($null -eq $moved -and $delta -lt -240){
   # Jumped past every known row: go back and take a smaller step.
   [void][KakaoMsg]::Wheel($hwnd,$x,$y,-$delta)
   $delta=[int]($delta/2)
   $next=ListCaptureStable $list
   $moved=ListMove $rows $next
  }
  if($null -eq $moved){
   $gaps=$true
   foreach($row in $next){if($row.header -or -not $known.Contains($row.cls+'|'+$row.name)){& $take $row}}
  }else{
   $edge=$rows[-1].top+$moved+2
   foreach($row in $next){if($row.top -gt $edge){& $take $row}}
   if($moved -lt 0){
    $tallest=($next | Measure-Object -Property height -Maximum).Maximum
    $wanted=[Math]::Max(120,$view.Height-1.6*$tallest-60)
    $delta=-[int][Math]::Min(30000,[Math]::Max(120,$wanted/([Math]::Abs($moved)/[Math]::Abs($delta))))
   }
  }
  $rows=$next
 }
 for($i=0;$i -lt 12;$i++){
  [void][KakaoMsg]::Wheel($hwnd,$x,$y,30000)
  $next=ListCaptureStable $list 400
  $done=(ListSignature $next) -ceq (ListSignature $rows)
  $rows=$next
  if($done){break}
 }
 @{entries=@($entries);complete=$complete;gaps=$gaps;pages=$pages;elapsed_ms=[int]$clock.ElapsedMilliseconds}
}
function WithEmptySearch($w,$action){
 # Lists are only complete while the search box is empty; put the user's query back afterwards.
 $field=SearchField $w $false;$query=''
 if($field){$value=Value $field;$query=[string]$value.Current.Value;if($query){$value.SetValue('');Start-Sleep -Milliseconds 250}}
 try {& $action} finally {if($query){try{(Value (SearchField $w $false)).SetValue($query)}catch{}}}
}
function FileBubbleCount($w,[string]$kind,[string]$name){
 if($kind -eq 'image'){
  return @([KakaoUia]::FindByClassPrefix($w,'ChatLogContentPhoto')).Count+@([KakaoUia]::FindByClassPrefix($w,'ChatLogContentImages')).Count+@([KakaoUia]::FindByClassPrefix($w,'ChatLogContentVideo')).Count
 }
 @([KakaoUia]::FindByClassPrefix($w,'ChatLogContentFile') | Where-Object {
  $_.Current.Name.Contains($name) -or @(Children $_ | Where-Object {$_.Current.Name.Contains($name)}).Count
 }).Count
}
function SendFileQt {
 # Room's own file button -> Windows file dialog -> KakaoTalk's confirm window -> new bubble.
 $w=FileRoom
 $kind=if($request.attach_kind -eq 'image'){'image'}else{'file'}
 $name=[IO.Path]::GetFileName($request.path)
 $processId=[int]$request.process_id
 $hwnd=[IntPtr]$request.hwnd
 if(-not [IO.File]::Exists($request.path)){throw 'Attachment file not found'}
 if(@([KakaoMsg]::ProcessWindows($processId,'#32770')).Count){throw 'Close the open file dialog before attaching'}
 if(@([KakaoUia]::FindByClassPrefix($w,'FileTransferWindow')).Count){throw 'Close the existing file preview before attaching'}
 ShowQuietly $hwnd
 $before=FileBubbleCount $w $kind $name
 $buttons=@(Children $w | Where-Object {$_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button -and $_.Current.IsEnabled -and -not $_.Current.IsOffscreen -and $_.Current.Name -in '파일 전송','파일전송','Send File','File Transfer','Send file'})
 if($buttons.Count -ne 1){throw 'File button not found in the room'}
 $box=$buttons[0].Current.BoundingRectangle
 if(-not [KakaoMsg]::PostClick($hwnd,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))){throw 'Could not press the file button'}
 # While the dialog is open KakaoTalk answers UI Automation slowly, so only plain window calls here.
 $picker=WaitFor {[KakaoMsg]::ProcessWindows($processId,'#32770')} 5000
 if(-not $picker){throw 'File dialog did not open; nothing was sent'}
 $dialog=[IntPtr]@($picker)[0]
 Start-Sleep -Milliseconds 150
 if(-not [KakaoMsg]::PickFile($dialog,$request.path)){[void][KakaoMsg]::Close($dialog);throw 'Could not choose the file in the dialog; nothing was sent'}
 $closed=WaitFor {if(-not @([KakaoMsg]::ProcessWindows($processId,'#32770')).Count){$true}} 5000
 if(-not $closed){
  foreach($h in @([KakaoMsg]::ProcessWindows($processId,'#32770'))){[void][KakaoMsg]::Close([IntPtr]$h)}
  throw 'File dialog did not accept the path; nothing was sent'
 }
 $confirm=WaitFor {try{[KakaoUia]::FindByClassPrefix((FileRoom),'FileTransferWindow')}catch{}} 6000
 if(-not $confirm){
  # Some builds send right after the dialog; a new bubble then proves the send.
  if((FileBubbleCount (FileRoom) $kind $name) -gt $before){return @{sent=$true;confirmation='room_bubble'}}
  throw 'File confirm window did not open; nothing was sent'
 }
 $send=@(Children @($confirm)[0] | Where-Object {$_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button -and $_.Current.IsEnabled -and ($_.Current.ClassName -like 'MainButton*' -or $_.Current.Name -match '^(\d+\s*개\s*)?(전송|보내기)$|^Send( \d+)?$')})
 if($send.Count -ne 1){throw 'Send button not found in the file confirm window; nothing was sent'}
 $script:dispatched=$true
 Invoke $send[0]
 $deadline=[DateTime]::UtcNow.AddSeconds(8)
 do {
  Start-Sleep -Milliseconds 120
  try {if((FileBubbleCount (FileRoom) $kind $name) -gt $before){return @{sent=$true;confirmation='room_bubble'}}} catch {}
 } while([DateTime]::UtcNow -lt $deadline)
 throw 'File attachment started, but sending could not be confirmed. Inspect the room; do not retry automatically.'
}
function WheelPages($w,$items,[int]$pages){
 # Chat log without a scroll pattern: page upward with wheel messages, then return to the newest message.
 $hwnd=[IntPtr]$w.Current.NativeWindowHandle
 ShowQuietly $hwnd
 $box=$w.Current.BoundingRectangle
 $x=[int]($box.Left+$box.Width/2);$y=[int]($box.Top+$box.Height*0.4)
 $collected=@(,@(Messages $items))
 $previous=(@($items | ForEach-Object {$_.Current.Name}) -join "`n")
 for($p=0;$p -lt $pages;$p++){
  [void][KakaoMsg]::Wheel($hwnd,$x,$y,1200)
  Start-Sleep -Milliseconds 220
  $pageItems=@(ChatItems $w)
  $signature=(@($pageItems | ForEach-Object {$_.Current.Name}) -join "`n")
  if($signature -ceq $previous){break}
  $previous=$signature
  $collected+=,@(Messages $pageItems)
 }
 for($i=0;$i -lt 3+$pages;$i++){[void][KakaoMsg]::Wheel($hwnd,$x,$y,-30000);Start-Sleep -Milliseconds 40}
 $chronological=@()
 for($i=$collected.Count-1;$i -ge 0;$i--){$chronological+=,$collected[$i]}
 ,@(MergeScrollPages $chronological)
}
