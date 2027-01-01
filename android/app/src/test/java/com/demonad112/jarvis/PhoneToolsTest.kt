package com.demonad112.jarvis

import kotlinx.coroutines.runBlocking
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.time.ZoneOffset

class PhoneToolsTest {
    private fun parse(json: String) = PhoneTools.parse(JSONObject(json))

    @Test fun onlyTypedBoundedActionsAreAccepted() {
        assertEquals(Action.Remind("Tea", 2), parse("""{"name":"set_reminder","args":{"title":"Tea","minutes":2}}"""))
        assertNull(parse("""{"name":"set_reminder","args":{"title":"Tea","minutes":"2"}}"""))
        assertNull(parse("""{"name":"set_reminder","args":{"title":"Tea","minutes":2.5}}"""))
        assertNull(parse("""{"name":"set_reminder","args":{"title":"Tea","minutes":10081}}"""))
        assertNull(parse("""{"name":"open_settings","args":{"uri":"file:///example"}}"""))
        assertNull(parse("""{"name":"run_code","args":{}}"""))
    }

    @Test fun toolResultsPreserveCallIdsAndHideThinkingText() {
        val content = JSONObject("""{"parts":[{"text":"private","thought":true},{"text":"Ready."}]}""")
        assertEquals("Ready.", visibleText(content))
        val call = JSONObject("""{"name":"battery_status","id":"call-1"}""")
        val result = functionResults(listOf(call to JSONObject().put("outcome", "Battery at 90%")))
        val response = parts(result).single().getJSONObject("functionResponse")
        assertEquals("call-1", response.getString("id"))
        assertEquals("battery_status", response.getString("name"))
        assertEquals("Gemini quota or rate limit reached. Try again later.", errorFor(429))
    }

    @Test fun declarationsIncludeAllTier1GroupedTools() {
        val decls = PhoneTools.declarations()
        val names = (0 until decls.length()).map { decls.getJSONObject(it).getString("name") }.toSet()
        val expected = setOf(
            "battery_status",
            "web_search",
            "weather_report",
            "device_telemetry",
            "list_manager",
            "countdown_events",
            "set_reminder",
            "set_alarm_or_timer",
            "device_control",
            "open_app",
            "comms_draft",
            "network_check",
            "start_call",
            "reply_message",
            "media_control",
            "open_maps",
            "open_settings",
            "share_draft",
            "calendar_control",
            "contacts_lookup",
            "notification_reader",
            "notification_alerts",
            "home_assistant",
            "obsidian_vault",
            "document_review"
        )
        assertEquals(expected, names)
    }

    @Test fun readOnlyTier1ActionsAutoExecuteAndMutationsRequireApproval() {
        val autoActions = listOf(
            parse("""{"name":"battery_status","args":{}}"""),
            parse("""{"name":"web_search","args":{"query":"Calgary weather"}}"""),
            parse("""{"name":"weather_report","args":{"location":"Calgary"}}"""),
            parse("""{"name":"device_telemetry","args":{}}"""),
            parse("""{"name":"list_manager","args":{"op":"read","list_name":"shopping"}}"""),
            parse("""{"name":"list_manager","args":{"op":"list"}}"""),
            parse("""{"name":"countdown_events","args":{"op":"read"}}""")
        )
        autoActions.forEach { action ->
            assertNotNull(action)
            assertFalse("Expected auto-execute for $action", requireNotNull(action).requiresApproval)
        }

        val gatedActions = listOf(
            parse("""{"name":"list_manager","args":{"op":"add","list_name":"shopping","item":"Milk"}}"""),
            parse("""{"name":"list_manager","args":{"op":"remove","list_name":"shopping","item":"Milk"}}"""),
            parse("""{"name":"list_manager","args":{"op":"clear","list_name":"shopping"}}"""),
            parse("""{"name":"countdown_events","args":{"op":"add","title":"Launch","date_iso":"2027-06-01"}}"""),
            parse("""{"name":"countdown_events","args":{"op":"remove","title":"Launch"}}"""),
            parse("""{"name":"set_alarm_or_timer","args":{"kind":"alarm","hour":7,"minute":30,"label":"Gym"}}"""),
            parse("""{"name":"set_alarm_or_timer","args":{"kind":"timer","seconds":300,"label":"Tea"}}"""),
            parse("""{"name":"device_control","args":{"target":"flashlight","value":"on"}}"""),
            parse("""{"name":"device_control","args":{"target":"volume","value":"50"}}"""),
            parse("""{"name":"device_control","args":{"target":"dnd","value":"off"}}"""),
            parse("""{"name":"device_control","args":{"target":"brightness","value":"80"}}"""),
            parse("""{"name":"open_app","args":{"app_name":"Spotify"}}"""),
            parse("""{"name":"comms_draft","args":{"channel":"sms","recipient":"+14035550199","body":"On my way"}}"""),
            parse("""{"name":"comms_draft","args":{"channel":"whatsapp","recipient":"+14035550199","body":"Hey"}}"""),
            parse("""{"name":"comms_draft","args":{"channel":"email","recipient":"alex@example.com","subject":"Update","body":"Done"}}"""),
            parse("""{"name":"comms_draft","args":{"channel":"call","recipient":"403-555-0199"}}"""),
            parse("""{"name":"media_control","args":{"service":"youtube","command":"search","query":"lofi beats"}}"""),
            parse("""{"name":"media_control","args":{"service":"spotify","command":"play","query":"focus"}}"""),
            parse("""{"name":"media_control","args":{"service":"media","command":"pause"}}""")
        )
        gatedActions.forEach { action ->
            assertNotNull(action)
            assertTrue("Expected Ask-First approval for $action", requireNotNull(action).requiresApproval)
        }
    }

