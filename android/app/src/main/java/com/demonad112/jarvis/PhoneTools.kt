package com.demonad112.jarvis

import android.content.Intent
import android.net.Uri
import android.provider.AlarmClock
import android.provider.Settings
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale

internal enum class ListOp { Read, List, Add, Remove, Clear }

internal enum class CountdownOp { Read, Add, Remove }

internal enum class AlarmKind { Alarm, Timer }

internal enum class DeviceControlTarget { Flashlight, Volume, Dnd, Brightness }

internal enum class CommsChannel { Sms, WhatsApp, Email, Call }

internal enum class MediaService(val label: String) {
    YouTube("YouTube"),
    Spotify("Spotify"),
    Media("Media")
}

internal enum class MediaCommand { Search, Play, Pause, Next, Previous }

internal enum class CalendarOp { Read, Create }

internal enum class HomeAssistantOp { States, CallService }

internal enum class ObsidianOp { List, Read, Search, Append }

internal enum class ApprovalCategory(val label: String, val description: String) {
    ReadOnly("Read-only", "Battery, network, weather, web search, and reading lists or countdowns"),
    HardwareControls("Hardware controls", "Flashlight, volume, brightness, Do Not Disturb, and media keys"),
    AlarmsAndReminders("Alarms & reminders", "Alarms, timers, one-time reminders, and notification alerts"),
    ListsAndCountdowns("Lists & countdowns", "Adding, removing, or clearing local lists and countdowns"),
    AppLaunch("App launch", "Opening local apps, media search, Maps, or Android Settings"),
    OutboundLocked("Outbound & external", "Calls, message replies, SMS, WhatsApp and email drafts, share sheet, calendar, and smart home")
}

internal enum class InputSource { Voice, Text }

internal val AUTO_SAFE_CATEGORIES: Set<ApprovalCategory> = setOf(
    ApprovalCategory.HardwareControls,
    ApprovalCategory.AlarmsAndReminders,
    ApprovalCategory.ListsAndCountdowns
)

internal val CONFIGURABLE_APPROVAL_CATEGORIES: List<ApprovalCategory> = listOf(
    ApprovalCategory.HardwareControls,
    ApprovalCategory.AlarmsAndReminders,
    ApprovalCategory.ListsAndCountdowns,
    ApprovalCategory.AppLaunch
)

internal fun sanitizeAutoApproveCategories(categories: Set<ApprovalCategory>): Set<ApprovalCategory> =
    categories.filterTo(mutableSetOf()) {
        it != ApprovalCategory.ReadOnly && it != ApprovalCategory.OutboundLocked
    }

internal fun shouldAutoApprove(
    action: Action,
    enabledCategories: Set<ApprovalCategory>,
    voiceOnly: Boolean,
    source: InputSource,
    usedUntrustedContentThisTurn: Boolean
): Boolean {
    if (!action.requiresApproval || action.approvalCategory == ApprovalCategory.ReadOnly) {
        return true
    }
    if (action.approvalCategory == ApprovalCategory.OutboundLocked) {
        return false
    }
    if (usedUntrustedContentThisTurn) {
        return false
    }
    // Clearing a whole list cannot be undone, so no setting skips the question.
    if (action is Action.ListManager && action.op == ListOp.Clear) {
        return false
    }
    if (action is Action.NotificationAlert && action.op == AlertOp.Clear) {
        return false
    }
    if (voiceOnly && source != InputSource.Voice) {
        return false
    }
    return action.approvalCategory in enabledCategories
}

/** True when the result can hold text written by someone else, who could ask for an action in it. */
internal val Action.readsUntrustedContent: Boolean
    get() = when (this) {
        is Action.WebSearch, is Action.NotificationReader, is Action.DocumentReview,
        is Action.ContactsLookup, Action.NetworkCheck, Action.Briefing, is Action.ReplyMessage -> true
        is Action.ObsidianVault -> op == ObsidianOp.Read || op == ObsidianOp.Search
        is Action.CalendarControl -> op == CalendarOp.Read
        is Action.HomeAssistant -> op == HomeAssistantOp.States
        else -> false
    }

internal fun formatApprovalPolicySummary(
    enabledCategories: Set<ApprovalCategory>,
    voiceOnly: Boolean
): String {
    val sanitized = sanitizeAutoApproveCategories(enabledCategories)
    if (sanitized.isEmpty()) return "Ask first"
    val suffix = if (voiceOnly) " (voice)" else ""
    return when (sanitized) {
        AUTO_SAFE_CATEGORIES -> "Auto-Safe$suffix"
        CONFIGURABLE_APPROVAL_CATEGORIES.toSet() -> "All local$suffix"
        else -> "Custom · ${sanitized.size}$suffix"
    }
}

internal sealed interface Action {
    val requiresApproval: Boolean
    val approvalCategory: ApprovalCategory

