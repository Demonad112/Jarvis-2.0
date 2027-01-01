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
import java.io.File
import java.nio.file.Files

class Tier2AndVoiceTest {
    private fun parse(json: String) = PhoneTools.parse(JSONObject(json))

    @Test fun piperCatalogUsesFiveCommercialSafeVoicesAndExcludesAlan() {
        assertEquals(5, PIPER_VOICE_IDS.size)
        assertEquals(5, PiperCatalog.specs.size)
        val expected = setOf(
            "en_GB-northern_english_male-medium",
            "en_GB-aru-medium",
            "en_GB-cori-medium",
            "en_GB-alba-medium",
            "en_US-joe-medium"
        )
        assertEquals(expected, PIPER_VOICE_IDS.toSet())
        assertEquals(expected, PiperCatalog.specs.keys)
        assertFalse(PIPER_VOICE_IDS.any { it.contains("alan", ignoreCase = true) })
        assertNull(PiperCatalog.specFor("en_GB-alan-medium"))
    }

    @Test fun floatSamplesResampleTo24kPcm16AndProduceRms() {
        val samples = FloatArray(2205) { i -> kotlin.math.sin(2.0 * Math.PI * 440.0 * i / 22050.0).toFloat() * 0.5f }
        val pcm = floatSamplesToPcm16(samples, 22050, PCM_SAMPLE_RATE)
        // 0.1s at 24 kHz mono 16-bit = 2400 samples = 4800 bytes
        assertEquals(4800, pcm.size)
        assertTrue(computePcm16Rms(pcm) > 0.4f)
        assertEquals(0, floatSamplesToPcm16(FloatArray(0), 22050).size)
    }

    @Test fun piperModelManagerDownloadsAtomicallyIntoFilesDir() = runBlocking {
        val tmpRoot = Files.createTempDirectory("jarvis-piper-test").toFile()
        try {
            val client = OkHttpClient.Builder().addInterceptor { chain ->
                val req = chain.request()
                val bytes = if (req.url.encodedPath.endsWith(".onnx.json")) {
                    """{"audio":{"sample_rate":22050}}""".toByteArray()
                } else {
                    byteArrayOf(0x01, 0x02, 0x03, 0x04)
                }
                Response.Builder().request(req).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                    .body(bytes.toResponseBody("application/octet-stream".toMediaType())).build()
            }.build()
            val mgr = PiperModelManager(tmpRoot, client)
            val id = "en_GB-northern_english_male-medium"
            assertFalse(mgr.isDownloaded(id))
            mgr.download(id)
            assertTrue(mgr.isDownloaded(id))
            assertTrue(id in mgr.downloadedVoices())
            assertTrue(mgr.delete(id))
            assertFalse(mgr.isDownloaded(id))
        } finally {
            tmpRoot.deleteRecursively()
        }
    }

    @Test fun elevenLabsClientStreamsPcm24kWithDefaultVoiceAndNoLanguageCode() = runBlocking {
        val expectedPcm = byteArrayOf(0x10, 0x20, 0x30, 0x40)
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val req = chain.request()
            assertEquals("api.elevenlabs.io", req.url.host)
            assertEquals("pcm_24000", req.url.queryParameter("output_format"))
            assertTrue(req.url.encodedPath.contains(ELEVENLABS_DEFAULT_VOICE))
            assertEquals("xi-test-key", req.header("xi-api-key"))
            val buf = Buffer()
            requireNotNull(req.body).writeTo(buf)
            val body = JSONObject(buf.readUtf8())
            assertEquals(ELEVENLABS_DEFAULT_MODEL, body.getString("model_id"))
            assertFalse(body.has("language_code"))
            Response.Builder().request(req).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body(expectedPcm.toResponseBody("application/octet-stream".toMediaType())).build()
        }.build()

