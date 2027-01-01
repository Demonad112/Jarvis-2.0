package com.demonad112.jarvis

import java.util.Locale

/**
 * The second try for a request that Gemini cannot answer because it is out of reach. It accepts everyday
 * wording that [InstantCommands] leaves to Gemini. English only.
 *
 * Each command names the words that may appear in it. Any other word, such as "don't", "kitchen", "how"
 * or a second command, means no match, so a sentence that says more than one command does nothing.
 */
internal object OfflineCommands {
    private fun words(list: String) = list.split(' ').toSet()

    /** Words that change nothing in any command. */
    private val filler = words(
        "a an the my our this that please now right for me us can could would will you i we want need to like i'd " +
            "let's lets go ahead just hey hi jarvis ok okay uh um so thanks thank quickly quick mind again back"
    )

    // Numbers, as digits or as words.
    private val units = ("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen " +
        "sixteen seventeen eighteen nineteen").split(' ').withIndex().associate { (i, word) -> word to i + 1 }
    private val tens = "twenty thirty forty fifty sixty seventy eighty ninety".split(' ')
        .withIndex().associate { (i, word) -> word to (i + 2) * 10 }
    private val NUMBER = run {
        val unit = units.keys.sortedByDescending(String::length).joinToString("|")
        """(?:\d{1,5}|(?:a|one) hundred|(?:${tens.keys.joinToString("|")})(?:[ -](?:$unit))?|$unit|zero)"""
    }

    private fun number(text: String): Int? {
        text.toIntOrNull()?.let { return it }
        val parts = text.lowercase(Locale.US).split(' ', '-')
        if (parts.last() == "hundred") return 100
        if (parts == listOf("zero")) return 0
        return parts.sumOf { tens[it] ?: units[it] ?: return null }
    }

    // How long: "5 minutes", "an hour and a half", "1 hour and 20 minutes".
    private const val UNIT = "(?:seconds?|secs?|minutes?|mins?|hours?|hrs?)"
    private val DURATION =
        "(?:half an hour|an hour and a half|$NUMBER and a half[ -]$UNIT|an? $UNIT|$NUMBER[ -]?$UNIT(?:(?: and)? $NUMBER[ -]?$UNIT)?)"
    private val duration = Regex("\\b$DURATION\\b", RegexOption.IGNORE_CASE)
    private val amount = Regex("($NUMBER|an?)( and a half)?[ -]?($UNIT)", RegexOption.IGNORE_CASE)

    private fun unitSeconds(unit: String) = when (unit.first().lowercaseChar()) {
        's' -> 1
        'm' -> 60
        else -> 3600
    }

    private fun seconds(text: String): Int? = when (text.lowercase(Locale.US)) {
        "half an hour" -> 1800
        "an hour and a half" -> 5400
        else -> amount.findAll(text).sumOf { found ->
            val (count, half, unit) = found.destructured
            val whole = if (count.lowercase(Locale.US) in setOf("a", "an")) 1 else number(count) ?: return null
            whole * unitSeconds(unit) + if (half.isEmpty()) 0 else unitSeconds(unit) / 2
        }
    }

    // What the recognizer may make of the wake phrase, and how people lead in to a request or end it.
    private val wakePhrase =
        Regex("^(?:(?:hey|hi|ok|okay) )?(?:jar|jer|gar|char|dar)v[a-z]*s\\b ?|^(?:hey|hi|ok|okay) (?:travis|service) ", RegexOption.IGNORE_CASE)
    private val leadIn = Regex(
        "^(?:(?:can|could|would|will) you (?:please )?|i(?: want| need|'d like| would like) you to |i(?: want|'d like| would like) to |" +
            "go ahead and |(?:please|just|ok|okay|so|um|uh|hey|hi) )+", RegexOption.IGNORE_CASE
    )
    private val ending = Regex("(?: (?:please|for me|from now|right now|now|thanks|thank you|jarvis))+$", RegexOption.IGNORE_CASE)

