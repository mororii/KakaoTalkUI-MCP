# snippet: where does one page of reading spend its time? (counts and milliseconds only)
InitializeMsg
$w=Room $request.room
$clock=[Diagnostics.Stopwatch]::StartNew()
$items=@(ChatItems $w);$tItems=$clock.ElapsedMilliseconds
$clock.Restart();$messages=@(Messages $items);$tMessages=$clock.ElapsedMilliseconds
$clock.Restart();$names=@($items | ForEach-Object {$_.Current.Name});$tNames=$clock.ElapsedMilliseconds
$box=$w.Current.BoundingRectangle
$tops=@($items | ForEach-Object {[int]$_.Current.BoundingRectangle.Top} | Sort-Object)
@{items=$items.Count;messages=$messages.Count;ms_items=$tItems;ms_messages=$tMessages;ms_names=$tNames;window_height=[int]$box.Height;first_top=$tops[0];last_top=$tops[-1]}
