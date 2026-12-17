// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
#include <string>
namespace european {
// Only called for text assembled from known UTF-8 templates.
inline unsigned next(const std::string& s, size_t& pos) {
    unsigned cp = (unsigned char)s[pos++];
    if (cp < 128) return cp;
    int tail = cp < 224 ? 1 : 2;
    cp &= tail == 1 ? 31 : 15;
    while (tail-- && pos < s.size()) cp = (cp << 6) | (s[pos++] & 63);
    return cp;
}
inline bool diaeresis(const char* ch) {
    const unsigned char* u = (const unsigned char*)ch;
    if (u[0] == 0xc3) {
        switch (u[1]) {
            case 0x84: case 0x8b: case 0x8f: case 0x96: case 0x9c: // Ä Ë Ï Ö Ü
            case 0xa4: case 0xab: case 0xaf: case 0xb6: case 0xbc: case 0xbf: return true;
        }
    }
    return (u[0] == 0xc5 && u[1] == 0xb8) || // Ÿ
           (u[0] == 0xe1 && u[1] == 0xba && (u[2] == 0x84 || u[2] == 0x85)); // Ẅ ẅ
}
#include "case_tables.inc"
}
