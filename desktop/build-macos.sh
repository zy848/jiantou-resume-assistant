#!/bin/zsh
set -euo pipefail

DESKTOP_DIR="${0:A:h}"
PROJECT_DIR="${DESKTOP_DIR:h}"
BUILD_ENV="$DESKTOP_DIR/.build-venv"
SIDECAR_DIR="$DESKTOP_DIR/.sidecar-build"
TARGET_TRIPLE="$(rustc --print host-tuple)"

python3 -m venv "$BUILD_ENV"
"$BUILD_ENV/bin/python" -m pip install --quiet --upgrade pip
"$BUILD_ENV/bin/python" -m pip install --quiet pyinstaller pypdf
"$BUILD_ENV/bin/pyinstaller" \
  --noconfirm --clean --onefile \
  --name resume-assistant-sidecar \
  --add-data "$PROJECT_DIR/web:web" \
  --distpath "$SIDECAR_DIR/dist" \
  --workpath "$SIDECAR_DIR/work" \
  --specpath "$SIDECAR_DIR/spec" \
  "$PROJECT_DIR/server.py"

mkdir -p "$DESKTOP_DIR/src-tauri/binaries"
cp "$SIDECAR_DIR/dist/resume-assistant-sidecar" "$DESKTOP_DIR/src-tauri/binaries/resume-assistant-sidecar-$TARGET_TRIPLE"
chmod +x "$DESKTOP_DIR/src-tauri/binaries/resume-assistant-sidecar-$TARGET_TRIPLE"

cd "$DESKTOP_DIR"
pnpm install
pnpm tauri build --bundles app

APP_PATH="$DESKTOP_DIR/src-tauri/target/release/bundle/macos/简投.app"
DMG_PATH="$DESKTOP_DIR/src-tauri/target/release/bundle/dmg/简投_0.7.2_${TARGET_TRIPLE}.dmg"
STAGE_DIR="$(mktemp -d /private/tmp/jiantou-dmg.XXXXXX)"
trap '[[ "$STAGE_DIR" == /private/tmp/jiantou-dmg.* ]] && rm -rf "$STAGE_DIR"' EXIT
mkdir -p "${DMG_PATH:h}"
ditto "$APP_PATH" "$STAGE_DIR/简投.app"
ln -s /Applications "$STAGE_DIR/Applications"
hdiutil create -volname "简投 0.7.2" -srcfolder "$STAGE_DIR" -ov -format UDZO "$DMG_PATH"
codesign --force --sign - "$DMG_PATH"

print "构建完成：$DMG_PATH"
