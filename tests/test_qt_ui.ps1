# Exercise the shipped mention action with an in-memory chat and no desktop APIs.
$ErrorActionPreference = 'Stop'
$tokens = $null
$errors = $null
$source = Get-Content 'src/kakao_mcp/qt_uia.ps1' -Raw -Encoding UTF8
$ast = [Management.Automation.Language.Parser]::ParseInput($source,[ref]$tokens,[ref]$errors)
if($errors){throw ($errors -join ', ')}
$switch = $ast.Find({param($node) $node -is [Management.Automation.Language.SwitchStatementAst]},$true)
$clause = $switch.Clauses | Where-Object {$_.Item1.Value -eq 'mention'}
$body = $clause.Item2.Extent.Text
# Reject new dependencies before executing the clause in this harness.
$allowed = 'Room','ReadyRoom','Front','InputBox','Value','ActivateMention','Children','Where-Object',
           'Select-Object','Click','Key','Start-Sleep','PasteText','SendButton','AssertDraft','AssertRoomReady',
           'PressOrInvoke','PostedMention','TypeAfter','TypeInto','WaitFor','MentionList','MentionName','MentionMiss'
foreach($command in $clause.Item2.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
 if($command.GetCommandName() -notin $allowed){throw "Unmocked command: $command"}
}
foreach($member in $clause.Item2.FindAll({param($n) $n -is [Management.Automation.Language.InvokeMemberExpressionAst]},$true)){
 throw "Unmocked method: $member"
}
$action = [scriptblock]::Create("switch ('mention') { 'mention' $body }")
foreach($fnName in 'MentionName','MentionMiss'){
 $fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $fnName}.GetNewClosure(),$true)
 if(-not $fnAst){throw "Missing function: $fnName"}
 . ([scriptblock]::Create($fnAst.Extent.Text))
}
function Room($name){if($name -cne 'fixture'){throw 'Wrong room'}; 'fixture'}
function ReadyRoom($name){Room $name}
function AssertRoomReady($w){if($w -ne 'fixture'){throw 'Wrong room'}}
function Front($w){if($w -cne 'fixture'){throw 'Wrong foreground'}; $script:fronts++}
function InputBox($w){'input'}
function Value($i){@{Current=@{Value=$script:draft}}}
function MentionList($w){if($script:popup){@{Current=@{ClassName='MentionSuggestionListView'}}}}
# The real keyboard and the clipboard are only for a room that was brought to the front.
function ActivateMention($i){if(-not $script:fronts){throw 'Real keys without the room in front'}; $script:popup=$true; $script:draft='@'}
function Children($w){
 if($w.Current.ClassName -eq 'MentionSuggestionListView'){
  foreach($name in $script:candidates){@{Current=@{Name=$name}}}
 }
}
function Click($candidate){$script:clicked=$candidate.Current.Name}
function Key($code){
 if($code -ne 9 -or -not $script:clicked){throw 'Unexpected key'}
 $script:draft=$script:token
 $script:popup=$false
}
function Start-Sleep{}
function WaitFor($lookup,$milliseconds){& $lookup}
function PasteText($i,$text){
 if(-not $script:fronts){throw 'Clipboard without the room in front'}
 $script:pastes++; $script:draft+=$text; if($script:changed){$script:draft+='x'}
}
# The way with window messages: $true = it put the token in, $false = KakaoTalk did not take it.
function PostedMention($w,$i,$name){
 if($script:posted -is [string]){$script:draft='@';throw 'Expected one exact mention candidate; found 0'}
 if($script:posted){$script:draft='@'+$name+' ';return $true}
 $false
}
function TypeAfter($i,$text){
 if(-not $script:typeable){return $false}
 $script:draft+=$text; if($script:changed){$script:draft+='x'}
 $true
}
function TypeInto($i,$text){if($text -cne ''){throw 'Unexpected typing'}; $script:erased++; $script:draft=''; $true}
function SendButton($w){'fixture button'}
function AssertDraft($i,$expected){if($script:draft -cne $expected){throw 'Chat draft changed'}}
function PressOrInvoke($button){
 if($button -cne 'fixture button'){throw 'Wrong button'}
 $script:presses++
 $script:draft=''
}
function Test-Mention($case){
 $script:candidates=@($case.names); $script:token=[string]$case.token; $script:draft=[string]$case.draft
 $script:posted=$case.posted; $script:typeable=[bool]$case.typeable; $script:changed=[bool]$case.changed
 $script:popup=$false; $script:presses=0; $script:clicked=''; $script:fronts=0; $script:pastes=0; $script:erased=0
 $script:failure=$null
 $request=@{room='fixture';mention='Lee';text='sample';preview=[bool]$case.preview}
 $failure=''; $result=$null
 try {$result=& $action} catch {$failure=$_.Exception.Message}
 $want=@{error='';presses=1;front=$false;pastes=0;erased=0}
 if($case.want){foreach($key in @($case.want.Keys)){$want[$key]=$case.want[$key]}}
 $got="error '$failure' presses $script:presses front $([bool]$script:fronts) pastes $script:pastes erased $script:erased"
 if($failure -notlike $want.error -or $script:presses -ne $want.presses -or [bool]$script:fronts -ne $want.front -or
    $script:pastes -ne $want.pastes -or $script:erased -ne $want.erased){throw "$($case.name): $got"}
 if(-not $failure -and $case.preview -and -not $result.ready){throw "$($case.name): preview missing"}
 if(-not $failure -and -not $case.preview -and -not $result.sent){throw "$($case.name): send acknowledgement missing"}
 if($want.ContainsKey('draft') -and $script:draft -cne $want.draft){throw "$($case.name): the message box holds '$script:draft'"}
 # A member that is not found is not a room that is not found: the failure carries its own code.
 if($want.ContainsKey('code') -and [string]$script:failure.code -cne $want.code){throw "$($case.name): failure code '$($script:failure.code)'"}
}
$mentionCases=@(
 # With window messages: the room is not brought to the front and the clipboard is not used.
 @{name='posted';posted=$true;typeable=$true},
 @{name='posted, preview';posted=$true;typeable=$true;preview=$true;want=@{presses=0;draft='@Lee sample'}},
 @{name='posted, text that cannot be typed';posted=$true;typeable=$false;want=@{front=$true;pastes=1}},
 @{name='posted, no such member';posted='throws';typeable=$true;want=@{error='*exact mention candidate*';presses=0;erased=1;draft=''}},
 @{name='posted, text arrived changed';posted=$true;typeable=$true;changed=$true;want=@{error='*draft changed*';presses=0;erased=1;draft=''}},
 # KakaoTalk did not take the messages: the room comes to the front and the real keys are used, as before.
 @{name='real keys';names='Lee';token='@Lee ';typeable=$true;want=@{front=$true}},
 @{name='real keys, pasted text';names='Lee';token='@Lee ';want=@{front=$true;pastes=1}},
 @{name='real keys, preview';names='Lee';token='@Lee ';preview=$true;want=@{front=$true;pastes=1;presses=0}},
 @{name='real keys, row marked as owner';names='방장, Lee';token='@Lee ';want=@{front=$true;pastes=1}},
 @{name='real keys, two members of that name';names='Lee','Lee';want=@{error='*exact mention candidate*';front=$true;presses=0;erased=1;code='member_ambiguous'}},
 @{name='real keys, only a longer name';names='LeeAnn';want=@{error='*exact mention candidate*';front=$true;presses=0;erased=1;code='member_not_found'}},
 @{name='real keys, another token came';names='Lee';token='@Other ';want=@{error='*token*';front=$true;presses=0;erased=1;draft=''}},
 @{name='real keys, pasted text arrived changed';names='Lee';token='@Lee ';changed=$true;want=@{error='*draft changed*';front=$true;pastes=1;presses=0;erased=1}},
 # A draft the user left is never touched.
 @{name='existing draft';posted=$true;typeable=$true;draft='existing draft';want=@{error='*existing draft*';presses=0;draft='existing draft'}}
)
foreach($case in $mentionCases){Test-Mention $case}
"$($mentionCases.Count) isolated mention scenarios passed"

