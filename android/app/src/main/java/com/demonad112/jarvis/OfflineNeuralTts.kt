package com.demonad112.jarvis

import android.util.Log
import com.k2fsa.sherpa.onnx.OfflineTts
import com.k2fsa.sherpa.onnx.OfflineTtsConfig
import com.k2fsa.sherpa.onnx.OfflineTtsModelConfig
import com.k2fsa.sherpa.onnx.OfflineTtsVitsModelConfig
import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.Call
import okhttp3.Callback
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.security.DigestInputStream
import java.security.MessageDigest
import java.util.concurrent.TimeUnit
import java.util.zip.ZipInputStream
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

internal data class PiperFile(val url: String, val sha256: String)

internal data class PiperModelSpec(
    val voiceId: String,
    val label: String,
    val license: String,
    val model: PiperFile,
    val tokens: PiperFile
)

/**
 * Piper voices converted for sherpa-onnx. The original rhasspy files lack the metadata the
 * library needs, and it ends the whole process when it is given one: never load those.
 */
internal object PiperCatalog {
    private fun spec(voiceId: String, label: String, license: String, model: String, tokens: String): PiperModelSpec {
        val base = "https://huggingface.co/csukuangfj/vits-piper-$voiceId/resolve/main"
        return PiperModelSpec(
            voiceId, label, license,
            PiperFile("$base/$voiceId.onnx", model),
            PiperFile("$base/tokens.txt", tokens)
        )
    }

    // Commercial-safe Piper VITS medium voices (skip Kokoro on mobile due to ARM64 RTF 1.57-2.62;
    // never include en_GB-alan whose license changed to All Rights Reserved Dec 1, 2026).
    val specs: Map<String, PiperModelSpec> = listOf(
        spec(
            "en_GB-northern_english_male-medium", "Northern English Male (en-GB)", "CC-BY-SA 4.0",
            model = "d23e7891af7062eb188283dba94866e25ffd5b01a0d9fb9a23c71a39b75b2308",
            tokens = "2619c1a9de1bcf928162f40c583caf39368cfd6b2340c7bcad51dc634411ec36"
        ),
        spec(
            "en_GB-aru-medium", "Aru (en-GB)", "CC BY 4.0",
            model = "809f360a8248600dafb53867c63008f51acaf7dd36009fcec65ec19c47188c25",
            tokens = "87c8ef66eae5473ed0cc0366b3964c736ca6c5f676c979522ea31234e47430b9"
        ),
        spec(
            "en_GB-cori-medium", "Cori (en-GB)", "CC BY 4.0",
            model = "8b0d3cdd77f2878e0aa2048103eabb4d01b334783f99629f042bcf703aeba487",
            tokens = "ef3a7e4a8d1af0c9d4dc45aaae1a6242ebe24a7ed6f3d025a49eb29682784c6d"
        ),
        spec(
            "en_GB-alba-medium", "Alba (en-GB)", "CC BY 4.0",
            model = "c904d007a8047ab13628b021351b983d0a2627c0d7a81c64a6fe9ad661adb1cf",
            tokens = "87c8ef66eae5473ed0cc0366b3964c736ca6c5f676c979522ea31234e47430b9"
        ),
        spec(
            "en_US-joe-medium", "Joe (en-US)", "CC0",
            model = "c9dc0dd883bd662937e8986af97efb25636c557469bde904dc4fcc9344cd2918",
            tokens = "da19d3f9a439574f66c072baafced1d1c79f42d8c5981619ea9274a7ab0dbba5"
        )
    ).associateBy(PiperModelSpec::voiceId)

    // Pronunciation data shared by all voices: a zip holding one espeak-ng-data folder.
    val speechData = PiperFile(
        "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/espeak-ng-data.zip",
        "bc4525eafe31b4e3f5e43aea495f3169e97dd2544f1bbfe95514ce8a61baee39"
    )

    fun specFor(voiceId: String): PiperModelSpec? = specs[voiceId]
}

