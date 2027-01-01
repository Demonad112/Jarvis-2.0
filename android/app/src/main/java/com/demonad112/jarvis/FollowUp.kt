package com.demonad112.jarvis

import android.speech.SpeechRecognizer
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.util.Locale

/** How long a follow-up waits for someone to start speaking. */
internal const val FOLLOW_UP_SILENCE_MS = 6_000L

/** Lets the last word fade in the room before the microphone opens. */
internal const val FOLLOW_UP_PAUSE_MS = 300L

/** Keeps a television from holding a conversation. */
internal const val MAX_FOLLOW_UPS = 10

internal const val FOLLOW_UP_HINT = "Listening again. Say \"that's all\" to stop."

/** What to do about listening again: nothing yet, open the microphone, or let it go. */
internal enum class FollowUpStep { Wait, Listen, Drop }

/** [due] is true from the answer to a spoken request until JARVIS listens again or lets it go. */
internal fun followUpStep(
    due: Boolean,
    switchedOn: Boolean,
    canListen: Boolean,
    inFront: Boolean,
    onHud: Boolean,
    listening: Boolean,
    thinking: Boolean,
    speaking: Boolean,
    approvalOpen: Boolean,
    callRinging: Boolean,
    failed: Boolean,
    inARow: Int
): FollowUpStep = when {
    !due -> FollowUpStep.Wait
    !switchedOn || !canListen || !inFront || !onHud || listening || approvalOpen || callRinging || failed ||
        inARow >= MAX_FOLLOW_UPS -> FollowUpStep.Drop
    thinking || speaking -> FollowUpStep.Wait
    else -> FollowUpStep.Listen
}

/** Recognition errors that only mean nobody said anything. A follow-up ends on them without a message. */
internal fun isSilence(recognitionError: Int): Boolean =
    recognitionError == SpeechRecognizer.ERROR_NO_MATCH || recognitionError == SpeechRecognizer.ERROR_SPEECH_TIMEOUT

private val closingPhrase = Regex(
    "(?:(?:no|ok|okay|thanks|thank you) )?" +
        "(?:that's all|that is all|that's it|that'll be all|that will be all|nothing else|" +
        "stop|stop listening|thanks|thank you|never mind|nevermind|goodbye|bye)" +
        "(?: for now)?(?: jarvis)?"
)

/** Whether the whole sentence ends the conversation. It counts only in a follow-up. English only. */
internal fun isClosingPhrase(text: String): Boolean = closingPhrase.matches(
    text.lowercase(Locale.US).replace('\u2019', '\'').replace(Regex("[,.!?]"), " ").replace(Regex("\\s+"), " ").trim()
)

/** Where the conversation stands. Kept in the model, so that a turned phone does not lose the count. */
internal class FollowUps {
    /** A spoken request was answered and nobody has been listened to since. */
    var due by mutableStateOf(false)

    /** The microphone was last opened by a follow-up, not by the person. */
    var active by mutableStateOf(false)
        private set
    var inARow by mutableStateOf(0)
        private set

    private var inFront = true

    /** A request was answered. An answer that comes while the app is away never opens the microphone later. */
    fun answered(listenAgain: Boolean) {
        due = listenAgain && inFront
    }

    /** The app came to the front, or left it, which cancels a follow-up that was still to come. */
    fun movedToFront(now: Boolean) {
        inFront = now
        if (!now) due = false
    }

    /** Call this whenever the microphone opens. */
    fun opened(followUp: Boolean) {
        due = false
        active = followUp
        inARow = if (followUp) inARow + 1 else 0
    }
}
