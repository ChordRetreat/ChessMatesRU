#!/bin/bash
# Compatible with the Bash 3.2 installed with OS X El Capitan.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd -P)"
MODE=${1:-unsigned}
NAME=ChessMatesRU
BUNDLE_ID=${BUNDLE_ID:-local.chessmates.ru}
PB=/usr/libexec/PlistBuddy

fail() { printf 'Ошибка. %s\n' "$*" >&2; exit 1; }
case "$MODE" in
    unsigned|clang) ;;
    local)
        [[ "$BUNDLE_ID" == local.chessmates.ru && -s LocalTest.plist ]] ||
            fail 'Для local нужны local.chessmates.ru и LocalTest.plist.'
        ;;
    signed)
        [[ -n ${TEAM_ID:-} && -n ${PROFILE_UUID:-} ]] ||
            fail 'Для подписи укажите TEAM_ID и PROFILE_UUID. См. BUILD_MAC.md.'
        ;;
    *) fail 'Режимы запуска — bash build.sh unsigned, signed, local или clang.' ;;
esac
[[ "$BUNDLE_ID" =~ ^[A-Za-z0-9-]+([.][A-Za-z0-9-]+)+$ ]] || fail 'Проверьте BUNDLE_ID.'
[[ "$(uname -s)" == Darwin ]] || fail 'Для сборки нужен Mac с установленным Xcode.'
for file in Info.plist Source/main.m Source/cm_chess.c Source/cm_chess.h Source/CMBoard.h \
            Artwork/Icon.png GameData/lessons.json GameData/puzzles.json GameData/Art/board0.png \
            GameData/Art/grid.json GameData/ru.json GameData/en.json GameData/interface.json \
            GameData/Gestures/wizard.json GameData/Flat/piece-bk.png GameData/Intro/rug12.png \
            GameData/en/10.wav GameData/ru/10.wav; do
    [[ -s "$file" ]] || fail "Не найден $file"
done
[[ -d GameData ]] || fail 'Нет папки GameData. Скопируйте весь проект целиком.'
DATA_COUNT=$(find GameData -type f ! -name '.*' | wc -l | tr -d ' ')
[[ "$DATA_COUNT" -gt 0 ]] || fail 'Папка GameData пуста.'
plutil -lint Info.plist
SDK=$(xcrun --sdk iphoneos --show-sdk-path) || fail 'Не найден iPhoneOS SDK. Проверьте DEVELOPER_DIR.'
printf 'SDK — %s\nРежим — %s\n' "$SDK" "$MODE"
OUT="$ROOT/build"
mkdir -p "$OUT"
TMP=$(mktemp -d "$OUT/run.XXXXXXXX")
cleanup() {
    if [[ "$TMP" == "$OUT"/run.???????? && -d "$TMP" ]]; then
        /bin/rm -rf "$TMP"
    fi
}
trap cleanup EXIT
mkdir -p "$TMP/Payload"
APP="$TMP/Payload/$NAME.app"
PLIST="$APP/Info.plist"
EXE="$APP/$NAME"
if [[ "$MODE" == clang ]]; then
    mkdir "$APP"
    CC=$(xcrun --sdk iphoneos --find clang)
    COMMON=(-arch armv7 -isysroot "$SDK" -miphoneos-version-min=6.1 -Os -std=gnu11)
    "$CC" "${COMMON[@]}" -c Source/cm_chess.c -o "$TMP/chess.o"
    "$CC" "${COMMON[@]}" -fobjc-arc -fblocks -c Source/main.m -o "$TMP/main.o"
    "$CC" "${COMMON[@]}" -fobjc-arc "$TMP/main.o" "$TMP/chess.o" \
        -framework Foundation -framework UIKit -framework CoreGraphics -framework QuartzCore \
        -framework AVFoundation -framework AudioToolbox -o "$EXE"
    cp Info.plist "$PLIST"
    "$PB" -c "Set :CFBundleIdentifier $BUNDLE_ID" "$PLIST"
    "$PB" -c 'Add :MinimumOSVersion string 6.1' "$PLIST"
    "$PB" -c 'Add :UIDeviceFamily array' -c 'Add :UIDeviceFamily:0 integer 1' \
        -c 'Add :UIDeviceFamily:1 integer 2' "$PLIST"
    "$PB" -c 'Add :CFBundleSupportedPlatforms array' \
        -c 'Add :CFBundleSupportedPlatforms:0 string iPhoneOS' "$PLIST"
    "$PB" -c 'Add :DTPlatformName string iphoneos' "$PLIST"
    cp Artwork/*.png "$APP/"
    /usr/bin/ditto --noextattr --norsrc GameData "$APP/GameData"
else
    xcodebuild -version
    SETTINGS=("PRODUCT_BUNDLE_IDENTIFIER=$BUNDLE_ID" "CONFIGURATION_BUILD_DIR=$TMP/Payload"
        ARCHS=armv7 VALID_ARCHS=armv7 ONLY_ACTIVE_ARCH=NO ENABLE_BITCODE=NO
        IPHONEOS_DEPLOYMENT_TARGET=6.1 TARGETED_DEVICE_FAMILY=1,2)
    if [[ "$MODE" == signed ]]; then
        SETTINGS+=("DEVELOPMENT_TEAM=$TEAM_ID" "PROVISIONING_PROFILE=$PROFILE_UUID"
            "CODE_SIGN_IDENTITY=${SIGN_IDENTITY:-iPhone Developer}")
    else
        SETTINGS+=(CODE_SIGNING_REQUIRED=NO CODE_SIGNING_ALLOWED=NO CODE_SIGN_IDENTITY=)
    fi
    xcodebuild -project "$NAME.xcodeproj" -scheme "$NAME" -configuration Release \
        -sdk iphoneos -destination 'generic/platform=iOS' -derivedDataPath "$TMP/DerivedData" \
        "${SETTINGS[@]}" build
fi

[[ -x "$EXE" && -f "$PLIST" && -d "$APP/GameData" ]] || fail 'Неполный комплект файлов в .app.'
plutil -lint "$PLIST"
[[ "$("$PB" -c 'Print :CFBundleIdentifier' "$PLIST")" == "$BUNDLE_ID" ]] || fail 'Неверный Bundle ID.'
[[ "$("$PB" -c 'Print :MinimumOSVersion' "$PLIST")" == 6.1 ]] || fail 'Неверный MinimumOSVersion.'
[[ "$("$PB" -c 'Print :UIDeviceFamily:0' "$PLIST")" == 1 &&
   "$("$PB" -c 'Print :UIDeviceFamily:1' "$PLIST")" == 2 ]] || fail 'Неверный список семейств устройств.'
for image in Artwork/*.png; do
    [[ -s "$APP/${image##*/}" ]] || fail "Файл $image отсутствует в приложении."
