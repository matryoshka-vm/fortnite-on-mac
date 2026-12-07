#!/usr/bin/env python3
"""Hot-plug an ISO (or any image) read-only into the running VM as a USB
stick on the xHCI bus, so Windows mounts it as a drive -- no copy over SSH.

Usage: host-probe/attach-iso.py attach <file.iso> [id=iso0]
       host-probe/attach-iso.py detach [id=iso0]
       host-probe/attach-iso.py status
"""
import json, os, socket, sys
from pathlib import Path

SOCK = Path(__file__).resolve().parent.parent / "vm/windows-hvci/qmp.sock"


def qmp():
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(15)
    s.connect(str(SOCK))
    f = s.makefile("rw")
    f.readline()

    def cmd(name, **args):
        f.write(json.dumps({"execute": name, "arguments": args}) + "\n")
        f.flush()
        while True:
            m = json.loads(f.readline())
            if "event" not in m:
                if "error" in m:
                    raise RuntimeError("%s: %s" % (name, m["error"].get("desc")))
                return m.get("return")

    cmd("qmp_capabilities")
    return cmd


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ("attach", "detach", "status"):
        print(__doc__)
        return 2
    cmd = qmp()
    if a[0] == "status":
        print(cmd("human-monitor-command", **{"command-line": "info block"}))
        print(cmd("human-monitor-command", **{"command-line": "info usb"}))
        return 0
    if a[0] == "attach":
        path = os.path.abspath(a[1])
        if not os.path.isfile(path):
            print("no such file:", path)
            return 1
        ident = a[2] if len(a) > 2 else "iso0"
        cmd("blockdev-add", **{"node-name": ident + "-file", "driver": "file",
                                "filename": path, "read-only": True})
        cmd("blockdev-add", **{"node-name": ident, "driver": "raw",
                                "file": ident + "-file", "read-only": True})
        # A USB mass-storage device with a SCSI CD-ROM LUN: Windows mounts
        # ISO 9660/UDF only on CD/DVD devices (plain usb-storage shows a
        # 0-byte "Unknown" volume).
        # qemu-xhci has 4 ports (each USB 2 + USB 3). Without a port QEMU
        # picked a full-speed (12 Mb/s) hub port, i.e. ~1 MB/s.
        try:
            cmd("device_add", driver="usb-bot", id=ident + "-bot", port=os.environ.get("ISO_PORT", "4"))
        except RuntimeError as e:
            print("USB 3 port not available (%s); using any free port" % e)
            cmd("device_add", driver="usb-bot", id=ident + "-bot")
        cmd("device_add", driver="scsi-cd", id=ident + "-dev", drive=ident,
            bus=ident + "-bot.0")
        # A hot-plugged usb-bot waits with its USB attach until told, so the
        # guest does not enumerate it before the LUN exists.
        cmd("qom-set", path=ident + "-bot", property="attached", value=True)
        print("attached %s as USB DVD drive %s (%.0f MiB)" % (path, ident, os.path.getsize(path) / 2**20))
        return 0
    ident = a[1] if len(a) > 1 else "iso0"
    import time
    cmd("device_del", id=ident + "-bot")
    for _ in range(20):          # the block node is in use until the device is gone
        try:
            cmd("blockdev-del", **{"node-name": ident})
            break
        except RuntimeError:
            time.sleep(0.5)
    cmd("blockdev-del", **{"node-name": ident + "-file"})
    print("detached", ident)
    return 0


if __name__ == "__main__":
    sys.exit(main())
