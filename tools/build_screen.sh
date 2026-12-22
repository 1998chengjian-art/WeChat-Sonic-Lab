#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
installed="$HOME/Applications/WeChat Lab USB.app"
mode="${1:-open}"
case "$mode" in
  --stage)
    [[ $# == 2 && "$2" = /* ]] || { echo 'Specify an absolute staging directory.' >&2; exit 2; }
    target="$2/WeChat Lab USB.app"
    [[ ! -e "$target" && ! -L "$target" ]] || { echo 'Staging destination exists.' >&2; exit 2; }
    ;;
  open|--build-only)
    test -s private/phone
    if [[ "$mode" = open && -d "$installed" ]]; then
      # Keep the existing signature and any permission choices.
      open "$installed"
      exit 0
    fi
    if [[ -d "$installed" ]] && /usr/bin/pgrep -f "^$installed/Contents/MacOS/Screen" >/dev/null 2>&1; then
      echo 'Close the existing USB viewer first.' >&2
      exit 1
    fi
    target="$installed"
    ;;
  *) echo 'Usage: bash submission/tools/build_screen.sh [--stage /absolute/dir | --build-only]' >&2; exit 2 ;;
esac
mkdir -p "$(dirname "$target")"
stage=$(mktemp -d "$(dirname "$target")/.usb-build.XXXXXX")
P="$stage/WeChat Lab USB.app"
mkdir -p "$P/Contents/MacOS"
cat > "$P/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>Screen</string>
<key>CFBundleName</key><string>WeChat Lab USB</string>
<key>CFBundleIdentifier</key><string>org.wxlab.usbpreview</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>3</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSCameraUsageDescription</key><string>仅预览已连接的 iPhone 屏幕，不录制或上传。</string>
<key>NSMicrophoneUsageDescription</key><string>iPhone 的 USB 复合视频源可能需要此权限。程序不添加麦克风输入或保存录音。</string>
</dict></plist>
PLIST
xcrun clang -Wall -fobjc-arc -Wno-deprecated-declarations -framework AppKit -framework AVFoundation -framework CoreMediaIO -framework CoreMedia -framework QuartzCore submission/tools/screen.m -o "$P/Contents/MacOS/Screen"
codesign --force --sign - "$P"
codesign --verify --strict "$P"
if [[ "$mode" = --build-only && -d "$installed" ]]; then
    backup=$(mktemp -d "$PWD/private/previous-usb.XXXXXX")
    mv "$installed" "$backup/"
    echo "Previous app saved in $backup"
fi
if ! mv "$P" "$target"; then
    if [[ -n "${backup:-}" && ! -e "$installed" ]]; then mv "$backup/WeChat Lab USB.app" "$installed"; fi
    exit 1
fi
rmdir "$stage"
echo "$target"
if [[ "$mode" = open ]]; then open "$target"; fi
