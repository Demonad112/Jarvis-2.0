package com.demonad112.jarvis

import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.IOException
import java.util.Base64
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

internal interface Provider {
    suspend fun reply(key: String, model: String, instructions: String,
        history: List<JSONObject>, tools: Boolean): JSONObject

    /**
     * The same as [reply], and gives [written] all visible text so far each time there is more of it, on any
     * thread. Throws [InterruptedReply] when the reply began and did not get to its end.
     */
    suspend fun stream(key: String, model: String, instructions: String, history: List<JSONObject>,
        tools: Boolean, written: (String) -> Unit): JSONObject = reply(key, model, instructions, history, tools)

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
        val request = replyRequest("generateContent", key, model, instructions, history, tools)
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
                                ?: throw ProviderError(NO_REPLY)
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

    override suspend fun stream(key: String, model: String, instructions: String, history: List<JSONObject>,
        tools: Boolean, written: (String) -> Unit): JSONObject {
        val request = replyRequest("streamGenerateContent?alt=sse", key, model, instructions, history, tools)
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
                            val source = it.body?.source() ?: throw ProviderError(NO_REPLY)
                            readStreamedReply(source::readUtf8Line, written)
                        }
                    }
                    result.fold(continuation::resume, continuation::resumeWithException)
                }
            })
        }
    }

    private fun replyRequest(method: String, key: String, model: String, instructions: String,
        history: List<JSONObject>, tools: Boolean): Request {
        require(model in MODELS)
        val payload = JSONObject()
            .put("contents", JSONArray(history))
            .put("systemInstruction", message("user", instructions).apply { remove("role") })
            .put("generationConfig", JSONObject().put("maxOutputTokens", 2048))
        if (tools) payload.put("tools", JSONArray().put(
            JSONObject().put("functionDeclarations", PhoneTools.declarations())))
        return Request.Builder()
            .url("https://generativelanguage.googleapis.com/v1beta/models/$model:$method")
            .header("x-goog-api-key", key)
            .post(payload.toString().toRequestBody("application/json".toMediaType()))
            .build()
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

/** A reply that broke off. [written] is its visible text until then, which is never a finished reply. */
internal class InterruptedReply(val written: String, reason: String) : ProviderError(reason)

private const val NO_REPLY = "Gemini did not return a usable reply."
internal const val CONNECTION_LOST = "The connection to Gemini was lost before the reply was complete."
internal const val REPLY_BROKE_OFF = "Gemini broke off before the reply was complete."
internal const val CUT_OFF_NOTE = "(Cut off here: the reply reached its length limit.)"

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

/** Parts are pieces of one text, also in the middle of a word when they were streamed. */
internal fun visibleText(content: JSONObject) = parts(content)
    .filterNot { it.optBoolean("thought") }.joinToString("") { it.optString("text") }

/**
 * Puts a streamed reply together from the lines of its server-sent events; [nextLine] gives null at the end.
 * The parts stay as they came, because Gemini wants some of them back unchanged, such as thought signatures.
 * Only a reply that Gemini itself ended is returned, so the calls in it are whole.
 */
internal fun readStreamedReply(nextLine: () -> String?, written: (String) -> Unit): JSONObject {
    val received = JSONArray()
    val text = StringBuilder()
    var began = false
    var finish = ""

    fun take(event: String) {
        val chunk = JSONObject(event)
        chunk.optJSONObject("error")?.let { throw InterruptedReply(text.toString(), errorFor(it.optInt("code"))) }
        began = true
        if (chunk.optJSONObject("promptFeedback")?.has("blockReason") == true) throw ProviderError(NO_REPLY)
        val candidate = chunk.optJSONArray("candidates")?.optJSONObject(0) ?: return
        val content = candidate.optJSONObject("content") ?: JSONObject()
        parts(content).forEach { received.put(it) }
        finish = candidate.optString("finishReason").ifEmpty { finish }
        val more = visibleText(content)
        if (more.isNotEmpty()) written(text.append(more).toString())
    }

    try {
        val data = mutableListOf<String>()
        while (true) {
            val line = nextLine()
            if (line != null && line.startsWith("data:")) data += line.removePrefix("data:").removePrefix(" ")
            // An empty line ends an event.
            if (line.isNullOrEmpty() && data.isNotEmpty()) {
                take(data.joinToString("\n"))
                data.clear()
            }
            if (line == null) break
        }
    } catch (_: IOException) {
        if (!began) throw UnreachableError()
        if (finish.isEmpty()) throw InterruptedReply(text.toString(), CONNECTION_LOST)
    } catch (_: JSONException) {
        throw InterruptedReply(text.toString(), "Gemini returned a reply JARVIS could not read.")
    }

    val reply = JSONObject().put("role", "model").put("parts", received)
    val calls = parts(reply).filter { it.has("functionCall") }.map { it.optJSONObject("functionCall") }
    val length = finish == "MAX_TOKENS"
    when {
        !began -> throw ProviderError(NO_REPLY)
        finish.isEmpty() -> throw InterruptedReply(text.toString(), CONNECTION_LOST)
        finish != "STOP" && !(length && calls.isEmpty() && text.isNotBlank()) ->
            throw InterruptedReply(text.toString(), REPLY_BROKE_OFF)
        calls.any { it == null || !isWhole(it) } ->
            throw InterruptedReply(text.toString(), "Gemini sent an incomplete action, which did not run.")
    }
    if (length) received.put(JSONObject().put("text", "\n\n$CUT_OFF_NOTE"))
    return reply
}

/** False for a call whose arguments come in pieces, or are missing where there should be some. */
private fun isWhole(call: JSONObject) = call.optString("name").isNotBlank() &&
    !call.optBoolean("willContinue") && !call.has("partialArgs") &&
    (!call.has("args") || call.optJSONObject("args") != null)

internal fun functionResults(results: List<Pair<JSONObject, JSONObject>>) =
    JSONObject().put("role", "user").put("parts", JSONArray().apply {
        results.forEach { (call, result) ->
            val response = JSONObject().put("name", call.optString("name"))
                .put("response", result)
            if (call.has("id")) response.put("id", call.getString("id"))
            put(JSONObject().put("functionResponse", response))
        }
    })