    // Auto-execute (read-only)
    data object Battery : Action {
        override val requiresApproval = false
        override val approvalCategory = ApprovalCategory.ReadOnly
    }
    data object CurrentTime : Action {
        override val requiresApproval = false
        override val approvalCategory = ApprovalCategory.ReadOnly
    }
    data class WebSearch(val query: String) : Action {
        override val requiresApproval = false
        override val approvalCategory = ApprovalCategory.ReadOnly
    }
    data class WeatherReport(val location: String) : Action {
        override val requiresApproval = false
        override val approvalCategory = ApprovalCategory.ReadOnly
    }
    data object DeviceTelemetry : Action {
        override val requiresApproval = false
        override val approvalCategory = ApprovalCategory.ReadOnly
    }
    data object NetworkCheck : Action {
        override val requiresApproval = false
        override val approvalCategory = ApprovalCategory.ReadOnly
    }
    data object Briefing : Action {
        override val requiresApproval = false
        override val approvalCategory = ApprovalCategory.ReadOnly
    }
    data class ContactsLookup(val query: String) : Action {
        override val requiresApproval = false
        override val approvalCategory = ApprovalCategory.ReadOnly
    }
    data class NotificationReader(val limit: Int) : Action {
        override val requiresApproval = false
        override val approvalCategory = ApprovalCategory.ReadOnly
    }
    data class DocumentReview(val prompt: String) : Action {
        override val requiresApproval = false
        override val approvalCategory = ApprovalCategory.ReadOnly
    }

    // Grouped tools with per-operation approval tiers
    data class ListManager(val op: ListOp, val listName: String, val item: String?) : Action {
        override val requiresApproval get() = op != ListOp.Read && op != ListOp.List
        override val approvalCategory
            get() = if (requiresApproval) ApprovalCategory.ListsAndCountdowns else ApprovalCategory.ReadOnly
    }
    data class CountdownEvents(val op: CountdownOp, val title: String?, val dateIso: String?) : Action {
        override val requiresApproval get() = op != CountdownOp.Read
        override val approvalCategory
            get() = if (requiresApproval) ApprovalCategory.ListsAndCountdowns else ApprovalCategory.ReadOnly
    }
    data class NotificationAlert(val op: AlertOp, val watch: AlertWatch?) : Action {
        override val requiresApproval get() = op != AlertOp.List
        override val approvalCategory
            get() = if (requiresApproval) ApprovalCategory.AlarmsAndReminders else ApprovalCategory.ReadOnly
    }
    data class CalendarControl(
        val op: CalendarOp,
        val daysAhead: Int?,
        val title: String?,
        val startIso: String?,
        val location: String?
    ) : Action {
        override val requiresApproval get() = op != CalendarOp.Read
        override val approvalCategory
            get() = if (requiresApproval) ApprovalCategory.OutboundLocked else ApprovalCategory.ReadOnly
    }
    data class HomeAssistant(
        val op: HomeAssistantOp,
        val entityId: String?,
        val domain: String?,
        val service: String?
    ) : Action {
        override val requiresApproval get() = op != HomeAssistantOp.States
        override val approvalCategory
            get() = if (requiresApproval) ApprovalCategory.OutboundLocked else ApprovalCategory.ReadOnly
    }
    data class ObsidianVault(
        val op: ObsidianOp,
        val noteName: String?,
        val query: String?,
        val content: String?
    ) : Action {
        override val requiresApproval get() = op == ObsidianOp.Append
        override val approvalCategory
            get() = if (requiresApproval) ApprovalCategory.OutboundLocked else ApprovalCategory.ReadOnly
    }

    // F2 Gold Approval Card required
    data class Remind(val title: String, val minutes: Int) : Action {
        override val requiresApproval = true
        override val approvalCategory = ApprovalCategory.AlarmsAndReminders
    }
    data class Maps(val query: String) : Action {
        override val requiresApproval = true
        override val approvalCategory = ApprovalCategory.AppLaunch
    }
    data object SettingsScreen : Action {
        override val requiresApproval = true
        override val approvalCategory = ApprovalCategory.AppLaunch
    }
    data class Draft(val text: String) : Action {
        override val requiresApproval = true
        override val approvalCategory = ApprovalCategory.OutboundLocked
    }
    data class SetAlarmOrTimer(
        val kind: AlarmKind,
        val hour: Int?,
        val minute: Int?,
        val seconds: Int?,
        val label: String?
    ) : Action {
        override val requiresApproval = true
        override val approvalCategory = ApprovalCategory.AlarmsAndReminders
    }
    data class DeviceControl(val target: DeviceControlTarget, val value: String) : Action {
        override val requiresApproval = true
        override val approvalCategory = ApprovalCategory.HardwareControls
    }
    data class OpenApp(val appName: String) : Action {
        override val requiresApproval = true
        override val approvalCategory = ApprovalCategory.AppLaunch
    }
    data class CommsDraft(
        val channel: CommsChannel,
        val recipient: String,
        val subject: String?,
        val body: String?
    ) : Action {
        override val requiresApproval = true
        override val approvalCategory = ApprovalCategory.OutboundLocked
    }
    data class StartCall(val channel: CommsChannel, val name: String, val number: String) : Action {
        override val requiresApproval = true
        override val approvalCategory = ApprovalCategory.OutboundLocked
    }
    /** [target] is the conversation that was found; the question shows it, and only it gets the text. */
    data class ReplyMessage(
        val person: String,
        val app: String?,
        val text: String,
        val target: ReplyTarget? = null
    ) : Action {
        override val requiresApproval = true
        override val approvalCategory = ApprovalCategory.OutboundLocked
    }
    data class MediaControl(
        val service: MediaService,
        val command: MediaCommand,
        val query: String?
    ) : Action {
        override val requiresApproval = true
        override val approvalCategory
            get() = when (command) {
                MediaCommand.Pause, MediaCommand.Next, MediaCommand.Previous -> ApprovalCategory.HardwareControls
                MediaCommand.Search, MediaCommand.Play -> ApprovalCategory.AppLaunch
            }
    }
}

