# snippet for dev/ps.py: what an open room holds right now - classes of its child windows, modal previews,
# the draft's length, and how many file bubbles carry a given name. No message text.
$room=ReadyRoom $request.room
$kids=@(Children $room | ForEach-Object {"$($_.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))/$($_.Current.ClassName)"} | Group-Object | ForEach-Object {"$($_.Name) x$($_.Count)"})
$last=@(Messages @(ChatItems $room)) | Select-Object -Last 1
@{children=$kids
  previews=@([KakaoUia]::FindByClassPrefix($room,'FileTransferWindow')).Count+@([KakaoUia]::FindByClassPrefix($room,'ClipboardImageWindow')).Count
  draft_len=([string](Value (InputBox $room)).Current.Value).Length
  named_file_bubbles=if($request.name){FileBubbleCount $room 'file' $request.name}else{$null}
  last_row=if($last){@{outgoing=$last.outgoing;is_file=[bool]$last.is_file;is_photo=[bool]$last.is_photo;time=$last.time}}else{$null}
  popups=@([KakaoMsg]::ProcessWindows([int]$request.process_id,'Qt6103QWindowPopupSaveBits')).Count
  dialogs=@([KakaoMsg]::ProcessWindows([int]$request.process_id,'#32770')).Count}
