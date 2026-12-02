#!/bin/sh
# GitHub Actions 的 Ubuntu 主機:裝 Qt 需要的系統函式庫、虛擬螢幕(xvfb)與軟體 OpenGL(Mesa),
# 加上 --appimagetool 時另外下載 appimagetool(打包 AppImage 用),並把路徑寫進 GITHUB_ENV 的 APPIMAGETOOL。
# Installs what Qt needs on a GitHub Ubuntu runner (no GPU, no display): system libraries, Xvfb, Mesa, CJK fonts.
set -eu
sudo apt-get update -q
sudo apt-get install -y -q --no-install-recommends \
    xvfb xauth libegl1 libgl1 libgl1-mesa-dri libglx-mesa0 libxkbcommon0 libxkbcommon-x11-0 \
    libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 \
    libxcb-shape0 libxcb-xinerama0 libxcb-xfixes0 libxcb-xkb1 libfontconfig1 libdbus-1-3 \
    fonts-noto-cjk fonts-dejavu-core file desktop-file-utils

if [ "${1:-}" = "--appimagetool" ]; then
    case "$(uname -m)" in
        x86_64) arch=x86_64 ;;
        aarch64|arm64) arch=aarch64 ;;
        *) echo "unsupported architecture $(uname -m)" >&2; exit 1 ;;
    esac
    tool="$RUNNER_TEMP/appimagetool"
    curl -fsSL --retry 3 -o "$tool" \
        "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$arch.AppImage"
    chmod +x "$tool"
    echo "APPIMAGETOOL=$tool" >> "$GITHUB_ENV"
fi
