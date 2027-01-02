#!/usr/bin/env bash
set -euo pipefail

app_id=com.demonad112.jarvis
captures=app/build/reports/emulator
mkdir -p "$captures"
adb install -r app/build/outputs/apk/debug/app-debug.apk
# Otherwise Android's own question covers the HUD when Look to talk is switched on.
adb shell pm grant "$app_id" android.permission.CAMERA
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
wait_for 'Camera off'
adb exec-out screencap -p > "$captures/JARVIS-HUD.png"
# Without a key, the phone's own commands are one tap away.
wait_for 'Local actions'
tap 'Local actions'
wait_for 'What time is it'
adb exec-out screencap -p > "$captures/JARVIS-HUD-Local-actions.png"
tap 'What time is it'
wait_for 'Read aloud'
adb shell input keyevent 4
wait_for 'Camera off'
# The HUD shows the last request with its reply.
wait_for 'Read aloud'
grep -F 'What time is it' "$captures/ui.xml" >/dev/null
adb exec-out screencap -p > "$captures/JARVIS-HUD-Last-request.png"
tap 'Look to talk'
for attempt in {1..10}; do
    dump_ui && ! grep -F 'Camera off' "$captures/ui.xml" >/dev/null && break
    sleep 1
done
grep -E 'Camera on|Camera paused|Needs the microphone|Camera not available' "$captures/ui.xml" >/dev/null
adb exec-out screencap -p > "$captures/JARVIS-HUD-Look-to-talk.png"
tap 'Look to talk'
wait_for 'Camera off'
tap 'Chat'
wait_for 'Dictate message'
adb exec-out screencap -p > "$captures/JARVIS-Chat.png"
tap 'Message'
adb shell input text 'What%sis%smy%sbattery%slevel'
wait_for 'What is my battery level'
grep -F 'Send message' "$captures/ui.xml"
adb exec-out screencap -p > "$captures/JARVIS-Chat-Keyboard.png"
# Seed example conversation rows in the disposable emulator's existing Room database.
# No user data or Gemini key is needed to exercise the installed app's rendering.
adb shell am force-stop "$app_id"
fixture=$(mktemp -d)
trap 'rm -rf "$fixture"' EXIT
for suffix in "" "-wal" "-shm"; do
    if adb shell "run-as $app_id test -f databases/jarvis.db$suffix"; then
        adb exec-out run-as "$app_id" cat "databases/jarvis.db$suffix" > "$fixture/jarvis.db$suffix"
    fi
done
python3 - "$fixture/jarvis.db" <<'PYTHON'
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as db:
    db.execute("INSERT INTO Chat (id, title, created) VALUES ('smoke-chat', 'Daily check-in', 4102444800000)")
    db.executemany(
        "INSERT INTO Line (chatId, role, text) VALUES ('smoke-chat', ?, ?)",
        [
            ("user", "What is my battery level?"),
            ("model", "Your battery is at 78% and charging."),
            ("user", "Remind me to stretch in 20 minutes."),
            ("model", "Approve the reminder on your phone to schedule it."),
        ],
    )
    db.commit()
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
PYTHON
adb shell -T "run-as $app_id sh -c 'cat > databases/jarvis.db'" < "$fixture/jarvis.db"
adb shell run-as "$app_id" rm -f databases/jarvis.db-wal databases/jarvis.db-shm
adb shell settings put global animator_duration_scale 0
adb shell am start -W -n "$app_id/.MainActivity"
wait_for 'Connect Gemini'
tap 'System'
wait_for 'Battery'
grep -F 'Notification' "$captures/ui.xml" >/dev/null
adb shell input keyevent 4
wait_for 'Connect Gemini'
tap 'Chat'
wait_for 'Approve the reminder'
grep -F 'Read aloud' "$captures/ui.xml" >/dev/null
adb exec-out screencap -p > "$captures/JARVIS-Chat-Example.png"

adb shell input keyevent 4
adb shell settings put system font_scale 1.6
wait_for 'System'
tap 'Chat'
wait_for 'Dictate message'
grep -F 'Send message' "$captures/ui.xml" >/dev/null
adb shell settings put system font_scale 1.0
adb shell settings put global animator_duration_scale 1
adb shell rm /sdcard/jarvis-smoke.xml
rm "$captures/ui.xml"
bash alert_check.sh
