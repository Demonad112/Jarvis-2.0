package com.demonad112.jarvis

import android.app.Application
import android.content.Context
import android.content.Intent
import androidx.compose.runtime.*
import androidx.datastore.preferences.core.*
import androidx.datastore.preferences.preferencesDataStore
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import org.json.JSONObject
import java.util.UUID

private val Context.preferences by preferencesDataStore("settings")

internal data class Review(val action: Action, val reminder: Reminder?,
    val reply: CompletableDeferred<JSONObject>)

internal class JarvisModel(private val app: Application) : AndroidViewModel(app) {
    private val dao = DeviceDb.open(app).dao()
    private val vault = KeyVault(app)
    private val provider: Provider = Gemini()
    private val weather = WeatherClient()
    val alarms = Reminders(app)
    private val preferences = app.preferences
    private val modelKey = stringPreferencesKey("model")
    private val wordsKey = stringPreferencesKey("instructions")
    private val speechKey = booleanPreferencesKey("read_aloud")
    private val onlineSpeechKey = booleanPreferencesKey("system_recognition")
    private val backgroundKey = stringPreferencesKey("f2_background")
    private val motionKey = stringPreferencesKey("f2_voice_motion")
    private val approvalKey = stringPreferencesKey("f2_approval_placement")
    private val voiceEngineKey = stringPreferencesKey("voice_engine")
    private val voicePresetKey = stringPreferencesKey("voice_preset")
    private val geminiVoiceKey = stringPreferencesKey("gemini_voice")

    val chats = dao.chats()
    val reminders = dao.reminders()
    private val current = MutableStateFlow<String?>(null)
    val selected = current.asStateFlow()
    @OptIn(ExperimentalCoroutinesApi::class)
    val lines = current.flatMapLatest { id -> if (id == null) flowOf(emptyList()) else dao.lines(id) }

    var ready by mutableStateOf(false)
        private set
    var busy by mutableStateOf(false)
        private set
    var testing by mutableStateOf(false)
        private set
    var notice by mutableStateOf("")
        private set
    var failed by mutableStateOf(false)
        private set
    var model by mutableStateOf(DEFAULT_MODEL)
        private set
    var instructions by mutableStateOf("")
        private set
    var readAloud by mutableStateOf(false)
        private set
    var systemSpeech by mutableStateOf(false)
        private set
    var background by mutableStateOf(HudBackground.Titanium)
        private set
    var voiceMotion by mutableStateOf(VoiceMotion.Calm)
        private set
    var approvalPlacement by mutableStateOf(ApprovalPlacement.Center)
        private set
    var voiceEngine by mutableStateOf(VoiceEngineMode.Auto)
        private set
    var voicePreset by mutableStateOf(VoicePreset.ClassicJarvis)
        private set
    var geminiVoice by mutableStateOf(DEFAULT_GEMINI_VOICE)
        private set
    var review by mutableStateOf<Review?>(null)
        private set
    var spoken by mutableStateOf<Pair<String, String>?>(null)
        private set

    private var turn: Job? = null
    private var selectedExplicitly = false

    init {
        viewModelScope.launch {
            preferences.data.catch { if (it is java.io.IOException) emit(emptyPreferences()) else throw it }
                .collect {
                    model = it[modelKey]?.takeIf(MODELS::contains) ?: DEFAULT_MODEL
                    instructions = it[wordsKey].orEmpty()
                    readAloud = it[speechKey] ?: false
                    systemSpeech = it[onlineSpeechKey] ?: false
                    background = HudBackground.fromId(it[backgroundKey])
                    voiceMotion = VoiceMotion.fromId(it[motionKey])
                    approvalPlacement = ApprovalPlacement.fromId(it[approvalKey])
                    voiceEngine = VoiceEngineMode.fromId(it[voiceEngineKey])
                    voicePreset = VoicePreset.fromId(it[voicePresetKey])
                    geminiVoice = it[geminiVoiceKey]?.takeIf(GEMINI_VOICES::contains) ?: DEFAULT_GEMINI_VOICE
                }
        }
        viewModelScope.launch {
            ready = runCatching { withContext(Dispatchers.IO) { vault.read() != null } }
                .getOrElse { report("The saved key could not be opened. Replace it in Settings.", error = true); false }
        }
        viewModelScope.launch {
            val initial = chats.first().firstOrNull()?.id
            if (!selectedExplicitly && current.value == null) current.value = initial
        }
    }

    fun report(text: String = "", error: Boolean = false) {
        notice = text
        failed = error
    }

    fun savePreferences(words: String, aloud: Boolean, system: Boolean) {
        viewModelScope.launch {
            preferences.edit {
                it[wordsKey] = words.trim().take(1200)
                it[speechKey] = aloud
                it[onlineSpeechKey] = system
            }
        }
    }

