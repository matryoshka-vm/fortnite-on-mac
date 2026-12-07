#!/bin/zsh
# Run one 3DMark test in the guest over SSH and measure it on both sides.
#   host-probe/3dm-run.zsh <definition.3dmdef> <name> [trace_secs=0] [trace_delay=25]
# - starts 3DMarkCmd on the visible desktop (start /max, audio/systeminfo/online off)
# - Mac side: play-watch (FPS from the UMD Present lines, Apple GPU %, QEMU CPU)
#   for the whole run, QEMU "fence lat:" lines of the run window
# - optional WPR trace (guest-probe/cswitch.wprp) of trace_secs, trace_delay s after start
# - waits for 3DMarkCmd to exit, then prints the numeric fields of the XML export
# Results: guest C:\Users\Public\3dm\<name>.{log,xml,3dmark-result}[,.etl];
#          Mac vm/windows-hvci/3dm/<name>.{play.txt,fence.txt,xml}
cd "${0:A:h}/.."
def=$1; name=$2; tsecs=${3:-0}; tdelay=${4:-25}
[[ -z $def || -z $name ]] && { sed -n 2,10p $0; exit 2; }
out=vm/windows-hvci/3dm; mkdir -p $out
vm() { timeout ${T:-60} host-probe/vm "$@" 2>/dev/null | tr -d '\r'; }
log=$(ls -t vm/windows-hvci/gpu-fencelat*.log 2>/dev/null | head -1)
n0=$(wc -l < $log | tr -d ' ')
vm "New-Item -ItemType Directory -Force C:\\Users\\Public\\3dm | Out-Null; Remove-Item C:\\Users\\Public\\3dm\\$name.* -EA 0"
timeout 60 host-probe/vm-gui "cd /d \"C:\\Program Files\\UL\\3DMark\" && start \"\" /max 3DMarkCmd.exe --definition $def --audio off --systeminfo off --online off --log C:\\Users\\Public\\3dm\\$name.log --export C:\\Users\\Public\\3dm\\$name.xml -o C:\\Users\\Public\\3dm\\$name.3dmark-result ${EXTRA:-}" >/dev/null
t0=$(date +%s); echo "$name: started $(date +%T) ($def)"
host-probe/play-watch.zsh ${PLAY_SECS:-150} $out/$name.play.txt > /dev/null 2>&1 &
pw=$!
if (( tsecs > 0 )); then
  sleep $tdelay
  echo "trace ${tsecs}s at $(date +%T)"
  T=$((tsecs + 60)) vm "wpr -start C:\\Users\\Public\\cswitch.wprp -filemode; Start-Sleep $tsecs; wpr -stop C:\\Users\\Public\\3dm\\$name.etl | Out-Null; (Get-Item C:\\Users\\Public\\3dm\\$name.etl).Length"
fi
# wait for the export (3DMarkCmd writes the XML at the very end)
until [[ -n $(vm "if (Test-Path C:\\Users\\Public\\3dm\\$name.xml) { 'y' }") ]]; do
  sleep 15
  (( $(date +%s) - t0 > ${MAX_SECS:-1800} )) && { echo "timeout waiting for the result"; break; }
done
echo "done after $(( $(date +%s) - t0 )) s"
wait $pw 2>/dev/null
tail -n +$((n0 + 1)) $log | grep 'fence lat' > $out/$name.fence.txt
host-probe/vm -get "C:/Users/Public/3dm/$name.xml" $out/$name.xml 2>/dev/null
python3 - $out/$name.xml <<'EOF'
import sys, re
t = open(sys.argv[1], errors="replace").read()
seen = set()
for k, v in re.findall(r"<([A-Za-z0-9_]+)>([-0-9.]+)</\1>", t):
    if k in ("passIndex",) or (k, v) in seen: continue
    seen.add((k, v)); print("  %-50s %s" % (k, v))
EOF
tail -4 $out/$name.play.txt
awk '{print $4, $6, $10, $14}' $out/$name.fence.txt | sort -k2 -nr | head -5 | sed 's/^/  fence ring n render total: /'
