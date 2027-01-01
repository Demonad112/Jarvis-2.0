package com.demonad112.jarvis

import android.content.Intent
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

/** A request from sending to its reply, with the phone's actions and Gemini replaced by fakes. */
class TurnsTest {
    private val launch: (Intent) -> Boolean = { true }
    private val flashlight = Action.DeviceControl(DeviceControlTarget.Flashlight, "on")

    /** What JarvisModel does with a request, without Android: always asks, then carries out. */
    private class Desk(scope: CoroutineScope, approvalMs: Long = 90_000, private val provider: Provider = NoProvider) {
        val carriedOut = mutableListOf<Action>()
        val saved = mutableListOf<Answer>()
        val late = mutableListOf<String>()
        val turns = Turns(scope, approvalMs) { _, outcome -> late += outcome }
        var act: suspend (Action) -> String = { "Done." }
        var save: suspend () -> Unit = {}

        fun send(text: String, listenAgain: Boolean = true) = turns.start { turn ->
            val answer = answerRequest(
                InstantCommands.match(text), text, { true }, provider, "key", DEFAULT_MODEL, "rules",
                listOf(message("user", text))
            ) { action, _ -> perform(turn, requireNotNull(action)) }
            turns.answer(turn, answer, { true }, listenAgain) {
                save()
                saved += answer
            }
        }

        private suspend fun perform(turn: Turn, action: Action): Step {
            turns.mustOwn(turn)
            if (!action.requiresApproval) return Step(resultOf("Battery at 80%."))
            return when (turns.ask(turn, action, null)) {
                null -> Step(resultOf("Approval expired."), declined = true)
                Decision.Declined -> Step(resultOf("You declined the action."), declined = true)
                is Decision.Approved -> Step(resultOf(turns.carryOut(turn) {
                    carriedOut += action
                    act(action)
                }))
            }
        }
    }

    private object NoProvider : Provider {
        override suspend fun reply(key: String, model: String, instructions: String,
            history: List<JSONObject>, tools: Boolean): JSONObject = throw AssertionError("Gemini was asked")
        override suspend fun synthesizeSpeech(key: String, text: String, voiceName: String): ByteArray =
            throw AssertionError("A cloud voice was asked")
        override suspend fun webSearch(key: String, model: String, query: String): String = error("not used")
        override suspend fun reviewDocument(key: String, model: String, mimeType: String,
            data: ByteArray, prompt: String): String = error("not used")
    }

    /** Gives the replies in order; the last one may wait. */
    private class Replies(vararg replies: suspend () -> JSONObject) : Provider by NoProvider {
        private val queue = ArrayDeque(replies.toList())
        override suspend fun reply(key: String, model: String, instructions: String,
            history: List<JSONObject>, tools: Boolean): JSONObject = queue.removeFirst()()
    }

    private fun calls(name: String, args: String) = JSONObject().put("role", "model").put("parts", JSONArray().put(
        JSONObject().put("functionCall", JSONObject().put("name", name).put("args", JSONObject(args)))))

    private suspend fun settle() = repeat(20) { yield() }

    private suspend fun Turns.question(): Review {
        settle()
        return requireNotNull(review) { "No question appeared" }
    }

    private fun Desk.assertNothingIsLeft() {
        assertNull(turns.current)
        assertNull(turns.review)
        assertNull("something would be said", turns.spoken)
        assertFalse("the microphone would open", turns.followUps.due)
    }

    @Test fun anApprovedActionRunsInTheTurnThatAsked() = runBlocking {
        val desk = Desk(this)
        desk.act = { "Flashlight turned on." }
        desk.send("turn on the flashlight")
        val question = desk.turns.question()
        assertEquals(flashlight, question.action)
        assertEquals(desk.turns.current?.id, question.turnId)

        desk.turns.decide(question, Decision.Approved(launch))
        settle()
        assertEquals(listOf<Action>(flashlight), desk.carriedOut)
        assertEquals(listOf(Answer("Flashlight turned on.", local = true)), desk.saved)
        assertEquals(Spoken(question.turnId, "Flashlight turned on.", local = true), desk.turns.spoken)
        assertTrue(desk.turns.followUps.due)
        assertNull(desk.turns.current)
        assertTrue(desk.late.isEmpty())
    }