    fun saveAppearance(
        bg: HudBackground = background,
        motion: VoiceMotion = voiceMotion,
        approval: ApprovalPlacement = approvalPlacement
    ) {
        background = bg
        voiceMotion = motion
        approvalPlacement = approval
        viewModelScope.launch {
            preferences.edit {
                it[backgroundKey] = bg.id
                it[motionKey] = motion.id
                it[approvalKey] = approval.id
            }
        }
    }

    fun saveVoiceSettings(
        engine: VoiceEngineMode = voiceEngine,
        preset: VoicePreset = voicePreset,
        voice: String = geminiVoice
    ) {
        val resolvedVoice = voice.takeIf(GEMINI_VOICES::contains) ?: DEFAULT_GEMINI_VOICE
        voiceEngine = engine
        voicePreset = preset
        geminiVoice = resolvedVoice
        viewModelScope.launch {
            preferences.edit {
                it[voiceEngineKey] = engine.id
                it[voicePresetKey] = preset.id
                it[geminiVoiceKey] = resolvedVoice
            }
        }
    }

    fun previewVoice() {
        spoken = UUID.randomUUID().toString() to "All systems online. Voice calibration is ready."
    }

    suspend fun synthesizeSpeech(text: String): ByteArray? {
        if (voiceEngine == VoiceEngineMode.Offline || !ready) return null
        return try {
            val key = loadKey()
            withContext(Dispatchers.IO) {
                provider.synthesizeSpeech(key, text, geminiVoice)
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (voiceEngine == VoiceEngineMode.Gemini) {
                report(e.safeMessage("Gemini voice playback failed."), error = true)
            }
            null
        }
    }

    fun verifyKey(input: String, candidate: String, onSaved: () -> Unit) {
        val supplied = input.trim()
        if (testing || busy) return
        if (supplied.isNotEmpty() && (supplied.length !in 12..300 || supplied.any { it.code !in 33..126 })) {
            report("Paste a valid Gemini API key.", error = true)
            return
        }
        report()
        testing = true
        viewModelScope.launch {
            try {
                val key = supplied.ifEmpty { loadKey() }
                val result = provider.reply(key, candidate, "Reply with OK.", listOf(message("user", "Connection test.")), false)
                if (visibleText(result).isBlank()) throw ProviderError("Gemini returned no text for the connection test.")
                if (supplied.isNotEmpty()) withContext(Dispatchers.IO) { vault.save(key) }
                preferences.edit { it[modelKey] = candidate }
                ready = true
                report("Gemini connected.")
                onSaved()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                report(e.safeMessage("Could not save the Gemini key."), error = true)
            } finally {
                testing = false
            }
        }
    }

    fun removeKey() {
        if (testing) return
        stop()
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) { vault.clear() }
                ready = false
                report("Gemini key removed.")
            } catch (_: Exception) {
                report("Could not remove the stored key.", error = true)
            }
        }
    }

    fun open(id: String?) {
        selectedExplicitly = true
        stop()
        current.value = id
    }

    fun delete(id: String) {
        if (current.value == id) open(null)
        viewModelScope.launch { dao.deleteChat(id) }
    }

    fun send(input: String) {
        val text = input.trim().take(8000)
        if (text.isBlank() || busy || testing || !ready) return
        busy = true
        report()
        turn = viewModelScope.launch {
            try {
                val key = loadKey()
                val id = current.value ?: UUID.randomUUID().toString().also {
                    dao.addChat(Chat(it, text.take(56), System.currentTimeMillis()))
                    current.value = it
                }
                val history = dao.recent(id).asReversed()
                    .map { message(it.role, it.text.take(8000)) }.toMutableList()
                dao.addLine(Line(chatId = id, role = "user", text = text))
                history += message("user", text)
                val rules = "You are JARVIS, a concise Android assistant. Use phone tools for actual phone actions, " +
                    "live web search, weather, telemetry, lists, countdowns, alarms/timers, device controls, apps, drafts, and media. " +
                    "Only report what the tool confirms. Clarify ambiguous times. " +
                    "One reminder is a relative delay in minutes. Never claim a draft was sent or a call was placed. " +
                    instructions
                val result = provider.reply(key, model, rules, history, true)
                val calls = parts(result).mapNotNull { it.optJSONObject("functionCall") }
                val answer = if (calls.isEmpty()) visibleText(result) else {
                    val results = if (calls.size > 3) calls.map { it to resultOf("Too many actions in one turn.") }
                    else calls.map { call -> call to perform(PhoneTools.parse(call), key) }
                    history += result
                    history += functionResults(results)
                    val outcomes = results.joinToString("\n") { it.second.optString("outcome") }
                    val followUp = try {
                        visibleText(provider.reply(key, model, rules, history, false))
                    } catch (e: CancellationException) {
                        throw e
                    } catch (_: ProviderError) {
                        ""
                    }
                    followUp.ifBlank { outcomes }
                }
                if (answer.isBlank()) throw ProviderError("Gemini did not return a text reply.")
                dao.addLine(Line(chatId = id, role = "model", text = answer))
                if (readAloud) spoken = UUID.randomUUID().toString() to answer
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                report(e.safeMessage("This turn could not be completed."), error = true)
            } finally {
                review = null
                busy = false
            }
        }
    }

    fun acknowledgePlayback(id: String) {
        if (spoken?.first == id) spoken = null
    }

    fun stop() {
        turn?.cancel()
        review = null
        spoken = null
    }

    private suspend fun loadKey(): String = try {
        withContext(Dispatchers.IO) { vault.read() }
            ?: throw ProviderError("Add a Gemini API key in Settings.")
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        throw ProviderError(e.safeMessage("Replace the unreadable key in Settings."))
    }

    private suspend fun perform(action: Action?, key: String): JSONObject {
        if (action == null) return resultOf("Unsupported action or invalid arguments.")
        if (!action.requiresApproval) {
            return executeReadOnly(action, key)
        }
        val reminder = (action as? Action.Remind)?.let {
            Reminder(UUID.randomUUID().toString(), it.title,
                System.currentTimeMillis() + it.minutes * 60_000L, alarms.exactAccess())
        }
        val pending = Review(action, reminder, CompletableDeferred())
        review = pending
        return withTimeoutOrNull(90_000) { pending.reply.await() }
            .also { if (review === pending) review = null }
            ?: resultOf("Approval expired.")
    }

    private suspend fun executeReadOnly(action: Action, key: String): JSONObject = when (action) {
        Action.Battery -> {
            val battery = batteryStatus(app)
            resultOf(battery.percent?.let { "Battery at $it%, ${battery.condition.lowercase()}." }
                ?: "Battery status is unavailable.")
        }
        Action.DeviceTelemetry -> resultOf(withContext(Dispatchers.IO) { formatDeviceTelemetryReport(app) })
        is Action.WebSearch -> try {
            resultOf(withContext(Dispatchers.IO) { provider.webSearch(key, model, action.query) })
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            resultOf(e.safeMessage("Web search failed."))
        }
        is Action.WeatherReport -> try {
            resultOf(withContext(Dispatchers.IO) { weather.forecast(action.location) })
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            resultOf(e.safeMessage("Weather lookup failed."))
        }
        is Action.ListManager -> withContext(Dispatchers.IO) {
            when (action.op) {
                ListOp.List -> {
                    val names = dao.listNames()
                    if (names.isEmpty()) resultOf("No saved lists yet.")
                    else resultOf("Saved lists: ${names.joinToString(", ")}.")
                }
                ListOp.Read -> {
                    val items = dao.listItems(action.listName)
                    if (items.isEmpty()) resultOf("Your ${action.listName} list is empty.")
                    else resultOf("${action.listName} list: ${items.joinToString(", ") { it.text }}.")
                }
                else -> resultOf("List modification requires approval.")
            }
        }
        is Action.CountdownEvents -> withContext(Dispatchers.IO) {
            val events = dao.countdowns()
            if (events.isEmpty()) resultOf("No countdown events saved.")
            else {
                val now = System.currentTimeMillis()
                val formatted = events.joinToString("; ") { event ->
                    "${event.title}: ${formatCountdownRemaining(event.targetEpochMs, now)}"
                }
                resultOf("Countdowns: $formatted.")
            }
        }
        else -> resultOf("Action requires user approval.")
    }

    fun approve(pending: Review, launch: (Intent) -> Boolean) {
        if (review !== pending || turn?.isActive != true) return
        review = null
        when (val action = pending.action) {
            is Action.Remind -> {
                val reminder = requireNotNull(pending.reminder)
                viewModelScope.launch {
                    val outcome = saveReminder(reminder)
                    report(outcome)
                    pending.reply.complete(resultOf(outcome))
                }
            }
            is Action.ListManager -> {
                viewModelScope.launch {
                    val outcome = withContext(Dispatchers.IO) {
                        when (action.op) {
                            ListOp.Add -> {
                                val text = requireNotNull(action.item)
                                dao.addListItem(
                                    ListItem(
                                        id = UUID.randomUUID().toString(),
                                        listName = action.listName,
                                        text = text,
                                        created = System.currentTimeMillis()
                                    )
                                )
                                "Added \"$text\" to ${action.listName} list."
                            }
                            ListOp.Remove -> {
                                val text = requireNotNull(action.item)
                                val removed = dao.removeListItem(action.listName, text)
                                if (removed > 0) "Removed \"$text\" from ${action.listName} list."
                                else "\"$text\" was not found on ${action.listName} list."
                            }
                            ListOp.Clear -> {
                                val cleared = dao.clearList(action.listName)
                                if (cleared > 0) "Cleared $cleared item(s) from ${action.listName} list."
                                else "${action.listName} list was already empty."
                            }
                            else -> "No list change made."
                        }
                    }
                    report(outcome)
                    pending.reply.complete(resultOf(outcome))
                }
            }
            is Action.CountdownEvents -> {
                viewModelScope.launch {
                    val outcome = withContext(Dispatchers.IO) {
                        when (action.op) {
                            CountdownOp.Add -> {
                                val title = requireNotNull(action.title)
                                val dateIso = requireNotNull(action.dateIso)
                                val targetMs = parseCountdownEpochMs(dateIso)
                                if (targetMs == null) {
                                    "Invalid countdown date \"$dateIso\"."
                                } else {
                                    dao.addCountdown(
                                        CountdownEvent(
                                            id = UUID.randomUUID().toString(),
                                            title = title,
                                            targetEpochMs = targetMs,
                                            created = System.currentTimeMillis()
                                        )
                                    )
                                    "Saved countdown \"$title\" (${formatCountdownRemaining(targetMs)})."
                                }
                            }
                            CountdownOp.Remove -> {
                                val title = requireNotNull(action.title)
                                val removed = dao.removeCountdown(title)
                                if (removed > 0) "Removed countdown \"$title\"."
                                else "No countdown named \"$title\" was found."
                            }
                            else -> "No countdown change made."
                        }
                    }
                    report(outcome)
                    pending.reply.complete(resultOf(outcome))
                }
            }
            is Action.DeviceControl -> {
                val outcome = executeDeviceControl(app, action, launch)
                report(outcome)
                pending.reply.complete(resultOf(outcome))
            }
            is Action.OpenApp -> {
                val intent = resolveAppLaunchIntent(app, action.appName)
                val opened = intent != null && launch(intent)
                val outcome = if (opened) "Opened ${action.appName}."
                else "Could not find an installed app matching \"${action.appName}\"."
                pending.reply.complete(resultOf(outcome))
            }
            is Action.MediaControl -> {
                val outcome = executeMediaControl(app, action, launch)
                pending.reply.complete(resultOf(outcome))
            }
            else -> {
                val intent = PhoneTools.intent(action)
                val opened = intent != null && launch(intent)
                pending.reply.complete(resultOf(if (!opened) "No Android app handled the action." else
                    when (action) {
                        is Action.Draft -> "Share sheet opened. The draft has not been sent."
                        is Action.Maps -> "The map search opened."
                        Action.SettingsScreen -> "Android settings opened."
                        is Action.SetAlarmOrTimer -> when (action.kind) {
                            AlarmKind.Alarm -> "Clock alarm screen opened."
                            AlarmKind.Timer -> "Clock timer screen opened."
                        }
                        is Action.CommsDraft -> when (action.channel) {
                            CommsChannel.Sms -> "SMS draft opened for ${action.recipient}. The message has not been sent."
                            CommsChannel.WhatsApp -> "WhatsApp draft opened for ${action.recipient}. The message has not been sent."
                            CommsChannel.Email -> "Email draft opened for ${action.recipient}. The email has not been sent."
                            CommsChannel.Call -> "Phone dialer opened for ${action.recipient}. Confirm to place the call."
                        }
                        else -> "Action opened."
                    }))
            }
        }
    }

    fun reject(pending: Review) {
        if (review !== pending) return
        review = null
        pending.reply.complete(resultOf("You declined the action."))
    }

    fun addReminder(title: String, minutes: Int, exact: Boolean) {
        val clean = title.trim().take(180)
        if (clean.isBlank() || minutes !in 1..10080) {
            report("Enter a reminder and a delay of 1 to 10080 minutes.", error = true)
            return
        }
        viewModelScope.launch {
            report(saveReminder(Reminder(UUID.randomUUID().toString(), clean,
                System.currentTimeMillis() + minutes * 60_000L, exact)))
        }
    }

    private suspend fun saveReminder(reminder: Reminder): String = try {
        alarms.add(reminder)
        if (reminder.exact) "Exact reminder scheduled." else "Approximate reminder scheduled."
    } catch (e: CancellationException) {
        throw e
    } catch (_: Exception) {
        when {
            !alarms.notifications() -> "Enable notifications in Android settings to schedule a reminder."
            reminder.exact && !alarms.exactAccess() -> "Exact alarm access is off. Choose an approximate reminder."
            else -> "Android could not schedule this reminder."
        }
    }

    fun removeReminder(id: String) {
        viewModelScope.launch { alarms.remove(id) }
    }

    fun recoverAlarms() {
        viewModelScope.launch { alarms.recover() }
    }
}

private fun resultOf(text: String) = JSONObject().put("outcome", text)
private fun Exception.safeMessage(fallback: String) = (this as? ProviderError)?.message ?: fallback