# The mention put in with window messages, against a simulated room: '@' opens the member list, the name
# typed after it narrows the list, Down moves to the member and Tab takes it.
& {
 $allowedIn=@{
  PostedMention='OwnWindow','Press','Start-Sleep','Value','PostText','WaitFor','MentionList','TypeInto','MentionFilter',
                'MentionRows','Where-Object','MentionName','PostKey','ForEach-Object','MentionMiss'
  MentionRows='Children','Where-Object','Sort-Object'
  TypeAfter='CanType','OwnWindow','Value','PostText','Start-Sleep'
  MentionFilter=@();MentionName=@();MentionMiss=@();CanType=@()
 }
 foreach($fnName in 'MentionName','MentionFilter','MentionMiss','MentionRows','CanType','PostedMention','TypeAfter'){
  $fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $fnName}.GetNewClosure(),$true)
  if(-not $fnAst){throw "Missing function: $fnName"}
  foreach($command in $fnAst.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
   if($command.GetCommandName() -notin $allowedIn[$fnName]){throw "Unexpected command in ${fnName}: $command"}
  }
  . ([scriptblock]::Create($fnAst.Extent.Text))
 }
 $live=New-Object psobject
 $live | Add-Member ScriptProperty Value {$script:box}
 function Value($e){@{Current=$live}}
 function OwnWindow($e){[IntPtr]7}
 function Press($e){$true}
 function Start-Sleep{}
 function WaitFor($lookup,$milliseconds){$found=@(& $lookup); if($found.Count){$found}}
 function Shown {$typed=$script:box.Substring(1); @($script:members | Where-Object {$_.name.StartsWith($typed)})}
 function MentionList($w){if($script:open){'list'}}
 function Children($e){
  # Bottom row first: the order of the rows on the screen is what counts.
  if($e -eq 'list'){$rows=@(Shown); for($n=$rows.Count-1;$n -ge 0;$n--){@{Current=@{Name=$rows[$n].label;BoundingRectangle=@{Top=40*$n}}}}}
 }
 function PostText($hwnd,[string]$text){
  $script:posts+=,$text
  foreach($c in $text.ToCharArray()){
   if($script:drop -and $c -eq $script:drop){continue}
   if($c -eq '@' -and -not $script:box){
    if($script:opensAfter -gt 0){$script:opensAfter--}else{$script:open=$true;$script:cursor=0}
   }
   $script:box+=$(if($c -eq [char]0x2029){"`n"}else{[string]$c})
  }
  $true
 }
 function PostKey($hwnd,[int]$key,[int]$count){
  $script:keys+=,"$key x$count"
  if($key -eq 0x28){$script:cursor+=$count}
  elseif($key -eq 9 -and $script:open -and -not $script:deafTab){
   $rows=@(Shown)
   if($script:cursor -lt $rows.Count){$script:box='@'+$rows[$script:cursor].name+' '}
   $script:open=$false
  }
  $true
 }
 function TypeInto($field,[string]$text){if($text -cne ''){throw 'Unexpected typing'}; $script:erases++; $script:box=''; $script:open=$false; $true}
 function Member([string]$name,[string]$mark){@{name=$name;label=$(if($mark){"$mark, $name"}else{$name})}}
 function Try-Posted($case){
  $script:members=@($case.members); $script:box=''; $script:open=$false; $script:cursor=0
  $script:opensAfter=[int]$case.opensAfter; $script:deafTab=[bool]$case.deafTab; $script:drop=$case.drop
  $script:posts=@(); $script:keys=@(); $script:erases=0; $script:failure=$null
  $failure=''; $done=$null
  try {$done=PostedMention 'room' 'field' $case.mention} catch {$failure=$_.Exception.Message}
  $got="returned '$done' error '$failure' box '$script:box' posts '$($script:posts -join '|')' keys '$($script:keys -join '|')' erases $script:erases"
  foreach($key in @($case.want.Keys)){
   $ok=switch($key){
    'error' {$failure -like $case.want.error}
    'done'  {$failure -eq '' -and $done -eq $case.want.done}
    'box'   {$script:box -ceq $case.want.box}
    'posts' {($script:posts -join '|') -ceq $case.want.posts}
    'taps'  {($script:keys -join '|') -ceq $case.want.taps}   # not "keys": that would hide the table's own Keys
    'erases' {$script:erases -eq $case.want.erases}
    'code'  {[string]$script:failure.code -ceq $case.want.code}
   }
   if(-not $ok){throw "$($case.name): wanted $key '$($case.want[$key])'; $got"}
  }
  if(-not $case.want.ContainsKey('error') -and $failure){throw "$($case.name): $got"}
  if($script:open){throw "$($case.name): the member list was left open"}
 }
 $me=Member 'Kim' '나'
 $postedCases=@(
  @{name='one member of that name';mention='Park';members=$me,(Member 'Lee'),(Member 'Park')
    want=@{done=$true;box='@Park ';posts='@|Park';taps='9 x1';erases=0}},
  @{name='the name is also the start of another';mention='Lee';members=$me,(Member 'LeeAnn'),(Member 'Lee')
    want=@{done=$true;box='@Lee ';taps='40 x1|9 x1'}},
  @{name='myself, marked by KakaoTalk';mention='Kim';members=$me,(Member 'Lee')
    want=@{done=$true;box='@Kim ';taps='9 x1'}},
  @{name='the room owner, marked by KakaoTalk';mention='Lee';members=$me,(Member 'Lee' '방장')
    want=@{done=$true;box='@Lee '}},
  @{name='a name with a blank is typed up to the blank';mention='Kim Lee';members=$me,(Member 'Kimberly'),(Member 'Kim Lee')
    want=@{done=$true;box='@Kim Lee ';posts='@|Kim';taps='40 x2|9 x1'}},
  @{name='a name that cannot be typed is found in the whole list';mention=([char]::ConvertFromUtf32(0x1F600)+'Lee')
    members=$me,(Member 'Lee'),(Member ([char]::ConvertFromUtf32(0x1F600)+'Lee'))
    want=@{done=$true;posts='@';taps='40 x2|9 x1'}},
  @{name='two members of that name';mention='Lee';members=$me,(Member 'Lee'),(Member 'Lee')
    want=@{error='*exact mention candidate; found 2*';box='';erases=1;code='member_ambiguous'}},
  @{name='no such member';mention='Choi';members=$me,(Member 'Lee')
    want=@{error='*exact mention candidate; found 0*';box='';erases=1;code='member_not_found'}},
  @{name='the list opens at the second try';mention='Lee';members=$me,(Member 'Lee');opensAfter=1
    want=@{done=$true;box='@Lee ';posts='@|@|Lee';erases=1}},
  # '@' is in the box and still no list: the real keyboard would not open one either, so the room is
  # not brought to the front for another try.
  @{name='the list never opens';mention='Lee';members=$me,(Member 'Lee');opensAfter=9
    want=@{error='*list did not open*';box='';posts='@|@';erases=2}},
  # The typed '@' does not reach the box: only then is it left to the real keyboard.
  @{name='the box does not take typed characters';mention='Lee';members=$me,(Member 'Lee');drop='@'
    want=@{done=$false;box='';posts='@'}},
  @{name='Tab does not take the member';mention='Lee';members=$me,(Member 'Lee');deafTab=$true
    want=@{error='*token*';box='';erases=1}}
 )
 foreach($case in $postedCases){Try-Posted $case}
 foreach($pair in @(@('Park','Park'),@('Kim Lee','Kim'),@(([char]::ConvertFromUtf32(0x1F600)+'Lee'),''),@('a@b','a'),@('',''))){
  if((MentionFilter $pair[0]) -cne $pair[1]){throw "MentionFilter '$($pair[0])' gave '$(MentionFilter $pair[0])'"}
 }
 if((MentionName '나, Kim') -cne 'Kim' -or (MentionName '부방장, Kim') -cne 'Kim' -or (MentionName 'Kim, Lee') -cne 'Kim, Lee'){throw 'MentionName should take off only the marks KakaoTalk adds'}
 # The message after the token is typed, never set: setting the value would turn the mention into plain text.
 $script:box='@Lee ';$script:posts=@();$script:drop=$null;$script:open=$false
 if(-not (TypeAfter 'field' "hi`nthere") -or $script:box -cne "@Lee hi`nthere"){throw 'Text and a line break should be typed after the token'}
 if(($script:posts -join '|') -cne ('hi'+[char]0x2029+'there')){throw 'A line break is typed as a paragraph separator'}
 $script:box='@Lee ';$script:posts=@()
 foreach($text in 'mail@example.com',('ok '+[char]::ConvertFromUtf32(0x1F600))){
  if((TypeAfter 'field' $text) -or $script:posts.Count -or $script:box -cne '@Lee '){throw 'Text that cannot be typed must be left to the caller, with nothing typed'}
 }
 $script:box='@Lee ';$script:drop=[char]'e';$failure=''
 try {[void](TypeAfter 'field' 'hello')} catch {$failure=$_.Exception.Message}
 if($failure -notlike '*Input verification failed*'){throw "Typed text that did not arrive whole must be an error, got '$failure'"}
 "$($postedCases.Count) posted mention scenarios passed"
}
# Pure helpers of the room, photo and member walks: no window is touched.
foreach($fnName in @('LabelParts','DateIso','DateHeader','MediaLabel','LogShift','LogDays','JoinedRun','RowPoint','ChatRowParts','PickRoomRow')){
 $fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $fnName}.GetNewClosure(),$true)
 if(-not $fnAst){throw "Missing function: $fnName"}
 foreach($command in $fnAst.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
  if($command.GetCommandName() -notin 'Where-Object','Select-Object','ForEach-Object'){throw "Unexpected command in ${fnName}: $command"}
 }
 . ([scriptblock]::Create($fnAst.Extent.Text))
}
$parts=LabelParts '홍길동, 사진, 묶어보내기 27장, 읽지 않음 5, 오후 4:50'
if($parts.time -cne '오후 4:50' -or $parts.unread -ne 5 -or $parts.core -cne '홍길동, 사진, 묶어보내기 27장'){throw 'Row label with an unread count was split wrongly'}
if($null -ne (LabelParts '날짜 2026년 12월 2일 수요일')){throw 'A date row is not a message row'}
if((DateIso '2026년 12월 2일 수요일') -cne '2026-12-02' -or (DateIso 'Wednesday, December 2, 2026') -cne '2026-12-02'){throw 'Date row was not read'}
if((DateHeader '날짜 2026년 12월 2일 수요일') -cne '2026년 12월 2일 수요일' -or $null -ne (DateHeader '홍길동, 안녕, 오후 4:50')){throw 'Date row detection failed'}
$bundle=MediaLabel '홍길동, 사진, 묶어보내기 27장' $true $false $false ''
if($bundle.sender -cne '홍길동' -or $bundle.count -ne 27 -or -not $bundle.known){throw 'Photo bundle label mismatch'}
$mine=MediaLabel '사진' $true $false $false ''
if($null -ne $mine.sender -or $mine.count -ne 1 -or -not $mine.known){throw 'Own photo label mismatch'}
$sent=MediaLabel 'a, b.zip, 유효기간: ~2026.12.24., 용량: 16.86MB' $false $false $true 'a, b.zip'
if($null -ne $sent.sender -or $sent.size -cne '16.86MB' -or -not $sent.known){throw 'Own file label mismatch'}
$got=MediaLabel '홍길동, a, b.zip, 유효기간: ~2026.12.24., 용량: 16.86MB' $false $false $true 'a, b.zip'
if($got.sender -cne '홍길동' -or $got.expires -cne '~2026.12.24.'){throw 'Received file label mismatch'}
# Movement between two looks: the distance most rows agree on; rows with the same label must not mislead it.
$before=@(@{label='a';top=100.0},@{label='same';top=300.0},@{label='same';top=700.0},@{label='b';top=1100.0})
$after=@(@{label='same';top=-390.0},@{label='same';top=10.0},@{label='b';top=410.0},@{label='c';top=800.0})
if((LogShift $before $after -690) -ne -690){throw 'Scroll distance was measured wrongly'}
if($null -ne (LogShift $before @(@{label='z';top=5.0}) -690)){throw 'Looks without a shared row cannot be lined up'}
$twins=@(@{label='same';top=0.0},@{label='same';top=400.0})
if((LogShift $twins @(@{label='same';top=-400.0},@{label='same';top=0.0}) -380) -ne -400){throw 'Equal votes must go to the distance nearest the scroll'}
# Days: rows under a date row take its day; rows above the first one keep the day they had before.
$known=@(@{label='old';top=500.0;day='2026-12-01'})
$rows=@(@{label='old';top=100.0},@{label='next';top=200.0},@{label='날짜';top=300.0;iso='2026-12-02'},@{label='new';top=400.0})
LogDays $rows $known -400 '2026-11-30'
if($rows[0].day -cne '2026-12-01' -or $rows[1].day -cne '2026-12-01' -or $rows[3].day -cne '2026-12-02'){throw 'Day assignment across a date row failed'}
$rows=@(@{label='unseen';top=100.0},@{label='more';top=200.0})
LogDays $rows $known $null '2026-12-01'
if($rows[0].day -cne '2026-12-01' -or $rows[1].day -cne '2026-12-01'){throw 'Rows with no date row must take the carried day'}
# Rows KakaoTalk left over from another scroll position, with a gap before them, are not part of the look.
$spans=@(@{top=-37.0;bottom=234.0},@{top=234.0;bottom=505.0},@{top=505.0;bottom=1150.0},@{top=1949.0;bottom=2193.0})
if(@(JoinedRun $spans 130 1162 $false).Count -ne 3){throw 'A row beyond a gap must not be taken for the next row'}
if(@(JoinedRun @(@{top=-900.0;bottom=-700.0},@{top=100.0;bottom=600.0},@{top=601.0;bottom=1500.0}) 130 1162 $true).Count -ne 2){throw 'A row left far above the view must be dropped'}
if(@(JoinedRun @(@{top=2000.0;bottom=2200.0}) 130 1162 $false).Count -ne 0){throw 'With no row in view there is nothing to read'}
$split=@(JoinedRun @(@{top=100.0;bottom=300.0},@{top=500.0;bottom=900.0}) 130 1162 $true)
if($split.Count -ne 1 -or $split[0].top -ne 500){throw 'With a gap in view, a walk from the bottom keeps the lowest rows'}
# A photo is pressed in its middle, a bundle on its first picture, a video not at all.
$pictureBox=@{Left=100.0;Top=-53.0;Width=360.0;Height=290.0}
$press=RowPoint @{kind='photo';box=$pictureBox}
if($press.x -ne 280 -or $press.y -ne 92){throw 'A photo must be pressed in its middle, not at the edge that shows'}
$press=RowPoint @{kind='bundle';box=@{Left=100.0;Top=400.0;Width=386.0;Height=1367.0}}
if($press.x -ne 164 -or $press.y -ne 430){throw 'A bundle must be pressed on its first picture'}
if($null -ne (RowPoint @{kind='video';box=$pictureBox})){throw 'A video is not pressed'}
# Room names: the one-to-one chat first, then one group with exactly that title, then a friend.
$group=ChatRowParts '그룹채팅, 가, 나, 다, 4명, 마지막 말, 오후 1:00'
if($group.kind -cne '그룹채팅' -or $group.title -cne '가, 나, 다' -or $group.members -ne 4){throw 'Group chat row was split wrongly'}
$direct=ChatRowParts '홍길동, 안녕, 어제'
if($direct.title -cne '홍길동' -or $null -ne $direct.members){throw 'Direct chat row was split wrongly'}
function SearchRow($type,$title,$members,$exact=$true,$kind=$null){@{type=$type;title=$title;members=$members;exact=$exact;kind=$kind;element="$type/$title/$members"}}
$picked=PickRoomRow @((SearchRow 'chat' '홍길동' $null),(SearchRow 'chat' '홍길동' 2),(SearchRow 'chat' '홍길동' 2),(SearchRow 'friend' '홍길동' $null)) $false
if($picked.element -cne 'chat/홍길동/'){throw 'The one-to-one chat must win over groups and the friend row'}
if($null -ne (PickRoomRow @((SearchRow 'chat' '모임' 3),(SearchRow 'chat' '모임' 5)) $false)){throw 'Two groups with one title must not be guessed between'}
if((PickRoomRow @((SearchRow 'chat' '모임, 둘' 3 $false),(SearchRow 'friend' '모임' $null)) $false).type -cne 'friend'){throw 'A friend is opened when no chat has the exact name'}
if($null -ne (PickRoomRow @((SearchRow 'chat' '나' $null)) $true)){throw 'Self-only must not open another chat'}
if((PickRoomRow @((SearchRow 'chat' '나' $null $true '나와의 채팅')) $true).kind -cne '나와의 채팅'){throw 'Self chat was not picked'}
'27 isolated room, label and walk scenarios passed'

