#!/usr/bin/env bash
set -euo pipefail

app_id=com.demonad112.jarvis
captures=app/build/reports/emulator
mkdir -p "$captures"
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb shell input keyevent 82
adb shell wm size 720x1560
adb shell wm density 280
adb shell am start -W -n "$app_id/.MainActivity"

dump_ui() {
    adb shell uiautomator dump /sdcard/jarvis-smoke.xml >/dev/null &&
        adb exec-out cat /sdcard/jarvis-smoke.xml > "$captures/ui.xml"
}

wait_for() {
    for attempt in {1..10}; do
        if dump_ui && grep -F "$1" "$captures/ui.xml" >/dev/null; then return; fi
        sleep 2
    done
    adb logcat -d -b crash
    return 1
}

tap() {
    local coordinates
    coordinates=$(python3 - "$captures/ui.xml" "$1" <<'PY'
import re
import sys
import xml.etree.ElementTree as ET

nodes = ET.parse(sys.argv[1]).iter("node")
for node in nodes:
    if sys.argv[2] in (node.get("text"), node.get("content-desc")):
        left, top, right, bottom = map(int, re.findall(r"\d+", node.get("bounds")))
        print((left + right) // 2, (top + bottom) // 2)
        break
else:
    raise SystemExit(f"Missing UI target: {sys.argv[2]}")
PY
    )
    read -r x y <<< "$coordinates"
    adb shell input tap "$x" "$y"
}

wait_for 'Connect Gemini'
adb exec-out screencap -p > "$captures/JARVIS-HUD.png"
tap 'Chat'
wait_for 'Dictate message'
adb exec-out screencap -p > "$captures/JARVIS-Chat.png"
tap 'Message'
adb shell input text 'What%sis%smy%sbattery%slevel'
wait_for 'What is my battery level'
grep -F 'Send message' "$captures/ui.xml"
adb exec-out screencap -p > "$captures/JARVIS-Chat-Keyboard.png"
adb shell rm /sdcard/jarvis-smoke.xml
rm "$captures/ui.xml"
