$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName WindowsBase
function InitializeInput {
 if(('KakaoInput' -as [type]) -and ('KakaoUia' -as [type])){return}
 Add-Type -AssemblyName System.Drawing
 $refs=@(
  [System.Windows.Automation.AutomationElement].Assembly.Location,
  [System.Windows.Automation.ControlType].Assembly.Location,
  [System.Windows.Rect].Assembly.Location,
  'System.dll',
  'System.Core.dll',
  'System.Drawing.dll'
 )
 Add-Type -ReferencedAssemblies $refs -TypeDefinition @'
using System;
using System.Collections;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows;
using System.Windows.Automation;

public class KakaoInput {
 [StructLayout(LayoutKind.Sequential)] public struct Point {public int X; public int Y;}
 [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
 [DllImport("user32.dll")] public static extern bool GetCursorPos(out Point p);
 public static Point Cursor(){Point p; if(!GetCursorPos(out p)) throw new InvalidOperationException("Cursor unavailable"); return p;}
 [StructLayout(LayoutKind.Sequential)] private struct LastInput { public uint Size; public uint Tick; }
 [DllImport("user32.dll")] private static extern bool GetLastInputInfo(ref LastInput info);
 public static uint InputTick(){var info=new LastInput{Size=8}; if(!GetLastInputInfo(ref info)) throw new InvalidOperationException("Input time unavailable"); return info.Tick;}
 [StructLayout(LayoutKind.Sequential)] public struct Rect { public int Left,Top,Right,Bottom; }
 [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h,out Rect rect);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out Rect rect);
 public static System.Drawing.Bitmap CaptureRendered(IntPtr hwnd,int logicalW,int logicalH,uint flags){
  int bufW=Math.Min(4096,Math.Max(logicalW*3,logicalW));
  int bufH=Math.Min(4096,Math.Max(logicalH*3,logicalH));
  var bmp=new System.Drawing.Bitmap(bufW,bufH,System.Drawing.Imaging.PixelFormat.Format32bppArgb);
  try {
   using(var g=System.Drawing.Graphics.FromImage(bmp)){
    g.Clear(System.Drawing.Color.FromArgb(255,254,1,253));
    IntPtr dc=g.GetHdc();
    try {if(!PrintWindow(hwnd,dc,flags)) throw new InvalidOperationException("Control capture failed");}
    finally {g.ReleaseHdc(dc);}
   }
   var rect=new System.Drawing.Rectangle(0,0,bufW,bufH);
   var data=bmp.LockBits(rect,System.Drawing.Imaging.ImageLockMode.ReadOnly,System.Drawing.Imaging.PixelFormat.Format32bppArgb);
   int maxX=-1,maxY=-1;
   try {
    int stride=Math.Abs(data.Stride);
    byte[] raw=new byte[stride*bufH];
    Marshal.Copy(data.Scan0,raw,0,raw.Length);
    for(int y=bufH-1;y>=0;y--){
     int row=y*stride;
     for(int x=bufW-1;x>=0;x--){
      int idx=row+x*4;
      if(!(raw[idx]==253 && raw[idx+1]==1 && raw[idx+2]==254)){
       if(y>maxY) maxY=y;
       if(x>maxX) maxX=x;
       break;
      }
     }
     if(maxY>=0 && maxX==bufW-1) break;
    }
    for(int y=0;y<=maxY && maxX<bufW-1;y++){
     int row=y*stride;
     for(int x=bufW-1;x>maxX;x--){
      int idx=row+x*4;
      if(!(raw[idx]==253 && raw[idx+1]==1 && raw[idx+2]==254)){maxX=x;break;}
     }
    }
   } finally {bmp.UnlockBits(data);}
   int cropW=Math.Max(1,Math.Min(bufW,(maxX>=0)?(maxX+1):logicalW));
   int cropH=Math.Max(1,Math.Min(bufH,(maxY>=0)?(maxY+1):logicalH));
   if(cropW==bufW && cropH==bufH) return bmp;
   var cropped=bmp.Clone(new System.Drawing.Rectangle(0,0,cropW,cropH),System.Drawing.Imaging.PixelFormat.Format32bppArgb);
   bmp.Dispose();
   return cropped;
  } catch {bmp.Dispose();throw;}
 }
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h,IntPtr dc,uint flags);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hwnd);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] private static extern IntPtr SendMessageTimeoutW(IntPtr hwnd,uint message,IntPtr w,IntPtr l,uint flags,uint timeout,out IntPtr result);
 public static bool ReplaceFilename(IntPtr hwnd,string text){
  IntPtr result;
  if(hwnd==IntPtr.Zero || SendMessageTimeoutW(hwnd,0xB1,IntPtr.Zero,new IntPtr(-1),2,500,out result)==IntPtr.Zero) return false;
  IntPtr value=Marshal.StringToHGlobalUni(text);
  try { return SendMessageTimeoutW(hwnd,0xC2,new IntPtr(1),value,2,500,out result)!=IntPtr.Zero; }
  finally { Marshal.FreeHGlobal(value); }
 }
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] private static extern IntPtr SendMessageTimeoutW(IntPtr h,uint m,IntPtr w,System.Text.StringBuilder l,uint f,uint t,out IntPtr result);
 public static bool FilenameEquals(IntPtr h,string path){
  var value=new System.Text.StringBuilder(path.Length+2); IntPtr result;
  return SendMessageTimeoutW(h,0x0D,new IntPtr(value.Capacity),value,2,500,out result)!=IntPtr.Zero && value.ToString()==path;
 }
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
 public static bool PasteFile(IntPtr room,IntPtr edit,uint sequence){
  return PasteFile(room,edit,sequence,"");
 }
 public static bool PasteFile(IntPtr room,IntPtr edit,uint sequence,string hint){
  IntPtr result;
  bool emptyOrHint=FilenameEquals(edit,"") || (!string.IsNullOrEmpty(hint) && FilenameEquals(edit,hint));
  if(!(IsChild(room,edit) && emptyOrHint && GetClipboardSequenceNumber()==sequence)) return false;
  if(!string.IsNullOrEmpty(hint) && FilenameEquals(edit,hint)){
   SendMessageTimeoutW(edit,0xB1,IntPtr.Zero,new IntPtr(-1),2,500,out result);
  }
  return SendMessageTimeoutW(edit,0x302,IntPtr.Zero,IntPtr.Zero,2,1500,out result)!=IntPtr.Zero;
 }
 public static bool CursorAt(int x,int y){Point p; return GetCursorPos(out p) && p.X == x && p.Y == y;}
 [DllImport("user32.dll")] public static extern uint GetClipboardSequenceNumber();
 [DllImport("user32.dll")] private static extern IntPtr GetClipboardOwner();
 [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint pid);
 public static uint ClipboardOwnerPid(){uint pid; GetWindowThreadProcessId(GetClipboardOwner(),out pid); return pid;}
 [DllImport("user32.dll")] public static extern void keybd_event(byte k,byte s,uint f,UIntPtr e);
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int n);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern IntPtr GetWindow(IntPtr h,uint cmd);
 [DllImport("user32.dll")] public static extern bool IsChild(IntPtr h,IntPtr child);
 [DllImport("user32.dll")] public static extern IntPtr GetLastActivePopup(IntPtr h);
 [DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y);
 [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h,ref Point p);
 [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(Point p);
 [DllImport("user32.dll")] public static extern void mouse_event(uint f,int x,int y,int d,UIntPtr e);
 public static void BinarizeDarkText(System.Drawing.Bitmap bmp){
  var rect=new System.Drawing.Rectangle(0,0,bmp.Width,bmp.Height);
  var data=bmp.LockBits(rect,System.Drawing.Imaging.ImageLockMode.ReadWrite,System.Drawing.Imaging.PixelFormat.Format32bppArgb);
  try {
   int bytes=Math.Abs(data.Stride)*bmp.Height;
   byte[] buf=new byte[bytes];
   Marshal.Copy(data.Scan0,buf,0,bytes);
   for(int i=0;i+3<bytes;i+=4){
    byte b=buf[i], g=buf[i+1], r=buf[i+2];
    byte v=(r<115 && g<115 && b<115) ? (byte)0 : (byte)255;
    buf[i]=v; buf[i+1]=v; buf[i+2]=v; buf[i+3]=255;
   }
   Marshal.Copy(buf,0,data.Scan0,bytes);
  } finally {
   bmp.UnlockBits(data);
  }
 }
}

public class KakaoUia {
 public sealed class BubbleParts {
  public string[] Bodies;
  public bool Photo;
  public bool File;
  public bool Video;
  public string FileName;
 }

 public sealed class SortedItem {
  public AutomationElement Element;
  public string Label;
  public double Top;
 }

 public sealed class RoomSummary {
  public string Title;
  public int Hwnd;
 }

 public sealed class ChatListEntry {
  public string Title;
  public string Name;
  public string RawLabel;
  public bool IsOffscreen;
 }

 private static readonly Regex SendButtonRegex = new Regex(
  @"^(전송|보내기|Send)(\([A-Za-z]\))?$", RegexOptions.Compiled | RegexOptions.IgnoreCase);
 private static readonly Regex ModalClassRegex = new Regex(
  @"(ClipboardImageWindow|File.*(Window|Dialog)|Confirm.*(Window|Dialog))", RegexOptions.Compiled | RegexOptions.IgnoreCase);
 private static readonly Regex ChatTitleRegex = new Regex(
  @"^(?:(?:팀채팅|그룹채팅|오픈채팅|나와의 채팅), )?([^,]+)(?:, .*)?$", RegexOptions.Compiled);
 private static readonly Regex DrawerContainerRegex = new Regex(
  @"(대화상대|참여자|채팅방 서랍|서랍|Participant|Member|Drawer)", RegexOptions.Compiled | RegexOptions.IgnoreCase);
 private static readonly Regex ParticipantSkipRegex = new Regex(
  @"^(?:대화상대 초대|초대|Invite|채팅방 나가기|나가기|Leave|더보기|More)$", RegexOptions.Compiled | RegexOptions.IgnoreCase);
 private static readonly Regex DrawerExactBtnRegex = new Regex(
  @"^(?:채팅방 서랍|서랍|대화상대|참여자|Chat Drawer|Drawer|Participants|Members)(?:\s*\d+)?$", RegexOptions.Compiled | RegexOptions.IgnoreCase);
 private static readonly Regex DrawerExcludeBtnRegex = new Regex(
  @"(초대|나가기|Invite|Leave|검색|Search|전송|보내기|Send|닫기|Close|파일|File|이모티콘|Emoticon)", RegexOptions.Compiled | RegexOptions.IgnoreCase);
 private static readonly Regex MenuBtnRegex = new Regex(
  @"^(?:메뉴|Menu)$", RegexOptions.Compiled | RegexOptions.IgnoreCase);

 private static AutomationElementCollection FindAllRetry(
  AutomationElement root, TreeScope scope, Condition condition, CacheRequest cache) {
  for (int attempt = 0; attempt < 3; attempt++) {
   try {
    if (cache != null) {
     using (cache.Activate()) {
      return root.FindAll(scope, condition);
     }
    }
    return root.FindAll(scope, condition);
   } catch {
    if (attempt == 2) throw;
    Thread.Sleep(150);
   }
  }
  return null;
 }

 public static AutomationElement[] FindProcessWindows(int pid) {
  var cache = new CacheRequest();
  cache.TreeScope = TreeScope.Element;
  cache.Add(AutomationElement.ClassNameProperty);
  cache.Add(AutomationElement.NameProperty);
  cache.Add(AutomationElement.NativeWindowHandleProperty);
  var cond = new PropertyCondition(AutomationElement.ProcessIdProperty, pid);
  using (cache.Activate()) {
   var col = AutomationElement.RootElement.FindAll(TreeScope.Children, cond);
   var list = new AutomationElement[col.Count];
   for (int i = 0; i < col.Count; i++) list[i] = col[i];
   return list;
  }
 }

 public static AutomationElement FindMainWindow(int pid) {
  var wins = FindProcessWindows(pid);
  AutomationElement match = null;
  int count = 0;
  for (int i = 0; i < wins.Length; i++) {
   string cls = wins[i].Cached.ClassName ?? "";
   if (cls.StartsWith("MainWindow", StringComparison.OrdinalIgnoreCase)) {
    match = wins[i];
    count++;
   }
  }
  if (count != 1) throw new InvalidOperationException("KakaoTalk main window not found");
  return match;
 }

 public static AutomationElement[] FindChatWindows(int pid, string exactName) {
  var wins = FindProcessWindows(pid);
  var list = new List<AutomationElement>();
  for (int i = 0; i < wins.Length; i++) {
   string cls = wins[i].Cached.ClassName ?? "";
   if (cls.IndexOf("ChatWindow", StringComparison.OrdinalIgnoreCase) >= 0) {
    if (exactName == null || string.Equals(wins[i].Cached.Name, exactName, StringComparison.Ordinal)) {
     list.Add(wins[i]);
    }
   }
  }
  return list.ToArray();
 }

 public static RoomSummary[] GetRooms(int pid) {
  var wins = FindChatWindows(pid, null);
  var result = new RoomSummary[wins.Length];
  for (int i = 0; i < wins.Length; i++) {
   result[i] = new RoomSummary {
    Title = wins[i].Cached.Name ?? "",
    Hwnd = wins[i].Cached.NativeWindowHandle
   };
  }
  return result;
 }

 public static AutomationElement[] FindByClassPrefix(AutomationElement root, string prefix) {
  var cache = new CacheRequest();
  cache.TreeScope = TreeScope.Element;
  cache.Add(AutomationElement.ClassNameProperty);
  var col = FindAllRetry(root, TreeScope.Descendants, Condition.TrueCondition, cache);
  var list = new List<AutomationElement>();
  for (int i = 0; i < col.Count; i++) {
   var el = col[i];
   string cls = el.Cached.ClassName ?? "";
   if (cls.StartsWith(prefix, StringComparison.OrdinalIgnoreCase)) {
    list.Add(el);
   }
  }
  return list.ToArray();
 }

