package com.demonad112.jarvis

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class MobileBridgeTest {
    private fun parse(json: String) = PhoneTools.parse(JSONObject(json))

    @Test fun bridgeUrlValidatorAllowsWssAndPrivateLanWsOnly() {
        assertTrue(isAllowedBridgeUrl("wss://pc.example.com:8765"))
        assertTrue(isAllowedBridgeUrl("wss://192.168.1.40:8765"))
        assertTrue(isAllowedBridgeUrl("ws://127.0.0.1:8765"))
        assertTrue(isAllowedBridgeUrl("ws://192.168.1.40:8765"))
        assertTrue(isAllowedBridgeUrl("ws://100.64.0.12:8765"))
        assertTrue(isAllowedBridgeUrl("ws://desktop.tail1234.ts.net:8765"))
        assertTrue(isAllowedBridgeUrl("ws://jarvis.local:8765"))

        assertFalse(isAllowedBridgeUrl("ws://example.com:8765"))
        assertFalse(isAllowedBridgeUrl("https://pc.example.com:8765"))
        assertFalse(isAllowedBridgeUrl("http://192.168.1.40:8765"))
        assertFalse(isAllowedBridgeUrl(""))
    }

    @Test fun windowsCompanionAlwaysRequiresApprovalAndValidatesArgs() {
        val action = parse(
            """{"name":"windows_companion","args":{"tool_name":"system_status","args_json":"{}"}}"""
        ) as? Action.WindowsCompanion
        assertNotNull(action)
        assertTrue(requireNotNull(action).requiresApproval)
        assertEquals("system_status", action.toolName)
        assertEquals("{}", action.argsJson)

        val noArgs = parse("""{"name":"windows_companion","args":{"tool_name":"open_app"}}""") as? Action.WindowsCompanion
        assertNotNull(noArgs)
        assertEquals("{}", requireNotNull(noArgs).argsJson)
        assertTrue(noArgs.requiresApproval)

        val (title, detail) = PhoneTools.reviewCopy(noArgs)
        assertEquals("Run on Windows JARVIS?", title)
        assertTrue(detail.contains("open_app"))

        // Reject invalid tool names, extra keys, or non-object JSON args
        assertNull(parse("""{"name":"windows_companion","args":{}}"""))
        assertNull(parse("""{"name":"windows_companion","args":{"tool_name":"BAD TOOL!"}}"""))
        assertNull(parse("""{"name":"windows_companion","args":{"tool_name":"system_status","args_json":"[1,2]"}}"""))
        assertNull(parse("""{"name":"windows_companion","args":{"tool_name":"system_status","args_json":"not-json"}}"""))
        assertNull(parse("""{"name":"windows_companion","args":{"tool_name":"system_status","extra":"nope"}}"""))
    }
}
