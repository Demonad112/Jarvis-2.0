package com.demonad112.jarvis

import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.time.Instant
import java.util.Locale

class BriefingTest {
    private val zone = ZoneId.of("America/Edmonton")
    private val clock = DateTimeFormatter.ofPattern("h:mm a", Locale.US).withZone(zone)
    private val now = at(13, 0)

    private fun at(hour: Int, minute: Int = 0, day: Int = 7) =
        LocalDateTime.of(2027, 1, day, hour, minute).atZone(zone).toInstant().toEpochMilli()
    private fun event(title: String, hour: Int) = CalendarEntry(title, at(hour), at(hour + 1))
    private fun allDay(title: String, day: Int, days: Long = 1): CalendarEntry {
        val first = LocalDate.of(2027, 1, day)
        fun utc(date: LocalDate) = date.atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli()
        return CalendarEntry(title, utc(first), utc(first.plusDays(days)), allDay = true)
    }
    private fun reminder(title: String, due: Long, fired: Boolean = false) = Reminder(title, title, due, true, fired)
    private fun countdown(title: String, target: Long) = CountdownEvent(title, title, target, 0)
    private fun brief(day: Day, at: Long = now) = briefing(day, at, zone) { clock.format(Instant.ofEpochMilli(it)) }

    private val calgary = DayWeather("Calgary, Alberta, Canada", "Calgary", 3, temperature = -3, feelsLike = -9,
        high = 1, low = -11, humidity = 60, wind = 20, rainChance = 40)
    private val nothing = Day(Source.Read(emptyList()), Source.Off, Source.Read(emptyList()),
        Source.Read(emptyList()), Source.Read(NotificationCounts(emptyList())))

    private val fullDay = Day(
        events = Source.Read(listOf(event("Breakfast", 8), event("Team call", 13), event("Dentist", 15))),
        weather = Source.Read(calgary),
        reminders = Source.Read(listOf(reminder("Call Mum", at(18)), reminder("Done", at(14), fired = true),
            reminder("Tomorrow", at(9, day = 8)))),
        countdowns = Source.Read(listOf(countdown("Mum's birthday", at(0)), countdown("Holiday", at(0, day = 20)))),
        notifications = Source.Read(NotificationCounts(listOf("Gmail" to 5, "WhatsApp" to 4, "Slack" to 1, "News" to 2)))
    )

    @Test fun fullDayNamesEverySource() {
        assertEquals(
            "2 events left today: Team call now and Dentist at 3:00 PM. " +
                "Weather in Calgary: overcast, minus 3 degrees, feels like minus 9. High 1, low minus 11. " +
                "40 percent chance of rain or snow. " +
                "One reminder today: Call Mum at 6:00 PM. " +
                "One countdown ends today: Mum's birthday. " +
                "12 notifications came in: 5 from Gmail, 4 from WhatsApp, 1 from Slack and 2 from other apps.",
            brief(fullDay)
        )
    }

    @Test fun emptyDayIsOneLine() {
        assertEquals("I see nothing left for today.", brief(nothing))
        assertEquals("I see nothing left for today. I couldn't get the weather.",
            brief(nothing.copy(weather = Source.NoAnswer)))
        assertEquals("I see nothing left for today. " +
            "I have no access to your calendar or notifications; you can allow that in Settings.",
            brief(Day(reminders = Source.Read(emptyList()), countdowns = Source.Read(emptyList()))))
    }

    @Test fun sourceThatIsOffIsLeftOutAndOneThatFailedIsNamed() {
        val text = brief(fullDay.copy(events = Source.Off, weather = Source.NoAnswer, countdowns = Source.Off))
        assertEquals("One reminder today: Call Mum at 6:00 PM. " +
            "12 notifications came in: 5 from Gmail, 4 from WhatsApp, 1 from Slack and 2 from other apps. " +
            "I couldn't get the weather.", text)
        assertTrue(brief(fullDay.copy(events = Source.NoAnswer)).endsWith("I couldn't read your calendar."))
    }

