# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Sourced only on the computer by carplay-advanced.sh with a trial option.
# Compare independent reads. The stock driver's QNX path must be a regular file again after removal.
trial_compare() {
    [ -s "$2" ] && omap "/bin/cat $1" </dev/null > "$WORK/trial.read" && cmp -s "$WORK/trial.read" "$2" ||
        die "Verification failed for $1. Keep the backups and stop testing."
}

trial_seal() {
    trial_compare "$START_SCREEN" "$PRE/system$START_SCREEN"
    trial_compare "$MMIPOD" "$PRE/system$MMIPOD"
    (cd "$PRE" && $SHA256 "system$START_SCREEN" "system$MMIPOD" manifest.txt > SHA256SUMS &&
        $SHA256 -c SHA256SUMS) || die 'Cannot verify the local backup.'
    echo "${PRE##*/}" > "$LOCAL_BACKUPS/6wa-current.new" &&
        mv "$LOCAL_BACKUPS/6wa-current.new" "$LOCAL_BACKUPS/6wa-current" || die 'Cannot save backup reference.'
    ok "Verified local baseline in $PRE"
}

trial_baseline() {
    read -r base < "$LOCAL_BACKUPS/6wa-current" || die 'Use the original test folder with its BACKUP directory.'
    case "$base" in *[!0-9a-z-]*|'') die 'Invalid backup reference.' ;; esac
    baseline=$LOCAL_BACKUPS/$base
    (cd "$baseline" && $SHA256 -c SHA256SUMS) || die 'Backup checksum mismatch. Keep both copies for inspection.'
    trial_compare "$START_SCREEN" "$baseline/system$START_SCREEN"
}

trial_verify() {
    trial_baseline
    omap "/bin/ksh -c 'for f in $PLUGIN $SETTINGS $STAGE-waze $SHMEM/cphud_waze.state $SHMEM/cphud_waze.pid $SHMEM/cphud_waze.ctl $SHMEM/cpa-waze-6wa.enabled; do
        if [ -e \$f ] || [ -L \$f ]; then exit 1; fi
    done
    [ ! -L $START_SCREEN ] && [ ! -L $MMIPOD ]'" </dev/null || die 'Trial files or links still present, or connection lost.'
    trial_compare "$MMIPOD" "$baseline/system$MMIPOD"
    ok 'ROLLBACK VERIFIED: startup and original driver match the backup. Trial directories and links are absent.'
    say 'Check normal CarPlay after reconnecting. This file check cannot verify running processes.'
}

trial_active() {
    trial_baseline
    omap "/bin/ksh -c '[ -f $PLUGIN/trial-6wa ] && [ -L $MMIPOD ] && [ ! -f $PLUGIN/CarPlayMenu.manifest ] &&
        diff $MMIPOD $MMIPOD_WRAP >/dev/null'" </dev/null || die 'Trial inactive. After a reboot, run rollback to remove the remaining files.'
    trial_compare "$MMIPOD_BIN" "$baseline/system$MMIPOD"
    trial_compare "$PLUGIN/librghook.so" "$SRC/librghook-most.so"
    trial_compare "$PLUGIN/libcpprobe.so" "$SRC/libcpprobe.so"
}

# Detect incomplete extracts and mixed reader/sender revisions before the trial.
# Do not make removal or verification depend on the OCR package.
trial_check_file() {
    [ -f "$HERE/$1" ] && [ ! -L "$HERE/$1" ] || die "Missing $1. Extract the full branch ZIP."
    digest=$($SHA256 < "$HERE/$1") || die "Cannot read $1."
    [ "${digest%% *}" = "$2" ] || die "Wrong $1 checksum. Check the original ZIP."
}

trial_reader() {
    reader=$HERE/tools/ocr/cphud-waze-eu
    trial_check_file tools/ocr/cphud-waze-eu 883ddc648f1c1e59d68ee22fcc3504426056ac3d50458864c81c64c60ca42e95
    trial_check_file plugin/librghook-most.so 12191f3f74d59a78e27e62496cc2ccc87365020dfc998ef0f1091b79a0152fcd
    trial_check_file plugin/libcpprobe.so 2e87094d2303007628f446732e6a0044f0aa0361c6d62e0e273e13e336495622
}

trial_run() {
    trial_reader
    trial_active
    session=$STAGE-waze
    omap "/bin/ksh -c 'umask 077; mkdir $session'" </dev/null || die 'Cannot reserve a fresh temporary directory.'
    send "$reader" "$session/cphud-waze"
    send "$HERE/tools/waze_6wa_test.sh" "$session/run.sh"
    omap "/bin/ksh -c 'trap \"rm -f $session/run.sh $session/cphud-waze; rmdir $session\" 0
        chmod 700 $session/cphud-waze && /bin/ksh $session/run.sh --parked $session/cphud-waze'" </dev/null ||
        die 'Session interrupted. Wait for the timer and check the connection before rollback.'
    exit 0
}

trial_before() {
    case "$ACTION" in
        status)
            if [ "$TRIAL" = 2 ]; then trial_run; fi
            trial_verify
            exit 0 ;;
        install)
            trial_reader
            case "$KIND:$hmi_version" in id6:NBTevo_*) ;; *) die 'Trial needs a recognized NBT Evo iDrive 6.' ;; esac
            omap "/bin/ksh -c 'for f in $PLUGIN $SETTINGS $NBT_AAD_PLUGIN $LOCK; do
                if [ -e \$f ] || [ -L \$f ]; then exit 1; fi
            done
            [ -f $MMIPOD ] && [ ! -L $MMIPOD ]'" </dev/null || die 'Not a clean starting point or connection lost. Stop.' ;;
        uninstall)
            omap "/bin/ksh -c '[ -f $PLUGIN/trial-6wa ] && [ ! -f $PLUGIN/CarPlayMenu.manifest ]'" </dev/null ||
                die 'No trial marker or connection lost. Run verify if the trial has already been removed.' ;;
    esac
}

trial_after() {
    [ -n "$done_line" ] || die 'No commit confirmation. Verify state before proceeding.'
    if [ "$ACTION" = install ]; then
        [ "$backup_ok" = 1 ] || die 'Installed, but second backup incomplete. Disconnect CarPlay and run rollback.'
        trial_active
        ok 'Trial staged without startup changes. Reconnect CarPlay for the Apple Maps check. Do not reboot.'
    else
        trial_verify
        [ "$backup_ok" = 1 ] || die 'Rollback verified but the second backup copy failed.'
    fi
}
