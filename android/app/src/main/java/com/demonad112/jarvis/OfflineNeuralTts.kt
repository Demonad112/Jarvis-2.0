package com.demonad112.jarvis

import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.Call
import okhttp3.Callback
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import java.io.File
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

internal data class PiperModelSpec(
    val voiceId: String,
    val label: String,
    val license: String,
    val onnxUrl: String,
    val configUrl: String
)

internal object PiperCatalog {
    private const val HF_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main"

    // Commercial-safe Piper VITS medium voices (skip Kokoro on mobile due to ARM64 RTF 1.57-2.62;
    // never include en_GB-alan whose license changed to All Rights Reserved Dec 1, 2026).
    val specs: Map<String, PiperModelSpec> = mapOf(
        "en_GB-northern_english_male-medium" to PiperModelSpec(
            voiceId = "en_GB-northern_english_male-medium",
            label = "Northern English Male (en-GB)",
            license = "CC-BY-SA 4.0",
            onnxUrl = "$HF_BASE/en/en_GB/northern_english_male/medium/en_GB-northern_english_male-medium.onnx",
            configUrl = "$HF_BASE/en/en_GB/northern_english_male/medium/en_GB-northern_english_male-medium.onnx.json"
        ),
        "en_GB-aru-medium" to PiperModelSpec(
            voiceId = "en_GB-aru-medium",
            label = "Aru (en-GB)",
            license = "CC BY 4.0",
            onnxUrl = "$HF_BASE/en/en_GB/aru/medium/en_GB-aru-medium.onnx",
            configUrl = "$HF_BASE/en/en_GB/aru/medium/en_GB-aru-medium.onnx.json"
        ),
        "en_GB-cori-medium" to PiperModelSpec(
            voiceId = "en_GB-cori-medium",
            label = "Cori (en-GB)",
            license = "CC BY 4.0",
            onnxUrl = "$HF_BASE/en/en_GB/cori/medium/en_GB-cori-medium.onnx",
            configUrl = "$HF_BASE/en/en_GB/cori/medium/en_GB-cori-medium.onnx.json"
        ),
        "en_GB-alba-medium" to PiperModelSpec(
            voiceId = "en_GB-alba-medium",
            label = "Alba (en-GB)",
            license = "CC BY 4.0",
            onnxUrl = "$HF_BASE/en/en_GB/alba/medium/en_GB-alba-medium.onnx",
            configUrl = "$HF_BASE/en/en_GB/alba/medium/en_GB-alba-medium.onnx.json"
        ),
        "en_US-joe-medium" to PiperModelSpec(
            voiceId = "en_US-joe-medium",
            label = "Joe (en-US)",
            license = "CC0",
            onnxUrl = "$HF_BASE/en/en_US/joe/medium/en_US-joe-medium.onnx",
            configUrl = "$HF_BASE/en/en_US/joe/medium/en_US-joe-medium.onnx.json"
        )
    )

    fun specFor(voiceId: String): PiperModelSpec? = specs[voiceId]
}

internal class PiperModelManager(
    private val rootDir: File,
    private val client: OkHttpClient = OkHttpClient.Builder()
        .callTimeout(180, TimeUnit.SECONDS)
        .followRedirects(true)
        .followSslRedirects(true)
        .build()
) {
    private val modelsRoot = File(rootDir, "piper_models")

    fun modelDir(voiceId: String): File = File(modelsRoot, voiceId)

    fun onnxFile(voiceId: String): File = File(modelDir(voiceId), "$voiceId.onnx")

    fun configFile(voiceId: String): File = File(modelDir(voiceId), "$voiceId.onnx.json")

    fun isDownloaded(voiceId: String): Boolean {
        val onnx = onnxFile(voiceId)
        val cfg = configFile(voiceId)
        return onnx.isFile && onnx.length() > 0L && cfg.isFile && cfg.length() > 0L
    }

    fun downloadedVoices(): Set<String> = PiperCatalog.specs.keys.filter(::isDownloaded).toSet()

    suspend fun download(voiceId: String): File {
        val spec = PiperCatalog.specFor(voiceId)
            ?: throw ProviderError("Unsupported Piper voice: $voiceId.")
        val dir = modelDir(voiceId)
        if (!dir.exists() && !dir.mkdirs()) {
            throw ProviderError("Could not create local model directory.")
        }
        downloadFile(spec.configUrl, configFile(voiceId))
        downloadFile(spec.onnxUrl, onnxFile(voiceId))
        return dir
    }

    fun delete(voiceId: String): Boolean = modelDir(voiceId).deleteRecursively()

    private suspend fun downloadFile(url: String, target: File) {
        val request = Request.Builder().url(url).get().build()
        val tmp = File(target.parentFile, "${target.name}.part")
        suspendCancellableCoroutine<Unit> { continuation ->
            val call = client.newCall(request)
            continuation.invokeOnCancellation {
                call.cancel()
                tmp.delete()
            }
            call.enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) {
                    tmp.delete()
                    continuation.resumeWithException(ProviderError("Could not download Piper voice model."))
                }

                override fun onResponse(call: Call, response: Response) {
                    val outcome = runCatching {
                        response.use { resp ->
                            if (!resp.isSuccessful) {
                                throw ProviderError("Piper model download failed (HTTP ${resp.code}).")
                            }
                            val body = resp.body ?: throw ProviderError("Empty Piper model download.")
                            body.byteStream().use { input ->
                                tmp.outputStream().use { output -> input.copyTo(output) }
                            }
                            if (target.exists()) target.delete()
                            if (!tmp.renameTo(target)) {
                                throw ProviderError("Could not finalize downloaded Piper model.")
                            }
                        }
                    }
                    outcome.fold(
                        onSuccess = { continuation.resume(Unit) },
                        onFailure = {
                            tmp.delete()
                            continuation.resumeWithException(
                                it as? ProviderError ?: ProviderError("Piper model download failed.")
                            )
                        }
                    )
                }
            })
        }
    }
}

