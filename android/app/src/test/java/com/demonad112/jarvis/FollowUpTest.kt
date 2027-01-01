package com.demonad112.jarvis

import android.speech.SpeechRecognizer
import org.junit.Assert.*
import org.junit.Test

class FollowUpTest {
    private fun step(
        due: Boolean = true, switchedOn: Boolean = true, canListen: Boolean = true, inFront: Boolean = true,
        onHud: Boolean = true, listening: Boolean = false, thinking: Boolean = false, speaking: Boolean = false,
        approvalOpen: Boolean = false, callRinging: Boolean = false, failed: Boolean = false, inARow: Int = 0
    ) = followUpStep(
        due, switchedOn, canListen, inFront, onHud, listening, thinking, speaking, approvalOpen, callRinging,
        failed, inARow
    )

    @Test fun listensOnceTheReplyHasEnded() {
        assertEquals(FollowUpStep.Listen, step())
        assertEquals("still speaking", FollowUpStep.Wait, step(speaking = true))
        assertEquals("still thinking", FollowUpStep.Wait, step(thinking = true))
        assertEquals("nothing was answered", FollowUpStep.Wait, step(due = false))
    }

    @Test fun letsItGoWhenSomethingStandsInTheWay() {
        assertEquals("switched off", FollowUpStep.Drop, step(switchedOn = false))
        assertEquals("nothing to listen with", FollowUpStep.Drop, step(canListen = false))
        assertEquals("app not in front", FollowUpStep.Drop, step(inFront = false))
        assertEquals("another screen", FollowUpStep.Drop, step(onHud = false))
        assertEquals("already listening", FollowUpStep.Drop, step(listening = true))
        assertEquals("approval open", FollowUpStep.Drop, step(approvalOpen = true))
        assertEquals("a call rings", FollowUpStep.Drop, step(callRinging = true))
        assertEquals("the reply could not be played", FollowUpStep.Drop, step(failed = true))
        assertEquals("a call during the reply", FollowUpStep.Drop, step(speaking = true, callRinging = true))
    }

    @Test fun stopsAfterTenInARowUntilThePersonStartsAgain() {
        val followUps = FollowUps()
        followUps.opened(followUp = false)
        repeat(10) {
            followUps.due = true
            assertEquals("follow-up ${it + 1}", FollowUpStep.Listen, step(inARow = followUps.inARow))
            followUps.opened(followUp = true)
            assertFalse(followUps.due)
            assertTrue(followUps.active)
        }
        assertEquals(FollowUpStep.Drop, step(inARow = followUps.inARow))

        followUps.opened(followUp = false)
        assertFalse(followUps.active)
        assertEquals(FollowUpStep.Listen, step(inARow = followUps.inARow))
    }

    @Test fun leavingTheAppCancelsTheFollowUp() {
        val followUps = FollowUps()
        followUps.answered(listenAgain = true)
        assertTrue(followUps.due)
        followUps.movedToFront(false)
        assertFalse("left before it listened again", followUps.due)

        followUps.answered(listenAgain = true)
        assertFalse("answered while away", followUps.due)
        followUps.movedToFront(true)
        assertFalse("still cancelled after coming back", followUps.due)

        followUps.answered(listenAgain = true)
        assertTrue("answered in front", followUps.due)
        followUps.answered(listenAgain = false)
        assertFalse("the request was typed", followUps.due)
    }

    @Test fun onlyAWholeClosingPhraseEndsTheConversation() {
        listOf(
            "that's all", "That\u2019s all.", "Stop listening", "thank you", "Thanks!", "No, thank you",
            "Thanks, that's all", "okay that's all for now", "Thank you, Jarvis.", "never mind", "stop"
        ).forEach { assertTrue(it, isClosingPhrase(it)) }
        listOf(
            "", "no", "okay", "that's all I have on Monday, right", "thank you and what about tomorrow",
            "stop the timer", "stop listening to my messages", "write thank you to Mum", "is that all"
        ).forEach { assertFalse(it, isClosingPhrase(it)) }
    }

    @Test fun onlySilenceEndsWithoutAMessage() {
        assertTrue(isSilence(SpeechRecognizer.ERROR_NO_MATCH))
        assertTrue(isSilence(SpeechRecognizer.ERROR_SPEECH_TIMEOUT))
        assertFalse(isSilence(SpeechRecognizer.ERROR_NETWORK))
        assertFalse(isSilence(SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS))
    }
}
