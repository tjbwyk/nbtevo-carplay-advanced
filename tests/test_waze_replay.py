"""Optional Linux host integration. Set CPA_WAZE_SRC to the pinned companion checkout's src directory."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest

import test_hud_6wb_path as most

# Use the actual v1 writer and tracker, in a temporary working directory.
# The daemon's main and libscreen capture loop are never started.
DRIVER = r'''
#include "waze_ipc.h"
#undef CP_WAZE_STATE_PATH
#define CP_WAZE_STATE_PATH "cphud_waze.state"
#define main original_main
#include "waze_daemon.cpp"
#undef main
int main(int argc, char **argv) {
#ifdef CP_WAZE_HAS_LANES
  static_assert(CP_WAZE_BASE_SIZE == 184 && sizeof(cp_waze_state_t) == 208, "IPC v1 with lanes");
#else
  static_assert(sizeof(cp_waze_state_t) == 184, "IPC v1");
#endif
  if (argc != 2) return 2;
  int w = 0, h = 0;
  std::vector<uint8_t> rgb;
  if (!load_ppm(argv[1], w, h, rgb)) return 3;
  cp::waze::FrameView frame(rgb.data(), w, h, w * 3, cp::waze::FMT_RGB);
  cp::waze::WazeTracker tracker(2, 4000);
  for (int t = 7630; t <= 8000; t += 370) {
    cp::waze::ParsedBanner obs = cp::waze::parseFrame(frame);
    write_state_atomic(tracker.update(obs, t), t);
  }
  return 0;
}
'''


def make_frame(dash, left, width, font, road="Teststraat", street_font=None, size=32, distance="250 m"):
    from PIL import Image, ImageDraw, ImageFont
    frame = Image.new("RGB", (1440, 540), (60, 110, 150))
    draw = ImageDraw.Draw(frame)
    x, y = (880, 19) if dash else (122, 12)
    draw.rectangle((x, y, x + 495, y + 170), fill="black")

    def coords(pts):
        return [(x + 20 + (84 - a if left else a), y + 18 + b) for a, b in pts]

    draw.line(coords([(26, 74), (26, 36), (60, 36)]), fill="white", width=7)
    draw.polygon(coords([(68, 36), (52, 25), (52, 47)]), fill="white")
    draw.text((x + 120, y + 88), distance, fill="white", font=ImageFont.truetype(font, 61), anchor="ls")
    draw.text((x + 25, y + 136), road, fill="white", font=ImageFont.truetype(street_font or font, size), anchor="ls")
    return frame.resize((width, width * 3 // 8))


@unittest.skipUnless(os.getenv('CPA_WAZE_SRC'), 'set CPA_WAZE_SRC for the external OCR integration test')
class Replay(unittest.TestCase):
    def test_tracker_to_most(self):
        from PIL import Image
        src = Path(os.environ['CPA_WAZE_SRC']).resolve()
        font = os.getenv('CPA_WAZE_FONT', 'DejaVuSans-Bold.ttf')
        self.assertTrue(shutil.which('g++'))
        fixture = most.Hud6wbPath
        fixture.setUpClass()
        self.addCleanup(fixture.tearDownClass)
        d = Path(fixture.tmp.name)
        host = fixture('test_waze_6wa_draws_and_clears')
        (d / 'hud_car').write_text('6wa')
        (d / 'cpa-waze-6wa.enabled').write_text('1')
        (d / 'driver.cpp').write_text(DRIVER)
        subprocess.run(['g++', '-std=c++11', '-O2', '-I', str(src), 'driver.cpp', '-ldl', '-o', 'replay'], cwd=d, check=True)

        def run(frame):
            frame.save(d / 'frame.ppm')
            subprocess.run(['./replay', 'frame.ppm'], cwd=d, timeout=10, check=True)
            return host.run_h('switches', 'clock 8500', 'waze', 'clock 10600', 'waze')

        for w in [1280, 1440]:
            for dash in [False, True]:
                for left in [False, True]:
                    with self.subTest(width=w, dash=dash, left=left):
                        lines = run(make_frame(dash, left, w, font))
                        self.assertEqual(host.line(lines, 'TURN'), ['TURN ocr ' + ('1 -90' if left else '2 90') + ' 250 m'])
                        self.assertIn(bytes([0, 2, 0]) + 'Teststraat'.encode('utf-16-be') + bytes(2), host.texts(lines))
                        calls = host.calls(lines)
                        self.assertTrue(any(i == 0 and code == 0x21d for _, i, code, _ in calls))
                        self.assertTrue(any(i == 0 and code == 0x204 and data == bytes([0, 1, 0]) for _, i, code, data in calls))
        # Exercise the staged European reader through the same tracker, writer and MOST path.
        if (src / 'latin.hpp').is_file():
            for width in (1280, 1440):
                for dash in (False, True):
                    # Include the 7.2 km / 72 km confusion reported in st1ng #108.
                    for label in ('1.2 km', '1,2 km', '7.2 km', '7,2 km', '50 m'):
                        with self.subTest(width=width, dashboard=dash, distance=label):
                            lines = run(make_frame(dash, False, width, font, distance=label))
                            self.assertEqual(host.line(lines, 'TURN'), ['TURN ocr 2 90 ' + label.replace(',', '.')])
                    for road in ('Müllerstraße', 'Königstraße', 'Café', 'België', 'Zürich', 'Große Allee',
                                 'São', 'Málaga', 'Łódź', 'Česká', 'A12', 'IJsselmeer'):
                        with self.subTest(width=width, dashboard=dash, road=road):
                            left = road != 'Łódź'  # Right arrow used to crop the first stroke of Ł.
                            lines = run(make_frame(dash, left, width, font, road))
                            expected = '1 -90' if left else '2 90'
                            self.assertEqual(host.line(lines, 'TURN'), [f'TURN ocr {expected} 250 m'])
                            self.assertIn(bytes([0, 2, 0]) + road.encode('utf-16-be') + bytes(2), host.texts(lines))
        self.assertFalse(host.line(run(Image.new("RGB", (1280, 480))), 'TURN'))