# No native window, file picker or button is used in these attachment tests.
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName UIAutomationClient
$definition=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'FileEvidence'},$true)
foreach($command in $definition.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
 if($command.GetCommandName() -notin 'Children','Where-Object'){throw "Unmocked command: $command"}
}
. ([scriptblock]::Create($definition.Extent.Text))
function Children($container){return $container}
$label=@{Current=@{Name='fixture.pdf'}}
$button=@{Current=@{Name='전송';ControlType=[System.Windows.Automation.ControlType]::Button;IsEnabled=$true}}
if(-not (FileEvidence @($label,$button) 'fixture.pdf')){throw 'Expected exact matching attachment'}
if(FileEvidence @($label,$button) 'other.pdf'){throw 'Accepted different file'}
if(FileEvidence @($label,$button,$button) 'fixture.pdf'){throw 'Accepted ambiguous buttons'}
'3 isolated file preview scenarios passed'

# The legacy photo path must not press Enter or accept another popup belonging
# to this room. Exercise the shipped guards without loading its input APIs.
$legacyPhoto=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'LegacyImageConfirm'},$true)
foreach($command in $legacyPhoto.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
 if($command.GetCommandName() -notin 'FileRoom','WaitFor','OwnedPopup','SendButton','Invoke'){throw "Unexpected input command: $command"}
}
. ([scriptblock]::Create($legacyPhoto.Extent.Text))
function WaitFor($lookup,$timeout){& $lookup}
function FileRoom {@{Current=@{IsEnabled=$true}}}
function OwnedPopup {@{Current=@{Name='Other settings';ClassName='Window'}}}
function Invoke {throw 'Invoked an unrelated dialog'}
$failure=''
try {LegacyImageConfirm} catch {$failure=$_.Exception.Message}
if($failure -notlike '*Cannot verify photo preview*'){throw "Wrong popup handling: $failure"}
'Legacy unrelated photo popup rejected'

# Verify UTF-8 BOM on both PowerShell files (required for Korean Windows PS 5.1).
foreach($psPath in @('src/kakao_mcp/qt_uia.ps1','tests/test_qt_ui.ps1')){
 $rawBytes=[IO.File]::ReadAllBytes($psPath)
 if($rawBytes.Length -lt 3 -or $rawBytes[0] -ne 0xEF -or $rawBytes[1] -ne 0xBB -or $rawBytes[2] -ne 0xBF){
  throw "Missing UTF-8 BOM on $psPath"
 }
}
'UTF-8 BOM check passed'