    /** One sentence without the marks a recognizer may or may not write. */
    private fun plain(text: String) = text.replace('\u2019', '\'')
        .replace(Regex("[,;:!?\"\n]|\\.(?!\\d)"), " ")
        .replace(Regex("\\s+"), " ").trim()
        .replace(wakePhrase, "")
        .replace(ending, "").trim()

    private fun tokens(text: String): List<String> = text.lowercase(Locale.US)
        .replace(Regex("\\bflash[ -]?lights?\\b"), "flashlight")
        .replace(Regex("\\bwi[ -]fi\\b"), "wifi")
        .replace(Regex("\\bon (?:my|the|this) (?:phone|screen|device)\\b"), "")
        .replace("%", " percent ")
        .split(' ', '-').filter(String::isNotEmpty)

    private fun List<String>.only(vararg allowed: Set<String>) = all { word -> word in filler || allowed.any { word in it } }
    private fun List<String>.has(words: Set<String>) = any { it in words }

    fun match(text: String): Action? {
        if (text.length > 240) return null
        val sentence = plain(text)
        val request = sentence.replace(leadIn, "")
        // A reminder or a timer may hold any words, so they are read before the lists of words apply.
        if (Regex("\\bremind", RegexOption.IGNORE_CASE).containsMatchIn(sentence)) return reminder(text, request)
        if (Regex("\\btimers?\\b", RegexOption.IGNORE_CASE).containsMatchIn(sentence)) return timer(request)
        InstantCommands.match(request)?.let { return it }
        val found = tokens(sentence)
        if (found.isEmpty()) return null
        return listOfNotNull(light(found), volume(sentence), brightness(sentence), battery(found), time(found),
            network(found), briefing(found)).distinct().singleOrNull()
    }

    // Flashlight

    private val lights = words("flashlight torch light lights")
    private val lightOn = words("on enable activate start")
    private val lightOff = words("off disable deactivate stop kill shut")
    private val lightWords = words("turn turning switch switching put flip make get give use have shine some it's its dark here in")

    private fun light(found: List<String>): Action? {
        if (!found.has(lights) || !found.only(lights, lightOn, lightOff, lightWords)) return null
        val on = found.has(lightOn)
        val off = found.has(lightOff)
        if (on && off) return null
        // "Flashlight" and "some light" ask for light. "Turn the flashlight" has lost its most important word.
        if (!on && !off) {
            val asked = found.has(words("flashlight torch some give get need want shine"))
            if (!asked || found.has(words("turn turning switch switching flip put make like thanks thank"))) return null
        }
        return Action.DeviceControl(DeviceControlTarget.Flashlight, if (off) "off" else "on")
    }

    // Volume and brightness

    private val up = words("up increase raise higher boost")
    private val down = words("down decrease lower reduce")
    private val most = words("max maximum full")
    private val least = words("min minimum")
    private val levelWords = words(
        "turn turning set setting put make change crank bring get it at by bit little slightly all way more less half percent level"
    )
    private val sounds = words("volume sound music audio media")
    private val louder = words("louder")
    private val quieter = words("quieter softer")
    private val muting = words("mute unmute silence")
    private val screens = words("brightness screen display")
    private val brighter = words("brighter brighten")
    private val dimmer = words("dimmer dim darker")

    private fun volume(sentence: String): Action? {
        val (found, value) = split(sentence) ?: return null
        // "Turn it up" means the sound.
        val itself = found.has(words("it that this")) && found.has(words("turn turning crank")) && (found.has(up) || found.has(down))
        if (!itself && !found.has(sounds + louder + quieter + muting)) return null
        if (found.has(muting)) {
            val verbs = found.filter { it in muting }.distinct()
            if (value != null || verbs.size > 1 || !found.only(muting, sounds, words("it phone"))) return null
            return Action.DeviceControl(DeviceControlTarget.Volume, if (verbs.single() == "unmute") "unmute" else "mute")
        }
        if (!found.only(sounds, louder, quieter, up, down, most, least, levelWords)) return null
        return level(DeviceControlTarget.Volume, found, value, up + louder, down + quieter)
    }

