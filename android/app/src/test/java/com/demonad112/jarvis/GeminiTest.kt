package com.demonad112.jarvis

import kotlinx.coroutines.runBlocking
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.asResponseBody
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import okio.Source
import okio.Timeout
import okio.buffer
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.io.IOException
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

    /** Gemini's answer to one streamed request, [size] bytes per network read. [dropped] ends it with an error. */
    private fun stream(body: String, size: Long = 1, dropped: Boolean = false, tools: Boolean = true,
        code: Int = 200, written: MutableList<String> = mutableListOf()): JSONObject = runBlocking {
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            assertEquals("/v1beta/models/$DEFAULT_MODEL:streamGenerateContent", request.url.encodedPath)
            assertEquals("the key belongs in the header only", "alt=sse", request.url.query)
            assertEquals("test-key-for-fixture", request.header("x-goog-api-key"))
            val left = Buffer().writeUtf8(body)
            val network = object : Source {
                override fun read(sink: Buffer, byteCount: Long): Long {
                    if (left.exhausted() && dropped) throw IOException("connection reset")
                    return left.read(sink, minOf(byteCount, size))
                }
                override fun timeout() = Timeout.NONE
                override fun close() = Unit
            }
            Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(code).message("-")
                .body(network.buffer().asResponseBody("text/event-stream".toMediaType())).build()
        }.build()
        Gemini(client).stream("test-key-for-fixture", DEFAULT_MODEL, "You are JARVIS.",
            listOf(message("user", "Hi")), tools) { written += it }
    }

    private fun event(parts: String, finish: String? = null) = "data: {\"candidates\":[{\"content\":{\"role\":\"model\"," +
        "\"parts\":[$parts]}${finish?.let { ",\"finishReason\":\"$it\"" }.orEmpty()}}]}\r\n\r\n"

    private fun broken(body: String, dropped: Boolean = false, written: MutableList<String> = mutableListOf()) =
        assertThrows(body, InterruptedReply::class.java) { stream(body, dropped = dropped, written = written) }

    @Test fun chunksSplitAnywhereJoinIntoOneReply() {
        val body = event("""{"text":"Gr\u00fc\u00dfe "}""") + event("""{"text":"aus Zürich ☀️, wie"}""") +
            ": a comment\r\n\r\n" + event("""{"text":"thinking","thought":true}""") +
            event("""{"text":" geht's?"}""") + event("""{"text":"","thoughtSignature":"fixture-signature"}""", "STOP")
        for (size in listOf(1L, 7L, 8192L)) {
            val written = mutableListOf<String>()
            val reply = stream(body, size, written = written)
            assertEquals("Grüße aus Zürich ☀️, wie geht's?", visibleText(reply))
            assertEquals(listOf("Grüße ", "Grüße aus Zürich ☀️, wie", "Grüße aus Zürich ☀️, wie geht's?"), written)
            assertEquals("fixture-signature", parts(reply).last().getString("thoughtSignature"))
        }
    }

    @Test fun streamedCallsAreHandedOverWholeAndUnchanged() {
        val written = mutableListOf<String>()
        val reply = stream(
            event("""{"text":"One moment."}""") +
                event("""{"functionCall":{"name":"battery_status","args":{},"id":"call-1"},"thoughtSignature":"fixture-signature"}""") +
                event("""{"functionCall":{"name":"web_search","args":{"query":"ice"},"id":"call-2"}}""", "STOP"),
            written = written
        )
        val (words, first, second) = parts(reply)
        assertEquals("One moment.", words.getString("text"))
        assertEquals("fixture-signature", first.getString("thoughtSignature"))
        assertEquals("call-1", first.getJSONObject("functionCall").getString("id"))
        assertFalse(second.has("thoughtSignature"))
        assertEquals(Action.Battery, PhoneTools.parse(first.getJSONObject("functionCall")))
        assertEquals(Action.WebSearch("ice"), PhoneTools.parse(second.getJSONObject("functionCall")))
        assertEquals(listOf("One moment."), written)
    }

    @Test fun aCallThatIsNotCertainToBeWholeIsNeverHandedOver() {
        val call = """{"functionCall":{"name":"battery_status","args":{}}}"""
        broken(event(call))
        broken(event(call), dropped = true)
        broken(event(call) + event(call).dropLast(12))
        broken(event(call, "MAX_TOKENS"))
        broken(event("""{"text":"Hm."}""", "MALFORMED_FUNCTION_CALL"))
        broken(event("""{"functionCall":{"name":"battery_status","willContinue":true}}""", "STOP"))
        broken(event("""{"functionCall":{"name":"battery_status","partialArgs":[{"jsonPath":"$.a"}]}}""", "STOP"))
        broken(event("""{"functionCall":{"name":"battery_status","args":"{\"a\":"}}""", "STOP"))
        broken(event("""{"functionCall":{"args":{}}}""", "STOP"))
        // One broken call also holds back the whole ones beside it.
        broken(event(call) + event("""{"functionCall":{"name":"web_search","args":[]}}""", "STOP"))
    }

    @Test fun aReplyThatBreaksOffTellsWhatItHad() {
        val half = event("""{"text":"The capital of "}""")
        assertEquals("The capital of ", broken(half, dropped = true).written)
        assertEquals(CONNECTION_LOST, broken(half).message)
        assertEquals("The capital of France", broken(half + event("""{"text":"France"}""", "SAFETY")).written)
        val failed = broken("$half" + "data: {\"error\":{\"code\":503,\"message\":\"overloaded\"}}\n\n")
        assertEquals("The capital of ", failed.written)
        assertEquals(errorFor(503), failed.message)
    }

    @Test fun aConnectionLostBeforeTheReplyBeganCountsAsUnreachable() {
        assertThrows(UnreachableError::class.java) { stream("", dropped = true) }
        assertThrows(UnreachableError::class.java) { stream("data: {\"candi", dropped = true) }
    }

    @Test fun aConnectionLostAfterTheEndLosesNothing() {
        assertEquals("Paris.", visibleText(stream(event("""{"text":"Paris."}""", "STOP"), dropped = true)))
    }

    @Test fun aReplyAtItsLengthLimitSaysSo() {
        val text = visibleText(stream(event("""{"text":"A long story"}""", "MAX_TOKENS")))
        assertTrue(text, text.startsWith("A long story") && text.endsWith(CUT_OFF_NOTE))
    }

    @Test fun refusalsOfAStreamAreShownAsBefore() {
        fun refused(body: String, code: Int = 200) =
            assertThrows(ProviderError::class.java) { stream(body, code = code) }.also { assertFalse(it is InterruptedReply) }
        assertEquals(errorFor(429), refused("{}", code = 429).message)
        refused("data: {\"promptFeedback\":{\"blockReason\":\"SAFETY\"}}\n\n")
        refused("")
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