# Verify all expected action clauses exist in RunRequest switch.
$clauseNames=@($switch.Clauses | ForEach-Object {$_.Item1.Value})
foreach($expectedAction in @('chats','friends','search','participants','close','read','send','mention','file','image','copy','download','open','health','rooms','legacy_ocr','legacy_chat_list_ocr','legacy_open_result','legacy_select_mention','legacy_image_confirm','legacy_photo_ocr_confirm','legacy_send_button')){
 if($expectedAction -notin $clauseNames){throw "Missing switch clause: $expectedAction"}
}
'All action switch clauses verified'

# Whole-list walk: a page is used only when it lines up with the page before it.
foreach($fnName in @('ListOverlap','ListWhole')){
 $fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $fnName}.GetNewClosure(),$true)
 if(-not $fnAst){throw "Missing function: $fnName"}
 . ([scriptblock]::Create($fnAst.Extent.Text))
}
function Row($name,$top,[bool]$header=$false){[pscustomobject]@{name=$name;cls='ChatRoomItemDelegate';top=$top;left=0;height=100;header=$header}}
$view=@{Top=100;Bottom=500}
$page=@((Row 'a' 100),(Row 'b' 200),(Row 'same' 300),(Row 'same' 400))
if((ListOverlap $page @((Row 'b' 100),(Row 'same' 200),(Row 'same' 300),(Row 'c' 400))) -ne -100){throw 'Movement must be measured on the lowest unique shared row'}
if($null -ne (ListOverlap $page @((Row 'x' 100),(Row 'same' 200)))){throw 'Pages without a unique shared row must not line up'}
if($null -ne (ListOverlap @((Row 'head' 100 $true)) @((Row 'head' 100 $true)))){throw 'A section header stays put and cannot measure movement'}
if(-not (ListWhole $page $view)){throw 'A contiguous page is whole'}
if(ListWhole @((Row 'a' 100),(Row 'c' 400)) $view){throw 'A hole between rows must be rejected'}
if(ListWhole @((Row 'old' -150),(Row 'a' 100)) $view){throw 'A row left over outside the list must be rejected'}
'6 isolated list walk scenarios passed'

# Isolated Messages tests (Korean 12h, English AM/PM, 24h, English/Korean dates, null filename).
foreach($fnName in @('BubbleParts','LabelParts','DateIso','DateHeader','MediaLabel','RowSender','Messages','MessageKey','MergeScrollPages','FindNewOutgoingBubble','ChatTab','FindOcrRoomMatch','FindLegacyPopupSendCenter')){
 $fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $fnName}.GetNewClosure(),$true)
 if(-not $fnAst){throw "Missing function: $fnName"}
 . ([scriptblock]::Create($fnAst.Extent.Text))
}

function New-MockTextPart([string]$content) {
 $part = New-Object PSCustomObject -Property @{
  Current = @{ClassName='TalkObjectText_QML'}
  _content = $content
 }
 $part | Add-Member -MemberType ScriptMethod -Name GetCurrentPattern -Value {
  param($pattern)
  $text = $this._content
  $range = New-Object PSCustomObject -Property @{_t=$text}
  $range | Add-Member -MemberType ScriptMethod -Name GetText -Value {param($limit) $this._t}
  return @{DocumentRange=$range}
 }
 return $part
}

function New-MockBubble([string]$name, [double]$top, $parts) {
 return @{
  Current = @{Name=$name; BoundingRectangle=@{Top=$top}}
  _parts = @($parts)
 }
}

function Children($container) {
 if($container -is [hashtable] -and $container.ContainsKey('_parts')){return $container._parts}
 if($script:mockTabs){return $script:mockTabs}
 return @()
}

$mockItems=@(
 (New-MockBubble '날짜 2026년 11월 12일 목요일' 10 @()),
 (New-MockBubble '김철수, 안녕 https://example.org, 오전 9:03' 20 @((New-MockTextPart '안녕 https://example.org'))),
 (New-MockBubble '내 메시지, 오후 2:15' 30 @((New-MockTextPart '내 메시지'))),
 (New-MockBubble 'Thursday, February 27, 2025' 40 @()),
 (New-MockBubble 'Alice, hello world, 2:15 PM' 50 @((New-MockTextPart 'hello world'))),
 (New-MockBubble 'good night, 12:01 am' 60 @((New-MockTextPart 'good night'))),
 (New-MockBubble 'Date Friday, February 28, 2025' 70 @()),
 (New-MockBubble 'Bob, meeting note, 14:05' 80 @((New-MockTextPart 'meeting note'))),
 (New-MockBubble 'Alice, 파일, 14:06' 90 @(@{Current=@{ClassName='ChatLogContentFile'}}, @{Current=@{ClassName='EmojiText';Name='report.pdf'}})),
 (New-MockBubble 'Alice, 파일, 14:07' 100 @(@{Current=@{ClassName='ChatLogContentFile'}})),
 (New-MockBubble 'Alice, 사진, 14:08' 110 @(@{Current=@{ClassName='ChatLogContentPhoto'}})),
 (New-MockBubble 'Alice, 동영상, 14:09' 120 @(@{Current=@{ClassName='ChatLogContentVideo'}})),
 (New-MockBubble 'Alice, 사진, 묶어보내기 27장, 읽지 않음 5, 14:10' 130 @(@{Current=@{ClassName='ChatLogContentImages_QMLTYPE_1'}})),
 (New-MockBubble '사진, 14:11' 140 @(@{Current=@{ClassName='ChatLogContentPhoto'}})),
 (New-MockBubble 'Bob, hello, 읽지 않음 3, 14:12' 150 @((New-MockTextPart 'hello'))),
 (New-MockBubble 'a, b.zip, 유효기간: ~2026.12.24., 용량: 1.20MB, 14:13' 160 @(@{Current=@{ClassName='ChatLogContentFile'}}, @{Current=@{ClassName='EmojiText';Name='a, b.zip'}})),
 (New-MockBubble 'Carol, a, b.zip, 유효기간: ~2026.12.24., 용량: 1.20MB, 14:14' 170 @(@{Current=@{ClassName='ChatLogContentFile'}}, @{Current=@{ClassName='EmojiText';Name='a, b.zip'}}))
)
$parsed=@(Messages $mockItems)
if($parsed.Count -ne 14){throw "Expected 14 parsed messages, got $($parsed.Count)"}
if($parsed[0].date -cne '2026년 11월 12일 목요일' -or $parsed[0].sender -cne '김철수' -or $parsed[0].time -cne '오전 9:03' -or $parsed[0].outgoing -ne $false -or $parsed[0].urls[0] -cne 'https://example.org'){throw 'Korean incoming message mismatch'}
if($parsed[1].outgoing -ne $true -or $parsed[1].sender -ne $null -or $parsed[1].time -cne '오후 2:15'){throw 'Korean outgoing message mismatch'}
if($parsed[2].date -cne 'Thursday, February 27, 2025' -or $parsed[2].sender -cne 'Alice' -or $parsed[2].time -cne '2:15 PM'){throw 'English PM message mismatch'}
if($parsed[3].outgoing -ne $true -or $parsed[3].time -cne '12:01 am'){throw 'English AM outgoing mismatch'}
if($parsed[4].date -cne 'Friday, February 28, 2025' -or $parsed[4].sender -cne 'Bob' -or $parsed[4].time -cne '14:05'){throw '24h message mismatch'}
if(-not $parsed[5].is_file -or $parsed[5].text -cne '파일: report.pdf'){throw "File message with name mismatch: $($parsed[5].text)"}
if(-not $parsed[6].is_file -or $parsed[6].text -cne '파일'){throw "File message with null filename mismatch: $($parsed[6].text)"}
if(-not $parsed[7].is_photo -or $parsed[7].text -cne '사진' -or $parsed[7].sender -cne 'Alice' -or $parsed[7].outgoing -ne $false){throw 'Photo message mismatch'}
if(-not $parsed[8].is_video -or $parsed[8].text -cne '동영상'){throw 'Video message mismatch'}
if(-not $parsed[9].is_photo -or $parsed[9].text -cne '사진 27장' -or $parsed[9].photo_count -ne 27 -or $parsed[9].sender -cne 'Alice' -or $parsed[9].unread_count -ne 5){throw 'Photo bundle message mismatch'}
if(-not $parsed[10].is_photo -or $parsed[10].outgoing -ne $true -or $null -ne $parsed[10].sender){throw 'Own photo message mismatch'}
if($parsed[11].sender -cne 'Bob' -or $parsed[11].text -cne 'hello' -or $parsed[11].unread_count -ne 3 -or $parsed[11].outgoing -ne $false){throw 'Unread count must not hide the sender'}
if($parsed[12].outgoing -ne $true -or $parsed[12].file_name -cne 'a, b.zip' -or $parsed[12].file_size -cne '1.20MB'){throw 'Own file message mismatch'}
if($parsed[13].sender -cne 'Carol' -or $parsed[13].outgoing -ne $false -or $parsed[13].text -cne '파일: a, b.zip'){throw 'Received file message mismatch'}
'14 isolated Messages format scenarios passed'

