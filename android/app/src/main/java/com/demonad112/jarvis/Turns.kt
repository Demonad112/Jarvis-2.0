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

    /** True once its whole answer is being saved. */
    internal var answered = false
}

/**
 * The reply to the last request. While Gemini writes it, [text] grows. It is finished only when [savedAs] is set,
 * the number of its [Line] in the chat. With [interrupted] it stays as it is, is not saved and is not spoken.
 */
internal data class Draft(
    val turnId: String, val text: String, val local: Boolean = false,
    val interrupted: Boolean = false, val savedAs: Long? = null
)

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
 * reply as it is written, the reply to say aloud and the follow-up. Only the current turn can change any of these, so whatever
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

    /** The words of the last request, and its reply as far as there is one. Both stay until the next request. */
    var asked by mutableStateOf<String?>(null)
        private set
    var draft by mutableStateOf<Draft?>(null)
        private set

    /** An action of the current turn is running. */
    var acting by mutableStateOf(false)
        private set
    val followUps = FollowUps()

    fun owns(turn: Turn) = current === turn

    /** Stops the turn before it, if there is one. */
    fun start(request: String, work: suspend (Turn) -> Unit) {
        clear()
        val turn = Turn()
        asked = request
        current = turn
        turn.job = scope.launch(start = CoroutineStart.LAZY) {
            try {
                work(turn)
            } finally {
                if (owns(turn)) {
                    current = null
                    review = null
                    leaveDraft()
                }
            }
        }.also { it.start() }
    }

    fun stop() {
        val stopped = current
        current = null
        review = null
        spoken = null
        acting = false
        followUps.due = false
        if (stopped == null) return
        // An answer that is being saved is complete.
        if (!stopped.answered) leaveDraft()
        stopped.job?.cancel()
        if (stopped.outcomes.isNotEmpty()) unanswered(stopped, stopped.outcomes.joinToString("\n"))
    }

    /** Stops, and takes the last request and its reply off the screen. */
    fun clear() {
        stop()
        asked = null
        draft = null
    }

    /** What a turn wrote without getting to the end of its answer was interrupted. */
    private fun leaveDraft() {
        draft?.let { if (it.savedAs == null) draft = it.copy(interrupted = true) }
    }

    /** Shows the reply of [turn] as far as it is written. An empty [text] takes it away again. */
    fun write(turn: Turn, text: String) {
        if (owns(turn)) draft = if (text.isBlank()) null else Draft(turn.id, text)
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

    /** Runs an action, which the screen shows. Stop ends it, so this is for one that changes nothing. */
    suspend fun <T> run(turn: Turn, act: suspend () -> T): T {
        mustOwn(turn)
        acting = true
        try {
            return act()
        } finally {
            if (owns(turn)) acting = false
        }
    }

    /** Stop prevents an action until this point. From here it runs to its end and its outcome is kept. */
    suspend fun carryOut(turn: Turn, act: suspend () -> String): String {
        val outcome = run(turn) {
            withContext(NonCancellable) {
                act().also { if (owns(turn)) turn.outcomes += it else unanswered(turn, it) }
            }
        }
        mustOwn(turn)
        return outcome
    }

    /**
     * Saves the answer once; [save] gives the number of its line. Stopped before this, nothing is saved;
     * stopped during it, nothing is said. Only an answer without a problem may open the microphone again.
     */
    suspend fun answer(turn: Turn, answer: Answer, aloud: () -> Boolean, listenAgain: Boolean, save: suspend () -> Long) {
        mustOwn(turn)
        // From here the answer tells what was done.
        turn.outcomes.clear()
        turn.answered = true
        // The draft may still lack the end, and a local answer had none.
        draft = Draft(turn.id, answer.text, answer.local)
        withContext(NonCancellable) {
            val line = save()
            draft?.let { if (it.turnId == turn.id) draft = it.copy(savedAs = line) }
        }
        mustOwn(turn)
        if (aloud()) spoken = Spoken(turn.id, answer.text, answer.local)
        followUps.answered(listenAgain && answer.problem == null)
    }

    fun say(text: String) {
        spoken = Spoken(UUID.randomUUID().toString(), text, local = false)
    }

    fun acknowledgePlayback(id: String) {
        if (spoken?.id == id) spoken = null
    }
}
