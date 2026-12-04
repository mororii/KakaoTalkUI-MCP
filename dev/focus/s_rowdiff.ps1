# snippet for dev/ps.py: why the label of a row and the text of its bubble do not match - for the newest
# rows of an open room, where the two first differ and what kind of character stands there on each side.
# Lengths, positions and character classes only; no text.
$room=ReadyRoom $request.room
$kind={param($c) if($null -eq $c){'end'}elseif([char]::IsWhiteSpace($c)){"space U+{0:X4}" -f [int]$c}elseif([char]::IsLetterOrDigit($c)){'letter'}elseif([int]$c -lt 128){"ascii '$c'"}else{"other U+{0:X4}" -f [int]$c}}
@(ChatItems $room | Sort-Object {$_.Current.BoundingRectangle.Top} | Select-Object -Last 3 | ForEach-Object {
 $label=[string]$_.Current.Name
 $row=LabelParts $label
 $parts=BubbleParts $_
 $body=(@($parts.Bodies) -join "`n").Replace([string][char]0x2029,"`n").Replace([string][char]0x2028,"`n")
 $entry=[ordered]@{label_len=$label.Length;parsed=[bool]$row;bodies=@($parts.Bodies).Count;body_len=$body.Length}
 if($row -and $body.Length){
  $entry.core_len=([string]$row.core).Length
  $entry.full_len=([string]$row.full).Length
  $entry.core_is_body=($row.core -ceq $body)
  $entry.core_ends_with_body=([string]$row.core).EndsWith($body)
  $entry.core_contains_body=([string]$row.core).Contains($body)
  $entry.full_contains_body=([string]$row.full).Contains($body)
  $core=[string]$row.core
  $at=0;while($at -lt $core.Length -and $at -lt $body.Length -and $core[$at] -ceq $body[$at]){$at++}
  $entry.same_from_start=$at
  $entry.core_there=& $kind $(if($at -lt $core.Length){$core[$at]})
  $entry.body_there=& $kind $(if($at -lt $body.Length){$body[$at]})
  $back=0;while($back -lt $core.Length -and $back -lt $body.Length -and $core[$core.Length-1-$back] -ceq $body[$body.Length-1-$back]){$back++}
  $entry.same_from_end=$back
  $entry.body_starts_with_at=$body.StartsWith('@')
  $entry.core_starts_with_at=$core.StartsWith('@')
  # The shape of both texts: every letter as L and every digit as 9, the rest as it is.
  $shape={param($s) -join @(([string]$s).ToCharArray() | ForEach-Object {if([char]::IsLetter($_)){'L'}elseif([char]::IsDigit($_)){'9'}elseif([char]::IsWhiteSpace($_) -and $_ -ne ' '){'~'}else{[string]$_}})}
  $entry.core_shape=& $shape $core
  $entry.body_shape=& $shape $body
  $entry.text_parts=@($_.FindAll($TS::Descendants,(New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty,$CT::Edit)))).Count
 }
 $entry
})
