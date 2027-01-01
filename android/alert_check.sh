#!/usr/bin/env bash
set -euo pipefail

# Checks on the connected device that an alert arrives while the app is closed. Run by smoke.sh.
app_id=com.demonad112.jarvis
listener="$app_id/$app_id.JarvisNotificationListener"

adb shell am force-stop "$app_id"
adb shell pm grant "$app_id" android.permission.POST_NOTIFICATIONS
adb shell "run-as $app_id mkdir -p shared_prefs"
adb shell -T "run-as $app_id sh -c 'cat > shared_prefs/notification_alerts.xml'" <<'XML'
<?xml version='1.0' encoding='utf-8' standalone='yes' ?>
<map><string name="watches">[{&quot;sender&quot;:&quot;John&quot;}]</string></map>
XML
adb shell cmd notification disallow_listener "$listener"
adb shell cmd notification allow_listener "$listener"

alerts() { adb shell cmd notification list | tr -d '\r' | grep -c "|$app_id|" || true; }

# The listener needs a moment to connect, so each try is a new notification.
for attempt in {1..15}; do
    adb shell "cmd notification post -t John check-$attempt 'Hello $attempt'" >/dev/null
    sleep 2
    if [ "$(alerts)" -gt 0 ]; then break; fi
done
shown=$(adb shell dumpsys notification --noredact)
if ! grep 'New .* notification from John\.' <<< "$shown"; then
    adb shell cmd notification list
    adb logcat -d -b crash
    exit 1
fi

sleep 2
before=$(alerts)
adb shell "cmd notification post -t Mary check-other 'I saw John'" >/dev/null
sleep 3
if [ "$(alerts)" != "$before" ]; then echo "A notification from Mary set off the alert"; exit 1; fi
activities=$(adb shell dumpsys activity activities)
if grep "ResumedActivity.*$app_id" <<< "$activities"; then echo "The app was open"; exit 1; fi
adb shell cmd notification disallow_listener "$listener"
echo "Alert check passed: $before alert(s) for John with the app closed, none for Mary"
