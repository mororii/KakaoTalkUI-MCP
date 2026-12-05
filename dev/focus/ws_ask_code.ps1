# Asks the user for KakaoTalk's lock code in a small window and writes it to the output (nothing else is
# written, and nothing is stored). Left empty = lock mode is not used. The caller keeps it in memory only.
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
$form = New-Object System.Windows.Forms.Form
$form.Text = 'KakaoTalkUI MCP - 작업 공간 시험'
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false; $form.MinimizeBox = $false; $form.TopMost = $true
$form.ClientSize = New-Object System.Drawing.Size(430, 190)
$form.Font = New-Object System.Drawing.Font('Malgun Gothic', 10)
$note = New-Object System.Windows.Forms.Label
$note.SetBounds(16, 14, 400, 84)
$note.Text = "카카오톡을 작업 공간으로 옮기는 시험을 시작합니다.`n카카오톡이 꺼졌다 켜집니다(두 번).`n`n잠금모드를 쓰시면 잠금 암호를 넣어 주세요. 안 쓰시면 비워 두세요."
$box = New-Object System.Windows.Forms.TextBox
$box.SetBounds(16, 104, 140, 28)
$box.UseSystemPasswordChar = $true
$box.MaxLength = 8
$ok = New-Object System.Windows.Forms.Button
$ok.SetBounds(214, 142, 96, 32); $ok.Text = '시작'; $ok.DialogResult = 'OK'
$cancel = New-Object System.Windows.Forms.Button
$cancel.SetBounds(318, 142, 96, 32); $cancel.Text = '취소'; $cancel.DialogResult = 'Cancel'
$form.AcceptButton = $ok; $form.CancelButton = $cancel
$form.Controls.AddRange(@($note, $box, $ok, $cancel))
$form.Add_Shown({ $form.Activate(); $box.Focus() })
$answer = $form.ShowDialog()
if ($answer -ne 'OK') { exit 3 }
[Console]::Out.Write($box.Text)
exit 0
