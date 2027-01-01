package com.demonad112.jarvis

import android.Manifest
import android.content.ContentUris
import android.content.Context
import android.content.pm.PackageManager
import android.provider.CalendarContract.Attendees
import android.provider.CalendarContract.Instances
import android.text.format.DateFormat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withTimeoutOrNull
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.ZoneOffset
import java.util.Date
import java.util.Locale

/** "Brief me": the rest of the day in a few sentences, put together on the phone. It only reads. */

private const val MAX_NAMES = 3
private const val MAX_NAME_LENGTH = 60

/** Takes about 50 seconds to say. */
internal const val MAX_BRIEFING_LENGTH = 750

internal sealed interface Source<out T> {
    data class Read<T>(val value: T) : Source<T>
    /** Not allowed or not set up. */
    data object Off : Source<Nothing>
    /** Failed or took too long. */
    data object NoAnswer : Source<Nothing>
}

internal data class CalendarEntry(val title: String, val begin: Long, val end: Long, val allDay: Boolean = false)

/** Notifications by app, the app with the most first. [more] is true when there may be older ones. */
internal data class NotificationCounts(val apps: List<Pair<String, Int>>, val more: Boolean = false)

internal data class Day(
    val events: Source<List<CalendarEntry>> = Source.Off,
    val weather: Source<DayWeather> = Source.Off,
    val reminders: Source<List<Reminder>> = Source.Off,
    val countdowns: Source<List<CountdownEvent>> = Source.Off,
    val notifications: Source<NotificationCounts> = Source.Off
)

/** [time] writes a moment as a time of day. Uses fewer names when the text would get too long to say. */
internal fun briefing(day: Day, now: Long, zone: ZoneId, time: (Long) -> String): String =
    (MAX_NAMES downTo 0).asSequence()
        .map { briefing(day, now, zone, it, time) }
        .firstOrNull { it.length <= MAX_BRIEFING_LENGTH }
        ?: briefing(day, now, zone, 0, time).take(MAX_BRIEFING_LENGTH)

private fun briefing(day: Day, now: Long, zone: ZoneId, names: Int, time: (Long) -> String): String {
    val events = day.events.orNull()?.let { eventsLeftToday(it, now, zone) }.orEmpty()
    val reminders = day.reminders.orNull().orEmpty()
        .filter { !it.fired && it.due.isOn(today(now, zone), zone) }.sortedBy { it.due }
    val countdowns = day.countdowns.orNull().orEmpty().filter { it.targetEpochMs.isOn(today(now, zone), zone) }
        // A date without a time is saved as midnight and counts for the whole day.
        .filter { it.targetEpochMs >= now || it.isWholeDay(zone) }.sortedBy { it.targetEpochMs }

    val content = listOfNotNull(
        sentence(events, "One event left today", "events left today", names) {
            spoken(it.title, "Untitled event") + when {
                it.allDay -> " all day"
                it.begin <= now -> " now"
                else -> " at ${time(it.begin)}"
            }
        },
        day.weather.orNull()?.let(::weatherSentence),
        sentence(reminders, "One reminder today", "reminders today", names) {
            spoken(it.title, "Untitled reminder") + (if (it.due < now) " since " else " at ") + time(it.due)
        },
        sentence(countdowns, "One countdown ends today", "countdowns end today", names) {
            spoken(it.title, "Untitled countdown") + if (it.isWholeDay(zone)) "" else " at ${time(it.targetEpochMs)}"
        },
        day.notifications.orNull()?.let { notificationSentence(it, names) }
    )
    val failed = listOfNotNull(
        "I couldn't read your calendar.".takeIf { day.events == Source.NoAnswer },
        "I couldn't get the weather.".takeIf { day.weather == Source.NoAnswer },
        "I couldn't read your reminders.".takeIf {
            day.reminders == Source.NoAnswer || day.countdowns == Source.NoAnswer
        },
        "I couldn't read your notifications.".takeIf { day.notifications == Source.NoAnswer }
    )
    if (content.isNotEmpty()) return (content + failed).joinToString(" ")

    val hidden = listOfNotNull(
        "calendar".takeIf { day.events == Source.Off },
        "notifications".takeIf { day.notifications == Source.Off }
    )
    val access = if (hidden.isEmpty()) emptyList()
        else listOf("I have no access to your ${hidden.joinToString(" or ")}; you can allow that in Settings.")
    return (listOf("I see nothing left for today.") + failed + access).joinToString(" ")
}

