// Offline only. Build with the original RC.1 rgchsdraw.cpp and 0.5.21 clusterhud.h.
#include "rgchsdraw.h"
#include <algorithm>
#include <cstdio>

int main() {
    unsigned passed = 0, failed = 0;
    for (unsigned type : {1, 2, 47, 48, 49, 50, 13, 14, 22, 23, 4, 15, 16, 17}) {
        for (unsigned level = 0; level <= 8; ++level) {
            for (int lanes : {0, 3}) {
                struct chs_area_info area = {};
                area.width = 176;  // Synthetic area, not a measurement of the owner's car.
                area.height = 126;
                area.poly_flags = CHS_POLY_FILLED | CHS_POLY_CONCAVE;
                area.poly_points = 96;
                rgd_pic pic = {};
                pic.type = type;
                pic.level = level;
                pic.angle = 90;
                pic.nl = lanes;
                rgd_look look = {};
                chs_drawing before = {}, after = {};
                area.arrow = {70, 20, 100, 100};
                auto a = rgd_picture(&pic, &look, &area, &before);
                area.arrow = {55, 20, 100, 100};
                auto b = rgd_picture(&pic, &look, &area, &after);
                bool ok = a == b && (a & RGD_DRAWN) && !(a & RGD_CLAMPED) &&
                          before.n_pt == after.n_pt && before.n_poly == after.n_poly;
                int right = 0, moved = 0;
                for (unsigned i = 0; ok && i < before.n_pt; ++i) {
                    ok = before.pt[i].x - 15 == after.pt[i].x && before.pt[i].y == after.pt[i].y;
                    right = std::max(right, int(before.pt[i].x));
                    moved = std::max(moved, int(after.pt[i].x));
                }
                if (type == 2 && !level && !lanes)
                    std::printf("Right turn, max X: %d -> %d\n", right, moved);
                if (ok) {
                    ++passed;
                } else {
                    ++failed;
                    std::printf("Mismatch type=%u level=%u lanes=%d\n", type, level, lanes);
                }
            }
        }
    }
    std::printf("Exact translations: %u, failures: %u\n", passed, failed);
    return failed != 0;
}
