param([int]$Width = 0, [int]$Height = 0)
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Disp {
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
  public struct DEVMODE {
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmDeviceName;
    public short dmSpecVersion, dmDriverVersion, dmSize, dmDriverExtra;
    public int dmFields, dmPositionX, dmPositionY, dmDisplayOrientation, dmDisplayFixedOutput;
    public short dmColor, dmDuplex, dmYResolution, dmTTOption, dmCollate;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmFormName;
    public short dmLogPixels;
    public int dmBitsPerPel, dmPelsWidth, dmPelsHeight, dmDisplayFlags, dmDisplayFrequency;
    public int dmICMMethod, dmICMIntent, dmMediaType, dmDitherType, dmReserved1, dmReserved2, dmPanningWidth, dmPanningHeight;
  }
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern bool EnumDisplaySettings(string dev, int mode, ref DEVMODE dm);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int ChangeDisplaySettings(ref DEVMODE dm, int flags);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int ChangeDisplaySettingsEx(string dev, ref DEVMODE dm, IntPtr hwnd, int flags, IntPtr lp);
}
"@
$dm = New-Object Disp+DEVMODE; $dm.dmSize = [Runtime.InteropServices.Marshal]::SizeOf($dm)
[void][Disp]::EnumDisplaySettings("\\.\DISPLAY1", -1, [ref]$dm)
"current: $($dm.dmPelsWidth) x $($dm.dmPelsHeight) @ $($dm.dmBitsPerPel) bpp"
$modes = @(); $i = 0
while ([Disp]::EnumDisplaySettings("\\.\DISPLAY1", $i, [ref]$dm)) { $modes += "$($dm.dmPelsWidth)x$($dm.dmPelsHeight)"; $i++ }
"available: " + (($modes | Select-Object -Unique) -join ', ')
if ($Width -gt 0) {
  [void][Disp]::EnumDisplaySettings("\\.\DISPLAY1", -1, [ref]$dm)
  $dm.dmPelsWidth = $Width; $dm.dmPelsHeight = $Height; $dm.dmFields = 0x180000
  "set $Width x $Height -> " + [Disp]::ChangeDisplaySettingsEx("\\.\DISPLAY1", [ref]$dm, [IntPtr]::Zero, 1, [IntPtr]::Zero)
  [void][Disp]::EnumDisplaySettings("\\.\DISPLAY1", -1, [ref]$dm)
  "now: $($dm.dmPelsWidth) x $($dm.dmPelsHeight)"
}