    @Test fun stopBeforeTheApprovalRunsNothingAndALateApprovalDoesNothing() = runBlocking {
        val desk = Desk(this)
        desk.send("turn on the flashlight")
        val question = desk.turns.question()
        desk.turns.stop()
        desk.assertNothingIsLeft()
        desk.turns.decide(question, Decision.Approved(launch))
        settle()
        assertTrue(desk.carriedOut.isEmpty())
        assertTrue(desk.saved.isEmpty())
        desk.assertNothingIsLeft()
    }

    @Test fun stopRightAfterTheApprovalStillPreventsTheAction() = runBlocking {
        val desk = Desk(this)
        desk.send("turn on the flashlight")
        // Approved and stopped before the turn had a chance to go on.
        desk.turns.decide(desk.turns.question(), Decision.Approved(launch))
        desk.turns.stop()
        settle()
        assertTrue(desk.carriedOut.isEmpty())
        assertTrue(desk.late.isEmpty())
        desk.assertNothingIsLeft()
    }

    @Test fun anActionThatAlreadyBeganIsFinishedAndItsOutcomeShown() = runBlocking {
        val desk = Desk(this)
        val began = CompletableDeferred<Unit>()
        val finish = CompletableDeferred<Unit>()
        desk.act = { began.complete(Unit); finish.await(); "Flashlight turned on." }
        desk.send("turn on the flashlight")
        desk.turns.decide(desk.turns.question(), Decision.Approved(launch))
        began.await()
        desk.turns.stop()
        desk.assertNothingIsLeft()
        assertTrue("not known yet", desk.late.isEmpty())

        finish.complete(Unit)
        settle()
        assertEquals(listOf("Flashlight turned on."), desk.late)
        assertTrue(desk.saved.isEmpty())
        desk.assertNothingIsLeft()
    }

    @Test fun stopAfterAnActionShowsWhatWasDoneOnce() = runBlocking {
        val desk = Desk(this, provider = Replies(
            { calls("device_control", """{"target":"flashlight","value":"on"}""") },
            { awaitCancellation() }
        ))
        desk.act = { "Flashlight turned on." }
        desk.send("make it bright in here")
        desk.turns.decide(desk.turns.question(), Decision.Approved(launch))
        settle()
        assertNotNull("Gemini has not answered yet", desk.turns.current)
        desk.turns.stop()
        settle()
        assertEquals(listOf("Flashlight turned on."), desk.late)
        assertTrue(desk.saved.isEmpty())
        desk.assertNothingIsLeft()
    }

    @Test fun aNewRequestReplacesTheOldOneAndKeepsItsOwnQuestion() = runBlocking {
        val desk = Desk(this)
        desk.send("turn on the flashlight")
        val old = desk.turns.question()
        desk.send("remind me to stretch in 20 minutes")
        val new = desk.turns.question()
        assertNotEquals(old.turnId, new.turnId)

        desk.turns.decide(old, Decision.Approved(launch))
        settle()
        assertTrue("the old approval ran something", desk.carriedOut.isEmpty())
        assertSame("the end of the old turn took the new question away", new, desk.turns.review)
        assertEquals(new.turnId, desk.turns.current?.id)

        desk.turns.decide(new, Decision.Approved(launch))
        settle()
        assertEquals(listOf<Action>(Action.Remind("Stretch", 20)), desk.carriedOut)
        assertEquals(1, desk.saved.size)
    }