# A message of several lines: the row writes its line breaks as line feeds, the bubble as paragraph
# separators (U+2029). They are the same message, so its sender and direction must still be found,
# and the text comes back with line feeds.
$para=[string][char]0x2029
$multi=@(Messages @(
 (New-MockBubble "김철수, 첫 줄`n둘째 줄`n`n넷째 줄, 오전 9:05" 10 @((New-MockTextPart "첫 줄${para}둘째 줄${para}${para}넷째 줄"))),
 (New-MockBubble "내 첫 줄`n내 둘째 줄, 오전 9:06" 20 @((New-MockTextPart "내 첫 줄${para}내 둘째 줄")))
))
if($multi.Count -ne 2){throw "Expected 2 messages of several lines, got $($multi.Count)"}
if($multi[0].sender -cne '김철수' -or $multi[0].outgoing -ne $false -or $multi[0].text -cne "첫 줄`n둘째 줄`n`n넷째 줄"){throw 'An incoming message of several lines lost its sender or its line breaks'}
if($multi[1].outgoing -ne $true -or $multi[1].text -cne "내 첫 줄`n내 둘째 줄"){throw 'My own message of several lines must be recognized as mine'}
if(-not (FindNewOutgoingBubble @($multi[0]) $multi "내 첫 줄`n내 둘째 줄")){throw 'A sent message of several lines must be found as the new bubble'}
'Messages of several lines: scenarios passed'

# Words the row adds that the bubble does not hold: "멘션 됨" after a mentioned name, and "이모티콘" before
# the text when an emoticon comes with it. The sender and the direction must still be found.
$worded=@(Messages @(
 (New-MockBubble '@Kim 멘션 됨 see this, 읽지 않음 3, 오후 1:01' 10 @((New-MockTextPart '@Kim see this'))),
 (New-MockBubble 'Lee, @Kim 멘션 됨 and @Park Lee 멘션 됨 done, 오후 1:02' 20 @((New-MockTextPart '@Kim and @Park Lee done'))),
 (New-MockBubble '이모티콘 good job, 오후 1:03' 30 @((New-MockTextPart 'good job'))),
 (New-MockBubble 'Lee, 이모티콘 good job, 오후 1:04' 40 @((New-MockTextPart 'good job'))),
 (New-MockBubble 'Lee, mail me at a@b.c, 오후 1:05' 50 @((New-MockTextPart 'mail me at a@b.c'))),
 (New-MockBubble 'Lee, @Kim 멘션 됨 은 이렇게 보임, 오후 1:06' 60 @((New-MockTextPart '@Kim 멘션 됨 은 이렇게 보임'))),
 (New-MockBubble 'something else entirely, 오후 1:07' 70 @((New-MockTextPart '@Kim see this')))
))
if($worded.Count -ne 7){throw "Expected 7 worded messages, got $($worded.Count)"}
if($worded[0].outgoing -ne $true -or $worded[0].text -cne '@Kim see this' -or $worded[0].unread_count -ne 3){throw 'My own message with a mention must be recognized as mine'}
if($worded[1].outgoing -ne $false -or $worded[1].sender -cne 'Lee' -or $worded[1].text -cne '@Kim and @Park Lee done'){throw 'A message with two mentions lost its sender'}
if($worded[2].outgoing -ne $true -or $worded[2].text -cne 'good job'){throw 'My own emoticon with text must be recognized as mine'}
if($worded[3].outgoing -ne $false -or $worded[3].sender -cne 'Lee'){throw 'An emoticon with text lost its sender'}
if($worded[4].outgoing -ne $false -or $worded[4].sender -cne 'Lee'){throw 'A plain text with an at sign lost its sender'}
if($worded[5].outgoing -ne $false -or $worded[5].sender -cne 'Lee'){throw 'A text that itself says the added words lost its sender'}
if($null -ne $worded[6].outgoing -or $null -ne $worded[6].sender){throw 'A label that does not fit the bubble must stay unknown'}
if(-not (FindNewOutgoingBubble @($worded[1]) @($worded[1],$worded[0]) '@Kim see this')){throw 'A sent mention must be found as the new bubble'}
'Mention and emoticon rows: scenarios passed'

# Isolated MergeScrollPages tests (dedup overlap + date carry-over).
$pOld=@(
 @{outgoing=$false;sender='A';time='10:00';text='first';date='2026년 11월 12일 목요일';is_photo=$false;is_file=$false;is_video=$false},
 @{outgoing=$false;sender='A';time='10:01';text='네';date='2026년 11월 12일 목요일';is_photo=$false;is_file=$false;is_video=$false}
)
$pNew=@(
 @{outgoing=$false;sender='A';time='10:01';text='네';date=$null;is_photo=$false;is_file=$false;is_video=$false},
 @{outgoing=$true;sender=$null;time='10:02';text='네';date=$null;is_photo=$false;is_file=$false;is_video=$false}
)
$merged=@(MergeScrollPages @($pOld,$pNew))
if($merged.Count -ne 3){throw "Expected 3 merged messages, got $($merged.Count)"}
if($merged[2].date -cne '2026년 11월 12일 목요일' -or $merged[2].time -cne '10:02'){throw 'Date carry-over failed'}
'MergeScrollPages deduplication and date carry-over passed'

# Isolated FindNewOutgoingBubble tests.
$b0=@(
 @{outgoing=$false;sender='A';time='10:00';text='hi';is_photo=$false;is_file=$false;is_video=$false},
 @{outgoing=$true;sender=$null;time='10:01';text='dup';is_photo=$false;is_file=$false;is_video=$false}
)
$b1=@(
 $b0[0],
 $b0[1],
 @{outgoing=$true;sender=$null;time='10:02';text='dup';is_photo=$false;is_file=$false;is_video=$false}
)
$found=FindNewOutgoingBubble $b0 $b1 'dup'
if(-not $found -or $found.time -cne '10:02'){throw 'Expected prefix match for new outgoing bubble'}
if(FindNewOutgoingBubble $b0 ($b0 + @(@{outgoing=$false;sender='A';time='10:02';text='dup';is_photo=$false;is_file=$false;is_video=$false})) 'dup'){
 throw 'Rejected incoming bubble failed'
}
$bEmpty=@()
if(-not (FindNewOutgoingBubble $bEmpty @(@{outgoing=$true;sender=$null;time='10:02';text='hello';is_photo=$false;is_file=$false;is_video=$false}) 'hello')){
 throw 'Empty room new outgoing bubble failed'
}
'FindNewOutgoingBubble isolated scenarios passed'

# Isolated ChatTab English & already-selected test.
$script:tabInvokes=0
$script:chatListShown=$false
function MainList($w,[string]$prefix){if($script:chatListShown){'list'}}
function Invoke($el){$script:tabInvokes++}
$tabSelected = New-Object PSCustomObject -Property @{Current=@{Name='Chats';ClassName='TabMenuButton_QML'}}
$tabSelected | Add-Member -MemberType ScriptMethod -Name TryGetCurrentPattern -Value {
 param($pat,[ref]$outPat)
 if($pat -eq [System.Windows.Automation.SelectionItemPattern]::Pattern){
  $outPat.Value = @{Current=@{IsSelected=$true}}
  return $true
 }
 return $false
}
$script:mockTabs=@($tabSelected)
ChatTab 'main'
if($script:tabInvokes -ne 0){throw 'Already-selected English Chats tab should not be invoked'}
$tabUnselected = New-Object PSCustomObject -Property @{Current=@{Name='Chats';ClassName='TabMenuButton_QML'}}
$tabUnselected | Add-Member -MemberType ScriptMethod -Name TryGetCurrentPattern -Value {param($pat,[ref]$outPat) return $false}
$script:mockTabs=@($tabUnselected)
# The tab is pressed with window messages. UI Automation's Invoke brings the window to the front,
# so it is used only when the press cannot be posted or shows no chat list.
$script:tabPresses=0;$script:pressPosts=$true;$script:pressOpens=$true
function Press($el){$script:tabPresses++;if($script:pressPosts -and $script:pressOpens){$script:chatListShown=$true};$script:pressPosts}
ChatTab 'main'
if($script:tabPresses -ne 1 -or $script:tabInvokes -ne 0){throw "An unselected Chats tab should be pressed with messages only: presses=$script:tabPresses invokes=$script:tabInvokes"}
$script:chatListShown=$false;$script:pressPosts=$false
ChatTab 'main'
if($script:tabInvokes -ne 1){throw 'A tab that cannot be pressed with messages should be invoked once'}
$script:pressPosts=$true;$script:pressOpens=$false
ChatTab 'main'
if($script:tabInvokes -ne 2){throw 'A press that shows no chat list should fall back to one invoke'}
$script:chatListShown=$true
ChatTab 'main'
if($script:tabInvokes -ne 2 -or $script:tabPresses -ne 3){throw 'A chat list that is already showing needs no tab switch'}
'ChatTab English and selection-skip scenarios passed'

