# snippet for dev/ps.py: the row of a mention message - what the label holds between the mention and the
# text that the bubble does not. Yes/no answers and shapes only.
$room=ReadyRoom $request.room
$rows=@(ChatItems $room | Sort-Object {$_.Current.BoundingRectangle.Top})
$mine=$rows | Where-Object {$r=LabelParts ([string]$_.Current.Name); $r -and ([string]$r.core).StartsWith('@')} | Select-Object -Last 1
if(-not $mine){return @{found=$false}}
$row=LabelParts ([string]$mine.Current.Name)
$core=[string]$row.core
$body=(@((BubbleParts $mine).Bodies) -join "`n")
$token=[string]$request.token          # '@' + name + ' '
$text=[string]$request.text
$shape={param($s) -join @(([string]$s).ToCharArray() | ForEach-Object {if([char]::IsLetter($_)){'L'}elseif([char]::IsDigit($_)){'9'}else{[string]$_}})}
$out=[ordered]@{found=$true;body_is_token_and_text=($body -ceq $token+$text);core_starts_with_token=$core.StartsWith($token);core_ends_with_text=$core.EndsWith(' '+$text)}
if($out.core_starts_with_token -and $out.core_ends_with_text){
 $extra=$core.Substring($token.Length,$core.Length-$token.Length-$text.Length-1)
 $out.extra_len=$extra.Length
 $out.extra_shape=& $shape $extra
 $names=@(Get-Content (Join-Path (Split-Path $OutputPath) 'mention-candidates.json') -Raw -Encoding UTF8 | ConvertFrom-Json)
 $out.extra_is_a_member_name=[bool]($names -ccontains $extra)
 $out.extra_holds_my_name=$extra.Contains($token.Trim('@',' '))
 $out.extra_in_room_title=([string]$room.Current.Name).Contains($extra)
 $out.extra_is_ui_word=[bool]($extra -in '멘션','나를 멘션','이모티콘','에게 답장','님에게')
 # Shown only when it shares no two letters in a row with any member's name or the room's title:
 # then it is KakaoTalk's own wording, not somebody's name.
 $private=@($names)+@([string]$room.Current.Name)
 $shared=$false
 for($at=0;$at -lt $extra.Length-1;$at++){$pair=$extra.Substring($at,2);if($pair.Trim().Length -eq 2 -and @($private | Where-Object {$_.Contains($pair)}).Count){$shared=$true}}
 $out.extra_shares_letters_with_a_name=$shared
 if(-not $shared){$out.extra_wording=$extra}
 $before=$rows | Where-Object {$_.Current.BoundingRectangle.Top -lt $mine.Current.BoundingRectangle.Top} | Where-Object {LabelParts ([string]$_.Current.Name)} | Select-Object -Last 1
 if($before){
  $beforeBody=(@((BubbleParts $before).Bodies) -join "`n")
  $beforeCore=[string](LabelParts ([string]$before.Current.Name)).core
  $out.extra_is_the_message_before=($beforeBody -ceq $extra)
  $out.before_core_ends_with_body=$beforeCore.EndsWith(' '+$beforeBody)
  $lead=if($beforeCore.Length -gt $beforeBody.Length){$beforeCore.Substring(0,$beforeCore.Length-$beforeBody.Length-1)}else{''}
  $out.before_lead_shape=& $shape $lead
  $out.before_lead_is_my_name=($lead -ceq $token.Trim('@',' '))
  $out.before_lead_is_a_member_name=[bool]($names -ccontains $lead)
  $out.before_lead_is_emoticon_word=($lead -ceq '이모티콘')
 }
}
$parts=@($mine.FindAll($TS::Descendants,[System.Windows.Automation.Condition]::TrueCondition))
$out.parts=@($parts | ForEach-Object {"$($_.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))/$($_.Current.ClassName -replace '_QMLTYPE.*','') name $(([string]$_.Current.Name).Length)"})
$out
