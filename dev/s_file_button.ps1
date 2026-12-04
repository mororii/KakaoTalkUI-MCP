# snippet: real file send through the room's own "file send" button and the Windows file picker.
$w=Room $request.room
$request | Add-Member -NotePropertyName hwnd -NotePropertyValue ([int64]$w.Current.NativeWindowHandle) -Force
$request.path=[IO.Path]::GetFullPath($request.path)
$name=[IO.Path]::GetFileName($request.path)
$res=@{steps=@()}
$t=[Diagnostics.Stopwatch]::StartNew()
function Bubbles { @([KakaoUia]::FindByClassPrefix((FileRoom),'ChatLogContentFile')).Count }
function ClassCounts {
 $m=@{}
 foreach($e in @(Children (FileRoom))){$k=$e.Current.ControlType.ProgrammaticName.Replace('ControlType.','')+'|'+$e.Current.ClassName;$m[$k]=1+[int]$m[$k]}
 $m
}
$res.bubbles_before=Bubbles
$before=ClassCounts
$cond=[System.Windows.Automation.OrCondition]::new(
 [System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,'파일 전송'),
 [System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,'Send File'))
$button=@($w.FindAll($TS::Descendants,$cond) | Where-Object {$_.Current.ControlType -eq $CT::Button -and $_.Current.IsEnabled})
$res.button_count=$button.Count
if($button.Count -ne 1){throw 'file button not unique'}
if((Value (InputBox $w)).Current.Value -cne ''){throw 'draft exists'}
Invoke $button[0]
$res.steps+=@{step='invoke_button';ms=$t.ElapsedMilliseconds}
$picker=WaitFor {OwnedPopup | Where-Object {$_.Current.ClassName -eq '#32770'}} 4000
$res.steps+=@{step='picker';found=[bool]$picker;ms=$t.ElapsedMilliseconds;fg_is_room=([KakaoInput]::GetForegroundWindow() -eq [IntPtr]$request.hwnd)}
if(-not $picker){
 $res.popup=Desc (OwnedPopup)
 throw 'picker did not open'
}
SelectFilePath
$res.steps+=@{step='selected';ms=$t.ElapsedMilliseconds}
$deadline=[DateTime]::UtcNow.AddSeconds(6)
$snaps=@()
do {
 Start-Sleep -Milliseconds 250
 $popup=OwnedPopup
 $now=ClassCounts
 $fresh=@($now.Keys | Where-Object {-not $before.ContainsKey($_) -or $now[$_] -ne $before[$_]} | ForEach-Object {"$_=$($before[$_])->$($now[$_])"})
 $nameCond=[System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,$name)
 $named=@((FileRoom).FindAll($TS::Descendants,$nameCond) | ForEach-Object {$_.Current.ControlType.ProgrammaticName.Replace('ControlType.','')+'|'+$_.Current.ClassName})
 $snaps+=@{ms=$t.ElapsedMilliseconds;popup=if($popup){$popup.Current.ClassName}else{$null};bubbles=(Bubbles);fresh=$fresh;named=$named}
 if($named.Count -and -not $popup){break}
}while([DateTime]::UtcNow -lt $deadline)
$res.snaps=$snaps
$res
