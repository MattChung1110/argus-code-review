#!/bin/sh
# Argus 安裝(Linux 的 tar.gz 版):把這個資料夾複製到 ~/.local/share/argus,
# 建立指令 ~/.local/bin/argus 與應用程式選單裡的 Argus。不需要 root。
# 用法:在解開的 Argus 資料夾執行 ./install.sh
# Installs Argus for the current user (no root needed): ~/.local/share/argus, the command ~/.local/bin/argus
# and an entry in the applications menu. Run ./install.sh in the unpacked Argus folder.
set -eu

source_dir="$(cd "$(dirname "$0")" && pwd)"
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
target="${data_home:?}/argus"

if [ "$source_dir" != "$target" ]; then
    rm -rf "$target"
    mkdir -p "$target"
    cp -a "$source_dir/." "$target/"
fi

mkdir -p "$HOME/.local/bin" "$data_home/applications" "$data_home/icons/hicolor/256x256/apps"
ln -sf "$target/Argus" "$HOME/.local/bin/argus"
cp "$target/argus.png" "$data_home/icons/hicolor/256x256/apps/argus.png"
cat > "$data_home/applications/argus.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Argus
GenericName=Code review
Comment=Local code review with 3D architecture views
Exec="$target/Argus" %F
Icon=argus
Terminal=false
Categories=Development;
StartupWMClass=Argus
EOF
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$data_home/applications" >/dev/null 2>&1 || true

echo "Argus is installed in $target"
echo "Open it from the applications menu, or run: argus"
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) echo "(~/.local/bin is not on your PATH; run $target/Argus or add ~/.local/bin to PATH)" ;;
esac
