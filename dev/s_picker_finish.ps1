# snippet: complete an already open Windows file picker (set path, Open) and watch the room.
Add-Type -TypeDefinition @'
using System;using System.Collections.Generic;using System.Runtime.InteropServices;using System.Text;
public static class DevDialogs {
 delegate bool EnumProc(IntPtr h,IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb,IntPtr l);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassNameW(IntPtr h,StringBuilder s,int n);
 public static long[] Find(int pid,string cls){
  var found=new List<long>();
  EnumWindows((h,l)=>{uint p;GetWindowThreadProcessId(h,out p);if(p==pid&&IsWindowVisible(h)){var s=new StringBuilder(128);GetClassNameW(h,s,128);if(s.ToString()==cls)found.Add(h.ToInt64());}return true;},IntPtr.Zero);
  return found.ToArray();
 }
}
'@
$request.path=[IO.Path]::GetFullPath($request.path)
$name=[IO.Path]::GetFileName($request.path)
$res=@{}
$t=[Diagnostics.Stopwatch]::StartNew()
function ClassCounts {
 $m=@{}
 foreach($e in @(Children (FileRoom))){$k=$e.Current.ControlType.ProgrammaticName.Replace('ControlType.','')+'|'+$e.Current.ClassName;$m[$k]=1+[int]$m[$k]}
 $m
}
$dialogs=@([DevDialogs]::Find([int]$request.process_id,'#32770'))
$res.dialog_count=$dialogs.Count
if($dialogs.Count -ne 1){throw 'expected one picker'}
$picker=$AE::FromHandle([IntPtr]$dialogs[0])
$controls=@(Children $picker)
$res.picker_controls=$controls.Count
$combos=@($controls | Where-Object {$_.Current.AutomationId -in '1148','FileNameControlHost'})
$edits=@(if($combos.Count -eq 1){if($combos[0].Current.ControlType -eq $CT::Edit){$combos[0]}else{Children $combos[0] | Where-Object {$_.Current.ControlType -eq $CT::Edit}}})
if($edits.Count -eq 0){$edits=@($controls | Where-Object {$_.Current.AutomationId -in '1001','1148' -and $_.Current.ClassName -eq 'Edit'})}
$ok=@($controls | Where-Object {$_.Current.AutomationId -eq '1' -and ($_.Current.ClassName -eq 'Button' -or $_.Current.ControlType -eq $CT::Button)})
$res.edits=$edits.Count;$res.ok=$ok.Count;$res.ok_name=if($ok.Count){$ok[0].Current.Name}else{$null}
if($ok.Count -ne 1 -or $edits.Count -ne 1){throw 'picker controls not verified'}
$editHwnd=[IntPtr]$edits[0].Current.NativeWindowHandle
$res.replaced=[KakaoInput]::ReplaceFilename($editHwnd,$request.path)
$res.path_equal=[KakaoInput]::FilenameEquals($editHwnd,$request.path)
if(-not $res.path_equal){throw 'path not set'}
$res.posted=[KakaoInput]::PostMessageW([IntPtr]$ok[0].Current.NativeWindowHandle,0xF5,[IntPtr]::Zero,[IntPtr]::Zero)
$res.open_ms=$t.ElapsedMilliseconds
$closed=WaitFor {if(@([DevDialogs]::Find([int]$request.process_id,'#32770')).Count -eq 0){$true}} 5000
$res.picker_closed=[bool]$closed;$res.closed_ms=$t.ElapsedMilliseconds
$w=WaitFor {try{Room $request.room}catch{}} 4000
if(-not $w){throw 'room not readable after picker'}
$request | Add-Member -NotePropertyName hwnd -NotePropertyValue ([int64]@($w)[0].Current.NativeWindowHandle) -Force
$before=@{}
$deadline=[DateTime]::UtcNow.AddSeconds(6)
$snaps=@()
do {
 Start-Sleep -Milliseconds 250
 $dlg=@([DevDialogs]::Find([int]$request.process_id,'#32770')).Count
 $now=ClassCounts
 $fresh=@($now.Keys | Where-Object {-not $before.ContainsKey($_) -or $now[$_] -ne $before[$_]} | ForEach-Object {"$_=$($before[$_])->$($now[$_])"})
 $nameCond=[System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,$name)
 $named=@((FileRoom).FindAll($TS::Descendants,$nameCond) | ForEach-Object {$_.Current.ControlType.ProgrammaticName.Replace('ControlType.','')+'|'+$_.Current.ClassName})
 $snaps+=@{ms=$t.ElapsedMilliseconds;dialogs=$dlg;fresh=($fresh -join ' ; ');named=($named -join ' ; ');enabled=(FileRoom).Current.IsEnabled}
 if($named.Count -and $dlg -eq 0 -and $snaps.Count -ge 3){break}
}while([DateTime]::UtcNow -lt $deadline)
$res.snaps=$snaps
$res
