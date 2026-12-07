#!/usr/bin/env python3
"""Deterministic report of one Fortnite match, built only from logs (2026-12-03).

  host-probe/match-report.py            # last match in FortniteGame.log
  host-probe/match-report.py --list     # all map loads of the current Fortnite log
  host-probe/match-report.py --match N  # N-th map load of --list (1 = first)

Sources (nothing is sampled live, so it also works after the user played
without telling):
  guest  C:\\Users\\hvci\\AppData\\Local\\FortniteGame\\Saved\\Logs\\FortniteGame.log
         (LoadMap, loading screens, match state, LogWindows resolution,
          "Applied r.ScreenPercentage", device profile, RHI feature level)
  guest  GameUserSettings.ini (quality values *now*; they can differ from the
         match if they were changed since)
  guest  C:\\Users\\Public\\dbwin.log "12.Present #N" (FPS, only if the DBWIN
         listener ran)
  host   newest vm/windows-hvci/gpu-fencelat*.log: "frames:" (display FPS per
         10 s), "frame gap:", "pso slow:", "gputime:" (GPU busy of the render
         worker with the most command buffers = the game)
Guest times are UTC, QEMU log times are Mac local time; the report shows Mac time.
Writes the report to vm/windows-hvci/matches/<date>-<HHMM>-<map>.txt and adds a
line to vm/windows-hvci/maps.tsv (map history: first time seen or not).
Do not run it while Easy Anti-Cheat is starting (it uses SSH into the guest).
"""
import datetime as dt, glob, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VM = os.path.join(ROOT, "host-probe", "vm")
FNLOG = r"C:\Users\hvci\AppData\Local\FortniteGame\Saved\Logs\FortniteGame.log"
INI = r"C:\Users\hvci\AppData\Local\FortniteGame\Saved\Config\WindowsClient\GameUserSettings.ini"
UTC_OFF = dt.timedelta(seconds=dt.datetime.now().astimezone().utcoffset().total_seconds())


def guest(ps):
    r = subprocess.run([VM, ps], capture_output=True, text=True, timeout=120)
    return r.stdout.replace("\r", "")


def fn_time(line):
    m = re.match(r"\[(\d{4})\.(\d\d)\.(\d\d)-(\d\d)\.(\d\d)\.(\d\d):(\d{3})\]", line)
    if not m:
        return None
    y, mo, d, h, mi, s, ms = map(int, m.groups())
    return dt.datetime(y, mo, d, h, mi, s, ms * 1000) + UTC_OFF   # -> Mac local


pat = ("LogLoad: LoadMap|LoadingScreen|Match State Changed|LogWindows:     resolution:|"
       "Applied r.ScreenPercentage|Applying CVar settings from Section|Selected Device Profile|with Feature Level .* will be used|Metadata set : buildversion")
raw = guest(f'Select-String -Path "{FNLOG}" -Pattern "{pat}" | % Line')
ev = [(fn_time(l), l) for l in raw.splitlines() if fn_time(l)]
loads = [(t, re.search(r"LoadMap: (\S+)", l).group(1)) for t, l in ev if "LogLoad: LoadMap" in l]
loads = [(t, m.split("?")[0].split("/", 1)[-1] if "//" not in m else m) for t, m in loads]
matches = [(t, m) for t, m in loads if "Frontend" not in m]

if "--list" in sys.argv:
    for i, (t, m) in enumerate(matches, 1):
        print(i, t.strftime("%F %T"), m)
    sys.exit(0)
if "--from" in sys.argv:   # manual window (Mac time HH:MM[:SS]), e.g. when the game log has no match
    today = dt.date.today()
    def hm(a):
        f = "%H:%M:%S" if a.count(":") == 2 else "%H:%M"
        return dt.datetime.combine(today, dt.datetime.strptime(a, f).time())
    t_load = hm(sys.argv[sys.argv.index("--from") + 1])
    mapname = "(manual window)"
    matches = [(t_load, mapname)]
elif not matches:
    sys.exit("no match (non-Frontend LoadMap) in the current FortniteGame.log; use --from HH:MM --to HH:MM")
else:
    idx = int(sys.argv[sys.argv.index("--match") + 1]) - 1 if "--match" in sys.argv else len(matches) - 1
    t_load, mapname = matches[idx]
mapname = re.sub(r"^[\d.:]+/", "", mapname)
after = [(t, l) for t, l in ev if t >= t_load]
t_start = t_load if "--from" in sys.argv else next((t for t, l in after if "HideLoadingScreen" in l), t_load)
t_end = hm(sys.argv[sys.argv.index("--to") + 1]) if "--to" in sys.argv else \
    next((t for t, l in after if t > t_start and ("ShowLoadingScreen" in l or
              "Match State Changed from InProgress" in l or
              ("LogLoad: LoadMap" in l and "Frontend" in l))), None)
if t_end is None:
    t_end = dt.datetime.now()
