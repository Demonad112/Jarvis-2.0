package com.demonad112.jarvis

import org.json.JSONObject
import org.junit.After
import org.junit.Assert.*
import org.junit.Test

class CallsAndRepliesTest {
    private val pressed = mutableListOf<String>()

    @After fun noCall() = IncomingCalls.clear()

    private fun ring(caller: String, key: String = "call"): RingingCall {
        IncomingCalls.ring(key, caller, null, { pressed += "answer $caller"; "Answering." },
            { pressed += "decline $caller"; "Call declined." })
        return IncomingCalls.ringing.value!!
    }

    @Test fun onlyAClearPhraseIsAChoice() {
        listOf("Answer", "answer it.", "Hey Jarvis, answer the call", "please answer", "Pick up").forEach {
            assertEquals(it, CallChoice.Answer, callChoice(it))
        }
        listOf("Decline", "decline it please", "reject the call", "Jarvis, hang up", "deny").forEach {
            assertEquals(it, CallChoice.Decline, callChoice(it))
        }
        listOf("", "yes", "no", "don't answer", "don\u2019t answer", "do not decline", "what's the answer",
            "answer or decline", "who is it").forEach { assertNull(it, callChoice(it)) }
    }

    @Test fun nothingIsPressedWithoutAChoice() {
        val call = ring("Mum")
        assertNull(IncomingCalls.choose(call.id, null))
        assertNull(IncomingCalls.choose(call.id, callChoice("what time is it")))
        assertTrue(pressed.isEmpty())
        assertEquals("Call declined.", IncomingCalls.choose(call.id, CallChoice.Decline))
        assertEquals(listOf("decline Mum"), pressed)
    }

    @Test fun aChoiceOnlyCountsForTheCallThatWasAsked() {
        val first = ring("Mum")
        assertEquals(first.id, ring("Mum").id)
        val second = ring("Bob")
        assertNotEquals(first.id, second.id)
        assertEquals("That call is no longer ringing.", IncomingCalls.choose(first.id, CallChoice.Answer))
        IncomingCalls.ended("another notification")
        assertNotNull(IncomingCalls.ringing.value)
        IncomingCalls.ended("call")
        assertEquals("That call is no longer ringing.", IncomingCalls.choose(second.id, CallChoice.Answer))
        assertTrue(pressed.isEmpty())
    }

    @Test fun findsTheAnswerAndDeclineButtons() {
        val buttons = listOf("Message", "DECLINE", "Answer")
        assertEquals(2, callButton(buttons, CallChoice.Answer))
        assertEquals(1, callButton(buttons, CallChoice.Decline))
        assertNull(callButton(listOf("Hang up", "Speaker"), CallChoice.Answer))
        assertNull(callButton(listOf("Don't answer"), CallChoice.Answer))
    }

    @Test fun onlyRingingCallsCount() {
        fun incoming(category: String?, type: Int, buttons: Boolean, phoneAppRings: Boolean = false) =
            isIncomingCall(category, type, buttons, buttons, phoneAppRings)
        assertTrue(incoming("call", 1, buttons = true))
        assertTrue(incoming("call", 0, buttons = true))
        assertTrue(incoming("call", 0, buttons = false, phoneAppRings = true))
        assertFalse("ongoing", incoming("call", 2, buttons = true))
        assertFalse("outgoing", incoming("call", 0, buttons = false))
        assertFalse("not a call", incoming("msg", 0, buttons = true, phoneAppRings = true))
    }

    @Test fun picksTheReplyButton() {
        val reply = NotificationButton(semantic = 1, freeText = true)
        val read = NotificationButton(semantic = 2, freeText = false)
        val field = NotificationButton(semantic = 0, freeText = true)
        assertEquals(1, replyButton(listOf(read, reply), isMessage = false))
        assertEquals(1, replyButton(listOf(field, reply), isMessage = true))
        assertEquals(0, replyButton(listOf(field), isMessage = true))
        assertNull(replyButton(listOf(field), isMessage = false))
        assertNull(replyButton(listOf(read), isMessage = true))
    }

