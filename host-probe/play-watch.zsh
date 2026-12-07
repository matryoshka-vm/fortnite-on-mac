#!/bin/zsh
# Measure a running game over SSH/host tools, without touching the guest UI.
# Every 2 s: Apple GPU utilisation (ioreg) and QEMU %CPU; at the end the
# Triton UMD "12.Present #N" lines (one per 256 frames, captured by the DBWIN
# listener in C:\Users\Public\dbwin.log) of the same window give the FPS.
# Usage: host-probe/play-watch.zsh [seconds=60] [outfile]
secs=${1:-60}
out=${2:-vm/windows-hvci/play-watch-$(date +%H%M%S).txt}
here=${0:A:h}
pid=$(pgrep -x 'qemu-system-aarch64(\.[a-z0-9]+)?' | head -1)
t0g=$($here/vm 'Get-Date -Format HH:mm:ss' | tr -d '\r')
{
  echo "# play-watch $(date '+%F %T') secs=$secs qemu=$pid guest-start=$t0g"
  echo "# time  tiler%  renderer%  device%  qemu%cpu"
  end=$((SECONDS + secs))
  while (( SECONDS < end )); do
    g=$(ioreg -r -d 1 -c IOAccelerator | grep -o '"\(Device\|Renderer\|Tiler\) Utilization %"=[0-9]*' | sed 's/.*=//' | tr '\n' ' ')
    c=$(ps -p $pid -o %cpu= | tr -d ' ')
    print "$(date +%T)  $g $c"
    sleep 2
  done
} | tee $out | awk 'NR>2 {t+=$2; r+=$3; d+=$4; c+=$5; n++} END {if (n) printf "mean: gpu device %.0f%%  renderer %.0f%%  tiler %.0f%%  qemu %.0f%% cpu (%d samples)\n", d/n, r/n, t/n, c/n, n}' | tee -a $out.summary
t1g=$($here/vm 'Get-Date -Format HH:mm:ss' | tr -d '\r')
$here/vm "Get-Content C:\\Users\\Public\\dbwin.log -Tail 3000 | Select-String 'Present #' | % Line" | tr -d '\r' |
  awk -v a=$t0g -v b=$t1g '
    function s(t, h) { split(t, h, /[:.]/); return h[1]*3600 + h[2]*60 + h[3] + ("0." h[4]) }
    { t = $1; if (substr(t,1,8) < a || substr(t,1,8) > b) next
      match($0, /#[0-9]+/); n = substr($0, RSTART+1, RLENGTH-1)
      if (pn != "" && n > pn) { f = (n-pn)/(s(t)-s(pt)); printf "fps %s  %.1f\n", t, f; sum += n-pn; dur += s(t)-s(pt) }
      pt = t; pn = n }
    END { if (dur) printf "fps mean over %.0f s: %.1f\n", dur, sum/dur; else print "fps: no Present lines in window" }' | tee -a $out
cat $out.summary >> $out; rm -f $out.summary
echo "log: $out"
