# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Optional comparison of the EU reader with maximas31's pinned PR 108."""
from collections import Counter
import importlib.util
import subprocess

from PIL import Image, ImageDraw


def load_cards(root, font, check):
    check(root / "src/wazecard.h", "6922feceebdaf906da15918a5aa58e9c74897fee5a0949fdab30864bd8f60220")
    check(root / "src/wazeglyphs.h", "e61c420134d2a4ff07f7d521c141fb4c634f9fb61c0aa72ade48ce87f72476fa")
    path = root / "tests/test_wazecard.py"
    check(path, "70bc5eba99fe1f394be6e2fc80b8c370323580fb5ac7068480f53cf578a61db8")
    spec = importlib.util.spec_from_file_location("pr108_cards", path)
    cards = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cards)
    cards.FONTS = [str(font)]
    return cards


def fixtures(cards, cases, card, font):
    for case in cases:
        _, dash, turn, m, _ = case
        expected = (turn - 5, -90 if turn == 6 else 90, m, 2 if m == 250 else 0)
        yield ("dashboard" if dash else "full"), card(*case, font), expected
    for turn, kind, angle in [(0, 3, 0), (45, 50, 45), (-45, 49, -45), (90, 2, 90),
                              (-90, 1, -90), (135, 48, 135), (-135, 47, -135), ("uturn", 4, -180)]:
        for day in (True, False):
            yield "turn", cards.card(turn, day=day), (kind, angle, 50, 2)
    for metres in (50, 170, 250):
        for angle in (90, 45, 0, -45, -90, 180):
            yield "ring", cards.card(("ring", angle), f"{metres} m"), (6, angle, metres, 2)
    for s in ("7.2 km", "7,2 km"):
        yield "decimal", cards.card(90, s), (2, 90, 7200, 0)
    # PR 108 regression: the point overlaps the last columns of the seven.
    im = cards.card(90, text="")
    draw = ImageDraw.Draw(im)
    face = cards.bold_font(30)
    draw.text((212, 48), "7", fill="white", font=face)
    _, _, x, y = draw.textbbox((212, 48), "7", font=face)
    draw.rectangle((x - 5, y - 4, x - 2, y - 1), fill="white")
    draw.text((x + 3, 48), "2 km", fill="white", font=face)
    yield "decimal", im, (2, 90, 7200, 0)
    for im in (cards.card(("ring", "noexit")), cards.card(90, text=""), Image.new("RGB", (1280, 480))):
        yield "negative", im, None


def normalized(value):
    if value == "-":
        return value
    kind, angle, distance, unit = map(int, value.split())
    # Roundabout U-turns can be encoded as either +180 or -180.
    if kind == 6 and angle == -180:
        angle = 180
    return f"{kind} {angle} {distance} {unit}"


def compare(exe, out, cards, cases, card, font):
    # Keep a missed reading distinct from a wrong turn or a false positive.
    counts = {}
    rows = ["group,expected,eu,pr108,guarded"]
    failures = []
    for group, im, expected in fixtures(cards, cases, card, font):
        header = f"{im.width} 0 0 0 0\n".encode("ascii")
        run = subprocess.run([exe, "--compare"], input=header + im.tobytes(), stdout=subprocess.PIPE,
                             timeout=10, check=True)
        eu, alt, decision = run.stdout.decode("ascii").strip().split("|")
        eu, alt = normalized(eu), normalized(alt)
        if decision not in ("draw", "skip") or (decision == "draw" and eu == "-"):
            raise SystemExit("Invalid comparison record")
        guarded = eu if decision == "draw" else "-"
        want = "-" if expected is None else " ".join(map(str, expected))
        rows.append(f"{group},{want},{eu},{alt},{guarded}")
        if guarded != want and (guarded != "-" or group in ("full", "dashboard", "turn") or eu == want):
            failures.append(rows[-1])
        scores = counts.setdefault(group, (Counter(), Counter(), Counter()))
        for count, value in zip(scores, (eu, alt, guarded)):
            count["exact" if value == want else "miss" if value == "-" else "wrong"] += 1
    (out / "comparison.csv").write_text("\n".join(rows) + "\n", encoding="ascii")
    print("Synthetic group   EU exact/miss/wrong   PR108 exact/miss/wrong  Guarded exact/miss/wrong")
    for group, scores in counts.items():
        print(f"{group:16}", *(f"{c['exact']}/{c['miss']}/{c['wrong']}".ljust(21) for c in scores))
    if failures:
        raise SystemExit("Unexpected guarded output:\n" + "\n".join(failures))
