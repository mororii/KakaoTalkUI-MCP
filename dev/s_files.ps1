# dev probe: field layout of file bubbles. The file name and other free text are masked.
$w=ReadyRoom $request.room
$rows=@()
foreach($it in @(ChatItems $w)){
 $kids=@($it.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition))
 $file=@($kids | Where-Object {$_.Current.ClassName -like 'ChatLogContentFile*'}) | Select-Object -First 1
 if(-not $file){continue}
 $name=[string](@($kids | Where-Object {$_.Current.ClassName -like 'EmojiText*'}) | Select-Object -First 1).Current.Name
 $ext=[IO.Path]::GetExtension($name)
 $mask={param($s) if($s -ceq $name){'<NAME'+$ext+'>'}elseif($s -ceq $request.room){'<ROOM>'}else{($s -creplace '[가-힣]','가' -creplace '[A-Za-z]','a' -creplace '\d','9')}}
 $fields=@(([string]$it.Current.Name) -split ', ' | ForEach-Object {& $mask $_})
 $inner=@($kids | ForEach-Object {$c=$_.Current;$n=[string]$c.Name
   $shown=if($c.ClassName -match 'LinkButton|GrayIconButton'){$n}elseif($n -ceq $name){'<NAME>'}elseif($c.ClassName -match 'BaseText' -and $n -notmatch [regex]::Escape($request.room)){$n -creplace '\d','9'}else{'<'+$n.Length+'>'}
   $pats=@($_.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName -replace 'PatternIdentifiers.Pattern',''}) -join '+'
   ($c.ClassName -replace '_QMLTYPE_\d+','')+'='+$shown+'['+$pats+']'})
 $r=$file.Current.BoundingRectangle
 $rows+=@{label=($fields -join ' | ');inner=($inner -join ' ; ');box="$([int]$r.Width)x$([int]$r.Height)"}
}
$rows
