# Waze development on a BMW 6WA cluster

| Path | Input and output | Where to run |
| --- | --- | --- |
| [RC.1 desktop replay](#rc1-desktop-replay) | Synthetic cards, the shared v1 decoder and RC.1 clusterhud polygons | Computer only. Keep the existing installation in place. |
| [Legacy parked trial](#legacy-parked-trial) | European reader and the 1.5.3 direct MOST sender | Clean unit only. Incompatible with an installed CarPlay Advanced plugin. |

## RC.1 desktop replay

The [replay](../tools/waze6wa/replay.py) for the F20 6WA without HUD shares
[synthetic inputs](../tests/test_waze_replay.py) and the [actual record decoder](../src/waze6wa.h)
with the parked trial. Both paths use the same direction, metric and UTF-8 validation.
The host build excludes the QNX helpers. No capture, SSH, plugin installation or bus traffic occurs.

### Reproduce on Linux

Use Python 3, Pillow 13.0.0 and a C++11 compiler. Set `SRC` to the unmodified
[RC7 companion source directory](https://github.com/ftojke/BMW-iDrive6-CarPlay-HUD/tree/c803d18c03e77c09e36f431811e6d553e2958c1e/src)
and `CHS` to the root of [clusterhud-service v0.5.21](https://github.com/st1ng/clusterhud-service/tree/a6d981583e57cee558a0fb5e39ec9899650bedac).
Only `include/clusterhud.h` is used from CHS. Set `FONT` to
[DejaVu Sans Bold from Matplotlib v3.10.0](https://raw.githubusercontent.com/matplotlib/matplotlib/v3.10.0/lib/matplotlib/mpl-data/fonts/ttf/DejaVuSans-Bold.ttf)
for the original 16 cards.

Run from the repository root with the upstream RC.1 commit available locally.
If needed, fetch it with `git fetch https://github.com/st1ng/nbtevo-carplay-advanced.git tag v2.0.0-rc.1`.
The runner verifies the renderer sources, reader headers and font by SHA-256.

```sh
mkdir -p out/rc1
git archive 3351152ff998bb1462a4e81aaaca3c0340f02262 \
    src/rgchsdraw.cpp src/rgchsdraw.h src/rgview.h src/hudshapes.h src/hudglyphs.h src/textfit.h \
    | tar -x -C out/rc1
python3 tools/waze6wa/replay.py --ocr "$SRC" --chs "$CHS" --font "$FONT"
```

For the European profile, [generate the reader](../tools/ocr/README.md#reproduce-the-build)
with the specified Inter and DejaVu files in that order. Use the same `DEJAVU` as the generator.
The reference run uses Debian fonts-dejavu-core 2.37-8, fonttools 4.69.1 and Zig 0.14.1
(`--cxx zig` instead of the default `c++`). This profile adds 12 accented street cases.

```sh
python3 tools/waze6wa/replay.py --eu --ocr out/ocr --chs "$CHS" --font "$DEJAVU"
```

Each run writes `out/waze6wa/polygons.txt` and `out/waze6wa/preview.png`.
The preview uses actual arrow polygons and illustrative text placement. The tests
check direction, distance, unit, road, clipping and clearing on a simulated 126×77 area.
The 16 basic cases combine two widths (1280 and 1440), full screen or Dashboard,
left or right and 250 m or 7.2 km. The European run covers those same cases plus
Müllerstraße, België and Łódź in both layouts and resolutions.

### Compare the two Waze readers

The optional [comparison](../tools/waze6wa/compare108.py) runs the European
[ftojke RC7](https://github.com/ftojke/BMW-iDrive6-CarPlay-HUD/releases/tag/v0.9.2-rc7)
derivative and [maximas31's PR 108](https://github.com/st1ng/nbtevo-carplay-advanced/pull/108)
on identical pixels. Prepare the European replay above first. Fetch the reviewed
revision into an empty directory under `out/`. This test imports the PR's synthetic
card generator and compiles its two OCR headers after checking their digests.
It does not build the PR's screen capture code, hooks or installer.

```sh
git fetch --no-tags https://github.com/maximas31/nbtevo-carplay-advanced.git 0d41840964e0100e22e3d857ddea779cf43f9417
mkdir -p out/pr108
git archive 0d41840964e0100e22e3d857ddea779cf43f9417 \
    src/wazecard.h src/wazeglyphs.h tests/test_wazecard.py | tar -x -C out/pr108
python3 tools/waze6wa/replay.py --eu --ocr out/ocr --chs "$CHS" --font "$DEJAVU" --pr108 out/pr108
```

In this mode, the second reader can veto a conflicting maneuver, angle,
distance or unit. A conflict clears a visible turn and resets confirmation.
An absent second reading leaves the EU result alone, which preserves Dashboard.
An absent EU reading always leaves the area blank. Only the comparison uses
this rule. The parked trial and the normal desktop replay are unchanged.

The CSV in `out/waze6wa/comparison.csv` records maneuver type, signed angle,
metres and unit code for each input. A dash means no reading. The last column
shows which EU results reached the simulated renderer. Street text is checked
separately by the existing EU replay because PR 108 does not supply it.

On 2026-12-24 the pinned comparison gave these counts (exact / no result /
wrong). For the three negative cases, no result is the expected outcome.

| Synthetic group | EU | PR 108 | EU with conflict check |
| --- | --- | --- | --- |
| Full screen | 14 / 0 / 0 | 14 / 0 / 0 | 14 / 0 / 0 |
| Dashboard | 14 / 0 / 0 | 0 / 14 / 0 | 14 / 0 / 0 |
| Turn shapes, day and night backgrounds | 16 / 0 / 0 | 16 / 0 / 0 | 16 / 0 / 0 |
| Roundabouts | 0 / 0 / 18 | 12 / 0 / 6 | 0 / 18 / 0 |
| Decimal kilometres | 2 / 1 / 0 | 3 / 0 / 0 | 2 / 1 / 0 |
| Blank or incomplete cards | 3 / 0 / 0 | 3 / 0 / 0 | 3 / 0 / 0 |

Keep the EU reader for Dashboard and street names. On these six ring shapes
at 50, 170 and 250 m, EU missed the ring and reported other maneuvers.
PR 108 got the exit directions but read every 170 m label as 270 m with this
font. Only PR 108 read the overlapping decimal point in 7.2 km. The conflict
check trades all 18 erroneous ring readings for silence. It cannot catch
shared errors or guarantee fresh input. These repeated drawings do not measure
real-world accuracy. Test ring classification and digit spacing separately
before considering a live reader change.

### Timing and remaining integration work

The [replay policy](../tools/waze6wa/bridge.h) requires two distinct observations
within 2.2 seconds to agree on maneuver, exit, distance and unit. A changing road
stays hidden until confirmed. A blank frame clears the turn. Simulated native
guidance or warnings take priority. Losing parked status, CarPlay or the selected
cluster ends the session, as does reaching 90 seconds. Time advances on test ticks.

The [test](../tools/waze6wa/replay.cpp) also checks that RC7's tracker can retain a turn
across a blank frame. The old IPC timestamp measures the last write. For the replay
we pass the observation itself with its capture time. A live producer still needs
to distinguish fresh observations from held or repeated output.

The [RC.1 add-on ABI](https://github.com/st1ng/nbtevo-carplay-advanced/blob/3351152ff998bb1462a4e81aaaca3c0340f02262/src/cpa_addon.h)
offers bitmap output and lacks the area query and polygon drawing calls needed here.
The next bench test needs to verify display ownership, release and clearing against
a simulated cluster service. Real images, timing and physical arbitration remain unverified.

## Legacy parked trial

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

The [st1ng RC1 bootloop fix](https://github.com/st1ng/nbtevo-carplay-advanced/releases/tag/v2.0.0-rc.1)
is for persistent installations. This fork retains its separate startup-free trial. Never use the regular
installer or its persistent HUD option from this trial ZIP. Do not mix it with another project's installer.

## Prepare on Windows

1. Use a current Windows 10/11 system with [WSL and Ubuntu](https://learn.microsoft.com/windows/wsl/install)
   as the default distribution. On a PC without WSL, run `wsl --install -d Ubuntu` in an elevated PowerShell,
   restart if prompted and complete Ubuntu account setup. Run `wsl -l -v` to check the default. The launcher
   uses WSL's OpenSSH and Unix tools. If missing, install `openssh-client coreutils diffutils` in Ubuntu.
2. Extract this branch's entire ZIP into a private, writable local folder outside cloud sync. Open PowerShell
   in the folder containing [waze-6wa.cmd](../waze-6wa.cmd). Retain this folder, including its **BACKUP** directory,
   through verification. Use one car per folder. Never upload CHECK files, backups, logs or credentials.
3. Run `.\waze-6wa.cmd prepare`. This offline command checks dependencies and verifies the bundled
   [European street reader](../tools/ocr/cphud-waze-eu). The helper checks the SHA-256 of the reader,
   MOST sender and cluster probe during preparation and again for plan, install and test. A mismatch stops
   the operation. Rollback and verification remain independent of the reader checksum.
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

## Parked acceptance checks

- Keep the cluster awake. Check a short turn in metres and, if available without moving the car, a decimal
  distance in kilometres. Compare the arrow, number, unit and road independently against the center display.
  Try an accented road only if one is readily available. Try each layout in its own session.
- Cancel Waze while the test is still running. Confirm the last turn clears. A write to the state file
  alone is insufficient. If the screen freezes, an old turn persists, a warning disappears, or CarPlay
  becomes unstable, stop testing. Wait for the session to end, disconnect CarPlay and roll back.
- On observed competing MOST drawing traffic the sender yields, even before its first draw. It waits
  for 4 seconds of silence, or 5 seconds for a BMW navigation burst. Repeated traffic can suppress
  guidance indefinitely. This is a traffic heuristic. It cannot detect every warning, determine how long
  a silent alert remains visible, or retract a command already in flight. Do not provoke warnings.
- After verification, confirm the normal BMW turn appears and clears again. Record only the software
  version, layout, approximate time to clear, comparison results and verification outcome. Redact route
  details and identifiers. Keep the original ZIP and private local backups.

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

This branch includes its own ARMv7 screen reader, derived from [ftojke's reader](https://github.com/ftojke/BMW-iDrive6-CarPlay-HUD/tree/c803d18c03e77c09e36f431811e6d553e2958c1e).
It recognizes 247 street characters, including German umlauts and ß, French and Dutch accents, Portuguese
tildes, Nordic letters and many Central and Eastern European Latin letters. See the [alphabet and build
instructions](../tools/ocr/README.md). The RC7-based reader filters snow and road badges. It also checks
a possible leading 1 against two extra glyph samples when the initial result is an invalid leading t.

The 6WA path sends validated UTF-8 as UTF-16BE, up to 32 BMP characters. Actual font coverage depends on
the cluster. Character coverage does not guarantee a correct name. Adjacent letters may touch, an accent can
disappear and I/l can be ambiguous. A street may be empty or wrong even with the right arrow and distance.
This trial targets Latin-script names. Report only anonymized results and firmware versions.

## Scope and host checks

The [reader](../src/waze6wa.h) consumes the [v1 IPC record](https://github.com/ftojke/BMW-iDrive6-CarPlay-HUD/blob/c803d18c03e77c09e36f431811e6d553e2958c1e/src/waze_ipc.h)
on the existing MOST worker. Both the original 184-byte record and the 208-byte RC7 record are supported.
An advertised lane row must be complete and valid. This profile renders the arrow, distance and road only.
No map, second CarPlay display or lane row is requested. It requires the trial flag, explicit 6WA, primary terminal and no mirror. Active native
CarPlay guidance takes priority. The worker and sender both check competing display traffic. There is no automatic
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
