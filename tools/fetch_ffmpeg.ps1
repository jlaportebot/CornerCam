# Downloads a Windows ffmpeg with gdigrab, dshow and libx264 (via the imageio-ffmpeg wheel)
# and prints its path. Used by CI so the build is reproducible and needs no external hosts.
param([string]$OutDir = "vendor")
$ErrorActionPreference = "Stop"
python -m pip install --quiet --upgrade imageio-ffmpeg
$exe = python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Copy-Item $exe (Join-Path $OutDir "ffmpeg.exe") -Force
$target = (Resolve-Path (Join-Path $OutDir "ffmpeg.exe")).Path
& (Join-Path $PSScriptRoot "embed_dpi_manifest.ps1") -Exe $target | Out-Host
$report = (& $target -hide_banner -devices 2>&1 | Out-String) + (& $target -hide_banner -encoders 2>&1 | Out-String)
foreach ($feature in "gdigrab", "dshow", "libx264") {
  if ($report -notmatch $feature) { throw "ffmpeg is missing $feature" }
}
Write-Output $target