    private fun brightness(sentence: String): Action? {
        val (found, value) = split(sentence) ?: return null
        if (!found.has(screens + brighter + dimmer)) return null
        if (!found.only(screens, brighter, dimmer, up, down, most, least, levelWords)) return null
        // "Full screen" is not about brightness.
        if ("brightness" !in found && found.has(most + least)) return null
        return level(DeviceControlTarget.Brightness, found, value, up + brighter, down + dimmer)
    }

    /** The words of a sentence without its number, and the number. Null when it holds more than one. */
    private fun split(sentence: String): Pair<List<String>, Int?>? {
        val numbers = Regex("\\b$NUMBER\\b", RegexOption.IGNORE_CASE).findAll(sentence).toList()
        if (numbers.size > 1) return null
        val number = numbers.singleOrNull() ?: return tokens(sentence) to if (Regex("\\bhalf\\b").containsMatchIn(sentence)) 50 else null
        return tokens(sentence.removeRange(number.range)) to (number(number.value) ?: return null)
    }

    private fun level(target: DeviceControlTarget, all: List<String>, value: Int?, ups: Set<String>, downs: Set<String>): Action? {
        val found = all - "half"
        val goesUp = found.has(ups)
        val goesDown = found.has(downs)
        val ends = listOf(found.has(most), found.has(least), value != null).count { it }
        if ((goesUp && goesDown) || ends > 1) return null
        val allTheWay = "all" in found && "way" in found
        val percent = when {
            // "Up 10" is a step and "up to 50" a level; only the second is certain.
            value != null -> if ((goesUp || goesDown) && "to" !in found || "by" in found) return null else value
            found.has(most) || (allTheWay && goesUp) -> 100
            found.has(least) || (allTheWay && goesDown) -> 0
            else -> null
        }
        if (percent != null) {
            if (percent !in 0..100) return null
            return Action.DeviceControl(target, (if (target == DeviceControlTarget.Brightness) maxOf(percent, 5) else percent).toString())
        }
        // "More volume", but not "more music".
        val named = "volume" in found || "brightness" in found
        val step = when {
            goesUp -> "up"
            goesDown -> "down"
            named && "more" in found && "less" !in found -> "up"
            named && "less" in found && "more" !in found -> "down"
            else -> return null
        }
        return Action.DeviceControl(target, step)
    }

    // Questions

    private val asking = words("what what's whats is how how's hows check show tell give say read see know do does have got get")

    private fun battery(found: List<String>): Action? = Action.Battery.takeIf {
        val named = "battery" in found || ("how" in found && "much" in found && found.has(words("charge power")))
        named && found.only(asking, words(
            "battery charge charged power much percent percentage level status life left remaining at it of low are phone phone's current"
        ))
    }

    private fun time(found: List<String>): Action? = Action.CurrentTime.takeIf {
        "time" in found && (found.size == 1 || "the" in found || found.has(words("what what's whats tell current"))) &&
            found.only(asking, words("time it current currently"))
    }

    private fun network(found: List<String>): Action? = Action.NetworkCheck.takeIf {
        found.has(words("wifi network internet connection")) &&
            found.has(words("what what's whats who who's whos which how how's hows is check scan test show status")) &&
            found.only(asking, words(
                "wifi network internet connection who who's whos which devices are connected on scan test status speed fast working doing good"
            ))
    }

    private fun briefing(found: List<String>): Action? = Action.Briefing.takeIf {
        found.has(words("briefing brief")) && found.only(asking, words(
            "briefing brief daily morning evening short start run hear today today's todays day on of"
        ))
    }

    // Timers and reminders

    private val timerWords = words("timer set start create make begin put run get give up of on")
    private val timerLabel = Regex("^(?:for|called|named) (?:the |my |some )?([a-z' -]{2,40})$", RegexOption.IGNORE_CASE)
    private val joins = words("and then or but not if when unless until at in on don't dont never cancel stop")

