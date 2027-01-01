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
import java.io.File
import java.io.IOException
import java.nio.file.Files
import java.security.MessageDigest
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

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

    private val voiceId = "en_GB-northern_english_male-medium"
    private val modelBytes = byteArrayOf(0x01, 0x02, 0x03, 0x04)
    private val tokenBytes = "_ 0\n".toByteArray()
    private val speechFiles = listOf("phontab", "phonindex", "phondata", "intonations", "en_dict", "lang/en")

    private fun sha(bytes: ByteArray) =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    private fun zipOf(names: List<String>): ByteArray = ByteArrayOutputStream().also { out ->
        ZipOutputStream(out).use { zip ->
            names.forEach { zip.putNextEntry(ZipEntry(it)); zip.write(1); zip.closeEntry() }
        }
    }.toByteArray()

    private fun withPiper(
        modelSha: String = sha(modelBytes),
        test: suspend (PiperModelManager, File, MutableList<String>) -> Unit
    ) {
        val root = Files.createTempDirectory("jarvis-piper-test").toFile()
        val zip = zipOf(speechFiles.map { "espeak-ng-data/$it" })
        val requests = mutableListOf<String>()
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val name = chain.request().url.pathSegments.last().also(requests::add)
            val bytes = when (name) {
                "voice.onnx" -> modelBytes
                "tokens.txt" -> tokenBytes
                else -> zip
            }
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body(bytes.toResponseBody("application/octet-stream".toMediaType())).build()
        }.build()
        val spec = PiperModelSpec(
            voiceId, "Test", "CC0",
            PiperFile("https://example.com/voice.onnx", modelSha),
            PiperFile("https://example.com/tokens.txt", sha(tokenBytes))
        )
        val speechData = PiperFile("https://example.com/espeak-ng-data.zip", sha(zip))
        try {
            runBlocking { test(PiperModelManager(root, client, mapOf(voiceId to spec), speechData), root, requests) }
        } finally {
            root.deleteRecursively()
        }
    }

    @Test fun piperDownloadNeedsEveryPart() = withPiper { mgr, _, _ ->
        assertFalse(mgr.isDownloaded(voiceId))
        mgr.download(voiceId)
        assertEquals(setOf(voiceId), mgr.downloadedVoices())
        assertTrue(File(mgr.speechDataDir, "lang/en").isFile)

        listOf(mgr.onnxFile(voiceId), mgr.tokensFile(voiceId), File(mgr.speechDataDir, "phondata")).forEach { part ->
            val bytes = part.readBytes()
            assertTrue(part.delete())
            assertFalse("Still counted as downloaded without ${part.name}", mgr.isDownloaded(voiceId))
            part.writeBytes(bytes)
            assertTrue(mgr.isDownloaded(voiceId))
        }
        assertTrue(mgr.delete(voiceId))
        assertFalse(mgr.isDownloaded(voiceId))
    }

    @Test fun piperDownloadFetchesOnlyMissingOrDamagedFiles() = withPiper { mgr, root, requests ->
        mgr.download(voiceId)
        assertEquals(listOf("espeak-ng-data.zip", "tokens.txt", "voice.onnx"), requests)
        mgr.onnxFile(voiceId).writeBytes(byteArrayOf(9))
        mgr.download(voiceId)
        assertEquals("voice.onnx", requests.drop(3).single())
        assertArrayEquals(modelBytes, mgr.onnxFile(voiceId).readBytes())
        assertTrue(root.walk().none { it.name.endsWith(".part") || it.name.endsWith(".zip") })
    }

    @Test fun piperDownloadRefusesAWrongChecksum() = withPiper(modelSha = "0".repeat(64)) { mgr, root, _ ->
        val error = runCatching { mgr.download(voiceId) }.exceptionOrNull()
        assertTrue(error is ProviderError)
        assertTrue(requireNotNull(error?.message).contains("checksum"))
        assertFalse(mgr.isDownloaded(voiceId))
        assertFalse(mgr.onnxFile(voiceId).exists())
        assertTrue(root.walk().none { it.name.endsWith(".part") })
    }

    @Test fun oldRawPiperVoiceDoesNotCountAndIsDeleted() = withPiper { mgr, root, _ ->
        val old = File(root, "piper_models/$voiceId").apply { mkdirs() }
        File(old, "$voiceId.onnx").writeBytes(modelBytes)
        File(old, "$voiceId.onnx.json").writeText("{}")
        assertFalse(mgr.isDownloaded(voiceId))
        assertTrue(mgr.deleteOldModels())
        assertFalse(File(root, "piper_models").exists())
    }

    @Test fun unzipRefusesPathsOutsideTheTarget() {
        val root = Files.createTempDirectory("jarvis-unzip-test").toFile()
        try {
            listOf("../outside", "../target-other/file").forEach { name ->
                assertTrue(name, runCatching {
                    unzip(zipOf(listOf(name)).inputStream(), File(root, "target"))
                }.exceptionOrNull() is IOException)
            }
            assertEquals(emptyList<File>(), root.walk().filter(File::isFile).toList())
        } finally {
            root.deleteRecursively()
        }
    }

    @Test fun spokenTextEndsEachLineAndDropsMarks() {
        assertEquals(
            "Here is the list.\nMilk.\nBread and 2*3 eggs.\nAnything else?",
            toSpokenText("## Here is the list:\n\n- **Milk**\n* *Bread* and 2*3 `eggs`\n---\nAnything else?")
        )
        assertEquals("", toSpokenText("👍\n..."))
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
