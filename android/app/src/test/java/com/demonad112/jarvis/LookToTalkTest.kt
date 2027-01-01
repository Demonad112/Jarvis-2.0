package com.demonad112.jarvis

import org.junit.Assert.*
import org.junit.Test

class LookToTalkTest {
    private fun watches(
        switchedOn: Boolean = true, cameraAllowed: Boolean = true, canListen: Boolean = true, inFront: Boolean = true,
        listening: Boolean = false, thinking: Boolean = false, speaking: Boolean = false,
        callRinging: Boolean = false
    ) = shouldWatchForLook(
        switchedOn, cameraAllowed, canListen, inFront, listening, thinking, speaking, callRinging
    )

    @Test fun cameraRunsOnlyWhenNothingStandsInTheWay() {
        assertTrue(watches())
        assertFalse("switched off", watches(switchedOn = false))
        assertFalse("camera not allowed", watches(cameraAllowed = false))
        assertFalse("nothing to listen with", watches(canListen = false))
        assertFalse("app not in front", watches(inFront = false))
        assertFalse("listening", watches(listening = true))
        assertFalse("thinking", watches(thinking = true))
        assertFalse("speaking", watches(speaking = true))
        assertFalse("a call rings", watches(callRinging = true))
    }

    @Test fun onlyANearbyHeadPointingAtThePhoneCounts() {
        assertTrue(facesPhone(SeenFace(yaw = 0f, pitch = 0f, size = 0.4f)))
        assertTrue(facesPhone(SeenFace(yaw = -15f, pitch = 20f, size = 0.2f)))
        assertFalse("turned left", facesPhone(SeenFace(yaw = -35f, pitch = 0f, size = 0.4f)))
        assertFalse("turned right", facesPhone(SeenFace(yaw = 35f, pitch = 0f, size = 0.4f)))
        assertFalse("looking down", facesPhone(SeenFace(yaw = 0f, pitch = -40f, size = 0.4f)))
        assertFalse("across the room", facesPhone(SeenFace(yaw = 0f, pitch = 0f, size = 0.08f)))
    }

    /** Feeds one picture every 200 ms and returns the times at which listening would start. */
    private class Feed {
        private val tracker = LookTracker()
        private var now = 0L
        val starts = mutableListOf<Long>()
        fun show(facing: Boolean, pictures: Int) = repeat(pictures) {
            if (tracker.seen(facing, now)) starts += now
            now += 200
        }
    }

    @Test fun aSecondOfLookingStartsListeningOnce() {
        val feed = Feed()
        feed.show(facing = false, pictures = 10) // 0 to 1800 ms
        feed.show(facing = true, pictures = 50)
        assertEquals(listOf(3000L), feed.starts)
    }

    @Test fun someoneWhoNeverLookedAwayDoesNotStartIt() {
        val feed = Feed()
        feed.show(facing = true, pictures = 50)
        feed.show(facing = false, pictures = 2) // a blink
        feed.show(facing = true, pictures = 50)
        assertEquals(emptyList<Long>(), feed.starts)
    }

    @Test fun aGlanceDoesNotStartItAndABlinkDoesNotStopIt() {
        val glance = Feed()
        glance.show(facing = false, pictures = 10)
        repeat(5) {
            glance.show(facing = true, pictures = 4)
            glance.show(facing = false, pictures = 4)
        }
        assertEquals(emptyList<Long>(), glance.starts)

        val blink = Feed()
        blink.show(facing = false, pictures = 10) // 0 to 1800 ms
        blink.show(facing = true, pictures = 3)
        blink.show(facing = false, pictures = 1)
        blink.show(facing = true, pictures = 10)
        assertEquals(listOf(3000L), blink.starts)
    }

    @Test fun lookingAwayAndBackStartsItAgain() {
        val feed = Feed()
        repeat(2) {
            feed.show(facing = false, pictures = 10)
            feed.show(facing = true, pictures = 10)
        }
        assertEquals(2, feed.starts.size)
    }

    @Test fun timeWithoutPicturesIsNotLooking() {
        val tracker = LookTracker()
        tracker.seen(false, 0)
        tracker.seen(false, 1000)
        assertFalse(tracker.seen(true, 1200))
        assertFalse(tracker.seen(true, 9000))
        assertFalse(tracker.seen(true, 9400))
        assertFalse(tracker.seen(true, 9800))
        assertTrue(tracker.seen(true, 10_000))
    }

    @Test fun theSwitchSaysCameraOnOnlyWhileItRuns() {
        fun status(on: Boolean = true, camera: Boolean = true, mic: Boolean = true, broken: Boolean = false, watching: Boolean = true) =
            lookStatus(on, camera, mic, broken, watching)
        assertEquals(LookStatus.CameraOn, status())
        assertEquals(LookStatus.Off, status(on = false, watching = false))
        assertEquals(LookStatus.Off, status(on = false, camera = false, mic = false, broken = true, watching = false))
        assertEquals(LookStatus.NeedsCamera, status(camera = false, watching = false))
        assertEquals(LookStatus.NeedsMicrophone, status(mic = false, watching = false))
        assertEquals(LookStatus.Paused, status(watching = false))
        assertEquals(LookStatus.Unavailable, status(broken = true))
    }
}
