# snippet for dev/ps.py: the mention list of an open group room - which window it lives in and how one of
# its rows can be chosen without real input. Only classes, sizes and counts are printed.
#   "try":"look"   open the list and describe it (default)
#   "try":"click"  posted click on the row marked as me, sent to the list's own window
#   "try":"tab"    posted Tab key with the list open (first row)
#   "try":"filter" type my own name after '@' so one row is left, then a posted Tab
#   "try":"down"   posted Down key, then Tab (second row)
# The message box is emptied again with posted Backspace; nothing is sent.
Add-Type @'
using System; using System.Text; using System.Runtime.InteropServices;
public static class ListProbe {
 [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassNameW(IntPtr h,StringBuilder s,int n);
 [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h,uint cmd);
 [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h,uint flags);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 public static string Class(IntPtr h){var s=new StringBuilder(128);GetClassNameW(h,s,128);return s.ToString();}
 public static long Owner(IntPtr h){return GetWindow(h,4).ToInt64();}
 public static long Root(IntPtr h){return GetAncestor(h,2).ToInt64();}
 public static bool Visible(IntPtr h){return IsWindowVisible(h);}
 public static bool Key(IntPtr h,int key,int scan){
  IntPtr down=new IntPtr((scan<<16)|1),up=new IntPtr(unchecked((int)(0xC0000001u|(uint)(scan<<16))));
  return PostMessageW(h,0x100,new IntPtr(key),down)&&PostMessageW(h,0x101,new IntPtr(key),up);
 }
}
'@
$processId=[int]$request.process_id
$room=ReadyRoom $request.room
$hwnd=[IntPtr]$room.Current.NativeWindowHandle
$field=InputBox $room
$value=Value $field
if([string]$value.Current.Value){return @{skipped='the room has a draft; nothing was done'}}
$listOf={@(Children (ReadyRoom $request.room) | Where-Object {$_.Current.ClassName -like 'MentionSuggestionList*'}) | Select-Object -First 1}
$out=[ordered]@{try=$request.try}
$front=0;$looks=0
try {
 [void](Press $field); Start-Sleep -Milliseconds 200
 $target=OwnWindow $field
 [void](PostText $target '@')
 $list=WaitFor {& $listOf} 2500
 $out.list_opened=[bool]$list
 if($list){
  $rows=@(Children $list | Where-Object {$_.Current.Name})
  $mine=@($rows | Where-Object {$_.Current.Name -match '^나, '}) | Select-Object -First 1
  $window=@(Children (ReadyRoom $request.room) | Where-Object {$_.Current.ClassName -like 'SuggestionWindow*'}) | Select-Object -First 1
  $own=OwnWindow $rows[0]
  $out.list_window_handle=[bool]($window -and $window.Current.NativeWindowHandle)
  $out.row_window_is_room=($own -eq $hwnd)
  $out.row_window_class=[ListProbe]::Class($own)
  $out.row_window_owner_is_room=([ListProbe]::Owner($own) -eq $hwnd.ToInt64())
  $out.row_window_visible=[ListProbe]::Visible($own)
  $box=$list.Current.BoundingRectangle
  $out.list_size="$([int]$box.Width)x$([int]$box.Height)"
  $out.row_patterns=@($rows[0].GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName -replace 'PatternIdentifiers.Pattern',''})
  $out.rows=$rows.Count
  $out.mine_index=[array]::IndexOf($rows,$mine)
  $out.focus_rows=@($rows | Where-Object {$_.Current.HasKeyboardFocus}).Count
  $name=([string]$mine.Current.Name) -replace '^나, ',''
  $prefix='@'+$name+' '
  switch($request.try){
   'click' {
    $spot=$mine.Current.BoundingRectangle
    $out.posted=[KakaoMsg]::PostClick($own,[int]($spot.Left+$spot.Width/2),[int]($spot.Top+$spot.Height/2))
   }
   'tab' {$out.posted=[ListProbe]::Key($target,9,0x0F)}
   'down' {
    # One posted Down key, then Tab: the second row should be taken.
    $out.down_posted=[ListProbe]::Key($target,0x28,0x150)
    Start-Sleep -Milliseconds 250
    $out.posted=[ListProbe]::Key($target,9,0x0F)
    $second='@'+(([string]$rows[1].Current.Name) -replace '^(?:나|방장|부방장), ','')+' '
   }
   'filter' {
    $out.name_typed=[bool](PostText $target $name)
    $left=WaitFor {$now=& $listOf;if($now){$r=@(Children $now | Where-Object {$_.Current.Name});if($r.Count -eq 1){$true}}} 1500
    $out.one_row_left=[bool]$left
    $now=& $listOf
    $out.rows_after_name=if($now){@(Children $now | Where-Object {$_.Current.Name}).Count}else{0}
    if($left){$out.posted=[ListProbe]::Key($target,9,0x0F)}
   }
  }
  if($request.try -in 'click','tab','filter','down'){
   if($request.try -eq 'down'){$prefix=$second}
   $done=WaitFor {$looks++;if([KakaoInput]::GetForegroundWindow() -eq $hwnd){$front++};if([string]$value.Current.Value -ceq $prefix){$true}} 1500
   $out.token_in_draft=[bool]$done
   $out.draft_len=([string]$value.Current.Value).Length
   $out.expected_len=$prefix.Length
   $out.draft_is_first_row_token=([string]$value.Current.Value -ceq ('@'+(([string]$rows[0].Current.Name) -replace '^(?:나|방장|부방장), ','')+' '))
   $out.list_closed=(-not (& $listOf))
   $out.field_still_focused=[bool]$field.Current.HasKeyboardFocus
  }
 }
} finally {
 $left=([string]$value.Current.Value).Length
 if($left){[void](PostKey (OwnWindow $field) 0x23 1);[void](PostKey (OwnWindow $field) 8 ($left+2));$null=WaitFor {if(-not [string]$value.Current.Value){$true}} 1500}
 $out.draft_len_end=([string]$value.Current.Value).Length
 Start-Sleep -Milliseconds 300
 $out.list_open_end=[bool](& $listOf)
 $out.room_in_front_now=([KakaoInput]::GetForegroundWindow() -eq $hwnd)
}
$out
