# CI only: gives a headless Windows runner a webcam, a microphone and extra monitors
# so the real detection + capture code can be tested end to end.
#   - screen-capture-recorder: a DirectShow video device + a DirectShow audio device
#   - Unity Capture: a second DirectShow video device (webcam-like placeholder image)
#   - Virtual Display Driver: an IddCx driver that adds real extra monitors
param([int]$ExtraMonitors = 1)
$ErrorActionPreference = "Stop"
$work = Join-Path $env:RUNNER_TEMP "vdev"
New-Item -ItemType Directory -Force -Path $work | Out-Null

function Get-File($url, $name) {
  $path = Join-Path $work $name
  Invoke-WebRequest -Uri $url -OutFile $path -UseBasicParsing
  return $path
}

$scr = Get-File "https://github.com/rdp/screen-capture-recorder-to-video-windows-free/releases/download/v0.13.3/Setup.Screen.Capturer.Recorder.v0.13.3.exe" "scr.exe"
$p = Start-Process $scr -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-" -Wait -PassThru
Write-Output "screen-capture-recorder installer exit: $($p.ExitCode)"

$unity = Get-File "https://github.com/schellingb/UnityCapture/raw/master/Install/UnityCaptureFilter64.dll" "UnityCaptureFilter64.dll"
$p = Start-Process regsvr32 -ArgumentList "/s", "`"$unity`"" -Wait -PassThru
Write-Output "Unity Capture regsvr32 exit: $($p.ExitCode)"

if ($ExtraMonitors -gt 0) {
  $vddZip = Get-File "https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/download/24.10.27/VirtualDisplayDriver-x64.zip" "vdd.zip"
  $nefZip = Get-File "https://github.com/nefarius/nefcon/releases/download/v1.21.0/nefcon_v1.21.0.zip" "nefcon.zip"
  Expand-Archive $vddZip -DestinationPath (Join-Path $work "vdd") -Force
  Expand-Archive $nefZip -DestinationPath (Join-Path $work "nefcon") -Force
  $driverDir = Join-Path $work "vdd\VirtualDisplayDriver"
  $nefcon = Join-Path $work "nefcon\x64\nefconc.exe"
  certutil -addstore -f root (Join-Path $driverDir "Virtual_Display_Driver.cer") | Out-Null
  certutil -addstore -f TrustedPublisher (Join-Path $driverDir "Virtual_Display_Driver.cer") | Out-Null
  New-Item -ItemType Directory -Force -Path "C:\VirtualDisplayDriver" | Out-Null
  $settings = Get-Content (Join-Path $driverDir "vdd_settings.xml") -Raw
  $settings = $settings -replace "<count>\d+</count>", "<count>$ExtraMonitors</count>"
  Set-Content -Path "C:\VirtualDisplayDriver\vdd_settings.xml" -Value $settings -Encoding utf8
  & $nefcon --create-device-node --hardware-id "Root\MttVDD" --class-name Display --class-guid "4D36E968-E325-11CE-BFC1-08002BE10318"
  Write-Output "create-device-node exit: $LASTEXITCODE"
  & $nefcon --install-driver --inf-path (Join-Path $driverDir "MttVDD.inf")
  Write-Output "install-driver exit: $LASTEXITCODE"
  Start-Sleep -Seconds 10
}
