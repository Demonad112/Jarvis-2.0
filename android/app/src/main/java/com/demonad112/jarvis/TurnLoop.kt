package com.demonad112.jarvis

import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import org.json.JSONObject

internal const val NOT_A_FOLLOW_UP = "Not available as a follow-up step."
internal const val TOO_MANY_ACTIONS = "Too many actions in one turn."
internal const val SKIPPED = "Skipped, because an earlier action was not approved."

private const val MAX_TOOL_ROUNDS = 3
private const val MAX_CALLS_PER_ROUND = 3
private const val MAX_ACTIONS = 5

/** Often enough to read along, and far less work for the screen than every chunk. */
private const val DRAFT_UPDATE_MS = 60L

/** What an action gave back. [declined] is true when its question was refused or ran out of time. */
internal data class Step(val result: JSONObject, val declined: Boolean = false)

/**
 * [local] is true when the phone made the answer without Gemini. Such a text is not sent out to be spoken either.
 * [problem] says why Gemini did not finish the request, when [text] is what its actions gave back until then.
 */
internal data class Answer(val text: String, val local: Boolean, val problem: String? = null)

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

/**
 * Carries out an [instant] command without asking Gemini. Without one, the request goes to [runTurn].
 * If Gemini is out of reach, [heard] gets a second, looser look for a command the phone can do by itself.
 * [hasNetwork] is asked first, so without a network nothing waits for one.
 * [write] gets the reply while it is being written, as in [runTurn].
 */
internal suspend fun answerRequest(
    instant: Action?,
    heard: String,
    hasNetwork: () -> Boolean,
    provider: Provider,
    key: String,
    model: String,
    rules: String,
    messages: List<JSONObject>,
    write: (String) -> Unit = {},
    perform: suspend (action: Action?, usedUntrustedContent: Boolean) -> Step
): Answer {
    suspend fun onThePhone(action: Action) = Answer(perform(action, false).result.optString("outcome"), local = true)
    if (instant != null) return onThePhone(instant)
    try {
        if (hasNetwork()) return runTurn(provider, key, model, rules, messages, write, perform)
    } catch (_: UnreachableError) {
        // Nothing was carried out yet: after an action, runTurn answers with what was done.
    }
    currentCoroutineContext().ensureActive()
    return OfflineCommands.match(heard)?.let { onThePhone(it) } ?: Answer(OfflineCommands.reply(heard), local = true)
}

/**
 * Answers one request: asks Gemini with tools, runs the calls, and asks again with the results,
 * until Gemini answers in words or a limit is reached. Then it asks once more with tools off.
 * A question that is declined or expires skips every action after it. Throws [UnreachableError] only
 * while no action was carried out.
 *
 * [perform] gets the action (null if the call was not valid) and whether this request has read
 * text that others may have written.
 *
 * [write] gets the whole text of the reply so far, again and again while Gemini writes it, and an empty one
 * when the reply turns out to be no answer. What it got before this throws is all there is of the answer.
 */
internal suspend fun runTurn(
    provider: Provider,
    key: String,
    model: String,
    rules: String,
    messages: List<JSONObject>,
    write: (String) -> Unit = {},
    perform: suspend (action: Action?, usedUntrustedContent: Boolean) -> Step
): Answer {
    val history = messages.toMutableList()
    val outcomes = mutableListOf<String>()
    var actions = 0
    var untrusted = false
    var declined = false
    var round = 0

    while (true) {
        val tools = round < MAX_TOOL_ROUNDS && actions < MAX_ACTIONS && !declined
        val reply = try {
            writing(write) { written -> provider.stream(key, model, rules, history, tools, written) }
        } catch (e: ProviderError) {
            currentCoroutineContext().ensureActive()
            // What was done counts for more than a sentence about it that broke off.
            write(if (outcomes.isEmpty() && e is InterruptedReply) e.written else "")
            if (outcomes.isNotEmpty()) return Answer(outcomes.joinToString("\n"), local = false, problem = e.message)
            throw e
        }
        val calls = if (tools) parts(reply).mapNotNull { it.optJSONObject("functionCall") } else emptyList()
        if (calls.isEmpty()) {
            return Answer(visibleText(reply).trim().ifEmpty { outcomes.joinToString("\n") }, local = false)
        }
        // Words beside a call may tell of an action that has not run yet.
        write("")

        val parsed = calls.map { it to PhoneTools.parse(it) }
        // Set before the first call runs: calls in one round may be carried out in any order.
        if (parsed.any { it.second?.readsUntrustedContent == true }) untrusted = true
        val results = parsed.map { (call, action) ->
            val result = when {
                declined -> resultOf(SKIPPED)
                calls.size > MAX_CALLS_PER_ROUND || actions >= MAX_ACTIONS -> resultOf(TOO_MANY_ACTIONS)
                round > 0 && action?.allowedAsFollowUp != true -> resultOf(NOT_A_FOLLOW_UP)
                else -> {
                    // Stop may have come while the reply was on its way.
                    currentCoroutineContext().ensureActive()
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

/** Passes on what [stream] has written at most once per [DRAFT_UPDATE_MS], in the caller's own context. */
private suspend fun writing(write: (String) -> Unit, stream: suspend (written: (String) -> Unit) -> JSONObject) =
    coroutineScope {
        val latest = MutableStateFlow("")
        val updates = launch {
            latest.collect {
                if (it.isBlank()) return@collect
                write(it)
                delay(DRAFT_UPDATE_MS)
            }
        }
        try {
            stream { latest.value = it }
        } finally {
            updates.cancel()
        }
    }
