# Parked Waze trial on a BMW 6WA cluster

Experimental. Target hardware is an F-series BMW with **NBT Evo iDrive 6**, native CarPlay and a MOST 6WA instrument
cluster. No windscreen HUD is needed. The trial is for a parked car only. Do not rely on OCR for driving.

**Use the commands on this page for the trial.** The regular installer, including a plain `install --hud`, adds a boot
hook. The trial leaves the startup script untouched, installs no menu or manifest, does not request a reboot, and uses
the existing QNX runtime link for the CarPlay driver. A full head unit reboot loses the link. The staged libraries,
settings and backups are on disk. A reboot or the 90-second timer alone does **not** remove them.

This workflow assumes a clean starting point. If an earlier CarPlay Advanced install, another guidance plugin,
a retrofit box or EntryNav2 (WAY) is present, stop. The trial cannot restore someone else's installation.
It has been exercised on simulated hosts only. There is no guarantee of recovery from power loss, storage failure,
an unresponsive unit or loss of access.

## Prepare on Windows

1. Use a current Windows 10/11 system with [WSL and Ubuntu](https://learn.microsoft.com/windows/wsl/install)
   as the default distribution. On a PC without WSL, run `wsl --install -d Ubuntu` in an elevated PowerShell,
   restart if prompted and complete Ubuntu account setup. Run `wsl -l -v` to check the default. The launcher
   uses WSL's OpenSSH and Unix tools. If missing, install `openssh-client coreutils diffutils` in Ubuntu.
2. Extract this branch's entire ZIP into a private, writable local folder outside cloud sync. Open PowerShell
   in the folder containing [waze-6wa.cmd](../waze-6wa.cmd). Retain this folder, including its **BACKUP** directory,
   through verification. Use one car per folder. Never upload CHECK files, backups, logs or credentials.
3. Run `.\waze-6wa.cmd prepare`. This offline command checks dependencies and verifies the bundled
   [European street reader](../tools/ocr/cphud-waze-eu). The launcher ignores any old `cphud-waze` in the
   repository root. It checks SHA-256 again immediately before upload. A mismatch stops the test.
   Only proceed if you trust this screen reader. Do not install the other project's hooks or menu.
   When upgrading, first finish any previous trial and verify its rollback with its original folder.

On Linux the same commands work with `sh tools/waze_6wa.sh` in place of `.\waze-6wa.cmd`. Do not run
multiple operations at once. Run each step separately and stop on errors.

## Test and remove

Use stable power, an ENET connection and existing authorized access to your own head unit. Verify the unit and
its host key before changing anything. This fork leaves the SSH password empty. OpenSSH uses your authorized key
or prompts on the terminal. Do not put credentials in the script, in chat or in a bug report.
Confirm BMW navigation itself displays a turn, then end it and disconnect
CarPlay. The trial checks for an active driver session before installation or removal.

| PowerShell command | Expected result |
| --- | --- |
| `.\waze-6wa.cmd check` | Read-only check of the car. Review the HMI and driver result. Stop for unexpected software, access errors or an unknown configuration. |
| `.\waze-6wa.cmd plan` | Dry run. Temporarily stages files for validation. No installation, link change or reboot. Confirm iDrive 6 and MOST. |
| `.\waze-6wa.cmd install` | Type `INSTALL` only when ready. Checks the baseline and saves backups. Look for **Trial staged without startup changes**. The trial selects 6WA itself. |
| Reconnect CarPlay | Check an Apple Maps turn and its clearing. End the route. If this fails, disconnect CarPlay and go straight to rollback. |
| `.\waze-6wa.cmd test` | Start Waze in metric units first. Keep its turn card visible, type `TEST` and compare direction, distance and road. Cancel the route and check clearing. Wait for the session to finish, about 90 seconds. A state file only proves a write. |
| `.\waze-6wa.cmd rollback` | Disconnect CarPlay first. Type `ROLLBACK`. Removes the marked trial and checks the original files. The backups remain. |
| `.\waze-6wa.cmd verify` | Independent read-back. Expect **ROLLBACK VERIFIED**. Reconnect and verify normal CarPlay, BMW navigation and cluster clearing before leaving. |

For a first vehicle test, rehearse **install → rollback → verify** before starting any navigation experiment.
Then repeat the installation for Apple Maps and Waze. If full screen works, try Dashboard split view while parked.
The helper runs in the foreground, disables ordinary OCR logging, and refuses pre-existing recording directories.
It normally removes its temporary files on exit. Keep the terminal open. Ctrl-C or a lost connection may only stop
the local command. Wait for the timer before checking again.

## What verification covers

The computer re-reads `start_screen.sh` and `mm-ipod` independently before installation, compares the backup
copies and records their SHA-256 digests and the manifest digest. The installer also retains its own head unit
backups. Rollback uses the trial marker and the existing file transaction. It removes the overlay to reveal the
original driver. Verification checks the saved hashes, both live files byte for byte, and the absence of the
trial directories, link and session markers. It cannot certify running processes, hardware or the whole filesystem.

- If Windows can see the unit but WSL cannot, stop at **check**. Review [WSL networking](https://learn.microsoft.com/windows/wsl/networking)
  and the wired adapter. Avoid changing the vehicle or disabling firewall checks.
- After an interrupted operation, retain power and both backups. Do not interrupt an active transaction. When the
  connection is stable and the session has ended, run **verify**. If the marked trial remains, use **rollback**
  and **verify**. If the marker is missing but verification fails, a lock remains, or any mismatch persists,
  stop and have the state reviewed. Never force a reinstall, delete a lock blindly or overwrite factory files.
- If the unit is unreachable, these commands cannot recover it. Use qualified BMW service if needed.

## Road names

This branch includes its own ARMv7 screen reader, derived from [ftojke's reader](https://github.com/ftojke/BMW-iDrive6-CarPlay-HUD/tree/7c97af07140ea46ffa0be0f53171f42c56816b7f).
It recognizes 247 street characters, including German umlauts and ß, French and Dutch accents, Portuguese
tildes, Nordic letters and many Central and Eastern European Latin letters. See the [alphabet and build
instructions](../tools/ocr/README.md). The distance and icon templates are unchanged.

The 6WA path sends validated UTF-8 as UTF-16BE, up to 32 BMP characters. Actual font coverage depends on
the cluster. Character coverage does not guarantee a correct name. Adjacent letters may touch, an accent can
disappear and I/l can be ambiguous. A street may be empty or wrong even with the right arrow and distance.
This trial targets Latin-script names. Report only anonymized results and firmware versions.

## Scope and host checks

The [reader](../src/waze6wa.h) consumes the [v1 IPC record](https://github.com/ftojke/BMW-iDrive6-CarPlay-HUD/blob/7c97af07140ea46ffa0be0f53171f42c56816b7f/src/waze_ipc.h)
on the existing MOST worker. It requires the trial flag, explicit 6WA, primary terminal and no mirror. Active native
CarPlay guidance takes priority. The existing BMW navigation yield logic remains in place. There is no automatic
Waze detection. Only metric distances and a subset of maneuvers for right-hand traffic are supported. Unknown
directions are dropped. A record older than 2.2 seconds is rejected. This measures time since the last write.
The external tracker can retain an earlier observation for several seconds and refresh the timestamp.

On Linux, generate the extended reader sources per the build instructions above. Use Python 3, Pillow, DejaVu Sans Bold, g++ and clang++.
Run from this repository root. Without CPA_WAZE_SRC the optional OCR replay is skipped.

```sh
CPA_WAZE_SRC="$PWD/out/ocr" python3 -m unittest discover -s tests -p 'test_waze*.py'
python3 -m unittest discover -s tests -p test_hud_6wb_path.py -k waze
```

The replay uses synthetic 1280×480 and 1440×540 cards, the companion parser, tracker and state writer, and a
simulated MOST endpoint. It does not exercise QNX screen capture, process permissions, or a physical cluster.
