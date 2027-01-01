package com.demonad112.jarvis

import org.json.JSONObject

internal const val OFFLINE_REPLY =
    "I'm offline. I can still do timers, reminders, flashlight, volume, brightness and battery."
internal const val NOT_A_FOLLOW_UP = "Not available as a follow-up step."
internal const val TOO_MANY_ACTIONS = "Too many actions in one turn."
internal const val SKIPPED = "Skipped, because an earlier action was not approved."

private const val MAX_TOOL_ROUNDS = 3
private const val MAX_CALLS_PER_ROUND = 3
private const val MAX_ACTIONS = 5

/** What an action gave back. [declined] is true when its question was refused or ran out of time. */
internal data class Step(val result: JSONObject, val declined: Boolean = false)

internal fun resultOf(text: String): JSONObject = JSONObject().put("outcome", text)

/** The few tools a request may still use after it has seen a result. */
private val Action.allowedAsFollowUp: Boolean
    get() = when (this) {
        is Action.ContactsLookup, is Action.NotificationReader, is Action.WeatherReport,
        Action.Battery, is Action.CommsDraft, is Action.StartCall, is Action.ReplyMessage,
        is Action.Remind -> true
        is Action.CalendarControl -> op == CalendarOp.Read
        else -> false
    }

/** Carries out an [instant] command without asking Gemini. Without one, the request goes to [runTurn]. */
internal suspend fun answerRequest(
    instant: Action?,
    provider: Provider,
    key: String,
    model: String,
    rules: String,
    messages: List<JSONObject>,
    perform: suspend (action: Action?, usedUntrustedContent: Boolean) -> Step
): String =
    if (instant != null) perform(instant, false).result.optString("outcome")
    else runTurn(provider, key, model, rules, messages, perform)

/**
 * Answers one request: asks Gemini with tools, runs the calls, and asks again with the results,
 * until Gemini answers in words or a limit is reached. Then it asks once more with tools off.
 * A question that is declined or expires skips every action after it.
 *
 * [perform] gets the action (null if the call was not valid) and whether this request has read
 * text that others may have written.
 */
internal suspend fun runTurn(
    provider: Provider,
    key: String,
    model: String,
    rules: String,
    messages: List<JSONObject>,
    perform: suspend (action: Action?, usedUntrustedContent: Boolean) -> Step
): String {
    val history = messages.toMutableList()
    val outcomes = mutableListOf<String>()
    var actions = 0
    var untrusted = false
    var declined = false
    var round = 0

    while (true) {
        val tools = round < MAX_TOOL_ROUNDS && actions < MAX_ACTIONS && !declined
        val reply = try {
            provider.reply(key, model, rules, history, tools)
        } catch (e: ProviderError) {
            if (outcomes.isNotEmpty()) return outcomes.joinToString("\n")
            if (e is UnreachableError) return OFFLINE_REPLY
            throw e
        }
        val calls = if (tools) parts(reply).mapNotNull { it.optJSONObject("functionCall") } else emptyList()
        if (calls.isEmpty()) return visibleText(reply).ifBlank { outcomes.joinToString("\n") }

        val parsed = calls.map { it to PhoneTools.parse(it) }
        // Set before the first call runs: calls in one round may be carried out in any order.
        if (parsed.any { it.second?.readsUntrustedContent == true }) untrusted = true
        val results = parsed.map { (call, action) ->
            val result = when {
                declined -> resultOf(SKIPPED)
                calls.size > MAX_CALLS_PER_ROUND || actions >= MAX_ACTIONS -> resultOf(TOO_MANY_ACTIONS)
                round > 0 && action?.allowedAsFollowUp != true -> resultOf(NOT_A_FOLLOW_UP)
                else -> {
                    if (action != null) actions++
                    val step = perform(action, untrusted)
                    if (step.declined) declined = true
                    step.result
                }
            }
            outcomes += result.optString("outcome")
            call to result
        }
        history += reply
        history += functionResults(results)
        round++
    }
}
