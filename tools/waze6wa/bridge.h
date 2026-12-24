// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Host replay only. No file, device, timer, service or transport operations.
#pragma once
#include <string.h>
#include "rgchsdraw.h"

// Supply just the Guide fields the existing MOST record decoder fills.
namespace waze6wa {
typedef unsigned u32;
struct Guide {
  bool active;
  u32 type, index, dist, units, jtype, roadFrom;
  int angle;
  char distS[24], road[96];
};
}  // namespace waze6wa
#define HUD_WAZE_DECODE_ONLY
#include "../../src/waze6wa.h"
#undef HUD_WAZE_DECODE_ONLY

namespace waze6wa {
enum Action { Idle, Draw, Clear, Yield };
struct Conditions {
  bool enabled, parked, carplay, primary6wa;
  bool bmwOrAlert, nativeBusy;  // includes native loading, locating, reroute and arrival
};

inline void line(chs_drawing &out, unsigned role, const char *s, unsigned limit) {
  chs_draw_text &t = out.text[out.n_text++];
  t.role = (uint8_t)role;
  unsigned i = 0;
  // All strings have already passed UTF-8 validation and fit the output field.
  while (s[i] && limit--) {
    do {
      t.text[i] = s[i];
      ++i;
    } while ((s[i] & 0xc0) == 0x80);
  }
  t.text[i] = 0;
}

inline bool picture(const Guide &g, const struct chs_area_info &area, chs_drawing &out) {
  if (!(area.installed & area.allowed & area.available & CHS_KIND_DRAWING) ||
      !(area.text_roles & (1u << CHS_TEXT_DISTANCE)) || !(area.text_roles & (1u << CHS_TEXT_UNIT)) ||
      area.text_slots < 2 || !area.width || !area.height || area.poly_points < 3 || !area.poly_count)
    return false;
  unsigned max = area.text_chars && area.text_chars < 32 ? area.text_chars : 32;
  unsigned digits = 0;
  while (g.distS[digits])
    ++digits;
  if (digits > max || (!g.units && max < 2))
    return false;  // never shorten the distance or drop its unit
  rgd_pic p = {};
  p.type = g.type;
  p.angle = g.angle;
  p.jtype = g.jtype;
  rgd_look look = {};
  look.no_lanes = 1;
  unsigned flags = rgd_picture(&p, &look, &area, &out);
  if (!(flags & RGD_DRAWN) || (flags & RGD_CLAMPED))
    return false;
  out.bar = CHS_DRAW_NO_BAR;
  line(out, CHS_TEXT_DISTANCE, g.distS, max);
  line(out, CHS_TEXT_UNIT, g.units == 2 ? "m" : "km", max);
  if (area.text_slots >= 3 && (area.text_roles & (1u << CHS_TEXT_ROAD)) && g.road[0])
    line(out, CHS_TEXT_ROAD, g.road, max);
  return true;
}

// One instance per explicitly started parked replay. Use the original observation
// timestamp, never a tracker heartbeat. Duplicate polls cannot confirm a turn.
class Replay {
  Time start, last, floor, candidateTime;
  bool shown, stopped;
  Guide candidate;

  Action drop(bool competing) {
    candidate = Guide{};
    candidateTime = 0;
    floor = last;
    if (!shown)
      return Idle;
    shown = false;
    return competing ? Yield : Clear;
  }

public:
  explicit Replay(Time begin)
      : start(begin), last(begin), floor(begin), candidateTime(0), shown(false), stopped(false), candidate() {}

  Action update(const Conditions &c, const struct chs_area_info &area, const Byte *data, unsigned size,
                Time now, chs_drawing &out) {
    out = chs_drawing{};
    if (now < last || now - start >= 90000 || !c.enabled || !c.parked || !c.carplay || !c.primary6wa)
      stopped = true;
    last = now;
    bool competing = c.bmwOrAlert || c.nativeBusy || !(area.available & area.allowed & CHS_KIND_DRAWING);
    if (stopped || competing)
      return drop(competing);
    Guide g;
    if (!decode(data, size, now, g))
      return drop(false);
    const Time stamp = Time(word(data + 8)) | (Time(word(data + 12)) << 32);
    if (stamp <= floor || stamp < candidateTime)
      return drop(false);
    bool sameRoad = strcmp(candidate.road, g.road) == 0;
    if (candidateTime == stamp) {
      // The writer must never change a record under the same timestamp.
      if (candidate.index != g.index || candidate.dist != g.dist || candidate.units != g.units ||
          !sameRoad || strcmp(candidate.distS, g.distS))
        return drop(false);
      return Idle;
    }
    bool confirm = candidate.index == g.index && now - candidateTime <= ttl &&
                   candidate.dist == g.dist && candidate.units == g.units;
    candidate = g;
    candidateTime = stamp;
    if (!confirm) {
      bool previous = shown;
      shown = false;
      return previous ? Clear : Idle;
    }
    // The full drawing replaces the previous one. Leave out an unstable street.
    if (!sameRoad)
      g.road[0] = 0;
    if (!picture(g, area, out)) {
      out = chs_drawing{};
      return drop(false);
    }
    shown = true;
    return Draw;
  }
};
}  // namespace waze6wa
