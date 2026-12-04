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
           'Select-Object','Click','Key','Start-Sleep','PasteText','SendButton','AssertDraft','AssertRoomReady','Invoke'
foreach($command in $clause.Item2.FindAll({param($n) $n -is [Management.Automation.Language.CommandAst]},$true)){
 if($command.GetCommandName() -notin $allowed){throw "Unmocked command: $command"}
}
foreach($member in $clause.Item2.FindAll({param($n) $n -is [Management.Automation.Language.InvokeMemberExpressionAst]},$true)){
 if($member.Extent.Text -ne '[regex]::Escape($request.mention)'){throw "Unmocked method: $member"}
}
$action = [scriptblock]::Create("switch ('mention') { 'mention' $body }")
function Room($name){if($name -cne 'fixture'){throw 'Wrong room'}; 'fixture'}
function ReadyRoom($name){Room $name}
function AssertRoomReady($w){if($w -ne 'fixture'){throw 'Wrong room'}}
function Front($w){if($w -cne 'fixture'){throw 'Wrong foreground'}}
function InputBox($w){'input'}
function Value($i){@{Current=@{Value=$script:draft}}}
function ActivateMention($i){$script:popup=$true; $script:draft='@'}
function Children($w){
 if($w -eq 'fixture' -and $script:popup){@{Current=@{ClassName='MentionSuggestionListView'}}}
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
function PasteText($i,$text){$script:draft+=$text; if($script:changed){$script:draft+='x'}}
function SendButton($w){'fixture button'}
function AssertDraft($i,$expected){if($script:draft -cne $expected){throw 'Chat draft changed'}}
function Invoke($button){
 if($button -cne 'fixture button'){throw 'Wrong button'}
 $script:invokes++
 $script:draft=''
}
function Test-Mention($names,$token,$draft,$preview,$changed,$expectedInvokes,$expectedError){
 $script:candidates=$names; $script:token=$token; $script:draft=$draft
 $script:popup=$false; $script:invokes=0; $script:changed=$changed; $script:clicked=''
 $request=@{room='fixture';mention='Lee';text='sample';preview=$preview}
 $failure=''; $result=$null
 try {$result=& $action} catch {$failure=$_.Exception.Message}
 if($script:invokes -ne $expectedInvokes -or $failure -notlike $expectedError){throw "Unexpected outcome: $failure / invokes=$script:invokes"}
 if(-not $failure -and $preview -and -not $result.ready){throw 'Preview missing'}
 if(-not $failure -and -not $preview -and -not $result.sent){throw 'Send acknowledgement missing'}
}
Test-Mention @('Lee') '@Lee ' '' $true $false 0 ''
Test-Mention @('Lee') '@Lee ' '' $false $false 1 ''
Test-Mention @('Lee','Lee') '' '' $false $false 0 '*exact mention candidate*'
Test-Mention @('LeeAnn') '' '' $false $false 0 '*exact mention candidate*'
Test-Mention @('Lee') '@Other ' '' $false $false 0 '*token*'
Test-Mention @('Lee') '@Lee ' 'existing draft' $false $false 0 '*existing draft*'
Test-Mention @('Lee') '@Lee ' '' $false $true 0 '*draft changed*'
'7 isolated mention scenarios passed'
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
foreach($fnName in @('BubbleParts','LabelParts','DateIso','DateHeader','MediaLabel','Messages','MessageKey','MergeScrollPages','FindNewOutgoingBubble','ChatTab','FindOcrRoomMatch','FindLegacyPopupSendCenter')){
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
'InitializeMsg C# and guard scenarios passed'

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
