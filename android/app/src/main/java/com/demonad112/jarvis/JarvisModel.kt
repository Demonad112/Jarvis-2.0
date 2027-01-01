package com.demonad112.jarvis

import android.app.Application
import android.content.Context
import android.content.Intent
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.text.format.DateFormat
import android.util.Log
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

internal class JarvisModel(private val app: Application) : AndroidViewModel(app) {
    private val dao = DeviceDb.open(app).dao()
    private val vault = KeyVault(app)
    private val elevenLabsVault = SecretVault(app, "credential_elevenlabs", "jarvis_elevenlabs_v1")
    private val haVault = SecretVault(app, "credential_home_assistant", "jarvis_ha_v1")
    private val provider: Provider = Gemini()
    private val weather = WeatherClient()
    private val briefing = BriefingReader(app, dao, weather)
    private val elevenLabs = ElevenLabsClient()
    private val homeAssistant = HomeAssistantClient()
    private val piperModels = PiperModelManager(app.filesDir)
    private val sherpa = SherpaOnnxEngine(piperModels)
    private val approvalPrefs = ApprovalPrefs(app)
    val alarms = Reminders(app)
    val network = NetworkMonitor(app)

    private val preferences = app.preferences
    private val modelKey = stringPreferencesKey("model")
    private val wordsKey = stringPreferencesKey("instructions")
    private val speechKey = booleanPreferencesKey("read_aloud")
    private val onlineSpeechKey = booleanPreferencesKey("system_recognition")
    private val wakeWordKey = booleanPreferencesKey("wake_word")
    private val backgroundKey = stringPreferencesKey("f2_background")
    private val motionKey = stringPreferencesKey("f2_voice_motion")
    private val approvalKey = stringPreferencesKey("f2_approval_placement")
    private val lookKey = booleanPreferencesKey("look_to_talk")
    private val followUpKey = booleanPreferencesKey("follow_up_listening")
    private val voiceEngineKey = stringPreferencesKey("voice_engine")
    private val voicePresetKey = stringPreferencesKey("voice_preset")
    private val geminiVoiceKey = stringPreferencesKey("gemini_voice")
    private val elevenLabsVoiceKey = stringPreferencesKey("elevenlabs_voice")
    private val weatherPlaceKey = stringPreferencesKey("weather_place")
    private val haUrlKey = stringPreferencesKey("home_assistant_url")
    private val obsidianUriKey = stringPreferencesKey("obsidian_vault_uri")

    val chats = dao.chats()
    val reminders = dao.reminders()
    private val current = MutableStateFlow<String?>(null)
    val selected = current.asStateFlow()
    @OptIn(ExperimentalCoroutinesApi::class)
    val lines = current.flatMapLatest { id -> if (id == null) flowOf(emptyList()) else dao.lines(id) }

    var ready by mutableStateOf(false)
        private set
    private val turns = Turns(viewModelScope, unanswered = ::keepOutcome)
    val busy get() = turns.current != null
    val review get() = turns.review
    val spoken get() = turns.spoken
    val asked get() = turns.asked
    val draft get() = turns.draft
    val acting get() = turns.acting
    val followUps get() = turns.followUps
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
    var wakeWord by mutableStateOf(false)
        private set
    var background by mutableStateOf(HudBackground.Titanium)
        private set
    var lookToTalk by mutableStateOf(false)
        private set
    var followUpListening by mutableStateOf(false)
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
    var hasElevenLabsKey by mutableStateOf(false)
        private set
    var elevenLabsVoice by mutableStateOf(ELEVENLABS_DEFAULT_VOICE)
        private set
    var haUrl by mutableStateOf("")
        private set
    var hasHaToken by mutableStateOf(false)
        private set
    var obsidianVaultUri by mutableStateOf("")
        private set
    var downloadedPiperVoices by mutableStateOf<Set<String>>(emptySet())
        private set
    var downloadingPiperVoice by mutableStateOf<String?>(null)
        private set
    var stagedDocument by mutableStateOf<StagedDocument?>(null)
        private set
    var autoApproveCategories by mutableStateOf(approvalPrefs.readEnabledCategories())
        private set
    var autoApproveVoiceOnly by mutableStateOf(approvalPrefs.readVoiceOnly())
        private set

    private var selectedExplicitly = false