internal object PhoneTools {
    private data class FieldSpec(
        val name: String,
        val type: String,
        val enumValues: List<String> = emptyList()
    )

    private fun field(spec: FieldSpec) = JSONObject().put("type", spec.type).apply {
        if (spec.enumValues.isNotEmpty()) put("enum", JSONArray(spec.enumValues))
    }

    private fun declaration(
        name: String,
        description: String,
        required: List<String> = emptyList(),
        vararg fields: FieldSpec
    ) = JSONObject().put("name", name).put("description", description).apply {
        if (fields.isNotEmpty()) {
            put(
                "parameters",
                JSONObject().put("type", "OBJECT")
                    .put("properties", JSONObject().apply {
                        fields.forEach { put(it.name, field(it)) }
                    })
                    .apply {
                        if (required.isNotEmpty()) put("required", JSONArray(required))
                    }
            )
        }
    }

    fun declarations(): JSONArray = JSONArray()
        .put(declaration("battery_status", "Read battery level and charging state"))
        .put(
            declaration(
                "web_search",
                "Search the web with Google Search grounding for current facts, news, or lookups",
                listOf("query"),
                FieldSpec("query", "STRING")
            )
        )
        .put(
            declaration(
                "weather_report",
                "Get current weather and today's forecast for a city or place via Open-Meteo",
                listOf("location"),
                FieldSpec("location", "STRING")
            )
        )
        .put(declaration("device_telemetry", "Read phone battery, network, storage, and RAM status"))
        .put(
            declaration(
                "list_manager",
                "Manage local lists (shopping, work, todo). Read/list run immediately; add/remove/clear ask approval.",
                listOf("op"),
                FieldSpec("op", "STRING", listOf("read", "list", "add", "remove", "clear")),
                FieldSpec("list_name", "STRING"),
                FieldSpec("item", "STRING")
            )
        )
        .put(
            declaration(
                "countdown_events",
                "Track target date countdowns. Read runs immediately; add/remove ask approval. date_iso uses YYYY-MM-DD or ISO-8601.",
                listOf("op"),
                FieldSpec("op", "STRING", listOf("read", "add", "remove")),
                FieldSpec("title", "STRING"),
                FieldSpec("date_iso", "STRING")
            )
        )
        .put(
            declaration(
                "set_reminder",
                "Schedule a one-time reminder in 1 to 10080 minutes. Ask if time is ambiguous.",
                listOf("title", "minutes"),
                FieldSpec("title", "STRING"),
                FieldSpec("minutes", "INTEGER")
            )
        )
        .put(
            declaration(
                "set_alarm_or_timer",
                "Open Android Clock to set an alarm (hour 0-23, minute 0-59) or countdown timer (seconds 1-86400).",
                listOf("kind"),
                FieldSpec("kind", "STRING", listOf("alarm", "timer")),
                FieldSpec("hour", "INTEGER"),
                FieldSpec("minute", "INTEGER"),
                FieldSpec("seconds", "INTEGER"),
                FieldSpec("label", "STRING")
            )
        )
        .put(
            declaration(
                "device_control",
                "Control flashlight (on/off), volume (0-100, up, down, mute, unmute), dnd (on/off), or brightness (5-100).",
                listOf("target", "value"),
                FieldSpec("target", "STRING", listOf("flashlight", "volume", "dnd", "brightness")),
                FieldSpec("value", "STRING")
            )
        )
        .put(
            declaration(
                "open_app",
                "Launch an installed Android app by name or package",
                listOf("app_name"),
                FieldSpec("app_name", "STRING")
            )
        )
        .put(
            declaration(
                "comms_draft",
                "Open a draft in SMS, WhatsApp, Email, or Phone dialer for the user to review and send. Never sends silently. " +
                    "Use start_call to call someone and reply_message to answer a message.",
                listOf("channel", "recipient"),
                FieldSpec("channel", "STRING", listOf("sms", "whatsapp", "email", "call")),
                FieldSpec("recipient", "STRING"),
                FieldSpec("subject", "STRING"),
                FieldSpec("body", "STRING")
            )
        )
        .put(
            declaration(
                "network_check",
                "Check the connection, response times, and the devices on the phone's own Wi-Fi by name and address"
            )
        )
        .put(
            declaration(
                "start_call",
                "Call a person after the user approves. channel phone places the call; whatsapp only opens the chat. " +
                    "Look up the number first if it is not known.",
                listOf("channel", "name", "number"),
                FieldSpec("channel", "STRING", listOf("phone", "whatsapp")),
                FieldSpec("name", "STRING"),
                FieldSpec("number", "STRING")
            )
        )
        .put(
            declaration(
                "reply_message",
                "Send a reply to a message that is still in the notifications, after the user approves. " +
                    "person is the conversation's name; app is only needed when it is in two apps.",
                listOf("person", "text"),
                FieldSpec("person", "STRING"),
                FieldSpec("app", "STRING"),
                FieldSpec("text", "STRING")
            )
        )
        .put(
            declaration(
                "media_control",
                "Open YouTube, Spotify, or media search, or send pause/next/previous media key commands.",
                listOf("service", "command"),
                FieldSpec("service", "STRING", listOf("youtube", "spotify", "media")),
                FieldSpec("command", "STRING", listOf("search", "play", "pause", "next", "previous")),
                FieldSpec("query", "STRING")
            )
        )
        .put(
            declaration(
                "open_maps",
                "Open a place search in Android Maps",
                listOf("query"),
                FieldSpec("query", "STRING")
            )
        )
        .put(declaration("open_settings", "Open the Android settings screen"))
        .put(
            declaration(
                "share_draft",
                "Open the share sheet with a draft for the user to send",
                listOf("text"),
                FieldSpec("text", "STRING")
            )
        )
        // Tier 2 gated tools
        .put(
            declaration(
                "calendar_control",
                "Read upcoming Android calendar events or open Calendar insert screen (create asks approval).",
                listOf("op"),
                FieldSpec("op", "STRING", listOf("read", "create")),
                FieldSpec("days_ahead", "INTEGER"),
                FieldSpec("title", "STRING"),
                FieldSpec("start_iso", "STRING"),
                FieldSpec("location", "STRING")
            )
        )
        .put(
            declaration(
                "contacts_lookup",
                "Look up phone numbers and emails from Android Contacts by name",
                listOf("query"),
                FieldSpec("query", "STRING")
            )
        )
        .put(
            declaration(
                "notification_reader",
                "Read recent phone notifications captured by JARVIS Notification Access",
                emptyList(),
                FieldSpec("limit", "INTEGER")
            )
        )
        .put(
            declaration(
                "notification_alerts",
                "Alert the user later, whenever a matching phone notification arrives (for example: tell me if John messages). " +
                    "add needs app, sender or word, and all that are given must match. remove takes the same fields. " +
                    "list and clear take none. Changes ask approval.",
                listOf("op"),
                FieldSpec("op", "STRING", listOf("add", "list", "remove", "clear")),
                FieldSpec("app", "STRING"),
                FieldSpec("sender", "STRING"),
                FieldSpec("word", "STRING")
            )
        )
        .put(
            declaration(
                "home_assistant",
                "Read Home Assistant entity states or call a service (call_service asks approval).",
                listOf("op"),
                FieldSpec("op", "STRING", listOf("states", "call_service")),
                FieldSpec("entity_id", "STRING"),
                FieldSpec("domain", "STRING"),
                FieldSpec("service", "STRING")
            )
        )
        .put(
            declaration(
                "obsidian_vault",
                "List, read, search, or append Markdown notes in the user-selected Obsidian vault (append asks approval).",
                listOf("op"),
                FieldSpec("op", "STRING", listOf("list", "read", "search", "append")),
                FieldSpec("note_name", "STRING"),
                FieldSpec("query", "STRING"),
                FieldSpec("content", "STRING")
            )
        )
        .put(
            declaration(
                "document_review",
                "Analyze the currently attached document or image in Chat using Gemini multimodal review",
                listOf("prompt"),
                FieldSpec("prompt", "STRING")
            )
        )

