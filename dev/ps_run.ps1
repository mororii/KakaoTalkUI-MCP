param([string]$RequestPath,[string]$SnippetPath,[string]$OutputPath)
# dev runner: load product definitions, then run one snippet with $request set. ASCII only.
$ErrorActionPreference='Stop'
$source=[IO.File]::ReadAllText($env:KAKAO_MCP_UIA_SCRIPT)
$cut=$source.LastIndexOf("`nInitializeInput")
. ([scriptblock]::Create($source.Substring(0,$cut)))
InitializeInput
InitializeUia
InitializeForms
InitializeMsg
$null=[KakaoInput]::SetThreadDpiAwarenessContext([IntPtr](-4))
$request=[IO.File]::ReadAllText($RequestPath) | ConvertFrom-Json
$script:dispatched=$false
$script:roomHwnd=0
$AE=[System.Windows.Automation.AutomationElement]
$CT=[System.Windows.Automation.ControlType]
$TS=[System.Windows.Automation.TreeScope]
function Desc($e){
 if($null -eq $e){return $null}
 $c=$e.Current;$r=$c.BoundingRectangle
 $isUi=$c.ControlType -in $CT::Button,$CT::TabItem,$CT::MenuItem,$CT::Menu,$CT::CheckBox,$CT::RadioButton
 @{type=$c.ControlType.ProgrammaticName.Replace('ControlType.','');cls=$c.ClassName;aid=$c.AutomationId
   name=if($isUi){$c.Name}else{$null};name_len=if($c.Name){$c.Name.Length}else{0}
   off=$c.IsOffscreen;enabled=$c.IsEnabled;hwnd=$c.NativeWindowHandle
   x=[int]$r.Left;y=[int]$r.Top;w=[int]$r.Width;h=[int]$r.Height}
}
$out=@{error=$null;data=$null}
$sw=[Diagnostics.Stopwatch]::StartNew()
try {
 $out.data=. ([scriptblock]::Create([IO.File]::ReadAllText($SnippetPath)))
}catch{
 $out.error=$_.Exception.Message
 $out.where=$_.InvocationInfo.PositionMessage
}finally{
 $out.ms=$sw.ElapsedMilliseconds
 $out.dispatched=[bool]$script:dispatched
 [IO.File]::WriteAllText($OutputPath,($out|ConvertTo-Json -Depth 12),[Text.UTF8Encoding]::new($false))
}
