# Embeds a per-monitor DPI-aware manifest into ffmpeg.exe.
# Without it ffmpeg runs DPI-unaware: on a scaled display (125%, 150%...) and with
# monitors left of / above the primary, gdigrab rejects or mis-crops the physical-pixel
# rectangle CornerCam asks for. With it, ffmpeg and CornerCam agree on physical pixels.
param([Parameter(Mandatory = $true)][string]$Exe)
$ErrorActionPreference = "Stop"
$mt = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin" -Recurse -Filter mt.exe -ErrorAction SilentlyContinue |
  Where-Object { $_.FullName -match "\\x64\\" } | Sort-Object FullName -Descending | Select-Object -First 1
if (-not $mt) { throw "mt.exe (Windows SDK) not found" }
$manifest = Join-Path $PSScriptRoot "ffmpeg-dpi.manifest"
& $mt.FullName -nologo -manifest $manifest "-outputresource:$Exe;#1"
if ($LASTEXITCODE -ne 0) { throw "mt.exe failed with $LASTEXITCODE" }
& $Exe -hide_banner -version | Select-Object -First 1
if ($LASTEXITCODE -ne 0) { throw "ffmpeg no longer runs after embedding the manifest" }
