# dev probe: date rows and message times, page by page from the newest, to check day assignment by eye.
$w=ReadyRoom $request.room
$band=LogBand $w
ShowQuietly $band.hwnd
$rows=@(LogRows (LogSpans (LogEntries $w) $band $true))
$pages=@()
for($p=0;$p -lt [int]$request.pages;$p++){
 $pages+=,@($rows | ForEach-Object {if($_.iso){"== $($_.iso)"}else{"$([int]$_.top) $($_.time) $(if($_.kind){$_.kind}else{'text'})"}})
 $page=LogPage $w $band $rows $band.page
 if(-not $page.moved){break}
 $rows=$page.rows
}
for($i=0;$i -lt 6;$i++){[void][KakaoMsg]::Wheel($band.hwnd,$band.x,$band.y,-30000);Start-Sleep -Milliseconds 60}
[void][KakaoMsg]::Nudge($band.hwnd)
$pages
