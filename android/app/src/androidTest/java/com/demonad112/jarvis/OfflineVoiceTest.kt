package com.demonad112.jarvis

import android.Manifest
import android.os.SystemClock
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.runBlocking
import org.junit.AfterClass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.BeforeClass
import org.junit.Test
import org.junit.runner.RunWith
import java.io.ByteArrayOutputStream
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference
import kotlin.math.min

/** Run by voice_check.sh, which copies what this leaves in files/voice-check. */
@RunWith(AndroidJUnit4::class)
class OfflineVoiceTest {
    @Test fun piperSpeaksASentence() {
        val sound = ByteArrayOutputStream()
        engine.release() // So that the time below includes loading.
        val started = SystemClock.elapsedRealtime()
        engine.generate("All systems online", VOICE) { sound.write(it); true }
        note("one sentence made, loading the voice included: ${SystemClock.elapsedRealtime() - started} ms")

        val pcm = sound.toByteArray()
        File(output, "offline-voice-sample.wav").writeBytes(wav(pcm))
        assertTrue("Only ${pcm.size} bytes", pcm.size > PCM_SAMPLE_RATE) // half a second of 16-bit sound
        assertTrue("Silent", computePcm16Rms(pcm) > 0.1f)
    }

    @Test fun firstSentencePlaysBeforeTheRestIsMadeAndStopEndsBoth() {
        val sentences = 12
        val text = (1..sentences).joinToString(" ") { "This is sentence number $it of a rather long reply." }
        engine.generate("Ready.", VOICE) { true } // So that the time below is without loading.

        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val made = AtomicInteger()
        val finished = AtomicInteger()
        val failure = AtomicReference<String>()
        lateinit var session: VoiceSession
        var started = 0L
        instrumentation.runOnMainSync {
            session = VoiceSession(instrumentation.targetContext) { failure.set(it) }
            val token = session.markSynthesisStarting()
            started = SystemClock.elapsedRealtime()
            session.speakPieces(token, { emit ->
                engine.generate(text, VOICE) { made.incrementAndGet(); emit(it) }
                finished.incrementAndGet()
            }) { reason, _ -> failure.set(reason) }
        }
        try {
            waitFor("sound") { session.speaking }
            val madeAtFirstSound = made.get()
            note("first sound of a $sentences sentence reply, voice loaded: " +
                "${SystemClock.elapsedRealtime() - started} ms, $madeAtFirstSound made by then")
            assertTrue("All $madeAtFirstSound were made first", madeAtFirstSound < sentences)
            waitFor("a level for the orb") { session.amplitude > 0f }

            instrumentation.runOnMainSync { session.stopPlayback() }
            assertFalse(session.speaking)
            assertFalse(session.playbackPending)
            waitFor("the voice to stop making speech") { finished.get() == 1 }
            assertTrue("Stop did not end making: ${made.get()} made", made.get() < sentences)
            assertNull(failure.get())
        } finally {
            instrumentation.runOnMainSync { session.close() }
        }
    }

    @Test fun heyJarvisIsHeardAndOrdinarySpeechIsNot() {
        val spotter = WakeSpotter(InstrumentationRegistry.getInstrumentation().targetContext.assets)
        try {
            for (sentence in listOf(
                "What is the weather like in Calgary tomorrow?",
                "Please put the chairs back in the garage after dinner."
            )) assertEquals(sentence, 0, timesHeard(spotter, sentence))
            assertEquals(1, timesHeard(spotter, "Hey Jarvis"))
            spotter.restart()
            // About as soft as speech at arm's length from a phone.
            assertEquals("Soft speech", 1, timesHeard(spotter, "Hey Jarvis", volume = 0.05f))
        } finally {
            spotter.release()
        }
    }

    /** The emulator has no real microphone, so this only shows that opening and freeing it is safe. */
    @Test fun wakeWordLetsGoOfTheMicrophoneAtOnce() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        instrumentation.uiAutomation.grantRuntimePermission(context.packageName, Manifest.permission.RECORD_AUDIO)
        val heard = AtomicInteger()
        val failure = AtomicReference<String>()
        lateinit var wake: WakeWord
        instrumentation.runOnMainSync { wake = WakeWord(context, { heard.incrementAndGet() }, { failure.set(it) }) }
        repeat(3) {
            instrumentation.runOnMainSync { wake.start() }
            Thread.sleep(1500)
            instrumentation.runOnMainSync {
                val started = SystemClock.elapsedRealtime()
                wake.stop()
                val took = SystemClock.elapsedRealtime() - started
                assertTrue("Stopping took $took ms", took < 1000)
            }
        }
        instrumentation.runOnMainSync { wake.close() }
        assertNull(failure.get())
        assertEquals(0, heard.get())
    }

    /** Speaks with the offline voice straight into the spotter, followed by a second of silence. */
    private fun timesHeard(spotter: WakeSpotter, sentence: String, volume: Float = 1f): Int {
        val sound = ByteArrayOutputStream()
        engine.generate(sentence, VOICE) { sound.write(it); true }
        val pcm = ByteBuffer.wrap(sound.toByteArray()).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
        val samples = FloatArray(pcm.remaining() + PCM_SAMPLE_RATE)
        for (i in 0 until pcm.remaining()) samples[i] = pcm.get(i) / 32768f * volume
        val piece = PCM_SAMPLE_RATE / 10
        return (samples.indices step piece).count {
            spotter.heard(samples.copyOfRange(it, min(it + piece, samples.size)), PCM_SAMPLE_RATE)
        }
    }

    private fun waitFor(what: String, condition: () -> Boolean) {
        val end = SystemClock.elapsedRealtime() + 30_000
        while (!condition()) {
            assertTrue("No $what after 30 seconds", SystemClock.elapsedRealtime() < end)
            Thread.sleep(10)
        }
    }

    private fun wav(pcm: ByteArray): ByteArray = ByteBuffer.allocate(44 + pcm.size).order(ByteOrder.LITTLE_ENDIAN)
        .put("RIFF".toByteArray()).putInt(36 + pcm.size).put("WAVEfmt ".toByteArray())
        .putInt(16).putShort(1).putShort(1).putInt(PCM_SAMPLE_RATE).putInt(PCM_SAMPLE_RATE * 2)
        .putShort(2).putShort(16).put("data".toByteArray()).putInt(pcm.size).put(pcm).array()

    companion object {
        private const val VOICE = "en_US-joe-medium"
        private lateinit var output: File
        private lateinit var engine: SherpaOnnxEngine

        private fun note(line: String) = File(output, "offline-voice-times.txt").appendText("$line\n")

        @BeforeClass @JvmStatic fun downloadVoice() {
            val files = InstrumentationRegistry.getInstrumentation().targetContext.filesDir
            output = File(files, "voice-check").apply { deleteRecursively(); mkdirs() }
            val models = PiperModelManager(files)
            runBlocking { models.download(VOICE) }
            assertTrue(models.isDownloaded(VOICE))
            engine = SherpaOnnxEngine(models)
        }

        @AfterClass @JvmStatic fun release() {
            if (::engine.isInitialized) engine.release()
        }
    }
}
