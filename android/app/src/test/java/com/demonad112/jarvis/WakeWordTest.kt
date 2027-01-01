package com.demonad112.jarvis

import org.junit.Assert.*
import org.junit.Test
import kotlin.math.abs

class WakeWordTest {
    private fun listens(
        switchedOn: Boolean = true, micAllowed: Boolean = true, inFront: Boolean = true, onHud: Boolean = true,
        listening: Boolean = false, thinking: Boolean = false, speaking: Boolean = false
    ) = shouldListenForWakeWord(switchedOn, micAllowed, inFront, onHud, listening, thinking, speaking)

    @Test fun listensOnlyWhenNothingStandsInTheWay() {
        assertTrue(listens())
        assertFalse("switched off", listens(switchedOn = false))
        assertFalse("microphone not allowed", listens(micAllowed = false))
        assertFalse("app not in front", listens(inFront = false))
        assertFalse("another screen", listens(onHud = false))
        assertFalse("listening", listens(listening = true))
        assertFalse("thinking", listens(thinking = true))
        assertFalse("speaking", listens(speaking = true))
    }

    @Test fun quietSpeechIsRaisedAndSilenceStaysSilent() {
        val boost = LevelBoost()
        val silence = FloatArray(1600)
        boost.apply(silence)
        assertTrue(silence.all { it == 0f })

        val quiet = FloatArray(1600) { if (it % 2 == 0) 0.05f else -0.05f }
        boost.apply(quiet)
        assertEquals(0.5f, quiet.maxOf { abs(it) }, 0.001f)

        val hiss = FloatArray(1600) { 0.001f }
        LevelBoost().apply(hiss)
        assertEquals("at most 30 times louder", 0.03f, hiss.max(), 0.0001f)
    }

    @Test fun loudSpeechIsNotFollowedByAJumpInLevel() {
        val boost = LevelBoost()
        boost.apply(FloatArray(1600) { 1f })
        val next = FloatArray(1600) { 0.1f }
        boost.apply(next)
        assertTrue(next.max() < 0.06f)
    }
}