done
while IFS= read -r -d '' path; do
    [[ -f "$APP/$path" ]] || fail "Файл $path не попал в приложение."
done < <(find GameData -type f ! -name '.*' -print0)

xcrun lipo -info "$EXE"
xcrun lipo "$EXE" -verify_arch armv7 || fail 'В исполняемом файле нет armv7.'
MIN=$(xcrun otool -l "$EXE" | awk '/cmd LC_VERSION_MIN_IPHONEOS/ { ios=1; next } ios && $1=="version" { print $2; ios=0 }')
[[ "$MIN" == 6.1 || "$MIN" == 6.1.0 ]] || fail "Проверьте версию SDK. В Mach-O получено минимальное значение iOS $MIN вместо 6.1."
if [[ "$MODE" == signed ]]; then
    [[ -s "$APP/embedded.mobileprovision" ]] || fail 'Профиль не попал в программу.'
    /usr/bin/codesign --verify --strict --verbose=2 "$APP"
elif [[ "$MODE" == local ]]; then
    /usr/bin/codesign --force --sign - --entitlements "$ROOT/LocalTest.plist" "$APP"
    /usr/bin/codesign --verify --verbose=2 "$APP"
    /usr/bin/codesign -d --entitlements :- "$APP" > "$TMP/rights.plist"
    [[ "$("$PB" -c 'Print :application-identifier' "$TMP/rights.plist")" == CHESS96RU1.local.chessmates.ru ]] ||
        fail 'Неверное значение application-identifier в локальной подписи.'
fi

IPA="$OUT/$NAME-$MODE.ipa"
# Archive only the .app. Xcode may place a dSYM next to the product.
(cd "$TMP" && /usr/bin/zip -qry "$NAME.ipa" "Payload/$NAME.app")
/usr/bin/unzip -tq "$TMP/$NAME.ipa"
mv -f "$TMP/$NAME.ipa" "$IPA"
printf 'Готово — %s\nФайлов игры — %s\n' "$IPA" "$DATA_COUNT"
if [[ "$MODE" == local ]]; then
    printf 'Локальная подпись без профиля Apple. Только для совместимого тестового устройства.\n'
elif [[ "$MODE" != signed ]]; then
    printf 'Это IPA без подписи. Для обычной установки на устройство нужен режим signed.\n'
fi
