#!/usr/bin/env python3
"""Send QMP commands to the running HVCI VM and print the replies.

Usage: host-probe/qmp.py query-status
       host-probe/qmp.py 'human-monitor-command command-line="info registers -a"'
       host-probe/qmp.py hmp 'info registers -a'        (shortcut for the above)
Times out after 5 s per reply, so it never hangs on a wedged QEMU.
"""
import json, socket, sys
from pathlib import Path

sock_path = Path(__file__).resolve().parent.parent / "vm/windows-hvci/qmp.sock"


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    if args[0] == "hmp":
        cmds = [{"execute": "human-monitor-command",
                 "arguments": {"command-line": " ".join(args[1:])}}]
    else:
        cmds = [{"execute": a} for a in args]
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    s.connect(str(sock_path))
    f = s.makefile("rw")
    json.loads(f.readline())  # greeting
    f.write(json.dumps({"execute": "qmp_capabilities"}) + "\n"); f.flush()
    f.readline()
    for c in cmds:
        f.write(json.dumps(c) + "\n"); f.flush()
        while True:
            reply = json.loads(f.readline())
            if "event" in reply:
                continue
            ret = reply.get("return", reply)
            print(ret if isinstance(ret, str) else json.dumps(ret, indent=1))
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())
