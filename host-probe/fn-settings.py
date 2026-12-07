#!/usr/bin/env python3
"""Fortnite video settings from outside the game (2026-12-03).

  host-probe/fn-settings.py show                 menu view of GameUserSettings.ini
  host-probe/fn-settings.py set textures=epic shadows=high res3d=100 ...
  host-probe/fn-settings.py verify               ini vs. what the game applied (log)
  host-probe/fn-settings.py names                all setting names and values

GameUserSettings.ini (C:\\Users\\hvci\\AppData\\Local\\FortniteGame\\Saved\\Config\\
WindowsClient) is the user's own settings file, not an anti-cheat file. Rules:
 - `set` only while Fortnite is closed (the game rewrites the file on exit);
   it refuses otherwise.
 - every `set` first keeps a copy in the guest (.bak-<time>-fnsettings) and on
   the Mac (vm/windows-hvci/fn-settings/), changes only the named keys and
   keeps encoding (UTF-8, no BOM) and CRLF line ends.
 - after the next game start, `verify` (and the match report) shows what the
   game really applied; the user can also check the in-game menu.
The table below maps menu entries (German comments in the report are made by
the agent) to ini keys; extend it when a new menu entry is found.
"""
import datetime as dt, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VM = os.path.join(ROOT, "host-probe", "vm")
INI_W = r"C:\Users\hvci\AppData\Local\FortniteGame\Saved\Config\WindowsClient\GameUserSettings.ini"
LOG_W = r"C:\Users\hvci\AppData\Local\FortniteGame\Saved\Logs\FortniteGame.log"
KEEP = os.path.join(ROOT, "vm/windows-hvci/fn-settings")

Q4 = {"low": 0, "medium": 1, "high": 2, "epic": 3}            # Low/Medium/High/Epic groups
QOFF = {"off": 0, "medium": 1, "high": 2, "epic": 3}          # Off/Medium/High/Epic (shadows)
ONOFF = {"off": "False", "on": "True"}

