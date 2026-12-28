#!/usr/bin/env bash
# =============================================================================
#  DNS CHANGER PRO - Cross-Platform (macOS & Linux) Standalone Executable Builder
#  Compiles a standalone binary using PyInstaller
# =============================================================================
set -e

OS_NAME="$(uname -s)"

echo "====================================================================="
echo "        ⚡ DNS CHANGER PRO - STANDALONE EXECUTABLE BUILDER ⚡"
echo "        Platform: $OS_NAME ($(uname -m))"
echo "====================================================================="
echo

# 1. Setup isolated Virtual Environment (100% PEP 668 & system package compliant)
VENV_DIR=".build_venv"

if [ -z "$VIRTUAL_ENV" ]; then
    if [ ! -d "$VENV_DIR" ]; then
        echo "[1/3] Creating isolated Python build environment (.build_venv)..."
        python3 -m venv "$VENV_DIR"
    else
        echo "[1/3] Using existing cached build environment (.build_venv)..."
    fi
    source "$VENV_DIR/bin/activate"
else
    echo "[1/3] Using active virtual environment: $VIRTUAL_ENV"
fi

# 2. Install build dependencies inside the virtual environment
echo "[2/3] Installing Python build dependencies..."
pip install --upgrade pip --quiet 2>/dev/null || true
pip install -r requirements-dev.txt

# 3. Ensure icon assets exist
ICON_FLAG=""
if [ "$OS_NAME" = "Darwin" ]; then
    if [ ! -f "assets/DNS-Changer.icns" ] && [ -f "assets/DNS-Changer.ico" ]; then
        if python3 -c "import PIL" 2>/dev/null; then
            echo "[INFO] Converting application icon to Apple ICNS format..."
            python3 -c "
from PIL import Image
img = Image.open('assets/DNS-Changer.ico')
img.save('assets/DNS-Changer.icns', format='ICNS')
img.save('assets/DNS-Changer.png', format='PNG')
" 2>/dev/null || true
        fi
    fi
    if [ -f "assets/DNS-Changer.icns" ]; then
        ICON_FLAG="--icon=assets/DNS-Changer.icns"
    fi
elif [ -f "assets/DNS-Changer.png" ]; then
    ICON_FLAG="--icon=assets/DNS-Changer.png"
fi

echo
echo "[3/3] Compiling standalone executable with PyInstaller..."
echo "      * Architecture: $(uname -m) (Native $OS_NAME Binary)"
echo "      * Clean native fast compression"
echo

pyinstaller \
    --console \
    --onefile \
    --noupx \
    --name "DNS-Changer" \
    $ICON_FLAG \
    --collect-all textual \
    --collect-submodules ui.tui \
    --exclude-module textual.demo \
    --clean \
    main.py

chmod +x dist/DNS-Changer 2>/dev/null || true

# 4. macOS specific launcher and icons
if [ "$OS_NAME" = "Darwin" ]; then
    cat << 'EOF' > dist/DNS-Changer.command
#!/usr/bin/env bash
# Double-click launcher for macOS Finder / Terminal.app
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

chmod +x ./DNS-Changer 2>/dev/null || true

if [ "$EUID" -ne 0 ]; then
    echo "🔐 DNS Changer Pro requires administrator privileges to modify DNS."
    sudo ./DNS-Changer "$@"
else
    ./DNS-Changer "$@"
fi
EOF

    chmod +x dist/DNS-Changer.command 2>/dev/null || true

    if [ -f "assets/DNS-Changer.png" ]; then
        python3 -c "
try:
    import Cocoa
    ws = Cocoa.NSWorkspace.sharedWorkspace()
    img = Cocoa.NSImage.alloc().initWithContentsOfFile_('assets/DNS-Changer.png')
    if img:
        ws.setIcon_forFile_options_(img, 'dist/DNS-Changer.command', 0)
        ws.setIcon_forFile_options_(img, 'dist/DNS-Changer', 0)
except Exception:
    pass
" 2>/dev/null || true
    fi

    echo
    echo "====================================================================="
    echo "  [SUCCESS] macOS standalone executable generated in: dist/"
    echo
    echo "  🚀 How to run on macOS:"
    echo "     1. Double-click: dist/DNS-Changer.command (Opens in Terminal.app)"
    echo "     2. Or CLI:       sudo ./dist/DNS-Changer"
    echo "====================================================================="
    echo
else
    echo
    echo "====================================================================="
    echo "  [SUCCESS] Linux standalone executable generated in: dist/"
    echo
    echo "  🚀 How to run on Linux:"
    echo "     ./dist/DNS-Changer"
    echo "====================================================================="
    echo
fi