    @Test fun tier1ParserRejectsMalformedOrOutOfBoundsArguments() {
        assertNull(parse("""{"name":"web_search","args":{}}"""))
        assertNull(parse("""{"name":"weather_report","args":{"location":"   "}}"""))
        assertNull(parse("""{"name":"device_telemetry","args":{"extra":true}}"""))
        assertNull(parse("""{"name":"list_manager","args":{"op":"add","list_name":"shopping"}}"""))
        assertNull(parse("""{"name":"list_manager","args":{"op":"clear"}}"""))
        assertNull(parse("""{"name":"countdown_events","args":{"op":"add","title":"Trip","date_iso":"not-a-date"}}"""))
        assertNull(parse("""{"name":"set_alarm_or_timer","args":{"kind":"alarm","hour":24,"minute":0}}"""))
        assertNull(parse("""{"name":"set_alarm_or_timer","args":{"kind":"timer","seconds":0}}"""))
        assertNull(parse("""{"name":"set_alarm_or_timer","args":{"kind":"alarm","hour":7,"minute":30,"seconds":10}}"""))
        assertNull(parse("""{"name":"device_control","args":{"target":"flashlight","value":"strobe"}}"""))
        assertNull(parse("""{"name":"device_control","args":{"target":"volume","value":"101"}}"""))
        assertNull(parse("""{"name":"device_control","args":{"target":"brightness","value":"2"}}"""))
        assertNull(parse("""{"name":"comms_draft","args":{"channel":"email","recipient":"not-an-email"}}"""))
        assertNull(parse("""{"name":"comms_draft","args":{"channel":"call","recipient":"12","body":"hi"}}"""))
        assertNull(parse("""{"name":"media_control","args":{"service":"youtube","command":"search"}}"""))
        assertNull(parse("""{"name":"media_control","args":{"service":"media","command":"pause","query":"extra"}}"""))
    }

    @Test fun reviewCopyNeverClaimsSilentSend() {
        val sms = requireNotNull(parse("""{"name":"comms_draft","args":{"channel":"sms","recipient":"+14035550199","body":"Hi"}}"""))
        val (title, detail) = PhoneTools.reviewCopy(sms)
        assertEquals("Open SMS draft?", title)
        assertTrue(detail.contains("will not send automatically"))

        val call = requireNotNull(parse("""{"name":"comms_draft","args":{"channel":"call","recipient":"+14035550199"}}"""))
        val (callTitle, callDetail) = PhoneTools.reviewCopy(call)
        assertEquals("Open phone dialer?", callTitle)
        assertTrue(callDetail.contains("will not place call automatically"))
    }

    @Test fun countdownParsingAndFormattingHandleDates() {
        val epoch = parseCountdownEpochMs("2027-01-10", ZoneOffset.UTC)
        assertNotNull(epoch)
        val now = requireNotNull(epoch) - (3L * 24 + 5L) * 3_600_000L
        assertEquals("in 3d 5h", formatCountdownRemaining(epoch, now))
        assertEquals("2d ago", formatCountdownRemaining(now, now + 2L * 24 * 3_600_000L))
        assertNull(parseCountdownEpochMs("bad-date", ZoneOffset.UTC))
    }

    @Test fun weatherClientParsesOpenMeteoGeocodingAndForecast() = runBlocking {
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val req = chain.request()
            val body = when (req.url.host) {
                "geocoding-api.open-meteo.com" -> """{"results":[{"name":"Calgary","admin1":"Alberta","country":"Canada","latitude":51.0447,"longitude":-114.0719}]}"""
                "api.open-meteo.com" -> """{"current":{"temperature_2m":12.4,"apparent_temperature":10.1,"relative_humidity_2m":48,"wind_speed_10m":15.2,"weather_code":2},"daily":{"temperature_2m_max":[16.0],"temperature_2m_min":[3.2],"precipitation_probability_max":[20]}}"""
                else -> fail("Unexpected host ${req.url.host}").let { "" }
            }
            Response.Builder().request(req).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body(body.toResponseBody("application/json".toMediaType())).build()
        }.build()

        val report = WeatherClient(client).forecast("Calgary")
        assertTrue(report.contains("Calgary, Alberta, Canada"))
        assertTrue(report.contains("Partly cloudy"))
        assertTrue(report.contains("12°C"))
        assertTrue(report.contains("High 16°C / Low 3°C"))
        assertTrue(report.contains("Precip chance 20%"))
    }
}
