Argus for Linux / Argus Linux 版

[Run without installing / 免安裝]
  ./Argus

[Install for this user (applications menu + the "argus" command, no root) / 安裝到使用者資料夾]
  ./install.sh
  Remove / 移除: ~/.local/share/argus/uninstall.sh

[Requirements / 需求]
  64-bit x64 or ARM64 (aarch64), glibc 2.35 or newer (Ubuntu 22.04+, Debian 12+, Fedora 36+).
  X11 or Wayland desktop with OpenGL (Mesa is fine). Qt needs these libraries; on Ubuntu/Debian:
    sudo apt install libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 \
                     libxcb-shape0 libxcb-xinerama0 libfontconfig1 libdbus-1-3
  Chinese/Japanese/Korean text needs a CJK font, for example: sudo apt install fonts-noto-cjk

[AI keys / AI 金鑰]
  Keys you paste in Settings are stored in the system keyring (GNOME Keyring or KWallet).
  Without a keyring (for example on a server), set an environment variable such as ANTHROPIC_API_KEY instead.
  在「設定」貼上的金鑰存在系統鑰匙圈;沒有鑰匙圈時請改用環境變數。

Scan history is kept in ~/.local/share/CodeReviewApp.
檢測紀錄存在 ~/.local/share/CodeReviewApp。
