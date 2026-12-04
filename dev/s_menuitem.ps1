# dev probe: press an item of KakaoTalk's open context menu and report the dialog that appears. The dialog is cancelled.
$menu=@(Windows | Where-Object {$_.Current.ClassName -like 'MenuWindow*'}) | Select-Object -First 1
if(-not $menu){throw 'no menu open'}
$processId=[int]$menu.Current.ProcessId
$item=$menu.FindFirst($TS::Descendants,[System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,[string]$request.item))
if(-not $item){throw 'item not found'}
$box=$item.Current.BoundingRectangle
$info=@{item_box="$([int]$box.Left),$([int]$box.Top),$([int]$box.Width)x$([int]$box.Height)";menu_hwnd=$menu.Current.NativeWindowHandle;dialogs=@()}
[void][KakaoMsg]::PostClick([IntPtr]$menu.Current.NativeWindowHandle,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))
$found=WaitFor {[KakaoMsg]::ProcessWindows($processId,'#32770')} 4000
foreach($h in @($found)){
 Start-Sleep -Milliseconds 400
 $d=$AE::FromHandle([IntPtr]$h)
 $info.dialogs+=@{title=$d.Current.Name;file=[KakaoMsg]::FileNameText([IntPtr]$h);controls=@($d.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition) | Where-Object {$_.Current.ControlType -in $CT::Button,$CT::ComboBox,$CT::Edit} | ForEach-Object {"$($_.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($_.Current.Name)|$($_.Current.AutomationId)|$($_.Current.ClassName)"} | Select-Object -First 40)}
 if(-not $request.keep_dialog){[void][KakaoMsg]::Close([IntPtr]$h)}
}
$info.menu_still=[bool](@(Windows | Where-Object {$_.Current.ClassName -like 'MenuWindow*'}).Count)
$info
