#!/bin/bash
# SPDX-License-Identifier: MIT
# No updates, network, installed packages or writes to the native system.
set -euo pipefail
mkdir -p /mnt/ilinux
mount -t virtiofs -o ro ilinux /mnt/ilinux
cd /mnt/ilinux
out=/mnt/job/out
work=$(mktemp -d /run/eyelinux.XXXXXXXX)
chmod 755 "$work"
uname -sm
python3 --version
python3 -I -B -m unittest discover -s native/boot
python3 -I -B -m unittest discover -s tools/eyelinux-visuals -p test_ready_focus.py
python3 -I -B -m unittest discover -s tools/eyelinux
python3 -I -B -m unittest discover -s tools/eyelinux-hardware
python3 -I -B tools/eyelinux-hardware/probe.py --seconds 5
python3 -I -B -m unittest discover -s benchmarks/eyelinux
python3 -I -B benchmarks/eyelinux/games/test_games.py
python3 -I -B -m unittest discover -s benchmarks/eyelinux/quality
q=benchmarks/eyelinux/qwen4
python3 -I -B "$q/test_checkpoint.py"
python3 -I -B "$q/test_compare.py"
python3 -I -B "$q/test_branch.py"
python3 -I -B benchmarks/eyelinux/vulkan/test_layout.py
python3 -I -B "$q/gather/build.py" "$work/gather"
python3 -I -B "$q/gather/bench.py" "$work/gather" --reps 5
python3 -I -B "$q/test_codec.py"
model=build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp
if test -f "$model/model.safetensors.index.json"; then
    # This read-only guest share tests the reader. It is not an SSD or GPU benchmark.
    python3 -I -B "$q/lexbench.py" "$model" --mode mmap > "$work/mmap.json"
    python3 -I -B "$q/lexbench.py" "$model" --mode pread > "$work/pread.json"
    python3 -I -B "$q/lexbench.py" "$model" --mode random > "$work/random.json"
    python3 -I -B - "$work"/{mmap,pread,random}.json <<'PY'
import json, sys
a, b, c = (json.load(open(p)) for p in sys.argv[1:])
if any(not a[k] == b[k] == c[k] for k in ("revision", "indices_sha256", "logical_bytes", "output_sha256")):
    raise SystemExit("n-gram storage mismatch")
PY
    cat "$work"/{mmap,pread,random}.json
    python3 -I -B "$q/gather/bench.py" "$work/gather" --model "$model" --reps 5
fi
cc -O2 -DEYELINUX_APPLE benchmarks/src/glbench.c -o "$work/glbench" -lEGL -lOpenGL
clang -O3 -mcpu=apple-m4 -pthread benchmarks/src/cpubench.c -o "$work/cpubench" -lm
clang -O3 -mcpu=apple-m4 -pthread benchmarks/src/membench.c -o "$work/membench" -lm
python3 -I -B tools/eyelinux/survey.py --seconds 5
python3 -I -B benchmarks/eyelinux/fixture.py "$work/moe" --bits 8
python3 -I -B tools/synth_gguf.py --preset llama3.2-1b --quant q4_0 --out "$work/model.gguf"
echo "6e1c1553d0709e2c3f06513b3d32e2d18fbba812a0d6f884e03acfabaebb14b6  $work/model.gguf" | sha256sum -c -
if test -f /usr/include/vulkan/vulkan.h; then
    cc -O3 -Wall -Werror -DEYELINUX_ROUTED -DEYELINUX_APPLE -fsyntax-only benchmarks/src/vkcompute.c
    cc -O3 -Wall -Werror -DEYELINUX_APPLE -fsyntax-only benchmarks/src/vkcompute.c
    if test -f build/eyelinux/vulkan-headers.tar.gz; then
        python3 -I -B benchmarks/eyelinux/headers.py build/eyelinux/vulkan-headers.tar.gz "$work/include"
        cc -O3 -Wall -Werror -I"$work/include" -DEYELINUX_ROUTED -DEYELINUX_APPLE benchmarks/src/vkcompute.c -lvulkan -lm -o "$work/apple"
        echo "Khronos headers from the pinned archive linked"
    fi
    glslangValidator -V benchmarks/eyelinux/routed.comp -o "$work/routed.spv"
    spirv-val "$work/routed.spv"
    cc -O3 -Wall -Werror -DEYELINUX_ROUTED -DEYELINUX_CHECK_ONLY benchmarks/src/vkcompute.c -o "$work/routed" -lvulkan -lm
    timeout 60 "$work/routed" "$work/routed.spv"
    echo "Vulkan C compile and software correctness check OK"
    bash benchmarks/eyelinux/vulkan/run.sh --check "$work/experts"
    if test -f "$model/model.safetensors.index.json"; then
        bash benchmarks/eyelinux/vulkan/run.sh --check "$work/experts-real" "$model"
    fi
fi
python3 -I -B tools/eyelinux-visuals/build.py "$work/theme" --package-only
bash /mnt/job/plymouth/check.sh "$work/theme" "$work"
mkdir -p "$work"/{lab,bench}
cp tools/eyelinux/{survey.py,peripherals.py,backlight.py,00-eyelinux-guard.hook} "$work/lab/"
cp benchmarks/eyelinux/{engine.py,fixture.py,energy.py,compare.py,routed.h,routed.comp} benchmarks/src/{vkcompute.c,vkcompute.comp} tools/synth_gguf.py "$work/bench/"
sed -i 's|../eyelinux/routed.h|routed.h|' "$work/bench/vkcompute.c"
cp tools/eyelinux/PKGBUILD LICENSE "$work"
cd "$work"
chown -R nobody "$work"
runuser -u nobody -- env HOME="$work" makepkg --noconfirm
pkg=$(find . -maxdepth 1 -name 'eyelinux-lab*.pkg.tar.*' | head -1)
test -s "$pkg"
bsdtar -tf "$pkg" | grep -E 'eyelinux.plymouth|eyelinux/survey.py|guard.hook'
bash /mnt/job/check-hook.sh
cp "$pkg" "$out/"
mkdir -p bundle/tools
cp LICENSE bundle/
for project in eyelinux-import eyelinux-visuals; do
    cp -r "/mnt/ilinux/tools/$project" "bundle/tools/$project"
    cp LICENSE "bundle/tools/$project/"
    chown -R nobody "bundle/tools/$project"
    ( cd "bundle/tools/$project"
      runuser -u nobody -- env HOME="$PWD" makepkg --noconfirm
      cp ./*.pkg.tar.* "$out/"
    )
done
mkdir actor
bsdtar -xf "$out"/eyelinux-scene-*.pkg.tar.xz -C actor usr/lib/eyelinux-visuals
runuser -u nobody -- env HOME="$work" timeout 120 python3 -I -B actor/usr/lib/eyelinux-visuals/living.py "$work/moon" observatory
runuser -u nobody -- env HOME="$work" timeout 120 python3 -I -B actor/usr/lib/eyelinux-visuals/living.py "$work/replay" video "$work/moon/backgrounds/loops/0-eyelinux.mp4"
echo 'Eyelinux VM checks passed'
