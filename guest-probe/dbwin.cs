// dbwin: passive OutputDebugString listener (the DBWIN_BUFFER protocol that
// DebugView uses). It does not attach to any process; programs that are not
// being debugged hand their OutputDebugString text to whoever owns the
// DBWIN_* objects of their session. Writes "time pid name: text" lines.
// Usage: dbwin.exe <logfile> [filter-substring]
// Build (guest): csc /platform:anycpu /out:dbwin.exe dbwin.cs
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

static class Dbwin
{
    [DllImport("kernel32", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern IntPtr CreateEventW(IntPtr sa, bool manual, bool initial, string name);
    [DllImport("kernel32", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern IntPtr CreateFileMappingW(IntPtr file, IntPtr sa, uint prot, uint hi, uint lo, string name);
    [DllImport("kernel32", SetLastError = true)]
    static extern IntPtr MapViewOfFile(IntPtr map, uint access, uint hi, uint lo, UIntPtr size);
    [DllImport("kernel32")] static extern bool SetEvent(IntPtr h);
    [DllImport("kernel32")] static extern uint WaitForSingleObject(IntPtr h, uint ms);

    static void Main(string[] a)
    {
        string log = a.Length > 0 ? a[0] : @"C:\Users\Public\dbwin.log";
        string filter = a.Length > 1 ? a[1] : null;
        IntPtr ready = CreateEventW(IntPtr.Zero, false, false, "DBWIN_BUFFER_READY");
        IntPtr data = CreateEventW(IntPtr.Zero, false, false, "DBWIN_DATA_READY");
        IntPtr map = CreateFileMappingW(new IntPtr(-1), IntPtr.Zero, 4 /* PAGE_READWRITE */, 0, 4096, "DBWIN_BUFFER");
        if (ready == IntPtr.Zero || data == IntPtr.Zero || map == IntPtr.Zero)
        {
            File.AppendAllText(log, "dbwin: cannot create DBWIN objects, error " + Marshal.GetLastWin32Error() + Environment.NewLine);
            return;
        }
        IntPtr view = MapViewOfFile(map, 4 /* FILE_MAP_READ */, 0, 0, new UIntPtr(4096));
        var names = new System.Collections.Generic.Dictionary<int, string>();
        var sw = new StreamWriter(log, true, Encoding.UTF8) { AutoFlush = true };
        sw.WriteLine(DateTime.Now.ToString("HH:mm:ss.fff") + " dbwin: listening (pid " + Process.GetCurrentProcess().Id + ")");
        while (true)
        {
            SetEvent(ready);
            if (WaitForSingleObject(data, 0xFFFFFFFF) != 0) continue;
            int pid = Marshal.ReadInt32(view);
            string text = Marshal.PtrToStringAnsi(new IntPtr(view.ToInt64() + 4)) ?? "";
            string name;
            if (!names.TryGetValue(pid, out name))
            {
                try { name = Process.GetProcessById(pid).ProcessName; } catch { name = "?"; }
                names[pid] = name;
            }
            if (filter != null && name.IndexOf(filter, StringComparison.OrdinalIgnoreCase) < 0 &&
                text.IndexOf(filter, StringComparison.OrdinalIgnoreCase) < 0) continue;
            sw.WriteLine(DateTime.Now.ToString("HH:mm:ss.fff") + " " + pid + " " + name + ": " + text.TrimEnd('\r', '\n'));
        }
    }
}