 public static AutomationElement[] FindSendButtons(AutomationElement container) {
  var cond = new AndCondition(
   new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Button),
   new PropertyCondition(AutomationElement.IsEnabledProperty, true),
   new PropertyCondition(AutomationElement.IsOffscreenProperty, false));
  var cache = new CacheRequest();
  cache.TreeScope = TreeScope.Element;
  cache.Add(AutomationElement.NameProperty);
  var col = FindAllRetry(container, TreeScope.Descendants, cond, cache);
  var list = new List<AutomationElement>();
  for (int i = 0; i < col.Count; i++) {
   var el = col[i];
   string name = (el.Cached.Name ?? "").Replace("&", "");
   if (SendButtonRegex.IsMatch(name)) {
    list.Add(el);
   }
  }
  return list.ToArray();
 }

 public static bool HasRoomModal(AutomationElement room) {
  var cond = new PropertyCondition(AutomationElement.IsOffscreenProperty, false);
  var cache = new CacheRequest();
  cache.TreeScope = TreeScope.Element;
  cache.Add(AutomationElement.ClassNameProperty);
  var col = FindAllRetry(room, TreeScope.Descendants, cond, cache);
  for (int i = 0; i < col.Count; i++) {
   string cls = col[i].Cached.ClassName ?? "";
   if (ModalClassRegex.IsMatch(cls)) return true;
  }
  return false;
 }

 public static AutomationElement FindChatTab(AutomationElement main) {
  var cond = new OrCondition(
   new PropertyCondition(AutomationElement.NameProperty, "채팅"),
   new PropertyCondition(AutomationElement.NameProperty, "Chats"));
  var cache = new CacheRequest();
  cache.TreeScope = TreeScope.Element;
  cache.Add(AutomationElement.ClassNameProperty);
  var col = FindAllRetry(main, TreeScope.Descendants, cond, cache);
  for (int i = 0; i < col.Count; i++) {
   string cls = col[i].Cached.ClassName ?? "";
   if (cls.StartsWith("TabMenuButton", StringComparison.OrdinalIgnoreCase)) {
    return col[i];
   }
  }
  return null;
 }

 public static AutomationElement[] FindMatchingSearchItems(
  AutomationElement main, string roomName, string namePattern, bool selfOnly) {
  var cond = new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem);
  var cache = new CacheRequest();
  cache.TreeScope = TreeScope.Element;
  cache.Add(AutomationElement.NameProperty);
  var col = FindAllRetry(main, TreeScope.Descendants, cond, cache);
  var rx = new Regex(namePattern, RegexOptions.CultureInvariant);
  var list = new List<AutomationElement>();
  for (int i = 0; i < col.Count; i++) {
   string name = col[i].Cached.Name ?? "";
   if ((!selfOnly && string.Equals(name, roomName, StringComparison.Ordinal)) || rx.IsMatch(name)) {
    list.Add(col[i]);
   }
  }
  return list.ToArray();
 }

 public static AutomationElement[] FindChatItems(AutomationElement room) {
  var cond = new PropertyCondition(AutomationElement.ClassNameProperty, "CommonChatItemDelegate");
  var cache = new CacheRequest();
  cache.TreeScope = TreeScope.Element;
  cache.Add(AutomationElement.NameProperty);
  cache.Add(AutomationElement.BoundingRectangleProperty);
  var col = FindAllRetry(room, TreeScope.Descendants, cond, cache);
  var list = new AutomationElement[col.Count];
  for (int i = 0; i < col.Count; i++) list[i] = col[i];
  return list;
 }

 public static SortedItem[] SortChatItems(IEnumerable items) {
  var list = new List<SortedItem>();
  foreach (object obj in items) {
   var el = obj as AutomationElement;
   if (el == null) continue;
   string label;
   Rect rect;
   try {
    label = el.Cached.Name ?? "";
    rect = el.Cached.BoundingRectangle;
   } catch (InvalidOperationException) {
    label = el.Current.Name ?? "";
    rect = el.Current.BoundingRectangle;
   }
   list.Add(new SortedItem { Element = el, Label = label, Top = rect.Top });
  }
  list.Sort((a, b) => a.Top.CompareTo(b.Top));
  return list.ToArray();
 }

 public static BubbleParts GetBubbleParts(AutomationElement item) {
  var cache = new CacheRequest();
  cache.TreeScope = TreeScope.Element;
  cache.Add(AutomationElement.ClassNameProperty);
  cache.Add(AutomationElement.NameProperty);
  var col = FindAllRetry(item, TreeScope.Descendants, Condition.TrueCondition, cache);
  var bodies = new List<string>();
  bool photo = false, file = false, video = false;
  string fileName = null;
  for (int i = 0; i < col.Count; i++) {
   var child = col[i];
   string cls = child.Cached.ClassName ?? "";
   if (cls.StartsWith("TalkObjectText", StringComparison.OrdinalIgnoreCase)) {
    object pat;
    if (child.TryGetCurrentPattern(TextPattern.Pattern, out pat)) {
     bodies.Add(((TextPattern)pat).DocumentRange.GetText(-1));
    }
   } else if (cls.StartsWith("ChatLogContentPhoto", StringComparison.OrdinalIgnoreCase) ||
              cls.StartsWith("ChatLogContentImages", StringComparison.OrdinalIgnoreCase)) {
    // ChatLogContentImages is a bundle of photos sent together.
    photo = true;
   } else if (cls.StartsWith("ChatLogContentFile", StringComparison.OrdinalIgnoreCase)) {
    file = true;
   } else if (cls.IndexOf("ChatLogContentVideo", StringComparison.OrdinalIgnoreCase) >= 0) {
    video = true;
   } else if (fileName == null && cls.StartsWith("EmojiText", StringComparison.OrdinalIgnoreCase)) {
    fileName = child.Cached.Name;
   }
  }
  return new BubbleParts {
   Bodies = bodies.ToArray(),
   Photo = photo,
   File = file,
   Video = video,
   FileName = fileName
  };
 }

 public static ChatListEntry[] FindChatListEntries(AutomationElement main) {
  var cond = new OrCondition(
   new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem),
   new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.DataItem));
  var cache = new CacheRequest();
  cache.TreeScope = TreeScope.Element;
  cache.Add(AutomationElement.NameProperty);
  cache.Add(AutomationElement.ClassNameProperty);
  cache.Add(AutomationElement.IsOffscreenProperty);
  var col = FindAllRetry(main, TreeScope.Descendants, cond, cache);
  var entries = new List<ChatListEntry>();
  for (int i = 0; i < col.Count; i++) {
   var el = col[i];
   string cls = el.Cached.ClassName ?? "";
   if (cls.StartsWith("TextField", StringComparison.OrdinalIgnoreCase) ||
       cls.StartsWith("TabMenuButton", StringComparison.OrdinalIgnoreCase)) continue;
   string raw = el.Cached.Name ?? "";
   if (string.IsNullOrWhiteSpace(raw)) continue;
   var m = ChatTitleRegex.Match(raw);
   string title = m.Success ? m.Groups[1].Value : raw;
   entries.Add(new ChatListEntry {
    Title = title,
    Name = title,
    RawLabel = raw,
    IsOffscreen = el.Cached.IsOffscreen
   });
  }
  return entries.ToArray();
 }

 public static string[] FindParticipantNames(AutomationElement container, bool requireDrawerContainer) {
  var itemCond = new OrCondition(
   new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem),
   new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.DataItem));
  var cache = new CacheRequest();
  cache.TreeScope = TreeScope.Element;
  cache.Add(AutomationElement.NameProperty);
  cache.Add(AutomationElement.ClassNameProperty);

  var targets = new List<AutomationElement>();
  if (requireDrawerContainer) {
   var allCache = new CacheRequest();
   allCache.TreeScope = TreeScope.Element;
   allCache.Add(AutomationElement.NameProperty);
   allCache.Add(AutomationElement.ClassNameProperty);
   allCache.Add(AutomationElement.ControlTypeProperty);
   allCache.Add(AutomationElement.IsOffscreenProperty);
   var all = FindAllRetry(container, TreeScope.Descendants, Condition.TrueCondition, allCache);
   for (int i = 0; i < all.Count; i++) {
    var el = all[i];
    if (el.Cached.IsOffscreen || el.Cached.ControlType == ControlType.Button) continue;
    string cls = el.Cached.ClassName ?? "";
    string nm = el.Cached.Name ?? "";
    if (string.Equals(cls, "CommonChatItemDelegate", StringComparison.Ordinal)) continue;
    if (DrawerContainerRegex.IsMatch(cls) || DrawerContainerRegex.IsMatch(nm)) {
     targets.Add(el);
    }
   }
  } else {
   targets.Add(container);
  }

  var seen = new HashSet<string>(StringComparer.Ordinal);
  var results = new List<string>();
  for (int t = 0; t < targets.Count; t++) {
   var col = FindAllRetry(targets[t], TreeScope.Descendants, itemCond, cache);
   for (int i = 0; i < col.Count; i++) {
    var el = col[i];
    string cls = el.Cached.ClassName ?? "";
    if (string.Equals(cls, "CommonChatItemDelegate", StringComparison.Ordinal) ||
        cls.StartsWith("TabMenuButton", StringComparison.OrdinalIgnoreCase) ||
        cls.StartsWith("TextField", StringComparison.OrdinalIgnoreCase)) continue;
    string name = (el.Cached.Name ?? "").Trim();
    if (name.Length == 0 || ParticipantSkipRegex.IsMatch(name)) continue;
    if (seen.Add(name)) results.Add(name);
   }
  }
  return results.ToArray();
 }

 public static AutomationElement FindDrawerButton(AutomationElement room) {
  var cond = new AndCondition(
   new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Button),
   new PropertyCondition(AutomationElement.IsEnabledProperty, true),
   new PropertyCondition(AutomationElement.IsOffscreenProperty, false));
  var cache = new CacheRequest();
  cache.TreeScope = TreeScope.Element;
  cache.Add(AutomationElement.NameProperty);
  var col = FindAllRetry(room, TreeScope.Descendants, cond, cache);
  AutomationElement partialMatch = null;
  AutomationElement menuMatch = null;
  for (int i = 0; i < col.Count; i++) {
   string name = (col[i].Cached.Name ?? "").Replace("&", "").Trim();
   if (name.Length == 0) continue;
   if (DrawerExactBtnRegex.IsMatch(name)) return col[i];
   if (partialMatch == null && DrawerContainerRegex.IsMatch(name) && !DrawerExcludeBtnRegex.IsMatch(name)) {
    partialMatch = col[i];
   } else if (menuMatch == null && MenuBtnRegex.IsMatch(name)) {
    menuMatch = col[i];
   }
  }
  return partialMatch ?? menuMatch;
 }

 public static Hashtable InspectTree(AutomationElement root, int maxDepth, int maxNodes) {
  int visited = 0;
  var sb = new StringBuilder();
  var node = WalkNode(TreeWalker.ControlViewWalker, root, 0, maxDepth, maxNodes, ref visited, sb, false);
  var res = new Hashtable();
  res["node"] = node;
  res["tree_text"] = sb.ToString();
  res["truncated"] = visited >= maxNodes;
  return res;
 }

 private static Hashtable WalkNode(
  TreeWalker walker, AutomationElement el, int depth, int maxDepth, int maxNodes,
  ref int visited, StringBuilder sb, bool insideChatBubble) {
  visited++;
  AutomationElement.AutomationElementInformation cur;
  try {
   cur = el.Current;
  } catch {
   return null;
  }
  string cls = cur.ClassName ?? "";
  string ctype = cur.ControlType != null ? cur.ControlType.ProgrammaticName : "";
  string aid = cur.AutomationId ?? "";
  bool isBubble = insideChatBubble ||
   string.Equals(cls, "CommonChatItemDelegate", StringComparison.Ordinal) ||
   cls.StartsWith("TalkObjectText", StringComparison.OrdinalIgnoreCase);
  string name = isBubble ? "[redacted]" : (cur.Name ?? "");

  sb.Append(' ', depth * 2).Append(ctype).Append(" class=").Append(cls);
  if (aid.Length > 0) sb.Append(" id=").Append(aid);
  if (name.Length > 0) sb.Append(" name=").Append(name.Length > 80 ? name.Substring(0, 80) + "..." : name);
  sb.AppendLine();

  var children = new List<Hashtable>();
  if (depth < maxDepth && visited < maxNodes && !isBubble) {
   AutomationElement child = null;
   try { child = walker.GetFirstChild(el); } catch {}
   while (child != null && visited < maxNodes) {
    var walked = WalkNode(walker, child, depth + 1, maxDepth, maxNodes, ref visited, sb, isBubble);
    if (walked != null) children.Add(walked);
    try { child = walker.GetNextSibling(child); } catch { child = null; }
   }
  }
  var dict = new Hashtable();
  dict["class_name"] = cls;
  dict["control_type"] = ctype;
  dict["automation_id"] = aid;
  dict["name"] = name;
  dict["is_enabled"] = cur.IsEnabled;
  dict["is_offscreen"] = cur.IsOffscreen;
  dict["children"] = children.ToArray();
  return dict;
 }
}
'@
 [void][KakaoInput]::SetProcessDPIAware()
}
function InitializeUia { InitializeInput }
function InitializeForms {
 if($script:formsLoaded){return}
 Add-Type -AssemblyName System.Windows.Forms
 $script:formsLoaded=$true
}
function InitializeOcr {
 if($script:ocrInitialized){return}
 Add-Type -AssemblyName System.Drawing
 Add-Type -AssemblyName System.Runtime.WindowsRuntime
 $null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
 $null=[Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
 $null=[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
 $null=[Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
 $null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
 $null=[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
 $script:ocrAsTask=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
 } | Select-Object -First 1
 $script:ocrEngine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('ko-KR'))
 $script:ocrInitialized=$true
}
function AwaitOcr($op,[Type]$type){
 $task=$script:ocrAsTask.MakeGenericMethod($type).Invoke($null,@($op))
 $task.GetAwaiter().GetResult()
}
function Children($element) {
 for($attempt=0;$attempt -lt 3;$attempt++){
  try {return @($element.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition))}
  catch {if($attempt -eq 2){throw};Start-Sleep -Milliseconds 150}
 }
}
function Windows {
 if('KakaoUia' -as [type]){return [KakaoUia]::FindProcessWindows([int]$request.process_id)}
 $condition=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ProcessIdProperty,[int]$request.process_id)
 @([System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,$condition))
}
function MainMissing {
 # KakaoTalk shows no main window (or more than one): what to say, from what it shows instead. A main
 # window that was closed is opened again before a request gets here (qt_controller.reopen_main).
 $classes=@()
 try {$classes=@(Windows | ForEach-Object {[string]$_.Current.ClassName -replace '_QMLTYPE_\d+$',''})} catch {}
 if(@($classes | Where-Object {$_ -like 'LoginWindow*'}).Count){
  return 'KakaoTalk shows its login window: it is not logged in, or has only just started. Nothing was done. The user logs in in the KakaoTalk window; then call again.'
 }
 $seen=if($classes.Count){$classes -join ', '}else{'none'}
 "KakaoTalk main window not found (its windows now: $seen). Nothing was done. If KakaoTalk has only just started, call again in a few seconds. If it stays so, kakao_workspace `"show`" or `"hide`" restarts KakaoTalk properly; never end the KakaoTalk process yourself."
}
function MainNow {
 if('KakaoUia' -as [type]){
  try {return [KakaoUia]::FindMainWindow([int]$request.process_id)} catch {throw (MainMissing)}
 }
 $w = @(Windows | Where-Object {$_.Current.ClassName -like 'MainWindow*'})
 if($w.Count -ne 1){throw (MainMissing)}
 $w[0]
}
function Main {
 # KakaoTalk that is starting shows its login window for a moment, then nothing, then the main window. A
 # request that comes in then waits for it, once (a request asks for the main window many times).
 $deadline=[DateTime]::UtcNow.AddMilliseconds($(if($script:mainMissing){0}else{3000}))
 while($true){
  try {return (MainNow)}
  catch {
   if([DateTime]::UtcNow -ge $deadline){$script:mainMissing=$true;throw}
   Start-Sleep -Milliseconds 150
  }
 }
}
function CodeOf([string]$message){
 # The code of a failure that brought none of its own.
 if($message -match 'login window'){return 'kakaotalk_login'}
 if($message -match 'main window not found'){return 'main_window_missing'}
 if($message -match 'multiple|ambiguous|found (?:[2-9]|[1-9][0-9]+)\b'){return 'room_ambiguous'}
 if($message -match 'existing draft'){return 'draft_exists'}
 if($message -match 'window changed|room changed'){return 'room_changed'}
 if($message -match 'found 0|room not found'){return 'room_not_found'}
 'target_not_verified'
}
function TypingBoxes($w){
 # One answer for each box to type in that the window shows: is it a password box?
 $edit=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
 @($w.FindAll([System.Windows.Automation.TreeScope]::Descendants,$edit) | ForEach-Object {[bool]$_.Current.IsPassword})
}
function LockScreen($w){
 # Lock mode shows boxes for the lock code and nothing else to type in. (The sign-in screen has an
 # account box as well; the ordinary window has no box, or a search box.)
 $boxes=@(TypingBoxes $w)
 $boxes.Count -gt 0 -and @($boxes | Where-Object {-not $_}).Count -eq 0
}
function LockFailure {
 # What to answer when a request failed while KakaoTalk is locked. Nothing once a message has gone out.
 if($script:dispatched){return $null}
 try {
  if(LockScreen (Main)){
   return @{code='kakaotalk_locked';error='KakaoTalk is in lock mode. Enter the lock code in the KakaoTalk window, then try again.'}
  }
 } catch {}
 $null
}
function LockBoxes($w){
 # The lock-code boxes as the screen shows them now, one mark for each: can it be typed in, has it the caret.
 $edit=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
 (@($w.FindAll([System.Windows.Automation.TreeScope]::Descendants,$edit)) | ForEach-Object {"$([int]$_.Current.IsEnabled)$([int]$_.Current.HasKeyboardFocus)"}) -join ' '
}
function Unlock($w,[string]$code){
 # Type the lock code the user put in the MCP settings, as window messages. One digit first: the
 # rest only when the screen reacted, so a screen that is not what it seems gets one key at most.
 # One try: a code KakaoTalk does not accept is reported and never typed again by this request.
 # The code is not written into any message.
 if(-not (LockScreen $w)){return @{locked=$false;typed=0}}
 $count=@(TypingBoxes $w).Count
 if($code -notmatch '^[0-9]+$' -or $code.Length -ne $count){
  $script:failure=@{code='lock_code_invalid';error="The lock code must be $count digits"}
  throw $script:failure.error
 }
 $hwnd=[IntPtr]$w.Current.NativeWindowHandle
 $before=LockBoxes $w
 [void](PostText $hwnd $code.Substring(0,1))
 if(-not (WaitFor {(LockBoxes $w) -cne $before} 1500)){
  $script:failure=@{code='kakaotalk_locked';error='The lock screen did not take a typed digit. One digit was typed and nothing more.'}
  throw $script:failure.error
 }
 [void](PostText $hwnd $code.Substring(1))
 if(-not (WaitFor {try {-not (LockScreen (Main))} catch {$false}} 8000)){
  $script:failure=@{code='lock_code_refused';error='KakaoTalk did not accept the lock code. It was typed once and is not typed again.'}
  throw $script:failure.error
 }
 @{locked=$false;typed=$code.Length}
}
function OpenChats {
 if('KakaoUia' -as [type]){@([KakaoUia]::FindChatWindows([int]$request.process_id,$null))}
 else{@(Windows | Where-Object {$_.Current.ClassName -match 'ChatWindow'})}
}
function DraftBox($w){
 $boxes=if('KakaoUia' -as [type]){@([KakaoUia]::FindByClassPrefix($w,'TextObjectTextArea'))}else{@(Children $w | Where-Object {$_.Current.ClassName -like 'TextObjectTextArea*'})}
 if($boxes.Count -eq 1){$boxes[0]}
}
function Drafts {
 # Which open rooms hold text typed and not sent. Nothing is pressed or typed. A room that does not show
 # its box (it shows nothing for a moment after it opens) is unknown, not empty.
 $held=@(); $unknown=@(); $chats=@(OpenChats)
 foreach($w in $chats){
  $box=@(WaitFor {DraftBox $w} 1500)
  if(-not $box.Count){$unknown+=[string]$w.Current.Name; continue}
  if([string](Value $box[0]).Current.Value -ne ''){$held+=[string]$w.Current.Name}
 }
 @{open=$chats.Count;rooms=@($held);unknown=@($unknown)}
}
function UnreadRows($list){
 # Each chat row in view with the text of the count KakaoTalk draws on it ($null: no unread messages).
 $AE=[System.Windows.Automation.AutomationElement];$CT=[System.Windows.Automation.ControlType]
 $cache=[System.Windows.Automation.CacheRequest]::new()
 foreach($p in $AE::NameProperty,$AE::IsOffscreenProperty,$AE::ControlTypeProperty){$cache.Add($p)}
 $cache.TreeScope=[System.Windows.Automation.TreeScope]::Element -bor [System.Windows.Automation.TreeScope]::Children
 $scope=$cache.Activate()
 try {
  # The provider throws while rows are being created or destroyed; a short retry rides that out.
  for($attempt=0;;$attempt++){
   try {$all=@($list.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,$CT::ListItem)));break}
   catch {if($attempt -ge 5){throw};Start-Sleep -Milliseconds 90}
  }
 } finally {$scope.Dispose()}
 foreach($e in $all){
  if($e.Cached.IsOffscreen){continue}
  $count=$null
  foreach($part in $e.CachedChildren){if($part.Cached.ControlType -eq $CT::Text -and [string]$part.Cached.Name -match '^\d'){$count=[string]$part.Cached.Name;break}}
  @{name=[string]$e.Cached.Name;count=$count}
 }
}
function Unread([bool]$select){
 # The chat rows in view and the unread count on each. Nothing is typed or scrolled, and the chat list
 # is brought up only when $select is set. shown=$false: the chat list is not on screen (not "no unread").
 $w=Main
 $list=MainList $w 'ChatRoomList'
 if(-not $list -and $select){ChatTab $w;$list=MainList $w 'ChatRoomList'}
 if(-not $list){return @{shown=$false;rows=@()}}
 $rows=@(foreach($row in @(UnreadRows $list)){
  $count=0
  if([string]$row.count -match '^(\d+)'){$count=[int]$Matches[1]}
  @{title=[string](ChatRowParts $row.name).title;unread=$count}
 })
 @{shown=$true;rows=$rows}
}
function Room($name) {
 $w = if('KakaoUia' -as [type]){@([KakaoUia]::FindChatWindows([int]$request.process_id,$name))}else{@(Windows | Where-Object {$_.Current.ClassName -match 'ChatWindow' -and $_.Current.Name -ceq $name})}
 if($w.Count -ne 1){throw "Expected one open chat named '$name'; found $($w.Count)"}
 $handle=$w[0].Current.NativeWindowHandle
 if(($request.hwnd -and $handle -ne $request.hwnd) -or ($script:roomHwnd -and $handle -ne $script:roomHwnd)){throw 'Target room window changed'}
 $script:roomHwnd=$handle
 $w[0]
}
function Front($w) {
 if('KakaoMsg' -as [type]){[void][KakaoMsg]::Unguard()}   # the real keyboard or mouse comes next: stop handing the front back
 $script:targetHwnd=[IntPtr]$w.Current.NativeWindowHandle
 if([KakaoInput]::GetForegroundWindow() -eq $script:targetHwnd){return}
 if([KakaoInput]::IsIconic($script:targetHwnd)){[void][KakaoInput]::ShowWindow($script:targetHwnd,9)}
 [void][KakaoInput]::SetForegroundWindow([IntPtr]$w.Current.NativeWindowHandle)
 if([KakaoInput]::GetForegroundWindow() -ne $script:targetHwnd -and ('KakaoMsg' -as [type])){[void][KakaoMsg]::ToFront($script:targetHwnd)}
 if([KakaoInput]::GetForegroundWindow() -ne $script:targetHwnd){
  [KakaoInput]::keybd_event(18,0,0,[UIntPtr]::Zero);[KakaoInput]::keybd_event(18,0,2,[UIntPtr]::Zero)
  $script:lastInput=[KakaoInput]::InputTick()
  [void][KakaoInput]::SetForegroundWindow([IntPtr]$w.Current.NativeWindowHandle)
 }
 Start-Sleep -Milliseconds 200
 if([KakaoInput]::GetForegroundWindow() -ne $script:targetHwnd){throw 'Could not activate KakaoTalk'}
}
function AssertHit($element,$x,$y) {
 if([KakaoInput]::GetForegroundWindow() -ne $script:targetHwnd){throw 'Target window lost focus'}
 $point=[Windows.Point]::new($x,$y)
 $hit=[System.Windows.Automation.AutomationElement]::FromPoint($point)
 $walker=[System.Windows.Automation.TreeWalker]::RawViewWalker
 while($hit){
  if([System.Windows.Automation.Automation]::Compare($element,$hit)){return}
  $hit=$walker.GetParent($hit)
 }
 throw 'Target element is covered or has moved'
}
function Click($element, [bool]$double=$false) {
 $r=$element.Current.BoundingRectangle
 if($r.IsEmpty -or $element.Current.IsOffscreen){throw 'Target is offscreen'}
 $x=[int]($r.Left+$r.Width/2);$y=[int]($r.Top+$r.Height/2)
 AssertHit $element $x $y
 $previous=[KakaoInput]::Cursor()
 try {
  if(-not [KakaoInput]::SetCursorPos($x,$y)){throw 'Could not position cursor'}
  Start-Sleep -Milliseconds 50
  $count=if($double){2}else{1}
  for($n=0;$n -lt $count;$n++){
   if(-not [KakaoInput]::CursorAt($x,$y)){throw 'Pointer moved before click'}
   AssertHit $element $x $y
   [KakaoInput]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
   [KakaoInput]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
   $script:lastInput=[KakaoInput]::InputTick()
   if($n+1 -lt $count){Start-Sleep -Milliseconds 50}
  }
 } finally {
  if([KakaoInput]::CursorAt($x,$y)){[void][KakaoInput]::SetCursorPos($previous.X,$previous.Y)}
 }
 Start-Sleep -Milliseconds 250
}
function Value($e){$e.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)}
function Invoke($e){$e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()}
function TryInvoke($element) {
 $pattern=$null
 if($null -eq $element -or -not $element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$pattern)){return $false}
 try {$pattern.Invoke()}
 catch [System.InvalidOperationException] {return $false}
 catch [System.Runtime.InteropServices.COMException] {return $false}
 return $true
}
function WaitFor($lookup, [int]$milliseconds) {
 $deadline=[DateTime]::UtcNow.AddMilliseconds($milliseconds)
 do {
  $found=@(& $lookup)
  if($found.Count){return $found}
  Start-Sleep -Milliseconds 80
 } while([DateTime]::UtcNow -lt $deadline)
}
function Key([byte]$key){
 if([KakaoInput]::GetForegroundWindow() -ne $script:targetHwnd){throw 'KakaoTalk lost keyboard focus'}
 [KakaoInput]::keybd_event($key,0,0,[UIntPtr]::Zero); Start-Sleep -Milliseconds 20; [KakaoInput]::keybd_event($key,0,2,[UIntPtr]::Zero)
 $script:lastInput=[KakaoInput]::InputTick()
}
function Ctrl([byte]$key){
 if([KakaoInput]::GetForegroundWindow() -ne $script:targetHwnd){throw 'KakaoTalk lost keyboard focus'}
 [KakaoInput]::keybd_event(17,0,0,[UIntPtr]::Zero)
 try {Key $key} finally {[KakaoInput]::keybd_event(17,0,2,[UIntPtr]::Zero); $script:lastInput=[KakaoInput]::InputTick()}
}
function PasteText($element, [string]$text) {
 InitializeForms
 $element.SetFocus()
 if(-not [System.Windows.Automation.Automation]::Compare($element,[System.Windows.Automation.AutomationElement]::FocusedElement)){throw 'Input focus verification failed'}
 [System.Windows.Forms.Clipboard]::SetText($text)
 Ctrl 86
 Start-Sleep -Milliseconds 200
}
function ActivateMention($i) {
   $i.SetFocus()
   if(-not [System.Windows.Automation.Automation]::Compare($i,[System.Windows.Automation.AutomationElement]::FocusedElement)){throw 'Chat input lost focus'}
   [KakaoInput]::keybd_event(16,0,0,[UIntPtr]::Zero)
   try {Key 50} finally {[KakaoInput]::keybd_event(16,0,2,[UIntPtr]::Zero)}
   Start-Sleep -Milliseconds 400
}
function SavePhoto($viewer, [string]$path) {
 # The save button opens a modal Windows dialog, so press it with a posted click and drive the
 # dialog with plain window calls.
 $processId=[int]$viewer.Current.ProcessId
 if(@([KakaoMsg]::ProcessWindows($processId,'#32770')).Count){throw 'Close the open file dialog first'}
 $cond=[System.Windows.Automation.OrCondition]::new(
  [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'저장 Ctrl+S'),
  [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'Save Ctrl+S'))
 $saveBtn=$viewer.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$cond)
 if(-not $saveBtn){throw 'Photo save button not found'}
 $box=$saveBtn.Current.BoundingRectangle
 if(-not [KakaoMsg]::PostClick([IntPtr]$viewer.Current.NativeWindowHandle,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))){throw 'Could not press the photo save button'}
 $found=WaitFor {[KakaoMsg]::ProcessWindows($processId,'#32770')} 5000
 if(-not $found){throw 'Photo save dialog not found'}
 $dialog=[IntPtr]@($found)[0]
 Start-Sleep -Milliseconds 200
 $suggested=[IO.Path]::GetExtension([KakaoMsg]::FileNameText($dialog))
 if($suggested -match '^\.(jpg|jpeg|png|gif|bmp|webp|heic|heif)$'){$path=[IO.Path]::ChangeExtension($path,$suggested)}
 if(-not [KakaoMsg]::PickFile($dialog,$path)){[void][KakaoMsg]::Close($dialog);throw 'Could not enter the save path'}
 $deadline=[DateTime]::UtcNow.AddSeconds(8)
 while(-not (Test-Path -LiteralPath $path) -and [DateTime]::UtcNow -lt $deadline){Start-Sleep -Milliseconds 100}
 if(-not (Test-Path -LiteralPath $path)){
  foreach($h in @([KakaoMsg]::ProcessWindows($processId,'#32770'))){[void][KakaoMsg]::Close([IntPtr]$h)}
  throw 'Photo save did not create the requested file'
 }
 $null=WaitFor {if(-not @([KakaoMsg]::ProcessWindows($processId,'#32770')).Count){$true}} 3000
 return $path
}
function ReadyRoom($name){
 # Right after a room opens, and for a moment after KakaoTalk loses the front, the room window
 # shows none of its content. The input box coming back means the room can be used again.
 $w=Room $name
 $null=WaitFor {if(@([KakaoUia]::FindByClassPrefix($w,'TextObjectTextArea')).Count){$true}} 2500
 $w
}
function InputBox($w){
 $v=if('KakaoUia' -as [type]){@([KakaoUia]::FindByClassPrefix($w,'TextObjectTextArea'))}else{@(Children $w | Where-Object {$_.Current.ClassName -like 'TextObjectTextArea*'})}
 if($v.Count -ne 1){throw 'Unique chat input not found'}
 $v[0]
}
function SendButton($container) {
 $buttons=if('KakaoUia' -as [type]){@([KakaoUia]::FindSendButtons($container))}else{@(Children $container | Where-Object {
  $_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button -and
  $_.Current.Name.Replace('&','') -match '^(전송|보내기|Send)(\([A-Za-z]\))?$' -and $_.Current.IsEnabled -and -not $_.Current.IsOffscreen
 })}
 if($buttons.Count -ne 1){throw 'Unique enabled send button not found'}
 $buttons[0]
}
function AssertDraft($inputElement, [string]$expected) {
 if((Value $inputElement).Current.Value -cne $expected){throw 'Chat draft changed'}
}
function FileRoom {
 $w=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$request.hwnd)
 if($w.Current.ProcessId -ne $request.process_id -or $w.Current.Name -cne $request.room){throw 'File target room changed'}
 if($request.qt){return (Room $request.room)}
 if($w.Current.ClassName -ne 'EVA_Window_Dblclk'){throw 'Unexpected legacy chat window'}
 $script:roomHwnd=$request.hwnd
 return $w
}
function OwnedPopup {
 # The room is the one named in the request, or the one this request already looked up by name.
 $room=if($request.hwnd){[IntPtr]$request.hwnd}elseif($script:roomHwnd){[IntPtr]$script:roomHwnd}else{return}
 foreach($h in @([KakaoInput]::GetLastActivePopup($room),[KakaoInput]::GetForegroundWindow())){
  if($h -eq [IntPtr]::Zero -or $h -eq $room -or -not [KakaoInput]::IsWindowVisible($h)){continue}
  $owner=$h
  for($level=0;$level -lt 5;$level++){
   $owner=[KakaoInput]::GetWindow($owner,4)
   if($owner -eq [IntPtr]::Zero){break}
   if($owner -eq $room){
    $el=[System.Windows.Automation.AutomationElement]::FromHandle($h)
    if($el.Current.ProcessId -eq $request.process_id){return $el}
    break
   }
  }
 }
}

