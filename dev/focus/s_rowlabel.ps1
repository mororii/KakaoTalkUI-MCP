# snippet for dev/ps.py: for the newest rows of an open room, how the row's label and the bubble's own text
# write their line breaks (code points only), and whether the label ends with the bubble text once both use "\n".
$room=ReadyRoom $request.room
$odd={param($t) @(([string]$t).ToCharArray() | Where-Object {[int]$_ -lt 32 -or [int]$_ -in 0x85,0xA0,0x2028,0x2029,0x200B,0xFEFF} | ForEach-Object {'{0:X4}' -f [int]$_})}
$plain={param($t) ([string]$t).Replace([string][char]0x2029,"`n").Replace([string][char]0x2028,"`n").Replace("`r`n","`n").Replace("`r","`n")}
@(ChatItems $room | Sort-Object {$_.Current.BoundingRectangle.Top} | Select-Object -Last 3 | ForEach-Object {
 $label=[string]$_.Current.Name
 $row=LabelParts $label
 $body=@((BubbleParts $_).Bodies) -join "`n"
 [ordered]@{label_len=$label.Length;label_breaks=(& $odd $label);label_parsed=[bool]$row
   body_len=$body.Length;body_breaks=(& $odd $body)
   core_equals_body=if($row){$row.core -ceq $body}else{$null}
   core_equals_body_when_plain=if($row){(& $plain $row.core) -ceq (& $plain $body)}else{$null}}
})
