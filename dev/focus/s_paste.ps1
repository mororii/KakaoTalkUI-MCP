# snippet for dev/ps.py: can a file on the clipboard be pasted into an open room without real keys?
#   python dev/ps.py dev/focus/s_paste.ps1 '{"room":"@SELF","path":"<a small file>","variant":"keys"}'
# variant: keys   = Ctrl and V as posted key messages
#          char   = the Ctrl+V character (0x16) as a posted WM_CHAR
#          attach = V posted while this thread shares KakaoTalk's key state and holds Ctrl down in it
#          menu   = the input box's right-click menu, "paste" pressed with a posted click
# "clip":"text" puts a short text on the clipboard instead of the file.
# "send":true presses Send in KakaoTalk's confirm window (the self chat only); otherwise it is cancelled.
# The clipboard is used only when it holds plain text or nothing, and is put back afterwards.
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class PasteProbe {
 [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
 [DllImport("user32.dll")] static extern bool AttachThreadInput(uint a,uint b,bool attach);
 [DllImport("user32.dll")] static extern bool GetKeyboardState(byte[] s);
 [DllImport("user32.dll")] static extern bool SetKeyboardState(byte[] s);
 [DllImport("user32.dll")] static extern bool ScreenToClient(IntPtr h,ref POINT p);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [StructLayout(LayoutKind.Sequential)] struct POINT {public int X,Y;}
 static IntPtr L(int scan,bool up){long v=1|((long)scan<<16); if(up) v|=0xC0000000L; return new IntPtr(v);}
 public static void CtrlV(IntPtr h){
  PostMessageW(h,0x100,(IntPtr)0x11,L(0x1D,false)); PostMessageW(h,0x100,(IntPtr)0x56,L(0x2F,false));
  PostMessageW(h,0x101,(IntPtr)0x56,L(0x2F,true)); PostMessageW(h,0x101,(IntPtr)0x11,L(0x1D,true));
 }
 public static void CtrlChar(IntPtr h){PostMessageW(h,0x102,(IntPtr)0x16,(IntPtr)1);}
 public static void Escape(IntPtr h){PostMessageW(h,0x100,(IntPtr)0x1B,L(0x01,false)); PostMessageW(h,0x101,(IntPtr)0x1B,L(0x01,true));}
 public static bool Attached(IntPtr h,int holdMs){
  uint pid; uint target=GetWindowThreadProcessId(h,out pid); uint me=GetCurrentThreadId();
  byte[] s=new byte[256]; GetKeyboardState(s);          // gives this thread its message queue first
  if(!AttachThreadInput(me,target,true)) return false;
  try{
   GetKeyboardState(s); byte old=s[0x11]; s[0x11]=0x80; SetKeyboardState(s);
   PostMessageW(h,0x100,(IntPtr)0x56,L(0x2F,false)); PostMessageW(h,0x101,(IntPtr)0x56,L(0x2F,true));
   System.Threading.Thread.Sleep(holdMs);
   GetKeyboardState(s); s[0x11]=old; SetKeyboardState(s);
  } finally {AttachThreadInput(me,target,false);}
  return true;
 }
 public static bool RightClick(IntPtr h,int sx,int sy){
  POINT p; p.X=sx; p.Y=sy; if(!ScreenToClient(h,ref p)) return false;
  IntPtr at=new IntPtr((p.Y<<16)|(p.X&0xFFFF));
  return PostMessageW(h,0x204,(IntPtr)2,at) && PostMessageW(h,0x205,IntPtr.Zero,at);
 }
}
'@
$processId=[int]$request.process_id
$room=ReadyRoom $request.room
$field=InputBox $room
$hwnd=[IntPtr]$room.Current.NativeWindowHandle
if((Value $field).Current.Value){throw 'the room has a draft; nothing was done'}
if(@([KakaoUia]::FindByClassPrefix($room,'FileTransferWindow')).Count){throw 'a file preview is open; nothing was done'}
if(-not [IO.File]::Exists($request.path)){throw 'file to paste not found'}
$name=[IO.Path]::GetFileName($request.path)
$Clip=[System.Windows.Forms.Clipboard]
$held=$Clip::GetDataObject()
$formats=if($held){@($held.GetFormats()).Count}else{0}
$text=$null
if($formats){
 if(-not $Clip::ContainsText() -or $Clip::ContainsImage() -or $Clip::ContainsFileDropList()){
  return @{skipped='the clipboard holds something that cannot be put back';formats=$formats}
 }
 $text=$Clip::GetText()
}
$facts=[ordered]@{variant=$request.variant;clipboard_formats_before=$formats}
$before=FileBubbleCount $room 'file' $name
try {
 if($request.clip -eq 'text'){$Clip::SetText('paste check 123')}
 elseif($request.clip -in 'image','both'){
  # A small picture as a bitmap; with 'both' the file list rides along in the same clipboard.
  Add-Type -AssemblyName System.Drawing
  $bitmap=New-Object System.Drawing.Bitmap 64,48
  $paint=[System.Drawing.Graphics]::FromImage($bitmap);$paint.Clear([System.Drawing.Color]::SteelBlue);$paint.Dispose()
  $data=New-Object System.Windows.Forms.DataObject
  $data.SetImage($bitmap)
  if($request.clip -eq 'both'){
   $files=New-Object System.Collections.Specialized.StringCollection
   [void]$files.Add($request.path)
   $data.SetFileDropList($files)
  }
  $Clip::SetDataObject($data,$true)
 }
 else {
  $files=New-Object System.Collections.Specialized.StringCollection
  [void]$files.Add($request.path)
  $Clip::SetFileDropList($files)
 }
 $facts.caret_placed=[bool](Press $field)      # the press puts the caret in the input box
 Start-Sleep -Milliseconds 200
 $clock=[Diagnostics.Stopwatch]::StartNew()
 switch($request.variant){
  'keys'   {[PasteProbe]::CtrlV($hwnd)}
  'char'   {[PasteProbe]::CtrlChar($hwnd)}
  'attach' {$facts.attached=[PasteProbe]::Attached($hwnd,250)}
  'menu'   {
   $box=$field.Current.BoundingRectangle
   $facts.right_click=[PasteProbe]::RightClick($hwnd,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))
   $popup=WaitFor {@([KakaoMsg]::ProcessWindows($processId,'Qt6103QWindowPopupSaveBits')) | Select-Object -First 1} 1500
   $facts.menu_opened=[bool]$popup
   if($popup){
    $menu=$AE::FromHandle([IntPtr]$popup)
    $all=@($menu.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition))
    $facts.menu_items=@($all | Where-Object {$_.Current.Name} | ForEach-Object {$_.Current.Name} | Select-Object -First 12)
    $paste=$all | Where-Object {$_.Current.Name -match '^(붙여넣기|붙여 넣기|Paste)'} | Select-Object -First 1
    $facts.paste_item=[bool]$paste
    if($paste){$facts.paste_pressed=[bool](Press $paste)} else {[void][KakaoMsg]::Close([IntPtr]$popup)}
   }
  }
  default {throw 'unknown variant'}
 }
 $front=0;$ours=0;$looks=0;$confirm=$null
 while($clock.ElapsedMilliseconds -lt 2500 -and -not $confirm){
  Start-Sleep -Milliseconds 40;$looks++
  $ahead=[PasteProbe]::GetForegroundWindow()
  if($ahead -eq $hwnd){$front++}
  try {if($AE::FromHandle($ahead).Current.ProcessId -eq $processId){$ours++}} catch {}
  foreach($kind in 'FileTransferWindow','ClipboardImageWindow'){
   try {$confirm=@([KakaoUia]::FindByClassPrefix((ReadyRoom $request.room),$kind)) | Select-Object -First 1} catch {}
   if($confirm){$facts.confirm_kind=$kind;break}
  }
 }
 $facts.confirm_window=[bool]$confirm
 $facts.kakaotalk_in_front_looks="$ours of $looks"
 if($confirm){
  # Does the confirm window itself come in front of what the user is doing?
  $seen=0
  for($i=0;$i -lt 10;$i++){
   Start-Sleep -Milliseconds 40
   try {if($AE::FromHandle([PasteProbe]::GetForegroundWindow()).Current.ProcessId -eq $processId){$seen++}} catch {}
  }
  $facts.kakaotalk_in_front_after="$seen of 10"
 }
 $facts.waited_ms=[int]$clock.ElapsedMilliseconds
 $facts.room_in_front_looks="$front of $looks"
 $facts.draft_len_after=([string](Value (InputBox (ReadyRoom $request.room))).Current.Value).Length
 if($confirm){
  $buttons=@($confirm.FindAll($TS::Descendants,(New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty,$CT::Button))))
  $facts.confirm_buttons=@($buttons | ForEach-Object {$_.Current.Name})
  if($request.send){
   $send=@($buttons | Where-Object {$_.Current.IsEnabled -and ($_.Current.ClassName -like 'MainButton*' -or $_.Current.Name -match '^(\d+\s*개\s*)?(전송|보내기)$|^Send( \d+)?$')})
   if($send.Count -eq 1){
    $script:dispatched=$true
    PressOrInvoke $send[0]
    $facts.sent=[bool](WaitFor {if((FileBubbleCount (ReadyRoom $request.room) 'file' $name) -gt $before -or (LastRowIs (ReadyRoom $request.room) 'file' $name)){$true}} 6000)
   } else {$facts.sent=$false;$facts.send_buttons=$send.Count}
  } else {
   $cancel=$buttons | Where-Object {$_.Current.Name -match '^(취소|닫기|Cancel|Close)$'} | Select-Object -First 1
   if($cancel){[void](Press $cancel)} else {[PasteProbe]::Escape($hwnd)}
   $facts.cancelled=[bool](WaitFor {if(-not @([KakaoUia]::FindByClassPrefix((ReadyRoom $request.room),$facts.confirm_kind)).Count){$true}} 2500)
   $facts.sent_anyway=((FileBubbleCount (ReadyRoom $request.room) 'file' $name) -gt $before)
  }
 }
 $left=InputBox (ReadyRoom $request.room)
 if((Value $left).Current.Value){$facts.draft_cleared=[bool](TypeInto $left '')}
} finally {
 if($text){$Clip::SetText($text)} else {$Clip::Clear()}
 $facts.clipboard_put_back=$true
}
$facts.room_in_front_now=([PasteProbe]::GetForegroundWindow() -eq $hwnd)
$facts
