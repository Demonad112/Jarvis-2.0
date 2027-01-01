package com.demonad112.jarvis

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.SystemClock
import android.service.notification.StatusBarNotification
import org.json.JSONArray
import org.json.JSONObject
import java.text.Normalizer
import java.util.Locale

internal enum class AlertOp { Add, List, Remove, Clear }

/** What to wait for. A notification matches when every part that is set matches. */
internal data class AlertWatch(val app: String? = null, val sender: String? = null, val word: String? = null) {
    val parts get() = listOfNotNull(app, sender, word)
}

/** One action, or null when its parts don't fit the operation. */
internal fun alertAction(op: AlertOp, watch: AlertWatch = AlertWatch()): Action.NotificationAlert? = when (op) {
    AlertOp.Add, AlertOp.Remove -> Action.NotificationAlert(op, watch).takeIf {
        watch.parts.isNotEmpty() && watch.parts.all { part -> part.any(Char::isLetterOrDigit) }
    }
    AlertOp.List, AlertOp.Clear -> Action.NotificationAlert(op, null).takeIf { watch.parts.isEmpty() }
}

// Matching

private val accents = Regex("""\p{Mn}+""")
private val spaces = Regex("""\s+""")

private fun plain(text: String): String = Normalizer.normalize(text, Normalizer.Form.NFD)
    .replace(accents, "").replace('\u2019', '\'').replace(spaces, " ").trim().lowercase(Locale.ROOT)

/** Whole words only, so that "John" does not find "Johnson". Both texts are [plain]. */
private fun hasPhrase(text: String, phrase: String, ending: String = ""): Boolean = phrase.isNotEmpty() &&
    Regex("""(?<![\p{L}\p{N}])${Regex.escape(phrase)}$ending(?![\p{L}\p{N}])""").containsMatchIn(text)

/** The person's name is in the title, or before a colon in the text of a group chat. */
internal fun AlertWatch.matches(appLabel: String, title: String, text: String): Boolean {
    val label = plain(appLabel)
    val heading = plain(title)
    val body = plain(text)
    return parts.isNotEmpty() &&
        (app == null || hasPhrase(label, plain(app))) &&
        (sender == null || plain(sender).let { hasPhrase(heading, it) || body.startsWith("$it:") || label == it }) &&
        (word == null || plain(word).let { hasPhrase(heading, it, "s?") || hasPhrase(body, it, "s?") })
}

/** Lets each notification through once. Android reposts unchanged ones; new text in one counts as new. */
internal class AlertOnce {
    private class Seen(val content: Int, var removedAt: Long? = null)

    private val seen = LinkedHashMap<String, Seen>()

    fun isNew(key: String, title: String, text: String, now: Long): Boolean {
        val content = (title to text).hashCode()
        val before = seen.remove(key)
        seen[key] = Seen(content)
        if (seen.size > MAX_SEEN) seen.remove(seen.keys.first())
        // An app may remove a notification and put the same one back at once.
        return before == null || before.content != content ||
            before.removedAt?.let { now - it > PUT_BACK_MS } == true
    }

    fun removed(key: String, now: Long) {
        seen[key]?.removedAt = now
    }

    private companion object {
        const val MAX_SEEN = 200
        const val PUT_BACK_MS = 10_000L
    }
}

/** The watches without each one that holds all parts of [unwanted], in whichever field. */
internal fun withoutAlert(watches: List<AlertWatch>, unwanted: AlertWatch): List<AlertWatch> =
    watches.filterNot { it.parts.map(::plain).containsAll(unwanted.parts.map(::plain)) }

// Words

/** For example: notifications from John on WhatsApp that mention "meeting" */
internal fun AlertWatch.describe(): String = buildString {
    append("notifications")
    sender?.let { append(" from $it") }
    app?.let { append(if (sender == null) " from $it" else " on $it") }
    word?.let { append(" that mention \"$it\"") }
}

/** Holds the person's own words and the app's name, never the notification's text. */
internal fun alertLine(watch: AlertWatch, appLabel: String): String = buildString {
    append("New $appLabel notification")
    watch.sender?.takeIf { plain(it) != plain(appLabel) }?.let { append(" from $it") }
    watch.word?.let { append(" that mentions $it") }
    append(".")
}

internal fun alertReviewCopy(action: Action.NotificationAlert): Pair<String, String> = when (action.op) {
    AlertOp.Add -> "Add notification alert?" to "Alert you about ${action.watch?.describe()}"
    AlertOp.Remove -> "Remove notification alert?" to "Stop alerts for ${action.watch?.parts?.joinToString(", ")}"
    AlertOp.Clear -> "Remove all notification alerts?" to "Stop every notification alert"
    AlertOp.List -> "Read notification alerts?" to "List notification alerts"
}

// Commands without internet, see InstantCommands

private val KNOWN_APPS = listOf(
    "WhatsApp", "Gmail", "Messenger", "Telegram", "Signal", "Instagram", "Discord", "Slack", "Teams",
    "Microsoft Teams", "Outlook", "Facebook", "Snapchat", "Google Chat", "Google Messages"
)

