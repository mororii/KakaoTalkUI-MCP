param([string]$RequestPath,[string]$OutputPath)
# 개발용 관찰기: 파일 붙여넣기 뒤 실제 화면에 무엇이 뜨는지 기록만 한다(아무것도 누르지 않음).
$ErrorActionPreference='Stop'
$source=[IO.File]::ReadAllText($env:KAKAO_MCP_UIA_SCRIPT)
$cut=$source.LastIndexOf("`nInitializeInput")
. ([scriptblock]::Create($source.Substring(0,$cut)))
InitializeInput
InitializeUia
InitializeForms
$null=[KakaoInput]::SetThreadDpiAwarenessContext([IntPtr](-4))
$request=[IO.File]::ReadAllText($RequestPath) | ConvertFrom-Json
$script:dispatched=$false
$script:roomHwnd=0
$name=[IO.Path]::GetFileName($request.path)
$AE=[System.Windows.Automation.AutomationElement]
function Row($e){
 $c=$e.Current
 $isButton=$c.ControlType -eq [System.Windows.Automation.ControlType]::Button
 $r=$c.BoundingRectangle
 @{type=$c.ControlType.ProgrammaticName.Replace('ControlType.','');cls=$c.ClassName;aid=$c.AutomationId
   name=if($isButton -or $c.Name -ceq $name){$c.Name}else{$null};name_len=$c.Name.Length;is_file_name=($c.Name -ceq $name)
   off=$c.IsOffscreen;enabled=$c.IsEnabled;hwnd=$c.NativeWindowHandle;w=[int]$r.Width;h=[int]$r.Height}
}
function Tops {
 $cond=[System.Windows.Automation.PropertyCondition]::new($AE::ProcessIdProperty,[int]$request.process_id)
 @($AE::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,$cond) | ForEach-Object {Row $_})
}
function Snap($w,$known){
 $all=@(Children $w)
 $fresh=@()
 foreach($e in $all){
  $key=$e.Current.ControlType.ProgrammaticName+'|'+$e.Current.ClassName
  if($null -eq $known){continue}
  if(-not $known.ContainsKey($key) -or $e.Current.Name -ceq $name){$fresh+=(Row $e)}
 }
 $focus=$AE::FocusedElement
 $draft=$null;$codes=$null
 try{$text=(Value (InputBox $w)).Current.Value;$draft=$text.Length;$codes=@($text.ToCharArray() | Select-Object -First 12 | ForEach-Object {'{0:X4}' -f [int]$_}) -join ' '}catch{$draft=-1}
 @{count=$all.Count;fresh=$fresh;tops=(Tops);codes=$codes;focus=@{cls=$focus.Current.ClassName;pid_match=($focus.Current.ProcessId -eq $request.process_id)}
   draft_len=$draft;fg=[int64][KakaoInput]::GetForegroundWindow();popup=[int64][KakaoInput]::GetLastActivePopup([IntPtr]$request.hwnd)}
}
$out=@{snaps=@();error=$null;dispatched=$false}
try {
 $w=FileRoom
 $known=@{}
 foreach($e in @(Children $w)){$known[$e.Current.ControlType.ProgrammaticName+'|'+$e.Current.ClassName]=1}
 $out.known_classes=@($known.Keys)
 $out.before=Snap $w $known
 FilePick $w
 $deadline=[DateTime]::UtcNow.AddSeconds(5)
 do {
  Start-Sleep -Milliseconds 350
  $s=Snap (FileRoom) $known
  $s.t=[int]([DateTime]::UtcNow-$deadline.AddSeconds(-5)).TotalMilliseconds
  $out.snaps+=$s
  if($out.snaps.Count -in 1,4){
   Add-Type -AssemblyName System.Drawing
   $rc=[KakaoInput+Rect]::new();[void][KakaoInput]::GetWindowRect([IntPtr]$request.hwnd,[ref]$rc)
   $bw=$rc.Right-$rc.Left;$bh=$rc.Bottom-$rc.Top
   $bmp=[System.Drawing.Bitmap]::new($bw,$bh);$g=[System.Drawing.Graphics]::FromImage($bmp)
   $g.CopyFromScreen($rc.Left,$rc.Top,0,0,[System.Drawing.Size]::new($bw,$bh));$g.Dispose()
   $bmp.Save([IO.Path]::ChangeExtension($OutputPath,".shot$($out.snaps.Count).png"));$bmp.Dispose()
  }
 }while([DateTime]::UtcNow -lt $deadline)
}catch{
 $out.error=$_.Exception.Message
}finally{
 $out.dispatched=[bool]$script:dispatched
 [IO.File]::WriteAllText($OutputPath,($out|ConvertTo-Json -Depth 8),[Text.UTF8Encoding]::new($false))
}
