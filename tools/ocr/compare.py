#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Compare two host readers on synthetic road labels. No car data required."""
import argparse
from collections import Counter
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tests'))
from test_waze_replay import make_frame

LABELS = (
    'Teststraat A2 A12 Eindhoven Amsterdam Utrecht Maastricht Rijksweg Amsterdamseweg IJsselmeer '
    'Goetheweg Hauptstrasse Via Roma Avenue Bulevar Prvomajska Europa Noord Zuid '
    'Müllerstraße Königstraße Café Schönbrunn Große Grünstraße Straße Düsseldorf München Köln ÄÖÜ Zürich '
    'Überweg Bärenstraße Aachener-Straße Hauptstraße Französische Eén Hoëvelaken België École Chaussée '
    'République Été Église Noël Hôtel Élysées Rhône Château Rue-de-la-Paix São João Málaga Coruña España Niño '
    'Vägen Åland Østerbro København Łódź Śląska Poznań Dvořákova Plzeň Česká Budapešť Žižkov Brīvības '
    'Štefan București Çeşme Björk Reykjavík Gdańsk Kraków Černá İzmir Cœur'
).split() + ['Rue du Marché', 'Große Allee', 'São João', 'Station Zuid']


def read(binary, image):
    line = subprocess.check_output([binary, '--ppm', image], timeout=10).decode('utf-8')
    match = re.search(r"valid=1 layout=(\d+) dir=(\d+).*?dist_m=(\d+) road='(.*?)' dist_score", line)
    return match.groups() if match else ('', '', '', '')


def compare(old, new, fonts, size, verbose, right):
    total = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        frame = Path(tmp) / 'frame.ppm'
        for font in fonts:
            scores = Counter()
            for width in (1280, 1440):
                for dash in (False, True):
                    for label in LABELS:
                        make_frame(dash, not right, width, 'DejaVuSans-Bold.ttf', label, font, size).save(frame)
                        before = read(old, frame)
                        after = read(new, frame)
                        scores['cards'] += 1
                        scores['before'] += before[-1] == label
                        scores['after'] += after[-1] == label
                        scores['regressions'] += before[-1] == label and after[-1] != label
                        scores['guidance_errors'] += after[:3] != (str(int(dash)), '7' if right else '6', '250')
                        if verbose and after[-1] != label:
                            print(font, width, int(dash), repr(label), '=>', repr(after[-1]))
            print(font, dict(scores), flush=True)
            total.update(scores)
    print('Total', dict(total))
    if total['guidance_errors'] or total['after'] <= total['before']:
        raise SystemExit(1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('old')
    ap.add_argument('new')
    ap.add_argument('fonts', nargs='+')
    ap.add_argument('--size', default=32, type=int)
    ap.add_argument('--right', action='store_true')
    ap.add_argument('--verbose', action='store_true')
    compare(**vars(ap.parse_args()))
