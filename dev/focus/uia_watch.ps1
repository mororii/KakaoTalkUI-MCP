param([int]$Seconds = 40)
# What UI Automation gives as KakaoTalk's top-level windows on the desktop this runs on, written each time it changes:
# class, size, and for a main window how many typing boxes it has and how many of them are password boxes. No names.
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$AE = [System.Windows.Automation.AutomationElement]
$edit = [System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty, [System.Windows.Automation.ControlType]::Edit)
$until = (Get-Date).AddSeconds($Seconds)
$last = $null
while ((Get-Date) -lt $until) {
  $parts = @()
  foreach ($process in @(Get-Process -Name KakaoTalkUI, KakaoTalk -ErrorAction SilentlyContinue)) {
    try {
      $cond = [System.Windows.Automation.PropertyCondition]::new($AE::ProcessIdProperty, [int]$process.Id)
      foreach ($e in @($AE::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, $cond))) {
        $class = [string]$e.Current.ClassName
        $box = $e.Current.BoundingRectangle
        $text = '{0}:{1}x{2}' -f ($class -replace '_QMLTYPE_\d+', ''), [int]$box.Width, [int]$box.Height
        if ($class -like 'MainWindow*') {
          try {
            $boxes = @($e.FindAll([System.Windows.Automation.TreeScope]::Descendants, $edit))
            $text += ' boxes={0} password={1}' -f $boxes.Count, @($boxes | Where-Object { $_.Current.IsPassword }).Count
          } catch { $text += ' boxes=?' }
        }
        $parts += $text
      }
    } catch { $parts += 'error:' + $_.Exception.GetType().Name }
  }
  $now = if ($parts.Count) { ($parts | Sort-Object) -join ' | ' } else { '(none)' }
  if ($now -ne $last) { $last = $now; '{0} uia {1}' -f (Get-Date -Format 'HH:mm:ss.ff'), $now; [Console]::Out.Flush() }
  Start-Sleep -Milliseconds 200
}
