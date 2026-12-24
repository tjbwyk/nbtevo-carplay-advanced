// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Off-car test harness. Reads synthetic RGB frames and emits polygons or reader comparisons.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif
#include "waze_banner.hpp"
#include "waze_ipc.h"
#include "bridge.h"
#ifdef COMPARE_PR108
#include "wazecard.h"
#endif

using namespace waze6wa;
static_assert(sizeof(cp_waze_state_t) == bytes && CP_WAZE_BASE_SIZE == baseBytes, "unexpected Waze IPC layout");
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "replay check failed at line %d: %s\n", __LINE__, #x); exit(1); } } while (0)

static struct chs_area_info area6wa() {
  struct chs_area_info a = {};
  a.installed = a.allowed = a.available = CHS_KIND_DRAWING;
  a.width = 126;
  a.height = 77;
  a.poly_flags = CHS_POLY_FILLED | CHS_POLY_CONCAVE;
  a.poly_points = 40;
  a.poly_count = 64;
  a.text_slots = 3;
  a.text_roles = (1 << CHS_TEXT_ROAD) | (1 << CHS_TEXT_DISTANCE) | (1 << CHS_TEXT_UNIT);
  return a;
}

static const Conditions ready = {true, true, true, true, false, false};
static chs_drawing drawing;
static Byte pixels[1440 * 540 * 3];

static cp_waze_state_t observation(const cp::waze::ParsedBanner &b, Time t) {
  cp_waze_state_t s = {};
  s.magic = CP_WAZE_STATE_MAGIC;
  s.version = CP_WAZE_STATE_VERSION;
  s.ts_ms = t;
  if (!b.valid || b.layout < 0 || b.layout > 1 || b.dist_text.size() >= sizeof s.dist_text ||
      b.road.size() >= sizeof s.road || b.lanes.size() > CP_WAZE_MAX_LANES)
    return s;
  s.flags = (uint16_t)b.layout;
  s.valid = 1;
  s.direction = b.direction;
  s.roundabout_exit = b.roundabout_exit;
  s.arrival = b.arrival;
  s.unit = b.unit;
  s.distance_m = b.distance_m;
  strcpy(s.dist_text, b.dist_text.c_str());
  strcpy(s.road, b.road.c_str());
  if (!b.lanes.empty()) {
    s.flags |= CP_WAZE_HAS_LANES;
    s.lane_count = (int)b.lanes.size();
    for (int i = 0; i < s.lane_count; ++i) {
      s.lane_kind[i] = b.lanes[i].kind;
      s.lane_arrow[i] = b.lanes[i].arrow;
    }
  }
  return s;
}

static Action tick(Replay &r, const cp_waze_state_t &s, Time now, Conditions c = ready,
                   const struct chs_area_info &a = area6wa(), unsigned n = bytes) {
  Action act = r.update(c, a, reinterpret_cast<const Byte *>(&s), n, now, drawing);
  if (act != Draw) {
    CHECK(!drawing.n_poly && !drawing.n_pt && !drawing.n_text);
    return act;
  }
  CHECK(drawing.n_poly && drawing.n_pt && drawing.n_poly <= a.poly_count);
  CHECK(drawing.n_text >= 2 && drawing.n_text <= a.text_slots && drawing.bar == CHS_DRAW_NO_BAR);
  CHECK(drawing.text[0].role == CHS_TEXT_DISTANCE && drawing.text[1].role == CHS_TEXT_UNIT);
  for (int i = 0; i < drawing.n_poly; ++i) {
    const chs_draw_poly &p = drawing.poly[i];
    CHECK(p.n >= 3 && p.n <= a.poly_points && p.first + p.n <= drawing.n_pt);
  }
  for (int i = 0; i < drawing.n_pt; ++i) {
    const chs_pt &p = drawing.pt[i];
    CHECK(p.x >= 0 && p.x < a.width && p.y >= 0 && p.y < a.height);
  }
  return act;
}

