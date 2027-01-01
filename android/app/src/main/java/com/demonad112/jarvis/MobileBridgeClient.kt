package com.demonad112.jarvis

import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeout
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.net.URI
import java.util.Locale
import java.util.UUID
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

internal fun isAllowedBridgeUrl(rawUrl: String): Boolean {
    val clean = rawUrl.trim()
    if (clean.isEmpty()) return false
    val uri = runCatching { URI(clean) }.getOrNull() ?: return false
    val scheme = uri.scheme?.lowercase(Locale.US) ?: return false
    val host = uri.host?.lowercase(Locale.US)?.takeIf(String::isNotBlank) ?: return false
    if (scheme == "wss") return true
    if (scheme != "ws") return false
    return host == "localhost" ||
        host.endsWith(".local") ||
        host.endsWith(".ts.net") ||
        host.startsWith("127.") ||
        host.startsWith("192.168.") ||
        host.startsWith("10.") ||
        Regex("^172\\.(1[6-9]|2[0-9]|3[0-1])\\.").containsMatchIn(host) ||
        Regex("^100\\.(6[4-9]|[7-9][0-9]|1[0-1][0-9]|12[0-7])\\.").containsMatchIn(host)
}

internal class MobileBridgeClient(
    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .writeTimeout(10, TimeUnit.SECONDS)
        .retryOnConnectionFailure(false)
        .build()
) {
    suspend fun ping(url: String, token: String): String {
        val reply = exchange(
            url = url,
            token = token,
            payload = JSONObject().put("id", UUID.randomUUID().toString()).put("type", "ping")
        )
        return if (reply.optString("type") == "pong" && reply.optBoolean("desktop_online", false)) {
            "Windows JARVIS companion is online."
        } else {
            throw ProviderError("Windows JARVIS companion returned an unexpected handshake.")
        }
    }

    suspend fun callTool(
        url: String,
        token: String,
        toolName: String,
        argsJson: String = "{}",
        deviceId: String = "android"
    ): String {
        val argsObj = runCatching { JSONObject(argsJson.ifBlank { "{}" }) }.getOrNull()
            ?: throw ProviderError("Companion tool arguments must be a JSON object.")
        val reqId = UUID.randomUUID().toString()
        val payload = JSONObject()
            .put("id", reqId)
            .put("type", "tool_call")
            .put("name", toolName)
            .put("args", argsObj)
        val reply = exchange(url = url, token = token, payload = payload, deviceId = deviceId)
        val status = reply.optString("status", "error")
        val outcome = reply.optString("outcome").trim()
        return when (status) {
            "ok" -> outcome.ifEmpty { "Windows tool $toolName completed." }
            "pending" -> outcome.ifEmpty { "Awaiting confirmation on Windows JARVIS desktop." }
            else -> outcome.ifEmpty { "Windows JARVIS declined or could not run $toolName ($status)." }
        }
    }

    private suspend fun exchange(
        url: String,
        token: String,
        payload: JSONObject,
        deviceId: String = "android"
    ): JSONObject {
        val cleanUrl = url.trim()
        val cleanToken = token.trim()
        if (!isAllowedBridgeUrl(cleanUrl)) {
            throw ProviderError("Use a wss:// URL or a private LAN/Tailscale ws:// URL for the Windows bridge.")
        }
        if (cleanToken.length < 16) {
            throw ProviderError("Add a valid Windows Companion Bridge pairing token in Settings.")
        }
        val request = Request.Builder()
            .url(cleanUrl)
            .header("Authorization", "Bearer $cleanToken")
            .header("X-Jarvis-Device", deviceId)
            .build()

        return withTimeout(15_000L) {
            suspendCancellableCoroutine { continuation ->
                val ws = client.newWebSocket(request, object : WebSocketListener() {
                    override fun onOpen(webSocket: WebSocket, response: Response) {
                        webSocket.send(payload.toString())
                    }

                    override fun onMessage(webSocket: WebSocket, text: String) {
                        webSocket.close(1000, "done")
                        val parsed = runCatching { JSONObject(text) }.getOrNull()
                        if (continuation.isActive) {
                            if (parsed != null) continuation.resume(parsed)
                            else continuation.resumeWithException(ProviderError("Windows bridge returned unreadable data."))
                        }
                    }

                    override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                        if (!continuation.isActive) return
                        val msg = when (response?.code) {
                            401, 403 -> "Windows JARVIS rejected the bridge pairing token."
                            else -> "Windows JARVIS companion is offline or unreachable. Android remains fully standalone."
                        }
                        continuation.resumeWithException(ProviderError(msg))
                    }
                })
                continuation.invokeOnCancellation { ws.cancel() }
            }
        }
    }
}
