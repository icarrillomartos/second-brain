#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
BUILD_ROOT="${SB_BUILD_ROOT:-$PWD/build/macos}"
DIST_ROOT="${SB_DIST_ROOT:-$PWD/dist}"
APP_ROOT="$DIST_ROOT/Second Brain.app"
VERSION="5.4.1"
BUILD_NUMBER="540"
mkdir -p "$BUILD_ROOT" "$APP_ROOT/Contents/MacOS" "$APP_ROOT/Contents/Resources"
export PYINSTALLER_CONFIG_DIR="$BUILD_ROOT/pyinstaller-cache"
python3 scripts/collect-notices.py
SEMANTIC_ARGS=""
if [ -n "${SB_SEMANTIC_MODEL:-}" ]; then
  test -f "$SB_SEMANTIC_MODEL/model_optimized.onnx"
  python3 -m PyInstaller --noconfirm --clean --onedir --name second-brain --paths . --collect-all fastembed --collect-all onnxruntime --collect-all tokenizers --add-data "$SB_SEMANTIC_MODEL:semantic-model" --distpath "$BUILD_ROOT/runtime" --workpath "$BUILD_ROOT/work" --specpath "$BUILD_ROOT" scripts/entry.py
else
python3 -m PyInstaller --noconfirm --clean --onedir --name second-brain --paths . --distpath "$BUILD_ROOT/runtime" --workpath "$BUILD_ROOT/work" --specpath "$BUILD_ROOT" scripts/entry.py
fi
ditto "$BUILD_ROOT/runtime/second-brain" "$APP_ROOT/Contents/Resources/runtime"
ditto docs/licenses "$APP_ROOT/Contents/Resources/licenses"
cp THIRD_PARTY_NOTICES.md "$APP_ROOT/Contents/Resources/THIRD_PARTY_NOTICES.md"
# Application icon chosen by the product owner (N on the installer palette).
cp macos/AppIcon.icns "$APP_ROOT/Contents/Resources/AppIcon.icns"
swiftc -module-cache-path "$BUILD_ROOT/swift-cache" -target arm64-apple-macos13.0 macos/extract.swift -o "$APP_ROOT/Contents/Resources/sb-extract"
swiftc -module-cache-path "$BUILD_ROOT/swift-cache" -target arm64-apple-macos13.0 macos/RuntimeInstall.swift macos/Onboarding.swift macos/Launcher.swift -o "$APP_ROOT/Contents/MacOS/SecondBrain"
cat > "$APP_ROOT/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>SecondBrain</string>
<key>CFBundleIdentifier</key><string>com.secondbrain.setup</string>
<key>CFBundleName</key><string>Second Brain</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>$VERSION</string>
<key>CFBundleVersion</key><string>$BUILD_NUMBER</string>
<key>CFBundleIconFile</key><string>AppIcon</string>
<key>NSHumanReadableCopyright</key><string>Second Brain 5.0</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>SBGitHubClientID</key><string>Ov23ctf8Voaa1bEeQQb7</string>
<key>NSSpeechRecognitionUsageDescription</key><string>Transcribir los audios que incorporas a tu Second Brain cuando el reconocimiento local esté disponible.</string>
</dict></plist>
PLIST
codesign --force --deep --sign - "$APP_ROOT"
# Runtime hashes are generated after signing: code signatures change file bytes.
python3 - "$APP_ROOT/Contents/Resources" <<'PY'
import hashlib, json, sys
from pathlib import Path
root = Path(sys.argv[1])
files = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
         for p in sorted((root / 'runtime').rglob('*')) if p.is_file()}
files['sb-extract'] = hashlib.sha256((root / 'sb-extract').read_bytes()).hexdigest()
files['THIRD_PARTY_NOTICES.md'] = hashlib.sha256((root / 'THIRD_PARTY_NOTICES.md').read_bytes()).hexdigest()
files.update({str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted((root / 'licenses').rglob('*')) if p.is_file()})
build = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
(root / 'runtime-manifest.json').write_text(json.dumps({'build': build, 'files': files}, indent=2))
PY
# Sign the outer bundle again without recursively changing the runtime hashes.
codesign --force --sign - "$APP_ROOT"
ditto -c -k --sequesterRsrc --keepParent "$APP_ROOT" "$DIST_ROOT/Second-Brain-$VERSION-macos-arm64.zip"
# Disk image for the person who installs: open, drag to Applications.
rm -f "$DIST_ROOT/Second-Brain.dmg" "$DIST_ROOT/Second-Brain-$VERSION.dmg"
hdiutil create -volname "Second Brain" -srcfolder "$APP_ROOT" -ov -format UDZO -quiet "$DIST_ROOT/Second-Brain-$VERSION.dmg"
echo "Construido para pruebas locales. Firma ad hoc; distribución notarizada pendiente."