# Text goes into a field as typed window messages, and buttons are pressed the same way. Setting a
# value or invoking through UI Automation pulls the KakaoTalk window in front of the user's program,
# so those stay as the fallback for what cannot be typed or pressed.
foreach($fnName in @('CanType','TypeInto','EnterDraft','PressOrInvoke')){
 $fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $fnName}.GetNewClosure(),$true)
 if(-not $fnAst){throw "Missing function: $fnName"}
 . ([scriptblock]::Create($fnAst.Extent.Text))
}
$smile=[char]::ConvertFromUtf32(0x1F600)
if(-not (CanType '가나다 abc 123 !?') -or -not (CanType '') -or -not (CanType "첫 줄`n둘째 줄")){throw 'Plain text and line breaks should be typed'}
foreach($hard in @("웃음 $smile","a`tb","a`r`nb",'user@example.com')){if(CanType $hard){throw 'Emoji, tabs, carriage returns and @ are not typed'}}
$field=New-Object PSCustomObject
$field | Add-Member -MemberType ScriptProperty -Name Current -Value {@{Value=$script:draft}}
$field | Add-Member -MemberType ScriptMethod -Name SetValue -Value {param($text) $script:setValues++;$script:draft=$text}
function Value($e){$e}
function OwnWindow($e){[IntPtr]7}
function Press($e){$script:presses++;$script:pressPosts}
# The field as KakaoTalk's behaves: a typed paragraph separator becomes a line break, a typed line feed
# is dropped, End goes to the end of the caret's line only and Backspace eats what is before the caret.
function PostText($hwnd,$text){$script:typed+=$text;$script:draft+=$text.Replace("`n",'').Replace([string][char]0x2029,"`n")+$script:garble;$script:caret=$null;$true}
function PostKey($hwnd,$key,$count){
 $at=if($null -eq $script:caret){$script:draft.Length}else{$script:caret}
 if($key -eq 0x23){$next=$script:draft.IndexOf("`n",$at);$at=if($next -lt 0){$script:draft.Length}else{$next}}
 elseif($key -eq 8){$cut=[Math]::Min($count,$at);$script:draft=$script:draft.Remove($at-$cut,$cut);$at-=$cut}
 else{throw "Only End and Backspace may be sent as keys, not $key"}
 $script:caret=$at
}
function Invoke($e){$script:invokes++}
function InFront($hwnd){$script:inFront}
function Reset-Typing($draft){$script:inFront=$false;$script:draft=$draft;$script:caret=$null;$script:typed='';$script:garble='';$script:presses=0;$script:setValues=0;$script:invokes=0;$script:pressPosts=$true}
Reset-Typing ''
if(-not (TypeInto $field '보낼 글 abc') -or $script:draft -cne '보낼 글 abc' -or $script:presses -ne 1 -or $script:setValues -ne 0){throw 'Plain text was not typed into the empty field'}
Reset-Typing '이전 검색어'
if(-not (TypeInto $field '새 검색어') -or $script:draft -cne '새 검색어' -or $script:setValues -ne 0){throw 'Old text was not replaced by typing'}
Reset-Typing '지울 글'
if(-not (TypeInto $field '') -or $script:draft -cne '' -or $script:typed -cne ''){throw 'The field was not cleared by typing'}
Reset-Typing '그대로'
if(-not (TypeInto $field '그대로') -or $script:presses -ne 0){throw 'A field that already holds the text needs no typing'}
Reset-Typing '';$script:pressPosts=$false
if((TypeInto $field 'abc') -or $script:typed -cne '' -or $script:draft -cne ''){throw 'Nothing may be typed into a field that could not be pressed'}
Reset-Typing '';$script:garble='x'
if(TypeInto $field 'abc'){throw 'Typing that left other text must not count as done'}
Reset-Typing ''
if((TypeInto $field "웃음 $smile") -or $script:presses -ne 0 -or $script:typed -cne ''){throw 'Emoji must not be typed'}
Reset-Typing ''
EnterDraft $field '보낼 글'
if($script:draft -cne '보낼 글' -or $script:setValues -ne 0){throw 'A plain draft should be typed, not set'}
Reset-Typing ''
EnterDraft $field "첫 줄`n둘째 줄`n`n넷째 줄"
if($script:draft -cne "첫 줄`n둘째 줄`n`n넷째 줄" -or $script:setValues -ne 0 -or $script:typed.Contains("`n")){throw 'A draft with line breaks should be typed, each break as a paragraph separator'}
Reset-Typing "첫 줄`n둘째 줄`n셋째 줄`n넷째 줄`n다섯째 줄`n여섯째 줄";$script:caret=1
EnterDraft $field '새 글'
if($script:draft -cne '새 글' -or $script:setValues -ne 1 -or $script:typed -cne ''){throw 'Old text of many lines that typing cannot empty should be replaced by one set, with nothing typed into it'}
Reset-Typing ''
EnterDraft $field "웃음 $smile`n둘째 줄"
if($script:draft -cne "웃음 $smile`n둘째 줄" -or $script:setValues -ne 1 -or $script:typed -cne ''){throw 'A draft with an emoji should be set once'}
Reset-Typing '';$script:garble='x'
EnterDraft $field 'abc'
if($script:draft -cne 'abc' -or $script:setValues -ne 1){throw 'A draft that typing got wrong should be set once'}
# A window that is in front already has nothing to take from the user, and draws every typed
# character (about 4 ms each, against 0.5 ms behind another program): its field is set.
Reset-Typing '';$script:inFront=$true
EnterDraft $field "보낼 글`n둘째 줄"
if($script:draft -cne "보낼 글`n둘째 줄" -or $script:setValues -ne 1 -or $script:typed -cne '' -or $script:presses -ne 0){throw 'A field in the window that is in front should be set once, with nothing typed'}
Reset-Typing ''
PressOrInvoke 'button'
if($script:presses -ne 1 -or $script:invokes -ne 0){throw 'A button that can be pressed must not be invoked'}
Reset-Typing '';$script:pressPosts=$false
PressOrInvoke 'button'
if($script:invokes -ne 1){throw 'A button that cannot be pressed should be invoked once'}
'Typing and pressing with window messages: scenarios passed'

# A room shows UI Automation only the rows in view, so after an attachment is sent the count of
# bubbles like it can stay as it was (one scrolled out as the new one came in). The newest row
# being the room's own bubble for that attachment is the other sign that it went.
$rowFn=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'LastRowIs'},$true)
if(-not $rowFn){throw 'Missing function: LastRowIs'}
. ([scriptblock]::Create($rowFn.Extent.Text))
function ChatItems($w){$script:rows}
function Messages($items){$items}
$script:rows=@(@{outgoing=$false;text='안녕하세요'},@{outgoing=$true;is_file=$true;text='파일: 일보.xlsx'})
if(-not (LastRowIs 'room' 'file' '일보.xlsx')){throw 'The newest row is the sent file'}
if(LastRowIs 'room' 'file' '월보.xlsx'){throw 'Another file is not the sent one'}
if(LastRowIs 'room' 'image' 'a.png'){throw 'A file bubble is not a sent picture'}
$script:rows=@(@{outgoing=$true;is_file=$true;text='파일: 일보.xlsx'},@{outgoing=$false;is_file=$true;text='파일: 일보.xlsx'})
if(LastRowIs 'room' 'file' '일보.xlsx'){throw 'A file someone else sent is not ours'}
$script:rows=@(@{outgoing=$true;is_file=$true;text='파일: 일보.xlsx'},@{outgoing=$true;text='일보.xlsx 보냈습니다'})
if(LastRowIs 'room' 'file' '일보.xlsx'){throw 'Text that names the file is not the file'}
$script:rows=@(@{outgoing=$true;is_photo=$true;text='사진'})
if(-not (LastRowIs 'room' 'image' 'a.png')){throw 'The newest row is the sent picture'}
$script:rows=@()
if(LastRowIs 'room' 'file' '일보.xlsx'){throw 'A room with no rows shows nothing sent'}
'LastRowIs scenarios passed'

# Isolated FindOcrRoomMatch tests (exact, timestamp strip, badge strip, OCR space split, section preference, ambiguity).
function New-MockOcrLine([string]$text, [double]$y, [array]$wordSpecs) {
 $words=@()
 foreach($ws in $wordSpecs){$words+=@{text=$ws[0];x=[double]$ws[1];y=$y;w=[double]$ws[2];h=16.0}}
 return @{text=$text;words=$words}
}
$ocrSample=@(
 (New-MockOcrLine '친구' 10 @(@('친구',12,30))),
 (New-MockOcrLine '김민수' 40 @(@('김민수',60,45))),
 (New-MockOcrLine '채팅방' 80 @(@('채팅방',12,42))),
 (New-MockOcrLine '김민수 오전 11:10' 110 @(@('김민수',60,45),@('오전',320,24),@('11:10',348,32))),
 (New-MockOcrLine '나 팀채팅방 5 어제' 150 @(@('나',40,12),@('팀채팅방',58,56),@('5',120,10),@('어제',330,24))),
 (New-MockOcrLine '메시지' 190 @(@('메시지',12,42))),
 (New-MockOcrLine '김민수' 220 @(@('김민수',60,45)))
)
$mSelf=FindOcrRoomMatch $ocrSample '김민수'
if(-not $mSelf.match -or $mSelf.match.section -ne 'chats' -or $mSelf.match.cy -ne 118 -or $mSelf.match.cx -ne 82){
 throw "Expected chats-section match with title center (82,118), got: $($mSelf | ConvertTo-Json -Compress)"
}
$mGroup=FindOcrRoomMatch $ocrSample '팀채팅방'
if(-not $mGroup.match -or $mGroup.match.cx -ne 86){throw 'Expected badge and member count strip match'}
$ocrSpaceSplit=@((New-MockOcrLine '김 민수 오후 1:00' 40 @(@('김',60,14),@('민수',78,28),@('오후',320,24),@('1:00',348,32))))
$mSplit=FindOcrRoomMatch $ocrSpaceSplit '김민수'
if(-not $mSplit.match -or $mSplit.match.cx -ne 83){throw 'Expected OCR space-normalized fallback match'}
$ocrAmbig=@(
 (New-MockOcrLine '홍길동' 40 @(@('홍길동',60,45))),
 (New-MockOcrLine '홍길동 어제' 90 @(@('홍길동',60,45),@('어제',330,24)))
)
$mAmbig=FindOcrRoomMatch $ocrAmbig '홍길동'
if(-not $mAmbig.ambiguous){throw 'Expected ambiguous duplicate OCR matches to be rejected'}
$ocrZeroBadge=@((New-MockOcrLine '0 김민수' 40 @(@('0',120,10),@('김민수',135,45))))
$mZero=FindOcrRoomMatch $ocrZeroBadge '김민수'
if(-not $mZero.match -or $mZero.match.cx -ne 158){throw "Expected zero-badge stripped match, got: $($mZero | ConvertTo-Json -Compress)"}
'FindOcrRoomMatch isolated scenarios passed'

