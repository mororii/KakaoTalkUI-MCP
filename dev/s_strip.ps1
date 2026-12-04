# snippet: save a screenshot strip of the main window (right edge only: times and badges).
Add-Type -AssemblyName System.Drawing
$w=Main
$r=$w.Current.BoundingRectangle
$width=if($request.strip){[int]$request.strip}else{110}
$left=[int]($r.Right-$width-25);$top=[int]$r.Top;$h=[int]$r.Height
$bmp=[System.Drawing.Bitmap]::new($width,$h);$g=[System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($left,$top,0,0,[System.Drawing.Size]::new($width,$h));$g.Dispose()
$path=[IO.Path]::Combine([IO.Path]::GetDirectoryName($OutputPath),'main-strip.png')
$bmp.Save($path);$bmp.Dispose()
@{saved=$true;rect="$([int]$r.Left),$([int]$r.Top),$([int]$r.Width),$([int]$r.Height)"}