// A name or topic with one of these in it says more than a name, so Gemini should read the sentence.
private val NOT_A_NAME = setOf(
    "on", "in", "at", "by", "before", "after", "during", "about", "if", "when", "while", "with", "for", "to",
    "from", "not", "only", "mention", "mentions", "i", "me", "my", "you", "your", "he", "she", "they", "him", "her",
    "them", "his", "their", "it", "its", "we", "us", "our", "this", "that", "these", "those", "there", "who",
    "anyone", "anybody", "someone", "somebody", "everyone", "nobody", "something", "anything"
)
private val ANYONE = setOf("anyone", "anybody", "someone", "somebody")
private val ANY_NOTIFICATION = Regex("(?:an?|any) (?:new )?(?:notification|message|text|email)", RegexOption.IGNORE_CASE)

private fun whole(pattern: String) = Regex("^(?:$pattern)$", RegexOption.IGNORE_CASE)

private const val WAIT = "(?:(?:tell|alert|notify) me|let me know) (?:if|when|whenever)"
private const val SENDS = "(?:messages|texts|emails|writes|sends(?: me)? an? (?:message|text|email))(?: to)?(?: me)?"
private const val ALERTS = "(?:the |my )?(?:notification )?alerts"

private val someoneSends = whole("$WAIT (.+?) $SENDS(?: (?:on|in) (.+))?")
private val iGet = whole(
    "$WAIT i (?:get|receive) an? (?:new )?(?:text (?=message))?(?:(\\S+) )?" +
        "(?:message|text|email|notification)(?: from (.+?))?(?: (?:on|in) (.+))?"
)
private val mentions = whole("$WAIT (.+?) mentions (.+)")
private val listAlerts = whole(
    "(?:list|show|read)(?: me)?(?: all)? $ALERTS|what (?:notification )?alerts (?:do i have|are set)|what are you watching for"
)
private val clearAlerts = whole("(?:stop|cancel|remove|delete|clear) (?:all(?: of)? )?$ALERTS")
private val stopAlerts = whole(
    "(?:stop|cancel|remove|delete) (?:the |my )?(?:notification )?alerts? (?:for|about|from) (.+)|" +
        "stop (?:telling|alerting|notifying) me (?:about|if|when|whenever) (.+?)(?: $SENDS)?"
)

private fun knownApp(text: String) = KNOWN_APPS.firstOrNull { it.equals(text, ignoreCase = true) }

private fun name(text: String, article: String): String? = text
    .replace(Regex("^(?:$article) ", RegexOption.IGNORE_CASE), "")
    .takeIf { name ->
        val words = name.lowercase(Locale.ROOT).split(' ')
        name.length <= 60 && words.size <= 4 && words.none { it in NOT_A_NAME }
    }

private fun person(text: String) = name(text, "my|the")
private fun topic(text: String) = name(text, "the|an?")

/** [sentence] is one cleaned sentence. Anything not plainly about alerts returns null. */
internal fun matchAlertCommand(sentence: String): Action? {
    fun MatchResult.part(index: Int) = groupValues[index].takeIf(String::isNotEmpty)

    someoneSends.matchEntire(sentence)?.let { found ->
        val app = found.part(2)?.let { knownApp(it) ?: return null }
        val who = found.groupValues[1]
        if (who.lowercase(Locale.ROOT) in ANYONE) return alertAction(AlertOp.Add, AlertWatch(app = app))
        return alertAction(AlertOp.Add, AlertWatch(app = app, sender = person(who) ?: return null))
    }
    iGet.matchEntire(sentence)?.let { found ->
        if (found.part(1) != null && found.part(3) != null) return null
        val app = (found.part(1) ?: found.part(3))?.let { knownApp(it) ?: return null }
        val sender = found.part(2)?.let { person(it) ?: return null }
        return alertAction(AlertOp.Add, AlertWatch(app = app, sender = sender))
    }
    mentions.matchEntire(sentence)?.let { found ->
        // "Tell me if the article mentions ..." is a question, so only an app or any notification will do.
        val subject = found.groupValues[1]
        val app = knownApp(subject)
        if (app == null && subject.lowercase(Locale.ROOT) !in ANYONE && !ANY_NOTIFICATION.matches(subject)) return null
        return alertAction(AlertOp.Add, AlertWatch(app = app, word = topic(found.groupValues[2]) ?: return null))
    }
    if (listAlerts.matches(sentence)) return alertAction(AlertOp.List)
    if (clearAlerts.matches(sentence)) return alertAction(AlertOp.Clear)
    stopAlerts.matchEntire(sentence)?.let { found ->
        val what = person(found.part(1) ?: found.groupValues[2]) ?: return null
        return alertAction(AlertOp.Remove, AlertWatch(sender = what))
    }
    return null
}

// Storage

internal fun encodeAlerts(watches: List<AlertWatch>): String = JSONArray().apply {
    watches.forEach {
        put(JSONObject().putOpt("app", it.app).putOpt("sender", it.sender).putOpt("word", it.word))
    }
}.toString()

