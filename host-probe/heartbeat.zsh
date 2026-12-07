#!/bin/zsh
# Print one line every few seconds: time, SSH round trip (ms) or FAIL, QEMU %CPU.
# Uses a separate SSH connection (no ControlMaster) so a stuck master does not hide a live guest.
# Usage: host-probe/heartbeat.zsh [interval_s] >> log
root="${0:A:h:h}"
while true; do
  t0=$(perl -MTime::HiRes=time -e 'printf "%d", time*1000')
  if timeout 10 ssh -p 2222 -i "$root/deps/ssh/vm_ed25519" -o IdentitiesOnly=yes -o ControlMaster=no -o ControlPath=none \
       -o UserKnownHostsFile="$root/deps/ssh/known_hosts" -o ConnectTimeout=8 -o LogLevel=ERROR \
       hvci@127.0.0.1 'cmd /c echo ok' >/dev/null 2>&1; then
    r="$(( $(perl -MTime::HiRes=time -e 'printf "%d", time*1000') - t0 )) ms"
  else r="FAIL"; fi
  pid=$(pgrep -f "qemu-system.*windows-hvci/qmp.sock" | head -1)
  echo "$(date +%H:%M:%S) ssh $r qemu-cpu $(ps -o %cpu= -p ${pid:-1} 2>/dev/null | tr -d ' ')%"
  sleep ${1:-3}
done
