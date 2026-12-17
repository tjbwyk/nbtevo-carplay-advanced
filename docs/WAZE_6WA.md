# Parked Waze trial on a BMW 6WA cluster

Experimental, disabled by default. Target hardware is an F-series BMW with **NBT Evo iDrive 6**, native CarPlay and
a MOST 6WA instrument cluster without a windscreen HUD. A physical HUD is unnecessary for this path. The installer
calls route guidance `--hud` even when the picture goes to the cluster. This has only been tested on a Linux host.
Keep the car parked throughout. OCR can give wrong or stale instructions. Never rely on this trial for driving.

## Before changing anything

1. Confirm NBT Evo and 6WA from the vehicle configuration. iDrive 6 styling alone is insufficient. Stop for
   EntryNav2 (WAY), an aftermarket CarPlay box, an unknown head unit or an existing competing guidance plugin.
   Check whether BMW navigation itself shows a turn on the cluster. End that route.
2. Review the [installer prerequisites, backups and recovery](../README.md). Use stable power, an authorized connection
   and the matching installer and plugin directory from this branch. Check the plan on your computer first.

   ```sh
   sh carplay-advanced.sh install --hud --cluster most --dry-run
   ```

3. Stop on any unexpected result. The actual install below changes the head unit's startup configuration.
   Preserve the installer's BACKUP directory privately. If replacing an earlier version, keep that installer too.

   ```sh
   sh carplay-advanced.sh install --hud --cluster most
   ```

4. After restarting, open **Media/Radio → CarPlay Advanced Settings**. Set **Car and HUD type → BMW 6WA cluster**
   explicitly, enable **CarPlay directions in HUD**, restart to apply and reconnect CarPlay.
   **Control test** — start an Apple Maps route. Verify a turn appears on the 6WA and clears after ending the route.
   If this fails, stop here and troubleshoot the MOST path first.

## One foreground session

Use only the standalone [cphud-waze executable](https://github.com/ftojke/BMW-iDrive6-CarPlay-HUD/blob/7c97af07140ea46ffa0be0f53171f42c56816b7f/build/cphud-waze)
from [ftojke's project](https://github.com/ftojke/BMW-iDrive6-CarPlay-HUD/tree/7c97af07140ea46ffa0be0f53171f42c56816b7f)
under its license. It is an external screen reader and is not bundled. Do not install the other project's hooks or
startup scripts. Only proceed if you trust this binary. Verify the raw download on your computer with
`sha256sum cphud-waze` or `shasum -a 256 cphud-waze`. Expected SHA-256 for the linked revision is
`3a911823a94bcc9b5cbf3cd32e79535c9d77279168cf81087bd96ba56560e878`.

1. Using your existing authorized access, copy the binary and [test script](../tools/waze_6wa_test.sh) to a fresh,
   private temporary directory on **hu-omap**. The example uses `/tmp/wa-test`. Confirm the binary is executable.
   The normal installer does not copy these two files.
2. With other routes ended, start a Waze route in metric units and leave the turn card visible. Begin in full screen.
   In the foreground on hu-omap run

   ```sh
   ksh /tmp/wa-test/waze_6wa_test.sh --parked /tmp/wa-test/cphud-waze
   ```

3. Compare the direction, distance and street with the screen. Cancel Waze guidance, check for clearing, and
   stop with Ctrl-C or let the session expire after about 90 seconds. A state file alone only proves a write.
   Confirm the display clears. If successful, repeat in Dashboard split view. Stop on unexpected behaviour.
4. The helper normally stops its child and removes its temporary activation and state files. It refuses to start on
   existing session files or recording directories. Avoid simultaneous sessions. After an interrupted session, check
   the process has stopped before retrying. Remove your two temporary files. This helper adds no startup entry.
   To remove the installed plugin and return to stock, run `sh carplay-advanced.sh uninstall` on your computer and
   follow the restart prompt. For a previous plugin version, use its retained installer and settings.

Report the head unit version, screen size, iOS/Waze versions, BMW and Apple Maps results, Waze layout, arrow and
distance match, street legibility and clearing delay. Omit real locations, VIN, credentials, raw logs and backups.

## Scope and host checks

The [reader](../src/waze6wa.h) consumes the [v1 IPC record](https://github.com/ftojke/BMW-iDrive6-CarPlay-HUD/blob/7c97af07140ea46ffa0be0f53171f42c56816b7f/src/waze_ipc.h)
on the existing MOST worker. It requires the trial flag, explicit 6WA, primary terminal and no mirror. Active native
CarPlay guidance takes priority. The existing BMW navigation yield logic remains in place. There is no automatic
Waze detection. Only metric distances and a subset of maneuvers for right-hand traffic are supported. Unknown
directions are dropped. A record older than 2.2 seconds is rejected. This measures time since the last write.
The external tracker can retain an earlier observation for several seconds and refresh the timestamp.

On Linux, use the linked companion source revision, Python 3, Pillow, DejaVu Sans Bold, g++ and clang++.
Run from this repository root. Without CPA_WAZE_SRC the optional OCR replay is skipped.

```sh
CPA_WAZE_SRC=/absolute/path/to/BMW-iDrive6-CarPlay-HUD/src python3 -m unittest discover -s tests -p 'test_waze*.py'
python3 -m unittest discover -s tests -p test_hud_6wb_path.py -k waze
```

The replay uses synthetic 1280×480 and 1440×540 cards, the companion parser, tracker and state writer, and a
simulated MOST endpoint. It does not exercise QNX screen capture, process permissions, or a physical cluster.
