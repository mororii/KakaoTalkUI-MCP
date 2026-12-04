# dev probe: the ancestors of a chat row (where the list viewport is), the input box, and the item exposure range.
$w=ReadyRoom $request.room
$items=@(ChatItems $w)
$info=@{window="$([int]$w.Current.BoundingRectangle.Top)..$([int]$w.Current.BoundingRectangle.Bottom)";count=$items.Count;chain=@();tops=@()}
$walker=[System.Windows.Automation.TreeWalker]::RawViewWalker
$e=$items[0]
while($e -and -not [System.Windows.Automation.Automation]::Compare($e,$w)){
 $c=$e.Current;$r=$c.BoundingRectangle
 $pats=@($e.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName -replace 'PatternIdentifiers.Pattern',''}) -join '+'
 $info.chain+="$($c.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($c.ClassName -replace '_QMLTYPE_\d+','')|$([int]$r.Left),$([int]$r.Top),$([int]$r.Width)x$([int]$r.Height)|$pats"
 $e=$walker.GetParent($e)
}
$info.tops=@($items | ForEach-Object {$r=$_.Current.BoundingRectangle;"$([int]$r.Top)+$([int]$r.Height) off=$($_.Current.IsOffscreen)"})
$i=InputBox $w;$r=$i.Current.BoundingRectangle
$info.input="$([int]$r.Left),$([int]$r.Top),$([int]$r.Width)x$([int]$r.Height)"
$scroll=MessageListScroll $w $items
$info.scroll=if($scroll){"pct=$($scroll.Current.VerticalScrollPercent) view=$($scroll.Current.VerticalViewSize) scrollable=$($scroll.Current.VerticallyScrollable)"}else{'none'}
$info
