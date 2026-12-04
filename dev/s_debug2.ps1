# snippet: debug StableBox on the searched self row.
InitializeMsg
$w=Main; ChatTab $w
$field=SearchField $w $true
$value=Value $field;$previous=[string]$value.Current.Value
$out=@{log=@()}
function StableBox2($element,[int]$timeout=1500){
 $deadline=[DateTime]::UtcNow.AddMilliseconds($timeout);$last=$null;$same=0
 for($n=0;$n -lt 6;$n++){
  $box=$element.Current.BoundingRectangle
  $out.log+=("n=$n el=" + $(if($null -eq $element){'null'}else{$element.GetType().Name}) + " box=" + $(if($null -eq $box){'null'}else{[string]$box}) + " last=" + $(if($null -eq $last){'null'}else{$last.GetType().Name}))
  $last=$box
  Start-Sleep -Milliseconds 60
 }
}
try {
 if($previous -cne $request.room){$value.SetValue($request.room)}
 $pattern='^(?:(?:팀채팅|그룹채팅|나와의 채팅), )?'+[regex]::Escape($request.room)+', '
 $found=@(WaitFor {[KakaoUia]::FindMatchingSearchItems($w,$request.room,$pattern,$false)} 3000)
 $out.count=$found.Count
 $item=$found[0]
 StableBox2 $item 1500
} finally { if($previous -cne $request.room){try{$value.SetValue($previous)}catch{}} }
$out