    @Test fun aLateOutcomeLeavesTheNewRequestAlone() = runBlocking {
        val desk = Desk(this)
        val finish = CompletableDeferred<Unit>()
        desk.act = { finish.await(); "Flashlight turned on." }
        desk.send("turn on the flashlight")
        desk.turns.decide(desk.turns.question(), Decision.Approved(launch))
        settle()
        desk.send("remind me to stretch in 20 minutes")
        val new = desk.turns.question()
        finish.complete(Unit)
        settle()
        assertEquals(listOf("Flashlight turned on."), desk.late)
        assertSame(new, desk.turns.review)
        assertNull(desk.turns.spoken)
        desk.turns.stop()
    }

    @Test fun stopWhileTheAnswerIsSavedKeepsItButSaysNothing() = runBlocking {
        val desk = Desk(this)
        val saving = CompletableDeferred<Unit>()
        val finish = CompletableDeferred<Unit>()
        desk.save = { saving.complete(Unit); finish.await() }
        desk.send("battery level")
        saving.await()
        desk.turns.stop()
        finish.complete(Unit)
        settle()
        assertEquals(listOf(Answer("Battery at 80%.", local = true)), desk.saved)
        desk.assertNothingIsLeft()
    }

    @Test fun stopAfterTheAnswerCancelsPlaybackAndFollowUp() = runBlocking {
        val desk = Desk(this)
        desk.send("battery level")
        settle()
        assertNotNull(desk.turns.spoken)
        assertTrue(desk.turns.followUps.due)
        desk.turns.stop()
        desk.assertNothingIsLeft()
    }

    @Test fun anExpiredQuestionRunsNothingLater() = runBlocking {
        val desk = Desk(this, approvalMs = 20)
        desk.send("turn on the flashlight")
        val question = desk.turns.question()
        desk.turns.current?.job?.join()
        assertEquals(listOf("Approval expired."), desk.saved.map { it.text })
        desk.turns.decide(question, Decision.Approved(launch))
        settle()
        assertTrue(desk.carriedOut.isEmpty())
    }

    @Test fun theApprovalTimeEndsWithTheApproval() = runBlocking {
        // Measured to the end of the action before, so a slow one was reported as expired although it ran.
        val desk = Desk(this, approvalMs = 200)
        desk.act = { kotlinx.coroutines.delay(400); "Lights on." }
        desk.send("turn on the flashlight")
        val job = desk.turns.current?.job
        desk.turns.decide(desk.turns.question(), Decision.Approved(launch))
        job?.join()
        assertEquals(listOf("Lights on."), desk.saved.map { it.text })
    }

    @Test fun decliningRunsNothing() = runBlocking {
        val desk = Desk(this)
        desk.send("turn on the flashlight")
        desk.turns.decide(desk.turns.question(), Decision.Declined)
        settle()
        assertTrue(desk.carriedOut.isEmpty())
        assertEquals(listOf("You declined the action."), desk.saved.map { it.text })
    }

    @Test fun aLocalCommandIsAnsweredAndSpokenWithoutAnyCloudRequest() = runBlocking {
        val desk = Desk(this)
        // NoProvider and these voices fail the test when they are asked for anything.
        val piper = Speech.InPieces {}
        val voices = VoiceSources(
            gemini = { throw AssertionError("Gemini's voice was asked") },
            elevenLabs = { throw AssertionError("ElevenLabs was asked") },
            piper = { piper }, piperDownloaded = { true }
        )
        for (request in LOCAL_ACTIONS + "remind me to stretch in 20 minutes") {
            desk.send(request)
            settle()
            desk.turns.review?.let { desk.turns.decide(it, Decision.Approved(launch)) }
            settle()
            val spoken = requireNotNull(desk.turns.spoken) { request }
            assertTrue(request, spoken.local)
            for (engine in VoiceEngineMode.entries) {
                val speech = makeSpeech(engine, spoken.local, androidVoice = false, voices)
                assertSame("$request, $engine", piper, speech)
            }
        }
    }
}
