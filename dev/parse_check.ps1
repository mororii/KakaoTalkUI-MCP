$tokens=$null;$errors=$null
$source=Get-Content 'src/kakao_mcp/qt_uia.ps1' -Raw -Encoding UTF8
$null=[Management.Automation.Language.Parser]::ParseInput($source,[ref]$tokens,[ref]$errors)
if($errors){$errors | ForEach-Object {"$($_.Extent.StartLineNumber): $($_.Message)"}}else{'parse ok'}
$bytes=[IO.File]::ReadAllBytes('src/kakao_mcp/qt_uia.ps1');"bom $($bytes[0]) $($bytes[1]) $($bytes[2])"
