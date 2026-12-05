# A stand-in for KakaoTalk on a workspace desktop: one window with a text box and a button. Every quarter second it
# writes what it has received (text, button presses, keys, wheel) and where its parts are to the state file.
param([string]$State, [int]$LeastWidth = 0, [int]$LeastHeight = 0)      # the last two: it cannot be made smaller than that
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class StandInDpi {
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
 [StructLayout(LayoutKind.Sequential)] public struct Spot { public int X, Y; }
 [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(Spot spot);
 public static bool Hits(IntPtr handle, int x, int y) { Spot spot; spot.X = x; spot.Y = y; return WindowFromPoint(spot) == handle; }
}
'@
[void][StandInDpi]::SetProcessDPIAware()      # sizes in real pixels, as KakaoTalk has them
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$form = New-Object Windows.Forms.Form
$form.Text = 'workspace stand-in'
$form.StartPosition = 'Manual'
$form.Location = New-Object Drawing.Point(120, 80)
$form.ClientSize = New-Object Drawing.Size(420, 300)
if ($LeastWidth) { $form.MinimumSize = New-Object Drawing.Size($LeastWidth, $LeastHeight) }
$box = New-Object Windows.Forms.TextBox
$box.Multiline = $true
$box.Location = New-Object Drawing.Point(10, 10)
$box.Size = New-Object Drawing.Size(400, 120)
$button = New-Object Windows.Forms.Button
$button.Text = 'press'
$button.Location = New-Object Drawing.Point(10, 140)
$button.Size = New-Object Drawing.Size(140, 44)
$label = New-Object Windows.Forms.Label
$label.Location = New-Object Drawing.Point(170, 150)
$label.Size = New-Object Drawing.Size(240, 24)
$label.Text = 'presses 0'
$colors = 'Crimson', 'DarkOrange', 'Gold', 'SeaGreen', 'RoyalBlue', 'MediumPurple'
for ($i = 0; $i -lt $colors.Count; $i++) {
  $panel = New-Object Windows.Forms.Panel
  $panel.BackColor = [Drawing.Color]::FromName($colors[$i])
  $panel.Location = New-Object Drawing.Point((10 + 68 * $i), 200)
  $panel.Size = New-Object Drawing.Size(60, 80)
  $form.Controls.Add($panel)
}
$form.Controls.AddRange(@($box, $button, $label))
$script:presses = 0; $script:keys = @(); $script:wheel = 0; $script:downs = 0; $script:ups = 0; $script:last = @()
$button.Add_Click({ $script:presses++; $label.Text = "presses $($script:presses)" })
# A WinForms button drops its own "pressed" state when it cannot take the keyboard focus (as on a desktop without
# input), so the trial counts the mouse messages that reach it and where, not its Click.
$button.Add_MouseDown({ param($s, $e) $script:downs++; $script:last = @($e.X, $e.Y); $label.Text = "down $($script:downs)" })
$button.Add_MouseUp({ param($s, $e) $script:ups++ })
$box.Add_KeyDown({ param($s, $e) $script:keys += [int]$e.KeyCode })
$box.Add_MouseWheel({ param($s, $e) $script:wheel += $e.Delta })
function Place($control) {
  $p = $control.PointToScreen([Drawing.Point]::Empty)
  @($p.X, $p.Y, $control.Width, $control.Height)
}
$timer = New-Object Windows.Forms.Timer
$timer.Interval = 250
$timer.Add_Tick({
  if (Test-Path "$State.stop") { $form.Close(); return }
  $spot = Place $button
  $now = @{ text = $box.Text; presses = $script:presses; keys = $script:keys; wheel = $script:wheel; pid = $PID
            window = @($form.Left, $form.Top, $form.Width, $form.Height); box = (Place $box); button = $spot
            point_finds_button = [StandInDpi]::Hits($button.Handle, $spot[0] + 20, $spot[1] + 20)
            button_downs = $script:downs; button_ups = $script:ups; button_last = $script:last }
  try { [IO.File]::WriteAllText($State, ($now | ConvertTo-Json -Compress), (New-Object Text.UTF8Encoding($false))) } catch {}
})
$timer.Start()
[Windows.Forms.Application]::Run($form)
