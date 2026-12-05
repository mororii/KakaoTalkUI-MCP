# snippet: where the open room's message box is inside the room window. Numbers only; nothing is pressed.
$w=Room $request.room
$box=DraftBox $w
$r=$w.Current.BoundingRectangle
if(-not $box){return @{found=$false;room=@([int]$r.Left,[int]$r.Top,[int]$r.Width,[int]$r.Height)}}
$b=$box.Current.BoundingRectangle
@{found=$true;room=@([int]$r.Left,[int]$r.Top,[int]$r.Width,[int]$r.Height);box=@([int]$b.Left,[int]$b.Top,[int]$b.Width,[int]$b.Height)}
