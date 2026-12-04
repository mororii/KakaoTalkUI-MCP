# dev probe: the system part of photo-bundle labels and what a bundle bubble contains.
$w=ReadyRoom $request.room
$rows=@()
foreach($it in @(ChatItems $w)){
 $parts=@(([string]$it.Current.Name) -split ', ')
 $kids=@($it.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition))
 $media=@($kids | Where-Object {$_.Current.ClassName -match 'ChatLogContent'})
 if(-not $media.Count){continue}
 $m=$media[0];$r=$m.Current.BoundingRectangle
 $inner=@($m.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition) | ForEach-Object {
   $c=$_.Current;"$($c.ControlType.ProgrammaticName.Replace('ControlType.',''))/$($c.ClassName -replace '_QMLTYPE_\d+','')/$(if($c.Name.Length -le 12){$c.Name}else{'<'+$c.Name.Length+'>'})"})
 $pats=@($m.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName -replace 'PatternIdentifiers.Pattern',''})
 $rows+=@{fields=$parts.Count;tail=@($parts | Select-Object -Last 3);cls=($m.Current.ClassName -replace '_QMLTYPE_\d+','');type=$m.Current.ControlType.ProgrammaticName;name_len=$m.Current.Name.Length;w=[int]$r.Width;h=[int]$r.Height;inner=$inner;patterns=$pats;kidcount=$kids.Count}
}
$rows
