# dev probe: viewer state now, and again after a posted mouse move over the picture.
$viewer=@(Windows | Where-Object {$_.Current.ClassName -like 'ChatMediaCollection*'}) | Select-Object -First 1
if(-not $viewer){throw 'no viewer open'}
$vh=[IntPtr]$viewer.Current.NativeWindowHandle
function State {
 $all=@($viewer.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition))
 @($all | ForEach-Object {$k=$_.Current;$n=[string]$k.Name;$r=$k.BoundingRectangle
  "$($k.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($k.ClassName -replace '_QMLTYPE_\d+','')|$(if($n -match '^\d{4}-\d{2}-\d{2}|^\d+ ?/ ?\d+$|^\d+%$|^묶음사진|^[가-힣 ]{2,12}( Ctrl\+S)?$|^오른쪽'){$n}else{'<'+$n.Length+'>'})|$([int]$r.Left),$([int]$r.Top),$([int]$r.Width)x$([int]$r.Height)|en=$($k.IsEnabled)|off=$($k.IsOffscreen)"})
}
$info=@{before=@(State)}
$box=$viewer.Current.BoundingRectangle
$msg=Add-Type -PassThru -Name ('PM'+[Guid]::NewGuid().ToString('N')) -Namespace Dev -MemberDefinition '[DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);[DllImport("user32.dll")] public static extern bool ScreenToClient(IntPtr h,ref System.Drawing.Point p);' -ReferencedAssemblies System.Drawing
foreach($dx in 0.5,0.52){
 $p=New-Object System.Drawing.Point ([int]($box.Left+$box.Width*$dx)),([int]($box.Top+$box.Height*0.5))
 [void]$msg::ScreenToClient($vh,[ref]$p)
 [void]$msg::PostMessageW($vh,0x200,[IntPtr]::Zero,[IntPtr](($p.Y -shl 16) -bor ($p.X -band 0xFFFF)))
 Start-Sleep -Milliseconds 250
}
$info.after=@(State)
$info