# name: (menu label, [(section, key)], value map or None for numbers, note)
S = {
    "mode":        ("Rendering Mode", [("D3DRHIPreference", "PreferredFeatureLevel")],
                    {"performance": "es31", "dx12": "sm6"}, "restart of the game needed"),
    "window":      ("Window Mode", [("FortGameUserSettings", "PreferredFullscreenMode"),
                                    ("FortGameUserSettings", "LastConfirmedFullscreenMode")],
                    {"fullscreen": "0", "windowedfullscreen": "1", "windowed": "2"}, ""),
    "vsync":       ("Vsync", [("FortGameUserSettings", "bUseVSync")], ONOFF, ""),
    "fps":         ("Frame Rate Limit", [("FortGameUserSettings", "FrameRateLimit")], None,
                    "0 = unlimited, e.g. 60, 120"),
    "fps_lobby":   ("(lobby frame limit)", [("FortGameUserSettings", "FrontendFrameRateLimit")], None, ""),
    "brightness":  ("Brightness", [("FortGameUserSettings", "DisplayGamma")], None, "2.2 = 100 %"),
    "motionblur":  ("Motion Blur", [("FortGameUserSettings", "bMotionBlur")], ONOFF, ""),
    "aa":          ("Anti-Aliasing & Super Resolution", [("FortGameUserSettings", "FortAntiAliasingMethod")],
                    {"off": "None", "fxaa": "FXAA", "taa": "TAA", "tsr": "TSR", "tsrepic": "TSREpic"},
                    "menu names; other values (DLSS, XeSS …) not offered on this GPU"),
    "aa_quality":  ("(AA quality group)", [("ScalabilityGroups", "sg.AntiAliasingQuality")], Q4, ""),
    "tsr":         ("Temporal Super Resolution", [("FortGameUserSettings", "TemporalSuperResolutionQuality")],
                    None, "Recommended (picks the 3D resolution itself: 50 % at 3456x2170, slider greyed), Performance, Balanced, Quality, Native, Custom (slider = res3d) – only with aa=tsr"),
    "res3d":       ("(Minimum) 3D Resolution", [("ScalabilityGroups", "sg.ResolutionQuality"),
                                                ("FortGameUserSettings", "NeverUpscaledResolutionQuality"),
                                                ("FortGameUserSettings", "PotentiallyUpscaledResolutionQuality")],
                    None, "percent per axis"),
    "dynres":      ("Dynamic 3D Resolution", [("FortGameUserSettings", "bUseDynamicResolution")], ONOFF, ""),
    "nanite":      ("Nanite Virtualized Geometry", [("FortGameUserSettings", "bUseNanite")], ONOFF, "DX12 only"),
    "gi":          ("Global Illumination", [("ScalabilityGroups", "sg.GlobalIlluminationQuality"),
                                            ("FortGameUserSettings", "DesiredGlobalIlluminationQuality")],
                    QOFF, "Lumen at high levels (expensive)"),
    "reflections": ("Reflections", [("ScalabilityGroups", "sg.ReflectionQuality"),
                                    ("FortGameUserSettings", "DesiredReflectionQuality")], QOFF, ""),
    "shadows":     ("Shadows", [("ScalabilityGroups", "sg.ShadowQuality")], QOFF, ""),
    "viewdist":    ("View Distance", [("ScalabilityGroups", "sg.ViewDistanceQuality")],
                    {"near": 0, "medium": 1, "far": 2, "epic": 3}, ""),
    "textures":    ("Textures", [("ScalabilityGroups", "sg.TextureQuality")], Q4, "Epic data installed 2026-12-03"),
    "effects":     ("Effects", [("ScalabilityGroups", "sg.EffectsQuality")], Q4, ""),
    "post":        ("Post Processing", [("ScalabilityGroups", "sg.PostProcessQuality")], Q4, ""),
    "meshes":      ("Meshes (Performance mode)", [("PerformanceMode", "MeshQuality")],
                    {"low": 0, "high": 2}, "game writes 2 for High"),
    "foliage":     ("(not in menu) foliage group", [("ScalabilityGroups", "sg.FoliageQuality")], Q4, ""),
    "shading":     ("(not in menu) shading group", [("ScalabilityGroups", "sg.ShadingQuality")], Q4, ""),
    "landscape":   ("(not in menu) landscape group", [("ScalabilityGroups", "sg.LandscapeQuality")], Q4, ""),
    "grass":       ("(not in menu) grass", [("FortGameUserSettings", "bShowGrass")], ONOFF, ""),
    "showfps":     ("Show FPS", [("FortGameUserSettings", "bShowFPS")], ONOFF, ""),
    "gpucrashdbg": ("Use GPU Crash Debugging", [("FortGameUserSettings", "bUseGPUCrashDebugging"),
                                                ("D3DRHIPreference", "bUseGPUCrashDebugging")], ONOFF, ""),
    "energy_focus": ("(not in menu) energy saving on focus loss",
                     [("FortGameUserSettings", "bIsEnergySavingEnabledFocusLoss")], ONOFF,
                     "limits FPS when the game window loses focus"),
    "energy_idle": ("(not in menu) energy saving when idle",
                    [("FortGameUserSettings", "bIsEnergySavingEnabledIdle")], ONOFF, ""),
}


def vm(cmd):
    return subprocess.run([VM, cmd], capture_output=True, text=True, timeout=120).stdout.replace("\r", "")


def running():
    return "FortniteClient" in vm("Get-Process FortniteClient* -EA 0 | % Name")


def fetch():
    os.makedirs(KEEP, exist_ok=True)
    tmp = os.path.join(tempfile.mkdtemp(), "GameUserSettings.ini")
    subprocess.run([VM, "-get", INI_W.replace("\\", "/"), tmp], capture_output=True, timeout=120, check=True)
    return open(tmp, "rb").read().decode("utf-8")


def sections(text):
    """{(section_short, key): value} with section_short = last part of the header."""
    out, sec = {}, ""
    for line in text.split("\r\n"):
        m = re.match(r"\[(.*)\]$", line)
        if m:
            sec = m[1].split(".")[-1]
            continue
        if "=" in line and not line.startswith(";"):
            k, v = line.split("=", 1)
            out.setdefault((sec, k), v)
    return out


def label(name, raw):
    vals = S[name][2]
    if not vals or raw is None:
        return raw
    for k, v in vals.items():
        if str(v) == raw or (raw.replace(".000000", "") == str(v)):
            return k
    return raw


def show(text):
    d = sections(text)
    print(f"{'name':13} {'menu':38} {'value':22} ini")
    for n, (menu, keys, vals, note) in S.items():
        raws = [d.get(k) for k in keys]
        print(f"{n:13} {menu:38} {str(label(n, raws[0])):22} "
              + ", ".join(f"{k[1]}={r}" for k, r in zip(keys, raws)) + (f"   ({note})" if note else ""))


