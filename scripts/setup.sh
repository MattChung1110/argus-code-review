#!/bin/sh
# One-step setup for Argus on macOS and Linux (the Windows version is scripts/setup.ps1).
#
# Creates a virtual environment in .venv (inside the project folder), installs the pinned
# dependencies from requirements-dev.txt and installs Argus itself in editable mode.
# Run it again any time; it reuses the existing .venv.
#
# Usage (from the project folder):
#     sh scripts/setup.sh             # everything, including test and packaging tools
#     sh scripts/setup.sh --runtime   # only what the app needs (requirements.txt)
# Set PYTHON=/path/to/python3.12 to choose a specific Python (3.11 or newer).
# Then start the app:
#     .venv/bin/python main.py
set -eu

cd "$(dirname "$0")/.."
requirements=requirements-dev.txt
if [ "${1:-}" = "--runtime" ]; then
    requirements=requirements.txt
fi

python_ok() {
    "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null
}

if [ ! -x .venv/bin/python ]; then
    found=""
    for candidate in "${PYTHON:-}" python3.12 python3.13 python3.11 python3; do
        if [ -n "$candidate" ] && command -v "$candidate" >/dev/null 2>&1 && python_ok "$candidate"; then
            found="$candidate"
            break
        fi
    done
    if [ -z "$found" ]; then
        echo "Python 3.11 or newer was not found." >&2
        echo "  Ubuntu/Debian: sudo apt install python3.12 python3.12-venv" >&2
        echo "  macOS: install Python 3.12 from https://www.python.org/downloads/macos/ or 'brew install python@3.12'" >&2
        exit 1
    fi
    echo "Creating .venv with: $found"
    if ! "$found" -m venv .venv; then
        echo "Could not create the virtual environment. On Ubuntu/Debian: sudo apt install python3-venv" >&2
        exit 1
    fi
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r "$requirements"
.venv/bin/python -m pip install --no-deps -e .
# The 3D views need Qt Quick 3D, which comes with PySide6-Addons (not with PySide6-Essentials alone)
if ! .venv/bin/python -c "import PySide6.QtQuick3D, PySide6.QtQuick"; then
    echo "PySide6 is installed without Qt Quick 3D (PySide6-Addons) or a system library is missing." >&2
    if [ "$(uname -s)" = "Linux" ]; then
        echo "On Ubuntu/Debian install the Qt runtime libraries:" >&2
        echo "  sudo apt install libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libfontconfig1 libdbus-1-3" >&2
    fi
    exit 1
fi

echo ""
echo "Done. Start Argus with:"
echo "    .venv/bin/python main.py"
if [ "$requirements" = "requirements-dev.txt" ]; then
    echo "Run the tests with:"
    echo "    .venv/bin/python -m pytest"
fi
