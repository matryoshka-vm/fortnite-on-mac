#!/bin/zsh
# Mac memory log for match reports (2026-12-03): every 5 s one line
#   HH:MM:SS free_MB compressor_MB swapins swapouts swap_used_MB
# to vm/windows-hvci/macmem-<date>.log while QEMU runs. match-report.py reads
# the swap-ins/outs of the match window from it (a swap-in = macOS had to read
# memory back from the SSD; during play that can stall).
cd "${0:A:h:h}"
out=vm/windows-hvci/macmem-$(date +%Y%m%d).log
while pgrep -x 'qemu-system-aarch64(\.[a-z0-9]+)?' >/dev/null; do
  v=$(vm_stat)
  pg=$(echo "$v" | awk '/page size of/ {print $8}')
  f=$(echo "$v" | awk '/Pages free/ {gsub(/\./,"",$3); print $3}')
  c=$(echo "$v" | awk '/occupied by compressor/ {gsub(/\./,"",$5); print $5}')
  si=$(echo "$v" | awk '/Swapins/ {gsub(/\./,"",$2); print $2}')
  so=$(echo "$v" | awk '/Swapouts/ {gsub(/\./,"",$2); print $2}')
  su=$(sysctl -n vm.swapusage | awk '{gsub(/M/,"",$6); print $6}')
  echo "$(date +%T) $((f*pg/1048576)) $((c*pg/1048576)) $si $so $su" >> $out
  sleep 5
done
