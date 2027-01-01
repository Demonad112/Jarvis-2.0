package com.demonad112.jarvis

import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class ReplySpeechTest {
    private val asked = mutableListOf<String>()
    private val piper = Speech.InPieces {}

    private fun voices(piperDownloaded: Boolean, gemini: Boolean = false, elevenLabs: Boolean = false) = VoiceSources(
        gemini = { asked += "gemini"; if (gemini) byteArrayOf(1) else null },
        elevenLabs = { asked += "elevenlabs"; if (elevenLabs) byteArrayOf(2) else null },
        piper = { piper },
        piperDownloaded = { piperDownloaded }
    )

    private fun make(engine: VoiceEngineMode, local: Boolean, androidVoice: Boolean, voices: VoiceSources) =
        runBlocking { makeSpeech(engine, local, androidVoice, voices) }

    @Test fun aLocalReplyNeverAsksACloudVoice() {
        for (engine in VoiceEngineMode.entries) for (downloaded in listOf(true, false)) for (android in listOf(true, false)) {
            make(engine, local = true, android, voices(downloaded, gemini = true, elevenLabs = true))
            assertTrue("$engine may use Android's voice", usesAndroidVoice(engine, local = true))
        }
        assertTrue("asked $asked", asked.isEmpty())
    }

    @Test fun aLocalReplyUsesPiperElseAndroidsVoice() {
        assertSame(piper, make(VoiceEngineMode.Auto, local = true, androidVoice = true, voices(piperDownloaded = true)))
        assertNull(make(VoiceEngineMode.Auto, local = true, androidVoice = true, voices(piperDownloaded = false)))
        assertNull("Android's voice was chosen",
            make(VoiceEngineMode.Offline, local = true, androidVoice = true, voices(piperDownloaded = true)))
        assertSame("but it is not installed", piper,
            make(VoiceEngineMode.Offline, local = true, androidVoice = false, voices(piperDownloaded = true)))
        assertNull("chosen, but not downloaded",
            make(VoiceEngineMode.SherpaOffline, local = true, androidVoice = true, voices(piperDownloaded = false)))
    }

    @Test fun otherRepliesUseTheChosenEngineAsBefore() {
        val first = make(VoiceEngineMode.Auto, local = false, androidVoice = true, voices(true, gemini = true))
        assertTrue(first is Speech.Complete)
        assertEquals(listOf("gemini"), asked)
        assertSame(piper, make(VoiceEngineMode.Auto, local = false, androidVoice = true, voices(piperDownloaded = true)))
        assertEquals(listOf("gemini", "gemini", "elevenlabs"), asked)
        assertNull(make(VoiceEngineMode.Offline, local = false, androidVoice = true, voices(piperDownloaded = true)))
        assertFalse(usesAndroidVoice(VoiceEngineMode.Gemini, local = false))
        assertTrue(usesAndroidVoice(VoiceEngineMode.Auto, local = false))
    }
}