function FilePick($w) {
 if((OwnedPopup) -or -not $w.Current.IsEnabled){throw 'Close the existing room dialog before attaching'}
 if($request.qt){
  AssertDraft (InputBox $w) ''
  if(-not $request.sequence){throw 'File clipboard sequence required'}
  Front $w
  $inputElement=InputBox (FileRoom)
  $inputElement.SetFocus()
  InitializeForms
  $paths=[System.Windows.Forms.Clipboard]::GetFileDropList()
  if($paths.Count -ne 1 -or $paths[0] -cne $request.path){throw 'File clipboard changed'}
  AssertDraft $inputElement ''
  if(-not [System.Windows.Automation.Automation]::Compare($inputElement,[System.Windows.Automation.AutomationElement]::FocusedElement) -or
     [KakaoInput]::GetClipboardSequenceNumber() -ne $request.sequence){throw 'File input or clipboard changed'}
  $script:dispatched=$true
  Ctrl 86
  return
 }else{
  Front $w
  if((OwnedPopup) -or -not (FileRoom).Current.IsEnabled){throw 'Legacy room has an open dialog'}
  if($request.edit_hwnd){
   $edit=[IntPtr]$request.edit_hwnd
   if(-not [KakaoInput]::IsChild([IntPtr]$request.hwnd,$edit)){throw 'Legacy input changed'}
   $field=[System.Windows.Automation.AutomationElement]::FromHandle($edit)
   if($field.Current.ClassName -ine 'RICHEDIT50W' -or $field.Current.ProcessId -ne $request.process_id){throw 'Legacy input changed'}
   $field.SetFocus()
   InitializeForms
   $paths=[System.Windows.Forms.Clipboard]::GetFileDropList()
   $hint=if($request.literal_hint){[string]$request.literal_hint}else{''}
   $emptyOrHint=[KakaoInput]::FilenameEquals($edit,'') -or ($hint -and [KakaoInput]::FilenameEquals($edit,$hint))
   if($paths.Count -ne 1 -or $paths[0] -cne $request.path -or
      -not $emptyOrHint -or
      [KakaoInput]::GetClipboardSequenceNumber() -ne $request.sequence){throw 'Legacy draft or file clipboard changed'}
   $null=FileRoom
   if(-not [KakaoInput]::IsChild([IntPtr]$request.hwnd,$edit)){throw 'Legacy input changed'}
   $script:dispatched=$true
   if(-not [KakaoInput]::PasteFile([IntPtr]$request.hwnd,$edit,$request.sequence,$hint)){throw 'Could not submit file paste'}
   return
  }
  Ctrl 84
 }
 SelectFilePath
}
function SelectFilePath {
 $picker=WaitFor {OwnedPopup | Where-Object {$_.Current.ClassName -eq '#32770'}} 3500
 if(-not $picker){throw 'Room-owned Windows file picker did not open; no file selected'}
 $controls=@(Children $picker)
 $combos=@($controls | Where-Object {$_.Current.AutomationId -in '1148','FileNameControlHost'})
 $edits=@(if($combos.Count -eq 1){if($combos[0].Current.ControlType -eq [System.Windows.Automation.ControlType]::Edit){$combos[0]}else{Children $combos[0] | Where-Object {$_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Edit}}})
 if($edits.Count -eq 0){$edits=@($controls | Where-Object {$_.Current.AutomationId -in '1001','1148' -and $_.Current.ClassName -eq 'Edit'})}
 $ok=@($controls | Where-Object {$_.Current.AutomationId -eq '1' -and ($_.Current.ClassName -eq 'Button' -or $_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button) -and $_.Current.Name.Replace('&','') -match '^(열기|Open)(\([A-Za-z]\))?$'})
 if($ok.Count -ne 1 -or $edits.Count -ne 1){throw 'Cannot verify the file name field and Open button'}
 $editHwnd=[IntPtr]$edits[0].Current.NativeWindowHandle
 if($edits[0].Current.ClassName -eq 'Edit' -and [KakaoInput]::ReplaceFilename($editHwnd,$request.path)){
  $matchesPath=[KakaoInput]::FilenameEquals($editHwnd,$request.path)
 }else{
  $val=Value $edits[0]
  $val.SetValue($request.path)
  $matchesPath=$val.Current.Value -ceq $request.path
 }
 if(-not $matchesPath -or (OwnedPopup).Current.NativeWindowHandle -ne $picker.Current.NativeWindowHandle){throw 'File picker or selected path changed'}
 $null=FileRoom
 $script:dispatched=$true
 if(-not (TryInvoke $ok[0])){
  if($ok[0].Current.ClassName -eq 'Button' -and $ok[0].Current.NativeWindowHandle){
   Front $picker
   if(-not [KakaoInput]::PostMessageW([IntPtr]$ok[0].Current.NativeWindowHandle,0xF5,[IntPtr]::Zero,[IntPtr]::Zero)){throw 'Could not submit selected file'}
  }else{Invoke $ok[0]}
 }
}
function FileEvidence($container, $name) {
 $els=@(Children $container)
 $exact=@($els | Where-Object {$_.Current.Name -ceq $name})
 if(-not $exact.Count){return}
 $send=@($els | Where-Object {$_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button -and $_.Current.IsEnabled -and $_.Current.Name.Replace('&','') -match '^(전송|보내기|Send)(\([A-Za-z]\))?$'})
 if($send.Count -eq 1){return $send[0]}
}
function FilePreview {
 $popup=OwnedPopup
 if($popup){return $popup}
 $w=FileRoom
 if($request.qt){
  $panels=@(Children $w | Where-Object {$_.Current.ClassName -match '(File.*(Window|Dialog)|(Window|Dialog).*File)' -and -not $_.Current.IsOffscreen})
  if($panels.Count -eq 1){return $panels[0]}
 }
}
function FindLegacyPopupSendCenter($lines, [int]$clientHeight) {
 $sendBtnRx='^(?:\d+\s*(?:개|장|건)?\s*)?(?:전송|보내기|Send)(?:\s*\(\d+\))?$'
 $hits=@()
 foreach($ln in $lines){
  if($ln.cy -lt ($clientHeight * 0.48)){continue}
  $lt=([string]$ln.text).Trim()
  if($lt -match $sendBtnRx){
   $hits+=@{cx=[int]$ln.cx;cy=[int]$ln.cy}
   continue
  }
  foreach($wd in @($ln.words)){
   $wt=([string]$wd.text).Trim()
   if($wt -match '^(?:전송|보내기|Send)$'){
    $hits+=@{cx=[int][Math]::Round($wd.x+$wd.w/2.0);cy=[int][Math]::Round($wd.y+$wd.h/2.0)}
   }
  }
 }
 if($hits.Count -eq 1){return $hits[0]}
 return $null
}
function ClickLegacyPopupPoint([IntPtr]$phwnd, $preview, [int]$cx, [int]$cy) {
 $pt=[KakaoInput+Point]::new()
 $pt.X=$cx; $pt.Y=$cy
 if(-not [KakaoInput]::ClientToScreen($phwnd,[ref]$pt)){return $false}
 Front $preview
 $hitHwnd=[KakaoInput]::WindowFromPoint($pt)
 if([KakaoInput]::GetForegroundWindow() -ne $phwnd -or ($hitHwnd -ne $phwnd -and -not [KakaoInput]::IsChild($phwnd,$hitHwnd))){return $false}
 $prev=[KakaoInput]::Cursor()
 try {
  if(-not [KakaoInput]::SetCursorPos($pt.X,$pt.Y)){return $false}
  Start-Sleep -Milliseconds 25
  if(-not [KakaoInput]::CursorAt($pt.X,$pt.Y)){return $false}
  $script:dispatched=$true
  [KakaoInput]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
  [KakaoInput]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
  $script:lastInput=[KakaoInput]::InputTick()
  return $true
 } finally {
  if([KakaoInput]::CursorAt($pt.X,$pt.Y)){[void][KakaoInput]::SetCursorPos($prev.X,$prev.Y)}
 }
}
function ConfirmLegacyAttachmentPopup($preview, [string]$kind, [string]$expectedFileName='') {
 $null=FileRoom
 $phwnd=[IntPtr]$preview.Current.NativeWindowHandle
 if($phwnd -eq [IntPtr]::Zero -or $preview.Current.ClassName -ne 'EVA_Window_Dblclk'){return $false}
 $cr=[KakaoInput+Rect]::new()
 if(-not [KakaoInput]::GetClientRect($phwnd,[ref]$cr) -or $cr.Bottom -lt 40){return $false}
 $lines=@(CaptureControlLines $phwnd $phwnd $request.process_id 1)
 $joined=($lines | ForEach-Object {[string]$_.text}) -join "`n"
 $compact=($joined -replace '[\s_\-]+','').ToLowerInvariant()
 if($kind -eq 'file'){
  $normName=($expectedFileName -replace '[\s_\-]+','').ToLowerInvariant()
  if($joined -notmatch '(파일\s*전송|파일\s*보내기|Send\s*file|File\s*transfer)' -or $joined -match '(?:외\s*\d+\s*개|\b[2-9]\s*개\s*전송|\b\d{2,}\s*개\s*전송)' -or -not $normName -or -not $compact.Contains($normName)){
   return $false
  }
 } else {
  if($joined -match '(나가|삭제|차단|신고|Leave|Delete|Block|Report)'){return $false}
  if($joined -notmatch '(사진|이미지|클립보드|전송|보내기|Photo|Image|Clipboard|Send)'){
   return $false
  }
 }
 $null=FileRoom
 $cur=OwnedPopup
 if(-not $cur -or [IntPtr]$cur.Current.NativeWindowHandle -ne $phwnd){throw 'Attachment preview changed'}
 $targetHit=FindLegacyPopupSendCenter $lines $cr.Bottom
 if(-not $targetHit){
  $hcLines=@(CaptureControlLines $phwnd $phwnd $request.process_id 2 $true)
  $targetHit=FindLegacyPopupSendCenter $hcLines $cr.Bottom
 }
 if($targetHit){
  if(ClickLegacyPopupPoint $phwnd $preview $targetHit.cx $targetHit.cy){
   if(WaitFor {if(-not (OwnedPopup) -and (FileRoom).Current.IsEnabled){$true}} 2200){return $true}
  }
 }
 $cur=OwnedPopup
 if($cur -and [IntPtr]$cur.Current.NativeWindowHandle -eq $phwnd){
  Front $preview
  $script:dispatched=$true
  Key 13
  if(WaitFor {if(-not (OwnedPopup) -and (FileRoom).Current.IsEnabled){$true}} 1200){return $true}
 }
 return (-not (OwnedPopup) -and (FileRoom).Current.IsEnabled)
}
function SendFile {
 if($request.qt){return (SendFileQt)}
 $w=FileRoom
 $name=[IO.Path]::GetFileName($request.path)
 $existingPreview=FilePreview
 if($existingPreview){
  if(-not $request.qt -and $existingPreview.Current.ClassName -eq 'EVA_Window_Dblclk' -and (ConfirmLegacyAttachmentPopup $existingPreview 'file' $name)){
   return @{sent=$true;confirmation='verified_file_preview_closed'}
  }
  throw 'Close the existing file preview before attaching'
 }
 $before=0
 $bubbles={
  $w=FileRoom
  if('KakaoUia' -as [type]){
   $nameCond=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$name)
   @([KakaoUia]::FindByClassPrefix($w,'ChatLogContentFile') | Where-Object {$null -ne $_.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$nameCond)}).Count
  } else {
   @(Children $w | Where-Object {$_.Current.ClassName -like 'ChatLogContentFile*'} | Where-Object {
     @(Children $_ | Where-Object {$_.Current.Name -ceq $name}).Count -gt 0
   }).Count
  }
 }
 if($request.qt){$before=& $bubbles}
 FilePick $w
 $clicked=$false
 $deadline=[DateTime]::UtcNow.AddSeconds(6)
 do {
  if($request.qt -and (& $bubbles) -gt $before){return @{sent=$true;confirmation='room_bubble'}}
  $preview=FilePreview
  if($preview -and -not $clicked){
   $button=FileEvidence $preview $name
   if($button){
    $null=FileRoom
    Invoke $button
    $clicked=$true
   }elseif(-not $request.qt -and $preview.Current.ClassName -eq 'EVA_Window_Dblclk'){
    if(ConfirmLegacyAttachmentPopup $preview 'file' $name){
     return @{sent=$true;confirmation='verified_file_preview_closed'}
    }
   }
  }elseif(-not $request.qt -and $clicked -and -not $preview -and (FileRoom).Current.IsEnabled){
   return @{sent=$true;confirmation='verified_file_preview_closed'}
  }
  Start-Sleep -Milliseconds 120
 }while([DateTime]::UtcNow -lt $deadline)
 throw 'File attachment started, but sending could not be confirmed. Inspect the room; do not retry automatically.'
}
function AssertRoomReady($w) {
 if(-not $w.Current.IsEnabled -or (OwnedPopup)){throw 'Room has an open dialog'}
 $hasModal=if('KakaoUia' -as [type]){[KakaoUia]::HasRoomModal($w)}else{[bool](Children $w | Where-Object {-not $_.Current.IsOffscreen -and $_.Current.ClassName -match '(ClipboardImageWindow|File.*(Window|Dialog)|Confirm.*(Window|Dialog))'} | Select-Object -First 1)}
 if($hasModal){throw 'Room has an open preview or confirmation dialog'}
}
function ExactItem($list, $name) {
 $items=@(Children $list | Where-Object {
  $_.Current.Name -ceq $name -and -not $_.Current.IsOffscreen -and $_.Current.IsEnabled -and
  $_.Current.ControlType -in [System.Windows.Automation.ControlType]::ListItem,[System.Windows.Automation.ControlType]::DataItem
 })
 if($items.Count -gt 1){throw 'Ambiguous exact list items'}
 if($items.Count -eq 1){return $items[0]}
}
function LegacyOpenResult {
 $mainHwnd=[IntPtr]$request.hwnd
 $listHwnd=[IntPtr]$request.list_hwnd
 $editHwnd=[IntPtr]$request.edit_hwnd
 $main=[System.Windows.Automation.AutomationElement]::FromHandle($mainHwnd)
 $list=[System.Windows.Automation.AutomationElement]::FromHandle($listHwnd)
 if($main.Current.ProcessId -ne $request.process_id -or $list.Current.ProcessId -ne $request.process_id -or
    -not [KakaoInput]::IsChild($mainHwnd,$listHwnd)){throw 'Search list owner changed'}
 $anyCond=[System.Windows.Automation.OrCondition]::new(
  [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::ListItem),
  [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::DataItem)
 )
 $item=$null
 if($null -ne $list.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$anyCond)){
  $item=WaitFor {ExactItem $list $request.room} 1500
  if(-not $item){throw 'Cannot verify exact room in legacy search results; open the room manually'}
  if(-not [KakaoInput]::FilenameEquals($editHwnd,$request.room)){throw 'Search text changed'}
  $current=ExactItem $list $request.room
  if(-not $current -or -not [System.Windows.Automation.Automation]::Compare($item,$current)){throw 'Room search results changed'}
  $pattern=$null
  if($current.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$pattern)){$pattern.Invoke()}
  else{Front $main; Click $current $true}
  return @{opened=$true;method='uia'}
 }
 $match=$null
 $deadline=[DateTime]::UtcNow.AddMilliseconds(1600)
 $nonEmptyPolls=0
 while($true){
  if(-not [KakaoInput]::FilenameEquals($editHwnd,$request.room)){throw 'Search text changed'}
  $lines=@(CaptureControlLines $mainHwnd $listHwnd $request.process_id)
  $res=FindOcrRoomMatch $lines $request.room
  if($res.ambiguous){throw 'Ambiguous exact room in legacy search results; open the room manually'}
  if($res.match){$match=$res.match;break}
  if($lines.Count -gt 0){$nonEmptyPolls++}
  if([DateTime]::UtcNow -ge $deadline -or $nonEmptyPolls -ge 3){break}
  Start-Sleep -Milliseconds 120
 }
 if(-not $match){
  $preview=(@($lines | Select-Object -First 6 | ForEach-Object { "$($_.x):$($_.text)" }) -join ' | ')
  throw "Cannot verify exact room in legacy search results (ocr=$($lines.Count): $preview); open the room manually"
 }
 if(-not [KakaoInput]::FilenameEquals($editHwnd,$request.room)){throw 'Search text changed'}
 Front $main
 $pt=[KakaoInput+Point]::new()
 $pt.X=[int]$match.cx; $pt.Y=[int]$match.cy
 if(-not [KakaoInput]::ClientToScreen($listHwnd,[ref]$pt)){throw 'Cannot map search item coordinates'}
 $hit=[KakaoInput]::WindowFromPoint($pt)
 if($hit -ne $listHwnd -and $hit -ne $mainHwnd -and -not [KakaoInput]::IsChild($mainHwnd,$hit)){throw 'Search result is covered'}
 $previous=[KakaoInput]::Cursor()
 try {
  if(-not [KakaoInput]::SetCursorPos($pt.X,$pt.Y)){throw 'Could not position cursor'}
  Start-Sleep -Milliseconds 30
  for($n=0;$n -lt 2;$n++){
   if(-not [KakaoInput]::CursorAt($pt.X,$pt.Y)){throw 'Pointer moved before click'}
   [KakaoInput]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
   [KakaoInput]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
   $script:lastInput=[KakaoInput]::InputTick()
   if($n -eq 0){Start-Sleep -Milliseconds 40}
  }
 } finally {
  if([KakaoInput]::CursorAt($pt.X,$pt.Y)){[void][KakaoInput]::SetCursorPos($previous.X,$previous.Y)}
 }
 Start-Sleep -Milliseconds 150
 @{opened=$true;method='win32_ocr'}
}
function LegacyMention {
 $w=FileRoom
 $lists=@(Children $w | Where-Object {$_.Current.ClassName -match 'mention' -and
           $_.Current.ControlType -in [System.Windows.Automation.ControlType]::List,[System.Windows.Automation.ControlType]::Pane})
 $popup=OwnedPopup
 if($popup -and ($popup.Current.ClassName -match 'mention' -or $popup.Current.Name -in '멘션','Mention')){$lists=@($popup)}
 if($lists.Count -ne 1){throw 'Cannot verify legacy mention popup; draft preserved'}
 $candidate=ExactItem $lists[0] $request.mention
 if(-not $candidate){throw 'Cannot verify unique exact legacy mention candidate; draft preserved'}
 $null=FileRoom
 Invoke $candidate
 @{selected=$true}
}
function LegacyImageConfirm {
 $w=FileRoom
 $preview=WaitFor {OwnedPopup} 2500
 if(-not $preview -or ($preview.Current.ClassName -notmatch '(ClipboardImage|ImageSend|PhotoSend)' -and
    $preview.Current.Name -notin '사진 전송','이미지 전송','사진 보내기','Send photo','Send image')){throw 'Cannot verify photo preview in the exact room'}
 $button=SendButton $preview
 $null=FileRoom
 if(-not [System.Windows.Automation.Automation]::Compare($preview,(OwnedPopup))){throw 'Photo preview changed'}
 Invoke $button
 if(-not (WaitFor {if(-not (OwnedPopup) -and (FileRoom).Current.IsEnabled){$true}} 2200)){throw 'Photo send unconfirmed'}
 @{sent=$true;confirmation='verified_photo_preview_closed'}
}
function ChatTab($w){
 if(MainList $w 'ChatRoomList'){return}
 $tab=if('KakaoUia' -as [type]){[KakaoUia]::FindChatTab($w)}else{Children $w | Where-Object {$_.Current.Name -in '채팅','Chats' -and $_.Current.ClassName -like 'TabMenuButton*'} | Select-Object -First 1}
 if(-not $tab){return}
 $sel=$null
 if($tab.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern,[ref]$sel)){
  if($sel.Current.IsSelected){return}
 }
 $tog=$null
 if($tab.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern,[ref]$tog)){
  if($tog.Current.ToggleState -eq [System.Windows.Automation.ToggleState]::On){return}
 }
 if((Press $tab) -and (WaitFor {if(MainList $w 'ChatRoomList'){$true}} 1000)){return}
 Invoke $tab
 Start-Sleep -Milliseconds 200
}
function VisibleCenter($window, $element) {
 $bounds=$window.Current.BoundingRectangle
 $item=$element.Current.BoundingRectangle
 if($element.Current.IsOffscreen -or $item.IsEmpty){return $false}
 $y=$item.Top+$item.Height/2
 return $y -gt $bounds.Top+70 -and $y -lt $bounds.Bottom-100
}
function ChatItems($w) {
 if('KakaoUia' -as [type]){return [KakaoUia]::FindChatItems($w)}
 $condition=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ClassNameProperty,'CommonChatItemDelegate')
 $w.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condition)
}
function RoomItems($w){
 # The room's rows that can be read as one sequence: the ones in view and those joined to them.
 $items=@(ChatItems $w)
 if($items.Count -lt 2 -or -not ('KakaoUia' -as [type])){return $items}
 $box=$w.Current.BoundingRectangle
 $spans=@([KakaoUia]::SortChatItems($items) | ForEach-Object {
  $bounds=try {$_.Element.Cached.BoundingRectangle} catch {$_.Element.Current.BoundingRectangle}
  @{element=$_.Element;top=[double]$bounds.Top;bottom=[double]$bounds.Bottom}
 })
 $run=@(JoinedRun $spans ($box.Top+130) ($box.Bottom-210) $true)
 if($run.Count){@($run | ForEach-Object {$_.element})}else{$items}
}
function BubbleParts($element) {
 $aeType='System.Windows.Automation.AutomationElement' -as [type]
 if(('KakaoUia' -as [type]) -and $null -ne $aeType -and ($element -is $aeType)){
  return [KakaoUia]::GetBubbleParts($element)
 }
 $parts=@(Children $element)
 $bodyEls=@($parts | Where-Object {$_.Current.ClassName -like 'TalkObjectText*'})
 $bodies=@(if($bodyEls.Count){$bodyEls | ForEach-Object {$_.GetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern).DocumentRange.GetText(-1)}})
 $photo=[bool]($parts | Where-Object {$_.Current.ClassName -like 'ChatLogContentPhoto*' -or $_.Current.ClassName -like 'ChatLogContentImages*'})
 $file=[bool]($parts | Where-Object {$_.Current.ClassName -like 'ChatLogContentFile*'})
 $video=[bool]($parts | Where-Object {$_.Current.ClassName -match 'ChatLogContentVideo'})
 $filename=$parts | Where-Object {$_.Current.ClassName -like 'EmojiText*'} | Select-Object -First 1
 $fileNameText=if($filename){$filename.Current.Name}else{$null}
 @{Bodies=$bodies;Photo=$photo;File=$file;Video=$video;FileName=$fileNameText}
}
function LabelParts([string]$label){
 # A message row reads "[sender, ]content, [읽지 않음 N, ]time". $null for any other row.
 if($label -notmatch ', ((?:오전|오후) \d{1,2}:\d{2}|\d{1,2}:\d{2}\s*[AaPp][Mm]|\d{1,2}:\d{2})$'){return $null}
 $time=$Matches[1];$full=$label.Substring(0,$label.Length-$time.Length-2);$core=$full;$unread=$null
 if($core -cmatch ', (?:읽지 않음|Unread) (\d+)$'){$unread=[int]$Matches[1];$core=$core.Substring(0,$core.Length-$Matches[0].Length)}
 @{time=$time;full=$full;core=$core;unread=$unread}
}
function DateIso([string]$text){
 # "2026년 12월 2일 수요일" or "Wednesday, December 2, 2026" as 2026-12-02.
 if($text -match '(\d{4})년 (\d{1,2})월 (\d{1,2})일'){return '{0:D4}-{1:D2}-{2:D2}' -f [int]$Matches[1],[int]$Matches[2],[int]$Matches[3]}
 $parsed=[DateTime]::MinValue
 if([DateTime]::TryParse(($text -replace '^[A-Za-z]+day,\s*',''),[Globalization.CultureInfo]::GetCultureInfo('en-US'),[Globalization.DateTimeStyles]::None,[ref]$parsed)){return $parsed.ToString('yyyy-MM-dd')}
 $null
}
function DateHeader([string]$label){
 if($label -match '^날짜 (.+)$' -or $label -match '^(?:Date |날짜 )?((?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,\s+[A-Za-z]+\s+\d{1,2},\s+\d{4})$'){return $Matches[1]}
 $null
}
function MediaLabel([string]$core,[bool]$photo,[bool]$video,[bool]$file,[string]$fileName){
 # What a picture, video or file row says besides its time: who sent it (none for my own) and how many photos.
 $found=@{sender=$null;known=$false;count=$null;size=$null;expires=$null}
 if($photo -and $core -cmatch '^(?:(.+), )?사진(?:, 묶어보내기 (\d+)장)?$'){
  $found.sender=$Matches[1];$found.known=$true;$found.count=if($Matches[2]){[int]$Matches[2]}else{1}
 }elseif($video -and $core -cmatch '^(?:(.+), )?동영상(?:, ([\d.]+ ?[KMGT]?B))?$'){
  $found.sender=$Matches[1];$found.known=$true;$found.size=$Matches[2]
 }elseif($file -and $fileName){
  $head=$core
  if($core -cmatch '^(.*), 유효기간: ([^,]+), 용량: ([^,]+)$'){$head=$Matches[1];$found.expires=$Matches[2];$found.size=$Matches[3]}
  if($head -ceq $fileName){$found.known=$true}
  elseif($head.EndsWith(', '+$fileName,[StringComparison]::Ordinal)){$found.sender=$head.Substring(0,$head.Length-$fileName.Length-2);$found.known=$true}
 }
 $found
}
function RowSender($row,[string]$text){
 # Who sent a message row, from its label ("[sender, ]content") and the text of its bubble: sender is
 # $null for my own message. known=$false when the label and the text do not fit.
 # The label's content is the bubble's text, with the words KakaoTalk adds for a screen reader:
 # "멘션 됨" after a mentioned name, and "이모티콘" before the text when an emoticon comes with it.
 $plain={param($s) ([string]$s).Replace(' 멘션 됨','')}
 # The unread count is tried both taken off and left on, in case the message itself ends like one.
 foreach($core in $row.core,$row.full){
  $pairs=@(@($core,$text),@($core,('이모티콘 '+$text)))
  if($text.Contains('@')){
   $pairs+=,@((& $plain $core),(& $plain $text))
   $pairs+=,@((& $plain $core),('이모티콘 '+(& $plain $text)))
  }
  foreach($pair in $pairs){
   $label=[string]$pair[0];$content=[string]$pair[1]
   if($label -ceq $content){return @{known=$true;sender=$null}}
   if($label.EndsWith(', '+$content,[StringComparison]::Ordinal)){return @{known=$true;sender=$label.Substring(0,$label.Length-$content.Length-2)}}
  }
 }
 @{known=$false;sender=$null}
}
function Messages($items) {
 $messages=@(); $date=$null
 $aeType='System.Windows.Automation.AutomationElement' -as [type]
 $sorted=if(('KakaoUia' -as [type]) -and $items.Count -and $null -ne $aeType -and ($items[0] -is $aeType)){
  [KakaoUia]::SortChatItems($items)
 } else {
  $items | Sort-Object {$_.Current.BoundingRectangle.Top} | ForEach-Object {@{Element=$_;Label=$_.Current.Name}}
 }
 foreach($entry in $sorted) {
  $sender=$null
  $label=$entry.Label
  $header=DateHeader $label
  if($header){$date=$header;continue}
  $row=LabelParts $label
  if(-not $row){continue}
  $time=$row.time; $text=$row.full
  $bp=BubbleParts $entry.Element
  $bodies=@($bp.Bodies)
  $outgoing=$null
  if($bodies.Count){
   # The bubble writes a line break as a paragraph or line separator; the row label, and everyone
   # who reads the text, as a line feed.
   $text=($bodies -join "`n").Replace([string][char]0x2029,"`n").Replace([string][char]0x2028,"`n")
   $side=RowSender $row $text
   if($side.known){$sender=$side.sender;$outgoing=($null -eq $side.sender)}
  }
  $photo=[bool]$bp.Photo
  $file=[bool]$bp.File
  $video=[bool]$bp.Video
  $message=@{time=$time;date=$date;is_photo=$photo;is_file=$file;is_video=$video}
  if($file){if($bp.FileName){$text='파일: '+$bp.FileName}else{$text='파일'}}
  if($photo){$text='사진'}
  if($video){$text='동영상'}
  if($photo -or $video -or $file){
   $media=MediaLabel $row.core $photo $video $file ([string]$bp.FileName)
   if($media.known){$sender=$media.sender;$outgoing=-not $media.sender}
   if($media.count -gt 1){$text="사진 $($media.count)장"}
   if($media.count){$message.photo_count=$media.count}
   if($media.size){$message.file_size=$media.size}
   if($media.expires){$message.expires=$media.expires}
   if($file -and $bp.FileName){$message.file_name=$bp.FileName}
  }
  if($null -ne $row.unread){$message.unread_count=$row.unread}
  $urls=@([regex]::Matches($text,'https?://[^\s<>"'')\]]+') | ForEach-Object {$_.Value})
  $message.outgoing=$outgoing;$message.sender=$sender;$message.text=$text;$message.urls=$urls
  $messages+=$message
 }
 $messages
}
function MessageListScroll($w, $items) {
 $item=$items | Select-Object -First 1
 if(-not $item){return $null}
 $walker=[System.Windows.Automation.TreeWalker]::RawViewWalker
 while($item -and -not [System.Windows.Automation.Automation]::Compare($item,$w)){
  $scroll=$null
  if($item.TryGetCurrentPattern([System.Windows.Automation.ScrollPattern]::Pattern,[ref]$scroll)){
   return $scroll
  }
  $item=$walker.GetParent($item)
 }
 return $null
}
function MessageListAtEnd($w, $items) {
 $scroll=MessageListScroll $w $items
 if(-not $scroll){return $null}
 return (-not $scroll.Current.VerticallyScrollable -or $scroll.Current.VerticalScrollPercent -ge 99.9)
}
function MessageKey($m) {
 "$($m.outgoing)|$($m.sender)|$($m.time)|$($m.text)|$([bool]$m.is_photo)|$([bool]$m.is_file)|$([bool]$m.is_video)"
}
function MergeScrollPages($pages) {
 $merged=@()
 foreach($page in $pages){
  $items=@($page)
  if(-not $items.Count){continue}
  if(-not $merged.Count){$merged=$items;continue}
  $maxOverlap=[Math]::Min($merged.Count,$items.Count)
  $overlap=0
  for($k=$maxOverlap;$k -ge 1;$k--){
   $allMatch=$true
   for($j=0;$j -lt $k;$j++){
    if((MessageKey $merged[$merged.Count-$k+$j]) -cne (MessageKey $items[$j])){
     $allMatch=$false;break
    }
   }
   if($allMatch){$overlap=$k;break}
  }
  for($j=0;$j -lt $overlap;$j++){
   if(-not $items[$j].date -and $merged[$merged.Count-$overlap+$j].date){
    $items[$j].date=$merged[$merged.Count-$overlap+$j].date
   }
  }
  if($overlap -lt $merged.Count){
   $merged=@($merged[0..($merged.Count-$overlap-1)]) + $items
  } else {
   $merged=$items
  }
 }
 $lastDate=$null
 foreach($m in $merged){
  if($m.date){$lastDate=$m.date}
  elseif($lastDate){$m.date=$lastDate}
 }
 $merged
}
function FindNewOutgoingBubble($before, $after, $expectedText) {
 $beforeArr=@($before)
 $afterArr=@($after)
 if(-not $afterArr.Count){return $null}
 $added=$null
 if($beforeArr.Count -eq 0){
  if($afterArr.Count -eq 1){$added=@($afterArr[0])}
 } else {
  $prefixMatches=($afterArr.Count -gt $beforeArr.Count)
  if($prefixMatches){
   for($k=0;$k -lt $beforeArr.Count;$k++){
    if((MessageKey $beforeArr[$k]) -cne (MessageKey $afterArr[$k])){$prefixMatches=$false;break}
   }
  }
  if($prefixMatches){
   $added=@($afterArr[$beforeArr.Count..($afterArr.Count-1)])
  } elseif($beforeArr.Count -ge 2) {
   $anchorKey=MessageKey $beforeArr[$beforeArr.Count-1]
   $anchorCount=0
   foreach($m in $beforeArr){if((MessageKey $m) -ceq $anchorKey){$anchorCount++}}
   if($anchorCount -eq 1){
    $idx=-1
    for($k=0;$k -lt $afterArr.Count;$k++){
     if((MessageKey $afterArr[$k]) -ceq $anchorKey){$idx=$k;break}
    }
    $overlap=$idx+1
    if($idx -ge 1 -and $overlap -le $beforeArr.Count -and $overlap -lt $afterArr.Count){
     $tailMatch=$true
     for($j=0;$j -lt $overlap;$j++){
      if((MessageKey $beforeArr[$beforeArr.Count-$overlap+$j]) -cne (MessageKey $afterArr[$j])){$tailMatch=$false;break}
     }
     if($tailMatch){$added=@($afterArr[$overlap..($afterArr.Count-1)])}
    }
   }
  }
 }
 if($added -and $added.Count -eq 1){
  $b=$added[0]
  if($b.outgoing -ne $false -and -not $b.is_photo -and -not $b.is_file -and $b.text -ceq $expectedText){
   return $b
  }
 }
 return $null
}
# Windows OCR pipeline adapted from Contentrium's Kakao-Bridge (MIT).
function RecognizeBitmapLines($bitmap) {
 InitializeOcr
 if(-not $script:ocrEngine){throw 'Windows Korean OCR is unavailable; use complete mode'}
 $stream=$null; $output=$null; $software=$null
 try {
  $stream=[Windows.Storage.Streams.InMemoryRandomAccessStream]::new()
  $output=[IO.WindowsRuntimeStreamExtensions]::AsStreamForWrite($stream)
  $bitmap.Save($output,[Drawing.Imaging.ImageFormat]::Png); $output.Flush(); $stream.Seek(0)
  $decoder=AwaitOcr ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $software=AwaitOcr ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $ocr=AwaitOcr ($script:ocrEngine.RecognizeAsync($software)) ([Windows.Media.Ocr.OcrResult])
  foreach($ln in $ocr.Lines){
   $words=@()
   $minX=[double]::MaxValue; $minY=[double]::MaxValue; $maxX=0.0; $maxY=0.0
   foreach($w in $ln.Words){
    $r=$w.BoundingRect
    $wx=[double]$r.X; $wy=[double]$r.Y; $ww=[double]$r.Width; $wh=[double]$r.Height
    if($wx -lt $minX){$minX=$wx}; if($wy -lt $minY){$minY=$wy}
    if(($wx+$ww) -gt $maxX){$maxX=$wx+$ww}; if(($wy+$wh) -gt $maxY){$maxY=$wy+$wh}
    $words+=@{text=$w.Text;x=$wx;y=$wy;w=$ww;h=$wh}
   }
   if($words.Count){
    @{
     text=$ln.Text
     x=[int][Math]::Round($minX); y=[int][Math]::Round($minY)
     w=[int][Math]::Round($maxX-$minX); h=[int][Math]::Round($maxY-$minY)
     cx=[int][Math]::Round(($minX+$maxX)/2.0); cy=[int][Math]::Round(($minY+$maxY)/2.0)
     words=$words
    }
   }
  }
 } finally {
  if($software){$software.Dispose()}
  if($output){$output.Dispose()}
  if($stream){$stream.Dispose()}
 }
}
function RecognizeBitmap($bitmap) {
 @(RecognizeBitmapLines $bitmap) | ForEach-Object {$_.text}
}
function CaptureControlLines([IntPtr]$ownerHwnd, [IntPtr]$ctrlHwnd, [int]$processId, [int]$scale=1, [bool]$highContrast=$false) {
 InitializeInput
 InitializeOcr
 $null=[KakaoInput]::SetThreadDpiAwarenessContext([IntPtr](-4))
 $ownerEl=[System.Windows.Automation.AutomationElement]::FromHandle($ownerHwnd)
 $ctrlEl=[System.Windows.Automation.AutomationElement]::FromHandle($ctrlHwnd)
 if($ownerEl.Current.ProcessId -ne $processId -or $ctrlEl.Current.ProcessId -ne $processId -or
    ($ownerHwnd -ne $ctrlHwnd -and -not [KakaoInput]::IsChild($ownerHwnd,$ctrlHwnd)) -or -not [KakaoInput]::IsWindowVisible($ctrlHwnd) -or
    [KakaoInput]::IsIconic($ownerHwnd)){throw 'Control is unavailable for OCR'}
 $rect=[KakaoInput+Rect]::new()
 if(-not [KakaoInput]::GetClientRect($ctrlHwnd,[ref]$rect) -or $rect.Right -lt 1 -or $rect.Bottom -lt 1 -or
    [Math]::Max($rect.Right,$rect.Bottom) -gt 4096){throw 'Control size is unavailable'}
 $pwFlags=if($ownerHwnd -eq $ctrlHwnd){[uint32]2}else{[uint32]3}
 $bitmap=[KakaoInput]::CaptureRendered($ctrlHwnd,$rect.Right,$rect.Bottom,$pwFlags)
 $scaled=$null
 try {
  $ratioX=[double]$bitmap.Width/[double]$rect.Right
  $ratioY=[double]$bitmap.Height/[double]$rect.Bottom
  $s=[Math]::Max(1,$scale)
  $effX=$ratioX*[double]$s
  $effY=$ratioY*[double]$s
  if($s -gt 1){
   $scaled=[Drawing.Bitmap]::new($bitmap.Width*$s,$bitmap.Height*$s)
   $gs=[Drawing.Graphics]::FromImage($scaled)
   try {
    $gs.InterpolationMode=[Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $gs.DrawImage($bitmap,0,0,$scaled.Width,$scaled.Height)
   } finally {$gs.Dispose()}
   if($highContrast){[KakaoInput]::BinarizeDarkText($scaled)}
   $rawLines=@(RecognizeBitmapLines $scaled)
  } else {
   if($highContrast){[KakaoInput]::BinarizeDarkText($bitmap)}
   $rawLines=@(RecognizeBitmapLines $bitmap)
  }
  if([Math]::Abs($effX - 1.0) -gt 0.01 -or [Math]::Abs($effY - 1.0) -gt 0.01){
   $rawLines | ForEach-Object {
    @{
     text=$_.text
     x=[int][Math]::Round($_.x/$effX); y=[int][Math]::Round($_.y/$effY)
     w=[int][Math]::Round($_.w/$effX); h=[int][Math]::Round($_.h/$effY)
     cx=[int][Math]::Round($_.cx/$effX); cy=[int][Math]::Round($_.cy/$effY)
     words=@($_.words | ForEach-Object {@{text=$_.text;x=$_.x/$effX;y=$_.y/$effY;w=$_.w/$effX;h=$_.h/$effY}})
    }
   }
  } else {
   $rawLines
  }
 } finally {
  if($scaled){$scaled.Dispose()}
  $bitmap.Dispose()
 }
}
function FindOcrRoomMatch($lines, [string]$roomName) {
 $normRoom=($roomName -replace '\s+','')
 $normHasTrailingDigits=($normRoom -match '\d+$')
 $badgeRx='^(?:나|0|O|o|◎|○|●|•)$'
 $section=$null
 $tier1=@()
 $tier2=@()
 $tier3=@()
 foreach($ln in $lines){
  $rawText=[string]$ln.text
  $trimmed=$rawText.Trim()
  if(-not $trimmed){continue}
  if($trimmed -cmatch '^(채팅방|친구|메시지|통합검색|Chats|Friends|Messages)$'){
   if($trimmed -in '채팅방','Chats'){$section='chats'}
   elseif($trimmed -in '친구','Friends'){$section='friends'}
   elseif($trimmed -in '메시지','Messages'){$section='messages'}
   else{$section='other'}
   continue
  }
  if($section -eq 'messages'){continue}
  $words=@($ln.words)
  if(-not $words.Count){continue}
  $titleWords=@()
  $prevRight=$null
  foreach($wd in $words){
   $wt=[string]$wd.text
   if($null -ne $prevRight -and ($wd.x - $prevRight) -gt [Math]::Max(14.0,$wd.h*1.4)){break}
   if($titleWords.Count -gt 0 -and $wt -match '^(오전|오후|어제|오늘|Yesterday|Today|\d{1,2}:\d{2}|\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2}|\d{1,2}월)$'){break}
   $titleWords+=$wd
   $prevRight=$wd.x+$wd.w
  }
  if(-not $titleWords.Count){$titleWords=@($words[0])}
  $primaryCands=@(
   @{words=$words;text=$trimmed},
   @{words=$titleWords;text=(($titleWords | ForEach-Object {$_.text}) -join ' ').Trim()}
  )
  $strippedCands=@()
  if($titleWords.Count -ge 2 -and $titleWords[0].text -cmatch $badgeRx){
   $noBadge=@($titleWords[1..($titleWords.Count-1)])
   $strippedCands+=@{words=$noBadge;text=(($noBadge | ForEach-Object {$_.text}) -join ' ').Trim()}
  }
  if(-not $normHasTrailingDigits -and $titleWords.Count -ge 2 -and $titleWords[$titleWords.Count-1].text -match '^\d+$'){
   $noCount=@($titleWords[0..($titleWords.Count-2)])
   $strippedCands+=@{words=$noCount;text=(($noCount | ForEach-Object {$_.text}) -join ' ').Trim()}
   if($noCount.Count -ge 2 -and $noCount[0].text -cmatch $badgeRx){
    $noBoth=@($noCount[1..($noCount.Count-1)])
    $strippedCands+=@{words=$noBoth;text=(($noBoth | ForEach-Object {$_.text}) -join ' ').Trim()}
   }
  }
  $matchedTier=0
  $matchedWords=$null
  foreach($cand in $primaryCands){
   if($cand.text -ceq $roomName){$matchedTier=1;$matchedWords=$cand.words;break}
  }
  if($matchedTier -eq 0){
   foreach($cand in $strippedCands){
    if($cand.text -ceq $roomName){$matchedTier=2;$matchedWords=$cand.words;break}
   }
  }
  if($matchedTier -eq 0){
   foreach($cand in ($primaryCands + $strippedCands)){
    if(($cand.text -replace '\s+','') -ceq $normRoom){$matchedTier=3;$matchedWords=$cand.words;break}
   }
  }
  if($matchedTier -gt 0){
   $minX=($matchedWords | ForEach-Object {$_.x} | Measure-Object -Minimum).Minimum
   $maxX=($matchedWords | ForEach-Object {$_.x+$_.w} | Measure-Object -Maximum).Maximum
   $minY=($matchedWords | ForEach-Object {$_.y} | Measure-Object -Minimum).Minimum
   $maxY=($matchedWords | ForEach-Object {$_.y+$_.h} | Measure-Object -Maximum).Maximum
   $entry=@{
    text=$trimmed; section=$section
    cx=[int][Math]::Round(($minX+$maxX)/2.0); cy=[int][Math]::Round(($minY+$maxY)/2.0)
   }
   if($matchedTier -eq 1){$tier1+=$entry}
   elseif($matchedTier -eq 2){$tier2+=$entry}
   else{$tier3+=$entry}
  }
 }
 $pool=@(if($tier1.Count){$tier1}elseif($tier2.Count){$tier2}else{$tier3})
 if($pool.Count -gt 1){
  $chatPool=@($pool | Where-Object {$_.section -eq 'chats'})
  if($chatPool.Count -gt 0){$pool=$chatPool}
 }
 if($pool.Count -gt 1){return @{ambiguous=$true;count=$pool.Count}}
 if($pool.Count -eq 1){return @{match=$pool[0]}}
 return @{}
}
function LegacyChatListOcr {
 $ctrlHwnd=[IntPtr]$request.list_hwnd
 $rect=[KakaoInput+Rect]::new()
 $listW=if([KakaoInput]::GetClientRect($ctrlHwnd,[ref]$rect)){$rect.Right}else{450}
 $lines=@(CaptureControlLines ([IntPtr]$request.hwnd) $ctrlHwnd ([int]$request.process_id))
 $badgeRx='^(?:나|0|O|o|◎|○|●|•)$'
 $filtered=@($lines | Where-Object {
  $t=([string]$_.text).Trim()
  $t -and -not ($listW -gt 240 -and $_.x -lt 95 -and $_.h -le 13)
 } | Sort-Object {$_.y},{$_.x})
 $entries=@()
 $current=$null
 foreach($ln in $filtered){
  $raw=([string]$ln.text).Trim()
  if($ln.x -gt [Math]::Max(260,[int]($listW*0.65))){
   if($raw -match '^(?:오전|오후|어제|오늘|Yesterday|Today|\d{1,2}:\d{2}|\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2}|\d{1,2}월)'){
    if($current -and [Math]::Abs($ln.y - $current.y) -le 18 -and -not $current.time){$current.time=$raw}
   }
   continue
  }
  if($current -and $ln.x -gt ($current.x + $current.w) -and [Math]::Abs($ln.y - $current.y) -le 12 -and $raw -match '^\d+$'){
   $current.badge=$raw
   continue
  }
  if($current -and ($ln.y - $current.y) -ge 16 -and ($ln.y - $current.y) -le 40 -and $ln.x -ge 90 -and -not $current.preview){
   $current.preview=$raw
   continue
  }
  $words=@($ln.words)
  if($words.Count -ge 2 -and $words[0].text -cmatch $badgeRx){$words=@($words[1..($words.Count-1)])}
  $titleWords=@()
  $prevRight=$null
  foreach($wd in $words){
   $wt=[string]$wd.text
   if($null -ne $prevRight -and ($wd.x - $prevRight) -gt [Math]::Max(14.0,$wd.h*1.4)){break}
   if($titleWords.Count -gt 0 -and $wt -match '^(오전|오후|어제|오늘|Yesterday|Today|\d{1,2}:\d{2}|\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2}|\d{1,2}월)$'){break}
   $titleWords+=$wd
   $prevRight=$wd.x+$wd.w
  }
  $title=if($titleWords.Count){(($titleWords | ForEach-Object {$_.text}) -join ' ').Trim()}else{$raw}
  $current=@{title=$title;raw_label=$raw;preview=$null;time=$null;badge=$null;x=$ln.x;y=$ln.y;w=$ln.w;h=$ln.h}
  $entries+=$current
 }
 @{chats=@($entries);read_method='win32_ocr'}
}
# Read a legacy list in memory without exposing other windows or the room's draft.
function LegacyOcrLines {
 InitializeInput
 InitializeOcr
 $null=[KakaoInput]::SetThreadDpiAwarenessContext([IntPtr](-4))
 $null=FileRoom
 $h=[IntPtr]$request.list_hwnd
 $field=[System.Windows.Automation.AutomationElement]::FromHandle($h)
 if($field.Current.ProcessId -ne $request.process_id -or $field.Current.ClassName -ne 'EVA_VH_ListControl_Dblclk' -or
    -not [KakaoInput]::IsChild([IntPtr]$request.hwnd,$h) -or -not [KakaoInput]::IsWindowVisible($h) -or
    [KakaoInput]::IsIconic([IntPtr]$request.hwnd)){throw 'Message list is unavailable for OCR'}
 $rect=[KakaoInput+Rect]::new()
 if(-not [KakaoInput]::GetClientRect($h,[ref]$rect) -or $rect.Right -lt 1 -or $rect.Bottom -lt 1 -or
    [Math]::Max($rect.Right,$rect.Bottom) -gt 4096){throw 'Message list size is unavailable'}
 $bitmap=[Drawing.Bitmap]::new($rect.Right,$rect.Bottom)
 try {
  $g=[Drawing.Graphics]::FromImage($bitmap)
  try {
   $dc=$g.GetHdc()
   try {if(-not [KakaoInput]::PrintWindow($h,$dc,3)){throw 'Message list capture failed'}} finally {$g.ReleaseHdc($dc)}
  } finally {$g.Dispose()}
  $lines=@(RecognizeBitmap $bitmap)
  $null=FileRoom
  if(-not [KakaoInput]::IsChild([IntPtr]$request.hwnd,$h)){throw 'Message list changed during OCR'}
  @{lines=$lines}
 } finally {
  $bitmap.Dispose()
 }
}
function InitializeMsg {
 if('KakaoMsg' -as [type]){return}
 Add-Type -TypeDefinition @'
using System;using System.Collections.Generic;using System.Runtime.InteropServices;using System.Text;using System.Threading;
public static class KakaoMsg {
 [StructLayout(LayoutKind.Sequential)] struct Point{public int X,Y;}
 delegate bool EnumProc(IntPtr h,IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb,IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent,EnumProc cb,IntPtr l);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int cmd);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassNameW(IntPtr h,StringBuilder s,int n);
 [DllImport("user32.dll")] static extern bool ScreenToClient(IntPtr h,ref Point p);
 [DllImport("user32.dll")] static extern IntPtr SendMessageTimeoutW(IntPtr h,uint m,IntPtr w,IntPtr l,uint flags,uint timeout,out IntPtr result);
 [DllImport("user32.dll",CharSet=CharSet.Unicode,EntryPoint="SendMessageTimeoutW")] static extern IntPtr SendTextTimeout(IntPtr h,uint m,IntPtr w,string l,uint flags,uint timeout,out IntPtr result);
 [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
 [DllImport("user32.dll")] static extern IntPtr GetDlgItem(IntPtr h,int id);
 static string Class(IntPtr h){var s=new StringBuilder(128);GetClassNameW(h,s,128);return s.ToString();}
 static IntPtr ClientPoint(IntPtr h,int sx,int sy){var p=new Point{X=sx,Y=sy};if(!ScreenToClient(h,ref p))throw new InvalidOperationException("Window point unavailable");return new IntPtr((p.Y<<16)|(p.X&65535));}
 static bool Send(IntPtr h,uint m,IntPtr w,IntPtr l){IntPtr r;return SendMessageTimeoutW(h,m,w,l,2,1000,out r)!=IntPtr.Zero;}
 // Mouse messages go straight to the Qt window: no real cursor, works while another app is in front.
 public static bool DoubleClick(IntPtr h,int sx,int sy){
  IntPtr l=ClientPoint(h,sx,sy);
  foreach(uint m in new uint[]{0x200,0x201,0x202,0x203,0x202}){
   if(!Send(h,m,(m==0x201||m==0x203)?new IntPtr(1):IntPtr.Zero,l))return false;
   Thread.Sleep(30);
  }
  return true;
 }
 // Posted (not sent) so a click that opens a modal dialog cannot block the caller.
 public static bool PostClick(IntPtr h,int sx,int sy){
  IntPtr l=ClientPoint(h,sx,sy);
  return PostMessageW(h,0x200,IntPtr.Zero,l)&&PostMessageW(h,0x201,new IntPtr(1),l)&&PostMessageW(h,0x202,IntPtr.Zero,l);
 }
 // Text typed into the Qt window as character messages: no real keyboard, no clipboard, and the
 // window is not brought to the front. Characters outside the basic plane and line feeds do not
 // arrive this way; a paragraph separator (U+2029) arrives as a line break.
 public static bool Type(IntPtr h,string text){
  int n=0;
  Wake(h);
  foreach(char c in text){
   if(!PostMessageW(h,0x0102,new IntPtr(c),new IntPtr(1)))return false;
   if(++n%200==0)Thread.Sleep(15);
  }
  return true;
 }
 // Backspace (8), Tab (9), End (0x23) or Down (0x28) pressed and released as messages.
 public static bool Tap(IntPtr h,int key,int count){
  int scan=key==8?0x0E:key==9?0x0F:key==0x28?0x50:0x4F,extended=(key==8||key==9)?0:1<<24;
  IntPtr down=new IntPtr((scan<<16)|extended|1),up=new IntPtr(unchecked((int)(0xC0000001u|(uint)(scan<<16)|(uint)extended)));
  Wake(h);
  for(int i=0;i<count;i++){
   if(!PostMessageW(h,0x0100,new IntPtr(key),down)||!PostMessageW(h,0x0101,new IntPtr(key),up))return false;
   if((i+1)%200==0)Thread.Sleep(15);
  }
  return true;
 }
 public static bool Wheel(IntPtr h,int sx,int sy,int delta){
  return Send(h,0x20A,new IntPtr(delta<<16),new IntPtr(unchecked((int)(((uint)(sy&0xFFFF)<<16)|(uint)(sx&0xFFFF)))));
 }
 public static long[] ProcessWindows(int pid,string cls){
  var found=new List<long>();
  EnumWindows((h,l)=>{uint p;GetWindowThreadProcessId(h,out p);if(p==pid&&IsWindowVisible(h)&&Class(h)==cls)found.Add(h.ToInt64());return true;},IntPtr.Zero);
  return found.ToArray();
 }
 // KakaoTalk's open menus: Qt names the window class of a menu "Qt<version>QWindowPopup...".
 public static long[] MenuWindows(int pid){
  var found=new List<long>();
  EnumWindows((h,l)=>{uint p;GetWindowThreadProcessId(h,out p);if(p==pid&&IsWindowVisible(h)&&Class(h).Contains("QWindowPopup"))found.Add(h.ToInt64());return true;},IntPtr.Zero);
  return found.ToArray();
 }
 [DllImport("user32.dll")] static extern int GetDlgCtrlID(IntPtr h);
 [DllImport("user32.dll",CharSet=CharSet.Unicode,EntryPoint="SendMessageTimeoutW")] static extern IntPtr GetTextTimeout(IntPtr h,uint m,IntPtr w,StringBuilder l,uint flags,uint timeout,out IntPtr result);
 // Standard Windows file dialog: the file name edit sits in combo 0x47C (open), or has id 1001 (save)
 // or 1152 (folder picker).
 static IntPtr FileNameEdit(IntPtr dialog){
  IntPtr combo=GetDlgItem(dialog,0x47C),edit=IntPtr.Zero;
  if(combo!=IntPtr.Zero)EnumChildWindows(combo,(h,l)=>{if(Class(h)=="Edit"){edit=h;return false;}return true;},IntPtr.Zero);
  if(edit==IntPtr.Zero)EnumChildWindows(dialog,(h,l)=>{if(Class(h)=="Edit"&&(GetDlgCtrlID(h)==1001||GetDlgCtrlID(h)==1152)){edit=h;return false;}return true;},IntPtr.Zero);
  return edit;
 }
 public static string FileNameText(IntPtr dialog){
  IntPtr edit=FileNameEdit(dialog),result;var text=new StringBuilder(1024);
  if(edit==IntPtr.Zero||GetTextTimeout(edit,0x0D,new IntPtr(text.Capacity),text,2,1000,out result)==IntPtr.Zero)return "";
  return text.ToString();
 }
 // Type the path and press the default button (Open or Save).
 public static bool PickFile(IntPtr dialog,string path){
  IntPtr edit=FileNameEdit(dialog),ok=GetDlgItem(dialog,1),result;
  if(edit==IntPtr.Zero||ok==IntPtr.Zero)return false;
  if(SendTextTimeout(edit,0x0C,IntPtr.Zero,path,2,2000,out result)==IntPtr.Zero)return false;
  return PostMessageW(ok,0xF5,IntPtr.Zero,IntPtr.Zero);
 }
 public static bool Close(IntPtr h){return PostMessageW(h,0x10,IntPtr.Zero,IntPtr.Zero);}
 [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] static extern bool IsWindow(IntPtr h);
 [DllImport("user32.dll")] static extern bool AttachThreadInput(uint from,uint to,bool attach);
 [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
 [DllImport("user32.dll")] static extern IntPtr SetActiveWindow(IntPtr h);
 [DllImport("user32.dll")] static extern IntPtr SetFocus(IntPtr h);
 [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint thread);
 [DllImport("user32.dll")] static extern IntPtr OpenInputDesktop(uint flags,bool inherit,uint access);
 [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr desktop);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool GetUserObjectInformationW(IntPtr o,int index,StringBuilder s,int bytes,out int needed);
 static string DesktopName(IntPtr desktop){var s=new StringBuilder(256);int needed;return GetUserObjectInformationW(desktop,2,s,512,out needed)?s.ToString():null;}
 // True on a desktop other than the one the user sees and types on (KakaoTalk moved to the workspace).
 static int unseen=-1;
 public static bool Unseen(){
  if(unseen<0){
   IntPtr input=OpenInputDesktop(0,false,1);
   if(input==IntPtr.Zero)return false;   // a locked PC: cannot tell now, ask again next time
   try{string mine=DesktopName(GetThreadDesktop(GetCurrentThreadId())),theirs=DesktopName(input);unseen=(mine!=null&&theirs!=null&&mine!=theirs)?1:0;}
   finally{CloseDesktop(input);}
  }
  return unseen==1;
 }
 // On such a desktop KakaoTalk takes typed keys only in the window that is active there (a room that
 // opened took that from the main window), so the window is made the active one first. Nobody is there
 // to take the keyboard from. On the user's own desktop nothing is done: typing works behind the
 // program in use, and activating would disturb it.
 static void Wake(IntPtr h){
  if(!Unseen())return;
  uint pid,thread=GetWindowThreadProcessId(h,out pid),me=GetCurrentThreadId();
  if(thread==0||thread==me||!AttachThreadInput(me,thread,true))return;
  try{SetActiveWindow(h);SetFocus(h);}finally{AttachThreadInput(me,thread,false);}
 }
 // Put a window in front without touching the keyboard. Windows refuses a background process, so
 // borrow the right from the window that is in front now. (The old way, a tap of the Alt key,
 // leaves that window stuck in its menu and KakaoTalk rooms then show no content.)
 public static bool ToFront(IntPtr target){
  if(GetForegroundWindow()==target)return true;
  if(SetForegroundWindow(target)){Thread.Sleep(30);if(GetForegroundWindow()==target)return true;}
  uint ignored,front=GetWindowThreadProcessId(GetForegroundWindow(),out ignored),me=GetCurrentThreadId();
  if(front!=0&&front!=me&&AttachThreadInput(me,front,true)){
   try{SetForegroundWindow(target);}finally{AttachThreadInput(me,front,false);}
  }
  Thread.Sleep(30);
  return GetForegroundWindow()==target;
 }
 // KakaoTalk puts a room, file dialog or photo viewer it opens in front of everything.
 // When the user was in another program, give that window the keyboard back.
 public static bool GiveBack(IntPtr previous,int pid){
  IntPtr now=GetForegroundWindow();uint nowPid,previousPid;
  if(previous==IntPtr.Zero||now==previous||!IsWindow(previous))return false;
  GetWindowThreadProcessId(now,out nowPid);GetWindowThreadProcessId(previous,out previousPid);
  if(nowPid!=pid||previousPid==pid)return false;
  Thread.Sleep(GuardSettleMs);   // never in the middle of KakaoTalk's own switch (see Guard)
  return ToFront(previous);
 }
 // The same, all through a request. KakaoTalk does not ask to come forward, it forces its way (Qt
 // attaches to the input of the program in front), so nothing short of another screen stops a new
 // room, the Windows file dialog or a field set through UI Automation from taking the keyboard.
 // This thread looks every 2 ms and gives the keyboard back once the KakaoTalk window has been in
 // front for 40 ms. Not sooner: switching while KakaoTalk is still in the middle of its own switch
 // leaves the user's window in front but deaf to the keyboard for seconds (measured with a stand-in
 // typist during file sends: no wait lost a fifth of the keys that way, 15 ms or more none).
 // It follows the user from program to program, and steps aside for the rest of the request when
 // the user goes to KakaoTalk themselves (a mouse button, Alt or the Windows key within the last
 // 0.3 s). The request's last GiveBack still returns the window they were in before.
 [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
 static bool Down(int key){return (GetAsyncKeyState(key)&0x8000)!=0;}
 [DllImport("winmm.dll")] static extern uint timeBeginPeriod(uint ms);
 [DllImport("winmm.dll")] static extern uint timeEndPeriod(uint ms);
 const int GuardSettleMs=40;
 static long guardUser;static int guardPid;static Thread guardThread;static readonly object guardLock=new object();
 public static void Guard(IntPtr user,int pid){
  uint userPid=0;if(user!=IntPtr.Zero)GetWindowThreadProcessId(user,out userPid);
  if(user==IntPtr.Zero||userPid==(uint)pid){Interlocked.Exchange(ref guardUser,0);return;}
  guardPid=pid;Interlocked.Exchange(ref guardUser,user.ToInt64());
  lock(guardLock){
   if(guardThread==null||!guardThread.IsAlive){guardThread=new Thread(GuardLoop);guardThread.IsBackground=true;guardThread.Start();}
  }
 }
 // Stops the guard; returns the window it was keeping in front (zero when it was not set or had stepped aside).
 public static IntPtr Unguard(){return new IntPtr(Interlocked.Exchange(ref guardUser,0));}
 static void GuardLoop(){
  bool fine=false;long userActed=0,frontSince=0;
  while(true){
   long user=Interlocked.Read(ref guardUser),now=DateTime.UtcNow.Ticks;
   if(user==0){if(fine){timeEndPeriod(1);fine=false;}frontSince=0;Thread.Sleep(30);continue;}
   if(!fine){timeBeginPeriod(1);fine=true;}
   if(Down(1)||Down(2)||Down(0x12)||Down(0x5B)||Down(0x5C))userActed=now;
   IntPtr front=GetForegroundWindow();uint pid=0;
   if(front!=IntPtr.Zero)GetWindowThreadProcessId(front,out pid);
   if(front==IntPtr.Zero||front.ToInt64()==user)frontSince=0;
   else if(pid!=(uint)guardPid){frontSince=0;Interlocked.CompareExchange(ref guardUser,front.ToInt64(),user);}
   else{
    if(frontSince==0)frontSince=now;
    if(now-userActed<3000000||!IsWindow(new IntPtr(user)))Interlocked.CompareExchange(ref guardUser,0,user);
    else if(now-frontSince>=GuardSettleMs*10000L){ToFront(new IntPtr(user));frontSince=0;}
   }
   Thread.Sleep(2);
  }
 }
 [StructLayout(LayoutKind.Sequential)] struct RECT{public int left,top,right,bottom;}
 [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h,out RECT r);
 [DllImport("user32.dll")] static extern bool MoveWindow(IntPtr h,int x,int y,int w,int ht,bool repaint);
 [DllImport("user32.dll")] static extern bool IsZoomed(IntPtr h);
 // After a scroll KakaoTalk keeps showing rows on screen but stops exposing them to UI Automation
 // until the window is laid out again. Two pixels wider and back does that.
 public static bool Nudge(IntPtr h){
  RECT r;if(IsZoomed(h)||IsIconic(h)||!GetWindowRect(h,out r))return false;
  int w=r.right-r.left,ht=r.bottom-r.top;
  if(!MoveWindow(h,r.left,r.top,w+2,ht,true))return false;
  return MoveWindow(h,r.left,r.top,w,ht,true);
 }
}
'@
}
function StableRowBox($find,[int]$timeout=2500){
 # Search rows are recreated and shifted while the list lays out, so look the row up again
 # on every poll and wait until its box holds still.
 $deadline=[DateTime]::UtcNow.AddMilliseconds($timeout);$last=$null;$same=0
 while($true){
  $box=$null
  try {
   $rows=@(& $find)
   if($rows.Count -eq 1 -and -not $rows[0].Current.IsOffscreen){$box=$rows[0].Current.BoundingRectangle}
  } catch {}
  if($null -ne $box -and -not $box.IsEmpty -and $null -ne $last -and $box.Equals($last)){$same++;if($same -ge 3){return $box}}else{$same=0}
  $last=$box
  if([DateTime]::UtcNow -ge $deadline){return $null}
  Start-Sleep -Milliseconds 60
 }
}
function ShowQuietly([IntPtr]$hwnd){
 if([KakaoMsg]::IsIconic($hwnd)){[void][KakaoMsg]::ShowWindow($hwnd,4);Start-Sleep -Milliseconds 250}
}
# Pressing and typing with window messages. UI Automation's Invoke, SetValue and SetFocus make
# KakaoTalk come in front of the program the user is in; messages sent to the window do not.
function OwnWindow($element){
 # The window that takes the messages for this element: its own, or the nearest one above it.
 $walker=[System.Windows.Automation.TreeWalker]::RawViewWalker
 for($depth=0;$element -and $depth -lt 40;$depth++){
  $handle=$element.Current.NativeWindowHandle
  if($handle){return [IntPtr]$handle}
  $element=$walker.GetParent($element)
 }
 [IntPtr]::Zero
}
function Press($element){
 # $false when there is nothing on screen to press (a hidden window, a control out of view).
 if($null -eq $element){return $false}
 try {
  $hwnd=OwnWindow $element
  if($hwnd -eq [IntPtr]::Zero){return $false}
  ShowQuietly $hwnd
  $box=$element.Current.BoundingRectangle
  if($box.IsEmpty -or $element.Current.IsOffscreen){return $false}
  [KakaoMsg]::PostClick($hwnd,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))
 } catch {$false}
}
function PressOrInvoke($element){
 if(-not (Press $element)){Invoke $element}
}
function PostText([IntPtr]$hwnd,[string]$text){[KakaoMsg]::Type($hwnd,$text)}
function PostKey([IntPtr]$hwnd,[int]$key,[int]$count){[KakaoMsg]::Tap($hwnd,$key,$count)}
function CanType([string]$text){
 # '@' opens the mention list, and emoji and control characters do not arrive. A line break does,
 # typed as a paragraph separator (see TypeInto).
 foreach($c in $text.ToCharArray()){
  if([char]::IsSurrogate($c) -or ([char]::IsControl($c) -and $c -ne "`n") -or $c -eq '@'){return $false}
 }
 $true
}
function TypeInto($field,[string]$text){
 # Replace the field's text by typing. $true only when the field then holds exactly $text.
 if(-not (CanType $text)){return $false}
 $value=Value $field
 if([string]$value.Current.Value -ceq $text){return $true}
 $hwnd=OwnWindow $field
 if($hwnd -eq [IntPtr]::Zero -or -not (Press $field)){return $false}   # the press puts the caret in the field
 Start-Sleep -Milliseconds 120
 for($round=0;$round -lt 4;$round++){
  $left=([string]$value.Current.Value).Length
  if(-not $left){break}
  # End reaches the end of the caret's line only, so text of several lines may not empty this way;
  # the caller then sets the value instead. (No Delete key: it must never reach a list by mistake.)
  [void](PostKey $hwnd 0x23 1)
  [void](PostKey $hwnd 8 ($left+2))
  $deadline=[DateTime]::UtcNow.AddMilliseconds(400)
  while(([string]$value.Current.Value).Length -and [DateTime]::UtcNow -lt $deadline){Start-Sleep -Milliseconds 20}
 }
 if(([string]$value.Current.Value).Length){return $false}
 if($text.Length){
  # The Enter key would send the message, and a typed line feed is dropped. A paragraph separator
  # (U+2029) is taken as text and makes the line break; the field then reads it back as a line feed.
  if(-not (PostText $hwnd $text.Replace("`n",[string][char]0x2029))){return $false}
  $deadline=[DateTime]::UtcNow.AddMilliseconds(600+$text.Length*3)
  while([string]$value.Current.Value -cne $text -and [DateTime]::UtcNow -lt $deadline){Start-Sleep -Milliseconds 20}
 }
 [string]$value.Current.Value -ceq $text
}
function InFront([IntPtr]$hwnd){
 $hwnd -ne [IntPtr]::Zero -and [KakaoInput]::GetForegroundWindow() -eq $hwnd
}
function EnterDraft($field,[string]$text){
 # Typed when every character can be typed; otherwise set through UI Automation, which puts
 # KakaoTalk in front for a moment. A window that is in front already is set too: there is nothing
 # to take from the user, and it draws each typed character (about 4 ms a character, against 0.5 ms
 # behind another program).
 if((InFront (OwnWindow $field)) -or -not (TypeInto $field $text)){(Value $field).SetValue($text)}
 if([string](Value $field).Current.Value -cne $text){throw 'Input verification failed'}
}
function MentionList($w){
 @(Children $w | Where-Object {$_.Current.ClassName -like 'MentionSuggestionList*'}) | Select-Object -First 1
}
function MentionName([string]$label){
 # A member's name as a row of the mention list shows it: KakaoTalk puts a mark in front of some.
 $label -replace '^(?:나|방장|부방장), ',''
}
function MentionFilter([string]$name){
 # The start of the name that can be typed after '@' to narrow the list: up to the first blank or
 # character that cannot be typed.
 $end=0
 foreach($c in $name.ToCharArray()){
  if([char]::IsWhiteSpace($c) -or [char]::IsSurrogate($c) -or [char]::IsControl($c) -or $c -eq '@'){break}
  $end++
 }
 $name.Substring(0,$end)
}
function MentionMiss([int]$count){
 # Not exactly one member of that name. The failure gets a code of its own: by its message alone it
 # would be taken for a room that was not found.
 $script:failure=@{code=$(if($count){'member_ambiguous'}else{'member_not_found'})}
 throw "Expected one exact mention candidate; found $count"
}
function MentionRows($list){
 # The members the list shows, top row first.
 @(Children $list | Where-Object {$_.Current.Name} | Sort-Object {$_.Current.BoundingRectangle.Top})
}
function PostedMention($w,$field,[string]$name){
 # Put the mention of $name into the empty message box with window messages alone: '@' opens the
 # member list, the start of the name typed after it narrows the list, Down moves to the member and
 # Tab takes it. (A click posted to the list does nothing.) $false, with the box left empty, when the
 # box does not take a typed '@': the caller then uses the real keyboard. Throws when no list opens
 # or the name is not exactly one member's.
 $hwnd=OwnWindow $field
 if($hwnd -eq [IntPtr]::Zero -or -not (Press $field)){return $false}   # the press puts the caret in the box
 Start-Sleep -Milliseconds 200
 $value=Value $field
 $list=$null
 for($try=0;$try -lt 2;$try++){
  if(-not (PostText $hwnd '@')){return $false}
  $list=WaitFor {MentionList $w} 2000
  if($list){break}
  $arrived=([string]$value.Current.Value -ceq '@')
  if(-not (TypeInto $field '')){throw 'Chat draft changed'}
  if(-not $arrived){return $false}
  # The '@' is in the box and no list came. Now and then the first '@' typed into a room opens
  # none, so it is typed once more; the real keyboard would not open a list either.
 }
 if(-not $list){throw 'The mention list did not open in this room (a mention needs a group chat)'}
 $start=MentionFilter $name
 if($start.Length -and -not (PostText $hwnd $start)){[void](TypeInto $field '');throw 'Input verification failed'}
 # The list follows the typing a moment later: read it until two looks in a row show the same rows.
 $rows=@();$seen=$null
 $deadline=[DateTime]::UtcNow.AddMilliseconds(2000)
 while($true){
  Start-Sleep -Milliseconds 100
  $list=MentionList $w
  $rows=@(if($list){MentionRows $list})
  $now=@($rows | ForEach-Object {$_.Current.Name}) -join "`n"
  if(([string]$value.Current.Value -ceq '@'+$start -and $now -ceq $seen) -or [DateTime]::UtcNow -ge $deadline){break}
  $seen=$now
 }
 $found=@($rows | Where-Object {(MentionName $_.Current.Name) -ceq $name})
 if($found.Count -ne 1){
  [void](TypeInto $field '')
  MentionMiss $found.Count
 }
 $steps=[array]::IndexOf($rows,$found[0])
 if($steps -gt 0){[void](PostKey $hwnd 0x28 $steps);Start-Sleep -Milliseconds (60*$steps)}
 [void](PostKey $hwnd 9 1)
 $token='@'+$name+' '
 $deadline=[DateTime]::UtcNow.AddMilliseconds(1500)
 while(([string]$value.Current.Value -cne $token -or (MentionList $w)) -and [DateTime]::UtcNow -lt $deadline){Start-Sleep -Milliseconds 40}
 if([string]$value.Current.Value -cne $token -or (MentionList $w)){
  [void](TypeInto $field '')
  throw 'Selected mention token could not be verified'
 }
 $true
}
function TypeAfter($field,[string]$text){
 # Type $text after what the field holds. (A mention token must stay as it is, and setting the value
 # would turn it into plain text.) $false, with nothing typed, when the text cannot be typed.
 if(-not (CanType $text)){return $false}
 $hwnd=OwnWindow $field
 if($hwnd -eq [IntPtr]::Zero){return $false}
 $value=Value $field
 $whole=[string]$value.Current.Value+$text
 if(-not (PostText $hwnd $text.Replace("`n",[string][char]0x2029))){throw 'Input verification failed'}
 $deadline=[DateTime]::UtcNow.AddMilliseconds(600+$text.Length*3)
 while([string]$value.Current.Value -cne $whole -and [DateTime]::UtcNow -lt $deadline){Start-Sleep -Milliseconds 20}
 if([string]$value.Current.Value -cne $whole){throw 'Input verification failed'}
 $true
}
function OpenRowByMessage($w,$find,$lookup){
 # Two tries: now and then a double click lands while the result list is still moving and opens
 # nothing, and the other ways of opening the row put KakaoTalk in front of the user's program.
 $hwnd=[IntPtr]$w.Current.NativeWindowHandle
 ShowQuietly $hwnd
 for($try=0;$try -lt 2;$try++){
  $box=StableRowBox $find
  if($null -eq $box){return $null}
  if(-not [KakaoMsg]::DoubleClick($hwnd,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))){return $null}
  $opened=WaitFor $lookup 1400
  if($opened){return $opened}
 }
}
function WheelStep([IntPtr]$hwnd,[int]$x,[int]$y,[int]$delta){
 [void][KakaoMsg]::Wheel($hwnd,$x,$y,$delta)
 Start-Sleep -Milliseconds 130
 [void][KakaoMsg]::Nudge($hwnd)
}
function MainList($w,[string]$prefix){
 @([KakaoUia]::FindByClassPrefix($w,$prefix) | Where-Object {$_.Current.ControlType -eq [System.Windows.Automation.ControlType]::List}) | Select-Object -First 1
}
function MainTab($w,[string[]]$names,[string]$listPrefix){
 $list=MainList $w $listPrefix
 if($list){return $list}
 $tab=@(Children $w | Where-Object {$_.Current.ClassName -like 'TabMenuButton*' -and $_.Current.Name -in $names}) | Select-Object -First 1
 if(-not $tab){throw 'KakaoTalk main tab not found'}
 $list=if(Press $tab){WaitFor {MainList $w $listPrefix} 1500}
 if(-not $list){
  Invoke $tab
  $list=WaitFor {MainList $w $listPrefix} 2500
 }
 if(-not $list){throw 'KakaoTalk list did not open'}
 @($list)[0]
}
function SearchButton($w){
 $cond=[System.Windows.Automation.OrCondition]::new(
  [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'통합검색 Ctrl+F'),
  [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'Search Ctrl+F'))
 $w.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$cond)
}
function SearchField($w,[bool]$open){
 $find={[KakaoUia]::FindByClassPrefix($w,'TextField') | Select-Object -First 1}
 $field=& $find
 if($field -or -not $open){return $field}
 $button=SearchButton $w
 if(Press $button){$field=WaitFor $find 1500}
 if(-not $field -and (TryInvoke $button)){$field=WaitFor $find 1500}
 if($field){@($field)[0]}
}
function ListCapture($list){
 $AE=[System.Windows.Automation.AutomationElement];$CT=[System.Windows.Automation.ControlType]
 $cond=[System.Windows.Automation.OrCondition]::new(
  [System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,$CT::ListItem),
  [System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,$CT::Button))
 $cache=[System.Windows.Automation.CacheRequest]::new()
 foreach($p in $AE::NameProperty,$AE::ClassNameProperty,$AE::BoundingRectangleProperty,$AE::IsOffscreenProperty,$AE::ControlTypeProperty){$cache.Add($p)}
 $scope=$cache.Activate()
 try {
  # The provider throws while rows are being created or destroyed; a short retry rides that out.
  for($attempt=0;;$attempt++){
   try {$all=@($list.FindAll([System.Windows.Automation.TreeScope]::Descendants,$cond));break}
   catch {if($attempt -ge 5){throw};Start-Sleep -Milliseconds 90}
  }
 } finally {$scope.Dispose()}
 $rows=foreach($e in $all){
  $c=$e.Cached;$r=$c.BoundingRectangle
  if($c.IsOffscreen -or $r.IsEmpty){continue}
  $item=$c.ControlType -eq $CT::ListItem
  $header=(-not $item) -and $c.ClassName.StartsWith('ContactSectionHeaderDelegate')
  if(-not $item -and -not $header){continue}
  [pscustomobject]@{name=[string]$c.Name;cls=($c.ClassName -replace '_QMLTYPE_\d+(_QML_\d+)?$','');top=[int]$r.Top;left=[int]$r.Left;height=[int]$r.Height;header=$header}
 }
 ,@($rows | Sort-Object top,left)
}
function ListSignature($rows){(@($rows | ForEach-Object {"$($_.top)|$($_.left)|$($_.name)"}) -join "`n")}
function ListCaptureStable($list,[int]$timeout=900){
 $deadline=[DateTime]::UtcNow.AddMilliseconds($timeout);$previous=$null
 while($true){
  Start-Sleep -Milliseconds 50
  $rows=ListCapture $list;$signature=ListSignature $rows
  if($signature -ceq $previous -or [DateTime]::UtcNow -ge $deadline){return ,$rows}
  $previous=$signature
 }
}
function ListAnchor($rows){
 # Lowest row whose text is unique on this page: the next page is measured against it.
 for($i=$rows.Count-1;$i -ge 0;$i--){
  $row=$rows[$i]
  if($row.header -or -not $row.name){continue}
  if(@($rows | Where-Object {$_.name -ceq $row.name -and $_.cls -ceq $row.cls}).Count -eq 1){return $row}
 }
 $null
}
function ListMove($anchor,$after){
 if($null -eq $anchor){return $null}
 $same=@($after | Where-Object {$_.name -ceq $anchor.name -and $_.cls -ceq $anchor.cls})
 if($same.Count -eq 1){return ($same[0].top-$anchor.top)}
 $null
}
function ListOverlap($before,$after){
 # How far the page moved, measured on the lowest row that is unique on both pages.
 # $null means the two pages share no row.
 for($i=$before.Count-1;$i -ge 0;$i--){
  $row=$before[$i]
  if($row.header -or -not $row.name){continue}
  if(@($before | Where-Object {$_.name -ceq $row.name -and $_.cls -ceq $row.cls}).Count -ne 1){continue}
  $same=@($after | Where-Object {$_.name -ceq $row.name -and $_.cls -ceq $row.cls})
  if($same.Count -eq 1){return ($same[0].top-$row.top)}
 }
 $null
}
function ListWhole($rows,$view){
 # False when a read shows rows outside the list or leaves a hole between two rows: KakaoTalk was
 # still rebuilding the page, and the rows in the hole would be skipped.
 for($i=0;$i -lt $rows.Count;$i++){
  $row=$rows[$i]
  if($row.top+$row.height -lt $view.Top-2 -or $row.top -gt $view.Bottom+2){return $false}
  if($i -and $row.top-($rows[$i-1].top+$rows[$i-1].height) -gt 20){return $false}
 }
 $true
}
function ListSettled($list,[IntPtr]$hwnd){
 # A wheel scroll glides for about 0.4 s. Read only once the rows hold still, and lay the window
 # out before each read so rows that scrolled in are exposed.
 $view=$list.Current.BoundingRectangle
 $previous=$null;$rows=@();$same=0
 for($i=0;$i -lt 14;$i++){
  [void][KakaoMsg]::Nudge($hwnd)
  $rows=ListCapture $list;$signature=ListSignature $rows
  if($signature -ceq $previous){$same++;if($same -ge 2 -or (ListWhole $rows $view)){break}}else{$same=0}
  $previous=$signature
  Start-Sleep -Milliseconds 60
 }
 ,$rows
}
function ListToTop($list,[IntPtr]$hwnd,[int]$x,[int]$y){
 $rows=ListSettled $list $hwnd
 # One wheel per round: a burst keeps gliding upward and drags the walk back afterwards.
 for($round=0;$round -lt 40;$round++){
  [void][KakaoMsg]::Wheel($hwnd,$x,$y,30000)
  Start-Sleep -Milliseconds 250
  $next=ListSettled $list $hwnd
  $done=(ListSignature $next) -ceq (ListSignature $rows)
  $rows=$next
  if($done){break}
 }
 ,$rows
}
function CollectMainList($w,$list,[string[]]$rowPrefixes,[int]$max,[int]$budgetMs){
 # Walk a virtualized QML list from top to bottom with wheel messages and return every row once.
 # Each step scrolls the lowest row already read to the top. A page is used only when it shares a
 # row with the page before it, so a read that caught the list still gliding cannot skip rows.
 $hwnd=[IntPtr]$w.Current.NativeWindowHandle
 ShowQuietly $hwnd
 $view=$list.Current.BoundingRectangle
 $x=[int]($view.Left+$view.Width/2);$y=[int]($view.Top+$view.Height/2)
 $clock=[Diagnostics.Stopwatch]::StartNew()
 $rows=ListToTop $list $hwnd $x $y
 $entries=[System.Collections.ArrayList]::new();$section=$null;$pages=1;$complete=$false;$gaps=$false;$ends=0;$returns=0
 # Pixels per wheel unit depend on the PC's wheel settings, so the first, short step measures them.
 $pixelsPerUnit=0.0;$probeDelta=240
 $known=[System.Collections.Generic.HashSet[string]]::new()
 $take={param($row)
  if($row.header){Set-Variable -Name section -Value $row.name -Scope 1;return}
  if(-not @($rowPrefixes | Where-Object {$row.cls.StartsWith($_)}).Count){return}
  [void]$known.Add($row.cls+'|'+$row.name)
  [void]$entries.Add(@{name=$row.name;section=(Get-Variable -Name section -Scope 1 -ValueOnly);kind=$row.cls})
 }
 foreach($row in $rows){& $take $row}
 # The last row already handled, in the coordinates of the current page.
 $doneTop=if($rows.Count){$rows[-1].top}else{0};$doneHeight=if($rows.Count){$rows[-1].height}else{0}
 while($entries.Count -lt $max -and $clock.ElapsedMilliseconds -lt $budgetMs){
  if(-not $rows.Count){break}
  $anchor=ListAnchor $rows
  $target=if($anchor){$anchor.top}else{$rows[-1].top}
  $probe=$pixelsPerUnit -le 0
  $wanted=[Math]::Max(60,$target-$view.Top-12)
  $delta=if($probe){-$probeDelta}else{-[int][Math]::Min(12000,[Math]::Max(120,$wanted/$pixelsPerUnit))}
  [void][KakaoMsg]::Wheel($hwnd,$x,$y,$delta)
  # Read while the glide is nearly over instead of waiting it out.
  Start-Sleep -Milliseconds 260
  [void][KakaoMsg]::Nudge($hwnd)
  $next=ListCapture $list
  $moved=ListOverlap $rows $next
  $settled=$false
  # A first read is used only when it is whole and moved as far as the wheel asked for. Otherwise
  # the list is still gliding or being rebuilt (or it ended): wait it out.
  if($probe -or -not $next.Count -or $null -eq $moved -or -not (ListWhole $next $view) -or [Math]::Abs($moved) -lt 0.94*[Math]::Abs($delta)*$pixelsPerUnit){
   $next=ListSettled $list $hwnd;$moved=ListOverlap $rows $next;$settled=$true
  }
  if(-not $next.Count){$gaps=$true;break}
  if((ListSignature $next) -ceq (ListSignature $rows)){$ends++;if($ends -ge 2){$complete=$true;break};continue}
  $ends=0
  $direct=$null -ne $moved
  for($back=0;$null -eq $moved -and $back -lt 4;$back++){
   # Overshot: no row of the last page is left in view. Come back up until the pages meet again.
   $up=if($pixelsPerUnit -gt 0){0.45*$view.Height/$pixelsPerUnit}else{$probeDelta}
   [void][KakaoMsg]::Wheel($hwnd,$x,$y,[int][Math]::Max(240,$up))
   Start-Sleep -Milliseconds 260
   $next=ListSettled $list $hwnd;$moved=ListOverlap $rows $next;$returns++
  }
  if(-not $next.Count){$gaps=$true;break}
  $pages++
  if($null -eq $moved){
   # The pages never met again: take what is new by its text and report the list as incomplete.
   $gaps=$true
   foreach($row in $next){if($row.header -or -not $known.Contains($row.cls+'|'+$row.name)){& $take $row}}
   $doneTop=$next[-1].top;$doneHeight=$next[-1].height
  }else{
   $edge=$doneTop+$moved+$doneHeight/2
   $fresh=@($next | Where-Object {$_.top -gt $edge})
   foreach($row in $fresh){& $take $row}
   if($fresh.Count){$doneTop=$fresh[-1].top;$doneHeight=$fresh[-1].height}else{$doneTop+=$moved}
   if($direct -and $settled -and $moved -lt -20){
    $measured=[Math]::Abs($moved)/[Math]::Abs($delta)
    if($probe){$pixelsPerUnit=$measured}
    elseif($measured -gt 0.75*$pixelsPerUnit -and $measured -lt 1.25*$pixelsPerUnit){$pixelsPerUnit=$measured}
   }
  }
  $rows=$next
 }
 $top=ListToTop $list $hwnd $x $y
 # Rows that jumped to the top while the walk was under way (a new message moves its room there).
 $head=@($top | Where-Object {$row=$_;-not $row.header -and @($rowPrefixes | Where-Object {$row.cls.StartsWith($_)}).Count} | ForEach-Object {$_.name})
 @{entries=@($entries);complete=($complete -and -not $gaps);head=$head;pages=$pages;returns=$returns;elapsed_ms=[int]$clock.ElapsedMilliseconds}
}
function CloseSearch($w,[bool]$settle=$true){
 # The search panel replaces the list with its own rows, even with an empty query.
 if(-not (SearchField $w $false)){return}
 $button=SearchButton $w
 if(-not (Press $button) -and -not (TryInvoke $button)){return}
 if(-not $settle){return}
 $closed=WaitFor {if(-not (SearchField $w $false)){$true}} 1500
 if(-not $closed -and (TryInvoke $button)){$null=WaitFor {if(-not (SearchField $w $false)){$true}} 1500}
 Start-Sleep -Milliseconds 300
}
function FullList($w,[string[]]$tabNames,[string]$listPrefix){
 CloseSearch $w
 $list=MainTab $w $tabNames $listPrefix
 # After a tab switch or a closed search the rows arrive a moment later.
 [void][KakaoMsg]::Nudge([IntPtr]$w.Current.NativeWindowHandle)
 $null=WaitFor {if((ListCapture $list).Count -ge 2){$true}} 3000
 $list
}
function FileBubbleCount($w,[string]$kind,[string]$name){
 if($kind -eq 'image'){
  return @([KakaoUia]::FindByClassPrefix($w,'ChatLogContentPhoto')).Count+@([KakaoUia]::FindByClassPrefix($w,'ChatLogContentImages')).Count+@([KakaoUia]::FindByClassPrefix($w,'ChatLogContentVideo')).Count
 }
 @([KakaoUia]::FindByClassPrefix($w,'ChatLogContentFile') | Where-Object {
  $_.Current.Name.Contains($name) -or @(Children $_ | Where-Object {$_.Current.Name.Contains($name)}).Count
 }).Count
}
function LastRowIs($w,[string]$kind,[string]$name){
 # The room's newest row is its own bubble for this attachment.
 $last=@(Messages @(ChatItems $w)) | Select-Object -Last 1
 if(-not $last -or $last.outgoing -ne $true){return $false}
 if($kind -eq 'image'){return [bool]($last.is_photo -or $last.is_video)}
 [bool]$last.is_file -and ([string]$last.text).Contains($name)
}
function FileButtons($w){
 # The room's own button that opens the file dialog, while it can be pressed.
 @(Children $w | Where-Object {$_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button -and $_.Current.IsEnabled -and -not $_.Current.IsOffscreen -and $_.Current.Name -in '파일 전송','파일전송','Send File','File Transfer','Send file'})
}
function SendFileQt {
 # Room's own file button -> Windows file dialog -> KakaoTalk's confirm window -> new bubble.
 $w=FileRoom
 $w=ReadyRoom $request.room
 $kind=if($request.attach_kind -eq 'image'){'image'}else{'file'}
 $name=[IO.Path]::GetFileName($request.path)
 $processId=[int]$request.process_id
 $hwnd=[IntPtr]$request.hwnd
 if(-not [IO.File]::Exists($request.path)){throw 'Attachment file not found'}
 if(@([KakaoMsg]::ProcessWindows($processId,'#32770')).Count){throw 'Close the open file dialog before attaching'}
 if(@([KakaoUia]::FindByClassPrefix($w,'FileTransferWindow')).Count){throw 'Close the existing file preview before attaching'}
 ShowQuietly $hwnd
 $before=FileBubbleCount $w $kind $name
 $buttons=@(FileButtons $w)
 if($buttons.Count -ne 1){throw 'File button not found in the room'}
 $box=$buttons[0].Current.BoundingRectangle
 if(-not [KakaoMsg]::PostClick($hwnd,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))){throw 'Could not press the file button'}
 # While the dialog is open KakaoTalk answers UI Automation slowly, so only plain window calls here.
 $picker=WaitFor {[KakaoMsg]::ProcessWindows($processId,'#32770')} 5000
 if(-not $picker){throw 'File dialog did not open; nothing was sent'}
 $dialog=[IntPtr]@($picker)[0]
 Start-Sleep -Milliseconds 150
 if(-not [KakaoMsg]::PickFile($dialog,$request.path)){[void][KakaoMsg]::Close($dialog);throw 'Could not choose the file in the dialog; nothing was sent'}
 $closed=WaitFor {if(-not @([KakaoMsg]::ProcessWindows($processId,'#32770')).Count){$true}} 5000
 if(-not $closed){
  foreach($h in @([KakaoMsg]::ProcessWindows($processId,'#32770'))){[void][KakaoMsg]::Close([IntPtr]$h)}
  throw 'File dialog did not accept the path; nothing was sent'
 }
 $confirm=WaitFor {try{[KakaoUia]::FindByClassPrefix((FileRoom),'FileTransferWindow')}catch{}} 6000
 if(-not $confirm){
  # Some builds send right after the dialog; a new bubble then proves the send.
  if((FileBubbleCount (FileRoom) $kind $name) -gt $before){return @{sent=$true;confirmation='room_bubble'}}
  throw 'File confirm window did not open; nothing was sent'
 }
 $send=@(Children @($confirm)[0] | Where-Object {$_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button -and $_.Current.IsEnabled -and ($_.Current.ClassName -like 'MainButton*' -or $_.Current.Name -match '^(\d+\s*개\s*)?(전송|보내기)$|^Send( \d+)?$')})
 if($send.Count -ne 1){throw 'Send button not found in the file confirm window; nothing was sent'}
 $script:dispatched=$true
 PressOrInvoke $send[0]
 $deadline=[DateTime]::UtcNow.AddSeconds(8);$closedLooks=0
 do {
  Start-Sleep -Milliseconds 120
  try {
   $room=FileRoom
   if((FileBubbleCount $room $kind $name) -gt $before){return @{sent=$true;confirmation='room_bubble'}}
   # The room gives only the rows in view, so the count stays as it was when a bubble like the new
   # one scrolls out as it comes in. KakaoTalk having closed its confirm window, with this
   # attachment as the newest row on two looks in a row, says the same.
   if(-not @([KakaoUia]::FindByClassPrefix($room,'FileTransferWindow')).Count -and (LastRowIs $room $kind $name)){
    if(++$closedLooks -ge 2){return @{sent=$true;confirmation='confirm_closed'}}
   } else {$closedLooks=0}
  } catch {}
 } while([DateTime]::UtcNow -lt $deadline)
 throw 'File attachment started, but sending could not be confirmed. Inspect the room; do not retry automatically.'
}
function ReadOlder($w,$items,$scroll,[int]$pages,[int]$want,[string]$until=''){
 # Page upward through the chat log, then return to the newest message.
 # Stops after $pages pages, or once $want messages are loaded and (with $until, a yyyy-MM-dd day)
 # that day's first message is in, or at the first message of the room.
 $hwnd=[IntPtr]$w.Current.NativeWindowHandle
 ShowQuietly $hwnd
 $box=$w.Current.BoundingRectangle
 $x=[int]($box.Left+$box.Width/2);$y=[int]($box.Top+$box.Height*0.4)
 # Half a window per step keeps neighbouring pages overlapping, whatever the window height.
 $step=[int][Math]::Max(240,$box.Height*0.5/0.78)
 $merged=@(Messages $items)
 $previous=(@($items | ForEach-Object {$_.Current.Name}) -join "`n")
 $limit=if($want -gt 0 -or $until){[Math]::Max($pages,400)}else{$pages}
 $done=0;$extra=0
 $clock=[Diagnostics.Stopwatch]::StartNew()
 for($p=0;$p -lt $limit;$p++){
  if($p -ge $pages -and $merged.Count -ge $want){
   # A message knows its day only once the date row above it has been on screen.
   $oldest=@($merged | Where-Object {$_.date}) | Select-Object -First 1
   $reached=(-not $until) -or ($oldest -and (DateIso $oldest.date) -le $until)
   $dated=($want -le 0) -or ($null -ne $merged[$merged.Count-$want].date) -or ($extra -ge 12)
   if($reached -and $dated){break}
   if($reached){$extra++}
  }
  if($clock.ElapsedMilliseconds -gt 45000){break}
  if($scroll){
   if($scroll.Current.VerticalScrollPercent -le 0.01){break}
   $scroll.Scroll([System.Windows.Automation.ScrollAmount]::NoAmount,[System.Windows.Automation.ScrollAmount]::LargeDecrement)
   Start-Sleep -Milliseconds 150
  }else{
   WheelStep $hwnd $x $y $step
   Start-Sleep -Milliseconds 40
  }
  $pageItems=@(RoomItems $w)
  $signature=(@($pageItems | ForEach-Object {$_.Current.Name}) -join "`n")
  for($again=0;$again -lt 3 -and $signature -ceq $previous;$again++){
   # An unmoved page is the top of the history, a slow load, or a room that just opened and
   # ignored the wheel: wait, then scroll once more before giving up.
   Start-Sleep -Milliseconds 250
   if($again -gt 0 -and -not $scroll){WheelStep $hwnd $x $y $step}
   $pageItems=@(RoomItems $w)
   $signature=(@($pageItems | ForEach-Object {$_.Current.Name}) -join "`n")
  }
  if($signature -ceq $previous){break}
  $previous=$signature
  $pair=@($null,$null);$pair[0]=@(Messages $pageItems);$pair[1]=$merged
  $merged=@(MergeScrollPages $pair)
  $done++
 }
 if($scroll){
  try {$scroll.SetScrollPercent(-1,100)} catch {}
  Start-Sleep -Milliseconds 80
 }else{
  for($i=0;$i -lt 2+[Math]::Ceiling($done/6);$i++){[void][KakaoMsg]::Wheel($hwnd,$x,$y,-30000);Start-Sleep -Milliseconds 60}
  [void][KakaoMsg]::Nudge($hwnd)
 }
 $merged
}
function LogBand($w){
 # Where chat rows can be clicked: below the room's header (title, search and menu buttons), above
 # its footer (input box and send buttons). Plus what a scroll needs.
 $box=$w.Current.BoundingRectangle
 $top=$box.Top+130;$bottom=$box.Bottom-210
 try {
  $icons=@([KakaoUia]::FindByClassPrefix($w,'IconButton') | ForEach-Object {$_.Current.BoundingRectangle} | Where-Object {-not $_.IsEmpty -and $_.Top -lt $box.Top+140})
  if($icons.Count){$top=[Math]::Max($top,($icons | ForEach-Object {$_.Bottom} | Measure-Object -Maximum).Maximum+20)}
  $footer=@([KakaoUia]::FindByClassPrefix($w,'ChatViewFooter')) | Select-Object -First 1
  if($footer){$bottom=$footer.Current.BoundingRectangle.Top-16}else{$bottom=(InputBox $w).Current.BoundingRectangle.Top-34}
  # A notice pinned under the header lies over the top rows; pressing there opens the notice.
  $pinned=@([KakaoUia]::FindByClassPrefix($w,'Pane') | Where-Object {$_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Pane} |
    ForEach-Object {$_.Current.BoundingRectangle} |
    Where-Object {-not $_.IsEmpty -and $_.Top -ge $box.Top+100 -and $_.Top -lt $box.Top+240 -and $_.Height -le 400 -and $_.Width -ge $box.Width*0.5})
  if($pinned.Count){$top=[Math]::Max($top,($pinned | ForEach-Object {$_.Bottom} | Measure-Object -Maximum).Maximum+16)}
 } catch {}
 @{top=$top;bottom=$bottom;hwnd=[IntPtr]$w.Current.NativeWindowHandle
   x=[int]($box.Left+$box.Width/2);y=[int]($box.Top+$box.Height*0.4);page=[Math]::Max(190,$box.Height*0.5)}
}
function LogEntries($w){
 # The room's rows once a scroll has come to rest: two looks in a row that agree.
 $previous=$null;$entries=@()
 for($look=0;$look -lt 14;$look++){
  $entries=@([KakaoUia]::SortChatItems(@(ChatItems $w)))
  $signature=(@($entries | ForEach-Object {"$([int]$_.Top)|$($_.Label)"}) -join "`n")
  if($entries.Count -and $signature -ceq $previous){break}
  $previous=$signature
  Start-Sleep -Milliseconds 70
 }
 $entries
}
function JoinedRun($spans,[double]$viewTop,[double]$viewBottom,[bool]$fromBottom){
 # $spans: rows top first, each with top and bottom. KakaoTalk keeps a few rows it laid out for
 # another scroll position, far from the view, with nothing between them and the view. Only the rows
 # that join up without a gap with the ones in view can be read as a sequence: those are returned.
 # With a gap inside the view, the part a walk reaches first is kept ($fromBottom: the lowest rows).
 $inView=@(for($i=0;$i -lt $spans.Count;$i++){if($spans[$i].bottom -gt $viewTop -and $spans[$i].top -lt $viewBottom){$i}})
 if(-not $inView.Count){return @()}
 $first=if($fromBottom){$inView[-1]}else{$inView[0]};$last=$first
 while($first -gt 0 -and [Math]::Abs($spans[$first].top-$spans[$first-1].bottom) -le 3){$first--}
 while($last -lt $spans.Count-1 -and [Math]::Abs($spans[$last+1].top-$spans[$last].bottom) -le 3){$last++}
 @($spans[$first..$last])
}
function LogSpans($entries,$band,[bool]$fromBottom){
 # The room's rows that join up with the ones in view, each with its top and bottom.
 $spans=@(foreach($entry in $entries){
  $bounds=try {$entry.Element.Cached.BoundingRectangle} catch {$entry.Element.Current.BoundingRectangle}
  @{entry=$entry;label=[string]$entry.Label;top=[double]$bounds.Top;bottom=[double]$bounds.Bottom}
 })
 JoinedRun $spans $band.top $band.bottom $fromBottom
}
function LogSignature($rows){
 # Where the date and message rows are: two looks with the same signature show the same thing.
 (@($rows | Where-Object {(DateHeader $_.label) -or (LabelParts $_.label)} | ForEach-Object {"$([int]$_.top)|$($_.label)"}) -join "`n")
}
function LogRows($spans,[bool]$light=$false){
 # Rows top first. A date row carries iso. A message row carries its time and, when it is a photo,
 # a photo bundle, a video or a file, the part to click and what its label says about it.
 # $light: the rows are not looked into (no kind); enough to find a day.
 foreach($span in $spans){
  $entry=$span.entry
  $label=$span.label
  $header=DateHeader $label
  if($header){@{label=$label;top=$span.top;bottom=$span.bottom;iso=(DateIso $header)};continue}
  $parts=LabelParts $label
  if(-not $parts){continue}
  $row=@{label=$label;top=$span.top;bottom=$span.bottom;time=$parts.time;kind=$null;item=$entry.Element}
  $media=if($light){$null}else{@([KakaoUia]::FindByClassPrefix($entry.Element,'ChatLogContent')) | Select-Object -First 1}
  if($media){
   $class=[string]$media.Current.ClassName
   $kind=if($class -like 'ChatLogContentImages*'){'bundle'}elseif($class -like 'ChatLogContentPhoto*'){'photo'}
         elseif($class -like 'ChatLogContentVideo*'){'video'}elseif($class -like 'ChatLogContentFile*'){'file'}else{$null}
   if($kind){
    $fileName=$null
    if($kind -eq 'file'){
     $nameElement=@([KakaoUia]::FindByClassPrefix($entry.Element,'EmojiText')) | Select-Object -First 1
     if($nameElement){$fileName=[string]$nameElement.Current.Name}
    }
    $said=MediaLabel $parts.core ($kind -in 'bundle','photo') ($kind -eq 'video') ($kind -eq 'file') $fileName
    $row.kind=$kind;$row.element=$media;$row.box=$media.Current.BoundingRectangle
    $row.sender=$said.sender;$row.outgoing=($said.known -and -not $said.sender)
    $row.count=$said.count;$row.file_name=$fileName;$row.size=$said.size
   }
  }
  $row
 }
}
function LogShift($before,$after,[double]$expected){
 # How far the rows moved between two looks: the distance most rows agree on and, among equal ones,
 # the one nearest to what the scroll should have done. $null when no row is in both looks.
 $votes=@{}
 foreach($a in $after){foreach($b in $before){
  if($a.label -ceq $b.label){$d=[int][Math]::Round($a.top-$b.top);$votes[$d]=1+[int]$votes[$d]}
 }}
 $best=$null;$bestScore=0
 foreach($d in @($votes.Keys)){
  $score=0;foreach($near in ($d-2)..($d+2)){$score+=[int]$votes[$near]}
  if($score -gt $bestScore -or ($score -eq $bestScore -and [Math]::Abs($d-$expected) -lt [Math]::Abs($best-$expected))){$best=$d;$bestScore=$score}
 }
 $best
}
function LogPage($w,$band,$rows,[double]$pixels,[bool]$light=$false){
 # Scroll so the rows move by about $pixels (down, towards older messages, when positive).
 # moved is false at either end of the history.
 $was=LogSignature $rows
 for($try=0;$try -lt 2;$try++){
  WheelStep $band.hwnd $band.x $band.y ([int]($pixels/0.78))
  # The rows follow the wheel a moment later. Wait for them to move before deciding they will not:
  # a second wheel sent too early would carry rows past the window unseen.
  $deadline=[DateTime]::UtcNow.AddMilliseconds(900)
  do {
   $spans=@(LogSpans (LogEntries $w) $band ($pixels -gt 0))
   if($spans.Count -and (LogSignature $spans) -cne $was){
    $new=@(LogRows $spans $light)
    return @{rows=$new;shift=(LogShift $rows $new $pixels);moved=$true}
   }
   Start-Sleep -Milliseconds 80
  } while([DateTime]::UtcNow -lt $deadline)
 }
 @{rows=$rows;shift=0;moved=$false}
}
function LogDays($rows,$known,$shift,$carry){
 # Give each message row its day. Rows under a date row take that day. Rows above the first date row
 # keep the day they had on the previous look ($known, moved by $shift); failing that, $carry.
 $day=$null;$first=$true
 foreach($row in $rows){
  if($row.iso){$day=$row.iso;$first=$false;continue}
  if($first){
   $same=$null
   if($null -ne $shift){$same=@($known | Where-Object {$_.label -ceq $row.label -and [Math]::Abs($_.top+$shift-$row.top) -le 3}) | Select-Object -First 1}
   $day=if($same){$same.day}else{$carry}
   $first=$false
  }
  $row.day=$day
 }
}
function ViewerWindows {@(Windows | Where-Object {$_.Current.ClassName -like 'ChatMediaCollection*'})}
function ViewerInfo($viewer){
 # What the photo viewer says about its picture: the sender (the window's title), the day it was
 # sent and, for a bundle, "3/27".
 $info=@{sender=[string]$viewer.Current.Name;iso=$null;index=$null;total=$null}
 $texts=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Text)
 foreach($text in @($viewer.FindAll([System.Windows.Automation.TreeScope]::Descendants,$texts))){
  $name=[string]$text.Current.Name
  if($name -match '^\d{4}-\d{2}-\d{2}'){$info.iso=$name.Substring(0,10)}
  elseif($name -match '^(\d+) ?/ ?(\d+)$'){$info.index=[int]$Matches[1];$info.total=[int]$Matches[2]}
 }
 $info
}
function RowPoint($row){
 # Where a row is pressed to save it: the middle of a single photo, the first picture of a bundle,
 # the "save as" link of a file. Nothing for a row that needs no press (a video, a file already here).
 $box=$row.box
 if($row.kind -eq 'photo'){return @{x=[int]($box.Left+$box.Width/2);y=[int]($box.Top+$box.Height/2)}}
 if($row.kind -eq 'bundle'){return @{x=[int]($box.Left+[Math]::Min($box.Width*0.17,64));y=[int]($box.Top+30)}}
 if($row.kind -eq 'file'){
  $saveAs=@([KakaoUia]::FindByClassPrefix($row.item,'LinkButton') | Where-Object {$_.Current.Name -in '다른 이름으로 저장','Save As'}) | Select-Object -First 1
  if($saveAs){$link=$saveAs.Current.BoundingRectangle;return @{x=[int]($link.Left+$link.Width/2);y=[int]($link.Top+$link.Height/2)}}
 }
 $null
}
function OpenViewer($band,$row,$point){
 # A posted click on the picture opens KakaoTalk's viewer on it; no real mouse, no window brought forward.
 if((ViewerWindows).Count){throw 'Close the open KakaoTalk photo viewer first'}
 $viewers=@()
 if([KakaoMsg]::PostClick($band.hwnd,$point.x,$point.y)){$viewers=@(WaitFor {ViewerWindows} 2500)}
 if(-not $viewers.Count -and (TryInvoke $row.element)){$viewers=@(WaitFor {ViewerWindows} 1500)}
 if($viewers.Count -ne 1){throw 'The photo viewer did not open'}
 $viewers[0]
}
function SettledFiles([string]$folder,[int]$count,[int]$seconds){
 # Files KakaoTalk has finished writing into $folder: at least $count of them, sizes no longer growing.
 $deadline=[DateTime]::UtcNow.AddSeconds($seconds);$last=-1;$calm=0;$files=@()
 while($true){
  Start-Sleep -Milliseconds 250
  $files=@(Get-ChildItem -LiteralPath $folder -File -ErrorAction SilentlyContinue)
  $size=[long](($files | Measure-Object -Property Length -Sum).Sum)
  if($files.Count -ge $count -and $size -gt 0 -and $size -eq $last){$calm++;if($calm -ge 2){break}}else{$calm=0}
  $last=$size
  if([DateTime]::UtcNow -ge $deadline){break}
 }
 $files
}
function PressSettled($window,$find,[int]$timeout=4000){
 # Press a control with a posted click once it is enabled and has stopped moving: a viewer that has
 # just opened is still laying itself out around the picture.
 $deadline=[DateTime]::UtcNow.AddMilliseconds($timeout);$last=$null
 while([DateTime]::UtcNow -lt $deadline){
  $control=& $find
  if($control -and $control.Current.IsEnabled){
   $box=$control.Current.BoundingRectangle
   $place="$([int]$box.Left),$([int]$box.Top),$([int]$box.Width),$([int]$box.Height)"
   if(-not $box.IsEmpty -and $place -ceq $last){
    return [KakaoMsg]::PostClick([IntPtr]$window.Current.NativeWindowHandle,[int]($box.Left+$box.Width/2),[int]($box.Top+$box.Height/2))
   }
   $last=$place
  }
  Start-Sleep -Milliseconds 90
 }
 $false
}
function SaveBundle($viewer,[string]$folder,[int]$count){
 # Viewer save button, then "묶음사진 전체 저장", then the Windows folder dialog.
 $processId=[int]$viewer.Current.ProcessId
 if(@([KakaoMsg]::ProcessWindows($processId,'#32770')).Count){throw 'Close the open file dialog first'}
 $cond=[System.Windows.Automation.OrCondition]::new(
  [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'저장 Ctrl+S'),
  [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'Save Ctrl+S'))
 $menus={Windows | Where-Object {$_.Current.ClassName -like 'MenuWindow*'}}
 $menu=$null
 for($attempt=0;$attempt -lt 2 -and -not $menu;$attempt++){
  if(-not (PressSettled $viewer {$viewer.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$cond)})){throw 'Could not press the photo save button'}
  $menu=@(WaitFor $menus 1800) | Select-Object -First 1
 }
 if(-not $menu){throw 'The photo save menu did not open'}
 $entry={@($menu.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::MenuItem)) |
   Where-Object {$_.Current.Name -match '전체|All'}) | Select-Object -First 1}
 if(-not (PressSettled $menu $entry 2500)){throw 'The save-all menu entry was not found'}
 $found=WaitFor {[KakaoMsg]::ProcessWindows($processId,'#32770')} 5000
 if(-not $found){throw 'The folder dialog did not open'}
 $dialog=[IntPtr]@($found)[0]
 Start-Sleep -Milliseconds 250
 if(-not [KakaoMsg]::PickFile($dialog,$folder)){[void][KakaoMsg]::Close($dialog);throw 'Could not enter the save folder'}
 # KakaoTalk downloads the originals one after another; a large bundle takes a while.
 $files=@(SettledFiles $folder $count (20+4*$count))
 foreach($left in @([KakaoMsg]::ProcessWindows($processId,'#32770'))){[void][KakaoMsg]::Close([IntPtr]$left)}
 $files
}
function SaveFileRow($band,$row,[string]$folder,$point){
 # A file bubble offers "다른 이름으로 저장" until the file has been downloaded, then "열기".
 if(-not $point){
  $links=@([KakaoUia]::FindByClassPrefix($row.item,'LinkButton'))
  if($links | Where-Object {$_.Current.Name -in '열기','Open'}){return @{status='already_downloaded';files=@()}}
  return @{status='not_available';files=@()}
 }
 $processId=[int]$row.item.Current.ProcessId
 if(@([KakaoMsg]::ProcessWindows($processId,'#32770')).Count){throw 'Close the open file dialog first'}
 if(-not [KakaoMsg]::PostClick($band.hwnd,$point.x,$point.y)){throw 'Could not press the file save link'}
 $found=WaitFor {[KakaoMsg]::ProcessWindows($processId,'#32770')} 5000
 if(-not $found){throw 'The file save dialog did not open'}
 $dialog=[IntPtr]@($found)[0]
 Start-Sleep -Milliseconds 250
 $name=[string]$row.file_name
 if(-not $name){$name=[IO.Path]::GetFileName([KakaoMsg]::FileNameText($dialog))}
 if(-not $name){$name='file'}
 if(-not [KakaoMsg]::PickFile($dialog,(Join-Path $folder $name))){[void][KakaoMsg]::Close($dialog);throw 'Could not enter the save path'}
 $files=@(SettledFiles $folder 1 180)
 foreach($left in @([KakaoMsg]::ProcessWindows($processId,'#32770'))){[void][KakaoMsg]::Close([IntPtr]$left)}
 @{status=$(if($files.Count){'saved'}else{'failed'});files=$files}
}
function SaveRow($band,$row,[string]$output,[string]$target,$point){
 # Save what one row holds into a fresh folder under $output and say what happened.
 $post=@{kind=$row.kind;time=$row.time;sender=$row.sender;outgoing=[bool]$row.outgoing;date=$row.day;count=$row.count;files=@();status='saved'}
 if($row.file_name){$post.file_name=$row.file_name}
 if($row.size){$post.size=$row.size}
 if($row.kind -eq 'video'){$post.status='video_skipped';return $post}
 $folder=Join-Path $output ('.incoming-'+[Guid]::NewGuid().ToString('N').Substring(0,12))
 $null=New-Item -ItemType Directory -Path $folder -Force
 if($row.kind -eq 'file'){
  $done=SaveFileRow $band $row $folder $point
  $post.status=$done.status;$post.files=@($done.files | Sort-Object Name | ForEach-Object {$_.FullName})
  return $post
 }
 $viewer=OpenViewer $band $row $point
 try {
  $info=@(WaitFor {$seen=ViewerInfo $viewer;if($seen.iso){$seen}} 3000) | Select-Object -First 1
  if(-not $info){$info=ViewerInfo $viewer}
  if($info.iso){$post.date=$info.iso}
  if(-not $post.sender){$post.sender=$info.sender}
  if($target -and $info.iso -and $info.iso -cne $target){$post.status='other_date';return $post}
  if($row.kind -eq 'bundle' -or $info.total -gt 1){
   $count=if($info.total){[int]$info.total}else{[int]$row.count}
   $post.count=$count
   $files=@(SaveBundle $viewer $folder $count)
  } else {
   $post.count=1
   $files=@(Get-Item -LiteralPath (SavePhoto $viewer (Join-Path $folder 'photo.png')))
  }
  $post.files=@($files | Sort-Object Name | ForEach-Object {$_.FullName})
  if($post.files.Count -lt $post.count){$post.status='partial'}
 } finally {
  try {$viewer.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close()} catch {}
  $null=WaitFor {if(-not (ViewerWindows).Count){$true}} 1500
 }
 $post
}
function SaveMedia($w,$request){
 # Save photos (kinds photo, bundle) or files from the room. With a date: every one sent that day,
 # walking down from the day's first row. Without: the newest ones, walking up from the bottom.
 $band=LogBand $w
 ShowQuietly $band.hwnd
 $target=[string]$request.date
 $kinds=@($request.kinds)
 $limit=[int]$request.limit
 $rowLimit=[int]$request.row_limit
 $skip=[int]$request.skip
 $budget=if($request.budget_ms){[int]$request.budget_ms}else{240000}
 $clock=[Diagnostics.Stopwatch]::StartNew()
 $posts=@();$saved=0;$handled=0;$failures=0;$unmatched=0;$complete=$false;$scrolled=$false;$stopped=$null
 $passed=0;$passedLast=$null
 $rows=@(LogRows (LogSpans (LogEntries $w) $band $true))
 try {
  if($target){
   # Up to the first row of the day: stop once a date row of that day, or an earlier one, shows.
   # Nothing is clicked on the way: the steps are nearly a whole view and the rows are not looked into.
   $seek=[Math]::Max($band.page,$band.bottom-$band.top-120);$sought=$false
   while(-not (@($rows | Where-Object {$_.iso -and $_.iso -le $target}).Count)){
    if($clock.ElapsedMilliseconds -gt $budget){$stopped='time_budget';break}
    $page=LogPage $w $band $rows $seek $true
    if(-not $page.moved){break}
    $scrolled=$true;$sought=$true;$rows=$page.rows
   }
   if($sought){$rows=@(LogRows (LogSpans (LogEntries $w) $band $true))}
  }
  $down=[bool]$target
  # Down: rows starting at or below $edge are still to do. Up: rows ending at or above it.
  $edge=if($down){-1e9}else{1e9}
  $known=@();$carry=$null;$shift=$null;$idle=0
  while(-not $stopped){
   LogDays $rows $known $shift $carry
   $known=@($rows | Where-Object {-not $_.iso} | ForEach-Object {@{label=$_.label;top=$_.top;day=$_.day}})
   $bottomRow=@($rows | Where-Object {-not $_.iso}) | Select-Object -Last 1
   if($down -and $bottomRow -and $bottomRow.day){$carry=$bottomRow.day}
   $todo=@($rows | Where-Object {$_.kind -and ($_.kind -in $kinds -or ($_.kind -eq 'video' -and 'photo' -in $kinds)) -and
     (-not $down -or $_.day -ceq $target) -and $(if($down){$_.top -ge $edge-2}else{$_.bottom -le $edge+2})})
   $next=if($down){$todo | Select-Object -First 1}else{$todo | Select-Object -Last 1}
   $step=$null
   if($next){
    $idle=0
    if($skip -gt 0 -and $next.kind -in $kinds){
     # Already saved by an earlier call for the same day.
     $skip--;$edge=if($down){$next.bottom}else{$next.top};$shift=0
     # How many were passed over and which one last: the caller checks they are the ones it saved.
     $passed++;$passedLast=@{kind=$next.kind;time=$next.time;count=$next.count}
     continue
    }
    # The place to press must be well inside the clickable part of the window: a row that has only
    # just come into view is pressed at its edge, where the header or a pinned notice lies over it.
    $point=RowPoint $next
    if(-not $point -or ($point.y -ge $band.top+36 -and $point.y -le $band.bottom-36)){
     $before=$rows
     if($next.kind -in $kinds){$handled++}
     try {
      $post=SaveRow $band $next ([string]$request.output) $target $point
      if($post.status -in 'saved','partial'){$failures=0;$saved+=@($post.files).Count}
     } catch {
      $post=@{kind=$next.kind;time=$next.time;sender=$next.sender;date=$next.day;count=$next.count;files=@();status='failed';error=$_.Exception.Message
              where="$([int]$next.box.Left),$([int]$next.box.Top) $([int]$next.box.Width)x$([int]$next.box.Height) at $($point.x),$($point.y) in $([int]$band.top)..$([int]$band.bottom)"}
      $failures++
     }
     $posts+=$post
     $edge=if($down){$next.bottom}else{$next.top}
     if($failures -ge 2){$stopped='repeated_failure';break}
     if($limit -gt 0 -and $saved -ge $limit){$stopped='limit';break}
     if($rowLimit -gt 0 -and $handled -ge $rowLimit){$stopped='limit';break}
     if($clock.ElapsedMilliseconds -gt $budget){$stopped='time_budget';break}
     if($post.status -ne 'video_skipped'){
      # The room shows nothing for a moment after the viewer closes, and may have moved.
      $null=WaitFor {if(@(ChatItems $w).Count){$true}} 2500
      $rows=@(LogRows (LogSpans (LogEntries $w) $band (-not $down)))
      $shift=LogShift $before $rows 0
      if($null -ne $shift){$edge+=$shift}else{$edge=if($down){-1e9}else{1e9}}
     } else {$shift=0}
     continue
    }
    # Bring the place to press into the clickable part of the window.
    $step=if($point.y -lt $band.top+36){$band.top+150-$point.y}else{$band.bottom-150-$point.y}
    if([Math]::Abs($step) -lt 120){$step=120*[Math]::Sign($step)}
    if([Math]::Abs($step) -gt $band.page){$step=$band.page*[Math]::Sign($step)}
   } else {
    if($down -and @($rows | Where-Object {$_.iso -and $_.iso -gt $target}).Count){$complete=$true;break}
    if(-not $down){$idle++;if($idle -gt 16){break}}
    $step=if($down){-$band.page}else{$band.page}
   }
   if($clock.ElapsedMilliseconds -gt $budget){$stopped='time_budget';break}
   $page=LogPage $w $band $rows $step
   if(-not $page.moved){
    if(-not $next){$complete=$true;break}
    # The row cannot be brought into view; leave it and go on.
    if($next.kind -in $kinds){$handled++}
    $posts+=@{kind=$next.kind;time=$next.time;sender=$next.sender;date=$next.day;count=$next.count;files=@();status='out_of_view'}
    $edge=if($down){$next.bottom}else{$next.top}
    $shift=0
    continue
   }
   $scrolled=$true;$rows=$page.rows;$shift=$page.shift
   if($null -ne $shift){$edge+=$shift}else{$unmatched++;$edge=if($down){-1e9}else{1e9}}
  }
 } finally {
  if($scrolled){
   for($i=0;$i -lt 6;$i++){[void][KakaoMsg]::Wheel($band.hwnd,$band.x,$band.y,-30000);Start-Sleep -Milliseconds 60}
   [void][KakaoMsg]::Nudge($band.hwnd)
  }
 }
 $result=@{posts=$posts;complete=$complete;handled=$handled;skipped=$passed;elapsed_ms=$clock.ElapsedMilliseconds}
 if($passedLast){$result.skipped_last=$passedLast}
 if($stopped){$result.stopped=$stopped}
 # A scroll after which no row could be matched with the look before: rows may have passed unseen.
 if($unmatched){$result.unmatched_scrolls=$unmatched}
 $result
}
function MemberRows($window){
 # Rows of a room's member window, top first.
 $AE=[System.Windows.Automation.AutomationElement]
 $cond=[System.Windows.Automation.OrCondition]::new(
  [System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,[System.Windows.Automation.ControlType]::ListItem),
  [System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,[System.Windows.Automation.ControlType]::DataItem))
 @($window.FindAll([System.Windows.Automation.TreeScope]::Descendants,$cond) | Where-Object {$_.Current.ClassName -like 'Member*Delegate*'} |
   ForEach-Object {$box=$_.Current.BoundingRectangle;@{label=[string]$_.Current.Name;top=[double]$box.Top;bottom=[double]$box.Bottom}} | Sort-Object {$_.top})
}
function AllMembers($window){
 # The member window keeps only the rows near its view: wheel down it, taking each time the rows
 # below the last one taken, until it stops moving.
 $hwnd=[IntPtr]$window.Current.NativeWindowHandle;$box=$window.Current.BoundingRectangle
 $x=[int]($box.Left+$box.Width/2);$y=[int]($box.Top+$box.Height*0.6)
 $rows=@(JoinedRun @(MemberRows $window) $box.Top $box.Bottom $false);$names=@();$edge=-1e9
 for($page=0;$page -lt 600 -and $rows.Count;$page++){
  foreach($row in $rows){if($row.top -ge $edge-2){$names+=$row.label;$edge=$row.bottom}}
  $was=(@($rows | ForEach-Object {"$([int]$_.top)|$($_.label)"}) -join "`n")
  [void][KakaoMsg]::Wheel($hwnd,$x,$y,-360)
  # Wait for the rows to start moving, then for two looks in a row that agree.
  $new=$rows;$previous=$null;$moved=$false
  $deadline=[DateTime]::UtcNow.AddMilliseconds(1500)
  while([DateTime]::UtcNow -lt $deadline){
   Start-Sleep -Milliseconds 70
   $look=@(JoinedRun @(MemberRows $window) $box.Top $box.Bottom $false)
   $signature=(@($look | ForEach-Object {"$([int]$_.top)|$($_.label)"}) -join "`n")
   if($signature -cne $was){$moved=$true}
   if($moved -and $signature -ceq $previous){$new=$look;break}
   if(-not $moved -and [DateTime]::UtcNow -gt $deadline.AddMilliseconds(-800)){break}
   $previous=$signature
  }
  if(-not $moved){break}   # the end of the list
  $shift=LogShift $rows $new -170
  if($null -eq $shift){break}   # nothing to line the rows up with
  $edge+=$shift;$rows=$new
 }
 $names
}
function ChatRowParts([string]$label){
 # A chat row reads "[kind, ]title, [N명, ]last message, time". Group titles may contain commas;
 # the member count ends the title. A row without a count is a one-to-one (or self) chat.
 $parts=@($label -split ', ')
 $kind=$null
 if($parts.Count -gt 1 -and $parts[0] -cin '나와의 채팅','오픈채팅','팀채팅','그룹채팅'){$kind=$parts[0];$parts=@($parts[1..($parts.Count-1)])}
 $title=$parts[0];$members=$null
 for($i=1;$i -lt $parts.Count;$i++){
  if($parts[$i] -cmatch '^(\d[\d,]*)명$'){$members=[int]($Matches[1] -replace ',','');$title=($parts[0..($i-1)] -join ', ');break}
 }
 @{kind=$kind;title=$title;members=$members}
}
function RoomSearchRows($w,[string]$room){
 # The rows the search panel shows now, each marked when its chat title or friend name is exactly $room.
 $AE=[System.Windows.Automation.AutomationElement]
 $cond=[System.Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty,[System.Windows.Automation.ControlType]::ListItem)
 $cache=[System.Windows.Automation.CacheRequest]::new()
 foreach($p in $AE::NameProperty,$AE::ClassNameProperty,$AE::IsOffscreenProperty){$cache.Add($p)}
 $scope=$cache.Activate()
 try {
  for($attempt=0;;$attempt++){
   try {$all=@($w.FindAll([System.Windows.Automation.TreeScope]::Descendants,$cond));break}
   catch {if($attempt -ge 5){throw};Start-Sleep -Milliseconds 90}
  }
 } finally {$scope.Dispose()}
 $friendLabels=@{}
 foreach($e in $all){
  if($e.Cached.IsOffscreen){continue}
  $label=[string]$e.Cached.Name;$cls=[string]$e.Cached.ClassName
  if($cls.StartsWith('ChatRoomItemDelegate')){
   $row=ChatRowParts $label
   @{element=$e;type='chat';label=$label;title=$row.title;kind=$row.kind;members=$row.members;exact=($row.title -ceq $room)}
  }elseif($cls.StartsWith('Contact') -and -not $cls.StartsWith('ContactSectionHeader')){
   if($friendLabels.ContainsKey($label)){continue}   # a favorite is listed twice
   $friendLabels[$label]=$true
   $name=@($label -split ', ')[0]
   @{element=$e;type='friend';label=$label;title=$name;kind=$null;members=$null;exact=($name -ceq $room)}
  }
 }
}
function PickRoomRow($rows,[bool]$selfOnly){
 # Which row a room name means: the one-to-one chat first, then a group chat with exactly that
 # title, then a friend. $null when nothing fits or several rows fit equally.
 $exact=@($rows | Where-Object {$_.exact})
 if($selfOnly){$exact=@($exact | Where-Object {$_.kind -ceq '나와의 채팅'})}
 $direct=@($exact | Where-Object {$_.type -eq 'chat' -and $null -eq $_.members})
 if($direct.Count){if($direct.Count -eq 1){return $direct[0]};return $null}
 $groups=@($exact | Where-Object {$_.type -eq 'chat' -and $null -ne $_.members})
 if($groups.Count){if($groups.Count -eq 1){return $groups[0]};return $null}
 $friends=@($exact | Where-Object {$_.type -eq 'friend'})
 if($friends.Count -eq 1){return $friends[0]}
 $null
}
function RunRequest($request) {
 $script:dispatched=$false
 $script:failure=$null
 $script:mainMissing=$false
 $script:roomHwnd=$null
 $script:targetHwnd=$null
 # The window the user is in now: KakaoTalk windows that jump in front during the request are
 # sent behind it again when the request ends.
 $previousWindow=[KakaoInput]::GetForegroundWindow()
 try {
 if($request.action -in 'send','copy','image','file','mention','download','open','legacy_open_result','legacy_select_mention','legacy_image_confirm','legacy_photo_ocr_confirm','legacy_send_button'){
  InitializeInput
  $null=[KakaoInput]::SetThreadDpiAwarenessContext([IntPtr](-4))
  $previousWindow=[KakaoInput]::GetForegroundWindow()
  $script:lastInput=[KakaoInput]::InputTick()
 }
 # These work with window messages alone, so a KakaoTalk window that comes forward is sent straight
 # back behind the program the user is in (see KakaoMsg.Guard).
 if('KakaoMsg' -as [type]){
  [void][KakaoMsg]::Unguard()
  if(-not $request.focus -and ($request.action -in 'open','send','mention','download','search','read','chats','friends','close' -or
     ($request.qt -and $request.action -in 'file','participants'))){
   [KakaoMsg]::Guard($previousWindow,[int]$request.process_id)
  }
 }
 $result = switch ($request.action) {
  'legacy_send_button' {
   $w=FileRoom
   if((OwnedPopup) -or -not $w.Current.IsEnabled){throw 'Room has an open dialog'}
   AssertRoomReady $w
   $button=SendButton $w
   $draft=$request.text.Replace("`r`n","`n").Replace("`n","`r`n")
   if(-not [KakaoInput]::FilenameEquals([IntPtr]$request.edit_hwnd,$draft)){throw 'Draft changed'}
   $null=FileRoom
   $script:dispatched=$true
   Invoke $button
   @{submitted=$true}
  }
  'legacy_ocr' {LegacyOcrLines}
  'legacy_chat_list_ocr' {LegacyChatListOcr}
  'legacy_open_result' {LegacyOpenResult}
  'legacy_select_mention' {LegacyMention}
  'legacy_image_confirm' {
   $w=FileRoom
   $preview=WaitFor {OwnedPopup} 350
   if(-not $preview){
    InitializeForms
    if(-not [System.Windows.Forms.Clipboard]::ContainsImage()){throw 'Clipboard image unavailable for paste'}
    Front $w
    $edits=@(Children $w | Where-Object {$_.Current.ClassName -eq 'RICHEDIT50W' -and -not $_.Current.IsOffscreen -and $_.Current.IsEnabled})
    if($edits.Count -ge 1){try {$edits[0].SetFocus()} catch {}}
    $script:dispatched=$true
    Ctrl 86
    $preview=WaitFor {OwnedPopup} 2200
   }
   if(-not $preview){throw 'Cannot verify photo preview in the exact room'}
   try {
    $script:dispatched=$true
    LegacyImageConfirm
   } catch {
    if(ConfirmLegacyAttachmentPopup $preview 'photo'){
     @{sent=$true;confirmation='verified_photo_preview_closed'}
    } else {
     throw
    }
   }
  }
  'legacy_photo_ocr_confirm' {
   $null=FileRoom
   $preview=WaitFor {OwnedPopup} 2500
   if(-not $preview){throw 'Cannot verify photo preview in the exact room'}
   if(-not (ConfirmLegacyAttachmentPopup $preview 'photo')){
    throw 'Photo send unconfirmed'
   }
   @{sent=$true;confirmation='verified_photo_preview_closed'}
  }
  'file' {SendFile}
  'health' { $w=Main; @{running=$true;hwnd=$w.Current.NativeWindowHandle;pid=$request.process_id;locked=[bool](LockScreen $w)} }
  'unlock' { Unlock (Main) ([string]$request.code) }
  'drafts' { Drafts }
  'unread' { Unread ([bool]$request.select) }
  'room_check' {
   # Which parts of an open room can be found. Nothing is pressed or typed.
   $w=ReadyRoom $request.room
   @{message_box=(@([KakaoUia]::FindByClassPrefix($w,'TextObjectTextArea')).Count -eq 1)
     file_button=(@(FileButtons $w).Count -eq 1)
     rows=@(ChatItems $w).Count}
  }
  'rooms' {
   if('KakaoUia' -as [type]){
    @{rooms=@([KakaoUia]::GetRooms([int]$request.process_id) | ForEach-Object {@{title=$_.Title;hwnd=$_.Hwnd}})}
   } else {
    @{rooms=@(Windows | Where-Object {$_.Current.ClassName -match 'ChatWindow'} | ForEach-Object {@{title=$_.Current.Name;hwnd=$_.Current.NativeWindowHandle}})}
   }
  }
  'chats' {
   $w=Main
   $list=FullList $w @('채팅','Chats') 'ChatRoomList'
   $limit=if($request.limit){[int]$request.limit}else{100000}
   $walk=CollectMainList $w $list @('ChatRoomItemDelegate') $limit 150000
   @{chats=@($walk.entries | ForEach-Object {$_.name});head=@($walk.head);complete=$walk.complete;pages=$walk.pages;returns=$walk.returns;elapsed_ms=$walk.elapsed_ms}
  }
  'friends' {
   $w=Main
   $list=FullList $w @('친구','Friends') 'ContactList'
   $limit=if($request.limit){[int]$request.limit}else{100000}
   $walk=CollectMainList $w $list @('ContactFriendDelegate','ContactMeDelegate') $limit 150000
   @{friends=@($walk.entries);complete=$walk.complete;pages=$walk.pages;returns=$walk.returns;elapsed_ms=$walk.elapsed_ms}
  }
  'search' {
   $w=Main; ChatTab $w
   $panelWasOpen=[bool](SearchField $w $false)
   $field=SearchField $w $true
   if(-not $field){throw 'Search input not found'}
   $value=Value $field;$previous=[string]$value.Current.Value
   try {
    if($previous -cne $request.query){EnterDraft $field $request.query}
    Start-Sleep -Milliseconds 250
    $list=@(Children $w | Where-Object {$_.Current.ControlType -eq [System.Windows.Automation.ControlType]::List -and -not $_.Current.IsOffscreen}) | Select-Object -First 1
    $rows=if($list){ListCaptureStable $list 1200}else{@()}
    $section=$null
    $results=@(foreach($row in $rows){if($row.header){$section=$row.name}else{@{name=$row.name;kind=$row.cls;section=$section}}})
    @{results=$results}
   } finally {
    if($previous -cne $request.query){try{EnterDraft $field $previous}catch{}}
    if(-not $panelWasOpen){try{CloseSearch $w $false}catch{}}
   }
  }
  'participants' {
   $w=if($request.qt){ReadyRoom $request.room}else{FileRoom}
   $names=@()
   $popup=OwnedPopup
   if($popup){$names=@([KakaoUia]::FindParticipantNames($popup,$false))}
   if(-not $names.Count -and $request.qt){$names=@([KakaoUia]::FindParticipantNames($w,$true))}
   if(-not $request.qt -and -not $names.Count){
    if($popup){
     $phwnd=[IntPtr]$popup.Current.NativeWindowHandle
     $ocrText=''
     if($phwnd -ne [IntPtr]::Zero){
      try {$ocrText=(@(CaptureControlLines $phwnd $phwnd $request.process_id 1) | ForEach-Object {$_.text}) -join ' / '} catch {}
     }
     throw "Room has an open dialog (hwnd=$phwnd class=$($popup.Current.ClassName) name='$($popup.Current.Name)' text='$ocrText'); close it first"
    }
    throw 'Legacy drawer exposes no UIA participants'
   }
   $wasOpen=$names.Count -gt 0
   $drawerBtn=$null
   $openedPopup=$null
   if(-not $wasOpen){
    $drawerBtn=[KakaoUia]::FindDrawerButton($w)
    if(-not $drawerBtn){throw 'Participant drawer or button not found in target room'}
    $pressedAt=[Diagnostics.Stopwatch]::StartNew()
    $readNames={
     $openedPopup=OwnedPopup
     $found=@()
     if($openedPopup){$found=@([KakaoUia]::FindParticipantNames($openedPopup,$false))}
     # A posted click returns before the member window is up, and its names can already be read
     # through the room by then: wait for the window itself, or it would be left open.
     if(-not $found.Count -and ($openedPopup -or $pressedAt.ElapsedMilliseconds -ge 700)){$found=@([KakaoUia]::FindParticipantNames($w,$true))}
     if($found.Count){@{popup=$openedPopup;names=$found}}
    }
    $menusBefore=@([KakaoMsg]::MenuWindows([int]$request.process_id))
    $newMenus={@([KakaoMsg]::MenuWindows([int]$request.process_id) | Where-Object {$_ -notin $menusBefore})}
    $noList=$false
    $shown=$null
    if(Press $drawerBtn){
     $shown=@(WaitFor {$seen=& $readNames;if($seen){$seen}elseif(-not (OwnedPopup) -and @(& $newMenus).Count){@{menu=$true}}} 1500)[0]
     if($shown -and $shown.menu){
      # A room with no member list (the chat with yourself): the button opens a menu instead.
      foreach($menu in @(& $newMenus)){[void][KakaoMsg]::Close([IntPtr]$menu)}
      $null=WaitFor {if(-not @(& $newMenus).Count){$true}} 800
      $noList=$true;$shown=$null
     }
    }
    if(-not $shown -and -not $noList){
     $invoked=TryInvoke $drawerBtn
     if(-not $invoked){
      $tog=$null
      if($drawerBtn.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern,[ref]$tog)){
       $tog.Toggle()
       $invoked=$true
      }
     }
     if(-not $invoked){throw 'Could not open participant drawer'}
     $pressedAt.Restart()
     $shown=@(WaitFor $readNames 1500)[0]
    }
    if($shown){$openedPopup=$shown.popup;$names=@($shown.names)}else{$openedPopup=OwnedPopup}
   }
   # The member window shows a few rows at a time; walk it to the end before it is closed.
   $memberWindow=if($openedPopup){$openedPopup}else{$popup}
   if($request.qt -and $memberWindow -and $names.Count){
    $walked=@(AllMembers $memberWindow)
    if($walked.Count -gt $names.Count){$names=$walked}
   }
   if(-not $wasOpen){
    if($openedPopup){
     $winPat=$null
     if($openedPopup.TryGetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern,[ref]$winPat)){
      try {$winPat.Close()} catch {}
      # The next call on this room must not meet the member window still on its way out.
      $null=WaitFor {if(-not (OwnedPopup)){$true}} 1000
     }
    } elseif($drawerBtn -and -not $noList) {
     if(-not (Press $drawerBtn)){
      $tog=$null
      if($drawerBtn.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern,[ref]$tog)){
       try {$tog.Toggle()} catch {}
      } else {
       $null=TryInvoke $drawerBtn
      }
     }
    }
   }
   $participants=@($names | ForEach-Object {
    $raw=$_
    if($raw -match '^(나|방장|부방장|Me|Owner|Admin), (.+)$'){
     @{name=$Matches[2];raw_label=$raw;role=$Matches[1]}
    } else {
     @{name=$raw;raw_label=$raw;role=$null}
    }
   })
   $expected=$null
   $countButton=@([KakaoUia]::FindByClassPrefix($w,'AbstractButton') | Where-Object {$_.Current.Name -match '^(?:참여자|Participants?) (\d[\d,]*)'}) | Select-Object -First 1
   if($countButton -and $countButton.Current.Name -match '(\d[\d,]*)'){$expected=[int]($Matches[1] -replace ',','')}
   @{room_name=$w.Current.Name;participants=$participants;count=$participants.Count;expected=$expected}
  }
  'close' {
   $w=Room $request.room
   AssertRoomReady $w
   $hwnd=$w.Current.NativeWindowHandle
   $winPattern=$w.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern)
   $winPattern.Close()
   $closed=$false
   $deadline=[DateTime]::UtcNow.AddMilliseconds(2000)
   while([DateTime]::UtcNow -lt $deadline){
    if(@(Windows | Where-Object {$_.Current.NativeWindowHandle -eq $hwnd}).Count -eq 0){$closed=$true;break}
    Start-Sleep -Milliseconds 50
   }
   if(-not $closed){throw 'Target room window did not close'}
   @{closed=$true;hwnd=$hwnd;room_name=$request.room}
  }
  'open' {
   $existing=@(if('KakaoUia' -as [type]){[KakaoUia]::FindChatWindows([int]$request.process_id,$request.room)}else{Windows | Where-Object {$_.Current.ClassName -match 'ChatWindow' -and $_.Current.Name -ceq $request.room}})
   if($existing.Count -eq 1 -and -not $request.self_only){@{hwnd=$existing[0].Current.NativeWindowHandle}; break}
   if($existing.Count -gt 1){throw 'Multiple open rooms have this name'}
   $w=Main; ChatTab $w
   $panelWasOpen=[bool](SearchField $w $false)
   $field=if('KakaoUia' -as [type]){[KakaoUia]::FindByClassPrefix($w,'TextField') | Select-Object -First 1}else{Children $w | Where-Object {$_.Current.ClassName -like 'TextField*'} | Select-Object -First 1}
   if(-not $field){
    $button=SearchButton $w
    $lookup={if('KakaoUia' -as [type]){[KakaoUia]::FindByClassPrefix($w,'TextField') | Select-Object -First 1}else{Children $w | Where-Object {$_.Current.ClassName -like 'TextField*'} | Select-Object -First 1}}
    if(Press $button){$field=WaitFor $lookup 1000}
    if(-not $field -and (TryInvoke $button)){$field=WaitFor $lookup 1000}
    if(-not $field){
     Front $w
     if(-not (& $lookup)){Click $button}
     $field=WaitFor $lookup 3000
    }
   }
   if(-not $field){throw 'Search input not found'}
   $field=@($field)[0]
   $searchValue=Value $field
   $previousQuery=$searchValue.Current.Value
   if($null -eq $previousQuery){$previousQuery=''}
   try {
    if($previousQuery -cne $request.room){EnterDraft $field $request.room}
    # Results arrive in parts, so a row is chosen only from a list that read the same twice.
    $script:pickSeen=$null
    $pick={
     $rows=@(RoomSearchRows $w $request.room)
     $signature=(@($rows | ForEach-Object {$_.type+'|'+$_.label}) -join "`n")
     $settled=$signature -ceq $script:pickSeen
     $script:pickSeen=$signature
     if($settled){$row=PickRoomRow $rows ([bool]$request.self_only);if($row){$row.element}}
    }
    $matches=@(WaitFor $pick 1800)
    if($matches.Count -ne 1){
     $rows=@(RoomSearchRows $w $request.room)
     $exact=@($rows | Where-Object {$_.exact})
     $several=$exact.Count -gt 1
     $script:failure=@{
      code=$(if($several){'room_ambiguous'}else{'room_not_found'})
      candidates=@($(if($several){$exact}else{$rows}) | Select-Object -First 8 | ForEach-Object {@{type=$_.type;title=$_.title;kind=$_.kind;member_count=$_.members}})
     }
     if($several){throw "Several chat rooms are named '$($request.room)'; open the one you mean in KakaoTalk first"}
     throw "No chat room or friend named '$($request.room)'; candidates lists the similar names found"
    }
    $lookup={if('KakaoUia' -as [type]){[KakaoUia]::FindChatWindows([int]$request.process_id,$request.room)}else{Windows | Where-Object {$_.Current.ClassName -match 'ChatWindow' -and $_.Current.Name -ceq $request.room}}}
    $opened=& $lookup
    if(-not $opened){$opened=OpenRowByMessage $w $pick $lookup}
    if(-not $opened){
     $matches=@(WaitFor $pick 600)
     if($matches.Count -eq 1 -and (TryInvoke $matches[0])){$opened=WaitFor $lookup 1000}
    }
    if(-not $opened){
     Front $w
     if(-not (& $lookup)){
      $matches=@(WaitFor $pick 600)
      if($searchValue.Current.Value -cne $request.room -or $matches.Count -ne 1){throw 'Room search result changed'}
      $item=$matches[0]; $rect=$item.Current.BoundingRectangle
      $x=[int]($rect.Left+$rect.Width/2); $y=[int]($rect.Top+$rect.Height/2)
      AssertHit $item $x $y
      Click $item $true
     }
     $opened=WaitFor $lookup 3000
    }
   } finally {
    if($previousQuery -cne $request.room -and $searchValue.Current.Value -ceq $request.room){try{EnterDraft $field $previousQuery}catch{}}
    if(-not $panelWasOpen){try{CloseSearch $w $false}catch{}}
   }
   $opened=Room $request.room
   # Give the new room a moment to show its input box and messages before the keyboard goes back
   # to the program the user was in (a room with no messages yet uses the whole wait).
   $null=WaitFor {
    if(@([KakaoUia]::FindByClassPrefix($opened,'TextObjectTextArea')).Count){
     $shown=@(ChatItems $opened)
     if($shown.Count -and @(Messages $shown).Count){$true}
    }
   } 1500
   @{hwnd=$opened.Current.NativeWindowHandle}
  }
  'image' {
   $w=Room $request.room; Front $w; $i=InputBox $w
   AssertDraft $i ''
   if([KakaoUia]::FindByClassPrefix($w,'ClipboardImageWindow').Count){throw 'An image preview is already open'}
   $i.SetFocus()
   if(-not [System.Windows.Automation.Automation]::Compare($i,[System.Windows.Automation.AutomationElement]::FocusedElement)){throw 'Chat input lost focus'}
   if([KakaoInput]::GetClipboardSequenceNumber() -ne $request.sequence){throw 'Clipboard image changed'}
   $null=Room $request.room
   $script:dispatched=$true
   Ctrl 86
   $dialogs=@(WaitFor {[KakaoUia]::FindByClassPrefix($w,'ClipboardImageWindow')} 1500)
   if($dialogs.Count -ne 1){throw 'Unique image preview not found in target room'}
   $button=SendButton $dialogs[0]
   $null=Room $request.room
   $script:dispatched=$true
   Invoke $button
   $deadline=[DateTime]::UtcNow.AddMilliseconds(1500)
   while([KakaoUia]::FindByClassPrefix($w,'ClipboardImageWindow').Count -gt 0 -and [DateTime]::UtcNow -lt $deadline){Start-Sleep -Milliseconds 50}
   if([KakaoUia]::FindByClassPrefix($w,'ClipboardImageWindow').Count){throw 'Image send outcome uncertain; do not retry automatically'}
   @{sent=$true}
  }
  'download' {
   $w=ReadyRoom $request.room
   $null=WaitFor {if(@(ChatItems $w).Count){$true}} 1200
   SaveMedia $w $request
  }
  'mention' {
   $w=ReadyRoom $request.room; $i=InputBox $w; $v=Value $i
   AssertRoomReady $w
   if($v.Current.Value){throw 'Chat has an existing draft'}
   $prefix='@'+$request.mention+' '
   try {
    # With window messages when KakaoTalk takes them: the room stays behind the program in use.
    # Otherwise the room comes to the front and the real keyboard picks the member.
    if(-not (PostedMention $w $i $request.mention)){
     Front $w
     ActivateMention $i
     $list=MentionList $w
     $candidates=@(if($list){Children $list | Where-Object {(MentionName $_.Current.Name) -ceq $request.mention}})
     if($candidates.Count -ne 1){MentionMiss $candidates.Count}
     Click $candidates[0]
     Key 9
     Start-Sleep -Milliseconds 250
     $w=Room $request.room; $i=InputBox $w
     if((MentionList $w) -or (Value $i).Current.Value -cne $prefix){throw 'Selected mention token could not be verified'}
    }
    # Text with an emoji or '@' cannot be typed: it is pasted, which needs the room in front.
    if(-not (TypeAfter $i $request.text)){Front $w; PasteText $i $request.text}
    if(Children $w | Where-Object {$_.Current.ClassName -like 'ClipboardImageWindow*'}){throw 'Image preview is open in target room'}
    AssertRoomReady $w
    $button=SendButton $w
    AssertDraft $i ($prefix+$request.text)
   } catch {
    # Nothing was sent: take out what was typed, so that the next send does not meet a draft.
    try {[void](TypeInto (InputBox (Room $request.room)) '')} catch {}
    throw
   }
   if($request.preview){@{ready=$true};break}
   $null=Room $request.room
   $script:dispatched=$true
   PressOrInvoke $button
   $null=WaitFor {if(-not (Value (InputBox $w)).Current.Value){$true}} 1500
   if((Value (InputBox $w)).Current.Value){throw 'Mention send outcome uncertain; do not retry automatically'}
   @{sent=$true}
  }
  'read' {
   $w=ReadyRoom $request.room
   $items=@(RoomItems $w)
   $messages=@(Messages $items)
   if(-not $messages.Count){
    # Messages arrive a little after the input box; an empty room uses the whole wait.
    $null=WaitFor {$shown=@(ChatItems $w);if($shown.Count -and @(Messages $shown).Count){$true}} 1200
    $items=@(RoomItems $w);$messages=@(Messages $items)
   }
   $scroll=MessageListScroll $w $items
   $scrollPages=if($request.scroll_pages){[int]$request.scroll_pages}else{0}
   $want=if($request.min_messages){[int]$request.min_messages}else{0}
   $until=[string]$request.until_date
   $short=$want -gt $messages.Count -or ($want -gt 0 -and $messages.Count -and -not $messages[$messages.Count-[Math]::Min($want,$messages.Count)].date)
   if($until -and -not (@($messages | Where-Object {$_.date -and (DateIso $_.date) -le $until}).Count)){$short=$true}
   if($items.Count -and ($scrollPages -gt 0 -or $short) -and (-not $scroll -or $scroll.Current.VerticallyScrollable)){
    $messages=@(ReadOlder $w $items $scroll $scrollPages $want $until)
   }
   $atEnd=if($scroll){(-not $scroll.Current.VerticallyScrollable -or $scroll.Current.VerticalScrollPercent -ge 99.9)}else{$null}
   $unknown=@('member_count')
   if($messages | Where-Object {-not $_.sender}){$unknown+='sender'}
   if($messages | Where-Object {-not $_.date}){$unknown+='date'}
   @{room_name=$w.Current.Name;hwnd=$w.Current.NativeWindowHandle;process_id=$request.process_id;member_count=$null;messages=$messages;dates=@();partial=$true;read_method='uia';unknown_fields=$unknown;at_end=$atEnd}
  }
  'copy' {
   $w=ReadyRoom $request.room; Front $w
   $items=@(ChatItems $w)
   if(-not $items.Count){@{raw_text=''};break}
   $message=$items | Where-Object {(VisibleCenter $w $_) -and $_.Current.Name -notmatch '^날짜 ' -and $_.Current.Name -notmatch '^(?:Date )?(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,\s+[A-Za-z]+\s+\d{1,2},\s+\d{4}$'} | Select-Object -Last 1
   if(-not $message){throw 'No visible message to copy'}
   $focused=$false
   if($message.Current.IsKeyboardFocusable){
    try {
     $message.SetFocus()
     $focused=[System.Windows.Automation.Automation]::Compare($message,[System.Windows.Automation.AutomationElement]::FocusedElement)
    } catch {$focused=$false}
   }
   if(-not $focused){Click $message}
   InitializeForms
   Ctrl 65; Start-Sleep -Milliseconds 100
   $sequence=[KakaoInput]::GetClipboardSequenceNumber()
   Ctrl 67; Start-Sleep -Milliseconds 200
   $copied=[KakaoInput]::GetClipboardSequenceNumber()
   if($copied -eq $sequence -or [KakaoInput]::ClipboardOwnerPid() -ne $request.process_id){throw 'KakaoTalk did not copy a new transcript'}
   $text=[System.Windows.Forms.Clipboard]::GetText()
   if(-not $text){throw 'Message copy returned an empty clipboard'}
   if([KakaoInput]::GetClipboardSequenceNumber() -ne $copied){throw 'Clipboard changed during transcript copy'}
   @{raw_text=$text;before_copy=$sequence;after_copy=$copied}
  }
  'send' {
   $w=ReadyRoom $request.room; $i=InputBox $w; $v=Value $i
   AssertRoomReady $w
   if($v.Current.Value){throw 'Chat has an existing draft'}
   $beforeMsgs=@()
   $beforeAtEnd=$null
   if($request.verify_bubble){
    $snapItems=@(ChatItems $w)
    $beforeAtEnd=MessageListAtEnd $w $snapItems
    if($beforeAtEnd -eq $false){
     $scroll=MessageListScroll $w $snapItems
     if($scroll){
      try {$scroll.SetScrollPercent(-1,100); Start-Sleep -Milliseconds 80} catch {}
      $snapItems=@(ChatItems $w)
      $beforeAtEnd=MessageListAtEnd $w $snapItems
     }
    }
    if($snapItems.Count){$beforeMsgs=@(Messages $snapItems)}
   }
   EnterDraft $i $request.text
   if(([KakaoUia]::FindByClassPrefix($w,'ClipboardImageWindow')).Count){throw 'Image preview is open in target room'}
   AssertRoomReady $w
   $deadline=[DateTime]::UtcNow.AddMilliseconds(400)
   $button=$null
   while($true){
    $buttons=@([KakaoUia]::FindSendButtons($w))
    if($buttons.Count -eq 1){$button=$buttons[0];break}
    if($buttons.Count -gt 1 -or [DateTime]::UtcNow -ge $deadline){throw 'Unique enabled send button not found'}
    Start-Sleep -Milliseconds 40
   }
   AssertDraft $i $request.text
   $null=Room $request.room
   $script:dispatched=$true
   PressOrInvoke $button
   $deadline=[DateTime]::UtcNow.AddMilliseconds(1500)
   $cleared=$false
   while($true){
    $curVal=$null
    try {$curVal=(Value $i).Current.Value} catch {$curVal=(Value (InputBox $w)).Current.Value}
    if([string]::IsNullOrEmpty($curVal)){$cleared=$true;break}
    if([DateTime]::UtcNow -ge $deadline){break}
    Start-Sleep -Milliseconds 40
   }
   if(-not $cleared){throw 'Send outcome uncertain; do not retry automatically'}
   if($request.verify_bubble -and $beforeAtEnd -ne $false){
    $expectedText=$request.text.Replace("`r`n","`n").Replace("`r","`n")
    $bubbleDeadline=[DateTime]::UtcNow.AddMilliseconds(1000)
    $matchedBubble=$null
    while($true){
     $curItems=@(ChatItems $w)
     $curAtEnd=MessageListAtEnd $w $curItems
     if($curAtEnd -ne $false -and $curItems.Count){
      $afterMsgs=@(Messages $curItems)
      $matchedBubble=FindNewOutgoingBubble $beforeMsgs $afterMsgs $expectedText
      if($matchedBubble){break}
     }
     if([DateTime]::UtcNow -ge $bubbleDeadline){break}
     Start-Sleep -Milliseconds 40
    }
    if($matchedBubble){@{sent=$true;confirmation='new_room_bubble'};break}
   }
   $sendResult=@{sent=$true;confirmation='draft_cleared'}
   if($request.verify_bubble -and $beforeAtEnd -eq $false){$sendResult.at_end=$false}
   $sendResult
  }
  default {throw "Unknown action $($request.action)"}
 }
 @{success=$true;data=$result} | ConvertTo-Json -Depth 32 -Compress
} catch {
 $message=$_.Exception.Message
 $locked=LockFailure
 if($locked){$message=$locked.error}
 $code=if($script:dispatched){'send_unconfirmed'}
       elseif($locked){$locked.code}
       else{CodeOf $message}
 $failure=@{success=$false;error=$message;before_send=(-not $script:dispatched);code=$code}
 # An action that knows more than its message says (the exact code, the similar room names) adds it here.
 if($script:failure -and -not $script:dispatched){foreach($key in $script:failure.Keys){$failure[$key]=$script:failure[$key]}}
 $failure | ConvertTo-Json -Depth 6 -Compress
} finally {
 if($request.action -in 'open','send','file','download','participants','search','read','chats','friends','mention','copy','close' -and
    -not $request.focus -and ('KakaoMsg' -as [type])){
  # The guard followed the user if they changed programs during the request.
  $followed=[KakaoMsg]::Unguard()
  if($followed -ne [IntPtr]::Zero){$previousWindow=$followed}
  try {[void][KakaoMsg]::GiveBack($previousWindow,[int]$request.process_id)} catch {}
 } elseif('KakaoMsg' -as [type]){[void][KakaoMsg]::Unguard()}
 if($request.action -in 'copy','image','file','mention','download' -and $script:targetHwnd -and
     $previousWindow -ne [IntPtr]::Zero -and [KakaoInput]::InputTick() -eq $script:lastInput){
  $current=[KakaoInput]::GetForegroundWindow()
  if($current -eq [IntPtr]$script:roomHwnd -and $current -ne $previousWindow){
   [void][KakaoInput]::SetForegroundWindow($previousWindow)
  }
 }
}
}
InitializeInput
InitializeUia
InitializeForms
InitializeMsg
$null=[KakaoInput]::SetThreadDpiAwarenessContext([IntPtr](-4))
while($null -ne ($line=[Console]::ReadLine())){
 try {
  $json=RunRequest (ConvertFrom-Json -InputObject $line)
  [Console]::WriteLine($json)
 } catch {
  [Console]::WriteLine((@{success=$false;error=$_.Exception.Message} | ConvertTo-Json -Compress))
 }
}
