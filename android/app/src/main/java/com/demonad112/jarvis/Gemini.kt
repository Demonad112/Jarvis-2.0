package com.demonad112.jarvis

import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.Base64
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

internal interface Provider {
    suspend fun reply(key: String, model: String, instructions: String,
        history: List<JSONObject>, tools: Boolean): JSONObject

    suspend fun synthesizeSpeech(key: String, text: String, voiceName: String): ByteArray

    suspend fun webSearch(key: String, model: String, query: String): String

    suspend fun reviewDocument(
        key: String,
        model: String,
        mimeType: String,
        data: ByteArray,
        prompt: String
    ): String
}

internal class Gemini(private val client: OkHttpClient = OkHttpClient.Builder()
    .callTimeout(45, TimeUnit.SECONDS).followRedirects(false).followSslRedirects(false)
    .retryOnConnectionFailure(false).build()) : Provider {
    override suspend fun reply(key: String, model: String, instructions: String,
        history: List<JSONObject>, tools: Boolean): JSONObject {
        require(model in MODELS)
        val payload = JSONObject()
            .put("contents", JSONArray(history))
            .put("systemInstruction", message("user", instructions).apply { remove("role") })
            .put("generationConfig", JSONObject().put("maxOutputTokens", 2048))
        if (tools) payload.put("tools", JSONArray().put(
            JSONObject().put("functionDeclarations", PhoneTools.declarations())))
        val request = Request.Builder()
            .url("https://generativelanguage.googleapis.com/v1beta/models/$model:generateContent")
            .header("x-goog-api-key", key)
            .post(payload.toString().toRequestBody("application/json".toMediaType()))
            .build()
        return suspendCancellableCoroutine { continuation ->
            val call = client.newCall(request)
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) {
                    continuation.resumeWithException(UnreachableError())
                }
                override fun onResponse(call: Call, response: Response) {
                    val result = runCatching {
                        response.use {
                            if (!it.isSuccessful) throw ProviderError(errorFor(it.code))
                            val candidate = JSONObject(it.body?.string().orEmpty())
                                .optJSONArray("candidates")?.optJSONObject(0)
                            candidate?.optJSONObject("content")
                                ?: throw ProviderError("Gemini did not return a usable reply.")
                        }
                    }
                    result.fold(continuation::resume) {
                        continuation.resumeWithException(it as? ProviderError
                            ?: ProviderError("Gemini returned a reply JARVIS could not read."))
                    }
                }
            })
        }
    }

    override suspend fun webSearch(key: String, model: String, query: String): String {
        require(model in MODELS)
        val cleanQuery = query.trim().take(400)
        if (cleanQuery.isBlank()) throw ProviderError("Provide a search query.")
        val payload = JSONObject()
            .put("contents", JSONArray().put(message("user", cleanQuery)))
            .put(
                "systemInstruction",
                message(
                    "user",
                    "Answer concisely using Google Search grounding. State verified facts, dates, and figures."
                ).apply { remove("role") }
            )
            .put("tools", JSONArray().put(JSONObject().put("google_search", JSONObject())))
            .put("generationConfig", JSONObject().put("maxOutputTokens", 1024))
        val request = Request.Builder()
            .url("https://generativelanguage.googleapis.com/v1beta/models/$model:generateContent")
            .header("x-goog-api-key", key)
            .post(payload.toString().toRequestBody("application/json".toMediaType()))
            .build()
        return suspendCancellableCoroutine { continuation ->
            val call = client.newCall(request)
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) {
                    continuation.resumeWithException(ProviderError("Web search is unreachable. Check your connection."))
                }
                override fun onResponse(call: Call, response: Response) {
                    val result = runCatching {
                        response.use {
                            if (!it.isSuccessful) throw ProviderError(errorFor(it.code))
                            val candidate = JSONObject(it.body?.string().orEmpty())
                                .optJSONArray("candidates")?.optJSONObject(0)
                                ?: throw ProviderError("Web search did not return a result.")
                            val content = candidate.optJSONObject("content")
                                ?: throw ProviderError("Web search did not return content.")
                            val text = visibleText(content).trim()
                            if (text.isBlank()) throw ProviderError("Web search returned an empty summary.")
                            val chunks = candidate.optJSONObject("groundingMetadata")
                                ?.optJSONArray("groundingChunks")
                            val sources = buildList {
                                if (chunks != null) {
                                    for (i in 0 until chunks.length()) {
                                        val web = chunks.optJSONObject(i)?.optJSONObject("web") ?: continue
                                        val uri = web.optString("uri").takeIf(String::isNotBlank) ?: continue
                                        val title = web.optString("title").takeIf(String::isNotBlank) ?: uri
                                        add("$title ($uri)")
                                    }
                                }
                            }.distinct().take(3)
                            if (sources.isEmpty()) text else "$text\nSources: ${sources.joinToString("; ")}"
                        }
                    }
                    result.fold(continuation::resume) {
                        continuation.resumeWithException(it as? ProviderError
                            ?: ProviderError("Web search returned a response JARVIS could not read."))
                    }
                }
            })
        }
    }

    override suspend fun reviewDocument(
        key: String,
        model: String,
        mimeType: String,
        data: ByteArray,
        prompt: String
    ): String {
        require(model in MODELS)
        if (data.isEmpty()) throw ProviderError("The attached document is empty.")
        val cleanPrompt = prompt.trim().take(1000).ifBlank { "Summarize the key points of this document." }
        val encoded = Base64.getEncoder().encodeToString(data)
        val userTurn = JSONObject().put("role", "user").put(
            "parts",
            JSONArray()
                .put(JSONObject().put("text", cleanPrompt))
                .put(
                    JSONObject().put(
                        "inlineData",
                        JSONObject()
                            .put("mimeType", mimeType)
                            .put("data", encoded)
                    )
                )
        )
        val payload = JSONObject()
            .put("contents", JSONArray().put(userTurn))
            .put("generationConfig", JSONObject().put("maxOutputTokens", 1536))
        val request = Request.Builder()
            .url("https://generativelanguage.googleapis.com/v1beta/models/$model:generateContent")
            .header("x-goog-api-key", key)
            .post(payload.toString().toRequestBody("application/json".toMediaType()))
            .build()
        return suspendCancellableCoroutine { continuation ->
            val call = client.newCall(request)
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) {
                    continuation.resumeWithException(ProviderError("Gemini document review is unreachable."))
                }

                override fun onResponse(call: Call, response: Response) {
                    val result = runCatching {
                        response.use { resp ->
                            if (!resp.isSuccessful) throw ProviderError(errorFor(resp.code))
                            val content = JSONObject(resp.body?.string().orEmpty())
                                .optJSONArray("candidates")?.optJSONObject(0)
                                ?.optJSONObject("content")
                                ?: throw ProviderError("Gemini did not return a document analysis.")
                            visibleText(content).trim()
                                .ifBlank { throw ProviderError("Gemini returned an empty document analysis.") }
                        }
                    }
                    result.fold(continuation::resume) {
                        continuation.resumeWithException(
                            it as? ProviderError ?: ProviderError("Could not read Gemini document review.")
                        )
                    }
                }
            })
        }
    }

    override suspend fun synthesizeSpeech(key: String, text: String, voiceName: String): ByteArray {
        val cleanText = text.trim().take(1200)
        if (cleanText.isBlank()) throw ProviderError("Nothing to speak.")
        val resolvedVoice = voiceName.takeIf { it in GEMINI_VOICES } ?: DEFAULT_GEMINI_VOICE
        val payload = JSONObject()
            .put("contents", JSONArray().put(message("user", cleanText)))
            .put(
                "generationConfig",
                JSONObject()
                    .put("responseModalities", JSONArray().put("AUDIO"))
                    .put(
                        "speechConfig",
                        JSONObject().put(
                            "voiceConfig",
                            JSONObject().put(
                                "prebuiltVoiceConfig",
                                JSONObject().put("voiceName", resolvedVoice)
                            )
                        )
                    )
            )
        val request = Request.Builder()
            .url("https://generativelanguage.googleapis.com/v1beta/models/$DEFAULT_TTS_MODEL:generateContent")
            .header("x-goog-api-key", key)
            .post(payload.toString().toRequestBody("application/json".toMediaType()))
            .build()
        return suspendCancellableCoroutine { continuation ->
            val call = client.newCall(request)
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) {
                    continuation.resumeWithException(ProviderError("Gemini voice is unreachable. Check your connection."))
                }
                override fun onResponse(call: Call, response: Response) {
                    val result = runCatching {
                        response.use {
                            if (!it.isSuccessful) throw ProviderError(errorFor(it.code))
                            val content = JSONObject(it.body?.string().orEmpty())
                                .optJSONArray("candidates")?.optJSONObject(0)
                                ?.optJSONObject("content")
                                ?: throw ProviderError("Gemini did not return speech audio.")
                            val encoded = parts(content)
                                .firstNotNullOfOrNull { part ->
                                    part.optJSONObject("inlineData")?.optString("data")
                                        ?.takeIf(String::isNotBlank)
                                }
                                ?: throw ProviderError("Gemini returned no audio data.")
                            val raw = Base64.getDecoder().decode(encoded)
                            val pcm = extractPcm16FromAudio(raw)
                            if (pcm.isEmpty()) throw ProviderError("Gemini returned empty speech audio.")
                            pcm
                        }
                    }
                    result.fold(continuation::resume) {
                        continuation.resumeWithException(it as? ProviderError
                            ?: ProviderError("Gemini returned speech audio JARVIS could not decode."))
                    }
                }
            })
        }
    }
}

