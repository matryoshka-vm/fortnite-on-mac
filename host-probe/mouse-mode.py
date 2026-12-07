#!/usr/bin/env python3
"""Switch the running VM's pointer between absolute (USB tablet: seamless on
the desktop) and relative (USB mouse: games can turn freely; QEMU captures the
pointer on click, Ctrl+Alt+G releases it). Hot-plugs on the xHCI bus via QMP.

Usage: host-probe/mouse-mode.py relative|absolute|status
"""
import json, socket, sys
from pathlib import Path

SOCK = Path(__file__).resolve().parent.parent / "vm/windows-hvci/qmp.sock"


class Qmp:
    def __init__(self):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(10)
        self.s.connect(str(SOCK))
        self.f = self.s.makefile("rw")
        self.read()
        self.cmd("qmp_capabilities")

    def read(self):
        while True:
            m = json.loads(self.f.readline())
            if "event" not in m:
                return m

    def cmd(self, name, **args):
        self.f.write(json.dumps({"execute": name, "arguments": args}) + "\n")
        self.f.flush()
        r = self.read()
        if "error" in r:
            raise RuntimeError("%s: %s" % (name, r["error"].get("desc")))
        return r.get("return")


def pointer_devices(q):
    """QOM paths of USB tablets / mice (named and anonymous peripherals)."""
    found = []
    for base in ("/machine/peripheral", "/machine/peripheral-anon"):
        try:
            for e in q.cmd("qom-list", path=base):
                t = e.get("type", "")
                if t in ("child<usb-tablet>", "child<usb-mouse>"):
                    found.append((base + "/" + e["name"], t[6:-1]))
        except RuntimeError:
            pass
    return found


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "status"
    q = Qmp()
    devs = pointer_devices(q)
    if mode == "status":
        for p, t in devs:
            print(t, p)
        print(q.cmd("human-monitor-command", **{"command-line": "info mice"}).strip())
        return
    want = {"relative": "usb-mouse", "absolute": "usb-tablet"}[mode]
    if not any(t == want for _, t in devs):
        q.cmd("device_add", driver=want, id="ptr-" + mode)
    for p, t in devs:
        if t != want:
            q.cmd("device_del", id=p)
    print("now:", q.cmd("human-monitor-command", **{"command-line": "info mice"}).strip())
    if mode == "relative":
        print("Click into the QEMU window to capture the pointer; Ctrl+Alt+G releases it.")


if __name__ == "__main__":
    main()
