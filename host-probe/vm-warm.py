#!/usr/bin/env python3
"""Read all guest RAM once (QMP pmemsave to /dev/null) so macOS decompresses
the VM's memory from its compressor. Measured 2026-11-22: QEMU 6753 MB
compressed -> 891 MB in 6 s. Usage: host-probe/vm-warm.py [size_gb=8]"""
import json, socket, sys
from pathlib import Path
sock = Path(__file__).resolve().parent.parent / "vm/windows-hvci/qmp.sock"
s = socket.socket(socket.AF_UNIX); s.settimeout(600); s.connect(str(sock))
f = s.makefile("rw"); f.readline()
def cmd(n, **a):
    f.write(json.dumps({"execute": n, "arguments": a}) + "\n"); f.flush()
    while True:
        m = json.loads(f.readline())
        if "event" not in m:
            return m
cmd("qmp_capabilities")
gb = int(sys.argv[1]) if len(sys.argv) > 1 else 8
print(cmd("pmemsave", val=0x40000000, size=gb << 30, filename="/dev/null"))