static void testPolicy() {
  cp::waze::ParsedBanner b;
  b.valid = true; b.direction = 6; b.layout = 0; b.unit = 3; b.distance_m = 250;
  b.dist_text = "250"; b.road = "Testweg";
  cp_waze_state_t first = observation(b, 1000), second = observation(b, 1400);
  Replay r(500);
  CHECK(tick(r, first, 1000, ready, area6wa(), baseBytes) == Idle);
  CHECK(tick(r, first, 1300) == Idle);
  CHECK(tick(r, second, 1400) == Draw);
  CHECK(tick(r, second, 1400 + ttl + 1) == Clear);
  CHECK(tick(r, second, 4000) == Idle);

  Replay delayed(500);
  CHECK(tick(delayed, first, 1000) == Idle);
  CHECK(tick(delayed, second, 1000 + ttl + 1) == Idle);
  CHECK(tick(delayed, observation(b, 3400), 3400) == Draw);

  for (int i = 0; i < 7; ++i) {
    Replay session(500);
    CHECK(tick(session, first, 1000) == Idle);
    CHECK(tick(session, second, 1400) == Draw);
    Conditions c = ready;
    struct chs_area_info area = area6wa();
    if (i == 0) c.nativeBusy = true;
    if (i == 1) c.bmwOrAlert = true;
    if (i == 2) area.available = 0;
    if (i == 3) c.enabled = false;
    if (i == 4) c.parked = false;
    if (i == 5) c.carplay = false;
    if (i == 6) c.primary6wa = false;
    CHECK(tick(session, second, 1500, c, area) == (i < 3 ? Yield : Clear));
    CHECK(tick(session, second, 1600) == Idle);
    CHECK(tick(session, observation(b, 1800), 1800) == Idle);
    CHECK(tick(session, observation(b, 2100), 2100) == (i < 3 ? Draw : Idle));
  }

  Replay timed(500);
  CHECK(tick(timed, first, 1000) == Idle);
  CHECK(tick(timed, second, 1400) == Draw);
  CHECK(tick(timed, observation(b, 90500), 90500) == Clear);
  CHECK(tick(timed, observation(b, 90600), 90600) == Idle);
  CHECK(tick(timed, observation(b, 90900), 90900) == Idle);

  for (int i = 0; i < 12; ++i) {
    Replay test(500);
    CHECK(tick(test, first, 1000) == Idle);
    CHECK(tick(test, second, 1400) == Draw);
    auto bad = observation(b, 1600);
    auto area = area6wa();
    if (i == 0) bad.valid = 0;
    if (i == 1) bad.distance_m = 25;
    if (i == 2) bad.direction = 99;
    if (i == 3) bad.ts_ms = 1700;
    if (i == 4) bad.ts_ms = 1300;
    if (i == 5) bad.flags = CP_WAZE_HAS_LANES;
    if (i == 6) bad.unit = 1;
    if (i == 7) area.text_roles = 1 << CHS_TEXT_ROAD;
    if (i == 8) area.text_chars = 2;
    if (i == 9) area.poly_flags = 0;
    if (i == 10) bad.direction = 7;
    CHECK(tick(test, bad, 1600, ready, area, i == 11 ? 207 : bytes) == Clear);
  }
  Replay changing(500);
  CHECK(tick(changing, first, 1000) == Idle);
  CHECK(tick(changing, second, 1400) == Draw);
  b.road = "Testlaan";
  CHECK(tick(changing, observation(b, 1600), 1600) == Draw && drawing.n_text == 2);
  CHECK(tick(changing, observation(b, 1800), 1800) == Draw && drawing.n_text == 3);
  CHECK(!strcmp(drawing.text[2].text, "Testlaan"));
  b.direction = 7;
  CHECK(tick(changing, observation(b, 2000), 2000) == Clear);
  CHECK(tick(changing, observation(b, 2200), 2200) == Draw);
  b.road = "Testweg";
  CHECK(tick(changing, observation(b, 2200), 2300) == Clear);

  Replay decimal(500);
  b.unit = 0; b.dist_text = "7,2"; b.distance_m = 7200; b.road = "Caf\xc3\xa9";
  CHECK(tick(decimal, observation(b, 1000), 1000) == Idle);
  auto area = area6wa();
  area.text_chars = 4;
  CHECK(tick(decimal, observation(b, 1400), 1400, ready, area) == Draw);
  CHECK(!strcmp(drawing.text[0].text, "7,2") && !strcmp(drawing.text[1].text, "km"));
  CHECK(!strcmp(drawing.text[2].text, b.road.c_str()));
  b.distance_m = 72000;
  CHECK(tick(decimal, observation(b, 1700), 1700) == Clear);
}

#ifdef COMPARE_PR108
// Only veto contradictory results. PR 108 does not recognize Dashboard and
// cannot supply a missing EU reading. Never splice fields from two readers.
static bool conflicts(const Guide &g, const wz::Result &alt) {
  if (alt.why != wz::kOk)
    return false;
  const bool sameHeading = g.angle == alt.angle ||
                           ((g.angle == 180 || g.angle == -180) && (alt.angle == 180 || alt.angle == -180));
  return g.type != unsigned(alt.type) || !sameHeading || g.dist != alt.dist_m || g.units != unsigned(alt.units);
}

