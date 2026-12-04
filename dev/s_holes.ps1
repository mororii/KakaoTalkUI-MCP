# dev probe: raw chat rows (top..bottom, class, what kind of label) on each look while paging down a day.
$w=ReadyRoom $request.room
$band=LogBand $w
ShowQuietly $band.hwnd
$target=[string]$request.date
$rows=@(LogRows (LogSpans (LogEntries $w) $band $true))
while(-not (@($rows | Where-Object {$_.iso -and $_.iso -le $target}).Count)){
 $page=LogPage $w $band $rows $band.page
 if(-not $page.moved){break}
 $rows=$page.rows
}
$log=@()
for($look=0;$look -lt [int]$request.looks;$look++){
 $raw=@([KakaoUia]::SortChatItems(@(ChatItems $w)))
 $line=@($raw | ForEach-Object {
  $b=try {$_.Element.Cached.BoundingRectangle} catch {$_.Element.Current.BoundingRectangle}
  $label=[string]$_.Label
  $what=if(DateHeader $label){'DATE'}elseif(LabelParts $label){'msg'}else{"other:$($label.Length)"}
  "$([int]$b.Top)..$([int]$b.Bottom) $what $($_.Element.Current.ClassName -replace '_QMLTYPE_\d+','')"
 }) -join ' | '
 $log+="raw $look :: $line"
 Start-Sleep -Milliseconds 600
 $raw2=@([KakaoUia]::SortChatItems(@(ChatItems $w)))
 $log+="  later: $(@($raw2 | ForEach-Object {$b=try {$_.Element.Cached.BoundingRectangle} catch {$_.Element.Current.BoundingRectangle};"$([int]$b.Top)..$([int]$b.Bottom)"}) -join ' ')"
 $page=LogPage $w $band $rows (-$band.page)
 if(-not $page.moved){break}
 $rows=$page.rows
}
for($i=0;$i -lt 6;$i++){[void][KakaoMsg]::Wheel($band.hwnd,$band.x,$band.y,-30000);Start-Sleep -Milliseconds 60}
[void][KakaoMsg]::Nudge($band.hwnd)
$log
