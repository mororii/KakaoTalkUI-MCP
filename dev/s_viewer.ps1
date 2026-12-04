# dev probe: open the newest photo bundle of the room in the viewer and list the viewer's controls.
$w=ReadyRoom $request.room
$bundles=@([KakaoUia]::FindByClassPrefix($w,'ChatLogContentImages') | Sort-Object {$_.Current.BoundingRectangle.Top})
if(-not $bundles.Count){throw 'no bundle visible'}
$b=$bundles[$bundles.Count-1]
$before=@(Windows | ForEach-Object {$_.Current.NativeWindowHandle})
$viewer=OpenPhoto $b $request.room
$info=@{viewer_cls=($viewer.Current.ClassName -replace '_QMLTYPE_\d+','');controls=@()}
Start-Sleep -Milliseconds 600
foreach($c in $viewer.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition)){
 $k=$c.Current;$r=$k.BoundingRectangle
 $pats=@($c.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName -replace 'PatternIdentifiers.Pattern',''}) -join ','
 $info.controls+="$($k.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($k.ClassName -replace '_QMLTYPE_\d+','')|$(if($k.Name.Length -le 24){$k.Name}else{'<'+$k.Name.Length+'>'})|$([int]$r.Left),$([int]$r.Top),$([int]$r.Width)x$([int]$r.Height)|$pats|off=$($k.IsOffscreen)"
}
if($request.keep){$info.kept=$true}else{$viewer.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close()}
$info