// The two readers take different pixel formats. Compare the same input pixels,
// after decoding the EU result into the iAP2 types used by the RC.1 renderer.
static void compareReaders(unsigned w, unsigned h, const cp::waze::FrameView &frame) {
  static Byte bgrx[1440 * 540 * 4];
  for (unsigned i = 0; i < w * h; ++i) {
    bgrx[4 * i] = pixels[3 * i + 2];
    bgrx[4 * i + 1] = pixels[3 * i + 1];
    bgrx[4 * i + 2] = pixels[3 * i];
    bgrx[4 * i + 3] = 255;
  }
  wz::Pic pic = {bgrx, int(w), int(h), int(w * 4), 0, 0, 0, 0};
  Replay replay(500);
  for (unsigned t : {1000u, 1400u}) {
    auto record = observation(cp::waze::parseFrame(frame), t);
    Guide g = {};
    const bool valid = decode(reinterpret_cast<const Byte *>(&record), bytes, t, g);
    wz::Result alt = {};
    wz::read(pic, alt);
    if (valid && conflicts(g, alt))
      record.valid = 0;
    Action result = tick(replay, record, t);
    if (t == 1000) {
      CHECK(result == Idle);
      continue;
    }
    if (valid)
      printf("%u %d %u %u", g.type, g.angle, g.dist, g.units);
    else
      printf("-");
    if (alt.why == wz::kOk)
      printf("|%d %d %u %d", alt.type, alt.angle, alt.dist_m, alt.units);
    else
      printf("|-");
    puts(result == Draw ? "|draw" : "|skip");
    if (result == Draw) {
      // Even if the arrow is unchanged, a new distance disagreement must
      // remove an already visible turn instead of keeping it until timeout.
      alt.why = wz::kOk;
      alt.type = g.type;
      alt.angle = g.angle;
      alt.units = g.units;
      alt.dist_m = g.dist + 100;
      record.ts_ms = 1800;
      if (conflicts(g, alt))
        record.valid = 0;
      CHECK(tick(replay, record, 1800) == Clear);
    }
  }
}
#endif

// One RGB frame per test, with two independently parsed samples and a blank frame.
int main(int argc, char **argv) {
#ifdef _WIN32
  _setmode(_fileno(stdin), _O_BINARY);
#endif
  testPolicy();
#ifdef COMPARE_PR108
  bool compare = argc == 2 && !strcmp(argv[1], "--compare");
#endif
  unsigned w, layout, direction, metres, road;
  unsigned cases = 0;
  const char *names[] = {"Teststraat", "Müllerstraße", "België", "Łódź"};
  while (scanf("%u %u %u %u %u", &w, &layout, &direction, &metres, &road) == 5) {
    CHECK(road < sizeof(names) / sizeof(*names));
    CHECK(getchar() == '\n' && (w == 1280 || w == 1440));
    const unsigned h = w * 3 / 8, size = 3 * w * h;
    CHECK(fread(pixels, 1, size, stdin) == size);
    cp::waze::FrameView frame(pixels, w, h, 3 * w, cp::waze::FMT_RGB);
#ifdef COMPARE_PR108
    if (compare) {
      compareReaders(w, h, frame);
      ++cases;
      continue;
    }
#endif
    Replay replay(500);
    cp::waze::WazeTracker tracker(2, 4000);
    for (unsigned t : {1000u, 1400u}) {
      auto b = cp::waze::parseFrame(frame);
      tracker.update(b, t);
      CHECK(b.valid && (unsigned)b.layout == layout && (unsigned)b.direction == direction);
      CHECK((unsigned)b.distance_m == metres);
      CHECK(tick(replay, observation(b, t), t) == (t == 1000 ? Idle : Draw));
    }
    CHECK(!strcmp(drawing.text[0].text, metres == 250 ? "250" : "7.2"));
    CHECK(!strcmp(drawing.text[1].text, metres == 250 ? "m" : "km"));
    CHECK(drawing.n_text == 3 && !strcmp(drawing.text[2].text, names[road]));
    // For these right-angle turns the stem and the tip straddle the centre.
    int bottom = 0;
    for (int i = 0; i < drawing.n_pt; ++i)
      if (drawing.pt[i].y > bottom)
        bottom = drawing.pt[i].y;
    bool tip = false;
    for (int i = 0; i < drawing.n_pt; ++i) {
      const auto &q = drawing.pt[i];
      int offset = (q.x - 63) * (direction == 6 ? -1 : 1);
      if (q.y == bottom)
        CHECK(offset < 0);
      if (offset > 15 && q.y < bottom - 15)
        tip = true;
    }
    CHECK(tip);
    printf("%u %u %u %u %u", w, layout, direction, metres, road);
    for (int i = 0; i < drawing.n_poly; ++i) {
      const auto &p = drawing.poly[i];
      printf("|%u", p.tone);
      for (int j = 0; j < p.n; ++j) {
        const auto &q = drawing.pt[p.first + j];
        printf(" %d,%d", q.x, q.y);
      }
    }
    puts("");
    memset(pixels, 0, size);
    auto empty = cp::waze::parseFrame(frame);
    // RC7 retains its previous result across a blank frame. Feed only the
    // current observation into the RC.1 path, never a re-stamped held turn.
    CHECK(tracker.update(empty, 1800).valid);
    CHECK(!empty.valid && tick(replay, observation(empty, 1800), 1800) == Clear);
    CHECK(tick(replay, observation(empty, 2100), 2100) == Idle);
    CHECK(!tracker.update(empty, 5400).valid);
    ++cases;
  }
  CHECK(feof(stdin) && cases);
  return 0;
}
