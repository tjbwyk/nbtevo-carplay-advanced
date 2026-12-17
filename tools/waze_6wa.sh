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
        for t in ssh cmp mktemp od tr wc tee sed sha256sum curl; do
            command -v "$t" >/dev/null 2>&1 || { echo "Missing WSL dependency: $t"; exit 1; }
        done
        expected=3a911823a94bcc9b5cbf3cd32e79535c9d77279168cf81087bd96ba56560e878
        if [ ! -e cphud-waze ] && [ ! -L cphud-waze ]; then
            tmp=$(mktemp ./reader.XXXXXX)
            trap 'rm -f "$tmp"' 0
            curl -fsSL --proto '=https' --proto-redir '=https' --max-time 60 -o "$tmp" \
                https://raw.githubusercontent.com/ftojke/BMW-iDrive6-CarPlay-HUD/7c97af07140ea46ffa0be0f53171f42c56816b7f/build/cphud-waze
            echo "$expected  $tmp" | sha256sum -c -
            mv -n "$tmp" cphud-waze
        fi
        [ -f cphud-waze ] && [ ! -L cphud-waze ] || exit 1
        echo "$expected  cphud-waze" | sha256sum -c - ;;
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
