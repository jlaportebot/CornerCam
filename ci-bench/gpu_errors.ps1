$f = $env:CORNERCAM_FFMPEG
Write-Output "=== d3d11va on WARP (Microsoft vendor 0x1414)"
& $f -hide_banner -loglevel verbose -init_hw_device "d3d11va=warp:,vendor_id=0x1414" -f lavfi -i nullsrc -t 0.1 -f null - 2>&1 | Select-String -Pattern "d3d11|D3D|adapter|ail|rror|Using" | Select-Object -First 8
foreach ($src in "gfxcapture=monitor_idx=0:max_framerate=30", "gfxcapture=monitor_idx=0:max_framerate=30:display_border=0", "ddagrab=output_idx=0:framerate=30") {
  Write-Output "=== $src on WARP via filter_complex"
  & $f -hide_banner -loglevel verbose -init_hw_device "d3d11va=warp:,vendor_id=0x1414" -filter_hw_device warp -filter_complex "$src,hwdownload,format=bgra[v]" -map "[v]" -t 2 -y "g.mkv" 2>&1 | Select-String -Pattern "gfxcapture|ddagrab|ail|rror|Stream #0" | Select-Object -First 12
  & $f -hide_banner -i g.mkv 2>&1 | Select-String "Duration|Video:"
  Remove-Item g.mkv -ErrorAction SilentlyContinue
}
foreach ($enc in "h264_nvenc", "h264_qsv", "h264_amf", "h264_mf") {
  Write-Output "=== test encode $enc"
  $t = Measure-Command { & $f -hide_banner -loglevel error -f lavfi -i "color=s=1280x720:r=30:d=0.5" -c:v $enc -f null - 2>&1 | Select-Object -First 3 | Out-Host }
  Write-Output "took $([int]$t.TotalMilliseconds) ms, exit $LASTEXITCODE"
}
