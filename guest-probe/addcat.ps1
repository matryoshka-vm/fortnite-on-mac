# Registers the Microsoft catalogs of build 29680 (Client-Features package) so
# that the 29680 XInput1_4/XInput9_1_0/dinput8/opengl32/glu32 copies in
# System32 verify as Microsoft-signed (they are catalog-signed, not embedded).
# Run in an elevated PowerShell inside the VM:
#   powershell -ExecutionPolicy Bypass -File C:\Users\Public\addcat.ps1
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class Cat {
  [DllImport("wintrust.dll", SetLastError=true)] public static extern bool CryptCATAdminAcquireContext(out IntPtr h, ref Guid subsys, uint flags);
  [DllImport("wintrust.dll", SetLastError=true, CharSet=CharSet.Unicode)] public static extern IntPtr CryptCATAdminAddCatalog(IntPtr h, string path, string member, uint flags);
  [DllImport("wintrust.dll")] public static extern bool CryptCATAdminReleaseCatalogContext(IntPtr h, IntPtr ci, uint flags);
  [DllImport("wintrust.dll")] public static extern bool CryptCATAdminReleaseContext(IntPtr h, uint flags);
}
"@
$h = [IntPtr]::Zero
# System catalog subsystem (CatRoot\{F750E6C3-...}); with no GUID the catalogs
# land in the driver subsystem {127D0A1D-...}, which file signature checks of
# System32 files do not consult.
$sys = [Guid]"F750E6C3-38EE-11D1-85E5-00C04FC295EE"
if (-not [Cat]::CryptCATAdminAcquireContext([ref]$h, [ref]$sys, 0)) { "acquire failed " + [Runtime.InteropServices.Marshal]::GetLastWin32Error(); exit 1 }
foreach ($c in Get-ChildItem C:\Users\Public\cat-29680\*.cat) {
  $ci = [Cat]::CryptCATAdminAddCatalog($h, $c.FullName, $c.Name, 0)
  if ($ci -eq [IntPtr]::Zero) { "FAIL " + $c.Name + " err " + [Runtime.InteropServices.Marshal]::GetLastWin32Error() }
  else { "ok   " + $c.Name; [void][Cat]::CryptCATAdminReleaseCatalogContext($h, $ci, 0) }
}
[void][Cat]::CryptCATAdminReleaseContext($h, 0)
Start-Sleep 3
foreach ($n in "XInput1_4.dll","opengl32.dll","dinput8.dll","XInput9_1_0.dll","glu32.dll") {
  $s = Get-AuthenticodeSignature "C:\Windows\System32\$n"; "{0,-16} {1} {2}" -f $n, $s.Status, $s.SignatureType
}
