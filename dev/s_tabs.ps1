# snippet: list tab-like controls of the main window with selection state.
$w=Main
$rows=@()
foreach($e in @(Children $w)){
 $c=$e.Current
 if($c.ControlType -in $CT::TabItem,$CT::Tab -or $c.ClassName -like 'TabChip*'){
  $sel=$null;$s=$null;$tg=$null;$t=$null
  if($e.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern,[ref]$sel)){$s=$sel.Current.IsSelected}
  if($e.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern,[ref]$tg)){$t=$tg.Current.ToggleState}
  $r=$c.BoundingRectangle
  $patterns=@($e.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName.Replace('PatternIdentifiers.Pattern','')}) -join ','
  $rows+="$($c.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($c.ClassName -replace '_QMLTYPE_\d+(_QML_\d+)?$','')|$($c.Name)|sel=$s|toggle=$t|$([int]$r.Left),$([int]$r.Top),$([int]$r.Width),$([int]$r.Height)|$patterns|focus=$($c.HasKeyboardFocus)"
 }
}
@{rows=$rows}
