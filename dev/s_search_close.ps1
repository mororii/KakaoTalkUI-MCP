# snippet: find how to leave the search panel. $request.how: button | tab | esc
InitializeMsg
$w=Main
$trace=@()
$state={
 $f=SearchField $w $false
 $l=MainList $w 'ChatRoomList'
 $n=if($l){@(ListCapture $l).Count}else{-1}
 "field=$([bool]$f) value_len=$(if($f){([string](Value $f).Current.Value).Length}else{-1}) rows=$n"
}
$trace+="before: "+(& $state)
switch($request.how){
 'button' {
  $cond=[System.Windows.Automation.OrCondition]::new(
   [System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,'통합검색 Ctrl+F'),
   [System.Windows.Automation.PropertyCondition]::new($AE::NameProperty,'Search Ctrl+F'))
  $button=$w.FindFirst($TS::Descendants,$cond)
  $trace+="button=$([bool]$button) invoked=$(TryInvoke $button)"
 }
 'tab' {
  $tab=@(Children $w | Where-Object {$_.Current.ClassName -like 'TabMenuButton*' -and $_.Current.Name -in '채팅','Chats'}) | Select-Object -First 1
  $trace+="tab=$([bool]$tab) invoked=$(TryInvoke $tab)"
 }
 'buttons' {
  $trace+=@(Children $w | Where-Object {$_.Current.ControlType -eq $CT::Button -and -not $_.Current.IsOffscreen} | ForEach-Object {"$($_.Current.ClassName -replace '_QMLTYPE_\d+(_QML_\d+)?$','')|$($_.Current.Name)"})
 }
}
Start-Sleep -Milliseconds 500
$trace+="after: "+(& $state)
@{trace=$trace}
