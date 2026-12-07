// Prints the Windows timer resolution (NtQueryTimerResolution, 100 ns units)
// and optionally holds timeBeginPeriod(1) for N seconds (-1 = forever): timer-res.exe [hold_s] [log]
// With HKLM\...\Session Manager\kernel GlobalTimerResolutionRequests=1 the 1 ms
// applies to all processes (the audio engine needs it, TEST-NOTES 2026-12-05).
using System; using System.IO; using System.Runtime.InteropServices; using System.Threading;
class T {
  [DllImport("ntdll.dll")] static extern int NtQueryTimerResolution(out uint min, out uint max, out uint cur);
  [DllImport("winmm.dll")] static extern uint timeBeginPeriod(uint p);
  static void Main(string[] a) {
    int hold = a.Length > 0 ? int.Parse(a[0]) : 0; var w = new StreamWriter(a.Length > 1 ? a[1] : @"C:\Users\Public\timer-res.txt") { AutoFlush = true };
    uint mn, mx, cur; NtQueryTimerResolution(out mn, out mx, out cur);
    w.WriteLine("timer resolution: coarsest " + mn / 1e4 + " ms, finest " + mx / 1e4 + " ms, current " + cur / 1e4 + " ms");
    if (hold != 0) { timeBeginPeriod(1); NtQueryTimerResolution(out mn, out mx, out cur); w.WriteLine("after timeBeginPeriod(1): current " + cur / 1e4 + " ms; holding " + hold + " s"); if (hold < 0) Thread.Sleep(Timeout.Infinite); Thread.Sleep(hold * 1000); }
  }
}
