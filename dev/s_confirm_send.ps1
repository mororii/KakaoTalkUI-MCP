# snippet: press the send button of an open file-transfer confirm window and report the new bubble classes.
$w=Room $request.room
$t=[Diagnostics.Stopwatch]::StartNew()
function Counts($root){
 $m=@{}
 foreach($e in @(Children $root)){$k=$e.Current.ControlType.ProgrammaticName.Replace('ControlType.','')+'|'+$e.Current.ClassName;$m[$k]=1+[int]$m[$k]}
 $m
}
$res=@{}
$win=@([KakaoUia]::FindByClassPrefix($w,'FileTransferWindow'))
$res.confirm_windows=$win.Count
if($win.Count -ne 1){throw 'confirm window not unique'}
$before=Counts $w
$buttons=@(Children $win[0] | Where-Object {$_.Current.ControlType -eq $CT::Button -and $_.Current.ClassName -like 'MainButton*' -and $_.Current.IsEnabled})
$res.send_buttons=$buttons.Count
if($buttons.Count -ne 1){throw 'send button not unique'}
$res.button_name=$buttons[0].Current.Name
Invoke $buttons[0]
$res.invoke_ms=$t.ElapsedMilliseconds
$gone=WaitFor {if(@([KakaoUia]::FindByClassPrefix((Room $request.room),'FileTransferWindow')).Count -eq 0){$true}} 4000
$res.confirm_closed=[bool]$gone;$res.closed_ms=$t.ElapsedMilliseconds
Start-Sleep -Milliseconds 700
$now=Counts (Room $request.room)
$res.changed=@($now.Keys + $before.Keys | Select-Object -Unique | Where-Object {$now[$_] -ne $before[$_]} | ForEach-Object {"$_ : $([int]$before[$_]) -> $([int]$now[$_])"})
$res.total_ms=$t.ElapsedMilliseconds
$res
