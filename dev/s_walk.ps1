# dev probe: the day walk of SaveMedia without saving anything. Logs every look so a skipped row can be traced.
$w=ReadyRoom $request.room
$band=LogBand $w
ShowQuietly $band.hwnd
$target=[string]$request.date
$log=@()
$rows=@(LogRows (LogSpans (LogEntries $w) $band $true))
while(-not (@($rows | Where-Object {$_.iso -and $_.iso -le $target}).Count)){
 $page=LogPage $w $band $rows $band.page
 if(-not $page.moved){break}
 $rows=$page.rows
}
$edge=-1e9;$known=@();$carry=$null;$shift=$null;$seen=0
for($look=0;$look -lt 60;$look++){
 LogDays $rows $known $shift $carry
 $known=@($rows | Where-Object {-not $_.iso} | ForEach-Object {@{label=$_.label;top=$_.top;day=$_.day}})
 $bottomRow=@($rows | Where-Object {-not $_.iso}) | Select-Object -Last 1
 if($bottomRow -and $bottomRow.day){$carry=$bottomRow.day}
 $line=@($rows | ForEach-Object {
  if($_.iso){"[$($_.iso)@$([int]$_.top)]"}
  else{"$(if($_.kind -and $_.day -ceq $target -and $_.top -ge $edge-2){'*'})$([int]$_.top)..$([int]$_.bottom) $($_.time) $($_.kind)$($_.count) d=$(if($_.day){$_.day.Substring(8)}else{'-'})"}
 }) -join ' | '
 $todo=@($rows | Where-Object {$_.kind -and $_.day -ceq $target -and $_.top -ge $edge-2})
 foreach($row in $todo){$seen++;$edge=$row.bottom}
 $log+="look $look edge=$([int]$edge) shift=$shift seen=$seen :: $line"
 if(-not $todo.Count -and @($rows | Where-Object {$_.iso -and $_.iso -gt $target}).Count){break}
 $page=LogPage $w $band $rows (-$band.page)
 if(-not $page.moved){$log+='end: no movement';break}
 $rows=$page.rows;$shift=$page.shift
 if($null -ne $shift){$edge+=$shift}else{$log+='UNMATCHED';$edge=-1e9}
}
for($i=0;$i -lt 6;$i++){[void][KakaoMsg]::Wheel($band.hwnd,$band.x,$band.y,-30000);Start-Sleep -Milliseconds 60}
[void][KakaoMsg]::Nudge($band.hwnd)
@{band="$([int]$band.top)..$([int]$band.bottom) page $([int]$band.page)";seen=$seen;log=$log}
