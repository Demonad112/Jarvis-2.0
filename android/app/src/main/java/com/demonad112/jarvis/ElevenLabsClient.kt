package com.demonad112.jarvis

import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.Call
import okhttp3.Callback
import okhttp3.HttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/**
 * ElevenLabs streaming TTS client matching Windows `providers/tts_elevenlabs.py`:
 * - Default voice: `x8syuETaTA9JYwAbE2JM`
 * - Default model: `eleven_flash_v2_5` (multilingual, auto language detection — no `language_code`)
 * - Output format: `pcm_24000` (raw 24 kHz mono 16-bit PCM for direct AudioTrack live metering)
 */
internal class ElevenLabsClient(
    private val client: OkHttpClient = OkHttpClient.Builder()
        .callTimeout(45, TimeUnit.SECONDS)
        .followRedirects(false)
        .followSslRedirects(false)
        .retryOnConnectionFailure(false)
        .build()
) {
    suspend fun synthesizePcm24k(
        apiKey: String,
        text: String,
        voiceId: String = ELEVENLABS_DEFAULT_VOICE,
        modelId: String = ELEVENLABS_DEFAULT_MODEL
    ): ByteArray {
        val cleanKey = apiKey.trim()
        val cleanText = text.trim().take(1200)
        val cleanVoice = voiceId.trim().ifEmpty { ELEVENLABS_DEFAULT_VOICE }
        val cleanModel = modelId.trim().ifEmpty { ELEVENLABS_DEFAULT_MODEL }
        if (cleanKey.isEmpty()) throw ProviderError("Add an ElevenLabs API key in Settings.")
        if (cleanText.isEmpty()) throw ProviderError("Nothing to speak.")

        val url = HttpUrl.Builder()
            .scheme("https")
            .host("api.elevenlabs.io")
            .addPathSegment("v1")
            .addPathSegment("text-to-speech")
            .addPathSegment(cleanVoice)
            .addPathSegment("stream")
            .addQueryParameter("output_format", "pcm_24000")
            .build()

        val payload = JSONObject()
            .put("text", cleanText)
            .put("model_id", cleanModel)
            .put(
                "voice_settings",
                JSONObject()
                    .put("stability", 0.5)
                    .put("similarity_boost", 0.75)
            )

        val request = Request.Builder()
            .url(url)
            .header("xi-api-key", cleanKey)
            .header("Accept", "application/octet-stream")
            .post(payload.toString().toRequestBody("application/json".toMediaType()))
            .build()

        return suspendCancellableCoroutine { continuation ->
            val call = client.newCall(request)
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) {
                    continuation.resumeWithException(ProviderError("ElevenLabs is unreachable. Check your connection."))
                }

                override fun onResponse(call: Call, response: Response) {
                    val outcome = runCatching {
                        response.use { resp ->
                            if (!resp.isSuccessful) {
                                val msg = when (resp.code) {
                                    401, 403 -> "ElevenLabs rejected the API key."
                                    422 -> "ElevenLabs account tier does not allow pcm_24000 output."
                                    429 -> "ElevenLabs quota or rate limit reached."
                                    else -> "ElevenLabs returned HTTP ${resp.code}."
                                }
                                throw ProviderError(msg)
                            }
                            val bytes = resp.body?.bytes() ?: ByteArray(0)
                            if (bytes.isEmpty()) throw ProviderError("ElevenLabs returned empty speech audio.")
                            extractPcm16FromAudio(bytes)
                        }
                    }
                    outcome.fold(continuation::resume) {
                        continuation.resumeWithException(
                            it as? ProviderError ?: ProviderError("Could not decode ElevenLabs audio.")
                        )
                    }
                }
            })
        }
    }
}
