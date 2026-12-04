# snippet for dev/ps_run.ps1: which single call makes KakaoTalk come to the front?
# A stand-in window ($request.standin) is in front. After every call the foreground is sampled, then handed back.
Add-Type -TypeDefinition @'
using System;using System.Text;using System.Runtime.InteropServices;
public static class FP {
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassNameW(IntPtr h,StringBuilder s,int n);
 public static int Pid(IntPtr h){uint p;GetWindowThreadProcessId(h,out p);return (int)p;}
 public static string Class(IntPtr h){var s=new StringBuilder(128);GetClassNameW(h,s,128);return s.ToString();}
}
'@
$stand=[IntPtr][int64]$request.standin
$kpid=[int]$request.process_id
$main=Main
$mainHwnd=[IntPtr]$main.Current.NativeWindowHandle
$script:roomH=[IntPtr]::Zero
$rows=New-Object System.Collections.ArrayList
function Who($h){
 if($h -eq $stand){return 'standin'}
 if($h -eq [IntPtr]::Zero){return 'none'}
 if([FP]::Pid($h) -ne $kpid){return 'other'}
 if($h -eq $mainHwnd){return 'main'}
 if($h -eq $script:roomH){return 'room'}
 if([FP]::Class($h) -eq '#32770'){return 'dialog'}
 'new'
}
function Probe([string]$label,[scriptblock]$work,[int]$watch=900){
 [void][KakaoMsg]::ToFront($stand)
 Start-Sleep -Milliseconds 350
 $row=[ordered]@{step=$label;front_before=(Who ([FP]::GetForegroundWindow()))}
 $clock=[Diagnostics.Stopwatch]::StartNew()
 try {$row.result=[string](& $work)} catch {$m=$_.Exception.Message;$row.error=$m.Substring(0,[Math]::Min(110,$m.Length))}
 $row.work_ms=[int]$clock.ElapsedMilliseconds
 $seen=@{};$first=$null;$away=0;$last=$clock.ElapsedMilliseconds;$stop=$row.work_ms+$watch
 while($clock.ElapsedMilliseconds -lt $stop){
  $who=Who ([FP]::GetForegroundWindow());$now=$clock.ElapsedMilliseconds
  if($who -ne 'standin'){if($null -eq $first){$first=[int]$now};$seen[$who]=1;$away+=($now-$last)}
  $last=$now
  Start-Sleep -Milliseconds 10
 }
 $row.front_taken_by=(@($seen.Keys | Sort-Object) -join ',')
 $row.first_seen_ms=$first
 $row.away_ms=[int]$away
 [void]$rows.Add($row)
}
function Center($e){$b=$e.Current.BoundingRectangle;@([int]($b.Left+$b.Width/2),[int]($b.Top+$b.Height/2))}
$searchCond=[System.Windows.Automation.OrCondition]::new(
 [System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,'통합검색 Ctrl+F'),
 [System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,'Search Ctrl+F'))
$lookup={[KakaoUia]::FindChatWindows($kpid,$request.room)}
$script:pickSeen=$null
$pick={
 $found=@(RoomSearchRows $main $request.room)
 $signature=(@($found | ForEach-Object {$_.type+'|'+$_.label}) -join "`n")
 $settled=$signature -ceq $script:pickSeen
 $script:pickSeen=$signature
 if($settled){$row=PickRoomRow $found $false;if($row){$row.element}}
}

$failure=$null
try {
# --- the open room
$room=ReadyRoom $request.room
$script:roomH=[IntPtr]$room.Current.NativeWindowHandle
$value=Value (InputBox $room)
if($value.Current.Value){throw 'the room has a draft; nothing was done'}
Probe 'room: UIA SetValue on the input (draft x)' {$value.SetValue('x');$value.Current.Value.Length}
Probe 'room: UIA SetValue on the input (empty again)' {$value.SetValue('');$value.Current.Value.Length}

# --- the main window: search panel
ChatTab $main
$wasOpen=[bool](SearchField $main $false)
$button=$main.FindFirst($TS::Descendants,$searchCond)
$postedOpens=$false
if(-not $wasOpen){
 Probe 'main: posted click on the search button' {$c=Center $button;[void][KakaoMsg]::PostClick($mainHwnd,$c[0],$c[1]);[bool](WaitFor {SearchField $main $false} 1500)}
 $postedOpens=[bool](SearchField $main $false)
 if($postedOpens){
  Probe 'main: posted click closes the search' {$c=Center $button;[void][KakaoMsg]::PostClick($mainHwnd,$c[0],$c[1]);[bool](WaitFor {if(-not (SearchField $main $false)){$true}} 1500)}
 }
 if(-not (SearchField $main $false)){
  Probe 'main: UIA Invoke on the search button' {[void](TryInvoke $button);[bool](WaitFor {SearchField $main $false} 1500)}
 }
}
$field=SearchField $main $false
if(-not $field){throw 'search field did not open'}
$search=Value $field
$previous=[string]$search.Current.Value
Probe 'main: UIA SetValue on the search field' {$search.SetValue($request.room);'set'}

# --- close the room, open it again from the search result with window messages
Probe 'room: UIA WindowPattern.Close' {$room.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close();Start-Sleep -Milliseconds 500;@(& $lookup).Count}
$script:roomH=[IntPtr]::Zero
$script:roomHwnd=$null
Probe 'main: message double-click on the result row (room opens)' {
 $match=@(WaitFor $pick 1800)
 if($match.Count -ne 1){throw 'result row not unique'}
 [bool](OpenRowByMessage $main $pick $lookup)
} 1600
try {$search.SetValue($previous)} catch {}
if(-not $wasOpen){
 if($postedOpens){$c=Center $button;[void][KakaoMsg]::PostClick($mainHwnd,$c[0],$c[1])}else{[void](TryInvoke $button)}
}

# --- send in the self chat with a posted click on the send button instead of UIA Invoke
$room=ReadyRoom $request.room
$script:roomH=[IntPtr]$room.Current.NativeWindowHandle
Start-Sleep -Milliseconds 600
if($request.text){
 Probe 'room: SetValue + posted click on the send button' {
  $v=Value (InputBox $room)
  if($v.Current.Value){throw 'draft exists'}
  $v.SetValue($request.text)
  $send=@([KakaoUia]::FindSendButtons($room))
  if($send.Count -ne 1){$v.SetValue('');throw 'send button not unique'}
  $c=Center $send[0]
  [void][KakaoMsg]::PostClick($script:roomH,$c[0],$c[1])
  $cleared=WaitFor {if(-not (Value (InputBox $room)).Current.Value){$true}} 1500
  if(-not $cleared){(Value (InputBox $room)).SetValue('')}
  "sent=$([bool]$cleared)"
 }
}
} catch {$failure=$_.Exception.Message}
[void][KakaoMsg]::ToFront($stand)
@{rows=$rows;posted_click_opens_search=$postedOpens;failure=$failure}
