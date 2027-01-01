package com.demonad112.jarvis

import android.content.Intent
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.util.UUID

/** How long a question about an action stays open. */
private const val APPROVAL_MS = 90_000L

/** One request, from when it is sent until it is answered, stopped or replaced. */
internal class Turn(val id: String = UUID.randomUUID().toString()) {
    /** Where its answer is saved. */
    var chat: String? = null
    internal var job: Job? = null

    /** What the actions carried out so far gave back, until the answer is saved. */
    internal val outcomes = mutableListOf<String>()
}

internal sealed interface Decision {
    class Approved(val launch: (Intent) -> Boolean) : Decision
    data object Declined : Decision
}

/** The question about one [action] of the request [turnId]. */
internal class Review(val turnId: String, val action: Action, val reminder: Reminder?) {
    internal val decision = CompletableDeferred<Decision>()
}

/** A reply to say aloud. With [local] it is said by a voice on the phone. */
internal data class Spoken(val id: String, val text: String, val local: Boolean)

/**
 * The request JARVIS is working on, and all that belongs to it: its job, its question, its actions, the
 * reply to say aloud and the follow-up. Only the current turn can change any of these, so whatever
 * arrives late from a stopped or replaced one has no effect.
 *
 * The one exception is an action that Stop came too late for. It runs to its end, because breaking it off
 * would leave its result unknown. [unanswered] then gets its outcome, which no reply will mention.
 *
 * Use it on one thread, the main one in the app.
 */
internal class Turns(
    private val scope: CoroutineScope,
    private val approvalMs: Long = APPROVAL_MS,
    private val unanswered: (turn: Turn, outcome: String) -> Unit
) {
    var current by mutableStateOf<Turn?>(null)
        private set
    var review by mutableStateOf<Review?>(null)
        private set
    var spoken by mutableStateOf<Spoken?>(null)
        private set
    val followUps = FollowUps()

    fun owns(turn: Turn) = current === turn

    /** Stops the turn before it, if there is one. */
    fun start(work: suspend (Turn) -> Unit) {
        stop()
        val turn = Turn()
        current = turn
        turn.job = scope.launch(start = CoroutineStart.LAZY) {
            try {
                work(turn)
            } finally {
                if (owns(turn)) {
                    current = null
                    review = null
                }
            }
        }.also { it.start() }
    }

    fun stop() {
        val stopped = current
        current = null
        review = null
        spoken = null
        followUps.due = false
        if (stopped == null) return
        stopped.job?.cancel()
        if (stopped.outcomes.isNotEmpty()) unanswered(stopped, stopped.outcomes.joinToString("\n"))
    }

    /** Ends the work of a turn that was stopped or replaced. */
    suspend fun mustOwn(turn: Turn) {
        currentCoroutineContext().ensureActive()
        if (!owns(turn)) throw CancellationException("The turn was stopped.")
    }

    /** Asks the person about one action. Null means that the question expired. */
    suspend fun ask(turn: Turn, action: Action, reminder: Reminder?): Decision? {
        mustOwn(turn)
        val pending = Review(turn.id, action, reminder)
        review = pending
        return try {
            withTimeoutOrNull(approvalMs) { pending.decision.await() }
        } finally {
            if (review === pending) review = null
        }
    }

    /** The answer to a question that is no longer open does nothing. */
    fun decide(pending: Review, decision: Decision) {
        if (review !== pending) return
        review = null
        pending.decision.complete(decision)
    }

    /** Stop prevents an action until this point. From here it runs to its end and its outcome is kept. */
    suspend fun carryOut(turn: Turn, act: suspend () -> String): String {
        mustOwn(turn)
        val outcome = withContext(NonCancellable) {
            act().also { if (owns(turn)) turn.outcomes += it else unanswered(turn, it) }
        }
        mustOwn(turn)
        return outcome
    }

    /** Saves the answer once. Stopped before this, nothing is saved; stopped during it, nothing is said. */
    suspend fun answer(turn: Turn, answer: Answer, aloud: () -> Boolean, listenAgain: Boolean, save: suspend () -> Unit) {
        mustOwn(turn)
        // From here the answer tells what was done.
        turn.outcomes.clear()
        withContext(NonCancellable) { save() }
        mustOwn(turn)
        if (aloud()) spoken = Spoken(turn.id, answer.text, answer.local)
        followUps.answered(listenAgain)
    }

    fun say(text: String) {
        spoken = Spoken(UUID.randomUUID().toString(), text, local = false)
    }

    fun acknowledgePlayback(id: String) {
        if (spoken?.id == id) spoken = null
    }
}
