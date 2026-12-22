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

REV = 'c803d18c03e77c09e36f431811e6d553e2958c1e'
FILES = {
    'cp_log.h': '8939053da6e3a8706b3137a2ca16147c579a5e47421bc2a8b8b1523649a2b602',
    'kombi_defs.hpp': '6af4f4b5d657d8e1e6dab1ee3c589d9f381243cab1b44b5413777b9a3971fdef',
    'waze_banner.hpp': '61c15652595dbf2d6ff220db451d9c9ea4e0eae021327ab313821ecf3a009e91',
    'waze_daemon.cpp': 'e3802a481d908fda35812af969345186d1a6617461cc63a54997c6a9b4b19abb',
    'waze_font_data.hpp': 'f8697c62c8f6285bae79f7777122de57143deadf9e7c6b70d1fa1dd98febd948',
    'waze_ipc.h': '533f3f761dcef46e0b0952a12898e71b165735fd194bf9d192275d3ecc380bd8',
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


def templates(path, chars=CHARS, size=32):
    # Match the reader's actual crop threshold and endpoint-aligned bilinear 16x16 sampling.
    with TTFont(path) as tt:
        missing = [c for c in chars if ord(c) not in tt.getBestCmap()]
    if missing:
        raise ValueError(f'{path} lacks {"".join(missing)}')
    font = ImageFont.truetype(str(path), size)
    _, (_, top, _, bottom) = raster(font, 'H')
    cap = bottom - top - 1
    for ch in chars:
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
    # Verify the target ABI too. The host replay alone cannot check QNX padding.
    with (dest / 'waze_daemon.cpp').open('a') as daemon:
        daemon.write('\ntypedef char Check6waRecord[(CP_WAZE_BASE_SIZE == 184 && '
                     'sizeof(cp_waze_state_t) == 208) ? 1 : -1];\n')
    path = dest / 'waze_font_data.hpp'
    text = path.read_text()
    # Keep the original classifier intact. Only retry an invalid leading t
    # against high-resolution samples of a one with a broad foot.
    ones = [row for font in fonts for row in templates(font, '1', 61)]
    i = text.index('static const int kDistCount')
    text = text[:i] + 'static const GlyphTemplate kLeadingOne[] = {\n' + '\n'.join(ones) + '\n};\n' + text[i:]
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
    print(f'{len(CHARS)} supported street characters, {n} templates, original distance table plus leading-one fallback')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('src', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('fonts', nargs='+', type=Path)
    args = ap.parse_args()
    generate(args.src, args.output, args.fonts)
