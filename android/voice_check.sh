#!/usr/bin/env bash
set -euo pipefail

# Runs OfflineVoiceTest, LookToTalkDeviceTest, DeviceDbUpdateTest and OfflineCommandsDeviceTest on the connected device. Needs :app:assembleDebug and :app:assembleDebugAndroidTest.
app_id=com.demonad112.jarvis
captures=app/build/reports/emulator
mkdir -p "$captures"
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk

# `am instrument` exits with 0 even when a test fails, so its output decides.
result=$(adb shell am instrument -w -e class "$app_id.OfflineVoiceTest,$app_id.LookToTalkDeviceTest,$app_id.DeviceDbUpdateTest" \
    "$app_id.test/androidx.test.runner.AndroidJUnitRunner" | tr -d '\r') || true
echo "$result"

for name in offline-voice-sample.wav offline-voice-times.txt; do
    if adb shell "run-as $app_id test -f files/voice-check/$name"; then
        adb exec-out run-as "$app_id" cat "files/voice-check/$name" > "$captures/$name"
    fi
done
cat "$captures/offline-voice-times.txt" || true

# On its own and last: it turns on airplane mode, and the voice test needs internet.
offline=$(adb shell am instrument -w -e class "$app_id.OfflineCommandsDeviceTest" \
    "$app_id.test/androidx.test.runner.AndroidJUnitRunner" | tr -d '\r') || true
echo "$offline"
if ! grep -qE '^OK \([0-9]+ tests?\)' <<< "$offline"; then
    adb logcat -d -b crash | tail -n 200
    exit 1
fi

if ! grep -qE '^OK \([0-9]+ tests?\)' <<< "$result"; then
    adb logcat -d -s JarvisOfflineVoice:V JarvisWakeWord:V sherpa-onnx:V AndroidRuntime:E | tail -n 200
    adb logcat -d -s JarvisLook:V CameraX:W CameraValidator:V ProcessCameraProvider:V | tail -n 100
    adb logcat -d -b crash | tail -n 200
    exit 1
fi