internal fun decodeAlerts(json: String?): List<AlertWatch> = runCatching {
    val array = JSONArray(json ?: "[]")
    (0 until array.length()).map { index ->
        val item = array.getJSONObject(index)
        fun field(name: String) = item.optString(name).takeIf(String::isNotBlank)
        AlertWatch(field("app"), field("sender"), field("word"))
    }.filter { it.parts.isNotEmpty() }
}.getOrDefault(emptyList())

/**
 * Waits for the notifications the person asked about, on the phone alone. A match only says or shows
 * that it arrived: nothing of it goes to Gemini, and it starts no other action.
 */
internal object NotificationAlerts {
    private const val CHANNEL = "notification_alerts"
    private const val MAX_WATCHES = 30

    private val once = AlertOnce()
    private var watches: List<AlertWatch>? = null

    /**
     * Set while the app is in front. Says the line and returns true, or returns false if now is not the
     * moment. The second argument is called if the voice fails after all.
     */
    var speaker: ((line: String, failed: () -> Unit) -> Boolean)? = null

    private fun store(context: Context) =
        context.applicationContext.getSharedPreferences("notification_alerts", Context.MODE_PRIVATE)

    @Synchronized
    private fun saved(context: Context): List<AlertWatch> =
        watches ?: decodeAlerts(store(context).getString("watches", null)).also { watches = it }

    private fun save(context: Context, changed: List<AlertWatch>) {
        check(store(context).edit().putString("watches", encodeAlerts(changed)).commit())
        watches = changed
    }

    /** Carries out [action] and returns what to tell the person. */
    @Synchronized
    fun change(context: Context, action: Action.NotificationAlert): String {
        val now = saved(context)
        val watch = action.watch ?: AlertWatch()
        return when (action.op) {
            AlertOp.List -> if (now.isEmpty()) "No notification alerts are set."
            else "You get alerts about ${now.joinToString("; ") { it.describe() }}."
            AlertOp.Add -> {
                if (watch !in now) {
                    if (now.size >= MAX_WATCHES) return "You have $MAX_WATCHES notification alerts. Remove one first."
                    save(context, now + watch)
                }
                "I'll alert you about ${watch.describe()}." + missingAccess(context)
            }
            AlertOp.Remove -> {
                val left = withoutAlert(now, watch)
                if (left.size == now.size) return "No notification alert for ${watch.parts.joinToString(", ")} was found."
                save(context, left)
                "Stopped alerts about ${(now - left.toSet()).joinToString("; ") { it.describe() }}."
            }
            AlertOp.Clear -> {
                save(context, emptyList())
                "Removed all notification alerts."
            }
        }
    }

    private fun missingAccess(context: Context): String = buildString {
        if (!isNotificationListenerEnabled(context)) {
            append(" First turn on notification access for JARVIS under System, Settings. ${restrictedSettingsHelperHint()}")
        }
        if (!canNotify(context)) append(" JARVIS's own notifications are off, so you only hear alerts while the app is open.")
    }

    private fun canNotify(context: Context): Boolean {
        val manager = context.getSystemService(NotificationManager::class.java)
        return (Build.VERSION.SDK_INT < 33 || context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) ==
            PackageManager.PERMISSION_GRANTED) && manager.areNotificationsEnabled() &&
            manager.getNotificationChannel(CHANNEL)?.importance != NotificationManager.IMPORTANCE_NONE
    }

    /** Called by the listener, which Android runs on the main thread. [title] and [text] are someone else's words. */
    fun onPosted(context: Context, item: StatusBarNotification, title: String, text: String) {
        if (item.packageName == context.packageName) return
        // The summary of a group repeats what its own notifications say.
        if (item.notification.flags and Notification.FLAG_GROUP_SUMMARY != 0) return
        if (!once.isNew(item.key, title, text, SystemClock.elapsedRealtime())) return
        val waiting = saved(context)
        if (waiting.isEmpty()) return
        val label = appLabel(context, item.packageName)
        val watch = waiting.firstOrNull { it.matches(label, title, text) } ?: return
        val line = alertLine(watch, label)
        val show = { show(context, item.key, line) }
        if (speaker?.invoke(line, show) != true) show()
    }

    fun onRemoved(key: String) = once.removed(key, SystemClock.elapsedRealtime())

    private fun appLabel(context: Context, appPackage: String): String = try {
        val manager = context.packageManager
        manager.getApplicationLabel(manager.getApplicationInfo(appPackage, 0)).toString()
    } catch (_: PackageManager.NameNotFoundException) {
        appPackage.substringAfterLast('.')
    }

    @SuppressLint("MissingPermission")
    private fun show(context: Context, key: String, line: String) {
        if (!canNotify(context)) return
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL, "JARVIS notification alerts", NotificationManager.IMPORTANCE_HIGH)
        )
        val open = PendingIntent.getActivity(context, 0, Intent(context, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE)
        manager.notify(key, 0, Notification.Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.ic_orb).setContentTitle("JARVIS alert").setContentText(line)
            .setVisibility(Notification.VISIBILITY_PRIVATE).setAutoCancel(true).setContentIntent(open).build())
    }
}
