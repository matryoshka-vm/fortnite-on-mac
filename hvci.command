#!/bin/zsh
# Double-click (or open via "Windows HVCI.app" / Spotlight): starts the Windows 11
# HVCI VM (Secure Boot, VBS, memory integrity) in a full-screen QEMU window
# (FULLSCREEN=0 for a normal window). This Terminal window shows the
# start/restart log only while SHOW_TERMINAL=1; by default the window is made
# invisible right away (the log is in the file below anyway). It closes itself
# when Windows shuts down or the QEMU window is closed (QEMU exit code 0).
# After a QEMU error it becomes visible and stays open (KEEP_TERMINAL=1 keeps it
# open always).
#
# Sound: Windows audio plays on the Mac's default output, the Mac's default
# microphone is the Windows microphone (macOS asks Terminal for microphone access once).
# Standard since 2026-11-30 (TEST-NOTES / AGENTS.md "Update 2026-11-29 evening"):
# GPU path (Triton/Neptune/D3DMetal), 12 GB guest RAM locked (start-script
# defaults with GPU=1), relative mouse for games (click captures, Ctrl+Alt+G
# releases), QEMU binary .mainqos with the fence/frame logs that the
# measurement tools (hitch-recorder, play-watch) read. The log is also written
# to vm/windows-hvci/gpu-fencelat-std-<date>.log.
# Any variable can still be overridden from the shell, e.g. MOUSE=absolute.
cd "${0:A:h}" || exit 1
# Act on this script's own Terminal window (found by its tty), e.g.
# term_win 'set visible of w to false' (the statement is put into the script
# itself; 2026-12-06 fix: passing it as an argument only evaluated a string).
tty_dev=$(tty 2>/dev/null) || tty_dev=""
term_win() {
  [[ -n $tty_dev && $TERM_PROGRAM == Apple_Terminal ]] || return 0
  /usr/bin/osascript -e 'on run argv' -e 'tell application "Terminal"' \
    -e 'repeat with w in windows' -e 'try' \
    -e 'if tty of selected tab of w is (item 1 of argv) then' -e "$1" \
    -e 'end if' -e 'end try' -e 'end repeat' -e 'end tell' -e 'end run' \
    "$tty_dev" >/dev/null 2>>vm/windows-hvci/terminal-window.log
}
# close the window one second after this script (and its shell) have exited
term_close_later() {
  [[ -n $tty_dev && $TERM_PROGRAM == Apple_Terminal ]] || return 0
  nohup /usr/bin/osascript -e 'on run argv' -e 'delay 1' -e 'tell application "Terminal"' \
    -e 'repeat with w in windows' -e 'try' \
    -e 'if tty of selected tab of w is (item 1 of argv) then close w' \
    -e 'end try' -e 'end repeat' -e 'end tell' -e 'end run' "$tty_dev" \
    </dev/null >/dev/null 2>&1 &!
}
# Hide at once and again during the first ~10 s: when Terminal was not running
# before, it shows its window only after finishing its own start and undoes an
# early hide (seen 2026-12-06 07:55).
if [[ ${SHOW_TERMINAL:-0} != 1 ]]; then
  term_win 'set visible of w to false'
  ( for i in {1..10}; do sleep 1; term_win 'set visible of w to false'; done ) &!
fi
# Optional overrides for experiments, e.g. MEM=10G (one VAR=value per line):
ovr=vm/windows-hvci/start-overrides.env
if [[ -f $ovr ]]; then
  echo "Overrides aus $ovr:"; grep -v '^#' $ovr | sed 's/^/  /'
  set -a; source $ovr; set +a
fi
export GPU=${GPU:-1}
export GPU_HOSTMEM=${GPU_HOSTMEM:-4G}
export MOUSE=${MOUSE:-relative}
export QEMU_MAIN_QOS=${QEMU_MAIN_QOS:-1}
export QEMU_FENCE_LAT_LOG=${QEMU_FENCE_LAT_LOG:-1}
export QEMU_FRAME_LOG=${QEMU_FRAME_LOG:-1}
# .audio (2026-12-05) = .mainqos + coarse nested-S2 flush (off via
# HVF_S2FLUSH_FULL_LARGE=1 below, so flushes behave like .mainqos) + microphone
# capture in the CoreAudio backend + "hda dac/adc" and "coreaudio: capture" rate
# lines every 10 s while sound runs (sound out and mic in: AUDIO=1 in the start
# script). Back to the old binary: QEMU_BINARY=…/qemu-system-aarch64.mainqos AUDIO=0
export QEMU_BINARY=${QEMU_BINARY:-$PWD/build/hvci-runtime-gpu/qemu-system-aarch64.audio}
export HVF_S2FLUSH_FULL_LARGE=${HVF_S2FLUSH_FULL_LARGE:-1}   # only for older local builds; the published patch flushes this way by default
export AUDIO=${AUDIO:-1}
export FULLSCREEN=${FULLSCREEN:-1}
if pgrep -x 'qemu-system-aarch64(\.[a-z0-9]+)?' >/dev/null; then
  echo "Die VM läuft schon (QEMU-Prozess gefunden). Kein zweiter Start."
  term_close_later
  exit 0
fi
# a locked (mlocked) VM that just exited: wait until macOS released its pages
for i in {1..30}; do
  w=$(vm_stat | awk '/wired down/ {gsub(/\./,"",$4); print $4}')
  (( w < 400000 )) && break
  [[ $i == 1 ]] && echo "Warte, bis macOS den Speicher der letzten VM freigibt …"
  sleep 1
done
log="vm/windows-hvci/gpu-fencelat-std-$(date +%Y%m%d-%H%M).log"
echo "Log: $log"
./start-windows-hvci.zsh 2>&1 | tee "$log"
echo
rc=$(grep -a -o 'QEMU exit code [0-9]*' "$log" | tail -1 | awk '{print $4}')
if [[ "$rc" == 0 && "${KEEP_TERMINAL:-0}" != 1 ]]; then
  echo "VM beendet. Dieses Fenster schließt sich."
  term_close_later
  exit 0
fi
echo "VM beendet (QEMU exit code ${rc:-?}). Fenster bleibt offen. Log: $log"
term_win 'set visible of w to true'
term_win 'activate'
