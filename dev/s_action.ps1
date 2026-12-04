# snippet: run one action body from the product script directly so errors keep their position.
$start=$source.IndexOf("`n  '"+$request.action+"' {")
if($start -lt 0){throw 'action not found'}
$rest=$source.Substring($start+1)
$end=[regex]::Match($rest.Substring(5),"`n  '[a-z_]+' \{").Index+5
$body=$rest.Substring(0,$end)
$body=$body.Substring($body.IndexOf('{')+1)
$body=$body.Substring(0,$body.LastIndexOf('}'))
InitializeMsg
$result=. ([scriptblock]::Create($body))
$text=$result | ConvertTo-Json -Depth 6 -Compress
@{chars=$text.Length;keys=@($result.Keys)}