    init {
        viewModelScope.launch {
            preferences.data.catch { if (it is java.io.IOException) emit(emptyPreferences()) else throw it }
                .collect {
                    model = it[modelKey]?.takeIf(MODELS::contains) ?: DEFAULT_MODEL
                    instructions = it[wordsKey].orEmpty()
                    readAloud = it[speechKey] ?: false
                    systemSpeech = it[onlineSpeechKey] ?: false
                    wakeWord = it[wakeWordKey] ?: false
                    background = HudBackground.fromId(it[backgroundKey])
                    voiceMotion = VoiceMotion.fromId(it[motionKey])
                    approvalPlacement = ApprovalPlacement.fromId(it[approvalKey])
                    lookToTalk = it[lookKey] ?: false
                    followUpListening = it[followUpKey] ?: false
                    voiceEngine = VoiceEngineMode.fromId(it[voiceEngineKey])
                    voicePreset = VoicePreset.fromId(it[voicePresetKey])
                    geminiVoice = it[geminiVoiceKey]?.takeIf(GEMINI_VOICES::contains) ?: DEFAULT_GEMINI_VOICE
                    elevenLabsVoice = it[elevenLabsVoiceKey]?.takeIf(String::isNotBlank) ?: ELEVENLABS_DEFAULT_VOICE
                    haUrl = it[haUrlKey].orEmpty()
                    obsidianVaultUri = it[obsidianUriKey].orEmpty()
                }
        }
        viewModelScope.launch {
            ready = runCatching { withContext(Dispatchers.IO) { vault.read() != null } }
                .getOrElse { report("The saved key could not be opened. Replace it in Settings.", error = true); false }
            hasElevenLabsKey = runCatching { withContext(Dispatchers.IO) { elevenLabsVault.read() != null } }.getOrDefault(false)
            hasHaToken = runCatching { withContext(Dispatchers.IO) { haVault.read() != null } }.getOrDefault(false)
            downloadedPiperVoices = withContext(Dispatchers.IO) {
                piperModels.deleteOldModels()
                piperModels.downloadedVoices()
            }
        }
        viewModelScope.launch {
            val initial = chats.first().firstOrNull()?.id
            if (!selectedExplicitly && current.value == null) current.value = initial
        }
    }

    override fun onCleared() {
        // Waits for the sentence being made, so not on the main thread.
        Thread({ sherpa.release() }, "jarvis-voice-release").start()
        super.onCleared()
    }

    fun report(text: String = "", error: Boolean = false) {
        notice = text
        failed = error
    }

    fun saveLookToTalk(on: Boolean) {
        viewModelScope.launch { preferences.edit { it[lookKey] = on } }
    }

