#!/usr/bin/env bash
# Walks through the app on the running emulator: tools/walk.sh phone|tablet
# The debug build must point at the demo server (-Pketabch.server=http://localhost:5055).
set -euo pipefail
cd "$(dirname "$0")/.."
device=${1:-phone}
shots=build/shots/$device
app=app.ketabch.android

adb reverse tcp:5055 tcp:5055
adb shell settings put secure immersive_mode_confirmations confirmed
# The keyboard's first-run hints would cover the page.
adb shell settings put secure show_ime_with_hard_keyboard 0
tablet=no
if [ "$device" = tablet ]; then
  tablet=yes
  adb shell wm size 1600x2560
  adb shell wm density 320
fi
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb shell rm -rf /data/local/tmp/shots
adb shell mkdir -p /data/local/tmp/shots

# `am instrument` ends well even when a test fails, so the words of its answer count.
run() {
  echo "== $1"
  adb shell am instrument -w -e tablet "$tablet" -e class "app.ketabch.WalkThrough#$1" "$app.test/androidx.test.runner.AndroidJUnitRunner" | tee /tmp/walk.txt
  grep -q '^OK (1 test)' /tmp/walk.txt
}

journey() {
  adb shell pm clear "$app" > /dev/null
  # Its own process each time, so this is a real restart.
  run a_readerJourney && adb shell am force-stop "$app" && run b_comesBack
}

dark() {
  adb shell pm clear "$app" > /dev/null
  run c_darkMode
}

failed=0
# Shared machines stall now and then, so a failed walk gets one more try.
journey || journey || failed=1
dark || dark || failed=1

# The shrunk build, as people get it: it must start and show its first page.
release=app/build/outputs/apk/release/app-release.apk
if [ -f "$release" ]; then
  adb uninstall "$app" > /dev/null
  adb install "$release"
  adb shell am start -W -n "$app/app.ketabch.app.MainActivity"
  sleep 20
  adb shell screencap -p /data/local/tmp/shots/30-release.png
  adb shell pidof "$app" || { echo "The release build does not start"; failed=1; }
fi

mkdir -p "$shots"
adb pull /data/local/tmp/shots/. "$shots" > /dev/null
adb logcat -d -t 3000 '*:W' > "$shots/log.txt" || true
exit $failed
