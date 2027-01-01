package com.demonad112.jarvis

import org.junit.Assert.*
import org.junit.Test

class OfflineCommandsTest {
    private val lightOn = Action.DeviceControl(DeviceControlTarget.Flashlight, "on")
    private val lightOff = Action.DeviceControl(DeviceControlTarget.Flashlight, "off")
    private fun volume(value: String) = Action.DeviceControl(DeviceControlTarget.Volume, value)
    private fun brightness(value: String) = Action.DeviceControl(DeviceControlTarget.Brightness, value)
    private fun timer(seconds: Int, label: String? = null) = Action.SetAlarmOrTimer(AlarmKind.Timer, null, null, seconds, label)

    private fun check(expected: Action, vararg sentences: String) =
        sentences.forEach { assertEquals(it, expected, OfflineCommands.match(it)) }

    private fun checkNothing(vararg sentences: String) =
        sentences.forEach { assertNull(it, OfflineCommands.match(it)) }

    /** Without punctuation and with numbers as words, as Android's recognizer on the phone writes them. */
    @Test fun flashlight() {
        check(lightOn, "can you turn on the flashlight", "flashlight", "lights on", "turn the flash light on for me",
            "I want you to turn on the flashlight", "could you please switch the light on", "hey travis turn on the flashlight",
            "Jervis turn on the torch", "I need some light", "it's dark in here turn on the light",
            "turn on the flashlight on my phone", "okay jarvis turn my flashlight on now", "Turn on the flashlight.")
        check(lightOff, "can you turn off the flashlight", "lights off", "turn that flashlight off please",
            "shut the flash light off", "turn the flashlight back off")
    }

    @Test fun volume() {
        check(volume("up"), "turn it up", "can you turn it up a little", "louder", "make it louder please", "turn the music up",
            "turn the volume up a bit", "could you raise the volume", "more volume")
        check(volume("down"), "turn it down", "make it a little quieter", "turn the sound down", "can you lower the volume for me",
            "turn it down a little more")
        check(volume("50"), "set the volume at fifty", "can you set volume to 50 percent", "turn the volume up to 50",
            "turn the volume down to fifty percent", "volume fifty", "half volume")
        check(volume("35"), "set the volume to thirty five")
        check(volume("100"), "turn the volume all the way up", "max volume", "volume to one hundred")
        check(volume("mute"), "mute the phone", "mute")
        check(volume("unmute"), "can you unmute the sound")
    }

    @Test fun brightness() {
        check(brightness("up"), "make the screen brighter", "turn up the screen brightness", "can you increase the brightness")
        check(brightness("down"), "dim the screen", "could you turn the brightness down a bit")
        check(brightness("80"), "set screen brightness to eighty percent", "brightness at 80")
        check(brightness("5"), "brightness all the way down")
    }

    @Test fun questions() {
        check(Action.Battery, "how much battery do I have", "what's my battery at", "how's my battery", "check the battery for me",
            "can you tell me my battery level", "how much charge is left", "what percent is my battery at")
        check(Action.CurrentTime, "can you tell me the time", "what time is it right now", "do you have the time", "what time do you have")
        check(Action.NetworkCheck, "can you check my wifi", "what's on my wi fi right now", "is my internet working")
        check(Action.Briefing, "can you give me my briefing", "I want my morning briefing", "could you brief me on my day")
    }

    @Test fun timers() {
        check(timer(300), "timer for five minutes", "can you set a five minute timer", "set a timer five minutes",
            "start a 5 min timer please", "I need a timer for 5 minutes", "set timer for 5 minutes from now")
        check(timer(300, "Pasta"), "set a five minute timer for pasta", "set a timer for pasta for five minutes",
            "set a timer for 5 minutes for the pasta")
        check(timer(1800), "set a timer for half an hour", "set a thirty minute timer")
        check(timer(5400), "set a timer for an hour and a half", "set a timer for 1 hour and 30 minutes")
        check(timer(150), "set a timer for two and a half minutes")
        check(timer(60), "set a timer for a minute")
    }

