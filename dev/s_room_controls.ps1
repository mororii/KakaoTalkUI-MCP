# snippet: list UI controls (buttons etc.) of the self room window with labels; content text is never printed.
$w=Room $request.room
$rows=@()
foreach($e in @(Children $w)){
 $c=$e.Current
 if($c.ControlType -in $CT::Button,$CT::MenuItem,$CT::TabItem,$CT::CheckBox,$CT::Edit,$CT::Slider,$CT::Pane,$CT::Group,$CT::List,$CT::Menu,$CT::Window){
  $d=Desc $e
  $patterns=@($e.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName.Replace('PatternIdentifiers.Pattern','')}) -join ','
  $rows+=("{0}|{1}|{2}|{3}|off={4}|{5},{6},{7},{8}|{9}" -f $d.type,$d.cls,$d.name,$d.name_len,$d.off,$d.x,$d.y,$d.w,$d.h,$patterns)
 }
}
$wr=$w.Current.BoundingRectangle
@{window=@([int]$wr.Left,[int]$wr.Top,[int]$wr.Width,[int]$wr.Height);rows=$rows}
