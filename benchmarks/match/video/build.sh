#!/bin/bash
# SPDX-License-Identifier: MIT
# Offline, local build for this benchmark only. Never installs or downloads anything.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")"/../../..
base="$PWD/build/match/video"
case "$base" in
    *[!a-zA-Z0-9_./-]*) echo "FFmpeg requires a simple build path without spaces" >&2; exit 2 ;;
esac
test "$(uname -sm)" = "Darwin arm64" || { echo "Needs Apple silicon" >&2; exit 2; }
case "$(sw_vers -productVersion)" in
    26.*) ;;
    *) echo "This x264 bottle is pinned to macOS 26" >&2; exit 2 ;;
esac
mkdir -p "$base/bin" "$base/tmp"
if [[ -e "$base/bin/ffmpeg" || -L "$base/bin/ffmpeg" ]]; then
    echo "Refusing to overwrite existing ffmpeg" >&2
    exit 2
fi
cd "$base"
shasum -a 256 --check <<'PINNED'
8c3850283eb25fa026482078a04051e0be17347b09ef81a0849bec15a96e002e  ffmpeg-9.0.2.tar.xz
b631667b5ad55c6c3ae383484f658c5b4ba14da8a2fbb1d537975695852529ca  x264-r3222.arm64_tahoe.bottle.tar.gz
PINNED
tree="$(mktemp -d "$base/tmp/ffmpeg.XXXXXXXX")"
export HOME="$tree/home" TMPDIR="$tree/temp" CLANG_MODULE_CACHE_PATH="$tree/modules"
mkdir -p "$HOME" "$TMPDIR" "$CLANG_MODULE_CACHE_PATH"
cd "$tree"
tar -xf "$base/ffmpeg-9.0.2.tar.xz"
# Only the static library and headers are needed. Do not run the bundled CLI.
tar -xf "$base/x264-r3222.arm64_tahoe.bottle.tar.gz" \
    x264/r3222/include/x264.h x264/r3222/include/x264_config.h x264/r3222/lib/libx264.a
export X264_PREFIX="$tree/x264/r3222"
grep -Eq '^#define X264_VERSION " r3222 b35605a"' "$X264_PREFIX/include/x264_config.h"
# Narrow replacement for pkg-config, which Command Line Tools does not ship.
cat > "$tree/pkg-x264" <<'SH'
#!/bin/sh
case "$*" in
  --version) printf '%s\n' '1.0' ;;
  '--exists --print-errors x264') test -f "$X264_PREFIX/lib/libx264.a" ;;
  '--libs x264') echo "-L$X264_PREFIX/lib -lx264" ;;
  '--cflags x264'|'--cflags-only-I x264') echo "-I$X264_PREFIX/include" ;;
  '--variable=includedir x264') echo "$X264_PREFIX/include" ;;
  *) exit 1 ;;
esac
SH
chmod 700 "$tree/pkg-x264"
cd ffmpeg-9.0.2
./configure --prefix="$tree/local" --pkg-config="$tree/pkg-x264" \
    --disable-network --disable-doc --disable-debug --disable-autodetect \
    --disable-everything --disable-ffplay --disable-ffprobe \
    --enable-gpl --enable-libx264 --enable-videotoolbox \
    --enable-protocol=file,pipe --enable-indev=lavfi \
    --enable-muxer=hash,framehash,null,h264,mp4 --enable-demuxer=mov,h264 \
    --enable-parser=h264 --enable-bsf=h264_mp4toannexb \
    --enable-encoder=libx264,h264_videotoolbox,wrapped_avframe,rawvideo \
    --enable-decoder=h264,wrapped_avframe,rawvideo --enable-hwaccel=h264_videotoolbox \
    --enable-filter=testsrc2,format,scale,settb,setpts,ssim,hwdownload,showinfo \
    >"$tree/configure.log"
for feature in LIBX264_ENCODER H264_VIDEOTOOLBOX_ENCODER H264_VIDEOTOOLBOX_HWACCEL \
               LAVFI_INDEV TESTSRC2_FILTER FRAMEHASH_MUXER SSIM_FILTER; do
    grep -q "^#define CONFIG_$feature 1$" config_components.h || {
        echo "Missing FFmpeg component $feature" >&2; exit 1
    }
done
make -j3 ffmpeg >"$tree/make.log"
if otool -L ffmpeg | tail -n +2 | grep -Ev '^[[:space:]]+(/usr/lib/|/System/Library/)'; then
    echo "Unexpected non-system dynamic dependency" >&2
    exit 1
fi
cp -n ffmpeg "$base/bin/ffmpeg"
shasum -a 256 "$base/bin/ffmpeg"