internal class PiperModelManager(
    private val rootDir: File,
    // No limit on a whole download, which can take long on a slow connection. Only waiting is limited.
    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(30, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .build(),
    private val specs: Map<String, PiperModelSpec> = PiperCatalog.specs,
    private val speechData: PiperFile = PiperCatalog.speechData
) {
    private val modelsRoot = File(rootDir, "piper_voices")

    val speechDataDir = File(modelsRoot, SPEECH_DATA)

    fun modelDir(voiceId: String): File = File(modelsRoot, voiceId)

    fun onnxFile(voiceId: String): File = File(modelDir(voiceId), "$voiceId.onnx")

    fun tokensFile(voiceId: String): File = File(modelDir(voiceId), "tokens.txt")

    /** Files get their final name only after their checksum matched, so being there is enough. */
    fun isDownloaded(voiceId: String): Boolean =
        onnxFile(voiceId).hasContent() && tokensFile(voiceId).hasContent() && hasSpeechData()

    fun downloadedVoices(): Set<String> = specs.keys.filter(::isDownloaded).toSet()

    private fun hasSpeechData() = SPEECH_DATA_FILES.all { File(speechDataDir, it).hasContent() }

    private fun File.hasContent() = isFile && length() > 0L

    /** Fetches what is missing or damaged. */
    suspend fun download(voiceId: String): File {
        val spec = specs[voiceId] ?: throw ProviderError("Unsupported Piper voice: $voiceId.")
        val dir = modelDir(voiceId)
        if (!dir.isDirectory && !dir.mkdirs()) throw ProviderError("Could not create the folder for the voice.")
        if (!hasSpeechData()) {
            val zip = File(modelsRoot, "$SPEECH_DATA.zip")
            try {
                fetch(speechData, zip)
                unpackSpeechData(zip)
            } finally {
                zip.delete()
            }
        }
        fetch(spec.tokens, tokensFile(voiceId))
        fetch(spec.model, onnxFile(voiceId))
        return dir
    }

    fun delete(voiceId: String): Boolean = modelDir(voiceId).deleteRecursively()

    /** Earlier versions stored voices here that the library cannot load. */
    fun deleteOldModels(): Boolean = File(rootDir, "piper_models").deleteRecursively()

    private fun unpackSpeechData(zip: File) {
        val unpacked = File(modelsRoot, "$SPEECH_DATA.part")
        try {
            unpacked.deleteRecursively()
            zip.inputStream().use { unzip(it, unpacked) }
            speechDataDir.deleteRecursively()
            if (!File(unpacked, SPEECH_DATA).renameTo(speechDataDir) || !hasSpeechData()) {
                throw IOException("The speech data is incomplete.")
            }
        } catch (e: IOException) {
            throw ProviderError("Could not unpack the speech data. Check the free space on the phone.", e)
        } finally {
            unpacked.deleteRecursively()
        }
    }

    private suspend fun fetch(file: PiperFile, target: File) {
        if (target.hasContent() && target.inputStream().use(::sha256) == file.sha256) return
        val request = Request.Builder().url(file.url).get().build()
        val tmp = File(target.parentFile, "${target.name}.part")
        suspendCancellableCoroutine<Unit> { continuation ->
            val call = client.newCall(request)
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) =
                    continuation.resumeWithException(downloadError(e))

                override fun onResponse(call: Call, response: Response) {
                    val outcome = runCatching {
                        response.use { resp ->
                            if (!resp.isSuccessful) {
                                throw ProviderError("Voice download failed (HTTP ${resp.code}).")
                            }
                            val body = resp.body ?: throw ProviderError("Empty voice download.")
                            val sum = tmp.outputStream().use { output -> sha256(body.byteStream()) { output.write(it) } }
                            if (sum != file.sha256) {
                                throw ProviderError("${target.name} did not match its checksum and was not saved.")
                            }
                            if (!tmp.renameTo(target)) throw IOException("Could not rename ${tmp.name}.")
                        }
                    }
                    tmp.delete()
                    outcome.fold(
                        onSuccess = { continuation.resume(Unit) },
                        onFailure = { continuation.resumeWithException(it as? ProviderError ?: downloadError(it)) }
                    )
                }
            })
        }
    }

    private fun downloadError(cause: Throwable) =
        ProviderError("Could not download the voice. Check the connection and the free space, then try again.", cause)

    private companion object {
        const val SPEECH_DATA = "espeak-ng-data"
        // What English voices read from the speech data.
        val SPEECH_DATA_FILES = listOf("phontab", "phonindex", "phondata", "intonations", "en_dict")
    }
}