        val pcm = ElevenLabsClient(client).synthesizePcm24k("xi-test-key", "Systems online.")
        assertArrayEquals(expectedPcm, pcm)
    }

    @Test fun homeAssistantClientValidatesUrlsAndCallsRestEndpoints() = runBlocking {
        assertTrue(isAllowedHomeAssistantUrl("https://ha.example.com"))
        assertTrue(isAllowedHomeAssistantUrl("http://192.168.1.50:8123"))
        assertTrue(isAllowedHomeAssistantUrl("http://homeassistant.local:8123"))
        assertFalse(isAllowedHomeAssistantUrl("http://example.com:8123"))

        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val req = chain.request()
            assertEquals("Bearer ha-token", req.header("Authorization"))
            val body = when {
                req.method == "GET" && req.url.encodedPath == "/api/states/light.office" ->
                    """{"entity_id":"light.office","state":"on","attributes":{"friendly_name":"Office Light"}}"""
                req.method == "POST" && req.url.encodedPath == "/api/services/light/turn_off" -> "[]"
                else -> fail("Unexpected request ${req.method} ${req.url}").let { "" }
            }
            Response.Builder().request(req).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body(body.toResponseBody("application/json".toMediaType())).build()
        }.build()

        val ha = HomeAssistantClient(client)
        val state = ha.getState("http://192.168.1.50:8123", "ha-token", "light.office")
        assertTrue(state.contains("Office Light"))
        assertTrue(state.contains("on"))

        val call = ha.callService("http://192.168.1.50:8123", "ha-token", "light", "turn_off", "light.office")
        assertTrue(call.contains("light.turn_off"))
    }

    @Test fun geminiReviewDocumentSendsMultimodalInlineData() = runBlocking {
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val req = chain.request()
            val buf = Buffer()
            requireNotNull(req.body).writeTo(buf)
            val body = JSONObject(buf.readUtf8())
            val parts = body.getJSONArray("contents").getJSONObject(0).getJSONArray("parts")
            assertEquals(2, parts.length())
            assertEquals("Summarize this PDF", parts.getJSONObject(0).getString("text"))
            assertEquals("application/pdf", parts.getJSONObject(1).getJSONObject("inlineData").getString("mimeType"))
            Response.Builder().request(req).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body("""{"candidates":[{"content":{"role":"model","parts":[{"text":"Key points summarized."}]}}]}"""
                    .toResponseBody("application/json".toMediaType())).build()
        }.build()

        val summary = Gemini(client).reviewDocument(
            "test-key",
            DEFAULT_MODEL,
            "application/pdf",
            "%PDF-1.4".toByteArray(),
            "Summarize this PDF"
        )
        assertEquals("Key points summarized.", summary)
    }

    @Test fun tier2ToolsEnforceAskFirstApprovalTiersAndStrictParsing() {
        val autoActions = listOf(
            parse("""{"name":"calendar_control","args":{"op":"read","days_ahead":5}}"""),
            parse("""{"name":"contacts_lookup","args":{"query":"Gordon"}}"""),
            parse("""{"name":"notification_reader","args":{"limit":5}}"""),
            parse("""{"name":"home_assistant","args":{"op":"states","entity_id":"light.office"}}"""),
            parse("""{"name":"obsidian_vault","args":{"op":"list"}}"""),
            parse("""{"name":"obsidian_vault","args":{"op":"read","note_name":"Daily.md"}}"""),
            parse("""{"name":"obsidian_vault","args":{"op":"search","query":"jarvis"}}"""),
            parse("""{"name":"document_review","args":{"prompt":"Extract action items"}}""")
        )
        autoActions.forEach { action ->
            assertNotNull(action)
            assertFalse("Expected auto-execute for $action", requireNotNull(action).requiresApproval)
        }

        val gatedActions = listOf(
            parse("""{"name":"calendar_control","args":{"op":"create","title":"Dentist","start_iso":"2027-02-01T14:00:00"}}"""),
            parse("""{"name":"home_assistant","args":{"op":"call_service","domain":"light","service":"turn_on","entity_id":"light.office"}}"""),
            parse("""{"name":"obsidian_vault","args":{"op":"append","note_name":"Inbox.md","content":"- Follow up"}}""")
        )
        gatedActions.forEach { action ->
            assertNotNull(action)
            assertTrue("Expected Ask-First approval for $action", requireNotNull(action).requiresApproval)
        }

        // Strict rejections
        assertNull(parse("""{"name":"calendar_control","args":{"op":"read","days_ahead":99}}"""))
        assertNull(parse("""{"name":"calendar_control","args":{"op":"create"}}"""))
        assertNull(parse("""{"name":"home_assistant","args":{"op":"call_service","domain":"BAD/DOMAIN","service":"turn_on"}}"""))
        assertNull(parse("""{"name":"obsidian_vault","args":{"op":"append","note_name":"Inbox.md"}}"""))
        assertNull(parse("""{"name":"document_review","args":{}}"""))
    }

    @Test fun restrictedSettingsHelperCoversAndroid13To15() {
        assertTrue(restrictedSettingsHelperHint(35).contains("Allow restricted settings"))
        assertTrue(restrictedSettingsHelperHint(31).contains("Notification Access"))
    }
}
