#!/bin/sh
# 移除用 install.sh 安裝的 Argus。檢測紀錄(~/.local/share/CodeReviewApp)不會刪除。
# Removes Argus installed with install.sh. Scan history in ~/.local/share/CodeReviewApp is kept.
set -eu
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -f "$HOME/.local/bin/argus" "$data_home/applications/argus.desktop" "$data_home/icons/hicolor/256x256/apps/argus.png"
target="${data_home:?}/argus"
case "$target" in
    */argus) rm -rf -- "$target" ;;           # 只刪 Argus 自己的資料夾
esac
echo "Argus has been removed. Scan history is kept in $data_home/CodeReviewApp (delete it yourself to remove everything)."