before = [l for t, l in ev if t <= t_start]
last = lambda key: next((l for l in reversed(before) if key in l), "-")
res = re.search(r"resolution: (\d+x\d+)", last("LogWindows:     resolution:"))
sp = re.search(r"ScreenPercentage=([\d.]+)", last("Applied r.ScreenPercentage"))
prof = re.search(r"Device Profile: \[(\S+)\]", last("Selected Device Profile"))
fl = re.search(r"Feature Level (\S+)", last("will be used"))
scal = {}
for l in before:      # scalability groups as applied by the game (last value wins)
    m = re.search(r"Section \[(\w+)@(\d+)\] File \[Scalability\]", l)
    if m:
        scal[m[1]] = m[2]
build = re.search(r'buildversion="([^"]+)"', raw)   # early log lines carry no time stamp

ini = guest(f'Select-String -Path "{INI}" -Pattern "^sg\\.|MeshQuality|bUseDynamicResolution|'
            f'ResolutionQuality|PreferredRHI|PreferredFeatureLevel|FrameRateLimit=|bUseNanite" | % Line')
ini = " ".join(l.strip() for l in ini.splitlines() if l.strip())

# Present-based FPS (DBWIN listener)
pres = guest('Get-Content C:\\Users\\Public\\dbwin.log -Tail 20000 | Select-String "12.Present #" | % Line')
pts = []
for l in pres.splitlines():
    m = re.match(r"(\d\d):(\d\d):(\d\d\.\d+) .*Present #(\d+)", l)
    if m:
        tt = dt.datetime.combine(t_start.date(), dt.time(int(m[1]), int(m[2]))) + \
             dt.timedelta(seconds=float(m[3])) + UTC_OFF
        pts.append((tt, int(m[4])))
pts = [p for p in pts if t_start <= p[0] <= t_end]
run = pts[-1:]
for p in reversed(pts[:-1]):      # last monotonic run only (the log spans days)
    if p[0] < run[-1][0] and p[1] < run[-1][1]:
        run.append(p)
    else:
        break
run.reverse()

# QEMU log (Mac local time, no date: same day assumed)
qlog = max(glob.glob(os.path.join(ROOT, "vm/windows-hvci/gpu-fencelat*.log")), key=os.path.getmtime)
def qt(hms):
    return dt.datetime.combine(t_start.date(), dt.datetime.strptime(hms[:8], "%H:%M:%S").time())
frames, gaps, pso, gpu, psow = [], [], {}, {}, {}
last_ts = None   # gputime lines carry no time stamp: use the last time-stamped QEMU line
for l in open(qlog, errors="replace"):
    m = re.search(r"(?:frames|frame gap|pso slow|fence slow): (\d\d:\d\d:\d\d)", l)
    if m:
        last_ts = m[1]
    inwin = last_ts is not None and t_start <= qt(last_ts) <= t_end
    m = re.search(r"frames: (\S+) n \d+ fps ([\d.]+) .*>=50ms (\d+), >=100ms (\d+)", l)
    if m and t_start <= qt(m[1]) <= t_end:
        frames.append((m[1][:8], float(m[2]), int(m[3]), int(m[4])))
    m = re.search(r"frame gap: (\S+) ([\d.]+) ms", l)
    if m and t_start <= qt(m[1]) <= t_end and float(m[2]) >= 300:
        gaps.append((m[1][:12], float(m[2])))
    m = re.search(r"pso slow: (\S+) pid (\d+)", l)
    if m and t_start <= qt(m[1]) <= t_end:
        pso[m[1][:5]] = pso.get(m[1][:5], 0) + 1
    m = re.search(r"gputime: pid (\d+) win [\d.]+s cbs (\d+) \(([\d.]+)/s\) busy ([\d.]+)%", l)
    if m and inwin:
        gpu.setdefault(m[1], []).append((int(m[2]), float(m[4]), l))
    # pipeline creations per 10-s window, not capped like the "pso slow" lines
    m = re.search(r"gputime-pso: pid (\d+) win [\d.]+s pso (\d+) .*ms sum (\d+) .*>= 30 ms: (\d+)", l)
    if m and inwin:
        a = psow.setdefault(m[1], [0, 0, 0])
        a[0] += int(m[2]); a[1] += int(m[4]); a[2] += int(m[3])
# the game = render worker with the most command buffers in the match window
game = max(gpu, key=lambda p: sum(c for c, _, _ in gpu[p])) if gpu else None
busy = [b for c, b, _ in gpu.get(game, []) if c > 3000]
pw = psow.get(game, [0, 0, 0])            # [creations, >=30 ms, ms sum]
cache = glob.glob(os.path.join(subprocess.run(["getconf", "DARWIN_USER_CACHE_DIR"], capture_output=True,
                  text=True).stdout.strip(), "d3dm", "FortniteClient*"))
cache_mb = sum(os.path.getsize(os.path.join(d, f)) for c in cache for d, _, fs in os.walk(c) for f in fs) / 2**20

