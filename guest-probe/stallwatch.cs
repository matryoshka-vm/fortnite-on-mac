// stallwatch: detect guest-wide stalls without any game (2026-11-30).
// Build in the guest: csc /optimize+ /platform:anycpu /out:stallwatch.exe stallwatch.cs
// Usage: stallwatch <seconds> <out.txt> [spin_cpu=3]
// Two detectors, both high priority:
//   spin   a thread pinned to one vCPU reads the clock in a tight loop; a jump
//          >= 5 ms means that vCPU did not execute (host/hypervisor stall or
//          preemption by something above HIGH priority)
//   sleep  a thread doing Sleep(1); a wake-up >= 30 ms late means the timer
//          or the scheduler stalled
// Every event: UTC wall time of its start, detector, gap in ms. At the end a
// histogram per detector and the events grouped by second-of-minute.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

static class StallWatch
{
    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentThread();
    [DllImport("kernel32.dll")] static extern UIntPtr SetThreadAffinityMask(IntPtr h, UIntPtr mask);
    [DllImport("winmm.dll")] static extern uint timeBeginPeriod(uint ms);

    static readonly object lk = new object();
    static readonly List<string> events = new List<string>();
    static readonly Dictionary<string, int[]> hist = new Dictionary<string, int[]>();
    static readonly int[] edges = { 5, 10, 20, 50, 100, 200, 500, 1000 };
    static DateTime t0Utc; static long t0Ticks; static double tickMs;

    static DateTime WallAt(long ticks) { return t0Utc.AddMilliseconds((ticks - t0Ticks) * tickMs); }

    static void Record(string kind, long startTicks, double gapMs)
    {
        lock (lk) {
            int[] h; if (!hist.TryGetValue(kind, out h)) hist[kind] = h = new int[edges.Length + 1];
            int b = 0; while (b < edges.Length && gapMs >= edges[b]) b++;
            h[b]++;
            events.Add(string.Format("{0:HH:mm:ss.fff} {1} {2:F1} ms", WallAt(startTicks), kind, gapMs));
        }
    }

    static int Main(string[] args)
    {
        int secs = args.Length > 0 ? int.Parse(args[0]) : 300;
        string outp = args.Length > 1 ? args[1] : "stallwatch.txt";
        int cpu = args.Length > 2 ? int.Parse(args[2]) : 3;
        timeBeginPeriod(1);
        Process.GetCurrentProcess().PriorityClass = ProcessPriorityClass.High;
        t0Utc = DateTime.UtcNow; t0Ticks = Stopwatch.GetTimestamp(); tickMs = 1000.0 / Stopwatch.Frequency;
        long end = t0Ticks + (long)(secs * (double)Stopwatch.Frequency);
        long spinThr = (long)(5 / tickMs), sleepThr = (long)(30 / tickMs);

        var spin = new Thread(() => {
            SetThreadAffinityMask(GetCurrentThread(), (UIntPtr)(1UL << cpu));
            long prev = Stopwatch.GetTimestamp();
            while (prev < end) {
                long now = Stopwatch.GetTimestamp();
                if (now - prev >= spinThr) Record("spin", prev, (now - prev) * tickMs);
                prev = now;
            }
        });
        spin.Priority = ThreadPriority.Highest;
        var sleep = new Thread(() => {
            long prev = Stopwatch.GetTimestamp();
            while (prev < end) {
                Thread.Sleep(1);
                long now = Stopwatch.GetTimestamp();
                if (now - prev >= sleepThr) Record("sleep", prev, (now - prev) * tickMs);
                prev = now;
            }
        });
        sleep.Priority = ThreadPriority.Highest;
        spin.Start(); sleep.Start(); spin.Join(); sleep.Join();

        using (var w = new StreamWriter(outp, false)) {
            w.WriteLine("stallwatch {0} s from {1:HH:mm:ss} UTC, spin on cpu {2} (>= 5 ms), sleep(1) (>= 30 ms)", secs, t0Utc, cpu);
            foreach (var kv in hist)
                w.WriteLine("hist {0} <5/10/20/50/100/200/500/1000/+ ms: {1}", kv.Key, string.Join("/", kv.Value));
            var bySec = new int[60];
            foreach (var e in events) { w.WriteLine(e); bySec[int.Parse(e.Substring(6, 2))]++; }
            w.Write("events by second-of-minute:");
            for (int s = 0; s < 60; s++) if (bySec[s] > 0) w.Write(" :{0:D2}={1}", s, bySec[s]);
            w.WriteLine();
        }
        Console.WriteLine("done, {0} events -> {1}", events.Count, outp);
        return 0;
    }
}