def do_set(args):
    if running():
        sys.exit("refused: Fortnite is running (close it first; the game rewrites the file on exit)")
    text = fetch()
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    open(os.path.join(KEEP, f"GameUserSettings-{stamp}-before.ini"), "w", newline="").write(text)
    lines = text.split("\r\n")
    for a in args:
        n, _, v = a.partition("=")
        if n not in S:
            sys.exit(f"unknown name {n}; see `names`")
        menu, keys, vals, _ = S[n]
        if vals:
            if v.lower() not in vals:
                sys.exit(f"{n}: value must be one of {list(vals)}")
            raw = str(vals[v.lower()])
        else:
            raw = v
        for sec, key in keys:
            if key.endswith("UpscaledResolutionQuality"):
                rv = f"{float(raw):.6f}"
            elif key == "FrameRateLimit" or key == "DisplayGamma":
                rv = f"{float(raw):.6f}"
            else:
                rv = raw
            cur, hit = "", False
            for i, line in enumerate(lines):
                m = re.match(r"\[(.*)\]$", line)
                if m:
                    cur = m[1].split(".")[-1]
                elif cur == sec and line.startswith(key + "="):
                    lines[i] = f"{key}={rv}"
                    hit = True
                    break
            if not hit:
                sys.exit(f"{n}: key {sec}/{key} not found in the file (nothing written)")
            print(f"set {n:12} {sec}/{key} = {rv}")
    new = "\r\n".join(lines)
    loc = os.path.join(KEEP, f"GameUserSettings-{stamp}-after.ini")
    open(loc, "w", newline="").write(new)
    vm(f'Copy-Item "{INI_W}" "{INI_W}.bak-{stamp}-fnsettings" -Force')
    r = subprocess.run([VM, "-cp", loc, INI_W], capture_output=True, text=True, timeout=120)
    if r.returncode:
        sys.exit("upload failed: " + r.stderr)
    back = fetch()
    if back != new:
        sys.exit("verification failed: the file in the guest differs from what was written")
    print(f"written and read back OK; backup {INI_W}.bak-{stamp}-fnsettings; copies in {KEEP}")


def verify():
    text = fetch()
    show(text)
    raw = vm(f'Select-String -Path "{LOG_W}" -Pattern "Section \\[\\w+@\\d+\\] File \\[Scalability\\]|'
             f'Applied r.ScreenPercentage|with Feature Level .* will be used|LogLoad: LoadMap" | % Line')
    last_map = max((i for i, l in enumerate(raw.splitlines()) if "LoadMap" in l and "Frontend" not in l),
                   default=None)
    lines = raw.splitlines()
    scope = lines[last_map:] if last_map is not None else lines
    applied = {}
    for l in scope:
        m = re.search(r"Section \[(\w+)@(\d+)\]", l)
        if m:
            applied[m[1]] = m[2]
    sp = [l for l in scope if "ScreenPercentage" in l]
    fl = [l for l in lines if "Feature Level" in l]
    where = "since the last match load" if last_map is not None else "whole log (no match yet: lobby values!)"
    print(f"\napplied by the game ({where}):")
    print("  " + " ".join(f"{k}={v}" for k, v in sorted(applied.items())))
    if sp:
        print("  " + re.sub(r".*(Applied r.ScreenPercentage=[\d.]+).*", r"\1", sp[-1]))
    if fl:
        print("  " + re.sub(r".*(Feature Level \S+).*", r"\1", fl[-1]))
    d = sections(text)
    diff = [f"{g}: ini {d.get(('ScalabilityGroups', 'sg.' + g))} applied {v}" for g, v in applied.items()
            if d.get(("ScalabilityGroups", "sg." + g)) not in (None, v)]
    print("  differences: " + ("; ".join(diff) if diff else "none"))


cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
if cmd == "show":
    show(fetch())
elif cmd == "set":
    do_set(sys.argv[2:])
elif cmd == "verify":
    verify()
elif cmd == "names":
    for n, (menu, keys, vals, note) in S.items():
        print(f"{n:13} {menu:38} {list(vals) if vals else '<number>'}  {note}")
else:
    sys.exit(__doc__)
