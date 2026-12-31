package com.demonad112.jarvis

import kotlinx.coroutines.runBlocking
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.util.Base64

class GeminiTest {
    @Test fun firstTurnSendsKeyOnlyInHeaderAndRetainsToolMetadata() = runBlocking {
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            assertEquals("generativelanguage.googleapis.com", request.url.host)
            assertEquals("https", request.url.scheme)
            assertNull(request.url.query)
            assertEquals("test-key-for-fixture", request.header("x-goog-api-key"))
            val buffer = Buffer()
            requireNotNull(request.body).writeTo(buffer)
            val text = buffer.readUtf8()
            assertFalse(text.contains("test-key-for-fixture"))
            assertEquals(1, JSONObject(text).getJSONArray("tools").length())
            Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body("""{"candidates":[{"content":{"role":"model","parts":[{"functionCall":{"name":"battery_status","id":"fixture-123"},"thoughtSignature":"fixture-signature"}]}}]}"""
                    .toResponseBody("application/json".toMediaType())).build()
        }.build()
        val reply = Gemini(client).reply("test-key-for-fixture", DEFAULT_MODEL, "You are JARVIS.",
            listOf(message("user", "Battery?")), true)
        val part = parts(reply).single()
        assertEquals("fixture-signature", part.getString("thoughtSignature"))
        assertEquals(Action.Battery, PhoneTools.parse(part.getJSONObject("functionCall")))
    }

    @Test fun webSearchUsesGoogleSearchGroundingAndExtractsSources() = runBlocking {
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            assertEquals("generativelanguage.googleapis.com", request.url.host)
            assertEquals("test-key-for-fixture", request.header("x-goog-api-key"))
            val buffer = Buffer()
            requireNotNull(request.body).writeTo(buffer)
            val body = JSONObject(buffer.readUtf8())
            val tools = body.getJSONArray("tools")
            assertEquals(1, tools.length())
            assertTrue(tools.getJSONObject(0).has("google_search"))
            Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body(
                    """{"candidates":[{"content":{"role":"model","parts":[{"text":"Calgary Stampede starts July 3."}]},"groundingMetadata":{"groundingChunks":[{"web":{"uri":"https://example.com/stampede","title":"Calgary Stampede"}}]}}]}"""
                        .toResponseBody("application/json".toMediaType())
                ).build()
        }.build()

        val result = Gemini(client).webSearch("test-key-for-fixture", DEFAULT_MODEL, "Calgary Stampede dates")
        assertTrue(result.contains("Calgary Stampede starts July 3."))
        assertTrue(result.contains("Calgary Stampede (https://example.com/stampede)"))
    }

    @Test fun synthesizeSpeechSendsPrebuiltVoiceAndStripsWavHeaderAndTrailingMetadata() = runBlocking {
        val expectedPcm = byteArrayOf(0x00, 0x10, 0x00, 0x20, 0x00, 0x30, 0x00, 0x40)
        val wavWithTrailingJunk = ByteArrayOutputStream().apply {
            write("RIFF".toByteArray())
            write(byteArrayOf(40, 0, 0, 0))
            write("WAVE".toByteArray())
            write("fmt ".toByteArray())
            write(byteArrayOf(16, 0, 0, 0))
            write(ByteArray(16))
            write("data".toByteArray())
            write(byteArrayOf(expectedPcm.size.toByte(), 0, 0, 0))
            write(expectedPcm)
            // Trailing metadata chunk that can cause a static burst if played raw
            write("LIST".toByteArray())
            write(byteArrayOf(4, 0, 0, 0))
            write(byteArrayOf(0x7F, 0x7F, 0x7F, 0x7F))
        }.toByteArray()
        val encoded = Base64.getEncoder().encodeToString(wavWithTrailingJunk)

        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            assertEquals("generativelanguage.googleapis.com", request.url.host)
            assertTrue(request.url.encodedPath.contains(DEFAULT_TTS_MODEL))
            assertEquals("test-key-for-fixture", request.header("x-goog-api-key"))
            val buffer = Buffer()
            requireNotNull(request.body).writeTo(buffer)
            val body = JSONObject(buffer.readUtf8())
            val voiceName = body.getJSONObject("generationConfig")
                .getJSONObject("speechConfig")
                .getJSONObject("voiceConfig")
                .getJSONObject("prebuiltVoiceConfig")
                .getString("voiceName")
            assertEquals("Charon", voiceName)
            Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body("""{"candidates":[{"content":{"role":"model","parts":[{"inlineData":{"mimeType":"audio/wav","data":"$encoded"}}]}}]}"""
                    .toResponseBody("application/json".toMediaType())).build()
        }.build()

        val pcm = Gemini(client).synthesizeSpeech("test-key-for-fixture", "All systems online.", "Charon")
        assertArrayEquals(expectedPcm, pcm)
    }

    @Test fun voiceCatalogAndRmsHelpersMatchContract() {
        assertEquals(30, GEMINI_VOICES.size)
        assertEquals(30, GEMINI_VOICES.toSet().size)
        assertEquals("Charon", DEFAULT_GEMINI_VOICE)
        assertTrue(VoicePreset.entries.all { it.geminiVoice in GEMINI_VOICES })
        assertEquals(0f, computePcm16Rms(ByteArray(16)), 0.0001f)
        val loud = byteArrayOf(0x00, 0x40, 0x00, 0x40, 0x00, 0x40, 0x00, 0x40)
        assertTrue(computePcm16Rms(loud) > 0.5f)
        val raw = byteArrayOf(1, 2, 3, 4)
        assertArrayEquals(raw, extractPcm16FromAudio(raw))
    }

    @Test fun resolveLiveAmplitudePrefersLiveMeteringAboveThreshold() {
        assertEquals(0.45f, resolveLiveAmplitude(0.45f, 0.72f), 0.0001f)
        assertEquals(1.0f, resolveLiveAmplitude(1.5f, 0.72f), 0.0001f)
        assertEquals(0.72f, resolveLiveAmplitude(0.02f, 0.72f), 0.0001f)
        assertEquals(0.72f, resolveLiveAmplitude(0f, 0.72f), 0.0001f)
        assertEquals(0.72f, resolveLiveAmplitude(Float.NaN, 0.72f), 0.0001f)
    }
}
