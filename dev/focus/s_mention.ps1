# snippet for dev/ps.py: the mention list of an open group room, worked with posted messages only (no real
# keys, no clipboard, no SetValue). Nothing is sent unless the request says "send":true.
#   python dev/ps.py dev/focus/s_mention.ps1 '{"room":"@OPEN"}'                      open the list, count, close it
#   ... '{"room":"@OPEN","pick":0,"text":"..."}'   also pick candidate number 0 and type the text, then empty the box
#   ... '{"room":"@OPEN","who":"@WHO","text":"..."}'  the same, picking by name
# Names never go to the output: they are written to dev/private/mention-candidates.json, counts are printed.
$processId=[int]$request.process_id
$room=ReadyRoom $request.room
$hwnd=[IntPtr]$room.Current.NativeWindowHandle
$field=InputBox $room
$value=Value $field
$out=[ordered]@{}
if([string]$value.Current.Value){return @{skipped='the room has a draft; nothing was done'}}
$front=0;$looks=0
$look={$script:looks++;if([KakaoInput]::GetForegroundWindow() -eq $hwnd){$script:front++}}
$script:looks=0;$script:front=0
$listOf={@(Children (ReadyRoom $request.room) | Where-Object {$_.Current.ClassName -like 'MentionSuggestionList*'}) | Select-Object -First 1}
$clean={param($label) ([string]$label) -replace '^(?:나|방장|부방장), ',''}
try {
 $out.caret_placed=[bool](Press $field)
 Start-Sleep -Milliseconds 150; & $look
 $clock=[Diagnostics.Stopwatch]::StartNew()
 $out.at_posted=[bool](PostText (OwnWindow $field) '@')
 $list=WaitFor {& $look; & $listOf} 2000
 $out.list_opened=[bool]$list
 $out.list_ms=[int]$clock.ElapsedMilliseconds
 $out.draft_after_at=[string]$value.Current.Value
 if($list){
  $rows=@(Children $list | Where-Object {$_.Current.Name})
  $out.list_class=($list.Current.ClassName -replace '_QMLTYPE.*','')
  $out.candidates=$rows.Count
  $out.row_classes=@($rows | ForEach-Object {$_.Current.ClassName -replace '_QMLTYPE.*',''} | Group-Object | ForEach-Object {"$($_.Name) x$($_.Count)"})
  $out.marked_me=@($rows | Where-Object {$_.Current.Name -match '^나, '}).Count
  $out.marked_owner=@($rows | Where-Object {$_.Current.Name -match '^(방장|부방장), '}).Count
  $out.on_screen=@($rows | Where-Object {-not $_.Current.IsOffscreen}).Count
  $names=@($rows | ForEach-Object {& $clean $_.Current.Name})
  $out.distinct_names=@($names | Select-Object -Unique).Count
  [IO.File]::WriteAllText((Join-Path (Split-Path $OutputPath) 'mention-candidates.json'),(ConvertTo-Json @($names) -Compress),[Text.UTF8Encoding]::new($false))
  $target=$null
  if($request.pick -eq 'me'){$target=@($rows | Where-Object {$_.Current.Name -match '^나, '}) | Select-Object -First 1}
  elseif($null -ne $request.pick){$target=$rows[[int]$request.pick]}
  elseif($request.who){$found=@($rows | Where-Object {(& $clean $_.Current.Name) -ceq $request.who});$out.matches=$found.Count;if($found.Count -eq 1){$target=$found[0]}}
  if($target){
   $name=& $clean $target.Current.Name
   $prefix='@'+$name+' '
   $out.target_on_screen=(-not $target.Current.IsOffscreen)
   $out.pick_pressed=[bool](Press $target)
   $picked=WaitFor {& $look; if([string]$value.Current.Value -ceq $prefix){$true}} 1500
   $out.token_in_draft=[bool]$picked
   $out.draft_len_after_pick=([string]$value.Current.Value).Length
   $out.list_closed_after_pick=(-not (& $listOf))
   if($picked -and $request.text){
    $out.text_posted=[bool](PostText (OwnWindow $field) ([string]$request.text))
    $whole=$prefix+[string]$request.text
    $out.draft_is_whole=[bool](WaitFor {& $look; if([string]$value.Current.Value -ceq $whole){$true}} (800+$whole.Length*4))
    $out.draft_len_whole=([string]$value.Current.Value).Length
    $out.send_button_ready=$false
    try {$button=SendButton (ReadyRoom $request.room);$out.send_button_ready=[bool]$button} catch {}
    if($request.send -and $out.draft_is_whole -and $out.send_button_ready){
     $before=@(Messages @(ChatItems (ReadyRoom $request.room)))
     $script:dispatched=$true
     $out.send_pressed=[bool](Press $button)
     $out.draft_emptied=[bool](WaitFor {& $look; if(-not [string]$value.Current.Value){$true}} 2500)
     $out.new_bubble=[bool](WaitFor {if(FindNewOutgoingBubble $before @(Messages @(ChatItems (ReadyRoom $request.room))) $whole){$true}} 3000)
    }
   }
  }
 }
} finally {
 # Leave the box empty and the list closed, whatever happened. Backspace only: Escape would close the room.
 $left=([string]$value.Current.Value).Length
 if($left -and -not $script:dispatched){
  [void](PostKey (OwnWindow $field) 0x23 1)
  [void](PostKey (OwnWindow $field) 8 ($left+2))
  $null=WaitFor {if(-not [string]$value.Current.Value){$true}} 1500
 }
 $out.draft_len_end=([string]$value.Current.Value).Length
 $out.list_open_end=[bool](& $listOf)
 & $look
 $out.room_in_front_looks="$script:front of $script:looks"
 $out.popups_end=@([KakaoMsg]::ProcessWindows($processId,'Qt6103QWindowPopupSaveBits')).Count
}
$out
