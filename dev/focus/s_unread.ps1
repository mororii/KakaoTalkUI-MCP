# snippet: where the chat list says "unread". Letters are masked (L), digits kept as 9 unless the part is
# a short count on its own. Nothing is pressed.
function Shape([string]$t){
 if($t -match '^\d{1,4}$' -or $t -match '^\d{1,4}\+$'){return "<$t>"}
 (($t -replace '[\p{L}]','L') -replace '\d','9')
}
$w=Main
$chips=@(Children $w | Where-Object {$_.Current.ClassName -like 'TabChip*'} | ForEach-Object {
 $n=[string]$_.Current.Name
 if($n -match '^(전체|안읽음|Unread|All)'){$n}else{Shape $n}
})
$list=MainList $w 'ChatRoomList'
$rows=@()
if($list){
 $items=@($list.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::ListItem)))
 foreach($e in @($items | Select-Object -First 14)){
  $parts=@(([string]$e.Current.Name) -split ', ' | ForEach-Object {Shape $_})
  $kids=@($e.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition) | ForEach-Object {
   "$($_.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))/$($_.Current.ClassName -replace '_QMLTYPE_\d+(_QML_\d+)?$','')/$(Shape ([string]$_.Current.Name))"
  })
  $rows+=@{parts=($parts -join ' | ');kids=($kids -join ' ; ');off=$e.Current.IsOffscreen}
 }
}
@{chips=$chips;list=[bool]$list;rows=$rows}
