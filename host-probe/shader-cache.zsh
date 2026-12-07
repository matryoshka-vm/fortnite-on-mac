#!/bin/zsh
# Snapshots of an app's D3DMetal shader cache, for reproducible shader-compile
# tests (2026-12-03). Since the shim fw-gputime-ctxexe2 every guest app has its
# own cache folder  $(getconf DARWIN_USER_CACHE_DIR)/d3dm/<exe>/ ; this script
# saves it, puts a saved state back, or empties it ("cold"), so the same match
# or replay can be replayed with an exactly known cache state.
#
#   host-probe/shader-cache.zsh status [exe]
#   host-probe/shader-cache.zsh list
#   host-probe/shader-cache.zsh save <name> [exe]     copy current cache -> snapshot
#   host-probe/shader-cache.zsh use  <name> [exe]     snapshot -> current cache
#   host-probe/shader-cache.zsh cold [exe]            move current cache aside (empty)
#
# exe defaults to FortniteClient-Win64-Shipping.e (the render server cuts names
# to 31 characters). Snapshots: vm/windows-hvci/shader-snapshots/<exe>/<name>/.
# Only while the app is NOT running (its render worker holds the files): the
# script refuses if a render worker with that context name exists.
# "use" and "cold" never delete: the replaced cache is kept as
# <name>-replaced-<time> in the snapshot folder.
set -e
root=${0:A:h:h}
cmd=${1:-status}
if [[ $cmd == save || $cmd == use ]]; then name=$2; exe=${3:-FortniteClient-Win64-Shipping.e}
else exe=${2:-FortniteClient-Win64-Shipping.e}; fi
cache="$(getconf DARWIN_USER_CACHE_DIR)d3dm/$exe"
snaps="$root/vm/windows-hvci/shader-snapshots/$exe"
mkdir -p "$snaps"

running() { ps -axo args | grep -v grep | grep -q -- "--worker-context-name ${exe[1,20]}" }
size() { [[ -d $1 ]] && du -sh "$1" | cut -f1 || echo "-" }
stamp=$(date +%Y%m%d-%H%M%S)

case $cmd in
  status)
    echo "cache  $cache  $(size $cache)"
    running && echo "app    RUNNING (render worker present)" || echo "app    not running"
    ;;
  list)
    for d in "$snaps"/*(N/); do echo "$(basename $d)  $(size $d)  $(stat -f %Sm -t '%F %T' $d)"; done
    ;;
  save)
    [[ -n $name ]] || { echo "usage: save <name> [exe]"; exit 1 }
    running && { echo "refused: $exe is running"; exit 2 }
    [[ -e "$snaps/$name" ]] && { echo "refused: snapshot $name exists"; exit 3 }
    cp -Rp "$cache" "$snaps/$name"
    echo "saved $cache -> $snaps/$name ($(size $snaps/$name))"
    ;;
  use|cold)
    running && { echo "refused: $exe is running"; exit 2 }
    if [[ $cmd == use ]]; then
      [[ -d "$snaps/$name" ]] || { echo "no snapshot $name"; exit 3 }
    fi
    [[ -d $cache ]] && mv "$cache" "$snaps/${name:-cold}-replaced-$stamp"
    if [[ $cmd == use ]]; then
      cp -Rp "$snaps/$name" "$cache"
      echo "cache = snapshot $name ($(size $cache)); previous kept as ${name}-replaced-$stamp"
    else
      echo "cache empty (cold); previous kept as cold-replaced-$stamp"
    fi
    ;;
  *) sed -n 2,20p $0; exit 1 ;;
esac