    private fun target(conversation: String, app: String = "WhatsApp") =
        ReplyTarget("$app/$conversation", app, conversation) { pressed += "$conversation: $it"; true }

    private fun label(pick: ReplyPick) = (pick as? ReplyPick.Found)?.target?.label

    @Test fun findsOneConversationAndNeverGuesses() {
        val targets = listOf(target("Mum"), target("Mum", "Messages"), target("Sam Lee"), target("Sam Hall"), target("Sally"))
        assertEquals("Mum (Messages)", label(pickReply(targets, "mum", "messages")))
        assertEquals("Sam Lee (WhatsApp)", label(pickReply(targets, "Sam Lee", null)))
        val both = pickReply(targets, "Mum", null) as ReplyPick.Problem
        assertTrue(both.message.contains("Mum (WhatsApp), Mum (Messages)"))
        assertTrue(pickReply(targets, "Sam", null) is ReplyPick.Problem)
        assertTrue("part of a word", pickReply(targets, "Al", null) is ReplyPick.Problem)
        assertTrue(pickReply(targets, "?", null) is ReplyPick.Problem)
        assertTrue(pickReply(emptyList(), "Mum", null) is ReplyPick.Problem)
    }

    @Test fun aReplyGoesOnlyToTheConversationThatWasShown() {
        val asked = Action.ReplyMessage("mum", null, "On my way")
        assertEquals("The reply was not sent.", sendReply(asked))
        val found = asked.copy(target = target("Mum"))
        val (title, detail) = PhoneTools.reviewCopy(found)
        assertEquals("Send this reply?", title)
        assertTrue(detail.startsWith("To: Mum (WhatsApp)\nOn my way"))
        assertTrue(pressed.isEmpty())
        assertEquals("Gave your reply to WhatsApp for Mum.", sendReply(found))
        assertEquals(listOf("Mum: On my way"), pressed)
    }

    @Test fun callsAndRepliesAreNeverApprovedByASetting() {
        val actions = listOf(
            Action.StartCall(CommsChannel.Call, "Mum", "+14035550199"),
            Action.StartCall(CommsChannel.WhatsApp, "Mum", "+14035550199"),
            Action.ReplyMessage("Mum", null, "Hi"),
            Action.ReplyMessage("Mum", null, "Hi", target("Mum"))
        )
        for (action in actions) for (source in InputSource.entries) for (voiceOnly in listOf(true, false)) {
            assertFalse("$action", shouldAutoApprove(action, ApprovalCategory.entries.toSet(), voiceOnly, source, false))
        }
    }

    private fun parse(name: String, args: String) =
        PhoneTools.parse(JSONObject().put("name", name).put("args", JSONObject(args)))

    @Test fun readsTheTools() {
        assertEquals(Action.NetworkCheck, parse("network_check", "{}"))
        assertNull(parse("network_check", """{"range":"8.8.8.0/24"}"""))
        assertTrue(Action.NetworkCheck.readsUntrustedContent)
        assertEquals(
            Action.StartCall(CommsChannel.Call, "Mum", "+14035550199"),
            parse("start_call", """{"channel":"phone","name":"Mum","number":"+1 (403) 555-0199"}""")
        )
        assertNull(parse("start_call", """{"channel":"phone","number":"+14035550199"}"""))
        assertEquals(Action.ReplyMessage("Mum", null, "On my way"), parse("reply_message", """{"person":"Mum","text":"On my way"}"""))
        assertNull(parse("reply_message", """{"person":"Mum"}"""))
    }

    @Test fun phoneCodesAreNotNumbers() {
        listOf("*21*4035550199#", "##002#", "911,,1", "4035550199;ext=1", "Mum", "12", "1".repeat(16)).forEach {
            assertNull(it, dialableNumber(it))
        }
        assertEquals("4035550199", dialableNumber("403-555-0199"))
    }
}