    @Test fun reminders() {
        check(Action.Remind("Call Mum", 10), "can you remind me to call Mum in ten minutes", "remind me in 10 minutes to call Mum please",
            "set a reminder to call Mum in 10 minutes", "I need you to remind me to call Mum in 10 minutes")
        check(Action.Remind("Check the oven", 60), "remind me to check the oven in an hour")
        check(Action.Remind("Buy milk and eggs", 20), "remind me to buy milk and eggs in twenty minutes")
        check(Action.Remind("The laundry", 30), "remind me about the laundry in half an hour")
    }

    @Test fun alertsWithALeadIn() {
        check(Action.NotificationAlert(AlertOp.Add, AlertWatch(sender = "John")), "can you tell me if John messages")
    }

    @Test fun neverAgainstWhatWasSaid() = checkNothing(
        "don't turn on the flashlight", "dont turn on the flashlight", "do not turn on the flashlight",
        "please don't turn on the flashlight", "can you not turn on the flashlight", "never turn on the flashlight",
        "hey don't turn it up", "I don't want you to turn on the flashlight", "don't set a timer for 5 minutes",
        "cancel the 5 minute timer", "stop the timer", "don't remind me to call Mum in 10 minutes",
        "don't mute the phone", "no flashlight", "don't tell me the time"
    )

    @Test fun neverOneOfTwoCommands() = checkNothing(
        "turn on the flashlight and set a timer for 5 minutes", "flashlight on and volume up", "turn the flashlight on and off",
        "turn the flashlight on or off", "volume up volume down", "turn up the volume and the brightness",
        "turn up the volume brightness", "set a 5 minute timer and a 10 minute timer",
        "set a timer for 5 minutes and turn on the flashlight", "remind me to call Bob. Turn on the flashlight in 5 minutes",
        "remind me to call Bob and turn on the flashlight in 5 minutes", "set the volume to 50 and brightness to 20",
        "what's my battery and the time", "turn on the flashlight and remind me to call Mum in 10 minutes"
    )

    @Test fun otherRequestsStayUnanswered() = checkNothing(
        "", "hey jarvis", "how are you", "how do I turn on the flashlight", "is the flashlight on",
        "turn on the kitchen light", "turn on the flashlight in 10 minutes", "turn on the flashlight when it gets dark",
        "turn the flashlight", "turn off my wifi", "wifi on", "connect to my network", "turn the heat up", "turn up",
        "turn the volume up 10", "turn the volume up by ten", "set the volume to 150", "play music", "turn off the screen",
        "what time is it in Tokyo", "how long does a phone battery last", "turn on battery saver", "do you have time",
        "set a timer", "set a timer for a while", "how long is left on my 5 minute timer", "set a timer for 5 minutes at 7",
        "remind me to call Mum tomorrow", "remind me to call Mum in 30 seconds", "what's on my calendar", "call Mum",
        "write a brief about dogs", "what does mute mean", "is the volume up", "full screen", "more music",
        "I like the light", "thanks for the flashlight", "add 5 minutes to the timer", "set two timers for 5 minutes",
        "what's the brightness", "volume", "I can't turn on the flashlight", "set a timer for 1.5 minutes", "stop"
    )

    @Test fun replySaysWhatWasHeardAndTwoPhrasesThatWork() {
        val reply = OfflineCommands.reply("Play some jazz")
        assertTrue(reply, "\"Play some jazz\"" in reply)
        listOf("Play some jazz", "set a timer", "turn the flashlight", "how bright is the screen", "x".repeat(300)).forEach { heard ->
            val phrases = Regex("\"([^\"]+)\"").findAll(OfflineCommands.reply(heard)).map { it.groupValues[1] }.toList()
            assertEquals(3, phrases.size)
            assertTrue(phrases[0].length <= 80)
            phrases.drop(1).forEach { assertNotNull(it, InstantCommands.match(it) ?: OfflineCommands.match(it)) }
        }
        assertTrue("timer for 5 minutes\" or" in OfflineCommands.reply("set a timer"))
    }
}
