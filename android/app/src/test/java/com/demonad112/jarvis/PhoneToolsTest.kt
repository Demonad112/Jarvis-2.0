package com.demonad112.jarvis

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class PhoneToolsTest {
    @Test fun onlyTypedBoundedActionsAreAccepted() {
        fun parse(json: String) = PhoneTools.parse(JSONObject(json))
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
}
