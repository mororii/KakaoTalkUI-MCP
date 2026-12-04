# snippet for dev/ps.py: how the room's rows look to UI Automation (the room must be open).
# request.name = a file name: how many file bubbles with that name, how many rows in all, and the kinds of the last rows.
$w=ReadyRoom $request.room
$items=@(ChatItems $w)
$messages=@(Messages $items)
$tail=@($messages | Select-Object -Last 5 | ForEach-Object {
 $kind=if($_.is_file){'file'}elseif($_.is_photo){'photo'}elseif($_.is_video){'video'}else{'text'}
 "$($_.time) $kind out=$($_.outgoing) $(if($_.is_file){$_.text})"
})
@{named=(FileBubbleCount $w 'file' $request.name);rows=$items.Count;messages=$messages.Count;at_end=(MessageListAtEnd $w $items);tail=$tail}
