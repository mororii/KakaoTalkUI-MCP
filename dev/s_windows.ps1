# dev probe: KakaoTalk's top-level windows (class, size; names are masked by the runner).
@(Windows | ForEach-Object {$c=$_.Current;$r=$c.BoundingRectangle;"$($c.ClassName -replace '_QMLTYPE_\d+','')|$($c.Name)|$([int]$r.Left),$([int]$r.Top),$([int]$r.Width)x$([int]$r.Height)|hwnd=$($c.NativeWindowHandle)|off=$($c.IsOffscreen)"})