    fun parse(call: JSONObject): Action? {
        val args = call.optJSONObject("args") ?: JSONObject()

        fun onlyKeys(vararg allowed: String): Boolean {
            val set = allowed.toSet()
            val keys = args.keys()
            while (keys.hasNext()) {
                if (keys.next() !in set) return false
            }
            return true
        }

        fun string(name: String, limit: Int): String? =
            (args.opt(name) as? String)?.trim()?.takeIf { it.isNotEmpty() && it.length <= limit }

        fun optionalString(name: String, limit: Int): Pair<Boolean, String?> {
            if (!args.has(name) || args.isNull(name)) return true to null
            val value = string(name, limit) ?: return false to null
            return true to value
        }

        fun intInRange(name: String, min: Int, max: Int): Int? {
            val raw = args.opt(name)
            if (raw !is Number) return null
            val d = raw.toDouble()
            if (!d.isFinite() || d % 1.0 != 0.0 || d < min || d > max) return null
            return d.toInt()
        }

        fun optionalIntInRange(name: String, min: Int, max: Int): Pair<Boolean, Int?> {
            if (!args.has(name) || args.isNull(name)) return true to null
            val value = intInRange(name, min, max) ?: return false to null
            return true to value
        }

        return when (call.optString("name")) {
            "battery_status" -> Action.Battery.takeIf { args.length() == 0 }

            "web_search" -> string("query", 400)
                ?.takeIf { args.length() == 1 }
                ?.let { Action.WebSearch(it) }

            "weather_report" -> string("location", 120)
                ?.takeIf { args.length() == 1 }
                ?.let { Action.WeatherReport(it) }

            "device_telemetry" -> Action.DeviceTelemetry.takeIf { args.length() == 0 }

            "list_manager" -> {
                if (!onlyKeys("op", "list_name", "item")) return null
                val op = when (string("op", 16)?.lowercase(Locale.US)) {
                    "read" -> ListOp.Read
                    "list" -> ListOp.List
                    "add" -> ListOp.Add
                    "remove" -> ListOp.Remove
                    "clear" -> ListOp.Clear
                    else -> return null
                }
                val (listOk, rawList) = optionalString("list_name", 40)
                val (itemOk, item) = optionalString("item", 200)
                if (!listOk || !itemOk) return null
                val listName = rawList?.lowercase(Locale.US) ?: "todo"
                when (op) {
                    ListOp.List -> if (item != null) return null else Action.ListManager(op, "", null)
                    ListOp.Read -> if (item != null) return null else Action.ListManager(op, listName, null)
                    ListOp.Add, ListOp.Remove -> {
                        if (item == null) return null
                        Action.ListManager(op, listName, item)
                    }
                    ListOp.Clear -> {
                        if (rawList == null || item != null) return null
                        Action.ListManager(op, listName, null)
                    }
                }
            }

            "countdown_events" -> {
                if (!onlyKeys("op", "title", "date_iso")) return null
                val op = when (string("op", 16)?.lowercase(Locale.US)) {
                    "read" -> CountdownOp.Read
                    "add" -> CountdownOp.Add
                    "remove" -> CountdownOp.Remove
                    else -> return null
                }
                val (titleOk, title) = optionalString("title", 120)
                val (dateOk, dateIso) = optionalString("date_iso", 40)
                if (!titleOk || !dateOk) return null
                when (op) {
                    CountdownOp.Read -> if (title != null || dateIso != null) return null else Action.CountdownEvents(op, null, null)
                    CountdownOp.Add -> {
                        if (title == null || dateIso == null) return null
                        if (parseCountdownEpochMs(dateIso) == null) return null
                        Action.CountdownEvents(op, title, dateIso)
                    }
                    CountdownOp.Remove -> {
                        if (title == null || dateIso != null) return null
                        Action.CountdownEvents(op, title, null)
                    }
                }
            }

            "notification_alerts" -> {
                if (!onlyKeys("op", "app", "sender", "word")) return null
                val op = AlertOp.entries.firstOrNull { it.name.equals(string("op", 16), ignoreCase = true) } ?: return null
                val (appOk, app) = optionalString("app", 60)
                val (senderOk, sender) = optionalString("sender", 60)
                val (wordOk, word) = optionalString("word", 60)
                if (!appOk || !senderOk || !wordOk) return null
                alertAction(op, AlertWatch(app, sender, word))
            }

            "set_reminder" -> {
                val title = string("title", 180) ?: return null
                val minutes = intInRange("minutes", 1, 10080) ?: return null
                if (args.length() != 2) return null
                Action.Remind(title, minutes)
            }

            "set_alarm_or_timer" -> {
                if (!onlyKeys("kind", "hour", "minute", "seconds", "label")) return null
                val kind = when (string("kind", 16)?.lowercase(Locale.US)) {
                    "alarm" -> AlarmKind.Alarm
                    "timer" -> AlarmKind.Timer
                    else -> return null
                }
                val (labelOk, label) = optionalString("label", 120)
                if (!labelOk) return null
                when (kind) {
                    AlarmKind.Alarm -> {
                        if (args.has("seconds") && !args.isNull("seconds")) return null
                        val hour = intInRange("hour", 0, 23) ?: return null
                        val minute = intInRange("minute", 0, 59) ?: return null
                        Action.SetAlarmOrTimer(kind, hour, minute, null, label)
                    }
                    AlarmKind.Timer -> {
                        if ((args.has("hour") && !args.isNull("hour")) ||
                            (args.has("minute") && !args.isNull("minute"))) return null
                        val seconds = intInRange("seconds", 1, 86400) ?: return null
                        Action.SetAlarmOrTimer(kind, null, null, seconds, label)
                    }
                }
            }

            "device_control" -> {
                if (!onlyKeys("target", "value") || args.length() != 2) return null
                val target = when (string("target", 20)?.lowercase(Locale.US)) {
                    "flashlight" -> DeviceControlTarget.Flashlight
                    "volume" -> DeviceControlTarget.Volume
                    "dnd" -> DeviceControlTarget.Dnd
                    "brightness" -> DeviceControlTarget.Brightness
                    else -> return null
                }
                val rawValue = when (val v = args.opt("value")) {
                    is String -> v.trim().lowercase(Locale.US)
                    is Number -> {
                        val d = v.toDouble()
                        if (!d.isFinite() || d % 1.0 != 0.0) return null
                        d.toInt().toString()
                    }
                    else -> return null
                }
                val valid = when (target) {
                    DeviceControlTarget.Flashlight, DeviceControlTarget.Dnd -> rawValue == "on" || rawValue == "off"
                    DeviceControlTarget.Volume -> rawValue in setOf("up", "down", "mute", "unmute") ||
                        rawValue.toIntOrNull()?.let { it in 0..100 } == true
                    DeviceControlTarget.Brightness -> rawValue.toIntOrNull()?.let { it in 5..100 } == true
                }
                if (!valid) return null
                Action.DeviceControl(target, rawValue)
            }

            "open_app" -> string("app_name", 80)
                ?.takeIf { args.length() == 1 }
                ?.let { Action.OpenApp(it) }

            "comms_draft" -> {
                if (!onlyKeys("channel", "recipient", "subject", "body")) return null
                val channel = when (string("channel", 16)?.lowercase(Locale.US)) {
                    "sms" -> CommsChannel.Sms
                    "whatsapp" -> CommsChannel.WhatsApp
                    "email" -> CommsChannel.Email
                    "call" -> CommsChannel.Call
                    else -> return null
                }
                val recipient = string("recipient", 160) ?: return null
                val (subjectOk, subject) = optionalString("subject", 200)
                val (bodyOk, body) = optionalString("body", 2000)
                if (!subjectOk || !bodyOk) return null
                when (channel) {
                    CommsChannel.Email -> {
                        if (!recipient.contains('@') || recipient.contains(' ')) return null
                        Action.CommsDraft(channel, recipient, subject, body)
                    }
                    CommsChannel.Sms, CommsChannel.WhatsApp -> {
                        if (subject != null) return null
                        if (recipient.count(Char::isDigit) < 3) return null
                        Action.CommsDraft(channel, recipient, null, body)
                    }
                    CommsChannel.Call -> {
                        if (subject != null || body != null) return null
                        if (recipient.count(Char::isDigit) < 3) return null
                        Action.CommsDraft(channel, recipient, null, null)
                    }
                }
            }

            "network_check" -> Action.NetworkCheck.takeIf { args.length() == 0 }

            "start_call" -> {
                if (args.length() != 3) return null
                val channel = when (string("channel", 16)?.lowercase(Locale.US)) {
                    "phone" -> CommsChannel.Call
                    "whatsapp" -> CommsChannel.WhatsApp
                    else -> return null
                }
                val name = string("name", 80) ?: return null
                val number = string("number", 40)?.let(::dialableNumber) ?: return null
                Action.StartCall(channel, name, number)
            }

            "reply_message" -> {
                if (!onlyKeys("person", "app", "text")) return null
                val person = string("person", 80) ?: return null
                val text = string("text", 1000) ?: return null
                val (appOk, app) = optionalString("app", 40)
                if (!appOk) return null
                Action.ReplyMessage(person, app, text)
            }

            "media_control" -> {
                if (!onlyKeys("service", "command", "query")) return null
                val service = when (string("service", 20)?.lowercase(Locale.US)) {
                    "youtube" -> MediaService.YouTube
                    "spotify" -> MediaService.Spotify
                    "media" -> MediaService.Media
                    else -> return null
                }
                val command = when (string("command", 20)?.lowercase(Locale.US)) {
                    "search" -> MediaCommand.Search
                    "play" -> MediaCommand.Play
                    "pause" -> MediaCommand.Pause
                    "next" -> MediaCommand.Next
                    "previous" -> MediaCommand.Previous
                    else -> return null
                }
                val (queryOk, query) = optionalString("query", 200)
                if (!queryOk) return null
                if (command == MediaCommand.Search && query == null) return null
                if (command in setOf(MediaCommand.Pause, MediaCommand.Next, MediaCommand.Previous) && query != null) {
                    return null
                }
                Action.MediaControl(service, command, query)
            }

            "calendar_control" -> {
                if (!onlyKeys("op", "days_ahead", "title", "start_iso", "location")) return null
                val op = when (string("op", 16)?.lowercase(Locale.US)) {
                    "read" -> CalendarOp.Read
                    "create" -> CalendarOp.Create
                    else -> return null
                }
                val (daysOk, days) = optionalIntInRange("days_ahead", 1, 30)
                val (titleOk, title) = optionalString("title", 180)
                val (startOk, startIso) = optionalString("start_iso", 40)
                val (locOk, location) = optionalString("location", 180)
                if (!daysOk || !titleOk || !startOk || !locOk) return null
                when (op) {
                    CalendarOp.Read -> {
                        if (title != null || startIso != null || location != null) return null
                        Action.CalendarControl(op, days ?: 7, null, null, null)
                    }
                    CalendarOp.Create -> {
                        if (title == null) return null
                        if (startIso != null && parseCountdownEpochMs(startIso) == null) return null
                        Action.CalendarControl(op, null, title, startIso, location)
                    }
                }
            }

            "contacts_lookup" -> string("query", 80)
                ?.takeIf { args.length() == 1 }
                ?.let { Action.ContactsLookup(it) }

            "notification_reader" -> {
                if (!onlyKeys("limit")) return null
                val (limitOk, limit) = optionalIntInRange("limit", 1, 20)
                if (!limitOk) return null
                Action.NotificationReader(limit ?: 8)
            }

            "home_assistant" -> {
                if (!onlyKeys("op", "entity_id", "domain", "service")) return null
                val op = when (string("op", 20)?.lowercase(Locale.US)) {
                    "states" -> HomeAssistantOp.States
                    "call_service" -> HomeAssistantOp.CallService
                    else -> return null
                }
                val (entityOk, entityId) = optionalString("entity_id", 120)
                val (domainOk, domain) = optionalString("domain", 60)
                val (serviceOk, service) = optionalString("service", 60)
                if (!entityOk || !domainOk || !serviceOk) return null
                val safeId = Regex("^[a-z0-9_]+(\\.[a-z0-9_]+)?$")
                when (op) {
                    HomeAssistantOp.States -> {
                        if (domain != null || service != null) return null
                        if (entityId != null && !safeId.matches(entityId)) return null
                        Action.HomeAssistant(op, entityId, null, null)
                    }
                    HomeAssistantOp.CallService -> {
                        if (domain == null || service == null) return null
                        val tokenPattern = Regex("^[a-z0-9_]+$")
                        if (!tokenPattern.matches(domain) || !tokenPattern.matches(service)) return null
                        if (entityId != null && !safeId.matches(entityId)) return null
                        Action.HomeAssistant(op, entityId, domain, service)
                    }
                }
            }

            "obsidian_vault" -> {
                if (!onlyKeys("op", "note_name", "query", "content")) return null
                val op = when (string("op", 16)?.lowercase(Locale.US)) {
                    "list" -> ObsidianOp.List
                    "read" -> ObsidianOp.Read
                    "search" -> ObsidianOp.Search
                    "append" -> ObsidianOp.Append
                    else -> return null
                }
                val (nameOk, noteName) = optionalString("note_name", 120)
                val (queryOk, query) = optionalString("query", 120)
                val (contentOk, content) = optionalString("content", 4000)
                if (!nameOk || !queryOk || !contentOk) return null
                when (op) {
                    ObsidianOp.List -> if (noteName != null || query != null || content != null) return null else Action.ObsidianVault(op, null, null, null)
                    ObsidianOp.Read -> if (noteName == null || query != null || content != null) return null else Action.ObsidianVault(op, noteName, null, null)
                    ObsidianOp.Search -> if (query == null || noteName != null || content != null) return null else Action.ObsidianVault(op, null, query, null)
                    ObsidianOp.Append -> if (noteName == null || content == null || query != null) return null else Action.ObsidianVault(op, noteName, null, content)
                }
            }

            "document_review" -> string("prompt", 1000)
                ?.takeIf { args.length() == 1 }
                ?.let { Action.DocumentReview(it) }

            "open_maps" -> string("query", 200)?.takeIf { args.length() == 1 }?.let { Action.Maps(it) }
            "open_settings" -> Action.SettingsScreen.takeIf { args.length() == 0 }
            "share_draft" -> string("text", 2000)?.takeIf { args.length() == 1 }?.let { Action.Draft(it) }
            else -> null
        }
    }

