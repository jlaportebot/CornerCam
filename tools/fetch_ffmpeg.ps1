# Downloads a Windows ffmpeg with gdigrab, dshow and libx264 (via the imageio-ffmpeg wheel)
# and prints its path. Used by CI so the build is reproducible and needs no external hosts.
# Both versions are pinned: THIRD_PARTY_NOTICES.md names exactly this build, so change them together.
param([string]$OutDir = "vendor")
$ErrorActionPreference = "Stop"
$wheelVersion = "0.8.2"
$ffmpegBuild = "9.0.2-essentials_build-www.gyan.dev"
python -m pip install --quiet "imageio-ffmpeg==$wheelVersion"
$exe = python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Copy-Item $exe (Join-Path $OutDir "ffmpeg.exe") -Force
$target = (Resolve-Path (Join-Path $OutDir "ffmpeg.exe")).Path
& (Join-Path $PSScriptRoot "embed_dpi_manifest.ps1") -Exe $target | Out-Host
$report = (& $target -hide_banner -devices 2>&1 | Out-String) + (& $target -hide_banner -encoders 2>&1 | Out-String)
foreach ($feature in "gdigrab", "dshow", "libx264") {
  if ($report -notmatch $feature) { throw "ffmpeg is missing $feature" }
}
$version = & $target -hide_banner -version | Select-Object -First 1
if ($version -notmatch [regex]::Escape($ffmpegBuild)) { throw "unexpected ffmpeg build: $version" }
Write-Output $target
