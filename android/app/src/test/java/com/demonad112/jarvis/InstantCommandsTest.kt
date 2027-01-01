package com.demonad112.jarvis

import org.junit.Assert.*
import org.junit.Test

class InstantCommandsTest {
    private fun device(target: DeviceControlTarget, value: String) = Action.DeviceControl(target, value)
    private fun timer(seconds: Int) = Action.SetAlarmOrTimer(AlarmKind.Timer, null, null, seconds, null)

    private fun check(expected: Action, vararg sentences: String) =
        sentences.forEach { assertEquals(it, expected, InstantCommands.match(it)) }

    @Test fun flashlight() {
        check(device(DeviceControlTarget.Flashlight, "on"),
            "turn on the flashlight", "Turn the flashlight on.", "flashlight on", "Switch on my torch")
        check(device(DeviceControlTarget.Flashlight, "off"), "turn off the flashlight", "flashlight off")
    }

    @Test fun volume() {
        check(device(DeviceControlTarget.Volume, "up"), "volume up", "turn up the volume", "Turn the volume up", "increase the volume")
        check(device(DeviceControlTarget.Volume, "down"), "volume down", "turn down the volume", "lower the volume")
        check(device(DeviceControlTarget.Volume, "50"),
            "volume to 50", "set the volume to 50%", "Set volume to fifty percent", "set volume 50 percent")
        check(device(DeviceControlTarget.Volume, "0"), "set the volume to 0")
    }

    @Test fun brightness() {
        check(device(DeviceControlTarget.Brightness, "up"), "brightness up", "turn up the brightness")
        check(device(DeviceControlTarget.Brightness, "down"), "brightness down", "decrease brightness")
        check(device(DeviceControlTarget.Brightness, "80"), "brightness to 80", "set the brightness to 80%")
        check(device(DeviceControlTarget.Brightness, "5"), "set brightness to 0")
    }

    @Test fun batteryAndTime() {
        check(Action.Battery, "battery level", "What's my battery level?", "What\u2019s the battery percentage", "How much battery do I have left?")
        check(Action.CurrentTime, "What time is it?", "what's the time")
    }

    @Test fun network() {
        check(Action.NetworkCheck, "What's on my Wi-Fi?", "what is on my wifi", "who's on my network",
            "How is my connection?", "how's the internet", "check my network", "Hey Jarvis, scan my wi-fi")
        assertNull(InstantCommands.match("turn off my wifi"))
        assertNull(InstantCommands.match("what's on my calendar"))
    }

    @Test fun briefing() {
        check(Action.Briefing, "Brief me", "brief me.", "Hey Jarvis, brief me please", "brief me on my day",
            "give me my briefing", "Give me a briefing", "read me my morning briefing", "what's my briefing for today?",
            "daily briefing")
        assertNull(InstantCommands.match("brief me on the history of Rome"))
        assertNull(InstantCommands.match("brief me and text Mum"))
        assertTrue(Action.Briefing.readsUntrustedContent)
        assertFalse(Action.Briefing.requiresApproval)
    }

    @Test fun timers() {
        check(timer(300), "set a timer for 5 minutes", "Set a timer for five minutes", "set a 5-minute timer")
        check(timer(60), "start a timer for 1 minute")
        check(timer(45), "set a timer for 45 seconds", "set a timer for forty-five seconds")
    }

    @Test fun reminders() {
        check(Action.Remind("Call Mum", 10), "remind me to call Mum in 10 minutes", "Remind me in ten minutes to call Mum.")
        check(Action.Remind("Check the oven in 5 minutes", 20), "remind me to check the oven in 5 minutes in 20 minutes")
    }

    @Test fun wakePhraseAndPleaseAreIgnored() {
        check(device(DeviceControlTarget.Flashlight, "on"),
            "Hey Jarvis, turn on the flashlight", "hey jarvis please turn on the flashlight",
            "Jarvis, turn on the flashlight, please.", "please turn on the flashlight")
    }

    @Test fun otherSentencesGoToGemini() {
        listOf(
            "",
            "Hey Jarvis",
            "turn on the flashlight and set a timer for 5 minutes",
            "volume up then battery level",
            "remind me to call Mum and text Dad in 10 minutes",
            "remind me to call Bob. Turn on the flashlight in 5 minutes",
            "don't turn on the flashlight",
            "how do I turn on the flashlight",
            "turn on the kitchen light",
            "set the volume to 150",
            "turn the volume up to 50",
            "set a timer for 0 minutes",
            "set a timer for a while",
            "remind me to call Mum tomorrow",
            "what time is it in Tokyo",
            "how long does a phone battery last",
            "Find Mum's number and text her I'm late"
        ).forEach { assertNull(it, InstantCommands.match(it)) }
    }
}