internal const val DEFAULT_MODEL = "gemini-3.5-flash-lite"
internal val MODELS = listOf(DEFAULT_MODEL, "gemini-3.8-flash")
internal open class ProviderError(message: String, cause: Throwable? = null) : RuntimeException(message, cause)
internal class UnreachableError : ProviderError("Gemini is unreachable. Check your connection and try again.")

internal fun errorFor(status: Int) = when (status) {
    400 -> "Gemini rejected the request. Check the key and model settings."
    401, 403 -> "Gemini denied access. Check the API key and project permissions."
    404 -> "This model is unavailable to your Gemini project."
    429 -> "Gemini quota or rate limit reached. Try again later."
    in 500..599 -> "Gemini is temporarily unavailable."
    else -> "Gemini could not complete the request."
}

internal fun message(role: String, text: String) = JSONObject().put("role", role)
    .put("parts", JSONArray().put(JSONObject().put("text", text)))

internal fun parts(content: JSONObject): List<JSONObject> {
    val parts = content.optJSONArray("parts") ?: return emptyList()
    return (0 until parts.length()).mapNotNull(parts::optJSONObject)
}

internal fun visibleText(content: JSONObject) = parts(content)
    .filterNot { it.optBoolean("thought") }
    .mapNotNull { it.optString("text").takeIf(String::isNotBlank) }.joinToString("\n")

internal fun functionResults(results: List<Pair<JSONObject, JSONObject>>) =
    JSONObject().put("role", "user").put("parts", JSONArray().apply {
        results.forEach { (call, result) ->
            val response = JSONObject().put("name", call.optString("name"))
                .put("response", result)
            if (call.has("id")) response.put("id", call.getString("id"))
            put(JSONObject().put("functionResponse", response))
        }
    })
