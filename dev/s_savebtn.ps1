# dev probe: press a named button of the open photo viewer and report what appears. Nothing is saved.
$viewer=@(Windows | Where-Object {$_.Current.ClassName -like 'ChatMediaCollection*'}) | Select-Object -First 1
if(-not $viewer){throw 'no viewer open'}
$processId=[int]$viewer.Current.ProcessId
$before=@(Windows | ForEach-Object {$_.Current.NativeWindowHandle})
$btn=$viewer.FindFirst($TS::Descendants,[System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,[string]$request.button))
if(-not $btn){throw 'button not found'}
$box=$btn.Current.BoundingRectangle
[void][KakaoMsg]::PostClick([IntPtr]$viewer.Current.NativeWindowHandle,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))
Start-Sleep -Milliseconds 1200
$info=@{dialogs=@();new_windows=@();viewer_new=@()}
foreach($h in @([KakaoMsg]::ProcessWindows($processId,'#32770'))){
 $d=$AE::FromHandle([IntPtr]$h)
 $info.dialogs+=@{title=$d.Current.Name;file=[KakaoMsg]::FileNameText([IntPtr]$h);controls=@($d.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition) | Where-Object {$_.Current.ControlType -in $CT::Button,$CT::ComboBox,$CT::Edit} | ForEach-Object {"$($_.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($_.Current.Name)|$($_.Current.AutomationId)"} | Select-Object -First 30)}
 if(-not $request.keep_dialog){[void][KakaoMsg]::Close([IntPtr]$h)}
}
foreach($x in @(Windows)){
 if($x.Current.NativeWindowHandle -in $before){continue}
 $info.new_windows+=@{cls=($x.Current.ClassName -replace '_QMLTYPE_\d+','');name=$x.Current.Name;items=@($x.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition) | ForEach-Object {"$($_.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($_.Current.ClassName -replace '_QMLTYPE_\d+','')|$($_.Current.Name)"} | Select-Object -First 40)}
}
$info.viewer_new=@($viewer.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition) | Where-Object {$_.Current.ControlType -in $CT::MenuItem,$CT::Menu,$CT::ListItem,$CT::CheckBox,$CT::RadioButton -or $_.Current.ClassName -match 'Menu|Popup'} | ForEach-Object {"$($_.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($_.Current.ClassName -replace '_QMLTYPE_\d+','')|$($_.Current.Name)"})
$info
