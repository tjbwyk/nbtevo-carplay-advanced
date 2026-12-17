#!/bin/ksh
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Foreground, opt-in, short stationary test on hu-omap. See docs/WAZE_6WA.md.
set -eu
fail() { echo "$*" >&2; exit 1; }
[ "$#" = 2 ] && [ "$1" = "--parked" ] || fail "Usage: ksh waze_6wa_test.sh --parked /absolute/path/to/cphud-waze"
daemon=$2
case "$daemon" in /*) ;; *) fail "An absolute path is required." ;; esac
[ -f "$daemon" ] && [ -x "$daemon" ] || fail "Missing executable."
dir=/dev/shmem
cfg=/var/opt/hmi/data/rw/carplaymenu
[ "$(cat "$cfg/hud_car" 2>/dev/null)" = 6wa ] || fail "Select BMW 6WA cluster first."
[ -f "$cfg/hud_guidance" ] || fail "Enable CarPlay directions first."
gate=$dir/cpa-waze-6wa.enabled
ctl=$dir/cphud_waze.ctl
state=$dir/cphud_waze.state
pidfile=$dir/cphud_waze.pid
for file in "$gate" "$ctl" "$state" "$pidfile" "$dir/waze_rec" /var/opt/aa-cp/waze_rec; do
    [ ! -e "$file" ] && [ ! -L "$file" ] || fail "Refusing existing Waze files or recording setup: $file"
done
umask 077
child=
owned_gate=no
owned_ctl=no
cleanup() {
    trap - EXIT INT TERM HUP
    [ "$owned_gate" = no ] || rm -f "$gate"
    [ "$owned_ctl" = no ] || rm -f "$ctl"
    if [ -n "$child" ]; then
        kill -TERM "$child" 2>/dev/null || :
        wait "$child" 2>/dev/null || :
        if [ ! -e "$pidfile" ]; then rm -f "$state"; fi
    fi
}
trap cleanup EXIT
trap 'exit 1' INT TERM HUP
(set -C; echo "1 $$" > "$ctl") || fail "Cannot acquire control file."
owned_ctl=yes
"$daemon" --hz 3 --log /dev/null &
child=$!
sleep 1
[ "$(cat "$pidfile" 2>/dev/null)" = "$child" ] || fail "Could not verify the sidecar PID."
(set -C; echo 1 > "$gate") || fail "Cannot enable Waze reader."
owned_gate=yes
echo "Stationary 6WA test active for up to 90 seconds. Keep Waze visible. Ctrl-C to stop."
left=90
while [ "$left" -gt 0 ]; do
    kill -0 "$child" 2>/dev/null || fail "Sidecar exited."
    sleep 1
    left=$((left - 1))
done
if [ -s "$state" ]; then echo "State file observed. Check the cluster visually."
else echo "No state file. Check the display and sidecar." >&2; exit 1; fi