private fun sha256(input: InputStream, onBytes: (ByteArray) -> Unit = {}): String {
    val digest = MessageDigest.getInstance("SHA-256")
    val stream = DigestInputStream(input, digest)
    val buffer = ByteArray(64 * 1024)
    while (true) {
        val count = stream.read(buffer)
        if (count < 0) break
        onBytes(if (count == buffer.size) buffer else buffer.copyOf(count))
    }
    return digest.digest().joinToString("") { "%02x".format(it) }
}

/** Unpacks into [destination] and refuses an entry that would land outside it. */
internal fun unzip(input: InputStream, destination: File) {
    val root = destination.canonicalFile
    ZipInputStream(input.buffered()).use { zip ->
        while (true) {
            val entry = zip.nextEntry ?: break
            val target = File(root, entry.name).canonicalFile
            if (!target.startsWith(root)) throw IOException("Unsafe path in archive: ${entry.name}")
            if (entry.isDirectory) {
                target.mkdirs()
            } else {
                target.parentFile?.mkdirs()
                target.outputStream().use { zip.copyTo(it) }
            }
        }
    }
}

private val LINE_MARK = Regex("^(#{1,6}|[-*+•])\\s+")
private val INLINE_MARK = Regex("\\*{2,}|`+|(?<!\\w)\\*(?=\\w)|(?<=\\w)\\*(?!\\w)")

/**
 * Prepares a reply for a voice that is made one sentence at a time. A line without a full stop
 * would otherwise join the next one, so a list would be a single long wait before the first sound.
 */
internal fun toSpokenText(text: String): String = text.lines()
    .map { it.trim().replace(LINE_MARK, "").replace(INLINE_MARK, "").trim() }
    .filter { it.any(Char::isLetterOrDigit) }
    .joinToString("\n") { if (it.last() in ".!?") it else "${it.trimEnd(':', ';', ',')}." }

/** Speaks with a downloaded Piper voice through the bundled sherpa-onnx library. */
internal class SherpaOnnxEngine(private val models: PiperModelManager) {
    private var loadedVoiceId: String? = null
    private var activeTts: OfflineTts? = null

    /**
     * Makes speech and hands each sentence over as 24 kHz PCM as soon as it is ready.
     * It stops when [onPiece] returns false. Blocks, so call it on a worker thread.
     */
    @Synchronized
    fun generate(text: String, voiceId: String, onPiece: (ByteArray) -> Boolean) {
        if (!models.isDownloaded(voiceId)) throw ProviderError("Download this offline voice in Settings first.")
        val clean = toSpokenText(text.trim().take(1200))
        if (clean.isEmpty()) throw ProviderError("There is nothing to read aloud in this reply.")
        try {
            val tts = load(voiceId)
            val sampleRate = tts.sampleRate()
            // The library looks up invoke(float[]) by its exact signature. A Kotlin lambda does not
            // have it, so this must stay an object.
            val callback = object : (FloatArray) -> Int {
                override fun invoke(samples: FloatArray): Int =
                    if (onPiece(floatSamplesToPcm16(samples, sampleRate))) 1 else 0
            }
            tts.generateWithCallback(clean, 0, 1.0f, callback)
        } catch (e: LinkageError) {
            Log.e(TAG, "The speech library did not load", e)
            throw ProviderError("The offline voice cannot run on this phone.", e)
        } catch (e: Exception) {
            Log.e(TAG, "Speech with $voiceId failed", e)
            throw ProviderError("The offline voice failed. Try downloading it again in Settings.", e)
        }
    }

    private fun load(voiceId: String): OfflineTts {
        activeTts?.takeIf { loadedVoiceId == voiceId }?.let { return it }
        release()
        val config = OfflineTtsConfig(
            model = OfflineTtsModelConfig(
                vits = OfflineTtsVitsModelConfig(
                    model = models.onnxFile(voiceId).absolutePath,
                    tokens = models.tokensFile(voiceId).absolutePath,
                    dataDir = models.speechDataDir.absolutePath
                ),
                numThreads = 2,
                provider = "cpu"
            ),
            maxNumSentences = 1
        )
        return OfflineTts(assetManager = null, config = config).also {
            activeTts = it
            loadedVoiceId = voiceId
        }
    }

    @Synchronized
    fun release() {
        activeTts?.release()
        activeTts = null
        loadedVoiceId = null
    }

    private companion object {
        const val TAG = "JarvisOfflineVoice"
    }
}
