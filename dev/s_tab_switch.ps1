# snippet: switch main tabs in order and report list rows after each (no text).
InitializeMsg
$w=Main
$trace=@()
foreach($name in @($request.tabs)){
 $tab=@(Children $w | Where-Object {$_.Current.ClassName -like 'TabMenuButton*' -and $_.Current.Name -eq $name}) | Select-Object -First 1
 $ok=TryInvoke $tab
 Start-Sleep -Milliseconds 900
 $lists=@(Children $w | Where-Object {$_.Current.ControlType -eq $CT::List -and -not $_.Current.IsOffscreen})
 $info=@($lists | ForEach-Object {$r=$_.Current.BoundingRectangle;"$($_.Current.ClassName -replace '_QMLTYPE_\d+(_QML_\d+)?$','')@$([int]$r.Top),$([int]$r.Height) rows=$((ListCapture $_).Count)"})
 $trace+="tab=$name invoked=$ok lists=[$($info -join ' ; ')]"
}
@{trace=$trace}
