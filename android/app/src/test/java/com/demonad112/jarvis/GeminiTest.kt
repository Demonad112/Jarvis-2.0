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
}
