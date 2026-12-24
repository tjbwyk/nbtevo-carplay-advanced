// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Included inside hud.h after Guide. Optional short stationary tests on a MOST 6WA.
// The producer is external. See docs/WAZE_6WA.md for the v1 source and limitations.
// ftojke cp_waze_state_t v1, little endian. Avoid casting an unaligned buffer.
namespace waze6wa {
typedef unsigned char Byte;
typedef unsigned long long Time;
enum {
  baseBytes = 184,
  bytes = 208,  // RC7 v1 including the optional lane row and trailing padding
  ttl = 2200
};  // producer heartbeat 1500 ms
inline u32 word(const Byte *b) {
  return u32(b[0]) | (u32(b[1]) << 8) | (u32(b[2]) << 16) | (u32(b[3]) << 24);
}
inline bool roadName(char *out, const Byte *s) {
  unsigned i = 0, n = 0;
  while (i < 128 && s[i]) {
    const unsigned c = s[i];
    unsigned len = c < 128 ? 1 : c < 194 ? 0 : c < 224 ? 2 : c < 240 ? 3 : c < 245 ? 4 : 0;
    if (!len || i + len >= 128)
      return false;
    unsigned cp = len == 1 ? c : c & (127u >> len);
    for (unsigned j = 1; j < len; ++j) {
      if ((s[i + j] & 192) != 128)
        return false;
      cp = (cp << 6) | (s[i + j] & 63);
    }
    if (cp < 32 || (cp >= 127 && cp <= 159) || (len == 3 && cp < 2048) || (len == 4 && cp < 65536) || cp > 0x10ffff ||
        (cp >= 0xd800 && cp <= 0xdfff) || (cp >= 0x202a && cp <= 0x202e) || (cp >= 0x2066 && cp <= 0x2069))
      return false;
    if (i + len < 96) {
      for (unsigned j = 0; j < len; ++j)
        out[n++] = char(s[i + j]);
    }
    i += len;
  }
  out[n] = 0;
  return i < 128;
}
inline bool distance(Guide &g, const Byte *p, u32 unit, u32 metres) {
  // NL/EU bench profile. Validate the text against the daemon's value.
  if ((unit != 0 && unit != 3) || metres > 2000000)
    return false;
  unsigned i = 0, val = 0, scale = 1;
  bool point = false;
  for (; i < 8 && p[i]; ++i) {
    unsigned c = p[i];
    if (c >= '0' && c <= '9') {
      val = val * 10 + c - '0';
      if (point)
        scale *= 10;
    } else if (unit == 0 && !point && i && (c == '.' || c == ','))
      point = true;
    else
      return false;
    g.distS[i] = char(c);
  }
  if (!i || p[i] || (point && scale == 1) || scale > 1000 || val > 2000000)
    return false;
  // Avoid an unsigned division helper on freestanding ARM.
  if (unit == 0)
    val *= scale == 1 ? 1000 : scale == 10 ? 100 : scale == 100 ? 10 : 1;
  if (val != metres)
    return false;
  g.distS[i] = 0;
  g.dist = metres;
  g.units = unit == 3 ? 2 : 0;
  return true;
}
inline bool decode(const Byte *b, unsigned size, Time now, Guide &out) {
  if (!b || (size != baseBytes && size != bytes) || word(b) != 0x57415a45u ||
      (word(b + 4) & 65535u) != 1 || word(b + 16) != 1)
    return false;
  // This 6WA profile shows only the maneuver, distance and road. Never read a
  // stale lane tail without its flag, or accept a flagged but incomplete row.
  u32 flags = word(b + 4) >> 16;
  if (flags == 0x100) {
    if (size != bytes || word(b + 28))
      return false;
    u32 count = word(b + baseBytes);
    if (count < 2 || count > 8)
      return false;
    bool recommended = false;
    for (u32 i = 0; i < count; ++i) {
      Byte kind = b[188 + i], arrow = b[196 + i];
      if ((kind != 1 && kind != 2) || arrow < 1 || arrow > 9)
        return false;
      if (kind == 1)
        recommended = true;
    }
    if (!recommended)
      return false;
  } else if (flags > 1)
    return false;
  Time ts = Time(word(b + 8)) | (Time(word(b + 12)) << 32);
  if (!ts || ts > now || now - ts > ttl)
    return false;
  u32 d = word(b + 20), ex = word(b + 24), arrival = word(b + 28);
  if (arrival > 1 || (arrival && d != 10) || ex > 9 || (ex && (d < 15 || d > 23)))
    return false;
  Guide g;
  memset(&g, 0, sizeof g);
  if (!distance(g, b + 40, word(b + 32), word(b + 36)))
    return false;
  if (!roadName(g.road, b + 56))
    g.road[0] = 0;
  if (!g.road[0])
    g.roadFrom = 3;
  switch (d) {
    case 1:
      g.type = 3;
      break;
    case 2:
      g.type = 49;
      g.angle = -45;
      break;
    case 3:
      g.type = 50;
      g.angle = 45;
      break;
    case 4:
      g.type = 47;
      g.angle = -135;
      break;
    case 5:
      g.type = 48;
      g.angle = 135;
      break;
    case 6:
      g.type = 1;
      g.angle = -90;
      break;
    case 7:
      g.type = 2;
      g.angle = 90;
      break;
    case 8:
      g.type = 4;
      g.angle = -180;
      break;
    case 10:
      g.type = 12;
      break;
    case 28:
      g.type = 22;
      g.angle = -45;
      break;
    case 29:
      g.type = 23;
      g.angle = 45;
      break;
    case 37:
      g.type = 13;
      g.angle = -45;
      break;
    case 38:
      g.type = 14;
      g.angle = 45;
      break;
    default: {
      // Only accept a directional RHT roundabout. Never guess an angle from exit number.
      if (d < 16 || d > 23)
        return false;
      const int angles[8] = { 0, 45, 90, 135, 180, -135, -90, -45 };
      g.angle = angles[d - 16];
      g.type = ex ? 27 + ex : 6;
      g.jtype = 1;
    }
  }
  g.index = 0x57000000u | (d << 8) | ex;  // synthetic, not a route step counter
  g.active = true;
  out = g;
  return true;
}

#ifndef HUD_WAZE_DECODE_ONLY  // host tests use the same decoder without the QNX session and file helpers
#ifndef HUD_WAZE_DIR
#define HUD_WAZE_DIR "/dev/shmem/"
#endif
inline bool gate() {
  int fd = open(HUD_WAZE_DIR "cpa-waze-6wa.enabled", 0);
  if (fd < 0)
    return false;
  char buf[3];
  long n = read(fd, buf, sizeof buf);
  close(fd);
  return (n == 1 || (n == 2 && buf[1] == '\n')) && buf[0] == '1';
}
inline bool snapshot(Guide &g) {
  if (g_car != kCar6wa || g_6wb || g_inst != 0 || g_mirror || !gate())
    return false;
  int fd = open(HUD_WAZE_DIR "cphud_waze.state", 0);
  if (fd < 0)
    return false;
  Byte b[bytes + 1];
  long n = read(fd, b, sizeof b);
  close(fd);
  if (n != baseBytes && n != bytes)
    return false;
#ifdef HUD_FAKE_CLOCK
  Time now = nowMs();
#else
  hud_timespec t;
  if (clock_gettime(2, &t) != 0 || t.sec < 0 || t.nsec < 0 || t.nsec >= 1000000000)
    return false;
  Time now = Time(t.sec) * 1000 + unsigned(t.nsec / 1000000);
#endif
  return decode(b, unsigned(n), now, g);
}
inline bool choose(bool enabled, Guide &g, bool &wasWaze) {
  const bool previous = wasWaze;
  wasWaze = false;
  if (!enabled)
    return false;
  bool got = readGuide(g);
  if (got && g.active)
    return true;
  if ((!got || (!g.hold && !g.arrived)) && snapshot(g)) {
    wasWaze = true;
    return true;
  }
  // Immediately drop the last OCR frame, bypass the native route-gap hold.
  return previous ? false : got;
}
#endif
}  // namespace waze6wa