    fun reviewCopy(action: Action, reminder: Reminder? = null, dueLabel: String? = null): Pair<String, String> =
        when (action) {
            is Action.Remind -> "Schedule reminder?" to buildString {
                append(action.title)
                if (!dueLabel.isNullOrBlank()) {
                    append("\n")
                    append(dueLabel)
                }
                if (reminder != null) {
                    append(if (reminder.exact) "\nExact notification" else "\nApproximate notification")
                }
            }
            is Action.Maps -> "Open on this phone?" to "Open Maps for ${action.query}"
            Action.SettingsScreen -> "Open on this phone?" to "Open Android settings"
            is Action.Draft -> "Open share draft?" to action.text
            is Action.ListManager -> when (action.op) {
                ListOp.Add -> "Update list?" to "Add \"${action.item}\" to ${action.listName} list"
                ListOp.Remove -> "Update list?" to "Remove \"${action.item}\" from ${action.listName} list"
                ListOp.Clear -> "Clear list?" to "Clear all items from ${action.listName} list"
                ListOp.Read -> "Read list?" to "Read ${action.listName} list"
                ListOp.List -> "Read lists?" to "List all saved lists"
            }
            is Action.CountdownEvents -> when (action.op) {
                CountdownOp.Add -> "Add countdown?" to "${action.title} (${action.dateIso})"
                CountdownOp.Remove -> "Remove countdown?" to "Remove countdown \"${action.title}\""
                CountdownOp.Read -> "Read countdowns?" to "List saved countdowns"
            }
            is Action.SetAlarmOrTimer -> when (action.kind) {
                AlarmKind.Alarm -> {
                    val time = String.format(Locale.US, "%02d:%02d", action.hour ?: 0, action.minute ?: 0)
                    val labelPart = action.label?.let { " — $it" }.orEmpty()
                    "Set alarm?" to "Alarm for $time$labelPart"
                }
                AlarmKind.Timer -> {
                    val secs = action.seconds ?: 0
                    val mins = secs / 60
                    val rem = secs % 60
                    val span = if (mins > 0 && rem > 0) "${mins}m ${rem}s"
                    else if (mins > 0) "${mins}m" else "${secs}s"
                    val labelPart = action.label?.let { " — $it" }.orEmpty()
                    "Set timer?" to "Timer for $span$labelPart"
                }
            }
            is Action.DeviceControl -> when (action.target) {
                DeviceControlTarget.Flashlight -> "Change device control?" to "Turn flashlight ${action.value}"
                DeviceControlTarget.Volume -> "Change device control?" to "Set media volume: ${action.value}"
                DeviceControlTarget.Dnd -> "Change device control?" to "Turn Do Not Disturb ${action.value}"
                DeviceControlTarget.Brightness -> "Change device control?" to
                    if (action.value.toIntOrNull() == null) "Turn screen brightness ${action.value}"
                    else "Set screen brightness to ${action.value}%"
            }
            is Action.OpenApp -> "Open app?" to "Launch ${action.appName}"
            is Action.CommsDraft -> when (action.channel) {
                CommsChannel.Sms -> "Open SMS draft?" to buildString {
                    append("To: ${action.recipient}")
                    action.body?.let { append("\n$it") }
                    append("\n(Opens messaging app — will not send automatically)")
                }
                CommsChannel.WhatsApp -> "Open WhatsApp draft?" to buildString {
                    append("To: ${action.recipient}")
                    action.body?.let { append("\n$it") }
                    append("\n(Opens WhatsApp — will not send automatically)")
                }
                CommsChannel.Email -> "Open email draft?" to buildString {
                    append("To: ${action.recipient}")
                    action.subject?.let { append("\nSubject: $it") }
                    action.body?.let { append("\n$it") }
                    append("\n(Opens mail app — will not send automatically)")
                }
                CommsChannel.Call -> "Open phone dialer?" to "Dial ${action.recipient}\n(Opens dialer — will not place call automatically)"
            }
            is Action.StartCall ->
                if (action.channel == CommsChannel.WhatsApp) "Open WhatsApp chat?" to
                    "${action.name}\n${action.number}\n(WhatsApp doesn't let other apps start the call)"
                else "Call now?" to "${action.name}\n${action.number}"
            is Action.ReplyMessage -> "Send this reply?" to
                "To: ${action.target?.label ?: action.person}\n${action.text}\n(Sent as soon as you approve)"
            is Action.MediaControl -> when (action.command) {
                MediaCommand.Pause -> "Control media?" to "Play / pause active media"
                MediaCommand.Next -> "Control media?" to "Skip to next track"
                MediaCommand.Previous -> "Control media?" to "Skip to previous track"
                MediaCommand.Search, MediaCommand.Play -> "Open media?" to buildString {
                    append("Open ${action.service.label}")
                    action.query?.let { append(" for \"$it\"") }
                }
            }
            is Action.CalendarControl -> when (action.op) {
                CalendarOp.Create -> "Create calendar event?" to buildString {
                    append(action.title.orEmpty())
                    action.startIso?.let { append("\nStart: $it") }
                    action.location?.let { append("\nLocation: $it") }
                    append("\n(Opens Calendar app to confirm)")
                }
                CalendarOp.Read -> "Read calendar?" to "Read upcoming events (${action.daysAhead ?: 7} days)"
            }
            is Action.HomeAssistant -> when (action.op) {
                HomeAssistantOp.CallService -> "Run Home Assistant action?" to buildString {
                    append("${action.domain}.${action.service}")
                    action.entityId?.let { append("\nEntity: $it") }
                }
                HomeAssistantOp.States -> "Read Home Assistant?" to (action.entityId ?: "Read entity states")
            }
            is Action.ObsidianVault -> when (action.op) {
                ObsidianOp.Append -> "Write to Obsidian vault?" to "Append to \"${action.noteName}\":\n${action.content?.take(200).orEmpty()}"
                ObsidianOp.List -> "List Obsidian notes?" to "List notes in vault"
                ObsidianOp.Read -> "Read Obsidian note?" to "Read \"${action.noteName}\""
                ObsidianOp.Search -> "Search Obsidian vault?" to "Search for \"${action.query}\""
            }
            is Action.NotificationAlert -> alertReviewCopy(action)
            is Action.ContactsLookup -> "Look up contact?" to action.query
            is Action.NotificationReader -> "Read notifications?" to "Read up to ${action.limit} recent notifications"
            is Action.DocumentReview -> "Review document?" to action.prompt
            Action.Battery -> "Read device status?" to "Read battery status"
            Action.NetworkCheck -> "Check the network?" to "Read the connection and the devices on your Wi-Fi"
            Action.Briefing -> "Read your briefing?" to "Read events, weather, reminders and the number of notifications"
            Action.CurrentTime -> "Read the time?" to "Read the phone's clock"
            is Action.WebSearch -> "Search the web?" to action.query
            is Action.WeatherReport -> "Check weather?" to "Weather for ${action.location}"
            Action.DeviceTelemetry -> "Read device telemetry?" to "Read battery, network, storage, and RAM"
        }

