#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SDK_ROOT="${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}"
BUILD_TOOLS="$(ls -d "$SDK_ROOT/build-tools"/* | sort -V | tail -n 1)"
PLATFORM_JAR="$(ls -f "$SDK_ROOT/platforms"/android-3*/android.jar | sort -V | tail -n 1)"

BUILD_DIR="$SCRIPT_DIR/build"
GEN_DIR="$BUILD_DIR/gen"
OBJ_DIR="$BUILD_DIR/obj"
DEX_DIR="$BUILD_DIR/dex"
RES_ZIP="$BUILD_DIR/res.zip"
UNALIGNED_APK="$BUILD_DIR/app-unaligned.apk"
ALIGNED_APK="$BUILD_DIR/app-aligned.apk"
OUT_APK="$BUILD_DIR/jarvis-hud.apk"
KEYSTORE="${HOME}/.android/debug.keystore"

rm -rf "$BUILD_DIR"
mkdir -p "$GEN_DIR" "$OBJ_DIR" "$DEX_DIR" "$(dirname "$KEYSTORE")"

if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -v -keystore "$KEYSTORE" -storepass android -keypass android \
    -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Android Debug,O=Android,C=US" >/dev/null 2>&1
fi

echo "=== 1. Linking AndroidManifest & Resources ==="
"$BUILD_TOOLS/aapt2" link \
  --manifest "$SCRIPT_DIR/AndroidManifest.xml" \
  -I "$PLATFORM_JAR" \
  --java "$GEN_DIR" \
  -o "$RES_ZIP"

echo "=== 2. Compiling Java sources ==="
JAVA_FILES=()
while IFS= read -r -d '' f; do
  JAVA_FILES+=("$f")
done < <(find "$SCRIPT_DIR/src" "$GEN_DIR" -name "*.java" -print0)

javac --release 8 -classpath "$PLATFORM_JAR" -d "$OBJ_DIR" "${JAVA_FILES[@]}"

echo "=== 3. Converting classes to DEX ==="
CLASS_FILES=()
while IFS= read -r -d '' c; do
  CLASS_FILES+=("$c")
done < <(find "$OBJ_DIR" -name "*.class" -print0)

"$BUILD_TOOLS/d8" --min-api 21 --lib "$PLATFORM_JAR" --output "$DEX_DIR" "${CLASS_FILES[@]}"

echo "=== 4. Packaging, aligning, and signing APK ==="
cp "$RES_ZIP" "$UNALIGNED_APK"
(cd "$DEX_DIR" && zip -q -u "$UNALIGNED_APK" classes*.dex)
"$BUILD_TOOLS/zipalign" -f 4 "$UNALIGNED_APK" "$ALIGNED_APK"
"$BUILD_TOOLS/apksigner" sign \
  --ks "$KEYSTORE" \
  --ks-pass pass:android \
  --key-pass pass:android \
  --out "$OUT_APK" \
  "$ALIGNED_APK"

ls -lh "$OUT_APK"

if [ "${1:-}" = "--build-only" ]; then
  exit 0
fi

JARVIS_SSH_TARGET="${JARVIS_SSH:-cagri@192.168.1.12}"
HUD_TOKEN="$(ssh -o ConnectTimeout=3 -o BatchMode=yes "$JARVIS_SSH_TARGET" "cat /opt/jarvis/.hud_token 2>/dev/null" 2>/dev/null || true)"

ADB_BIN="${ADB_BIN:-$(command -v adb || echo "$SDK_ROOT/platform-tools/adb")}"
if "$ADB_BIN" get-state >/dev/null 2>&1; then
  echo "=== 5. Installing & launching JarvisHUD on USB Android device ==="
  "$ADB_BIN" reverse tcp:8000 tcp:8000 || true
  "$ADB_BIN" install -r "$OUT_APK"
  if [ -n "$HUD_TOKEN" ]; then
    "$ADB_BIN" shell am start -n com.jarvis.hud/.MainActivity \
      --es jarvis_token "$HUD_TOKEN" \
      --es jarvis_lan_host "192.168.1.12"
  else
    "$ADB_BIN" shell am start -n com.jarvis.hud/.MainActivity \
      --es jarvis_lan_host "192.168.1.12"
  fi
else
  echo "Not: USB uzerinde bagli Android cihazi bulunamadi; APK hazir: $OUT_APK"
fi
