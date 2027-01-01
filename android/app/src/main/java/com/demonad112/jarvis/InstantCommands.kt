package com.demonad112.jarvis

import java.util.Locale

/**
 * Commands that need neither Gemini nor a key. Only a whole sentence that matches one pattern
 * counts; anything else returns null and goes to Gemini. English only.
 */
internal object InstantCommands {
    // Speech recognition may write small numbers as words.
    private val words = mapOf(
        "zero" to 0, "one" to 1, "two" to 2, "three" to 3, "four" to 4, "five" to 5,
        "six" to 6, "seven" to 7, "eight" to 8, "nine" to 9, "ten" to 10, "eleven" to 11,
        "twelve" to 12, "fifteen" to 15, "twenty" to 20, "twenty five" to 25, "thirty" to 30,
        "forty" to 40, "forty five" to 45, "fifty" to 50, "sixty" to 60, "seventy" to 70,
        "eighty" to 80, "ninety" to 90, "a hundred" to 100, "one hundred" to 100
    )
    private val NUMBER = words.keys.sortedByDescending(String::length)
        .joinToString("|", """(\d{1,5}|""", ")") { it.replace(" ", "[ -]") }
    private const val PERCENT = """(?: ?%| percent)?"""

    private fun whole(pattern: String) = Regex("^(?:$pattern)$", RegexOption.IGNORE_CASE)

    private val wakePhrase = Regex("""^(?:(?:hey|hi|ok|okay),? )?jarvis\b[,.:!]? ?""", RegexOption.IGNORE_CASE)
    private val politeStart = Regex("""^please,? """, RegexOption.IGNORE_CASE)
    private val politeEnd = Regex(""",? please$""", RegexOption.IGNORE_CASE)
    private val severalParts = Regex("""\b(?:and|then)\b|[&;\n]|[.,!?] """, RegexOption.IGNORE_CASE)

    private const val LIGHT = "(?:the |my )?(?:flashlight|flash light|torch)"
    private val light = whole("(?:turn|switch) (on|off) $LIGHT|(?:(?:turn|switch) )?$LIGHT (on|off)")

    private const val LEVEL = "(?:the )?(volume|brightness)"
    private val levelStep = whole("(?:turn )?$LEVEL (up|down)|turn (up|down) $LEVEL")
    private val levelRaise = whole("(increase|raise|decrease|lower) $LEVEL")
    private val levelSet = whole("(?:(?:set|turn|change) )?$LEVEL (?:to |at )?$NUMBER$PERCENT")

    private val battery = whole(
        "battery|(?:what is |what's |whats )?(?:the |my )?battery (?:level|percentage|status)|" +
            "how much battery (?:do i have|is)(?: left)?"
    )
    private val time = whole("what time is it(?: now)?|(?:what is|what's|whats) the time|tell me the time")

    private const val NETWORK = "(?:the |my )?(?:wi-?fi|wi fi|network)"
    private val network = whole(
        "(?:what is|what's|whats|who is|who's|whos|what devices are|which devices are) (?:connected )?(?:on|to) $NETWORK|" +
            "(?:how is|how's|hows) (?:the |my )?(?:connection|internet|internet connection|network|wi-?fi|wi fi)(?: doing)?|" +
            "(?:check|scan) $NETWORK|(?:check )?(?:the |my )?(?:connection|internet connection)|network check"
    )

    private val briefing = whole(
        "brief me(?: on (?:my|the) day| for (?:today|the day)| on today)?(?: now)?|" +
            "(?:(?:give|read|tell) me |read |start |(?:what is|what's|whats) )?" +
            "(?:my |the |a |today's |todays )?(?:daily |morning |evening |short |quick )?briefing(?: for today)?"
    )

    private val timer = whole(
        "(?:set|start) (?:a |the )?timer (?:for|to) $NUMBER (minute|second)s?|" +
            "(?:set|start) (?:a |an )?$NUMBER[ -](minute|second) timer"
    )
    private val remindLast = whole("remind me to (.+) in $NUMBER minutes?")
    private val remindFirst = whole("remind me in $NUMBER minutes? to (.+)")

    private fun number(text: String): Int? =
        text.toIntOrNull() ?: words[text.lowercase(Locale.US).replace('-', ' ')]

    /** The groups that took part in the match, in order. */
    private fun Regex.groups(text: String): List<String>? =
        matchEntire(text)?.groupValues?.drop(1)?.filter(String::isNotEmpty)

    private fun clean(text: String): String = text.trim()
        .replace('\u2019', '\'')
        .replace(Regex("[ \t]+"), " ")
        .replace(wakePhrase, "")
        .replace(politeStart, "")
        .trimEnd('.', '!', '?', ' ')
        .replace(politeEnd, "")

    fun match(text: String): Action? {
        if (text.length > 240) return null
        val sentence = clean(text)
        if (sentence.isEmpty() || severalParts.containsMatchIn(sentence)) return null

        light.groups(sentence)?.let { (state) ->
            return Action.DeviceControl(DeviceControlTarget.Flashlight, state.lowercase(Locale.US))
        }
        levelStep.groups(sentence)?.map { it.lowercase(Locale.US) }?.let { found ->
            return level(found.first { it in LEVELS }, found.first { it !in LEVELS })
        }
        levelRaise.groups(sentence)?.map { it.lowercase(Locale.US) }?.let { (verb, what) ->
            return level(what, if (verb == "increase" || verb == "raise") "up" else "down")
        }
        levelSet.groups(sentence)?.let { (what, amount) ->
            val percent = number(amount)?.takeIf { it in 0..100 } ?: return null
            val brightness = what.equals("brightness", ignoreCase = true)
            return level(what.lowercase(Locale.US), (if (brightness) maxOf(percent, 5) else percent).toString())
        }
        if (battery.matches(sentence)) return Action.Battery
        if (time.matches(sentence)) return Action.CurrentTime
        if (network.matches(sentence)) return Action.NetworkCheck
        if (briefing.matches(sentence)) return Action.Briefing
        timer.groups(sentence)?.let { (amount, unit) ->
            val seconds = (number(amount) ?: return null) * if (unit.equals("minute", ignoreCase = true)) 60 else 1
            if (seconds !in 1..86_400) return null
            return Action.SetAlarmOrTimer(AlarmKind.Timer, null, null, seconds, null)
        }
        remindLast.groups(sentence)?.let { (title, amount) -> return reminder(title, amount) }
        remindFirst.groups(sentence)?.let { (amount, title) -> return reminder(title, amount) }
        return matchAlertCommand(sentence)
    }

    private val LEVELS = setOf("volume", "brightness")

    private fun level(what: String, value: String) = Action.DeviceControl(
        if (what == "volume") DeviceControlTarget.Volume else DeviceControlTarget.Brightness, value
    )

    private fun reminder(title: String, amount: String): Action? {
        val minutes = number(amount)?.takeIf { it in 1..10_080 } ?: return null
        val clean = title.trim().takeIf { it.isNotEmpty() && it.length <= 180 } ?: return null
        return Action.Remind(clean.replaceFirstChar { it.uppercase(Locale.US) }, minutes)
    }
}
