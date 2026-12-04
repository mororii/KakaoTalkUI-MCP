# snippet for dev/ps_run.ps1, third round (no foreground lock): typing with window messages only.
Add-Type -TypeDefinition @'
using System;using System.Threading;using System.Runtime.InteropServices;
public static class FP3 {
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
 public static int Pid(IntPtr h){uint p;GetWindowThreadProcessId(h,out p);return (int)p;}
 public static void Type(IntPtr h,string text,int pause){foreach(char c in text){PostMessageW(h,0x0102,new IntPtr(c),new IntPtr(1));if(pause>0)Thread.Sleep(pause);}}
 public static void Back(IntPtr h,int count){for(int i=0;i<count;i++){PostMessageW(h,0x0100,new IntPtr(8),new IntPtr(0x000E0001));PostMessageW(h,0x0101,new IntPtr(8),new IntPtr(unchecked((int)0xC00E0001)));}}
}
'@
$stand=[IntPtr][int64]$request.standin
$kpid=[int]$request.process_id
$rows=New-Object System.Collections.ArrayList
$failure=$null
function WhoFront {$h=[FP3]::GetForegroundWindow();if($h -eq $stand){'standin'}elseif([FP3]::Pid($h) -eq $kpid){'kakao'}else{'other'}}
function Center($e){$b=$e.Current.BoundingRectangle;@([int]($b.Left+$b.Width/2),[int]($b.Top+$b.Height/2))}
function Probe([string]$label,[scriptblock]$work,[int]$watch=600){
 [void][KakaoMsg]::ToFront($stand)
 Start-Sleep -Milliseconds 300
 $row=[ordered]@{step=$label;front_before=(WhoFront)}
 $clock=[Diagnostics.Stopwatch]::StartNew()
 try {$row.result=[string](& $work)} catch {$m=$_.Exception.Message;$row.error=$m.Substring(0,[Math]::Min(110,$m.Length))}
 $row.work_ms=[int]$clock.ElapsedMilliseconds
 $taken=$false;$stop=$row.work_ms+$watch
 while($clock.ElapsedMilliseconds -lt $stop){if((WhoFront) -ne 'standin'){$taken=$true};Start-Sleep -Milliseconds 10}
 $row.front_taken=$taken
 [void]$rows.Add($row)
}
function Typed($value,[string]$want){$got=[string]$value.Current.Value;"same=$($got -ceq $want) want_len=$($want.Length) got_len=$($got.Length)"}
function Wipe($hwnd,$value){
 for($round=0;$round -lt 4 -and $value.Current.Value.Length;$round++){[FP3]::Back($hwnd,$value.Current.Value.Length+2);Start-Sleep -Milliseconds 250}
 $value.Current.Value.Length
}
try {
 $room=ReadyRoom $request.room
 $hwnd=[IntPtr]$room.Current.NativeWindowHandle
 $inputBox=InputBox $room
 $value=Value $inputBox
 if($value.Current.Value){throw 'the room has a draft; nothing was done'}
 $c=Center $inputBox
 $korean='가나다 한글 abc 123 !?'
 Probe 'room: Korean text typed with WM_CHAR' {[void][KakaoMsg]::PostClick($hwnd,$c[0],$c[1]);Start-Sleep -Milliseconds 150;[FP3]::Type($hwnd,$korean,5);Start-Sleep -Milliseconds 300;Typed $value $korean}
 Probe 'room: cleared with posted backspaces' {"left=$(Wipe $hwnd $value)"}
 $long=('가나다라마바사아자차 ' * 20).Trim()
 Probe 'room: 219 characters posted without a pause' {[void][KakaoMsg]::PostClick($hwnd,$c[0],$c[1]);Start-Sleep -Milliseconds 120;$t=[Diagnostics.Stopwatch]::StartNew();[FP3]::Type($hwnd,$long,0);$null=WaitFor {if($value.Current.Value.Length -ge $long.Length){$true}} 3000;"typed_ms=$($t.ElapsedMilliseconds) $(Typed $value $long)"}
 Probe 'room: cleared with posted backspaces' {"left=$(Wipe $hwnd $value)"}
 $emoji='웃음 '+[char]::ConvertFromUtf32(0x1F600)+' 끝'
 Probe 'room: emoji (surrogate pair) typed with WM_CHAR' {[void][KakaoMsg]::PostClick($hwnd,$c[0],$c[1]);Start-Sleep -Milliseconds 120;[FP3]::Type($hwnd,$emoji,5);Start-Sleep -Milliseconds 300;Typed $value $emoji}
 Probe 'room: cleared with posted backspaces' {"left=$(Wipe $hwnd $value)"}
 $lines="[MCP 테스트] 줄바꿈`n확인"
 Probe 'room: line feed typed with WM_CHAR' {[void][KakaoMsg]::PostClick($hwnd,$c[0],$c[1]);Start-Sleep -Milliseconds 120;[FP3]::Type($hwnd,$lines,5);Start-Sleep -Milliseconds 400;Typed $value $lines}
 Probe 'room: cleared with posted backspaces' {"left=$(Wipe $hwnd $value)"}
 if($value.Current.Value.Length){$value.SetValue('')}

 # the main window's search field
 $main=Main
 $mainHwnd=[IntPtr]$main.Current.NativeWindowHandle
 ChatTab $main
 if(SearchField $main $false){throw 'the search panel is already open; left as it is'}
 $cond=[System.Windows.Automation.OrCondition]::new(
  [System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,'통합검색 Ctrl+F'),
  [System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,'Search Ctrl+F'))
 $button=$main.FindFirst($TS::Descendants,$cond)
 $b=Center $button
 Probe 'main: search opened with a posted click, room name typed with WM_CHAR' {
  [void][KakaoMsg]::PostClick($mainHwnd,$b[0],$b[1])
  $field=WaitFor {SearchField $main $false} 1500
  if(-not $field){throw 'search field did not open'}
  $script:search=Value @($field)[0]
  $f=Center @($field)[0]
  [void][KakaoMsg]::PostClick($mainHwnd,$f[0],$f[1]);Start-Sleep -Milliseconds 120
  [FP3]::Type($mainHwnd,$request.room,5);Start-Sleep -Milliseconds 500
  $found=@(RoomSearchRows $main $request.room)
  "$(Typed $script:search $request.room) result_rows=$($found.Count) exact=$(@($found | Where-Object {$_.exact}).Count)"
 }
 Probe 'main: search field cleared with posted backspaces, panel closed with a posted click' {
  $left=Wipe $mainHwnd $script:search
  [void][KakaoMsg]::PostClick($mainHwnd,$b[0],$b[1])
  $closed=WaitFor {if(-not (SearchField $main $false)){$true}} 1500
  "left=$left closed=$([bool]$closed)"
 }
} catch {$failure=$_.Exception.Message}
[void][KakaoMsg]::ToFront($stand)
@{rows=$rows;failure=$failure}
