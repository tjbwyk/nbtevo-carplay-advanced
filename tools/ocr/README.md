# European Latin street OCR

The [parked trial](../../docs/WAZE_6WA.md) runs the bundled `cphud-waze-eu` on hu-omap.
It is built from ftojke's [v1 standalone reader](https://github.com/ftojke/BMW-iDrive6-CarPlay-HUD/tree/7c97af07140ea46ffa0be0f53171f42c56816b7f)
with [street recognition changes](streets.patch). See [NOTICE](../../NOTICE), [LICENSE](../../LICENSE)
and [font notices](FONT-NOTICES.txt). Only the screen reader changes. The 184-byte record,
turn classification, distance templates and 6WA renderer retain their existing formats.

The [generator](europe.py) keeps 77 original street templates and adds endpoint-aligned, threshold-cropped
samples from two fonts. It checks the source hashes and font coverage. The resulting 568 templates represent
247 distinct characters, including the original letters, digits and punctuation. The additions are

```text
ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞŸẞ
àáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿß
ĀĂĄĈĊĎĒĖĘĚĜĞĠĢĤĦĨĪĮİĴĶĹĻĽŁŃŅŇŌŐŒŔŘŚŞȘŤŢȚŨŪŮŰŲŴŶŹŻ
āăąĉċďēėęěĝğġģĥħĩīįıĵķĺļľłńņňōőœŕřśşșťţțũūůűųŵŷźż
ẀẂẄẁẃẅ'&
```

The matcher uses detached dots to distinguish umlauts from tildes or macrons. It estimates word gaps
separately for the street, handles uppercase I and lowercase l after accented letters and preserves more
of the left edge of the road label when the turn icon starts farther right. Accents can still merge,
especially in small text. A glyph in the templates does not guarantee segmentation or 6WA font coverage.

## Reproduce the build

Run these commands at the repository root on Linux. Use the exact source revision above, with original line
endings preserved. Install Python 3, Pillow (tested with 13.0.0), fonttools, GNU patch, g++ and clang++.
Set `SRC` to the companion's src directory and `INTER` and `DEJAVU` to the bold font files. Template inputs
for the bundled version have the following SHA-256 values.

| File | SHA-256 |
| --- | --- |
| Inter_700Bold.ttf | fbe825cbfc749317f57a1433d3905aa9d3f388732fd29b8e8a36f34845e3bc3e |
| DejaVuSans-Bold.ttf | a4c5bc453ca281d90ea079e596da7ae0dfeb5777497c29ec254e76d97ff6f890 |

```sh
python3 tools/ocr/europe.py "$SRC" out/ocr "$INTER" "$DEJAVU"
g++ -std=gnu++98 -O2 "$SRC/waze_daemon.cpp" -ldl -o out/ocr/original
g++ -std=gnu++98 -O2 out/ocr/waze_daemon.cpp -ldl -o out/ocr/europe
CPA_WAZE_SRC="$PWD/out/ocr" python3 -m unittest discover -s tests -p 'test_waze*.py'
```

The [cross-build](build.sh) uses Clang/LLD 18, ARMv7 softfp and a QNX 6.5 sysroot with the 4.4.2
C++ headers and static libstdc++. Set `QNX_TARGET` to the sysroot containing usr/include and armle-v7.
The tested sysroot and QEMU harness were from [luka-dev's toolchain](https://github.com/luka-dev/qnx65-armv7-toolchain/tree/9c5340ad73a6f9b757ea6a169040179dfc633f68).
The compiled program needs libc.so.3 and libm.so.2. Live capture also opens libscreen dynamically.

```sh
bash tools/ocr/build.sh out/ocr
sha256sum out/ocr/cphud-waze-eu tools/ocr/cphud-waze-eu
```

Rebuilding writes to the output directory only. Before publishing a changed binary, test that build and
update the SHA-256 in [the host helper](../waze_6wa_host.sh). The bundled binary has SHA-256
`e300eb5bf2bf5f0c598351f1c18413b9fd79e99c9281b5d7c74c8566b227e603`.

## Synthetic replay results

The comparison uses 84 labels, 4 bold fonts, two sizes at the 1440×540 reference scale, full screen and
Dashboard, 1440×540 and 1280×480 output, and a left or right turn at 250 m. Set `LIBERATION` and `ROBOTO`
to Liberation Sans Bold and Roboto Bold before running. Inter and DejaVu are also template sources.
These are repeated synthetic labels, so the results do not estimate accuracy on real CarPlay screens.

```sh
for size in 29 32; do
    for side in '' --right; do
        python3 tools/ocr/compare.py out/ocr/original out/ocr/europe \
          "$DEJAVU" "$INTER" "$LIBERATION" "$ROBOTO" --size "$size" $side
    done
done
```

| Exact label match | Original | European | Previously correct cases lost |
| --- | ---: | ---: | ---: |
| 29 px left | 328 | 1180 | 1 |
| 29 px right | 326 | 1180 | 1 |
| 32 px left | 319 | 1233 | 0 |
| 32 px right | 320 | 1233 | 2 |
| Total out of 5376 | 1293 | 4826 | 4 |

The four regressions are case differences in Teststraat and Žižkov with Liberation Sans. All 5376
European-reader cases returned the expected layout, turn and distance. In separate QEMU boots, the ARM
binary running under QNX 6.5 parsed eight synthetic PPM cards with the expected names, directions and
distances and exited successfully. These checks do not test physical capture, CPU use on the head unit,
the car's fonts or Windows connectivity.
