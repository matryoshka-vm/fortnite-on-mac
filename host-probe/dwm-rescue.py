#!/usr/bin/env python3
"""Bring the VM picture back when macOS locks out the Windows compositor's GPU queue.

Usage: host-probe/dwm-rescue.py [--dry-run] [--replay <qemu-log>]

Failure seen 2026-12-05 20:42:53 (TEST-NOTES "Live check during play"): a
Metal "Caused GPU Hang Error" in the render server of dwm.exe, after which
macOS ignores every further command buffer of that process
("kIOGPUCommandBufferCallbackErrorSubmissionsIgnored"). The QEMU window then
shows the same frame every 2 s while the game and the sound keep running.
A new dwm.exe (Windows restarts it by itself) gets a new render server and the
picture comes back.

Detection (host logs only, no guest access until it acts):
  - "virgl_render_server[PID] … npt: created Neptune context N (dwm.exe)" maps
    render-server pids to guest programs;
  - "gputime: pid PID … err N" (every 10 s per render server, shim
    fw-gputime) with N > 0 for a dwm.exe pid = that queue is failing.
Only the newest dwm.exe render server counts (older ones belong to a dwm that
was already replaced). Action: `host-probe/vm 'Stop-Process -Name dwm -Force'`, then check that a new
dwm runs. Each failing pid is handled once; at most 5 restarts per hour.
--dry-run only reports. --replay scans a finished log and reports what would
have been done (no action). Log: vm/windows-hvci/dwm-rescue.log.
"""
import glob
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VM = os.path.join(ROOT, "vm", "windows-hvci")
LOG = os.path.join(VM, "dwm-rescue.log")

RE_CTX = re.compile(r"virgl_render_server\[(\d+)\].*npt: created Neptune context \d+ \(([^)]*)\)")
RE_GT = re.compile(r"gputime: pid (\d+) .*?\berr (\d+)")
RE_TIME = re.compile(r"\b(\d\d:\d\d:\d\d)")

args = sys.argv[1:]
dry = "--dry-run" in args
replay = args[args.index("--replay") + 1] if "--replay" in args else None


def say(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(line, flush=True)
    if not replay:
        with open(LOG, "a") as f:
            f.write(line + "\n")


def notify(msg):
    subprocess.run(["osascript", "-e",
                    'display notification "%s" with title "Windows HVCI"' % msg],
                   capture_output=True)


def restart_dwm():
    cmd = [os.path.join(ROOT, "host-probe", "vm"),
           "Stop-Process -Name dwm -Force; Start-Sleep 5; "
           "'dwm now: ' + ((Get-Process dwm -EA 0).Id -join ',')"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
        return (r.stdout + r.stderr).strip().replace("\n", " ")
    except subprocess.TimeoutExpired:
        return "ssh timeout"


names = {}          # render-server pid -> guest program
latest_dwm = None   # render server of the newest dwm.exe (the one on screen)
handled = set()
actions = []        # times of restarts (for the hourly limit)
last_t = "?"


def note_ctx(pid, name):
    global latest_dwm
    names[pid] = name
    if name == "dwm.exe":
        latest_dwm = pid


def handle(line):
    global last_t
    m = RE_TIME.search(line)
    if m:
        last_t = m.group(1)
    m = RE_CTX.search(line)
    if m:
        note_ctx(m.group(1), m.group(2))
        return
    if "kIOGPUCommandBufferCallbackErrorHang" in line:
        say("seen: Metal GPU hang (log time ~%s)" % last_t)
        return
    m = RE_GT.search(line)
    if not m or int(m.group(2)) == 0:
        return
    pid, err = m.group(1), int(m.group(2))
    who = names.get(pid, "?")
    if who == "dwm.exe" and pid != latest_dwm:
        handled.add(pid)    # an old compositor's server (dwm restarted since)
        return
    if who != "dwm.exe" or pid in handled:
        if pid not in handled:
            say("render server %s (%s) reports %d failed command buffers - "
                "not the compositor, no action" % (pid, who, err))
            handled.add(pid)
        return
    handled.add(pid)
    if replay:
        say("REPLAY: would restart dwm at log time ~%s (render server %s, %d errors)"
            % (last_t, pid, err))
        return
    now = time.time()
    while actions and now - actions[0] > 3600:
        actions.pop(0)
    if len(actions) >= 5:
        say("dwm render server %s locked out, but 5 restarts in the last hour - "
            "stopping automatic action" % pid)
        notify("Bild eingefroren - automatische Rettung pausiert (5x/h)")
        return
    if dry:
        say("DRY RUN: would restart dwm now (render server %s, %d errors)" % (pid, err))
        return
    say("dwm render server %s locked out by macOS (%d errors) - restarting dwm" % (pid, err))
    notify("Bild eingefroren - starte Windows-Desktop (dwm) neu")
    actions.append(now)
    say("result: " + restart_dwm())


if replay:
    with open(replay, errors="replace") as f:
        for ln in f:
            handle(ln)
    sys.exit(0)

path, f = None, None
say("watching for a locked-out compositor%s" % (" (dry run)" if dry else ""))
while True:
    files = glob.glob(os.path.join(VM, "gpu-fencelat-std-*.log"))
    newest = max(files, key=os.path.getmtime) if files else None
    if newest != path:
        path = newest
        f = open(path, errors="replace")
        for ln in f:            # learn pid -> program from the whole log,
            m = RE_CTX.search(ln)   # act only on new lines
            if m:
                note_ctx(m.group(1), m.group(2))
        say("log %s, %d render servers known" % (os.path.basename(path), len(names)))
    for ln in f.read().splitlines():
        handle(ln)
    time.sleep(2)