    @Test fun moreThanThreeEventsAreCounted() {
        val events = (14..18).map { event("Meeting $it", it) } + allDay("Stampede", 7)
        assertEquals("6 events left today: Meeting 14 at 2:00 PM, Meeting 15 at 3:00 PM, Meeting 16 at 4:00 PM and 3 more.",
            brief(nothing.copy(events = Source.Read(events))))
        assertEquals("One event left today: Dentist at 3:00 PM.",
            brief(nothing.copy(events = Source.Read(listOf(event("Dentist", 15))))))
    }

    @Test fun wholeDayEventsBelongToTheirOwnDate() {
        val events = listOf(allDay("Yesterday", 6), allDay("Today", 7), allDay("Tomorrow", 8), allDay("Trip", 5, days = 4))
        for (hour in listOf(1, 13, 23)) {
            assertEquals(listOf("Trip", "Today"), eventsLeftToday(events, at(hour), zone).map { it.title })
        }
        assertEquals(listOf("Trip", "Today"),
            eventsLeftToday(events, LocalDateTime.of(2027, 1, 7, 3, 0).atZone(ZoneId.of("Asia/Tokyo")).toInstant().toEpochMilli(),
                ZoneId.of("Asia/Tokyo")).map { it.title })
    }

    @Test fun staysShortEnoughToSay() {
        val long = "A very long title that somebody else wrote ".repeat(10)
        val day = Day(
            Source.Read((14..20).map { event("$it $long", it) }), Source.Read(calgary.copy(city = long)),
            Source.Read((14..20).map { reminder("$it $long", at(it)) }),
            Source.Read((14..20).map { countdown("$it $long", at(it)) }),
            Source.Read(NotificationCounts((1..9).map { "$it $long" to 3 }, more = true))
        )
        val text = brief(day)
        assertTrue("${text.length}: $text", text.length <= MAX_BRIEFING_LENGTH)
        assertTrue(text.startsWith("7 events left today: 14 A very long title"))
        assertTrue(text.contains("At least 27 notifications came in"))
    }

    @Test fun titlesBecomeOneCleanLine() {
        assertEquals("One event left today: Lunch with Sam at 3:00 PM.",
            brief(nothing.copy(events = Source.Read(listOf(event(" Lunch\n\twith\u202E  Sam ", 15))))))
        assertEquals("One event left today: Untitled event at 3:00 PM.",
            brief(nothing.copy(events = Source.Read(listOf(event(" \u200B", 15))))))
    }

    @Test fun notificationsAreCountedByAppWithoutTheirText() {
        fun item(key: String, app: String, summary: Boolean = false) =
            CapturedNotification(key, app, "Secret sender", "Secret text", 0, summary)
        val counts = countByApp(listOf(
            item("1", "com.slack"), item("2", "com.gmail"), item("3", "com.gmail"), item("4", "com.gmail", summary = true),
            item("5", "com.news", summary = true), item("6", "own")
        ), "own") { it.substringAfterLast('.') }
        assertEquals(listOf("gmail" to 2, "slack" to 1, "news" to 1), counts)
        assertFalse(brief(nothing.copy(notifications = Source.Read(NotificationCounts(counts)))).contains("Secret"))
    }

    @Test fun slowOrBrokenSourceIsGivenUp() = runBlocking {
        val start = System.nanoTime()
        assertEquals(Source.NoAnswer, readWithin<Int>(50) { awaitCancellation() })
        assertEquals(Source.NoAnswer, readWithin(50) { Thread.sleep(3_000); Source.Read(1) })
        assertTrue((System.nanoTime() - start) / 1_000_000 < 2_000)
        assertEquals(Source.NoAnswer, readWithin<Int>(1_000) { error("broken") })
        assertEquals(Source.Read(1), readWithin(1_000) { Source.Read(1) })
    }
}
