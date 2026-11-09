$f = $env:CORNERCAM_FFMPEG
foreach ($src in "ddagrab=output_idx=0:framerate=30", "gfxcapture=monitor_idx=0:max_framerate=30") {
  Write-Output "=== $src (lavfi input)"
  & $f -hide_banner -loglevel verbose -f lavfi -i "$src,hwdownload,format=bgra" -t 1 -f null - 2>&1 | Select-String -Pattern "ddagrab|gfxcapture|d3d11|D3D|DXGI|adapter|Fail|fail|error|Error" | Select-Object -First 15
}
Write-Output "=== d3d11va device creation"
& $f -hide_banner -loglevel verbose -init_hw_device d3d11va=dx -f lavfi -i nullsrc -t 0.1 -f null - 2>&1 | Select-String -Pattern "d3d11|D3D|adapter|Fail|fail|rror" | Select-Object -First 10
Write-Output "=== GPUs"
Get-CimInstance Win32_VideoController | Format-Table Name, AdapterRAM, DriverVersion -AutoSize
