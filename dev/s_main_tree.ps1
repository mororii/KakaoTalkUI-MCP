# snippet: dump the main window tree as classes and boxes (no text).
$w=Main
$rows=@()
foreach($e in @(Children $w)){
 $c=$e.Current;$r=$c.BoundingRectangle
 if($c.ClassName -match 'Chrome|Embedded|NonClient|ClientView|RootView|Intermediate|NativeFrame'){continue}
 $rows+="$($c.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($c.ClassName -replace '_QMLTYPE_\d+(_QML_\d+)?$','')|len=$($c.Name.Length)|off=$($c.IsOffscreen)|$([int]$r.Left),$([int]$r.Top),$([int]$r.Width),$([int]$r.Height)"
}
@{rows=$rows}
