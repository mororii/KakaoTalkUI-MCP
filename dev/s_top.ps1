# dev probe: what sits at the top and bottom edges of a room window, outside the chat rows.
$w=ReadyRoom $request.room
$box=$w.Current.BoundingRectangle
$items=@(ChatItems $w)
$inside=@{}
foreach($it in $items){foreach($c in $it.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition)){$inside[($c.GetRuntimeId() -join '.')]=1};$inside[($it.GetRuntimeId() -join '.')]=1}
$rows=@()
foreach($c in $w.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition)){
 if($inside.ContainsKey(($c.GetRuntimeId() -join '.'))){continue}
 $k=$c.Current;$r=$k.BoundingRectangle
 if($r.IsEmpty){continue}
 $n=[string]$k.Name
 $rows+="$([int]($r.Top-$box.Top))..$([int]($r.Bottom-$box.Top)) x$([int]($r.Left-$box.Left))+$([int]$r.Width) $($k.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($k.ClassName -replace '_QMLTYPE_\d+','' -replace '_QML_\d+','')|$(if($k.ControlType -eq $CT::Button -and $n.Length -le 16){$n}else{'<'+$n.Length+'>'})|off=$($k.IsOffscreen)"
}
@{height=[int]$box.Height;rows=$rows;items=@($items | ForEach-Object {$r=$_.Current.BoundingRectangle;"$([int]($r.Top-$box.Top))..$([int]($r.Bottom-$box.Top))"})}
