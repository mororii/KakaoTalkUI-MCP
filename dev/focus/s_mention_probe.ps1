# snippet for dev/ps.py: what changes in an open group room when '@' is put in its message box, three ways.
#   "how":"char"  = '@' as a posted WM_CHAR            "how":"keys" = Shift+2 as posted key messages
#   "how":"chars" = '@' then one more posted character given in "more" (the list may want a letter)
# Only classes and counts are printed. The box is emptied again with posted Backspace.
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class MentionProbe {
 [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
 static IntPtr L(int scan,bool up){long v=1|((long)scan<<16); if(up) v|=0xC0000000L; return new IntPtr(v);}
 public static void ShiftTwo(IntPtr h){
  PostMessageW(h,0x100,(IntPtr)0x10,L(0x2A,false)); PostMessageW(h,0x100,(IntPtr)0x32,L(0x03,false));
  PostMessageW(h,0x102,(IntPtr)0x40,L(0x03,false));
  PostMessageW(h,0x101,(IntPtr)0x32,L(0x03,true)); PostMessageW(h,0x101,(IntPtr)0x10,L(0x2A,true));
 }
}
'@
$processId=[int]$request.process_id
$room=ReadyRoom $request.room
$hwnd=[IntPtr]$room.Current.NativeWindowHandle
$field=InputBox $room
$value=Value $field
if([string]$value.Current.Value){return @{skipped='the room has a draft; nothing was done'}}
$kids={@(Children (ReadyRoom $request.room) | ForEach-Object {"$($_.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))/$($_.Current.ClassName -replace '_QMLTYPE.*','')"} | Group-Object | ForEach-Object {"$($_.Name) x$($_.Count)"})}
$tops={@([KakaoUia]::FindProcessWindows($processId) | ForEach-Object {$_.Current.ClassName -replace '_QMLTYPE.*',''} | Group-Object | ForEach-Object {"$($_.Name) x$($_.Count)"})}
$anywhere={
 $all=(ReadyRoom $request.room).FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition)
 @($all | Where-Object {$_.Current.ClassName -match 'Mention|Suggest|Popup|Completer'} | ForEach-Object {"$($_.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))/$($_.Current.ClassName -replace '_QMLTYPE.*','')"} | Group-Object | ForEach-Object {"$($_.Name) x$($_.Count)"})
}
$out=[ordered]@{how=$request.how;field_class=($field.Current.ClassName -replace '_QMLTYPE.*','');field_focused=[bool]$field.Current.HasKeyboardFocus}
$before=& $kids;$topsBefore=& $tops;$menusBefore=@([KakaoMsg]::MenuWindows($processId)).Count
try {
 $out.caret_placed=[bool](Press $field)
 Start-Sleep -Milliseconds 200
 $out.field_focused_after_press=[bool]$field.Current.HasKeyboardFocus
 $target=OwnWindow $field
 switch($request.how){
  'keys'  {[MentionProbe]::ShiftTwo($target)}
  'chars' {[void](PostText $target '@');Start-Sleep -Milliseconds 300;[void](PostText $target ([string]$request.more))}
  default {[void](PostText $target '@')}
 }
 Start-Sleep -Milliseconds 900
 $out.draft_len=([string]$value.Current.Value).Length
 $out.draft_starts_with_at=([string]$value.Current.Value).StartsWith('@')
 $after=& $kids
 $out.new_children=@($after | Where-Object {$_ -notin $before})
 $out.gone_children=@($before | Where-Object {$_ -notin $after})
 $topsAfter=& $tops
 $out.new_top_windows=@($topsAfter | Where-Object {$_ -notin $topsBefore})
 $out.menus=("$menusBefore -> "+@([KakaoMsg]::MenuWindows($processId)).Count)
 $out.mention_like_anywhere=& $anywhere
} finally {
 $left=([string]$value.Current.Value).Length
 if($left){[void](PostKey (OwnWindow $field) 0x23 1);[void](PostKey (OwnWindow $field) 8 ($left+2));$null=WaitFor {if(-not [string]$value.Current.Value){$true}} 1500}
 $out.draft_len_end=([string]$value.Current.Value).Length
 $out.menus_end=@([KakaoMsg]::MenuWindows($processId)).Count
 $out.room_in_front_now=([KakaoInput]::GetForegroundWindow() -eq $hwnd)
}
$out
