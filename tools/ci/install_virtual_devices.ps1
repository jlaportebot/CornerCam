# CI only: gives a headless Windows runner a webcam, a microphone and extra monitors
# so the real detection + capture code can be tested end to end.
#   - screen-capture-recorder: a DirectShow video device + a DirectShow audio device
#   - Unity Capture: a second DirectShow video device (webcam-like placeholder image)
#   - VB-CABLE: a real Windows audio driver whose "CABLE Output" is a recording device,
#     the same kind of endpoint as a laptop microphone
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

$unity = Get-File "https://github.com/schellingb/UnityCapture/raw/3ed54c325e0ad71afcf4f246c07e5e17b3d7f2d2/Install/UnityCaptureFilter64.dll" "UnityCaptureFilter64.dll"
$p = Start-Process regsvr32 -ArgumentList "/s", "`"$unity`"" -Wait -PassThru
Write-Output "Unity Capture regsvr32 exit: $($p.ExitCode)"

$nefZip = Get-File "https://github.com/nefarius/nefcon/releases/download/v1.21.0/nefcon_v1.21.0.zip" "nefcon.zip"
Expand-Archive $nefZip -DestinationPath (Join-Path $work "nefcon") -Force
$nefcon = Join-Path $work "nefcon\x64\nefconc.exe"

function Approve-DriverSigner($catalog) {
  $signer = (Get-AuthenticodeSignature $catalog).SignerCertificate
  $certFile = Join-Path $work ("signer-" + [IO.Path]::GetFileNameWithoutExtension($catalog) + ".cer")
  [IO.File]::WriteAllBytes($certFile, $signer.Export("Cert"))
  certutil -addstore -f TrustedPublisher $certFile | Out-Null
}

Set-Service Audiosrv -StartupType Automatic
Set-Service AudioEndpointBuilder -StartupType Automatic
$vbZip = Get-File "https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack45.zip" "vbcable.zip"
$vbDir = Join-Path $work "vbcable"
Expand-Archive $vbZip -DestinationPath $vbDir -Force
Approve-DriverSigner (Join-Path $vbDir "vbaudio_cable64_win10.cat")
& $nefcon --create-device-node --hardware-id "VBAudioVACWDM" --class-name MEDIA --class-guid "4d36e96c-e325-11ce-bfc1-08002be10318"
Write-Output "VB-CABLE create-device-node exit: $LASTEXITCODE"
& $nefcon --install-driver --inf-path (Join-Path $vbDir "vbMmeCable64_win10.inf")
Write-Output "VB-CABLE install-driver exit: $LASTEXITCODE"
Start-Service AudioEndpointBuilder, Audiosrv
Get-Service Audiosrv, AudioEndpointBuilder | Format-Table Name, Status

if ($ExtraMonitors -gt 0) {
  $vddZip = Get-File "https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/download/24.10.27/VirtualDisplayDriver-x64.zip" "vdd.zip"
  Expand-Archive $vddZip -DestinationPath (Join-Path $work "vdd") -Force
  $driverDir = Join-Path $work "vdd\VirtualDisplayDriver"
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

# A fresh runner profile has the per-user camera/microphone privacy switches unset, which
# blocks desktop apps from opening WDM microphones ("Could not set audio only options").
# Real PCs have these set by the user; CornerCam detects and explains a Deny.
$consent = "Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
foreach ($capability in "microphone", "webcam") {
  foreach ($key in "HKLM:\$consent\$capability", "HKCU:\$consent\$capability", "HKCU:\$consent\$capability\NonPackaged") {
    New-Item -Path $key -Force | Out-Null
    Set-ItemProperty -Path $key -Name Value -Value "Allow"
  }
}
Write-Output "Camera and microphone access allowed for desktop apps"