private fun <T> Source<T>.orNull(): T? = (this as? Source.Read)?.value

private fun today(now: Long, zone: ZoneId): LocalDate = Instant.ofEpochMilli(now).atZone(zone).toLocalDate()

private fun Long.isOn(date: LocalDate, zone: ZoneId) = Instant.ofEpochMilli(this).atZone(zone).toLocalDate() == date

private fun CountdownEvent.isWholeDay(zone: ZoneId): Boolean =
    Instant.ofEpochMilli(targetEpochMs).atZone(zone).let { it == it.toLocalDate().atStartOfDay(zone) }

/** Titles can be written by someone else: one short line, without hidden characters. */
private fun spoken(title: String, otherwise: String): String =
    title.replace(Regex("[\\s\\p{C}]+"), " ").trim().take(MAX_NAME_LENGTH).trim().ifEmpty { otherwise }

private fun list(items: List<String>): String =
    if (items.size < 2) items.joinToString("") else items.dropLast(1).joinToString(", ") + " and " + items.last()

private fun <T> sentence(items: List<T>, one: String, several: String, names: Int, name: (T) -> String): String? {
    if (items.isEmpty()) return null
    val start = if (items.size == 1) one else "${items.size} $several"
    if (names == 0) return "$start."
    val rest = (items.size - names).takeIf { it > 0 }?.let { "$it more" }
    return "$start: ${list(items.take(names).map(name) + listOfNotNull(rest))}."
}

internal fun eventsLeftToday(events: List<CalendarEntry>, now: Long, zone: ZoneId): List<CalendarEntry> {
    val today = today(now, zone)
    val tomorrow = today.plusDays(1).atStartOfDay(zone).toInstant().toEpochMilli()
    return events.filter {
        if (it.allDay) {
            // Android saves whole days as midnight UTC, whatever the phone's time zone is.
            val first = today(it.begin, ZoneOffset.UTC)
            val after = today(it.end, ZoneOffset.UTC)
            today == first || (today > first && today < after)
        } else it.begin < tomorrow && (it.end > now || it.begin >= now)
    }.sortedWith(compareBy({ it.allDay }, { it.begin }))
}

private fun degrees(value: Int) = if (value < 0) "minus ${-value}" else "$value"

private fun weatherSentence(weather: DayWeather): String? {
    val nowParts = listOfNotNull(
        weather.condition?.lowercase(Locale.US),
        weather.temperature?.let { "${degrees(it)} degrees" },
        weather.feelsLike?.takeIf { it != weather.temperature }?.let { "feels like ${degrees(it)}" }
    )
    if (nowParts.isEmpty()) return null
    val range = if (weather.high != null && weather.low != null) {
        " High ${degrees(weather.high)}, low ${degrees(weather.low)}."
    } else ""
    val rain = weather.rainChance?.takeIf { it >= 20 }?.let { " $it percent chance of rain or snow." }.orEmpty()
    return "Weather in ${spoken(weather.city, "your town")}: ${nowParts.joinToString(", ")}.$range$rain"
}

private fun notificationSentence(counts: NotificationCounts, names: Int): String? {
    val total = counts.apps.sumOf { it.second }
    if (total == 0) return null
    val start = when {
        counts.more -> "At least $total notifications came in"
        total == 1 -> "One notification came in"
        else -> "$total notifications came in"
    }
    if (names == 0) return "$start."
    val rest = counts.apps.drop(names).sumOf { it.second }
    val named = counts.apps.take(names).map { (app, count) -> "$count from ${spoken(app, "an app")}" }
    return "$start: ${list(named + listOfNotNull("$rest from other apps".takeIf { rest > 0 }))}."
}