# Verify embedded C# KakaoInput / KakaoUia compilation and BinarizeDarkText.
Add-Type -AssemblyName WindowsBase
$initFn=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'InitializeInput'},$true)
. ([scriptblock]::Create($initFn.Extent.Text))
InitializeInput
$testBmp=[System.Drawing.Bitmap]::new(2,1)
try {
 $testBmp.SetPixel(0,0,[System.Drawing.Color]::FromArgb(255,25,25,25))
 $testBmp.SetPixel(1,0,[System.Drawing.Color]::FromArgb(255,254,229,0))
 [KakaoInput]::BinarizeDarkText($testBmp)
 if($testBmp.GetPixel(0,0).R -ne 0 -or $testBmp.GetPixel(1,0).R -ne 255){throw 'BinarizeDarkText pixel output mismatch'}
} finally {
 $testBmp.Dispose()
}
'InitializeInput C# and BinarizeDarkText scenarios passed'

# The window-message class must compile (Windows PowerShell builds it with the C# 5 compiler, warnings
# as errors), and a guard that was never set has nothing to give back.
$msgFn=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'InitializeMsg'},$true)
. ([scriptblock]::Create($msgFn.Extent.Text))
InitializeMsg
foreach($method in 'PostClick','DoubleClick','Type','Tap','MenuWindows','GiveBack','Guard','Unguard'){
 if(-not [KakaoMsg].GetMethod($method)){throw "KakaoMsg has no $method"}
}
if([KakaoMsg]::Unguard() -ne [IntPtr]::Zero){throw 'A guard that was not set must give back no window'}
[KakaoMsg]::Guard([IntPtr]::Zero,$PID)
if([KakaoMsg]::Unguard() -ne [IntPtr]::Zero){throw 'There is nothing to guard without a window the user is in'}
if([KakaoMsg]::Unseen()){throw 'The desktop these tests run on is the one the user types on: windows are not woken here'}
'InitializeMsg C# and guard scenarios passed'

# Lock mode: the main window shows only boxes for the lock code. Tools must say so instead of
# "main tab not found", and a send that already went out keeps its own outcome.
foreach($fnName in @('LockScreen','LockFailure')){
 $fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $fnName}.GetNewClosure(),$true)
 if(-not $fnAst){throw "Missing function: $fnName"}
 foreach($command in $fnAst.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
  if($command.GetCommandName() -notin 'TypingBoxes','Where-Object','LockScreen','Main'){throw "Unexpected command in ${fnName}: $command"}
 }
 . ([scriptblock]::Create($fnAst.Extent.Text))
}
function TypingBoxes($w){$script:boxes}
function Main {if($script:noMain){throw 'KakaoTalk main window not found'}; 'main'}
$script:noMain=$false
$script:boxes=@($true,$true,$true,$true)
if(-not (LockScreen 'main')){throw 'Four lock-code boxes and nothing else to type in is the lock screen'}
$script:boxes=@()
if(LockScreen 'main'){throw 'The ordinary main window (no box to type in) is not locked'}
$script:boxes=@($false)
if(LockScreen 'main'){throw 'An open search box is not the lock screen'}
$script:boxes=@($false,$true)
if(LockScreen 'main'){throw 'An account box with a password box is the sign-in screen, not lock mode'}
$script:boxes=@($true,$true,$true,$true)
$script:dispatched=$false
$locked=LockFailure
if($locked.code -cne 'kakaotalk_locked' -or $locked.error -notmatch 'lock mode'){throw 'A failure while locked should be reported as lock mode'}
$script:dispatched=$true
if(LockFailure){throw 'A message that already went out keeps its own outcome even when the screen is locked now'}
$script:dispatched=$false
$script:boxes=@()
if(LockFailure){throw 'An unlocked KakaoTalk keeps the original failure'}
$script:boxes=@($true,$true,$true,$true)
$script:noMain=$true
if(LockFailure){throw 'Without a main window there is no lock screen to report'}
$script:noMain=$false
'Lock mode scenarios passed'

# Typing the lock code (a code given in the MCP settings): one digit first, the rest only when the
# screen reacted; one try, and the code itself never appears in an error.
$fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Unlock'},$true)
if(-not $fnAst){throw 'Missing function: Unlock'}
foreach($command in $fnAst.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
 if($command.GetCommandName() -notin 'LockScreen','TypingBoxes','LockBoxes','PostText','WaitFor','Main'){throw "Unexpected command in Unlock: $command"}
}
. ([scriptblock]::Create($fnAst.Extent.Text))
$lockWindow=[pscustomobject]@{Current=[pscustomobject]@{NativeWindowHandle=77}}
function Main {$lockWindow}
function LockBoxes($w){$script:marks}
function WaitFor($lookup,[int]$milliseconds){$found=@(& $lookup); if($found.Count -and $found[0]){return $found}}
function PostText($hwnd,[string]$text){
 if([int]$hwnd -ne 77){throw 'Digits must go to the lock window'}
 $script:typed+=,$text
 & $script:screen $text
 $true
}
function New-LockTrial([scriptblock]$screen){
 $script:boxes=@($true,$true,$true,$true); $script:marks='10 00 00 00'; $script:typed=@(); $script:failure=$null; $script:screen=$screen
}
New-LockTrial {param($text) if($script:typed.Count -eq 1){$script:marks='10 10 00 00'}else{$script:boxes=@()}}
$opened=Unlock $lockWindow '4071'
if($opened.locked -or $opened.typed -ne 4){throw 'An accepted lock code should report an open KakaoTalk'}
if(($script:typed -join '|') -cne '4|071'){throw "One digit first, then the rest: $($script:typed -join '|')"}
New-LockTrial {param($text)}
$script:boxes=@()
$opened=Unlock $lockWindow '4071'
if($opened.locked -or $opened.typed -ne 0 -or $script:typed.Count){throw 'Nothing is typed into a KakaoTalk that is not locked'}
foreach($bad in '407','40711','40a1',''){
 New-LockTrial {param($text)}
 $message=$null; try {$null=Unlock $lockWindow $bad} catch {$message=$_.Exception.Message}
 if($message -notmatch '4 digits' -or $script:typed.Count){throw "A code that does not fit the boxes is never typed: '$bad'"}
 if($script:failure.code -cne 'lock_code_invalid'){throw 'A code that does not fit should have its own failure code'}
}
New-LockTrial {param($text)}
$message=$null; try {$null=Unlock $lockWindow '4071'} catch {$message=$_.Exception.Message}
if($message -notmatch 'did not take' -or ($script:typed -join '|') -cne '4'){throw 'A screen that does not react gets one digit and no more'}
if($script:failure.code -cne 'kakaotalk_locked' -or $script:failure.error -match '4071'){throw 'A screen that does not react stays "locked", without the code in the message'}
New-LockTrial {param($text) if($script:typed.Count -eq 1){$script:marks='10 10 00 00'}else{$script:marks='10 00 00 00'}}
$message=$null; try {$null=Unlock $lockWindow '4071'} catch {$message=$_.Exception.Message}
if($message -notmatch 'did not accept' -or ($script:typed -join '') -cne '4071'){throw 'A refused code is typed once and reported'}
if($script:failure.code -cne 'lock_code_refused' -or $script:failure.error -match '4071' -or $message -match '4071'){throw 'A refused code has its own failure code and is not repeated in the message'}
'Lock code scenarios passed'

