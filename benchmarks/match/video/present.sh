#!/bin/bash
# SPDX-License-Identifier: MIT
# Foreground Linux-only presentation of a generated file. Escape aborts playback.
set -euo pipefail
umask 077
[[ "$(uname -s)" == Linux && -n "${WAYLAND_DISPLAY:-}" ]] || {
    echo "Requires a Linux Wayland desktop" >&2
    exit 2
}
[[ $# == 2 && -f "$2" && ! -L "$2" && "$2" == *.mp4 ]] || {
    echo "Usage: present.sh no|vaapi|vaapi-copy generated.mp4" >&2
    exit 2
}
case "$1" in no|vaapi|vaapi-copy) ;; *) exit 2 ;; esac
export EYELINUX_DECODER="$1"
exec mpv --no-config --load-scripts=no --ytdl=no --osc=no --really-quiet --input-terminal=no \
    --audio=no --sub=no --sub-auto=no --audio-file-auto=no --osd-level=0 \
    --resume-playback=no --save-position-on-quit=no --stop-screensaver=no \
    --fullscreen --keep-open=no --video-sync=display-resample --framedrop=vo \
    --interpolation=no --vo=gpu-next --gpu-api=vulkan --gpu-context=waylandvk \
    --hwdec="$1" --hwdec-software-fallback=no \
    --script="$(dirname "$0")/present.lua" -- "$(realpath "$2")"
