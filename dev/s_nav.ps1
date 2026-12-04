# dev probe: press the viewer's previous/next button N times and record what the viewer shows each time.
$viewer=@(Windows | Where-Object {$_.Current.ClassName -like 'ChatMediaCollection*'}) | Select-Object -First 1
if(-not $viewer){throw 'no viewer open'}
$vh=[IntPtr]$viewer.Current.NativeWindowHandle
function State {
 $texts=@($viewer.FindAll($TS::Descendants,[System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,$CT::Text)) | ForEach-Object {[string]$_.Current.Name})
 $thumbs=@($viewer.FindAll($TS::Descendants,[System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,$CT::Button)) | Where-Object {$_.Current.Name -match '^묶음사진, '} | ForEach-Object {$_.Current.Name})
 $buttons=@($viewer.FindAll($TS::Descendants,[System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,$CT::Button)) | Where-Object {$_.Current.ClassName -match 'IconButton'} | ForEach-Object {"$($_.Current.Name)$(if(-not $_.Current.IsEnabled){'(off)'})"})
 @{title_len=$viewer.Current.Name.Length;date=($texts | Where-Object {$_ -match '^\d{4}-\d{2}-\d{2}'} | Select-Object -First 1);pos=($texts | Where-Object {$_ -match '^\d+ ?/ ?\d+$'} | Select-Object -First 1);thumbs=$thumbs.Count;sel=($thumbs | Where-Object {$_ -match '선택됨'} | Select-Object -First 1);others=@($texts | Where-Object {$_ -notmatch '^\d{4}-\d{2}-\d{2}' -and $_ -notmatch '^\d+ ?/ ?\d+$' -and $_ -notmatch '^\d+%$'} | ForEach-Object {$_.Length});buttons=($buttons -join ',')}
}
$log=@();$log+=State
for($i=0;$i -lt [int]$request.count;$i++){
 $btn=$viewer.FindFirst($TS::Descendants,[System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,[string]$request.button))
 if(-not $btn){$log+=@{missing=$request.button};break}
 $box=$btn.Current.BoundingRectangle
 $sw=[Diagnostics.Stopwatch]::StartNew()
 [void][KakaoMsg]::PostClick($vh,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))
 Start-Sleep -Milliseconds ([int]$request.wait)
 $s=State;$s.ms=$sw.ElapsedMilliseconds;$log+=$s
}
$log
