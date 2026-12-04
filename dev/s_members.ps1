# dev probe: the member popup of a group room: rows exposed before and after a wheel step.
$w=ReadyRoom $request.room
$script:roomHwnd=$w.Current.NativeWindowHandle
$btn=[KakaoUia]::FindDrawerButton($w)
if(-not $btn){throw 'no drawer button'}
$info=@{button="$($btn.Current.Name)|$($btn.Current.ClassName -replace '_QMLTYPE_\d+','')";looks=@()}
if(-not (TryInvoke $btn)){throw 'invoke failed'}
$popup=$null
$deadline=[DateTime]::UtcNow.AddMilliseconds(2000)
do {$popup=OwnedPopup;if($popup){break};Start-Sleep -Milliseconds 80} while([DateTime]::UtcNow -lt $deadline)
$target=if($popup){$popup}else{$w}
$info.popup=if($popup){"$($popup.Current.ClassName -replace '_QMLTYPE_\d+','')|$([int]$popup.Current.BoundingRectangle.Left),$([int]$popup.Current.BoundingRectangle.Top),$([int]$popup.Current.BoundingRectangle.Width)x$([int]$popup.Current.BoundingRectangle.Height)|hwnd=$($popup.Current.NativeWindowHandle)"}else{'none (drawer inside room)'}
function Look {
 $cond=[System.Windows.Automation.OrCondition]::new([System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,$CT::ListItem),[System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,$CT::DataItem))
 @($target.FindAll($TS::Descendants,$cond) | ForEach-Object {$c=$_.Current;$r=$c.BoundingRectangle;"$([int]$r.Top)+$([int]$r.Height) $($c.ClassName -replace '_QMLTYPE_\d+','') len=$($c.Name.Length) role=$(if($c.Name -match '^(나|방장|부방장), '){$Matches[1]}else{'-'}) off=$($c.IsOffscreen)"})
}
Start-Sleep -Milliseconds 400
$info.looks+=,@(Look)
$others=@($target.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition) | Where-Object {$_.Current.ControlType -in $CT::List,$CT::Text,$CT::Button} | ForEach-Object {$c=$_.Current;"$($c.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($c.ClassName -replace '_QMLTYPE_\d+','')|$(if($c.Name -match '\d' -or $c.Name.Length -le 6){$c.Name -creplace '[가-힣A-Za-z]{2,}','k'}else{'<'+$c.Name.Length+'>'})"} | Select-Object -First 25)
$info.others=$others
if($popup){
 $r=$popup.Current.BoundingRectangle;$h=[IntPtr]$popup.Current.NativeWindowHandle
 for($i=0;$i -lt 3;$i++){
  [void][KakaoMsg]::Wheel($h,[int]($r.Left+$r.Width/2),[int]($r.Top+$r.Height*0.6),-360)
  Start-Sleep -Milliseconds 350
  [void][KakaoMsg]::Nudge($h)
  Start-Sleep -Milliseconds 150
  $info.looks+=,@(Look)
 }
 $winPat=$null
 if($popup.TryGetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern,[ref]$winPat)){try {$winPat.Close()} catch {}}
}
$info
