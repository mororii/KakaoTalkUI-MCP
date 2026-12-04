# dev probe: what sits at the top of a room's chat area (class names and boxes only).
$w=ReadyRoom $request.room
$band=LogBand $w
$box=$w.Current.BoundingRectangle
$found=@("window $([int]$box.Left),$([int]$box.Top) $([int]$box.Width)x$([int]$box.Height) band $([int]$band.top)..$([int]$band.bottom)")
foreach($x in ([int]($box.Left+99)),([int]($box.Left+$box.Width/2))){
 foreach($y in 100,125,140,160,180,200,230){
  $e=[System.Windows.Automation.AutomationElement]::FromPoint([System.Windows.Point]::new($x,$box.Top+$y))
  $r=$e.Current.BoundingRectangle
  $found+="at +$($x-[int]$box.Left),$y : $($e.Current.ClassName -replace '_QMLTYPE_\d+','')/$($e.Current.ControlType.ProgrammaticName -replace 'ControlType\.','') box $([int]($r.Top-$box.Top))..$([int]($r.Bottom-$box.Top)) w=$([int]$r.Width)"
 }
}
$all=@($w.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition))
foreach($e in $all){
 $r=$e.Current.BoundingRectangle
 if($r.IsEmpty -or $e.Current.ClassName -like 'CommonChatItemDelegate*'){continue}
 $t=$r.Top-$box.Top
 if($t -ge 50 -and $t -le 260 -and $r.Height -lt 200){$found+="el $($e.Current.ClassName -replace '_QMLTYPE_\d+','')/$($e.Current.ControlType.ProgrammaticName -replace 'ControlType\.','') $([int]$t)..$([int]($r.Bottom-$box.Top)) x=$([int]($r.Left-$box.Left)) w=$([int]$r.Width)"}
}
@{log=$found}
