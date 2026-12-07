# Install the Triton (viogpu3d) driver package v0.6 from the attached zip.
$ErrorActionPreference = 'Continue'
powercfg.exe /change monitor-timeout-ac 0; powercfg.exe /change standby-timeout-ac 0
$src = Join-Path $PSScriptRoot 'VIOGPU3D-ARM64X-SIGNED.ZIP'
$dst = 'C:\Drivers\triton-0.6'
"--- display devices before"
Get-PnpDevice -Class Display -ErrorAction SilentlyContinue | Format-Table -AutoSize Status, FriendlyName, InstanceId | Out-String -Width 200
New-Item -ItemType Directory -Force $dst | Out-Null
Expand-Archive -Force $src $dst
"sha256 zip: " + (Get-FileHash -Algorithm SHA256 $src).Hash
$inf = Get-ChildItem -Recurse $dst -Filter viogpu3d.inf | Select-Object -First 1
"inf: $($inf.FullName)"
"--- catalog signature"
Get-AuthenticodeSignature (Join-Path $inf.DirectoryName 'viogpu3d.cat') | Format-List Status, StatusMessage, @{n='Signer';e={$_.SignerCertificate.Subject}} | Out-String -Width 200
"--- pnputil"
pnputil.exe /add-driver $inf.FullName /install
"pnputil exit $LASTEXITCODE"
Start-Sleep 15
"--- display devices after"
Get-PnpDevice -Class Display -ErrorAction SilentlyContinue | Format-Table -AutoSize Status, FriendlyName, InstanceId | Out-String -Width 200
Get-PnpDevice -Class Display -ErrorAction SilentlyContinue | ForEach-Object {
  $p = Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName DEVPKEY_Device_ProblemCode,DEVPKEY_Device_DriverVersion,DEVPKEY_Device_DriverInfPath -ErrorAction SilentlyContinue
  "$($_.FriendlyName): " + (($p | ForEach-Object { "$($_.KeyName -replace 'DEVPKEY_Device_','')=$($_.Data)" }) -join '  ')
}
"--- HVCI still running?"
$d = Get-CimInstance -Namespace root\Microsoft\Windows\DeviceGuard -ClassName Win32_DeviceGuard
"VBS $($d.VirtualizationBasedSecurityStatus) running [$($d.SecurityServicesRunning -join ',')]"
