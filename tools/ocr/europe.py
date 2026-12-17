#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Generate extended European Latin road templates for the pinned ftojke reader."""
import argparse
import hashlib
import math
from pathlib import Path
import string
import subprocess
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

REV = '7c97af07140ea46ffa0be0f53171f42c56816b7f'
FILES = {
    'kombi_defs.hpp': '0a8258848bc636ffb7a16d1f7dfee1eba33de21203d72d2ae887e380b1c7ea2b',
    'waze_banner.hpp': '8d33e66c801e44ecc264860ab401d06bc04d812ea2ee6f6ae99c6280755388b4',
    'waze_daemon.cpp': 'b539e5e129fe63b7f4234ca60f6923c510a3852b1a4710e3e0afc1cb8b864fdb',
    'waze_font_data.hpp': 'f8697c62c8f6285bae79f7777122de57143deadf9e7c6b70d1fa1dd98febd948',
    'waze_ipc.h': 'b376ef8fb6371b84f580dfd04ab098f85ab547e9543d394058eaa8a16b1cb47f',
}
BASE = string.ascii_letters + string.digits + 'ČĆĐŠŽčćđšž.-/()'
EXTRA = (
    "ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞŸẞ"
    "àáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿß"
    "ĀĂĄĈĊĎĒĖĘĚĜĞĠĢĤĦĨĪĮİĴĶĹĻĽŁŃŅŇŌŐŒŔŘŚŞȘŤŢȚŨŪŮŰŲŴŶŹŻ"
    "āăąĉċďēėęěĝğġģĥħĩīįıĵķĺļľłńņňōőœŕřśşșťţțũūůűųŵŷźż"
    "ẀẂẄẁẃẅ'&"
)
CHARS = BASE + EXTRA


def raster(font, ch):
    im = Image.new('L', (96, 96))
    ImageDraw.Draw(im).text((16, 64), ch, font=font, anchor='ls', fill=255)
    box = im.point([255 if i / 255 > 0.42 else 0 for i in range(256)]).getbbox()
    if not box:
        raise ValueError(f'empty glyph {ch!r}')
    return im.crop(box), box


def templates(path):
    # Match the reader's actual crop threshold and endpoint-aligned bilinear 16x16 sampling.
    with TTFont(path) as tt:
        missing = [c for c in CHARS if ord(c) not in tt.getBestCmap()]
    if missing:
        raise ValueError(f'{path} lacks {"".join(missing)}')
    font = ImageFont.truetype(str(path), 32)
    _, (_, top, _, bottom) = raster(font, 'H')
    cap = bottom - top - 1
    for ch in CHARS:
        im, (_, y0, _, y1) = raster(font, ch)
        w, h = im.size
        sx, sy = (w - 1) / 15, (h - 1) / 15
        grid = im.transform((16, 16), Image.Transform.AFFINE,
                            (sx, 0, (1 - sx) / 2, 0, sy, (1 - sy) / 2),
                            Image.Resampling.BILINEAR)
        raw = list(grid.tobytes())
        mean = sum(raw) / len(raw)
        norm = math.sqrt(sum((x - mean) ** 2 for x in raw))
        if not norm:
            continue  # solid rectangles are handled structurally
        vec = [max(-127, min(127, round(256 * (x - mean) / norm))) for x in raw]
        geometry = (math.sqrt(sum(x * x for x in vec)), w / h, h / cap,
                    (y0 - top) / cap, (y1 - bottom) / cap)
        key = ''.join('\\x%02x' % b for b in ch.encode())
        yield '    { "' + key + '", ' + ', '.join('%.5ff' % x for x in geometry) + ', { ' + ','.join(map(str, vec)) + ' } },'


def generate(src, dest, fonts):
    if src.resolve() == dest.resolve() or len(set(CHARS)) != len(CHARS):
        raise ValueError('distinct output directory and unique alphabet required')
    dest.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        data = (src / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f'expected unmodified {name} from {REV}')
        (dest / name).write_bytes(data.replace(b'\r\n', b'\n'))
    path = dest / 'waze_font_data.hpp'
    text = path.read_text()
    rows = [row for font in fonts for row in templates(font)]
    n = len(BASE) + len(rows)
    text = text.replace('kStreetCount = 77;', f'kStreetCount = {n};')
    text = text.replace('kStreetTemplates[77]', f'kStreetTemplates[{n}]')
    i = text.index('};', text.index('kStreetTemplates['))
    path.write_text(text[:i] + '\n'.join(rows) + '\n' + text[i:])
    here = Path(__file__).resolve().parent
    (dest / 'latin.hpp').write_bytes((here / 'latin.hpp').read_bytes())
    # Generate case classification from the actual alphabet without locale or ICU.
    with (dest / 'case_tables.inc').open('w') as stream:
        for name, check in [('lower', str.islower), ('upper', str.isupper)]:
            print('inline bool %s(unsigned cp) { switch (cp) {' % name, file=stream)
            for c in CHARS:
                if check(c):
                    print(f'case {ord(c)}:', file=stream)
            print('return true; default: return false; } }', file=stream)
    subprocess.run(['patch', '--batch', '--fuzz=0', '-i', str(here / 'streets.patch')], cwd=dest, check=True)
    print(f'{len(CHARS)} supported street characters, {n} templates, distance table unchanged')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('src', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('fonts', nargs='+', type=Path)
    args = ap.parse_args()
    generate(args.src, args.output, args.fonts)
