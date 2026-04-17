#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

PYTHON="${PYTHON:-python}"

# Ensure pyinstaller is available
if ! "$PYTHON" -c "import PyInstaller" 2>/dev/null; then
    echo "Installing PyInstaller..."
    "$PYTHON" -m pip install --quiet pyinstaller
fi

# Clean previous build
rm -rf build dist CatDCD.spec

"$PYTHON" -m PyInstaller \
    --onedir \
    --name CatDCD \
    --add-binary "catdcd:." \
    catdcd_gui.py

echo ""
echo "Build complete: dist/CatDCD/"
echo "Run with:  ./dist/CatDCD/CatDCD"
