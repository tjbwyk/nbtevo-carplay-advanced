// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Clang EABI memory helpers for the QNX 6.5 C runtime (base PCS).
#include <string.h>
#define MEMORY(suffix) \
    void __aeabi_memcpy##suffix(void *d, const void *s, size_t n) { memcpy(d, s, n); } \
    void __aeabi_memmove##suffix(void *d, const void *s, size_t n) { memmove(d, s, n); } \
    void __aeabi_memclr##suffix(void *d, size_t n) { memset(d, 0, n); } \
    void __aeabi_memset##suffix(void *d, size_t n, int c) { memset(d, c, n); }
MEMORY()
MEMORY(4)
MEMORY(8)