/** Counts by app. Only the app is used, never the sender or the text. */
internal fun countByApp(
    items: List<CapturedNotification>,
    ownPackage: String,
    label: (String) -> String
): List<Pair<String, Int>> = items.filter { it.appPackage != ownPackage }
    .groupBy { it.appPackage }
    // The line above an app's grouped notifications is not one more notification.
    .map { (app, all) -> label(app) to all.count { !it.groupSummary }.coerceAtLeast(1) }
    .sortedByDescending { it.second }

private val background = CoroutineScope(SupervisorJob() + Dispatchers.IO)

/** Stops waiting after [ms], also when [read] is a blocking call that cannot be cancelled. */
internal suspend fun <T> readWithin(ms: Long, read: suspend () -> Source<T>): Source<T> {
    val running = background.async { runCatching { read() }.getOrElse { Source.NoAnswer } }
    try {
        return withTimeoutOrNull(ms) { running.await() } ?: Source.NoAnswer
    } finally {
        running.cancel()
    }
}

internal class BriefingReader(
    private val context: Context,
    private val dao: DeviceDao,
    private val weather: WeatherClient
) {
    /** [place] is where the weather is for; without one it is left out. */
    suspend fun read(place: String?): String = coroutineScope {
        val now = System.currentTimeMillis()
        val zone = ZoneId.systemDefault()
        val events = async { readWithin(LOCAL_MS) { events(now, zone) } }
        val sky = async {
            readWithin(WEATHER_MS) { if (place == null) Source.Off else Source.Read(weather.today(place)) }
        }
        val reminders = async { readWithin(LOCAL_MS) { Source.Read(dao.pending()) } }
        val countdowns = async { readWithin(LOCAL_MS) { Source.Read(dao.countdowns()) } }
        val notifications = async { readWithin(LOCAL_MS) { notifications() } }
        val day = Day(events.await(), sky.await(), reminders.await(), countdowns.await(), notifications.await())
        val clock = DateFormat.getTimeFormat(context)
        briefing(day, now, zone) { clock.format(Date(it)) }
    }

    private fun events(now: Long, zone: ZoneId): Source<List<CalendarEntry>> {
        if (context.checkSelfPermission(Manifest.permission.READ_CALENDAR) != PackageManager.PERMISSION_GRANTED) {
            return Source.Off
        }
        // The whole day, because an all-day event can end in the afternoon when its UTC times are used.
        val start = today(now, zone).atStartOfDay(zone).toInstant().toEpochMilli()
        val end = today(now, zone).plusDays(1).atStartOfDay(zone).toInstant().toEpochMilli()
        val uri = Instances.CONTENT_URI.buildUpon().also {
            ContentUris.appendId(it, start)
            ContentUris.appendId(it, end)
        }.build()
        val found = context.contentResolver.query(
            uri,
            arrayOf(Instances.TITLE, Instances.BEGIN, Instances.END, Instances.ALL_DAY),
            // Not from calendars that are hidden in the calendar app, and not what was declined.
            "${Instances.VISIBLE} = 1 AND ${Instances.SELF_ATTENDEE_STATUS} != ${Attendees.ATTENDEE_STATUS_DECLINED}",
            null,
            "${Instances.BEGIN} ASC"
        ) ?: return Source.NoAnswer
        return found.use {
            Source.Read(buildList {
                while (it.moveToNext()) {
                    add(CalendarEntry(it.getString(0).orEmpty(), it.getLong(1), it.getLong(2), it.getInt(3) == 1))
                }
            })
        }
    }

    private fun notifications(): Source<NotificationCounts> {
        if (!isNotificationListenerEnabled(context)) return Source.Off
        val items = NotificationInbox.snapshot(NotificationInbox.MAX_ITEMS)
        return Source.Read(NotificationCounts(
            countByApp(items, context.packageName) { appLabel(context, it) },
            more = items.size == NotificationInbox.MAX_ITEMS
        ))
    }

    private companion object {
        const val LOCAL_MS = 3_000L
        const val WEATHER_MS = 6_000L
    }
}