    fun saveFollowUpListening(on: Boolean) {
        viewModelScope.launch { preferences.edit { it[followUpKey] = on } }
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

    fun saveWakeWord(on: Boolean) {
        viewModelScope.launch { preferences.edit { it[wakeWordKey] = on } }
    }

    fun updateAutoApproveCategories(categories: Set<ApprovalCategory>) {
        val sanitized = sanitizeAutoApproveCategories(categories)
        autoApproveCategories = sanitized
        approvalPrefs.writeEnabledCategories(sanitized)
    }

    fun toggleAutoApproveCategory(category: ApprovalCategory, enabled: Boolean) {
        if (category == ApprovalCategory.ReadOnly || category == ApprovalCategory.OutboundLocked) return
        val updated = if (enabled) autoApproveCategories + category else autoApproveCategories - category
        updateAutoApproveCategories(updated)
    }

    fun updateAutoApproveVoiceOnly(voiceOnly: Boolean) {
        autoApproveVoiceOnly = voiceOnly
        approvalPrefs.writeVoiceOnly(voiceOnly)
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

    fun saveElevenLabs(apiKeyInput: String, voiceIdInput: String) {
        val cleanKey = apiKeyInput.trim()
        val cleanVoice = voiceIdInput.trim().ifEmpty { ELEVENLABS_DEFAULT_VOICE }
        viewModelScope.launch {
            try {
                if (cleanKey.isNotEmpty()) {
                    withContext(Dispatchers.IO) { elevenLabsVault.save(cleanKey) }
                    hasElevenLabsKey = true
                }
                elevenLabsVoice = cleanVoice
                preferences.edit { it[elevenLabsVoiceKey] = cleanVoice }
                report("ElevenLabs voice settings saved.")
            } catch (_: Exception) {
                report("Could not save ElevenLabs settings.", error = true)
            }
        }
    }

    fun clearElevenLabsKey() {
        viewModelScope.launch {
            runCatching { withContext(Dispatchers.IO) { elevenLabsVault.clear() } }
            hasElevenLabsKey = false
            report("ElevenLabs key removed.")
        }
    }

    fun downloadPiperModel(voiceId: String) {
        if (downloadingPiperVoice != null) return
        downloadingPiperVoice = voiceId
        report("Downloading offline Piper voice $voiceId…")
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) { piperModels.download(voiceId) }
                downloadedPiperVoices = withContext(Dispatchers.IO) { piperModels.downloadedVoices() }
                report("Downloaded offline Piper voice $voiceId.")
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e("JarvisOfflineVoice", "Download of $voiceId failed", e)
                report(e.safeMessage("Could not download Piper voice."), error = true)
            } finally {
                downloadingPiperVoice = null
            }
        }
    }

    fun saveHomeAssistant(urlInput: String, tokenInput: String) {
        val cleanUrl = urlInput.trim().trimEnd('/')
        val cleanToken = tokenInput.trim()
        if (cleanUrl.isNotEmpty() && !isAllowedHomeAssistantUrl(cleanUrl)) {
            report("Use an HTTPS or local LAN URL (e.g. http://192.168.1.50:8123) for Home Assistant.", error = true)
            return
        }
        viewModelScope.launch {
            try {
                haUrl = cleanUrl
                preferences.edit { it[haUrlKey] = cleanUrl }
                if (cleanToken.isNotEmpty()) {
                    withContext(Dispatchers.IO) { haVault.save(cleanToken) }
                    hasHaToken = true
                }
                report("Home Assistant settings saved.")
            } catch (_: Exception) {
                report("Could not save Home Assistant settings.", error = true)
            }
        }
    }

    fun clearHomeAssistant() {
        viewModelScope.launch {
            runCatching { withContext(Dispatchers.IO) { haVault.clear() } }
            hasHaToken = false
            haUrl = ""
            preferences.edit { it.remove(haUrlKey) }
            report("Home Assistant credentials cleared.")
        }
    }

    fun saveObsidianVault(uri: Uri) {
        val raw = uri.toString()
        obsidianVaultUri = raw
        viewModelScope.launch {
            preferences.edit { it[obsidianUriKey] = raw }
            report("Obsidian vault folder linked.")
        }
    }

    fun clearObsidianVault() {
        obsidianVaultUri = ""
        viewModelScope.launch {
            preferences.edit { it.remove(obsidianUriKey) }
            report("Obsidian vault unlinked.")
        }
    }

    fun stageDocument(uri: Uri) {
        viewModelScope.launch {
            val doc = withContext(Dispatchers.IO) { readStagedDocument(app, uri) }
            if (doc == null) {
                report("Could not attach file (empty or larger than 4 MB).", error = true)
            } else {
                stagedDocument = doc
                report("Attached ${doc.name} for document review.")
            }
        }
    }

    fun clearStagedDocument() {
        stagedDocument = null
    }

    fun previewVoice() {
        turns.say("All systems online. Voice calibration is ready.")
    }

    /** Null leaves it to Android's own voice; if the chosen engine failed, the reason was reported. */
    suspend fun synthesizeSpeech(text: String, local: Boolean, androidVoice: Boolean): Speech? {
        val piperId = voicePreset.piperVoiceId
        return makeSpeech(voiceEngine, local, androidVoice, VoiceSources(
            gemini = { reportErrors -> synthesizeGemini(text, reportErrors) },
            elevenLabs = { reportErrors -> synthesizeElevenLabs(text, reportErrors) },
            piper = { Speech.InPieces { emit -> sherpa.generate(text, piperId, emit) } },
            piperDownloaded = { withContext(Dispatchers.IO) { piperModels.isDownloaded(piperId) } }
        ))
    }

    /** The Piper voice if it is chosen and on the phone, for words that should not leave it. */
    fun offlineSpeech(text: String): Speech.InPieces? {
        val piperId = voicePreset.piperVoiceId
        if (voiceEngine == VoiceEngineMode.Offline || piperId !in downloadedPiperVoices) return null
        return Speech.InPieces { emit -> sherpa.generate(text, piperId, emit) }
    }

    private suspend fun synthesizeGemini(text: String, reportErrors: Boolean): ByteArray? {
        if (!ready) return null
        return try {
            val key = loadKey()
            withContext(Dispatchers.IO) { provider.synthesizeSpeech(key, text, geminiVoice) }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (reportErrors) report(e.safeMessage("Gemini voice playback failed."), error = true)
            null
        }
    }

    private suspend fun synthesizeElevenLabs(text: String, reportErrors: Boolean): ByteArray? {
        if (!hasElevenLabsKey) {
            if (reportErrors) report("Add an ElevenLabs API key in Settings.", error = true)
            return null
        }
        return try {
            val key = withContext(Dispatchers.IO) { elevenLabsVault.read() }
                ?: throw ProviderError("Add an ElevenLabs API key in Settings.")
            withContext(Dispatchers.IO) {
                elevenLabs.synthesizePcm24k(key, text, elevenLabsVoice, ELEVENLABS_DEFAULT_MODEL)
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (reportErrors) report(e.safeMessage("ElevenLabs voice playback failed."), error = true)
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
        turns.clear()
        current.value = id
    }

    fun delete(id: String) {
        if (current.value == id) open(null)
        viewModelScope.launch { dao.deleteChat(id) }
    }

    fun checkNetwork() {
        viewModelScope.launch { network.check() }
    }

    /** A request that is sent while another one runs takes its place. */
    fun send(
        input: String,
        source: InputSource = InputSource.Text,
        launch: (Intent) -> Boolean = ::launchFromApplication,
        listenAgain: Boolean = false
    ) {
        val text = input.trim().take(8000)
        if (text.isBlank() || testing) return
        report()
        turns.start(text) { turn ->
            try {
                val id = current.value ?: UUID.randomUUID().toString().also {
                    dao.addChat(Chat(it, text.take(56), System.currentTimeMillis()))
                    current.value = it
                }
                turn.chat = id
                val history = dao.recent(id).asReversed()
                    .map { message(it.role, it.text.take(8000)) }.toMutableList()
                dao.addLine(Line(chatId = id, role = "user", text = text))
                history += message("user", text)
                // After the request is in the chat, so that it is not lost when the key cannot be read.
                val instant = InstantCommands.match(text)
                val key = if (instant == null) loadKey() else ""
                val docNote = stagedDocument?.let { " Attached document ready for document_review: ${it.name}." }.orEmpty()
                val rules = "You are JARVIS, a concise Android assistant. Use phone tools for actual phone actions, " +
                    "web search, weather, telemetry, lists, countdowns, alarms/timers, device controls, apps, drafts, media, " +
                    "calendar, contacts, notifications, network check, calls, message replies, Home Assistant, Obsidian vault, " +
                    "and document review.$docNote " +
                    "If a step needs something first, such as a phone number, look it up, then continue with the next tool. " +
                    "Only report what the tool confirms. Clarify ambiguous times. " +
                    "One reminder is a relative delay in minutes. Never claim a draft was sent, or a call or reply was made, unless the tool says so. " +
                    instructions
                // A network question or a briefing asked by voice is always answered by voice.
                var aloud = readAloud
                val answer = answerRequest(
                    instant, text, ::hasNetwork, provider, key, model, rules, history, { turns.write(turn, it) }
                ) { action, untrusted ->
                    if ((action == Action.NetworkCheck || action == Action.Briefing) && source == InputSource.Voice) aloud = true
                    perform(turn, action, key, source, untrusted, launch)
                }
                if (answer.text.isBlank()) throw ProviderError("Gemini did not return a text reply.")
                turns.answer(turn, answer, { aloud }, listenAgain) {
                    dao.addLine(Line(chatId = id, role = "model", text = answer.text, local = answer.local))
                }
                answer.problem?.let { report(it, error = true) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (turns.owns(turn)) report(e.safeMessage("This turn could not be completed."), error = true)
            }
        }
    }

    fun acknowledgePlayback(id: String) {
        turns.acknowledgePlayback(id)
    }

    /** What was already done for the request is shown and saved, since its answer will not come. */
    fun stop() = turns.stop()

    private fun keepOutcome(turn: Turn, outcome: String) {
        // The notice belongs to the newer request, if there is one.
        if (!busy) report(outcome)
        val chat = turn.chat ?: return
        viewModelScope.launch {
            try {
                dao.addLine(Line(chatId = chat, role = "model", text = outcome, local = true))
            } catch (_: android.database.SQLException) {
                // The chat was deleted in the meantime.
            }
        }
    }

    /** False in airplane mode and wherever else the phone has no connection at all. */
    private fun hasNetwork(): Boolean {
        val connectivity = app.getSystemService(ConnectivityManager::class.java)
        return connectivity.getNetworkCapabilities(connectivity.activeNetwork)
            ?.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) == true
    }

    private suspend fun loadKey(): String = try {
        withContext(Dispatchers.IO) { vault.read() }
            ?: throw ProviderError("Add a Gemini API key in Settings.")
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        throw ProviderError(e.safeMessage("Replace the unreadable key in Settings."))
    }

    private fun launchFromApplication(intent: Intent): Boolean = try {
        app.startActivity(Intent(intent).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        true
    } catch (_: android.content.ActivityNotFoundException) {
        false
    } catch (_: SecurityException) {
        false
    }

    private suspend fun perform(
        turn: Turn,
        action: Action?,
        key: String,
        source: InputSource,
        usedUntrustedContentThisTurn: Boolean,
        launch: (Intent) -> Boolean
    ): Step {
        turns.mustOwn(turn)
        if (action == null) return Step(resultOf("Unsupported action or invalid arguments."))
        if (!action.requiresApproval) {
            return Step(turns.run(turn) { executeReadOnly(action, key) })
        }
        if (action is Action.ReplyMessage && action.target == null) {
            if (!isNotificationListenerEnabled(app)) {
                return Step(resultOf("Notification access is off. ${restrictedSettingsHelperHint()}"))
            }
            return when (val pick = pickReply(ReplyTargets.snapshot(), action.person, action.app)) {
                is ReplyPick.Found ->
                    perform(turn, action.copy(target = pick.target), key, source, usedUntrustedContentThisTurn, launch)
                is ReplyPick.Problem -> Step(resultOf(pick.message))
            }
        }
        val reminder = (action as? Action.Remind)?.let {
            Reminder(UUID.randomUUID().toString(), it.title,
                System.currentTimeMillis() + it.minutes * 60_000L, alarms.exactAccess())
        }
        if (shouldAutoApprove(
                action = action,
                enabledCategories = autoApproveCategories,
                voiceOnly = autoApproveVoiceOnly,
                source = source,
                usedUntrustedContentThisTurn = usedUntrustedContentThisTurn
            )
        ) {
            val outcome = turns.carryOut(turn) { executeApprovedAction(action, reminder, launch) }
            report(outcome)
            return Step(resultOf(outcome))
        }
        return when (val decision = turns.ask(turn, action, reminder)) {
            null -> Step(resultOf("Approval expired."), declined = true)
            Decision.Declined -> Step(resultOf("You declined the action."), declined = true)
            is Decision.Approved -> {
                val outcome = turns.carryOut(turn) { executeApprovedAction(action, reminder, decision.launch) }
                if (shouldReportOutcome(action)) report(outcome)
                Step(resultOf(outcome))
            }
        }
    }

    private suspend fun executeReadOnly(action: Action, key: String): JSONObject = when (action) {
        Action.Battery -> {
            val battery = batteryStatus(app)
            resultOf(battery.percent?.let { "Battery at $it%, ${battery.condition.lowercase()}." }
                ?: "Battery status is unavailable.")
        }
        Action.CurrentTime -> resultOf("It's ${DateFormat.getTimeFormat(app).format(java.util.Date())}.")
        Action.NetworkCheck -> network.check().toResult()
        Action.Briefing -> resultOf(briefing.read(preferences.data.first()[weatherPlaceKey]))
        Action.DeviceTelemetry -> resultOf(withContext(Dispatchers.IO) { formatDeviceTelemetryReport(app) })
        is Action.WebSearch -> try {
            resultOf(withContext(Dispatchers.IO) { provider.webSearch(key, model, action.query) })
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            resultOf(e.safeMessage("Web search failed."))
        }
        is Action.WeatherReport -> try {
            val report = withContext(Dispatchers.IO) { weather.forecast(action.location) }
            // The briefing gives the weather for the place asked about last.
            runCatching { preferences.edit { it[weatherPlaceKey] = action.location } }
            resultOf(report)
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
        is Action.CalendarControl -> resultOf(withContext(Dispatchers.IO) {
            readCalendarEvents(app, action.daysAhead ?: 7)
        })
        is Action.ContactsLookup -> resultOf(withContext(Dispatchers.IO) {
            lookupContacts(app, action.query)
        })
        is Action.NotificationReader -> resultOf(readRecentNotifications(app, action.limit))
        is Action.NotificationAlert -> resultOf(withContext(Dispatchers.IO) { NotificationAlerts.change(app, action) })
        is Action.HomeAssistant -> try {
            val token = withContext(Dispatchers.IO) { haVault.read() }.orEmpty()
            resultOf(withContext(Dispatchers.IO) { homeAssistant.getState(haUrl, token, action.entityId) })
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            resultOf(e.safeMessage("Home Assistant query failed."))
        }
        is Action.ObsidianVault -> withContext(Dispatchers.IO) {
            val uriStr = obsidianVaultUri.trim()
            if (uriStr.isEmpty()) {
                resultOf("No Obsidian vault folder linked. Select one in Settings.")
            } else {
                val tree = Uri.parse(uriStr)
                when (action.op) {
                    ObsidianOp.List -> resultOf(ObsidianVaultClient.listNotes(app, tree))
                    ObsidianOp.Read -> resultOf(ObsidianVaultClient.readNote(app, tree, requireNotNull(action.noteName)))
                    ObsidianOp.Search -> resultOf(ObsidianVaultClient.searchNotes(app, tree, requireNotNull(action.query)))
                    ObsidianOp.Append -> resultOf("Writing to Obsidian vault requires approval.")
                }
            }
        }
        is Action.DocumentReview -> {
            val doc = stagedDocument
            if (doc == null) {
                resultOf("No document is attached. Use Attach in Chat to select a PDF, text file, or image first.")
            } else {
                try {
                    resultOf(withContext(Dispatchers.IO) {
                        provider.reviewDocument(key, model, doc.mimeType, doc.bytes, action.prompt)
                    })
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    resultOf(e.safeMessage("Document review failed."))
                }
            }
        }
        else -> resultOf("Action requires user approval.")
    }

    /** The turn that asked carries the action out, so Stop reaches it. */
    fun approve(pending: Review, launch: (Intent) -> Boolean) = turns.decide(pending, Decision.Approved(launch))

    private fun shouldReportOutcome(action: Action): Boolean = when (action) {
        is Action.Remind,
        is Action.ListManager,
        is Action.CountdownEvents,
        is Action.NotificationAlert,
        is Action.HomeAssistant,
        is Action.ObsidianVault,
        is Action.DeviceControl,
        is Action.StartCall,
        is Action.ReplyMessage -> true
        else -> false
    }

    private suspend fun executeApprovedAction(
        action: Action,
        reminder: Reminder?,
        launch: (Intent) -> Boolean
    ): String = when (action) {
        is Action.Remind -> saveReminder(requireNotNull(reminder))
        is Action.NotificationAlert -> withContext(Dispatchers.IO) { NotificationAlerts.change(app, action) }
        is Action.ListManager -> withContext(Dispatchers.IO) {
            when (action.op) {
                ListOp.Add -> {
                    val text = requireNotNull(action.item)
                    dao.addListItem(
                        ListItem(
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
        is Action.CountdownEvents -> withContext(Dispatchers.IO) {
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
        is Action.HomeAssistant -> try {
            val token = withContext(Dispatchers.IO) { haVault.read() }.orEmpty()
            withContext(Dispatchers.IO) {
                homeAssistant.callService(
                    baseUrl = haUrl,
                    token = token,
                    domain = requireNotNull(action.domain),
                    service = requireNotNull(action.service),
                    entityId = action.entityId
                )
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            e.safeMessage("Home Assistant service call failed.")
        }
        is Action.ObsidianVault -> withContext(Dispatchers.IO) {
            val uriStr = obsidianVaultUri.trim()
            if (uriStr.isEmpty()) "No Obsidian vault folder linked. Select one in Settings."
            else ObsidianVaultClient.appendOrCreateNote(
                app,
                Uri.parse(uriStr),
                requireNotNull(action.noteName),
                requireNotNull(action.content)
            )
        }
        is Action.DeviceControl -> executeDeviceControl(app, action, launch)
        is Action.OpenApp -> {
            val intent = resolveAppLaunchIntent(app, action.appName)
            val opened = intent != null && launch(intent)
            if (opened) "Opened ${action.appName}."
            else "Could not find an installed app matching \"${action.appName}\"."
        }
        is Action.MediaControl -> executeMediaControl(app, action, launch)
        is Action.StartCall -> startCall(app, action, launch)
        is Action.ReplyMessage -> sendReply(action)
        else -> {
            val intent = PhoneTools.intent(action)
            val opened = intent != null && launch(intent)
            if (!opened) "No Android app handled the action." else when (action) {
                is Action.Draft -> "Share sheet opened. The draft has not been sent."
                is Action.Maps -> "The map search opened."
                Action.SettingsScreen -> "Android settings opened."
                is Action.CalendarControl -> "Calendar event screen opened. Confirm in Calendar to save."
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
            }
        }
    }

    fun reject(pending: Review) = turns.decide(pending, Decision.Declined)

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

private fun Exception.safeMessage(fallback: String) = (this as? ProviderError)?.message ?: fallback
