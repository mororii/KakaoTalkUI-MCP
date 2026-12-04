# dev probe: list the controls of the photo viewer that is open now; close it unless keep is set.
$viewer=@(Windows | Where-Object {$_.Current.ClassName -like 'ChatMediaCollection*'}) | Select-Object -First 1
if(-not $viewer){throw 'no viewer open'}
$info=@{title=$viewer.Current.Name;controls=@()}
foreach($c in $viewer.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition)){
 $k=$c.Current;$r=$k.BoundingRectangle
 $pats=@($c.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName -replace 'PatternIdentifiers.Pattern',''}) -join ','
 $n=[string]$k.Name
 $info.controls+="$($k.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($k.ClassName -replace '_QMLTYPE_\d+','')|$(if($n.Length -le 28){$n}else{'<'+$n.Length+'>'})|$([int]$r.Left),$([int]$r.Top),$([int]$r.Width)x$([int]$r.Height)|$pats|off=$($k.IsOffscreen)"
}
if(-not $request.keep){$viewer.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close()}
$info