out = []
P = out.append
P(f"# Match report {t_start:%F %H:%M} – {t_end:%H:%M} (Mac time)")
P(f"map          {mapname}")
P(f"build        {build[1] if build else '-'}")
P(f"desktop      {res[1] if res else '-'}   3D ScreenPercentage {sp[1] if sp else '-'}")
P(f"renderer     {prof[1] if prof else '-'} (feature level {fl[1] if fl else '-'})")
P("applied      " + (" ".join(f"{k}={v}" for k, v in sorted(scal.items())) or "-")
  + "  (scalability sections from the log, 0 low … 3 epic)")
P(f"ini now      {ini}")
dur = (run[-1][0] - run[0][0]).total_seconds() if len(run) > 1 else 0
if dur >= 30:
    ws = [((n1 - n0) / (t1 - t0).total_seconds(), (t1 - t0).total_seconds())
          for (t0, n0), (t1, n1) in zip(run, run[1:])]
    P(f"FPS Present  mean {(run[-1][1] - run[0][1]) / dur:.1f} over {dur:.0f} s; "
      f"time >= 55 fps {100 * sum(d for f, d in ws if f >= 55) / dur:.0f} %; "
      f"lowest window {min(f for f, d in ws):.1f}")
else:
    P("FPS Present  - (no DBWIN Present lines in the window; listener running?)")
core = [f for f in frames if (qt(f[0]) - t_start).total_seconds() >= 20]   # skip load-in
if core:
    v = [f[1] for f in core]
    P(f"FPS QEMU     mean {sum(v) / len(v):.1f} over {len(v)} x 10 s (from start+20 s); "
      f">= 55 fps in {sum(1 for x in v if x >= 55)}/{len(v)} windows; "
      f"intervals >=50 ms {sum(f[2] for f in core)}, >=100 ms {sum(f[3] for f in core)}")
P("gaps >=300ms " + (", ".join(f"{t} {ms:.0f}" for t, ms in gaps) or "none"))
P("slow PSO/min " + (" ".join(f"{k} {v}" for k, v in sorted(pso.items())) or "none")
  + "  (log lines, max 30 per 10 s)")
P(f"shaders      game worker: {pw[0]} pipeline creations, {pw[1]} of them >= 30 ms (= compiled, "
  f"not from cache), compile time {pw[2] / 1000:.1f} s; Fortnite shader cache now {cache_mb:.0f} MB")
if busy:
    P(f"GPU busy     game worker pid {game}: mean {sum(busy) / len(busy):.0f} %, "
      f"range {min(busy):.0f}–{max(busy):.0f} % ({len(busy)} loaded 10-s windows in the match)")
mm = os.path.join(ROOT, f"vm/windows-hvci/macmem-{t_start:%Y%m%d}.log")   # host-probe/mac-mem-log.zsh
if os.path.exists(mm):
    rows = []
    for l in open(mm):
        f = l.split()
        if len(f) == 6 and t_start <= qt(f[0]) <= t_end:
            rows.append([int(x) if x.isdigit() else x for x in f])
    if len(rows) > 1:
        P(f"Mac memory   swap-ins {rows[-1][3] - rows[0][3]}, swap-outs {rows[-1][4] - rows[0][4]} in the match; "
          f"free min {min(r[1] for r in rows)} MB, compressor max {max(r[2] for r in rows)} MB, "
          f"swap used {rows[-1][5]} MB")
P(f"sources      {qlog}; {FNLOG}")

# map history (one line per match; columns can be added at the end)
mt = os.path.join(ROOT, "vm/windows-hvci/maps.tsv")
HDR = ["match_start", "end", "map", "seen_before", "slow_pso_lines", "screen_pct", "renderer",
       "compiled_shaders", "pso_creations", "compile_s", "cache_MB"]
rows = [l.rstrip("\n").split("\t") for l in open(mt)][1:] if os.path.exists(mt) else []
rows = [r + ["-"] * (len(HDR) - len(r)) for r in rows]
key = f"{t_start:%F %H:%M}"
rows = [r for r in rows if r[0] != key]
seen = any(r[2] == mapname for r in rows if r[0] < key)
rows.append([key, f"{t_end:%H:%M}", mapname, "yes" if seen else "NEW", str(sum(pso.values())),
             sp[1] if sp else "-", prof[1] if prof else "-", str(pw[1]), str(pw[0]),
             f"{pw[2] / 1000:.1f}", f"{cache_mb:.0f}"])
rows.sort()
with open(mt, "w") as f:
    f.write("\t".join(HDR) + "\n" + "".join("\t".join(r) + "\n" for r in rows))
same = [r for r in rows if r[2] == mapname]
comp = sum(int(r[7]) for r in same if r[7].isdigit())
P(f"map history  {'seen before' if seen else 'FIRST TIME'}; this map: {len(same)} matches, "
  f"{comp} shaders compiled in the measured ones ({mt})")

text = "\n".join(out)
print(text)
os.makedirs(os.path.join(ROOT, "vm/windows-hvci/matches"), exist_ok=True)
fn = os.path.join(ROOT, "vm/windows-hvci/matches",
                  f"{t_start:%Y%m%d-%H%M}-{re.sub(r'[^A-Za-z0-9_]+', '_', mapname)[-40:]}.txt")
open(fn, "w").write(text + "\n")
print("saved", fn)
