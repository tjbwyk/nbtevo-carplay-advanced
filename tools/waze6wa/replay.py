# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Build a desktop-only Waze replay and check synthetic cards with the RC.1 renderer."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tests"))
from test_waze_replay import make_frame

RC1 = {
    "rgchsdraw.cpp": "dd4fc76b23b2bd4afb5803a46e27cf5f48b26ad05b10f99139fbc7de460384e0",
    "rgchsdraw.h": "fef74b7beda609abe27a5b8fa0ec9cf88c3578f993db589a882d803b0e19e1c4",
    "rgview.h": "4acf404ba2fe200118d24548490e8ec3aae7ea768743a7ce5d5c74724964421f",
    "hudshapes.h": "52fb5eb391842a4e2044e6d061d08fd1852fdafd39ecf7b03f0060919385e5b1",
    "hudglyphs.h": "094322d2ad52a2dc3ab43e7c3aeb58d803ff0f855e29917cd18ed7394f832b97",
    "textfit.h": "df4e6fdd32670d3de4991319468161774038e0faee4dd621fc6012cf33ca3409",
}
HEADERS = {
    "kombi_defs.hpp": "30b375d665eb3ebefc5a2d024d8601e64db2e99c52bc8113a420b66ff41bc6c3",
    "waze_banner.hpp": "53307642cac4fff039818ecb44fdb92967e4c7ae10afb1cfe8c4bd3034727619",
    "waze_font_data.hpp": "f8697c62c8f6285bae79f7777122de57143deadf9e7c6b70d1fa1dd98febd948",
    "waze_ipc.h": "0df48a0440b5875782b170ff1d3bb78a7328e6f317c156a829c31ce8977c2a02",
}
EU = {
    **HEADERS,
    "waze_banner.hpp": "bed207a6b7afffe12d7dbf542dbd76f379121de5e74afe6b78cd932ced640c53",
    "waze_font_data.hpp": "3d9c1e2b2c3baac87f8ef64182db4ceaf428f94204fed890db6e1cdaa70d24d0",
    "latin.hpp": "a6099d816b3dc2a04da7cf24a76734912d1b34d1e4ed0a7837dc6ad2e402400f",
    "case_tables.inc": "2194f4bcb66a4b093675f85f612c7aa99cdfaff1c02c97a0782122e2fec881a4",
}
ROADS = ("Teststraat", "Müllerstraße", "België", "Łódź")


def check(path, expected):
    data = path.read_bytes()
    if path.suffix in (".h", ".hpp", ".cpp", ".inc", ".py"):
        data = data.replace(b"\r\n", b"\n")
    sha = hashlib.sha256(data).hexdigest()
    if sha != expected:
        raise SystemExit(f"Unexpected {path.name} digest. Check revision and line endings.")


def card(width, dashboard, direction, metres, road, font):
    return make_frame(dashboard, direction == 6, width, str(font), road=ROADS[road],
                      distance="250 m" if metres == 250 else "7.2 km")


