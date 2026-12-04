# snippet for dev/ps.py: where is "lock mode" in the main window? Presses the settings button with a posted
# click, lists the menu that opens, and presses the lock item when the request says "lock":true.
$w=Main
$processId=[int]$request.process_id
$buttons=@($w.FindAll($TS::Descendants,(New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty,$CT::Button))))
$named=@($buttons | Where-Object {$_.Current.Name -in '설정','Settings','더보기','More'})
$out=[ordered]@{locked_before=[bool](LockScreen $w);candidates=@($named | ForEach-Object {$_.Current.Name})}
$target=$named | Where-Object {$_.Current.Name -in '설정','Settings'} | Select-Object -First 1
if(-not $target){return $out}
$out.pressed=[bool](Press $target)
$popup=WaitFor {@([KakaoMsg]::ProcessWindows($processId,'Qt6103QWindowPopupSaveBits')) | Select-Object -First 1} 1500
$out.menu_opened=[bool]$popup
if($popup){
 $menu=$AE::FromHandle([IntPtr]$popup)
 $items=@($menu.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition) | Where-Object {$_.Current.Name})
 $out.items=@($items | ForEach-Object {$_.Current.Name} | Select-Object -Unique -First 12)
 $lock=$items | Where-Object {$_.Current.Name -match '잠금|Lock'} | Select-Object -Last 1
 $out.lock_item=[bool]$lock
 if($lock -and $request.lock){
  $out.lock_pressed=[bool](Press $lock)
  $out.locked_after=[bool](WaitFor {if(LockScreen (Main)){$true}} 4000)
 } else {
  [void][KakaoMsg]::Close([IntPtr]$popup)
 }
}
$out.popups_left=@([KakaoMsg]::ProcessWindows($processId,'Qt6103QWindowPopupSaveBits')).Count
$out