# Before KakaoTalk is asked to exit (a move to or from the workspace): which open rooms hold text that
# was typed and not sent? A room whose box cannot be read counts as unknown, never as empty.
$fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Drafts'},$true)
if(-not $fnAst){throw 'Missing function: Drafts'}
foreach($command in $fnAst.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
 if($command.GetCommandName() -notin 'OpenChats','DraftBox','WaitFor','Value'){throw "Unexpected command in Drafts: $command"}
}
. ([scriptblock]::Create($fnAst.Extent.Text))
function New-MockChat([string]$name,$draft){@{Current=@{Name=$name};draft=$draft}}
function OpenChats {$script:chats}
function DraftBox($w){if($null -ne $w.draft){$w}}
function WaitFor($lookup,[int]$milliseconds){@(& $lookup)}
function Value($e){@{Current=@{Value=$e.draft}}}
$script:chats=@()
$held=Drafts
if($held.open -ne 0 -or @($held.rooms).Count -or @($held.unknown).Count){throw 'No open room holds nothing'}
$script:chats=@((New-MockChat '가' ''),(New-MockChat '나' '보내려던 글'),(New-MockChat '다' ' '),(New-MockChat '라' $null))
$held=Drafts
if($held.open -ne 4){throw 'Every open room is looked at'}
if((@($held.rooms) -join ',') -ne '나,다'){throw "Rooms with typed text are named (a space is text too): $(@($held.rooms) -join ',')"}
if((@($held.unknown) -join ',') -ne '라'){throw 'A room whose box cannot be read is unknown, not empty'}
'Draft scenarios passed'

# The button's notices: the chat rows in view and the unread count KakaoTalk draws on each. Nothing is
# typed or scrolled, and the chat list is brought up only when the caller says nobody is looking (the
# workspace).
$fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Unread'},$true)
if(-not $fnAst){throw 'Missing function: Unread'}
foreach($command in $fnAst.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
 if($command.GetCommandName() -notin 'Main','MainList','ChatTab','UnreadRows','ChatRowParts'){throw "Unexpected command in Unread: $command"}
}
if('unread' -notin $clauseNames){throw 'Missing switch clause: unread'}
. ([scriptblock]::Create($fnAst.Extent.Text))
function Main {'main'}
function MainList($w,[string]$prefix){if($script:listShown){'list'}}
function ChatTab($w){$script:tabPressed++;$script:listShown=$script:tabOpens}
function UnreadRows($list){$script:unreadRows}
function ChatRowParts([string]$label){@{title=($label -split ', ')[0]}}
$script:listShown=$false;$script:tabOpens=$true;$script:tabPressed=0;$script:unreadRows=@()
$seen=Unread $false
if($seen.shown -or @($seen.rows).Count -or $script:tabPressed){throw 'A main window that shows another tab is left as it is'}
$script:unreadRows=@(@{name='가, 안읽은 메시지 2개, 글, 오후 1:02';count='2'},@{name='나, 글, 어제';count=$null},@{name='다, 글, 어제';count='300+'})
$seen=Unread $true
if(-not $seen.shown -or $script:tabPressed -ne 1){throw 'Where nobody looks the chat list is brought up'}
if((@($seen.rows | ForEach-Object {"$($_.title)=$($_.unread)"}) -join ',') -cne '가=2,나=0,다=300'){throw "Every row in view with its count: $(@($seen.rows | ForEach-Object {"$($_.title)=$($_.unread)"}) -join ',')"}
$script:listShown=$false;$script:tabOpens=$false
$seen=Unread $true
if($seen.shown -or @($seen.rows).Count){throw 'A chat list that does not come up (lock screen) is "not shown", not "no unread"'}
'Unread scenarios passed'

# The room's file button: found by its name in either language, and only while it can be pressed.
# The self check uses the same finder as sending a file, so it tells when an update renamed the button.
$fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'FileButtons'},$true)
if(-not $fnAst){throw 'Missing function: FileButtons'}
foreach($command in $fnAst.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
 if($command.GetCommandName() -notin 'Children','Where-Object'){throw "Unexpected command in FileButtons: $command"}
}
. ([scriptblock]::Create($fnAst.Extent.Text))
function Children($w){$script:kids}
function New-MockRoomButton([string]$name,[bool]$enabled=$true,[bool]$offscreen=$false){
 @{Current=@{Name=$name;ControlType=[System.Windows.Automation.ControlType]::Button;IsEnabled=$enabled;IsOffscreen=$offscreen}}
}
$script:kids=@((New-MockRoomButton '이모티콘'),(New-MockRoomButton '파일 전송'),(New-MockRoomButton '전송' $false))
if(@(FileButtons 'room').Count -ne 1){throw 'The file button should be found by its Korean name'}
$script:kids=@((New-MockRoomButton 'Send File'))
if(@(FileButtons 'room').Count -ne 1){throw 'The file button should be found by its English name'}
$script:kids=@((New-MockRoomButton '파일 전송' $true $true),(New-MockRoomButton '파일 전송' $false))
if(@(FileButtons 'room').Count -ne 0){throw 'A file button that is off the screen or disabled cannot be pressed'}
$sendFile=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'SendFileQt'},$true)
if(-not @($sendFile.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst] -and $n.GetCommandName() -eq 'FileButtons'},$true)).Count){throw 'Sending a file must use the same file button finder'}
'File button scenarios passed'

# Verify FindLegacyPopupSendCenter ignores header '파일 전송' and locates bottom '1개 전송' button.
$popupLines=@(
 @{text='파일 전송';cx=60;cy=35;words=@(@{text='파일';x=25;y=25;w=30;h=20},@{text='전송';x=60;y=25;w=30;h=20})},
 @{text='sample_report.txt';cx=125;cy=76;words=@(@{text='sample_report.txt';x=60;y=68;w=130;h=16})},
 @{text='1개 전송';cx=150;cy=146;words=@(@{text='1개';x=115;y=138;w=28;h=16},@{text='전송';x=148;y=138;w=32;h=16})}
)
$sendHit=FindLegacyPopupSendCenter $popupLines 184
if(-not $sendHit -or $sendHit.cx -ne 150 -or $sendHit.cy -ne 146){
 throw "Expected popup send button at (150,146), got: $($sendHit | ConvertTo-Json -Compress)"
}
'FindLegacyPopupSendCenter isolated scenarios passed'

# No main window. KakaoTalk that is starting shows its login window for a moment, then nothing, then the
# main window: a request waits for it, once. What cannot be waited out is said with a code of its own and
# with what KakaoTalk shows instead (an AI tool that read "main window not found" ended KakaoTalk by force).
foreach($fnName in @('Main','MainNow','MainMissing','CodeOf')){
 $fnAst=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $fnName}.GetNewClosure(),$true)
 if(-not $fnAst){throw "Missing function: $fnName"}
 foreach($command in $fnAst.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
  if($command.GetCommandName() -notin 'MainNow','MainMissing','Windows','Where-Object','ForEach-Object','Start-Sleep'){throw "Unexpected command in ${fnName}: $command"}
 }
 if($fnName -ne 'MainNow'){. ([scriptblock]::Create($fnAst.Extent.Text))}
}
function Start-Sleep{$script:slept++}
function MainNow {$script:looks++; if($script:looks -lt $script:comesAt){throw 'KakaoTalk main window not found (its windows now: none).'}; 'main'}
$script:mainMissing=$false;$script:slept=0;$script:looks=0;$script:comesAt=3
if((Main) -cne 'main' -or $script:looks -ne 3 -or $script:slept -ne 2){throw "A main window that comes a moment later is waited for: looks=$($script:looks) slept=$($script:slept)"}
$script:looks=0;$script:slept=0;$script:comesAt=100000
$message=$null; try {$null=Main} catch {$message=$_.Exception.Message}
if($message -notmatch 'main window not found' -or -not $script:mainMissing -or $script:looks -lt 5){throw "A main window that does not come is an error after the wait: $message"}
$script:looks=0;$script:slept=0
$message=$null; try {$null=Main} catch {$message=$_.Exception.Message}
if($script:looks -ne 1 -or $script:slept -ne 0){throw 'The wait is spent once a request, not at every look'}
function New-MockTop([string]$class){@{Current=@{ClassName=$class}}}
function Windows {$script:tops}
$script:tops=@((New-MockTop 'LoginWindow_QMLTYPE_12'),(New-MockTop 'UAC Input Indicator'))
$said=MainMissing
if($said -notmatch 'login window' -or $said -notmatch 'logs in'){throw "The login window is named: $said"}
if((CodeOf $said) -cne 'kakaotalk_login'){throw "The login window has its own code: $(CodeOf $said)"}
$script:tops=@((New-MockTop 'NormalChatWindow_QMLTYPE_9'))
$said=MainMissing
if($said -notmatch '^KakaoTalk main window not found' -or $said -notmatch 'NormalChatWindow' -or $said -match 'QMLTYPE'){throw "What KakaoTalk shows instead is said: $said"}
if($said -notmatch 'kakao_workspace' -or $said -notmatch 'never end'){throw "And how to restart it properly: $said"}
if((CodeOf $said) -cne 'main_window_missing'){throw "No main window has its own code: $(CodeOf $said)"}
$script:tops=@()
if((MainMissing) -notmatch 'its windows now: none'){throw 'No window at all is said too'}
foreach($pair in @(@('Multiple open rooms have this name','room_ambiguous'),@("Expected one open chat named 'x'; found 2",'room_ambiguous'),
                   @('The room has an existing draft','draft_exists'),@('Target room window changed','room_changed'),
                   @("Expected one open chat named 'x'; found 0",'room_not_found'),@('Search input not found','target_not_verified'))){
 if((CodeOf $pair[0]) -cne $pair[1]){throw "The other codes are as before: '$($pair[0])' gave $(CodeOf $pair[0])"}
}
'Main window scenarios passed'
