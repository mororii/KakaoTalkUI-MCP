# snippet: debug StableBox on the searched self row.
InitializeMsg
$w=Main; ChatTab $w
$field=SearchField $w $true
$value=Value $field;$previous=[string]$value.Current.Value
$out=@{}
try {
 if($previous -cne $request.room){$value.SetValue($request.room)}
 $pattern='^(?:(?:팀채팅|그룹채팅|나와의 채팅), )?'+[regex]::Escape($request.room)+', '
 $found=@(WaitFor {[KakaoUia]::FindMatchingSearchItems($w,$request.room,$pattern,$false)} 3000)
 $out.count=$found.Count
 $item=$found[0]
 $out.item_type=if($null -eq $item){'null'}else{$item.GetType().FullName}
 $b1=$item.Current.BoundingRectangle
 $out.b1_type=if($null -eq $b1){'null'}else{$b1.GetType().FullName}
 $out.b1=[string]$b1
 Start-Sleep -Milliseconds 100
 $b2=$item.Current.BoundingRectangle
 $out.b2=[string]$b2
 $out.equal=$b2.Equals($b1)
 $s=StableBox $item 1500
 $out.stable=[string]$s
} finally { if($previous -cne $request.room){try{$value.SetValue($previous)}catch{}} }
$out
