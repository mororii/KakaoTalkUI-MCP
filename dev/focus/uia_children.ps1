param([int]$ProcessId)
# The top-level windows of one program as UI Automation gives them on the desktop this runs on: class, shown or not,
# size. No names. One line each, then a count line.
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$AE = [System.Windows.Automation.AutomationElement]
$cond = [System.Windows.Automation.PropertyCondition]::new($AE::ProcessIdProperty, $ProcessId)
$found = @($AE::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, $cond))
foreach ($e in $found) {
  $box = $e.Current.BoundingRectangle
  $size = if ($box.IsEmpty) { 'empty' } else { '{0}x{1}' -f [int]$box.Width, [int]$box.Height }
  'uia class={0} offscreen={1} size={2}' -f $e.Current.ClassName, $e.Current.IsOffscreen, $size
}
'uia count={0} mainwindow_class={1}' -f $found.Count, @($found | Where-Object { $_.Current.ClassName -like 'MainWindow*' }).Count
