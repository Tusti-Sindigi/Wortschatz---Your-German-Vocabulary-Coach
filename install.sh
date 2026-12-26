#!/usr/bin/env bash
# One-step setup for Wortschatz on macOS and Linux
set -e

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$APP_DIR"

echo ""
echo "=== Wortschatz Setup (macOS / Linux) ==="
echo ""

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 was not found. Please install Python 3.11 or newer first:"
  echo "  https://www.python.org/downloads/"
  exit 1
fi

PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
echo "[1/3] Found Python $PY_VER"

if [ ! -d "$APP_DIR/.venv" ]; then
  echo "[2/3] Creating virtual environment (.venv)..."
  python3 -m venv "$APP_DIR/.venv"
else
  echo "[2/3] Virtual environment (.venv) already exists."
fi

echo "[3/3] Installing dependencies..."
"$APP_DIR/.venv/bin/python" -m pip install --upgrade pip --quiet
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt" --quiet

# On Linux, add a Desktop / Applications shortcut
if [ "$(uname -s)" = "Linux" ]; then
  DESKTOP_FILE="$HOME/.local/share/applications/wortschatz.desktop"
  mkdir -p "$(dirname "$DESKTOP_FILE")"
  cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Wortschatz
Comment=Your Vocabulary Coach
Exec="$APP_DIR/.venv/bin/python" "$APP_DIR/main.py"
Icon=$APP_DIR/assets/wortschatz.png
Terminal=false
Categories=Education;
EOF
  echo "Added app menu shortcut: $DESKTOP_FILE"
fi

echo ""
echo "All set! Launching Wortschatz..."
"$APP_DIR/.venv/bin/python" "$APP_DIR/main.py" &
