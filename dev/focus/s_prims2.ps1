# snippet for dev/ps_run.ps1, second round. $request.text chooses the part:
#  lockdiag  (run with the foreground locked) where do the 2 seconds of a UIA SetValue go?
#  typing    (run without the lock) can text be typed with window messages instead of UIA SetValue?
Add-Type -TypeDefinition @'
using System;using System.Text;using System.Threading;using System.Threading.Tasks;using System.Diagnostics;using System.Runtime.InteropServices;
public static class FP2 {
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll")] static extern IntPtr SendMessageTimeoutW(IntPtr h,uint m,IntPtr w,IntPtr l,uint flags,uint timeout,out IntPtr result);
 [DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
 public static int Pid(IntPtr h){uint p;GetWindowThreadProcessId(h,out p);return (int)p;}
 public static bool Send(IntPtr h,uint m,int w,int l){IntPtr r;return SendMessageTimeoutW(h,m,new IntPtr(w),new IntPtr(l),2,1000,out r)!=IntPtr.Zero;}
 // Is the window's own thread answering while something else is going on? Longest answer time and misses.
 public static Task<string> Ping(IntPtr h,int forMs){
  return Task.Run(()=>{var total=Stopwatch.StartNew();long worst=0;int misses=0,count=0;
   while(total.ElapsedMilliseconds<forMs){var one=Stopwatch.StartNew();IntPtr r;
    if(SendMessageTimeoutW(h,0,IntPtr.Zero,IntPtr.Zero,2,400,out r)==IntPtr.Zero)misses++;
    worst=Math.Max(worst,one.ElapsedMilliseconds);count++;Thread.Sleep(25);}
   return "pings="+count+" worst_ms="+worst+" misses="+misses;});
 }
 public static void Type(IntPtr h,string text){foreach(char c in text){PostMessageW(h,0x0102,new IntPtr(c),new IntPtr(1));Thread.Sleep(15);}}
}
'@
$stand=[IntPtr][int64]$request.standin
$kpid=[int]$request.process_id
$rows=New-Object System.Collections.ArrayList
$failure=$null
function Front {$h=[FP2]::GetForegroundWindow();if($h -eq $stand){'standin'}elseif([FP2]::Pid($h) -eq $kpid){'kakao'}else{'other'}}
function Center($e){$b=$e.Current.BoundingRectangle;@([int]($b.Left+$b.Width/2),[int]($b.Top+$b.Height/2))}
function Probe([string]$label,[scriptblock]$work,[int]$watch=700){
 [void][KakaoMsg]::ToFront($stand)
 Start-Sleep -Milliseconds 350
 $row=[ordered]@{step=$label;front_before=(Front)}
 $clock=[Diagnostics.Stopwatch]::StartNew()
 try {$row.result=[string](& $work)} catch {$m=$_.Exception.Message;$row.error=$m.Substring(0,[Math]::Min(110,$m.Length))}
 $row.work_ms=[int]$clock.ElapsedMilliseconds
 $taken=$false;$stop=$row.work_ms+$watch
 while($clock.ElapsedMilliseconds -lt $stop){if((Front) -ne 'standin'){$taken=$true};Start-Sleep -Milliseconds 10}
 $row.front_taken=$taken
 [void]$rows.Add($row)
}
try {
 $room=ReadyRoom $request.room
 $hwnd=[IntPtr]$room.Current.NativeWindowHandle
 $inputBox=InputBox $room
 $value=Value $inputBox
 if($value.Current.Value){throw 'the room has a draft; nothing was done'}
 if($request.text -eq 'lockdiag'){
  Probe 'UIA SetValue (x) while KakaoTalk is pinged' {$ping=[FP2]::Ping($hwnd,2600);$t=[Diagnostics.Stopwatch]::StartNew();$value.SetValue('x');$took=$t.ElapsedMilliseconds;"set_ms=$took len=$($value.Current.Value.Length) $($ping.Result)"} 200
  Probe 'UIA SetValue (empty) while KakaoTalk is pinged' {$ping=[FP2]::Ping($hwnd,2600);$t=[Diagnostics.Stopwatch]::StartNew();$value.SetValue('');$took=$t.ElapsedMilliseconds;"set_ms=$took len=$($value.Current.Value.Length) $($ping.Result)"} 200
  Probe 'UIA read of the input value (no change)' {$t=[Diagnostics.Stopwatch]::StartNew();$n=$value.Current.Value.Length;"read_ms=$($t.ElapsedMilliseconds) len=$n"} 200
  $send=@([KakaoUia]::FindByClassPrefix($room,'TextObjectTextArea'))
  Probe 'UIA SetFocus on the input' {$t=[Diagnostics.Stopwatch]::StartNew();$inputBox.SetFocus();"focus_ms=$($t.ElapsedMilliseconds)"} 200
 } else {
  $c=Center $inputBox
  Probe 'posted click on the input, then WM_CHAR "ab"' {[void][KakaoMsg]::PostClick($hwnd,$c[0],$c[1]);Start-Sleep -Milliseconds 150;[FP2]::Type($hwnd,'ab');Start-Sleep -Milliseconds 300;"len=$($value.Current.Value.Length)"}
  $left=$value.Current.Value.Length
  if($left){Probe 'posted backspaces clear what was typed' {for($i=0;$i -lt $left;$i++){[void][FP2]::PostMessageW($hwnd,0x0100,[IntPtr]8,[IntPtr]0x000E0001);[void][FP2]::PostMessageW($hwnd,0x0101,[IntPtr]8,[IntPtr]0xC00E0001);Start-Sleep -Milliseconds 20};Start-Sleep -Milliseconds 250;"len=$($value.Current.Value.Length)"}}
  if(-not $value.Current.Value.Length){
   Probe 'WM_ACTIVATE + WM_SETFOCUS sent to the room, then WM_CHAR, then focus messages taken back' {
    $a=[FP2]::Send($hwnd,0x0006,1,0);$f=[FP2]::Send($hwnd,0x0007,0,0)
    Start-Sleep -Milliseconds 120
    [void][KakaoMsg]::PostClick($hwnd,$c[0],$c[1]);Start-Sleep -Milliseconds 120
    [FP2]::Type($hwnd,'ab');Start-Sleep -Milliseconds 300
    $typed=$value.Current.Value.Length
    [void][FP2]::Send($hwnd,0x0008,0,0);[void][FP2]::Send($hwnd,0x0006,0,0)
    "activate=$a setfocus=$f len=$typed"
   }
  }
  $left=$value.Current.Value.Length
  if($left){$value.SetValue('')}
  [void]$rows.Add([ordered]@{step='draft left at the end';result="len=$($value.Current.Value.Length)"})
 }
} catch {$failure=$_.Exception.Message}
[void][KakaoMsg]::ToFront($stand)
@{rows=$rows;failure=$failure}