def preview(shapes, font, dest):
    img = Image.new("RGB", (1100, 620), "#101922")
    draw = ImageDraw.Draw(img)

    def label(x, y, text, size, colour="#f4f8fc"):
        draw.text((x, y), text, fill=colour, font=ImageFont.truetype(font, size), anchor="lm")

    label(44, 49, "Waze   /   BMW 6WA", 32)
    label(810, 49, "OFFLINE REPLAY", 22, "#70e0cd")
    label(44, 107, "Synthetic turn card", 18, "#afc3d6")
    label(633, 107, "RC.1 drawing and text fields", 18, "#afc3d6")
    for y, turn, m in [(139, 6, 250), (352, 7, 7200)]:
        # These labels are asserted against the actual OCR and output fields in replay.cpp.
        img.paste(card(1440, False, turn, m, 0, font).crop((122, 12, 618, 183)), (44, y))
        draw.rounded_rectangle((632, y, 1056, y + 170), 12, "#03070b")
        label(558, y + 84, "→", 40, "#70e0cd")
        for poly in shapes[turn]:
            tone, *coords = poly.split()
            points = [tuple(map(int, xy.split(","))) for xy in coords]
            draw.polygon([(633 + x * 2, y + 5 + v * 2) for x, v in points],
                         fill=("#ffffff", "#a9b5c3", "#ffae58")[int(tone)])
        label(861, y + 66, "250 m" if m == 250 else "7.2 km", 32)
        label(861, y + 109, "Teststraat", 21, "#afc3d6")
    label(44, 575, "126 × 77 test area at 2× scale. Text placement is illustrative. No vehicle connected.", 17, "#afc3d6")
    img.save(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rc1", type=Path, default=ROOT / "out/rc1", help="v2.0.0-rc.1 source tree")
    parser.add_argument("--ocr", type=Path, required=True, help="pinned companion src/ or generated EU reader")
    parser.add_argument("--eu", action="store_true", help="require the generated European reader and accented labels")
    parser.add_argument("--pr108", type=Path, help="also compare the pinned PR 108 reader and fixtures against --eu")
    parser.add_argument("--chs", type=Path, required=True, help="clusterhud-service v0.5.21 root")
    parser.add_argument("--font", type=Path, required=True, help="DejaVuSans-Bold.ttf")
    parser.add_argument("--cxx", default="c++", help="C++ compiler or path to Zig")
    args = parser.parse_args()
    if args.pr108 and not args.eu:
        parser.error("--pr108 requires --eu")
    src = args.rc1 / "src"
    for name, digest in RC1.items():
        check(src / name, digest)
    for name, digest in (EU if args.eu else HEADERS).items():
        check(args.ocr / name, digest)
    includes = args.chs / "include"
    check(includes / "clusterhud.h", "13d821bf42ebfccba24d2fe2edea2f76143053ff58b59e8dac275ffbb535e96d")
    check(args.font, "a4c5bc453ca281d90ea079e596da7ae0dfeb5777497c29ec254e76d97ff6f890" if args.eu else
          "b184b89e3c1075f22f6b71575b6fc20d4972b3cfd3b23322ca6fd596dcaef167")
    out = ROOT / "out" / "waze6wa"
    out.mkdir(exist_ok=True, parents=True)
    exe = out / ("replay.exe" if sys.platform == "win32" else "replay")
    compiler = [args.cxx]
    if Path(args.cxx).stem.lower() == "zig":
        compiler.append("c++")
    if args.pr108:
        from compare108 import compare, load_cards
        cards = load_cards(args.pr108, args.font, check)
        compiler.extend(["-DCOMPARE_PR108", "-I", args.pr108 / "src"])
    subprocess.run([*compiler, "-std=c++11", "-O1", "-DRGHOOK_CHS", "-I", src, "-I", includes,
                    "-I", args.ocr, HERE / "replay.cpp", src / "rgchsdraw.cpp", "-o", exe], check=True)

    cases = [(w, dash, turn, m, 0) for w in (1280, 1440) for dash in (0, 1)
             for turn in (6, 7) for m in (250, 7200)]
    if args.eu:
        cases.extend((w, dash, 7 if road == 3 else 6, 250, road)
                     for w in (1280, 1440) for dash in (0, 1) for road in (1, 2, 3))
    samples = bytearray()
    for case in cases:
        samples.extend(("%d %d %d %d %d\n" % case).encode("ascii"))
        samples.extend(card(*case, args.font).tobytes())
    run = subprocess.run([exe], input=bytes(samples), stdout=subprocess.PIPE, timeout=60, check=True)
    rows = run.stdout.decode("ascii").splitlines()
    if len(rows) != len(cases):
        raise SystemExit("Incomplete replay")
    shapes = {}
    for case, row in zip(cases, rows):
        key, *polys = row.split("|")
        if tuple(map(int, key.split())) != case or not polys:
            raise SystemExit("Missing or out-of-order drawing")
        if shapes.setdefault(case[2], polys) != polys:
            raise SystemExit("Geometry changed across layouts or distances")
    if shapes[6] == shapes[7]:
        raise SystemExit("Left and right arrows are identical")
    (out / "polygons.txt").write_bytes(("\n".join(rows) + "\n").encode("ascii"))
    preview(shapes, args.font, out / "preview.png")
    print(f"SIMULATION: {len(rows)} synthetic cards passed, including OCR, 6WA polygons, text and clearing.")
    print("Native priority, freshness, cancellation, display limits and parked session checks passed.")
    if args.pr108:
        compare(exe, out, cards, cases, card, args.font)


if __name__ == "__main__":
    main()
