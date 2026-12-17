#!/bin/bash
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Compile only the standalone screen reader. No head unit files are needed.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
src=${1:?generated source directory}
inc=${QNX_TARGET:?set QNX_TARGET to the QNX 6.5 sysroot}/usr/include
lib=$QNX_TARGET/armle-v7/lib
cxx=$inc/c++/4.4.2
out=$src/cphud-waze-eu
flags=(--target=armv7-none-eabi -march=armv7-a -mfloat-abi=softfp -mfpu=vfpv3-d16
       -mno-unaligned-access -fno-short-enums -O2 -ffunction-sections -fdata-sections
       -nostdinc -isystem "$inc" -D__QNXNTO__ -D__QNX__ -D__LITTLEENDIAN__ -D__ARM__ -D_QNX_SOURCE)
clang -std=gnu++98 -fno-exceptions -fno-rtti -fno-use-cxa-atexit -isystem "$cxx" \
      -isystem "$cxx/arm-unknown-nto-qnx6.5.0eabi" "${flags[@]}" -c "$src/waze_daemon.cpp" -o "$src/reader.o"
clang -ffreestanding "${flags[@]}" -c "$here/arm_memory.c" -o "$src/arm_memory.o"
ld.lld -m armelf --gc-sections -z max-page-size=4096 -z common-page-size=4096 -z norelro \
       -z noseparate-code --no-rosegment --hash-style=sysv --no-eh-frame-hdr -z nognustack \
       --image-base=0x100000 -dynamic-linker /usr/lib/ldqnx.so.2 -s -o "$out" \
       "$lib/crt1.o" "$lib/crti.o" "$lib/crtbegin.o" "$src/reader.o" "$src/arm_memory.o" \
       "$lib/gcc/4.4.2/libstdc++.a" "$lib/libm.so.2" "$lib/libc.so.3" "$lib/crtend.o" "$lib/crtn.o"
sha256sum "$out"
