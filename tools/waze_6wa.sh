#!/bin/sh
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
set -eu
umask 077
cd "$(dirname "$0")/.."
run() { sh ./carplay-advanced.sh "$@"; }
confirm() {
    printf 'Parked, stable power, %s. Type %s to continue: ' "$1" "$2"
    IFS= read -r reply && [ "$reply" = "$2" ] || { echo 'Cancelled.'; exit 1; }
}
case "${1:-}" in
    prepare)
        for t in ssh cmp mktemp od tr wc tee sed sha256sum; do
            command -v "$t" >/dev/null 2>&1 || { echo "Missing WSL dependency: $t"; exit 1; }
        done
        HERE=$PWD
        SHA256=sha256sum
        die() { echo "$*" >&2; exit 1; }
        . "$HERE/tools/waze_6wa_host.sh"
        trial_reader
        echo 'European Waze reader verified (247 street characters). MOST sender and probe verified.' ;;
    check) run check ;;
    plan) run install --trial-6wa --dry-run ;;
    install)
        confirm 'CarPlay disconnected, no other plugins' INSTALL
        run install --trial-6wa --yes ;;
    test)
        confirm 'Apple Maps checked and ended, Waze turn card visible' TEST
        run status --trial-test ;;
    rollback)
        confirm 'test ended and CarPlay disconnected' ROLLBACK
        run uninstall --trial-6wa ;;
    verify) run status --trial-6wa ;;
    *) echo 'Usage: waze-6wa.cmd prepare|check|plan|install|test|rollback|verify'; exit 2 ;;
esac