/**
 * Reflection bridge to sherpa-onnx v2.0.4 (`com.k2fsa.sherpa.onnx.OfflineTts`)
 * so the app compiles cleanly even when the optional ~31 MB ARM64 AAR is not
 * bundled in CI debug builds, and automatically activates neural offline Piper
 * synthesis when `sherpa-onnx-2.0.4.aar` is present in `android/app/libs/`.
 */
internal class SherpaOnnxEngine(private val models: PiperModelManager) {
    private var loadedVoiceId: String? = null
    private var activeTts: Any? = null

    fun isRuntimeAvailable(): Boolean = runCatching {
        Class.forName("com.k2fsa.sherpa.onnx.OfflineTts")
        true
    }.getOrDefault(false)

    @Synchronized
    fun synthesize(text: String, voiceId: String): ByteArray? {
        val clean = text.trim().take(1200)
        if (clean.isEmpty() || !isRuntimeAvailable() || !models.isDownloaded(voiceId)) return null
        val tts = ensureEngine(voiceId) ?: return null
        return runCatching {
            val genMethod = tts.javaClass.getMethod(
                "generate",
                String::class.java,
                Int::class.javaPrimitiveType,
                Float::class.javaPrimitiveType
            )
            val audio = genMethod.invoke(tts, clean, 0, 1.0f) ?: return null
            val samples = audio.javaClass.getMethod("getSamples").invoke(audio) as? FloatArray ?: return null
            val sampleRate = audio.javaClass.getMethod("getSampleRate").invoke(audio) as? Int ?: 22050
            floatSamplesToPcm16(samples, sampleRate, PCM_SAMPLE_RATE)
        }.getOrNull()?.takeIf { it.isNotEmpty() }
    }

    private fun ensureEngine(voiceId: String): Any? {
        if (loadedVoiceId == voiceId && activeTts != null) return activeTts
        release()
        val onnxPath = models.onnxFile(voiceId).absolutePath
        val dir = models.modelDir(voiceId)
        val tokensPath = File(dir, "tokens.txt").takeIf(File::isFile)?.absolutePath.orEmpty()
        val espeakDir = File(dir, "espeak-ng-data").takeIf(File::isDirectory)?.absolutePath.orEmpty()
        return runCatching {
            val vitsCls = Class.forName("com.k2fsa.sherpa.onnx.OfflineTtsVitsModelConfig")
            val vitsCfg = vitsCls.getDeclaredConstructor().newInstance()
            vitsCls.getMethod("setModel", String::class.java).invoke(vitsCfg, onnxPath)
            if (tokensPath.isNotEmpty()) {
                vitsCls.getMethod("setTokens", String::class.java).invoke(vitsCfg, tokensPath)
            }
            if (espeakDir.isNotEmpty()) {
                vitsCls.getMethod("setDataDir", String::class.java).invoke(vitsCfg, espeakDir)
            }

            val modelCls = Class.forName("com.k2fsa.sherpa.onnx.OfflineTtsModelConfig")
            val modelCfg = modelCls.getDeclaredConstructor().newInstance()
            modelCls.getMethod("setVits", vitsCls).invoke(modelCfg, vitsCfg)
            modelCls.getMethod("setNumThreads", Int::class.javaPrimitiveType).invoke(modelCfg, 2)
            modelCls.getMethod("setProvider", String::class.java).invoke(modelCfg, "cpu")

            val cfgCls = Class.forName("com.k2fsa.sherpa.onnx.OfflineTtsConfig")
            val cfg = cfgCls.getDeclaredConstructor().newInstance()
            cfgCls.getMethod("setModel", modelCls).invoke(cfg, modelCfg)

            val ttsCls = Class.forName("com.k2fsa.sherpa.onnx.OfflineTts")
            val ctor = ttsCls.getDeclaredConstructor(android.content.res.AssetManager::class.java, cfgCls)
            val instance = ctor.newInstance(null, cfg)
            activeTts = instance
            loadedVoiceId = voiceId
            instance
        }.getOrNull()
    }

    @Synchronized
    fun release() {
        runCatching {
            activeTts?.javaClass?.getMethod("release")?.invoke(activeTts)
        }
        activeTts = null
        loadedVoiceId = null
    }
}
