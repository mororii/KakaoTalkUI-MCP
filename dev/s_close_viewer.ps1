# snippet: close any open photo viewer of the self room.
$v=@(Windows | Where-Object {$_.Current.ClassName -like 'ChatMediaCollection*'})
foreach($x in $v){$x.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close()}
@{closed=$v.Count}
