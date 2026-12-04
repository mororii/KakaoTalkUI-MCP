# snippet for dev/ps.py: the window KakaoTalk opens for a picture pasted from the clipboard.
# Lists its buttons and closes it with its cancel button ("close":true) - nothing is sent.
$room=ReadyRoom $request.room
$found=@([KakaoUia]::FindByClassPrefix($room,'ClipboardImageWindow'))
$out=[ordered]@{windows=$found.Count}
if($found.Count){
 $w=$found[0]
 $box=$w.Current.BoundingRectangle
 $out.size="$([int]$box.Width)x$([int]$box.Height)"
 $buttons=@($w.FindAll($TS::Descendants,(New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty,$CT::Button))))
 $out.buttons=@($buttons | ForEach-Object {"$($_.Current.Name)|$($_.Current.ClassName -replace '_QMLTYPE.*','')|$($_.Current.IsEnabled)"})
 $out.edits=@($w.FindAll($TS::Descendants,(New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty,$CT::Edit)))).Count
 if($request.close){
  $cancel=$buttons | Where-Object {$_.Current.Name -match '^(취소|닫기|Cancel|Close)$'} | Select-Object -First 1
  $out.cancel_found=[bool]$cancel
  if($cancel){$out.pressed=[bool](Press $cancel)}
  $out.closed=[bool](WaitFor {if(-not @([KakaoUia]::FindByClassPrefix((ReadyRoom $request.room),'ClipboardImageWindow')).Count){$true}} 2500)
 }
}
$out
