#!/bin/bash
# Assemble tellyplay.app. `neu build --macos-bundle` se contente de renommer le binaire en .app :
# il manque alors Info.plist, l'icône et la signature.
set -euo pipefail
cd "$(dirname "$0")/.."

arch=$(uname -m)
[ "$arch" = x86_64 ] && arch=x64
binary="mac_$arch"
[ -f "bin/neutralino-$binary" ] || pnpm exec neu update
rm -rf dist
pnpm exec neu build --embed-resources

app="dist/tellyplay.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp "dist/tellyplay/tellyplay-$binary" "$app/Contents/MacOS/tellyplay"
chmod +x "$app/Contents/MacOS/tellyplay"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/app.iconset"
sips -s format png icon.svg --out "$work/icon.png" >/dev/null
for size in 16 32 128 256 512; do
  sips -z $size $size "$work/icon.png" --out "$work/app.iconset/icon_${size}x${size}.png" >/dev/null
  sips -z $((size * 2)) $((size * 2)) "$work/icon.png" --out "$work/app.iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$work/app.iconset" -o "$app/Contents/Resources/app.icns"

version=$(node -p 'require("./package.json").version')
cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>tellyplay</string>
  <key>CFBundleIdentifier</key><string>local.tellyplay.app</string>
  <key>CFBundleExecutable</key><string>tellyplay</string>
  <key>CFBundleIconFile</key><string>app</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleDevelopmentRegion</key><string>fr</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundleVersion</key><string>$version</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
</dict></plist>
PLIST
codesign --force -s - "$app"
codesign --verify --strict "$app"
echo "Prêt : $PWD/$app"
