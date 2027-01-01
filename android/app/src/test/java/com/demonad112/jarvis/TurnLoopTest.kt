package com.demonad112.jarvis

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class TurnLoopTest {
    private class Request(val tools: Boolean, val history: List<JSONObject>) {
        /** What the calls of the round before gave back. */
        val outcomes = parts(history.last()).mapNotNull {
            it.optJSONObject("functionResponse")?.getJSONObject("response")?.getString("outcome")
        }
    }

    /** Gives the replies in order and remembers what it was asked. */
    private class FakeProvider(vararg replies: suspend () -> JSONObject) : Provider {
        private val queue = ArrayDeque(replies.toList())
        val requests = mutableListOf<Request>()

        override suspend fun reply(key: String, model: String, instructions: String,
            history: List<JSONObject>, tools: Boolean): JSONObject {
            requests += Request(tools, history.toList())
            return queue.removeFirst()()
        }
        override suspend fun synthesizeSpeech(key: String, text: String, voiceName: String): ByteArray = error("not used")
        override suspend fun webSearch(key: String, model: String, query: String): String = error("not used")
        override suspend fun reviewDocument(key: String, model: String, mimeType: String,
            data: ByteArray, prompt: String): String = error("not used")
    }

    /** Stands in for the phone: remembers the actions, and which of them would run without a question. */
    private class FakePhone(private val answer: (Action?) -> Step = { Step(resultOf("Done: $it")) }) {
        val actions = mutableListOf<Action?>()
        val automatic = mutableListOf<Action>()

        fun perform(action: Action?, untrusted: Boolean): Step {
            actions += action
            if (action != null && shouldAutoApprove(action, ApprovalCategory.entries.toSet(),
                    voiceOnly = false, source = InputSource.Voice, usedUntrustedContentThisTurn = untrusted)
            ) automatic += action
            return answer(action)
        }
    }

    private fun says(text: String): suspend () -> JSONObject = { message("model", text) }
    private fun fails(error: ProviderError): suspend () -> JSONObject = { throw error }
    private fun calls(vararg calls: Pair<String, String>): suspend () -> JSONObject = {
        JSONObject().put("role", "model").put("parts", JSONArray(calls.map { (name, args) ->
            JSONObject().put("functionCall", JSONObject().put("name", name).put("args", JSONObject(args)))
        }))
    }

    private fun run(provider: Provider, phone: FakePhone) = runBlocking {
        runTurn(provider, "key", DEFAULT_MODEL, "rules", listOf(message("user", "Hi"))) { action, untrusted ->
            phone.perform(action, untrusted)
        }
    }.text

    /** Writes its replies in pieces, as Gemini does. Each gets what shows the text so far. */
    private class StreamingProvider(
        vararg replies: suspend (written: (String) -> Unit) -> JSONObject
    ) : Provider by FakeProvider() {
        private val queue = ArrayDeque(replies.toList())
        override suspend fun stream(key: String, model: String, instructions: String, history: List<JSONObject>,
            tools: Boolean, written: (String) -> Unit): JSONObject = queue.removeFirst()(written)
    }

    /** Runs a request and gives its answer and all that was shown of it on the way. */
    private fun watch(provider: Provider, phone: FakePhone): Pair<Result<Answer>, List<String>> = runBlocking {
        val shown = mutableListOf<String>()
        runCatching {
            runTurn(provider, "key", DEFAULT_MODEL, "rules", listOf(message("user", "Hi")), { shown += it }) {
                action, untrusted -> phone.perform(action, untrusted)
            }
        } to shown
    }

    private val lookup = "contacts_lookup" to """{"query":"Mum"}"""
    private val draft = "comms_draft" to """{"channel":"sms","recipient":"+14035550199","body":"I'm late"}"""
    private val battery = "battery_status" to "{}"
    private val flashlight = "device_control" to """{"target":"flashlight","value":"on"}"""
    private val reminder = "set_reminder" to """{"title":"Tea","minutes":5}"""

    @Test fun plainReplyNeedsOneRequest() {
        val provider = FakeProvider(says("Hello."))
        val phone = FakePhone()
        assertEquals("Hello.", run(provider, phone))
        assertEquals(listOf(true), provider.requests.map { it.tools })
        assertTrue(phone.actions.isEmpty())
    }

    @Test fun contactLookupIsFollowedByADraftThatStillAsks() {
        val provider = FakeProvider(calls(lookup), calls(draft), says("The draft is open."))
        val phone = FakePhone { action ->
            Step(resultOf(if (action is Action.ContactsLookup) "Mum: +14035550199" else "SMS draft opened."))
        }
        assertEquals("The draft is open.", run(provider, phone))
        assertEquals(
            listOf(Action.ContactsLookup("Mum"), Action.CommsDraft(CommsChannel.Sms, "+14035550199", null, "I'm late")),
            phone.actions
        )
        assertEquals(listOf<Action>(Action.ContactsLookup("Mum")), phone.automatic)
        assertEquals(listOf("Mum: +14035550199"), provider.requests[1].outcomes)
    }

    @Test fun threeRoundsWithToolsThenOneReplyWithout() {
        val provider = FakeProvider(calls(battery), calls(battery), calls(battery), says("Enough."))
        val phone = FakePhone()
        assertEquals("Enough.", run(provider, phone))
        assertEquals(listOf(true, true, true, false), provider.requests.map { it.tools })
        assertEquals(3, phone.actions.size)
    }

    @Test fun fiveActionsInAll() {
        val provider = FakeProvider(
            calls(battery, battery, battery), calls(battery, battery, battery), says("Enough."))
        val phone = FakePhone()
        assertEquals("Enough.", run(provider, phone))
        assertEquals(5, phone.actions.size)
        assertEquals(listOf(true, true, false), provider.requests.map { it.tools })
        assertEquals(TOO_MANY_ACTIONS, provider.requests.last().outcomes.last())
    }

    @Test fun moreThanThreeCallsAtOnceAreRefusedAsBefore() {
        val provider = FakeProvider(calls(battery, battery, battery, battery), says("Too many."))
        val phone = FakePhone()
        assertEquals("Too many.", run(provider, phone))
        assertTrue(phone.actions.isEmpty())
        assertEquals(List(4) { TOO_MANY_ACTIONS }, provider.requests[1].outcomes)
    }

    @Test fun declinedQuestionEndsTheLoop() {
        val provider = FakeProvider(calls(flashlight), says("Okay, I left it off."))
        val phone = FakePhone { Step(resultOf("You declined the action."), declined = true) }
        assertEquals("Okay, I left it off.", run(provider, phone))
        assertEquals(listOf(true, false), provider.requests.map { it.tools })
        assertEquals(1, phone.actions.size)
    }

    @Test fun declinedOrExpiredQuestionSkipsTheRestOfItsRound() {
        listOf("You declined the action.", "Approval expired.").forEach { outcome ->
            val provider = FakeProvider(calls(flashlight, reminder), says("Okay, I did nothing."))
            val phone = FakePhone { Step(resultOf(outcome), declined = true) }
            assertEquals("Okay, I did nothing.", run(provider, phone))
            assertEquals(listOf<Action>(Action.DeviceControl(DeviceControlTarget.Flashlight, "on")), phone.actions)
            assertEquals(listOf(outcome, SKIPPED), provider.requests[1].outcomes)
            assertEquals(listOf(true, false), provider.requests.map { it.tools })
        }
    }

    @Test fun instantCommandMakesNoProviderCall() = runBlocking {
        suspend fun ask(text: String, provider: Provider, phone: FakePhone) = answerRequest(
            InstantCommands.match(text), text, { true }, provider, "", DEFAULT_MODEL, "rules", listOf(message("user", text))
        ) { action, untrusted -> phone.perform(action, untrusted) }

        val unused = FakeProvider()
        val phone = FakePhone { Step(resultOf("Flashlight turned on.")) }
        assertEquals(Answer("Flashlight turned on.", local = true), ask("Hey Jarvis, turn on the flashlight", unused, phone))
        assertTrue(unused.requests.isEmpty())
        assertEquals(listOf<Action>(Action.DeviceControl(DeviceControlTarget.Flashlight, "on")), phone.actions)

        val asked = FakeProvider(says("Hello."))
        assertEquals(Answer("Hello.", local = false), ask("How are you?", asked, FakePhone()))
        assertEquals(1, asked.requests.size)
    }

    @Test fun failureAfterAnActionShowsWhatWasDone() {
        val provider = FakeProvider(calls(battery), calls(reminder), fails(UnreachableError()))
        val phone = FakePhone { action ->
            Step(resultOf(if (action == Action.Battery) "Battery at 80%." else "Exact reminder scheduled."))
        }
        assertEquals("Battery at 80%.\nExact reminder scheduled.", run(provider, phone))
    }

    @Test fun chunksAreShownAsOneGrowingTextAndNotEachByItself() {
        val words = List(200) { "word$it " }
        val provider = StreamingProvider({ written ->
            val text = StringBuilder()
            words.forEach { written(text.append(it).toString()); delay(1) }
            message("model", text.toString())
        })
        val (answer, shown) = watch(provider, FakePhone())
        val whole = words.joinToString("").trim()
        assertEquals(Answer(whole, local = false), answer.getOrThrow())
        assertTrue("shown ${shown.size} times", shown.size in 2..100)
        assertTrue(shown.zipWithNext().all { (before, after) -> after.startsWith(before) })
        assertTrue(whole.startsWith(shown.last().trim()))
    }

    @Test fun wordsBesideACallAreTakenAwayBeforeItRuns() {
        val shown = mutableListOf<String>()
        val provider = StreamingProvider(
            { written -> written("It is on."); delay(20); calls(flashlight)() }, { says("The flashlight is on.")() })
        val answer = runBlocking {
            runTurn(provider, "key", DEFAULT_MODEL, "rules", listOf(message("user", "Hi")), { shown += it }) { _, _ ->
                assertEquals(listOf("It is on.", ""), shown)
                Step(resultOf("Flashlight turned on."))
            }
        }
        assertEquals("The flashlight is on.", answer.text)
    }

    @Test fun aReplyThatBrokeOffRunsNothingAndIsNoAnswer() {
        val provider = StreamingProvider({ throw InterruptedReply("I will turn", CONNECTION_LOST) })
        val phone = FakePhone()
        val (answer, shown) = watch(provider, phone)
        assertEquals(CONNECTION_LOST, answer.exceptionOrNull()?.message)
        assertEquals(listOf("I will turn"), shown)
        assertTrue(phone.actions.isEmpty())

        // Gemini was reached, so the phone does not look for a command of its own.
        assertThrows(InterruptedReply::class.java) {
            ask("lights on", StreamingProvider({ throw InterruptedReply("", CONNECTION_LOST) }), phone, network = true)
        }
        assertTrue(phone.actions.isEmpty())
    }

    @Test fun aFailureAfterAnActionKeepsItsOutcomeAndSaysWhatWentWrong() {
        val done = FakePhone { Step(resultOf("Exact reminder scheduled.")) }
        for (error in listOf(UnreachableError(), InterruptedReply("I have sched", CONNECTION_LOST))) {
            val (answer, shown) = watch(StreamingProvider({ calls(reminder)() }, { throw error }), done)
            assertEquals(Answer("Exact reminder scheduled.", local = false, problem = error.message), answer.getOrThrow())
            assertEquals("the broken sentence would look like the answer", "", shown.last())
        }
    }

    @Test fun nothingIsApprovedAutomaticallyAfterANotificationWasRead() {
        val provider = FakeProvider(calls("notification_reader" to "{}"), calls(reminder), says("Done."))
        val phone = FakePhone()
        run(provider, phone)
        assertEquals(listOf(Action.NotificationReader(8), Action.Remind("Tea", 5)), phone.actions)
        assertEquals(listOf<Action>(Action.NotificationReader(8)), phone.automatic)

        // The same follow-up does run by itself when nothing from outside was read.
        val trusted = FakePhone()
        run(FakeProvider(calls(battery), calls(reminder), says("Done.")), trusted)
        assertEquals(listOf(Action.Battery, Action.Remind("Tea", 5)), trusted.automatic)
    }

    @Test fun untrustedReadAlsoCoversCallsInTheSameRound() {
        val phone = FakePhone()
        run(FakeProvider(calls(flashlight, lookup), says("Done.")), phone)
        assertEquals(2, phone.actions.size)
        assertEquals(listOf<Action>(Action.ContactsLookup("Mum")), phone.automatic)
    }

    @Test fun aCallOrReplyAfterALookupStillAsks() {
        val call = "start_call" to """{"channel":"phone","name":"Mum","number":"+14035550199"}"""
        val reply = "reply_message" to """{"person":"Mum","text":"Calling you"}"""
        val phone = FakePhone()
        run(FakeProvider(calls(lookup), calls(call, reply), says("Done.")), phone)
        assertEquals(3, phone.actions.filterNotNull().size)
        assertEquals(listOf<Action>(Action.ContactsLookup("Mum")), phone.automatic)
    }

    @Test fun toolOutsideTheListIsRefusedAsAFollowUp() {
        val createEvent = "calendar_control" to """{"op":"create","title":"Dentist"}"""
        val provider = FakeProvider(calls(flashlight), calls(flashlight, createEvent), says("Only once."))
        val phone = FakePhone()
        assertEquals("Only once.", run(provider, phone))
        assertEquals(listOf<Action>(Action.DeviceControl(DeviceControlTarget.Flashlight, "on")), phone.actions)
        assertEquals(listOf(NOT_A_FOLLOW_UP, NOT_A_FOLLOW_UP), provider.requests[2].outcomes)
    }

    private fun ask(text: String, provider: Provider, phone: FakePhone, network: Boolean) =
        request(text, provider, phone, network).text

    private fun request(text: String, provider: Provider, phone: FakePhone, network: Boolean) = runBlocking {
        answerRequest(InstantCommands.match(text), text, { network }, provider, "key", DEFAULT_MODEL, "rules",
            listOf(message("user", text))) { action, untrusted -> phone.perform(action, untrusted) }
    }

    @Test fun withoutANetworkEverydayWordingWorksAndNothingIsAsked() {
        val unused = FakeProvider()
        val phone = FakePhone { Step(resultOf("Flashlight turned on.")) }
        assertEquals("Flashlight turned on.", ask("can you turn on the flash light for me", unused, phone, network = false))
        assertEquals(listOf<Action>(Action.DeviceControl(DeviceControlTarget.Flashlight, "on")), phone.actions)
        assertTrue(unused.requests.isEmpty())
    }

    @Test fun theLooserLookComesOnlyAfterGeminiFailed() {
        val reached = FakeProvider(says("Which light?"))
        val idle = FakePhone()
        assertEquals("Which light?", ask("lights on", reached, idle, network = true))
        assertTrue(idle.actions.isEmpty())

        val phone = FakePhone { Step(resultOf("Flashlight turned on.")) }
        assertEquals("Flashlight turned on.", ask("lights on", FakeProvider(fails(UnreachableError())), phone, network = true))
        assertEquals(1, phone.actions.size)
    }

    @Test fun offlineReplySaysWhatWasHeard() {
        val phone = FakePhone()
        listOf(true, false).forEach { network ->
            val provider = FakeProvider(fails(UnreachableError()))
            assertEquals(OfflineCommands.reply("Play some jazz"), ask("Play some jazz", provider, phone, network))
        }
        assertTrue(phone.actions.isEmpty())
    }

    @Test fun onlyAnAnswerFromGeminiMayBeSentOutToBeSpoken() {
        fun local(text: String, provider: Provider, network: Boolean) = request(text, provider, FakePhone(), network).local
        assertTrue("instant", local("battery level", FakeProvider(), network = true))
        assertTrue("everyday wording", local("lights on", FakeProvider(), network = false))
        assertTrue("not understood", local("Play some jazz", FakeProvider(), network = false))
        assertTrue("Gemini out of reach", local("lights on", FakeProvider(fails(UnreachableError())), network = true))
        assertFalse("Gemini", local("lights on", FakeProvider(says("Which light?")), network = true))
    }

    @Test fun aReplyThatArrivesAfterStopRunsNothing() = runBlocking {
        lateinit var turn: Job
        // Both end normally although the turn was stopped while they were on their way.
        val late = listOf(
            FakeProvider({ turn.cancel(); calls(flashlight)() }),
            FakeProvider({ turn.cancel(); throw UnreachableError() })
        )
        for (provider in late) {
            val phone = FakePhone()
            turn = launch(start = CoroutineStart.LAZY) {
                answerRequest(null, "lights on", { true }, provider, "key", DEFAULT_MODEL, "rules",
                    listOf(message("user", "lights on"))) { action, untrusted -> phone.perform(action, untrusted) }
            }
            turn.join()
            assertEquals(1, provider.requests.size)
            assertTrue(phone.actions.isEmpty())
        }
    }

    @Test fun otherGeminiErrorsAreShownAsTheyAre() {
        val error = assertThrows(ProviderError::class.java) {
            ask("lights on", FakeProvider(fails(ProviderError("Quota reached."))), FakePhone(), network = true)
        }
        assertEquals("Quota reached.", error.message)
    }

    @Test fun stopEndsTheLoopAtOnce() = runBlocking {
        val waiting = CompletableDeferred<Unit>()
        val provider = FakeProvider(calls(battery), { waiting.complete(Unit); awaitCancellation() })
        val phone = FakePhone()
        val turn = launch {
            runTurn(provider, "key", DEFAULT_MODEL, "rules", listOf(message("user", "Hi"))) { action, untrusted ->
                phone.perform(action, untrusted)
            }
            fail("The turn went on after Stop.")
        }
        waiting.await()
        turn.cancelAndJoin()
        assertEquals(2, provider.requests.size)
        assertEquals(1, phone.actions.size)
    }
}
