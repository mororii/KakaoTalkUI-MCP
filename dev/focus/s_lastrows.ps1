# snippet for dev/ps.py: the shape of the newest rows of an open room - direction, kind, text length and the
# code points of its line breaks and other unusual spaces. With "expect", also whether a row's text is that text.
$room=ReadyRoom $request.room
$expect=if($request.expect){([string]$request.expect).Replace("`r`n","`n").Replace("`r","`n")}else{$null}
$rows=@(Messages @(ChatItems $room)) | Select-Object -Last 4
@{at_end=(MessageListAtEnd $room @(ChatItems $room))
  expect_len=if($expect){$expect.Length}else{$null}
  rows=@($rows | ForEach-Object {
   $t=[string]$_.text
   [ordered]@{outgoing=$_.outgoing;time=$_.time;is_file=[bool]$_.is_file;is_photo=[bool]$_.is_photo;len=$t.Length
     odd=@($t.ToCharArray() | Where-Object {[int]$_ -lt 32 -or [int]$_ -in 0x85,0xA0,0x2028,0x2029,0x200B,0xFEFF} | ForEach-Object {'{0:X4}' -f [int]$_})
     equals_expect=if($expect){$t -ceq $expect}else{$null}
     starts_like_expect=if($expect){$t.Length -ge 8 -and $expect.StartsWith($t.Substring(0,8))}else{$null}}
  })}
