#!/usr/bin/env python3
"""Live check while the user plays: is our side on time? One line per minute.

Usage: host-probe/live-watch.py [interval_s=60] [out_file]
Reads only host-side logs (no guest access, safe during the EAC start):
  - newest vm/windows-hvci/gpu-fencelat-std-*.log (QEMU stderr):
      "hda dac:" / "hda adc:" every 10 s  -> speaker / microphone data in %
                                              of what the guest needs, and
                                              "xfer fails" (data late)
      "frames:" every 10 s                 -> FPS as QEMU shows it
      "frame gap: … X ms"                  -> VM-wide pauses (worst one)
      "pso slow:"                          -> shaders compiled (not cached)
      "coreaudio:" errors / device changes -> printed at once
  - vm/windows-hvci/macmem-<date>.log (host-probe/mac-mem-log.zsh) ->
      Mac free memory (min) and pages read back from the SSD (swap-ins).
Column guide:
  spk%  speaker data delivered to the Mac (100 = complete)
  mic%  microphone data delivered to Windows (100 = complete; only while a
        program records, e.g. Fortnite voice chat)
  late  failed audio transfers (0 = nothing late)
  over  speaker ring overruns (Mac pulled too slowly; 1-2 at a stream start
        are normal)
  fps   mean of QEMU's 10-s FPS values
  gaps  VM pauses >= 150 ms, worst in ms
  pso   shaders compiled in this minute, longest in ms
  free  Mac free memory minimum (MB); swapin = pages read back from SSD
Verdict "ok" = audio >= 98 %, no late data, no pause >= 500 ms.
"""
import glob
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VM = os.path.join(ROOT, "vm", "windows-hvci")
interval = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
out = open(sys.argv[2], "a") if len(sys.argv) > 2 else None

RE_HDA = re.compile(r"hda (dac|adc): ([\d.]+) s: from backend (\d+) B/s, to guest (\d+) B/s "
                    r"\(want (\d+)\), xfer fails (\d+)")
RE_FRAMES = re.compile(r"frames: \S+ n \d+ fps ([\d.]+)")
RE_GAP = re.compile(r"frame gap: (\S+) ([\d.]+) ms")
RE_PSO = re.compile(r"pso slow: \S+ pid \d+ \w+ ([\d.]+) ms")


def newest(pattern):
    files = glob.glob(os.path.join(VM, pattern))
    return max(files, key=os.path.getmtime) if files else None


class Follow:
    def __init__(self, pattern):
        self.pattern, self.path, self.f = pattern, None, None

    def lines(self):
        p = newest(self.pattern)
        if p != self.path:
            self.path = p
            self.f = open(p, errors="replace") if p else None
            if self.f:
                self.f.seek(0, os.SEEK_END)
        if not self.f:
            return []
        data = self.f.read()
        return data.splitlines()


def emit(s):
    print(s, flush=True)
    if out:
        out.write(s + "\n")
        out.flush()


qemu = Follow("gpu-fencelat-std-*.log")
mem = Follow("macmem-*.log")
qemu.lines()   # open both logs now and start at their current end
mem.lines()
emit("time      spk%   mic%  late over  fps   gaps(>=150ms) worst  pso  longest  free_MB swapin  verdict")
last_swapin = None
while True:
    time.sleep(interval)
    st = dict(dac=[], adc=[], late=0, over=0, fps=[], gaps=[], pso=[], events=[])
    for ln in qemu.lines():
        m = RE_HDA.search(ln)
        if m:
            kind, secs, frm, to, want, fails = m.groups()
            want = int(want) or 1
            # dac: what the Mac pulled; adc: what reached the guest
            v = 100.0 * (int(frm) if kind == "dac" else int(to)) / want
            # < 10 %: stream started/stopped inside the window (nobody
            # recording / playing), not a delivery problem
            if v >= 10:
                st[kind].append(v)
            # hda-codec stats: +1 per failed transfer, +1000000 per output
            # ring overrun (guest wrote faster than the Mac pulled)
            st["late"] += int(fails) % 1000000
            st["over"] += int(fails) // 1000000
            continue
        m = RE_FRAMES.search(ln)
        if m:
            st["fps"].append(float(m.group(1)))
            continue
        m = RE_GAP.search(ln)
        if m:
            if float(m.group(2)) >= 150:
                st["gaps"].append(float(m.group(2)))
            continue
        m = RE_PSO.search(ln)
        if m:
            st["pso"].append(float(m.group(1)))
            continue
        if "coreaudio:" in ln and "capture" not in ln:
            st["events"].append(ln.split("coreaudio:", 1)[1].strip())
    free, swapin = [], None
    for ln in mem.lines():
        p = ln.split()
        if len(p) >= 4 and p[1].isdigit():
            free.append(int(p[1]))
            swapin = int(p[3])
    dsw = "-" if swapin is None or last_swapin is None else str(swapin - last_swapin)
    if swapin is not None:
        last_swapin = swapin

    def pct(v):
        return "%5.1f" % min(v) if v else "    -"
    audio = st["dac"] + st["adc"]
    bad = (audio and min(audio) < 98) or st["late"] or st["over"] > 2 or (st["gaps"] and max(st["gaps"]) >= 500)
    verdict = "CHECK" if bad else "ok"
    emit("%s %s  %s  %4d %4d  %4s  %4d %10s  %4d %8s  %7s %6s  %s" % (
        time.strftime("%H:%M:%S"), pct(st["dac"]), pct(st["adc"]),
        min(st["late"], 9999), min(st["over"], 9999),
        "%.0f" % (sum(st["fps"]) / len(st["fps"])) if st["fps"] else "-",
        len(st["gaps"]), "%.0f" % max(st["gaps"]) if st["gaps"] else "-",
        len(st["pso"]), "%.0f" % max(st["pso"]) if st["pso"] else "-",
        min(free) if free else "-", dsw, verdict))
    for e in st["events"][:5]:
        emit("          coreaudio: " + e)
