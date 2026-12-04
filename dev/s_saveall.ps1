# dev probe: viewer save button -> menu item -> report the dialog. The dialog is cancelled; nothing is saved.
$viewer=@(Windows | Where-Object {$_.Current.ClassName -like 'ChatMediaCollection*'}) | Select-Object -First 1
if(-not $viewer){throw 'no viewer open'}
$processId=[int]$viewer.Current.ProcessId
$btn=$viewer.FindFirst($TS::Descendants,[System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,'저장 Ctrl+S'))
$box=$btn.Current.BoundingRectangle
[void][KakaoMsg]::PostClick([IntPtr]$viewer.Current.NativeWindowHandle,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))
$menu=@(WaitFor {Windows | Where-Object {$_.Current.ClassName -like 'MenuWindow*'}} 2000) | Select-Object -First 1
if(-not $menu){throw 'no menu'}
$item=$menu.FindFirst($TS::Descendants,[System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,[string]$request.item))
if(-not $item){throw 'item not found'}
$box=$item.Current.BoundingRectangle
$info=@{dialogs=@();pats=(@($item.GetSupportedPatterns() | ForEach-Object {$_.ProgrammaticName}) -join ',')}
$info.clicked=[KakaoMsg]::PostClick([IntPtr]$menu.Current.NativeWindowHandle,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))
$found=WaitFor {[KakaoMsg]::ProcessWindows($processId,'#32770')} 4000
foreach($h in @($found)){
 Start-Sleep -Milliseconds 500
 $d=$AE::FromHandle([IntPtr]$h)
 $info.dialogs+=@{title=$d.Current.Name;file=[KakaoMsg]::FileNameText([IntPtr]$h);controls=@($d.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition) | Where-Object {$_.Current.ControlType -in $CT::Button,$CT::ComboBox,$CT::Edit} | ForEach-Object {"$($_.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($_.Current.Name)|$($_.Current.AutomationId)|$($_.Current.ClassName)"} | Select-Object -First 40)}
 [void][KakaoMsg]::Close([IntPtr]$h)
}
$info.menu_still=[bool](@(Windows | Where-Object {$_.Current.ClassName -like 'MenuWindow*'}).Count)
$info