    private fun timer(request: String): Action? {
        val length = duration.findAll(request).singleOrNull() ?: return null
        val seconds = seconds(length.value)?.takeIf { it in 1..86_400 } ?: return null
        val before = request.substring(0, length.range.first).trim()
        val after = request.substring(length.range.last + 1).trim()
        fun plainTimer(text: String) = tokens(text).only(timerWords)
        // What the timer is for may follow the length, or stand before it: "a timer for pasta for 5 minutes".
        val named = Regex("^(.*\\btimer)\\b ?(.*)$", RegexOption.IGNORE_CASE)
        val (start, middle) = named.matchEntire(before)?.destructured?.let { (a, b) -> a to b } ?: (before to "")
        val tail = named.matchEntire(after)?.destructured?.let { (a, b) -> if (plainTimer(a)) b else return null }
            ?: after.replace(Regex("^from now\\b ?"), "")
        if (!plainTimer(start)) return null
        val labels = listOf(middle.replace(Regex(" ?(?:for|to|of)$"), ""), tail).map(String::trim).filterNot { plainTimer(it) }
        if (labels.size > 1) return null
        val label = labels.singleOrNull()?.let { text ->
            val words = timerLabel.matchEntire(text)?.groupValues?.get(1) ?: return null
            if (tokens(words).let { it.size > 4 || it.has(joins) }) return null
            words.replaceFirstChar { it.uppercase(Locale.US) }
        }
        return Action.SetAlarmOrTimer(AlarmKind.Timer, null, null, seconds, label)
    }

    private const val ASK = "(?:remind me|(?:set|make|create|add) (?:me )?a reminder)"
    private val remindFirst = Regex("$ASK (?:in|after) ($DURATION)(?: from now)? (?:to |about |that )?(.+)", RegexOption.IGNORE_CASE)
    private val remindLast = Regex("$ASK (?:to |about |that |for )?(.+) (?:in|after) ($DURATION)(?: from now)?", RegexOption.IGNORE_CASE)

    private fun reminder(original: String, request: String): Action? {
        val (title, length) = remindFirst.matchEntire(request)?.destructured?.let { (length, title) -> title to length }
            ?: remindLast.matchEntire(request)?.destructured?.let { (title, length) -> title to length }
            ?: return null
        // "Remind me to call Bob. Turn on the flashlight in 5 minutes" holds a second command.
        val parts = original.split(Regex("[.,;!?\n]\\s|\\b(?:and|then)\\b", RegexOption.IGNORE_CASE))
        if (parts.size > 1 && parts.any { part ->
                !part.contains("remind", ignoreCase = true) && match(part.replace(Regex(" (?:in|after) $DURATION.*", RegexOption.IGNORE_CASE), "")) != null
            }
        ) return null
        val seconds = seconds(length)?.takeIf { it >= 60 && it % 60 == 0 } ?: return null
        val clean = title.trim().takeIf { it.isNotEmpty() && it.length <= 180 } ?: return null
        return Action.Remind(clean.replaceFirstChar { it.uppercase(Locale.US) }, (seconds / 60).takeIf { it <= 10_080 } ?: return null)
    }

    // What to say when nothing matches

    private val examples = listOf(
        words("flashlight torch light lights flash") to "turn on the flashlight",
        words("timer timers") to "set a timer for 5 minutes",
        words("remind reminder") to "remind me to call home in 10 minutes",
        words("volume sound music louder quieter") to "turn the volume up",
        words("brightness screen brighter dim") to "set the brightness to 50",
        words("battery charge") to "how much battery do I have left"
    )

    /** Says what was heard, so a wrong transcript shows, and two phrases that do work, the closest first. */
    fun reply(heard: String): String {
        val short = heard.trim().replace(Regex("\\s+"), " ").let { if (it.length > 80) it.take(77).trimEnd() + "..." else it }
        val found = tokens(plain(heard))
        val (first, second) = examples.sortedByDescending { (topic, _) -> found.has(topic) }.map { it.second }
        return "I'm offline and heard \"$short\", which is not a command I know without internet. " +
            "Try \"$first\" or \"$second\", one at a time."
    }
}
