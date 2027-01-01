package com.demonad112.jarvis

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class NotificationAlertsTest {
    private fun add(app: String? = null, sender: String? = null, word: String? = null) =
        Action.NotificationAlert(AlertOp.Add, AlertWatch(app, sender, word))

    private fun check(expected: Action?, vararg sentences: String) =
        sentences.forEach { assertEquals(it, expected, InstantCommands.match(it)) }

    @Test fun aSenderMatchesByWholeName() {
        val john = AlertWatch(sender = "John")
        assertTrue(john.matches("WhatsApp", "John", "Hi"))
        assertTrue(john.matches("WhatsApp", "John Smith", "Hi"))
        assertTrue(john.matches("WhatsApp", "Family: john", "Hi"))
        assertTrue(john.matches("Telegram", "Family", "John: hi"))
        assertFalse(john.matches("WhatsApp", "Johnson", "Hi"))
        assertFalse(john.matches("WhatsApp", "Mary", "I saw John: he is fine"))
        assertTrue(AlertWatch(sender = "Jose").matches("WhatsApp", "José", "Hola"))
    }

    @Test fun aWordMatchesInTitleOrText() {
        val meeting = AlertWatch(word = "meeting")
        assertTrue(meeting.matches("Gmail", "Mary", "The Meeting moved to 3."))
        assertTrue(meeting.matches("Calendar", "Meetings today", ""))
        assertFalse(meeting.matches("Gmail", "Mary", "See you in the meetinghouse"))
        assertTrue(AlertWatch(word = "C++ (new)").matches("Gmail", "Mary", "About c++ (new)"))
    }

    @Test fun everyGivenPartMustMatch() {
        val watch = AlertWatch(app = "WhatsApp", sender = "John", word = "dinner")
        assertTrue(watch.matches("WhatsApp", "John", "Dinner at 7?"))
        assertTrue(watch.matches("WhatsApp Business", "John", "Dinner at 7?"))
        assertFalse(watch.matches("Telegram", "John", "Dinner at 7?"))
        assertFalse(watch.matches("WhatsApp", "Mary", "Dinner at 7?"))
        assertFalse(watch.matches("WhatsApp", "John", "Lunch?"))
        assertTrue(AlertWatch(app = "WhatsApp").matches("WhatsApp", "Mary", "Hi"))
        assertTrue(AlertWatch(sender = "Uber").matches("Uber", "Your ride is here", ""))
        assertFalse(AlertWatch().matches("WhatsApp", "John", "Hi"))
    }

    @Test fun eachNotificationAlertsOnce() {
        val once = AlertOnce()
        assertTrue(once.isNew("a", "John", "Hi", 0))
        assertFalse("posted again unchanged", once.isNew("a", "John", "Hi", 60_000))
        assertTrue("another notification", once.isNew("b", "John", "Hi", 60_000))
        assertTrue("a new message in the same one", once.isNew("a", "John", "Are you there?", 61_000))

        once.removed("a", 70_000)
        assertFalse("put back at once by its app", once.isNew("a", "John", "Are you there?", 71_000))
        once.removed("a", 80_000)
        assertTrue("sent again later", once.isNew("a", "John", "Are you there?", 100_000))
    }

    @Test fun commandsToAdd() {
        check(add(sender = "John"),
            "tell me if John messages", "Hey Jarvis, let me know when John texts me.", "notify me when John sends me a message",
            "tell me when I get a message from John", "alert me if I get a text message from John")
        check(add(app = "WhatsApp", sender = "John"),
            "tell me if John messages me on WhatsApp", "tell me when I get a whatsapp message from John")
        check(add(sender = "mom"), "tell me when my mom texts")
        check(add(app = "WhatsApp", word = "meeting"), "let me know if WhatsApp mentions the meeting")
        check(add(word = "meeting"), "tell me if a notification mentions the meeting", "tell me when anyone mentions meeting")
        check(add(app = "Gmail"), "let me know when I get a Gmail notification", "tell me if someone emails me on Gmail")
    }

    @Test fun commandsToListAndRemove() {
        check(Action.NotificationAlert(AlertOp.List, null),
            "list my alerts", "What alerts do I have?", "show my notification alerts", "what are you watching for")
        check(Action.NotificationAlert(AlertOp.Clear, null), "clear my alerts", "remove all notification alerts")
        check(Action.NotificationAlert(AlertOp.Remove, AlertWatch(sender = "John")),
            "stop alerts for John", "remove the alert for John", "stop telling me when John messages me", "stop telling me about John")
    }

    @Test fun otherSentencesGoToGemini() = check(null,
        "tell me if she messages",
        "tell me if anyone messages",
        "tell me if John messages me on Friday",
        "tell me when I get a message from John on Friday",
        "tell me when I get an important email",
        "tell me if the article mentions dinosaurs",
        "tell me if anyone mentions me",
        "tell me if John messages and turn on the flashlight",
        "tell me if it rains")

    @Test fun geminiCallsAreChecked() {
        fun parse(args: String) = PhoneTools.parse(JSONObject("""{"name":"notification_alerts","args":$args}"""))
        assertEquals(add(app = "WhatsApp", sender = "John"), parse("""{"op":"add","app":"WhatsApp","sender":"John"}"""))
        assertEquals(Action.NotificationAlert(AlertOp.Clear, null), parse("""{"op":"clear"}"""))
        listOf("""{"op":"add"}""", """{"op":"remove"}""", """{"op":"clear","sender":"John"}""", """{"op":"add","word":"!"}""",
            """{"op":"add","sender":"John","reply":"yes"}""", """{"op":"watch","sender":"John"}""")
            .forEach { assertNull(it, parse(it)) }
    }

    @Test fun changesAskFirst() {
        val reminders = setOf(ApprovalCategory.AlarmsAndReminders)
        fun auto(action: Action, untrusted: Boolean = false) =
            shouldAutoApprove(action, reminders, voiceOnly = false, source = InputSource.Voice, usedUntrustedContentThisTurn = untrusted)
        assertFalse(shouldAutoApprove(add(sender = "John"), emptySet(), false, InputSource.Voice, false))
        assertTrue(auto(add(sender = "John")))
        assertFalse(auto(add(sender = "John"), untrusted = true))
        assertFalse(auto(Action.NotificationAlert(AlertOp.Clear, null)))
        assertFalse(Action.NotificationAlert(AlertOp.List, null).requiresApproval)
    }

    @Test fun removingFindsTheNameInAnyField() {
        val watches = listOf(AlertWatch(sender = "John"), AlertWatch("WhatsApp", "john", "dinner"), AlertWatch(word = "meeting"))
        assertEquals(listOf(AlertWatch(word = "meeting")), withoutAlert(watches, AlertWatch(sender = "John")))
        assertEquals(watches.take(2), withoutAlert(watches, AlertWatch(sender = "Meeting")))
        assertEquals(watches - watches[1], withoutAlert(watches, AlertWatch(app = "WhatsApp", sender = "John")))
        assertEquals(watches, withoutAlert(watches, AlertWatch(sender = "Mary")))
    }

    @Test fun watchesSurviveSaving() {
        val watches = listOf(AlertWatch(sender = "John \"J\""), AlertWatch("WhatsApp", null, "meeting"))
        assertEquals(watches, decodeAlerts(encodeAlerts(watches)))
        assertEquals(emptyList<AlertWatch>(), decodeAlerts(null))
        assertEquals(emptyList<AlertWatch>(), decodeAlerts("broken"))
    }

    @Test fun theLineHoldsOnlyTheAppAndThePersonsWords() {
        assertEquals("New WhatsApp notification from John.", alertLine(AlertWatch(sender = "John"), "WhatsApp"))
        assertEquals("New Gmail notification that mentions meeting.", alertLine(AlertWatch("Gmail", null, "meeting"), "Gmail"))
        assertEquals("New Uber notification.", alertLine(AlertWatch(sender = "uber"), "Uber"))
        assertEquals("notifications from John on WhatsApp that mention \"dinner\"", AlertWatch("WhatsApp", "John", "dinner").describe())
    }
}
