# snippet: click the newest photo bubble with a posted click and describe the viewer that opens.
InitializeMsg
$w=Room $request.room
$hwnd=[IntPtr]$w.Current.NativeWindowHandle
$res=@{}
$photos=@([KakaoUia]::FindByClassPrefix($w,'ChatLogContentPhoto') | Sort-Object {$_.Current.BoundingRectangle.Top})
$res.photos=$photos.Count
$before=@(Windows | ForEach-Object {$_.Current.ClassName})
$res.windows_before=$before
if($photos.Count){
 $p=$photos[-1];$r=$p.Current.BoundingRectangle
 $res.photo_box="$([int]$r.Left),$([int]$r.Top),$([int]$r.Width),$([int]$r.Height) off=$($p.Current.IsOffscreen)"
 $res.posted=[KakaoMsg]::PostClick($hwnd,[int]($r.Left+$r.Width/2),[int]($r.Top+$r.Height/2))
 Start-Sleep -Milliseconds 1500
 $after=@(Windows)
 $res.windows_after=@($after | ForEach-Object {"$($_.Current.ClassName)|name_is_room=$($_.Current.Name -ceq $request.room)"})
 $viewer=@($after | Where-Object {$_.Current.ClassName -notlike 'NormalChatWindow*' -and $_.Current.ClassName -notlike 'MainWindow*' -and $_.Current.ClassName -notin $before}) | Select-Object -First 1
 if($viewer){
  $res.viewer_cls=$viewer.Current.ClassName
  $res.viewer_controls=@(Children $viewer | Where-Object {$_.Current.ControlType -in $CT::Button,$CT::MenuItem} | ForEach-Object {"$($_.Current.ClassName -replace '_QMLTYPE_\d+(_QML_\d+)?$','')|$($_.Current.Name)|$(@($_.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName.Replace('PatternIdentifiers.Pattern','')}) -join ',')"})
 }
}
$res