    fun intent(action: Action): Intent? = when (action) {
        is Action.Maps -> Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=" + Uri.encode(action.query)))
        Action.SettingsScreen -> Intent(Settings.ACTION_SETTINGS)
        is Action.Draft -> Intent.createChooser(Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, action.text)
        }, null)
        is Action.SetAlarmOrTimer -> when (action.kind) {
            AlarmKind.Alarm -> Intent(AlarmClock.ACTION_SET_ALARM).apply {
                putExtra(AlarmClock.EXTRA_HOUR, requireNotNull(action.hour))
                putExtra(AlarmClock.EXTRA_MINUTES, requireNotNull(action.minute))
                putExtra(AlarmClock.EXTRA_SKIP_UI, false)
                action.label?.let { putExtra(AlarmClock.EXTRA_MESSAGE, it) }
            }
            AlarmKind.Timer -> Intent(AlarmClock.ACTION_SET_TIMER).apply {
                putExtra(AlarmClock.EXTRA_LENGTH, requireNotNull(action.seconds))
                putExtra(AlarmClock.EXTRA_SKIP_UI, false)
                action.label?.let { putExtra(AlarmClock.EXTRA_MESSAGE, it) }
            }
        }
        is Action.CommsDraft -> when (action.channel) {
            CommsChannel.Sms -> Intent(
                Intent.ACTION_SENDTO,
                Uri.parse("smsto:" + Uri.encode(action.recipient))
            ).apply {
                action.body?.let { putExtra("sms_body", it) }
            }
            CommsChannel.Email -> Intent(
                Intent.ACTION_SENDTO,
                Uri.parse("mailto:" + Uri.encode(action.recipient))
            ).apply {
                action.subject?.let { putExtra(Intent.EXTRA_SUBJECT, it) }
                action.body?.let { putExtra(Intent.EXTRA_TEXT, it) }
            }
            CommsChannel.Call -> Intent(
                Intent.ACTION_DIAL,
                Uri.parse("tel:" + Uri.encode(action.recipient))
            )
            CommsChannel.WhatsApp -> {
                val digits = action.recipient.filter(Char::isDigit)
                val base = "https://wa.me/$digits"
                val uri = if (!action.body.isNullOrBlank()) {
                    Uri.parse("$base?text=" + Uri.encode(action.body))
                } else {
                    Uri.parse(base)
                }
                Intent(Intent.ACTION_VIEW, uri)
            }
        }
        is Action.CalendarControl -> if (action.op == CalendarOp.Create) {
            calendarInsertIntent(
                title = requireNotNull(action.title),
                startEpochMs = action.startIso?.let(::parseCountdownEpochMs),
                location = action.location
            )
        } else null
        else -> null
    }
}
