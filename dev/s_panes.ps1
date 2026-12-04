# dev probe: the room's elements that are not chat rows, with their parents (class names and boxes only).
$w=ReadyRoom $request.room
$box=$w.Current.BoundingRectangle
$walker=[System.Windows.Automation.TreeWalker]::RawViewWalker
$found=@()
function Tree($e,[int]$depth){
 $c=$e.Current;$r=$c.BoundingRectangle
 if($c.ClassName -like 'CommonChatItemDelegate*'){return}
 if(-not $r.IsEmpty){$script:lines+=(' '*$depth)+"$($c.ClassName -replace '_QMLTYPE_\d+','')/$($c.ControlType.ProgrammaticName -replace 'ControlType\.','') y=$([int]($r.Top-$box.Top))..$([int]($r.Bottom-$box.Top)) x=$([int]($r.Left-$box.Left)) w=$([int]$r.Width)"}
 if($depth -ge 5){return}
 $child=$walker.GetFirstChild($e)
 while($child){Tree $child ($depth+1);$child=$walker.GetNextSibling($child)}
}
$script:lines=@()
Tree $w 0
@{log=$script:lines}
