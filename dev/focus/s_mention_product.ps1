# snippet for dev/ps.py: the product's own mention helpers against an open group room, without sending.
#   python dev/ps.py dev/focus/s_mention_product.ps1 '{"room":"@OPEN","who":"@ME","text":"..."}'
# Puts the mention and the text into the message box with window messages, says what the box then holds
# (lengths and yes/no only) and empties the box again.
$processId=[int]$request.process_id
$room=ReadyRoom $request.room
$hwnd=[IntPtr]$room.Current.NativeWindowHandle
$field=InputBox $room
if([string](Value $field).Current.Value){return @{skipped='the room has a draft; nothing was done'}}
$ours={try {$AE::FromHandle([KakaoInput]::GetForegroundWindow()).Current.ProcessId -eq $processId} catch {$false}}
$out=[ordered]@{kakaotalk_in_front_before=(& $ours)}
$clock=[Diagnostics.Stopwatch]::StartNew()
try {
 $out.posted=[bool](PostedMention $room $field ([string]$request.who))
 $out.mention_ms=[int]$clock.ElapsedMilliseconds
 $out.kakaotalk_in_front_after_mention=(& $ours)
 $token='@'+[string]$request.who+' '
 $out.token_in_box=([string](Value $field).Current.Value -ceq $token)
 $out.list_closed=(-not (MentionList $room))
 if($out.posted -and $request.text){
  $out.text_typed=[bool](TypeAfter $field ([string]$request.text))
  $out.box_is_token_and_text=([string](Value $field).Current.Value -ceq ($token+[string]$request.text))
  $out.box_len=([string](Value $field).Current.Value).Length
  $out.send_button_ready=$false
  try {$null=SendButton (ReadyRoom $request.room);$out.send_button_ready=$true} catch {}
  $out.room_ready=$false
  try {AssertRoomReady (ReadyRoom $request.room);$out.room_ready=$true} catch {$out.room_ready_error=$_.Exception.Message}
 }
 $out.total_ms=[int]$clock.ElapsedMilliseconds
 $out.kakaotalk_in_front_after_text=(& $ours)
} catch {
 $out.error=$_.Exception.Message
} finally {
 $out.emptied=[bool](TypeInto (InputBox (ReadyRoom $request.room)) '')
 Start-Sleep -Milliseconds 300
 $out.box_len_end=([string](Value (InputBox (ReadyRoom $request.room))).Current.Value).Length
 $out.list_open_end=[bool](MentionList (ReadyRoom $request.room))
 $out.kakaotalk_in_front_end=(& $ours)
}
$out
