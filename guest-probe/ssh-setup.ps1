$ErrorActionPreference = 'Continue'
$cap = Get-WindowsCapability -Online -Name 'OpenSSH.Server*'
"capability: $($cap.Name) $($cap.State)"
if ($cap.State -ne 'Installed') { Add-WindowsCapability -Online -Name $cap.Name | Format-List | Out-String }
Set-Service sshd -StartupType Automatic
Start-Service sshd
"sshd: $((Get-Service sshd).Status)"
$k = Get-Content (Join-Path $PSScriptRoot 'VMKEY.PUB')
$ak = "$env:ProgramData\ssh\administrators_authorized_keys"
Set-Content -Path $ak -Value $k -Encoding ascii
icacls.exe $ak /inheritance:r /grant "*S-1-5-32-544:F" /grant "SYSTEM:F" | Out-String
New-ItemProperty -Path 'HKLM:\SOFTWARE\OpenSSH' -Name DefaultShell -Value 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' -PropertyType String -Force | Out-Null
Get-NetFirewallRule -Name *OpenSSH* -ErrorAction SilentlyContinue | Select-Object Name,Enabled | Out-String
"user: $env:USERNAME"
