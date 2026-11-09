# Temporary CI probe: real ffmpeg output on Windows for parser fixtures and sync measurement.
$f = $env:CORNERCAM_FFMPEG
Write-Output "=== version"; & $f -hide_banner -version 2>&1 | Select-Object -First 1
Write-Output "=== isync/fps_mode"; & $f -hide_banner -h full 2>&1 | Select-String -Pattern "isync|fps_mode" | Select-Object -First 3
foreach ($cam in "Unity Video Capture", "screen-capture-recorder") {
  Write-Output "=== list_options $cam"
  & $f -hide_banner -list_options true -f dshow -i "video=$cam" 2>&1 | Select-Object -First 40
}
Write-Output "=== ddagrab lavfi input"
& $f -hide_banner -loglevel verbose -f lavfi -i "ddagrab=output_idx=0:framerate=30,hwdownload,format=bgra" -frames:v 1 -f null - 2>&1 | Select-Object -Last 8
Write-Output "=== camera open with explicit mode (Unity 640x480@30)"
& $f -hide_banner -loglevel error -f dshow -video_size 640x480 -framerate 30 -i "video=Unity Video Capture" -frames:v 2 -f null - 2>&1 | Select-Object -Last 4
Write-Output "exit $LASTEXITCODE"
Write-Output "=== sync offset: copyts start times of gdigrab vs dshow camera vs mic"
$args1 = @("-hide_banner", "-loglevel", "error", "-y", "-copyts",
  "-f", "gdigrab", "-framerate", "30", "-i", "desktop",
  "-f", "dshow", "-use_wallclock_as_timestamps", "1", "-i", "video=Unity Video Capture",
  "-f", "dshow", "-use_wallclock_as_timestamps", "1", "-i", "audio=CABLE Output (VB-Audio Virtual Cable)",
  "-map", "0:v", "-map", "1:v", "-map", "2:a", "-c:v", "mjpeg", "-q:v", "10", "-c:a", "pcm_s16le", "-t", "3", "sync.mkv")
& $f @args1 2>&1 | Select-Object -Last 3
Write-Output "=== first packets per stream (framecrc: stream, dts, pts, duration, size)"
& $f -hide_banner -loglevel error -copyts -i sync.mkv -map 0 -c copy -f framecrc - 2>&1 | Select-String -Pattern "^#tb|^0,|^1,|^2," | Group-Object { $_.Line.Split(",")[0] } | ForEach-Object { $_.Group | Select-Object -First 3 }
