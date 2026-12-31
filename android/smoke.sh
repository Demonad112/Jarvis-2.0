#!/usr/bin/env bash
set -euo pipefail

app_id=com.demonad112.jarvis
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb shell input keyevent 82
adb shell am start -W -n "$app_id/.MainActivity"
for attempt in {1..10}; do
    if adb shell uiautomator dump /sdcard/jarvis-smoke.xml >/dev/null &&
        adb shell cat /sdcard/jarvis-smoke.xml | grep -F 'Connect your Gemini API key' >/dev/null; then
        adb shell rm /sdcard/jarvis-smoke.xml
        exit 0
    fi
    sleep 2
done
adb logcat -d -b crash
exit 1
