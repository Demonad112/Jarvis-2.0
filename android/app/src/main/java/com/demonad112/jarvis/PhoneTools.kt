package com.demonad112.jarvis

import android.content.Intent
import android.net.Uri
import android.provider.Settings
import org.json.JSONArray
import org.json.JSONObject

internal sealed interface Action {
    data object Battery : Action
    data class Remind(val title: String, val minutes: Int) : Action
    data class Maps(val query: String) : Action
    data object SettingsScreen : Action
    data class Draft(val text: String) : Action
}

internal object PhoneTools {
    private fun field(type: String) = JSONObject().put("type", type)
    private fun declaration(name: String, description: String, vararg fields: Pair<String, String>) =
        JSONObject().put("name", name).put("description", description).apply {
            if (fields.isNotEmpty()) {
                put("parameters", JSONObject().put("type", "OBJECT")
                    .put("properties", JSONObject().apply {
                        fields.forEach { (name, type) -> put(name, field(type)) }
                    }).put("required", JSONArray(fields.map { it.first })))
            }
        }

    fun declarations() = JSONArray()
        .put(declaration("battery_status", "Read battery level and charging state"))
        .put(declaration("set_reminder", "Schedule a one-time reminder in 1 to 10080 minutes. Ask if time is ambiguous.",
            "title" to "STRING", "minutes" to "INTEGER"))
        .put(declaration("open_maps", "Open a place search in Android Maps", "query" to "STRING"))
        .put(declaration("open_settings", "Open the Android settings screen"))
        .put(declaration("share_draft", "Open the share sheet with a draft for the user to send", "text" to "STRING"))

    fun parse(call: JSONObject): Action? {
        val args = call.optJSONObject("args") ?: JSONObject()
        fun string(name: String, limit: Int): String? =
            (args.opt(name) as? String)?.trim()?.takeIf { it.isNotEmpty() && it.length <= limit }
        return when (call.optString("name")) {
            "battery_status" -> Action.Battery.takeIf { args.length() == 0 }
            "set_reminder" -> {
                val title = string("title", 180) ?: return null
                val minutes = (args.opt("minutes") as? Number)?.toDouble() ?: return null
                if (args.length() != 2 || minutes !in 1.0..10080.0 || minutes % 1 != 0.0) return null
                Action.Remind(title, minutes.toInt())
            }
            "open_maps" -> string("query", 200)?.takeIf { args.length() == 1 }?.let { Action.Maps(it) }
            "open_settings" -> Action.SettingsScreen.takeIf { args.length() == 0 }
            "share_draft" -> string("text", 2000)?.takeIf { args.length() == 1 }?.let { Action.Draft(it) }
            else -> null
        }
    }

    fun intent(action: Action): Intent? = when (action) {
        is Action.Maps -> Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=" + Uri.encode(action.query)))
        Action.SettingsScreen -> Intent(Settings.ACTION_SETTINGS)
        is Action.Draft -> Intent.createChooser(Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, action.text)
        }, null)
        else -> null
    }
}
