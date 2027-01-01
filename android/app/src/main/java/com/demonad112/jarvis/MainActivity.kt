package com.demonad112.jarvis

import android.Manifest
import android.app.KeyguardManager
import android.app.NotificationManager
import android.content.Intent
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.VibrationEffect
import android.os.VibratorManager
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.text.DateFormat
import java.util.Date

private enum class Screen(val title: String) {
    HUD("JARVIS"), CHAT("Chat"), SYSTEM("System"), HISTORY("History"),
    REMINDERS("Reminders"), SETTINGS("Settings")
}

private val Scheme = darkColorScheme(
    primary = Ice, onPrimary = Color(0xFF0B2430),
    secondary = Amber, onSecondary = Color(0xFF1B150C),
    background = Graphite, onBackground = F2Text,
    surface = Color(0xFF151B22), surfaceVariant = Color(0xFF202B35),
    onSurface = F2Text, onSurfaceVariant = Quiet,
    outline = F2Line, outlineVariant = Rail,
    error = F2Rose
)

class MainActivity : ComponentActivity() {
    private val vm by lazy { ViewModelProvider(this)[JarvisModel::class.java] }
    private lateinit var voice: VoiceSession
    private lateinit var wake: WakeWord
    private var wakeRound by mutableStateOf(0)
    private var inFront by mutableStateOf(false)
    private var micAllowed by mutableStateOf(false)
    private var permissionDestination: Screen? = null
    private var dictated by mutableStateOf<String?>(null)
    private var foreground = false
    /** Makes the sound of a reply, which for a cloud voice is a request of its own. */
    private var speech: Job? = null
    private var accessChecks by mutableStateOf(0)
    private val alertSpeaker = ::sayAlert

    private val microphone = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        micAllowed = granted
        val destination = permissionDestination
        permissionDestination = null
        if (granted) destination?.let { capture(it) }
        else vm.report("Microphone permission declined. You can still type in Chat.", error = true)
    }
    private val notifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        vm.report(if (it) "Notifications enabled." else "Reminders require notification permission.", error = !it)
    }
    private val phoneData = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        accessChecks++
        if (!granted) vm.report("Not allowed. You can change this in Android App Info.", error = true)
    }
    private val obsidianVaultPicker = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) {
            runCatching {
                val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                contentResolver.takePersistableUriPermission(uri, flags)
            }
            vm.saveObsidianVault(uri)
        }
    }
    private val documentPicker = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) vm.stageDocument(uri)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        permissionDestination = savedInstanceState?.getString("microphoneDestination")?.let(Screen::valueOf)
        voice = VoiceSession(this) { vm.report(it, error = true) }
        wake = WakeWord(this, onHeard = ::wakeWordHeard, onUnavailable = { vm.report(it, error = true) })
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
        )
        setContent {
            MaterialTheme(colorScheme = Scheme) {
                Surface(Modifier.fillMaxSize()) { JarvisScreen() }
            }
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        permissionDestination?.let { outState.putString("microphoneDestination", it.name) }
        super.onSaveInstanceState(outState)
    }

    override fun onResume() {
        super.onResume()
        foreground = true
        inFront = true
        vm.followUps.movedToFront(true)
        accessChecks++
        micAllowed = checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PERMISSION_GRANTED
        voice.refreshRecognition()
        vm.recoverAlarms()
        NotificationAlerts.speaker = alertSpeaker
    }

    override fun onPause() {
        inFront = false
        vm.followUps.movedToFront(false)
        endWakeRound()
        super.onPause()
    }

    override fun onStop() {
        foreground = false
        if (NotificationAlerts.speaker === alertSpeaker) NotificationAlerts.speaker = null
        voice.cancelCapture()
        silence()
        super.onStop()
    }

    override fun onDestroy() {
        wake.close()
        voice.close()
        super.onDestroy()
    }

    /** Frees the microphone at once. JarvisScreen starts a new round when nothing else needs it. */
    private fun endWakeRound() {
        wake.stop()
        wakeRound++
    }

    private fun wakeWordHeard() {
        getSystemService(VibratorManager::class.java).defaultVibrator
            .vibrate(VibrationEffect.createOneShot(60, VibrationEffect.DEFAULT_AMPLITUDE))
        capture(Screen.HUD)
    }

    private fun capture(destination: Screen, followUp: Boolean = false) {
        endWakeRound()
        if (vm.busy || vm.testing) return
        vm.followUps.opened(followUp)
        // A follow-up keeps the last result on screen: nobody asked for it to go.
        if (!followUp) vm.report()
        voice.startCapture(vm.systemSpeech, if (followUp) FOLLOW_UP_SILENCE_MS else null) { transcript, source ->
            val call = IncomingCalls.ringing.value
            val choice = if (call == null) null else callChoice(transcript)
            if (call != null && choice != null) IncomingCalls.choose(call.id, choice)?.let { vm.report(it) }
            else if (followUp && isClosingPhrase(transcript)) Unit
            else if (destination == Screen.HUD) vm.send(transcript, source, ::launch, listenAgain = true)
            else dictated = transcript
        }
    }

    /** Opens the microphone for the answer to "Answer or decline?", also while a request is running. */
    private fun listenForCall(heard: (String) -> Unit) {
        endWakeRound()
        vm.followUps.opened(followUp = false)
        voice.startCapture(vm.systemSpeech) { transcript, _ -> heard(transcript) }
    }

    private fun requestVoice(destination: Screen) {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PERMISSION_GRANTED) {
            micAllowed = true
            capture(destination)
        } else {
            permissionDestination = destination
            microphone.launch(Manifest.permission.RECORD_AUDIO)
        }
    }

    /** Says a notification alert with a voice on the phone, unless JARVIS is listening, thinking or speaking or a call rings. */
    private fun sayAlert(line: String, failed: () -> Unit): Boolean {
        val quiet = foreground && !getSystemService(KeyguardManager::class.java).isKeyguardLocked &&
            voice.capture == Capture.OFF && !voice.playbackPending && vm.spoken == null &&
            !vm.busy && !vm.testing && IncomingCalls.ringing.value == null
        if (!quiet) return false
        val piper = vm.offlineSpeech(line)
        if (piper == null && !voice.canSpeak) return false
        vm.report(line)
        if (piper == null) {
            voice.speak(line, vm.voicePreset.localeTag)
        } else {
            voice.speakPieces(voice.markSynthesisStarting(), piper.generate) { _, _ ->
                voice.stopPlayback()
                failed()
            }
        }
        return true
    }

    private fun silence() {
        speech?.cancel()
        voice.stopPlayback()
    }

    private fun stopTurn() {
        voice.cancelCapture()
        silence()
        // First, because stop() shows what was already done.
        vm.report()
        vm.stop()
    }

    private fun launch(intent: Intent): Boolean = try {
        startActivity(intent)
        true
    } catch (_: android.content.ActivityNotFoundException) {
        false
    } catch (_: SecurityException) {
        false
    }

    private fun switchLookToTalk(on: Boolean) {
        vm.saveLookToTalk(on)
        if (on && checkSelfPermission(Manifest.permission.CAMERA) != PERMISSION_GRANTED) {
            phoneData.launch(Manifest.permission.CAMERA)
        }
    }

    private fun openAppSettings() {
        launch(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null)))
    }

    private fun enableNotifications() {
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PERMISSION_GRANTED
        ) {
            notifications.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            launch(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
        }
    }

    @Composable
    private fun JarvisScreen() {
        var screen by rememberSaveable { mutableStateOf(Screen.HUD) }
        var setupFromHud by rememberSaveable { mutableStateOf(false) }
        var draft by rememberSaveable { mutableStateOf("") }
        var draftSource by rememberSaveable { mutableStateOf(InputSource.Text) }
        val state = when {
            voice.capture == Capture.LISTENING -> HudState.Listening
            voice.capture == Capture.STARTING -> HudState.MicStarting
            voice.capture == Capture.PROCESSING -> HudState.Transcribing
            vm.review != null -> HudState.Approval
            vm.acting -> HudState.Acting
            vm.busy -> if (vm.draft == null) HudState.Thinking else HudState.Writing
            voice.speaking -> HudState.Speaking
            voice.playbackPending -> HudState.PlaybackStarting
            vm.testing -> HudState.Connecting
            vm.draft?.interrupted == true -> HudState.Interrupted
            vm.failed -> HudState.Error
            !vm.ready -> HudState.Setup
            !micAllowed || (!voice.offlineRecognition && !(vm.systemSpeech && voice.systemRecognition)) -> HudState.MicOff
            else -> HudState.Ready
        }
        val active = voice.capture != Capture.OFF || vm.busy || voice.playbackPending

        val ringing by IncomingCalls.ringing.collectAsState()
        val awaitWakeWord = shouldListenForWakeWord(
            switchedOn = vm.wakeWord,
            micAllowed = micAllowed,
            inFront = inFront,
            onHud = screen == Screen.HUD,
            listening = voice.capture != Capture.OFF || vm.followUps.due,
            thinking = vm.busy || vm.testing,
            speaking = voice.playbackPending || vm.spoken != null
        )
        DisposableEffect(awaitWakeWord, wakeRound) {
            if (awaitWakeWord) wake.start()
            onDispose { wake.stop() }
        }

        val canListen = micAllowed && (voice.offlineRecognition || (vm.systemSpeech && voice.systemRecognition))
        val followUp = followUpStep(
            due = vm.followUps.due,
            switchedOn = vm.followUpListening,
            canListen = canListen,
            inFront = inFront,
            onHud = screen == Screen.HUD,
            listening = voice.capture != Capture.OFF,
            thinking = vm.busy || vm.testing,
            speaking = voice.playbackPending || vm.spoken != null,
            approvalOpen = vm.review != null,
            callRinging = ringing != null,
            failed = vm.failed,
            inARow = vm.followUps.inARow
        )
        LaunchedEffect(followUp) {
            when (followUp) {
                FollowUpStep.Wait -> Unit
                FollowUpStep.Drop -> vm.followUps.due = false
                FollowUpStep.Listen -> {
                    delay(FOLLOW_UP_PAUSE_MS)
                    // Stop may have come in the pause, before this screen was drawn again.
                    if (vm.followUps.due) capture(Screen.HUD, followUp = true)
                }
            }
        }

        fun navigate(destination: Screen) {
            voice.cancelCapture()
            setupFromHud = false
            screen = destination
        }
        fun connect() {
            navigate(Screen.SETTINGS)
            setupFromHud = true
        }
        fun back() = navigate(when (screen) {
            Screen.HISTORY, Screen.REMINDERS -> Screen.SYSTEM
            Screen.SETTINGS -> if (setupFromHud) Screen.HUD else Screen.SYSTEM
            else -> Screen.HUD
        })
        BackHandler(enabled = screen != Screen.HUD) { back() }
        LaunchedEffect(vm.ready, setupFromHud) {
            if (setupFromHud && vm.ready) navigate(Screen.HUD)
        }
        LaunchedEffect(dictated) {
            dictated?.let {
                if (draft.isBlank()) draftSource = InputSource.Voice
                draft = listOf(draft.trimEnd(), it).filter(String::isNotEmpty).joinToString(" ").take(8000)
                dictated = null
            }
        }
        /** With [asked], the person tapped Read aloud, so a missing voice is worth a message. */
        fun speakReply(text: String, local: Boolean = false, asked: Boolean = true) {
            if (!foreground) return
            speech?.cancel()
            val token = voice.markSynthesisStarting()
            speech = lifecycleScope.launch {
                val sound = vm.synthesizeSpeech(text, local, voice.canSpeak)
                if (!foreground || !voice.isPlaybackTokenActive(token)) return@launch
                val engine = vm.voiceEngine
                fun systemVoice() {
                    // Without any voice on the phone, the reply stays on the screen and nothing is wrong.
                    if (local && !asked && !voice.canSpeak) voice.stopPlayback()
                    else voice.speak(text, vm.voicePreset.localeTag, token)
                }
                when {
                    sound is Speech.Complete -> voice.speakPcm(sound.pcm, token)
                    sound is Speech.InPieces -> voice.speakPieces(token, sound.generate) { reason, heard ->
                        if ((local || engine == VoiceEngineMode.Auto) && !heard) {
                            systemVoice()
                        } else {
                            voice.stopPlayback()
                            vm.report(reason, error = true)
                        }
                    }
                    usesAndroidVoice(engine, local) -> systemVoice()
                    else -> voice.stopPlayback()
                }
            }
        }
        LaunchedEffect(vm.spoken) {
            vm.spoken?.let {
                speakReply(it.text, it.local, asked = false)
                vm.acknowledgePlayback(it.id)
            }
        }

        val pending = vm.review
        val reviewCopy = pending?.let {
            PhoneTools.reviewCopy(it.action, it.reminder, it.reminder?.let { r -> formatDue(r.due) })
        }
        val showInlineReview = pending != null && screen == Screen.CHAT && vm.approvalPlacement == ApprovalPlacement.Inline

        Box(
            Modifier.fillMaxSize().f2Background(vm.background, screen == Screen.HUD)
                .windowInsetsPadding(WindowInsets.safeDrawing),
            contentAlignment = Alignment.TopCenter
        ) {
            Column(
                Modifier.widthIn(max = if (screen == Screen.HUD) 540.dp else 720.dp).fillMaxSize()
                    .padding(horizontal = 14.dp).padding(top = 8.dp, bottom = 6.dp)
            ) {
                if (screen == Screen.HUD) {
                    HudHeader(
                        connected = vm.ready,
                        system = { navigate(Screen.SYSTEM) },
                        chat = { navigate(Screen.CHAT) }
                    )
                    val cameraAllowed = remember(accessChecks) {
                        checkSelfPermission(Manifest.permission.CAMERA) == PERMISSION_GRANTED
                    }
                    LookToTalk(
                        activity = this@MainActivity,
                        switchedOn = vm.lookToTalk,
                        onSwitch = ::switchLookToTalk,
                        cameraAllowed = cameraAllowed,
                        canListen = canListen,
                        canWatch = { inFront ->
                            shouldWatchForLook(
                                switchedOn = vm.lookToTalk,
                                cameraAllowed = cameraAllowed,
                                canListen = canListen,
                                inFront = inFront,
                                listening = voice.capture != Capture.OFF || vm.followUps.due,
                                thinking = vm.busy || vm.testing,
                                speaking = voice.playbackPending || vm.spoken != null,
                                callRinging = ringing != null
                            )
                        },
                        onLook = { capture(Screen.HUD) },
                        onUnavailable = { vm.report(it, error = true) },
                        modifier = Modifier.align(Alignment.CenterHorizontally)
                    )
                    HudScreen(
                        state = state,
                        connected = vm.ready,
                        active = active,
                        notice = if (voice.capture == Capture.LISTENING && vm.followUps.active) {
                            listOf(vm.notice, FOLLOW_UP_HINT).filter(String::isNotBlank).joinToString("\n")
                        } else vm.notice,
                        motion = vm.voiceMotion,
                        amplitude = { voice.amplitude },
                        primary = { if (vm.ready) requestVoice(Screen.HUD) else connect() },
                        stop = ::stopTurn,
                        localAction = {
                            navigate(Screen.CHAT)
                            vm.send(it, InputSource.Text, ::launch)
                        },
                        asked = vm.asked,
                        reply = vm.draft,
                        speak = { vm.report(); speakReply(it.text, it.local) },
                        modifier = Modifier.weight(1f)
                    )
                } else {
                    val title = if (screen == Screen.SETTINGS && setupFromHud) "Connect Gemini" else screen.title
                    DetailHeader(title, back = ::back, stop = if (active) ::stopTurn else null)
                    if (vm.notice.isNotBlank()) StatusNotice(vm.notice, vm.failed)
                    Spacer(Modifier.height(10.dp))
                    when (screen) {
                        Screen.CHAT -> {
                            val lines by vm.lines.collectAsState(initial = emptyList())
                            ChatScreen(
                                lines = lines,
                                reply = vm.draft,
                                draft = draft,
                                updateDraft = {
                                    draft = it.take(8000)
                                    draftSource = InputSource.Text
                                },
                                ready = vm.ready,
                                state = state,
                                active = active,
                                inlineReview = if (showInlineReview) reviewCopy else null,
                                onApprove = { pending?.let { vm.approve(it, ::launch) } },
                                onDecline = { pending?.let { vm.reject(it) } },
                                onStopTurn = ::stopTurn,
                                connect = ::connect,
                                dictate = { requestVoice(Screen.CHAT) },
                                send = {
                                    silence()
                                    vm.send(draft, draftSource, ::launch)
                                    draft = ""
                                    draftSource = InputSource.Text
                                },
                                speak = { vm.report(); speakReply(it.text, it.local) },
                                approvalSummary = formatApprovalPolicySummary(
                                    vm.autoApproveCategories,
                                    vm.autoApproveVoiceOnly
                                )
                            )
                        }
                        Screen.SYSTEM -> SystemScreen(
                            telemetry = rememberDeviceTelemetry(this@MainActivity),
                            ready = vm.ready,
                            model = vm.model,
                            micAllowed = micAllowed,
                            offlineSpeech = voice.offlineRecognition,
                            systemSpeech = voice.systemRecognition && vm.systemSpeech,
                            speechOutput = voice.canSpeak,
                            notifications = vm.alarms.notifications(),
                            openHistory = { navigate(Screen.HISTORY) },
                            openReminders = { navigate(Screen.REMINDERS) },
                            openSettings = { navigate(Screen.SETTINGS) },
                            network = { NetworkCard(vm.network, vm::checkNetwork) { vm.report(); speakReply(it, local = true) } }
                        )
                        Screen.HISTORY -> HistoryScreen { id ->
                            vm.open(id)
                            navigate(Screen.CHAT)
                        }
                        Screen.REMINDERS -> ReminderScreen()
                        Screen.SETTINGS -> SettingsScreen()
                        Screen.HUD -> Unit
                    }
                }
            }

            if (pending != null && reviewCopy != null && !showInlineReview) {
                Box(
                    Modifier
                        .fillMaxSize()
                        .background(Color(0xA6060B10))
                        .clickable { vm.reject(pending) }
                        .padding(horizontal = 20.dp),
                    contentAlignment = Alignment.Center
                ) {
                    F2ApprovalCard(
                        title = reviewCopy.first,
                        detail = reviewCopy.second,
                        onApprove = { vm.approve(pending, ::launch) },
                        onDecline = { vm.reject(pending) },
                        onStopTurn = ::stopTurn,
                        // Takes its own taps: one beside a button must not reach the area behind, which declines.
                        modifier = Modifier.widthIn(max = 400.dp).pointerInput(Unit) { detectTapGestures {} }
                    )
                }
            }

            IncomingCallPrompt(
                voice = voice,
                // Android's own voice: it starts at once and keeps the caller's name on the phone.
                say = { if (voice.canSpeak) voice.speak(it, vm.voicePreset.localeTag) else speakReply(it) },
                canListen = { foreground && micAllowed },
                listen = ::listenForCall,
                report = { vm.report(it) },
                modifier = Modifier.padding(horizontal = 20.dp, vertical = 70.dp).widthIn(max = 400.dp)
            )
        }
    }

    @Composable
    private fun HistoryScreen(open: (String?) -> Unit) {
        val chats by vm.chats.collectAsState(initial = emptyList())
        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp), contentPadding = PaddingValues(bottom = 16.dp)) {
            item {
                Button(
                    onClick = { open(null) },
                    shape = RoundedCornerShape(9.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Amber, contentColor = Color(0xFF1B150C))
                ) { Text("New chat", fontWeight = FontWeight.SemiBold) }
            }
            if (chats.isEmpty()) item { Text("Your saved conversations will appear here.", color = Quiet) }
            items(chats, key = { it.id }) { chat ->
                var deleting by remember { mutableStateOf(false) }
                Row(
                    Modifier.fillMaxWidth().glass().padding(horizontal = 8.dp, vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    TextButton(modifier = Modifier.weight(1f), onClick = { open(chat.id) }) {
                        Text(chat.title, Modifier.fillMaxWidth(), color = F2Text)
                    }
                    TextButton(onClick = { deleting = true }) { Text("Delete", color = F2Rose) }
                }
                if (deleting) AlertDialog(
                    onDismissRequest = { deleting = false },
                    title = { Text("Delete this chat?") },
                    text = { Text(chat.title) },
                    confirmButton = { TextButton(onClick = { vm.delete(chat.id); deleting = false }) { Text("Delete", color = F2Rose) } },
                    dismissButton = { TextButton(onClick = { deleting = false }) { Text("Cancel") } }
                )
            }
        }
    }

    @Composable
    private fun PhoneAccessCard() {
        // Read so that the card is drawn again after a trip to Android settings.
        accessChecks
        val notificationManager = getSystemService(NotificationManager::class.java)
        Column(Modifier.fillMaxWidth().glass().padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("Phone access", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, color = F2Text)
            AccessRow("Calendar", checkSelfPermission(Manifest.permission.READ_CALENDAR) == PERMISSION_GRANTED) {
                phoneData.launch(Manifest.permission.READ_CALENDAR)
            }
            AccessRow("Contacts", checkSelfPermission(Manifest.permission.READ_CONTACTS) == PERMISSION_GRANTED) {
                phoneData.launch(Manifest.permission.READ_CONTACTS)
            }
            AccessRow("Make calls", checkSelfPermission(Manifest.permission.CALL_PHONE) == PERMISSION_GRANTED) {
                phoneData.launch(Manifest.permission.CALL_PHONE)
            }
            AccessRow("Answer calls", checkSelfPermission(Manifest.permission.ANSWER_PHONE_CALLS) == PERMISSION_GRANTED) {
                phoneData.launch(Manifest.permission.ANSWER_PHONE_CALLS)
            }
            AccessRow("Do Not Disturb", notificationManager.isNotificationPolicyAccessGranted) {
                launch(Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS))
            }
            AccessRow("Screen brightness", Settings.System.canWrite(this@MainActivity)) {
                launch(writeSettingsIntent(this@MainActivity))
            }
        }
    }

    @Composable
    private fun AccessRow(label: String, granted: Boolean, allow: () -> Unit) {
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(label, color = F2Secondary, style = MaterialTheme.typography.bodySmall)
            if (granted) Text("Allowed", color = Quiet, style = MaterialTheme.typography.bodySmall)
            else TextButton(onClick = allow) { Text("Allow", color = Ice) }
        }
    }

    @OptIn(ExperimentalLayoutApi::class)
    @Composable
    private fun SettingsScreen() {
        var apiKey by remember { mutableStateOf("") }
        var model by remember(vm.model) { mutableStateOf(vm.model) }
        var words by rememberSaveable(vm.instructions) { mutableStateOf(vm.instructions) }
        var menu by remember { mutableStateOf(false) }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp), contentPadding = PaddingValues(bottom = 18.dp)) {
            item {
                Column(Modifier.fillMaxWidth().glass().padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Gemini connection", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, color = F2Text)
                    Text("Gemini receives the active conversation. Enter your own AI Studio key.", color = F2Secondary, style = MaterialTheme.typography.bodySmall)
                    TextButton(onClick = { launch(Intent(Intent.ACTION_VIEW, Uri.parse("https://aistudio.google.com/apikey"))) }) {
                        Text("Open Google AI Studio", color = Ice)
                    }
                    OutlinedTextField(
                        apiKey, { apiKey = it.take(300) }, Modifier.fillMaxWidth(),
                        label = { Text(if (vm.ready) "Replace API key" else "Gemini API key") },
                        visualTransformation = PasswordVisualTransformation(), singleLine = true
                    )
                    Box {
                        TextButton(onClick = { menu = true }) { Text("Model: $model", color = Ice) }
                        DropdownMenu(menu, { menu = false }) {
                            MODELS.forEach { option ->
                                DropdownMenuItem(text = { Text(option) }, onClick = {
                                    model = option; menu = false
                                })
                            }
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            enabled = !vm.testing && !vm.busy && (apiKey.isNotBlank() || vm.ready),
                            shape = RoundedCornerShape(9.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = Amber, contentColor = Color(0xFF1B150C)),
                            onClick = { vm.verifyKey(apiKey, model) { apiKey = "" } }
                        ) {
                            Text(if (vm.testing) "Checking…" else "Test and save", fontWeight = FontWeight.SemiBold)
                        }
                        if (vm.ready) TextButton(enabled = !vm.testing, onClick = { vm.removeKey(); apiKey = "" }) {
                            Text("Remove key", color = F2Rose)
                        }
                    }
                }
            }
            item {
                Column(Modifier.fillMaxWidth().glass().padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Appearance (F2)", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, color = F2Text)
                    Text("Background finish", style = MaterialTheme.typography.labelMedium, color = F2Secondary)
                    FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        HudBackground.entries.forEach { option ->
                            FilterChip(
                                selected = vm.background == option,
                                onClick = { vm.saveAppearance(bg = option) },
                                label = { Text(option.label) }
                            )
                        }
                    }
                    Text("Voice motion", style = MaterialTheme.typography.labelMedium, color = F2Secondary)
                    FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        VoiceMotion.entries.forEach { option ->
                            FilterChip(
                                selected = vm.voiceMotion == option,
                                onClick = { vm.saveAppearance(motion = option) },
                                label = { Text(option.label) }
                            )
                        }
                    }
                    Text("Approval prompt", style = MaterialTheme.typography.labelMedium, color = F2Secondary)
                    FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        ApprovalPlacement.entries.forEach { option ->
                            FilterChip(
                                selected = vm.approvalPlacement == option,
                                onClick = { vm.saveAppearance(approval = option) },
                                label = { Text(option.label) }
                            )
                        }
                    }
                }
            }
            item {
                ActionApprovalsCard(
                    enabledCategories = vm.autoApproveCategories,
                    voiceOnly = vm.autoApproveVoiceOnly,
                    onSelectCategories = vm::updateAutoApproveCategories,
                    onToggleCategory = vm::toggleAutoApproveCategory,
                    onVoiceOnlyChange = vm::updateAutoApproveVoiceOnly
                )
            }
            item {
                var voiceMenu by remember { mutableStateOf(false) }
                Column(Modifier.fillMaxWidth().glass().padding(14.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                    Text("Assistant & voice", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, color = F2Text)
                    Text("Voice engine", style = MaterialTheme.typography.labelMedium, color = F2Secondary)
                    FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        VoiceEngineMode.entries.forEach { option ->
                            FilterChip(
                                selected = vm.voiceEngine == option,
                                onClick = { vm.saveVoiceSettings(engine = option) },
                                label = { Text(option.label) }
                            )
                        }
                    }
                    Text("Voice preset", style = MaterialTheme.typography.labelMedium, color = F2Secondary)
                    FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        VoicePreset.entries.forEach { option ->
                            FilterChip(
                                selected = vm.voicePreset == option,
                                onClick = { vm.saveVoiceSettings(preset = option, voice = option.geminiVoice) },
                                label = { Text(option.label) }
                            )
                        }
                    }
                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Box {
                            TextButton(onClick = { voiceMenu = true }) {
                                Text("Gemini voice: ${vm.geminiVoice}", color = Ice)
                            }
                            DropdownMenu(voiceMenu, { voiceMenu = false }) {
                                GEMINI_VOICES.forEach { voiceName ->
                                    DropdownMenuItem(text = { Text(voiceName) }, onClick = {
                                        vm.saveVoiceSettings(voice = voiceName)
                                        voiceMenu = false
                                    })
                                }
                            }
                        }
                        OutlinedButton(
                            onClick = { vm.previewVoice() },
                            shape = RoundedCornerShape(9.dp),
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = Amber)
                        ) {
                            Text("Preview voice", fontWeight = FontWeight.SemiBold)
                        }
                    }
                    OutlinedTextField(
                        words, { words = it.take(1200) }, Modifier.fillMaxWidth(),
                        label = { Text("Assistant instructions") }, maxLines = 5
                    )
                    TextButton(onClick = { vm.savePreferences(words, vm.readAloud, vm.systemSpeech) }) {
                        Text("Save instructions", color = Ice)
                    }
                    Preference("Read replies aloud", vm.readAloud) { vm.savePreferences(vm.instructions, it, vm.systemSpeech) }
                    Preference("Allow system speech recognition", vm.systemSpeech) {
                        vm.savePreferences(vm.instructions, vm.readAloud, it)
                    }
                    Preference("Hey JARVIS", vm.wakeWord) {
                        vm.saveWakeWord(it)
                        if (it && !micAllowed) microphone.launch(Manifest.permission.RECORD_AUDIO)
                    }
                    Text(
                        "Listens for Hey JARVIS while the app is open. Uses more battery.",
                        color = Quiet,
                        style = MaterialTheme.typography.bodySmall
                    )
                    Preference("Look to talk", vm.lookToTalk, ::switchLookToTalk)
                    Text(
                        "Look away, then at the phone for a second, and JARVIS listens. Uses the front camera while " +
                            "the HUD is open, where the same switch is. Pictures are not saved or sent. Uses more battery.",
                        color = Quiet,
                        style = MaterialTheme.typography.bodySmall
                    )
                    Preference("Keep listening after a reply", vm.followUpListening, vm::saveFollowUpListening)
                    Text(
                        "After it answers a spoken request on the HUD, JARVIS listens again for about 6 seconds. " +
                            "Say \"that's all\" to stop.",
                        color = Quiet,
                        style = MaterialTheme.typography.bodySmall
                    )
                    val piperId = vm.voicePreset.piperVoiceId
                    val piperReady = piperId in vm.downloadedPiperVoices
                    val piperBusy = vm.downloadingPiperVoice == piperId
                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(
                                "Offline Piper: $piperId (${vm.voicePreset.piperLicense})",
                                style = MaterialTheme.typography.bodySmall,
                                color = F2Secondary
                            )
                            Text(
                                if (piperReady) "Downloaded · speaks without internet" else "Not downloaded yet · about 75 MB",
                                style = MaterialTheme.typography.labelSmall,
                                color = Quiet
                            )
                        }
                        TextButton(
                            enabled = vm.downloadingPiperVoice == null,
                            onClick = { vm.downloadPiperModel(piperId) }
                        ) {
                            Text(if (piperBusy) "Downloading…" else if (piperReady) "Check files" else "Download", color = Ice)
                        }
                    }
                    Text(
                        "Auto mode prefers Gemini voice (Charon default), then ElevenLabs, then offline neural Piper, then Android speech.",
                        style = MaterialTheme.typography.bodySmall,
                        color = Quiet
                    )
                }
            }
            item {
                var elKey by remember { mutableStateOf("") }
                var elVoice by remember(vm.elevenLabsVoice) { mutableStateOf(vm.elevenLabsVoice) }
                Column(Modifier.fillMaxWidth().glass().padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("ElevenLabs TTS (optional)", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, color = F2Text)
                    Text("Streams pcm_24000 directly into AudioTrack for live HUD metering.", color = F2Secondary, style = MaterialTheme.typography.bodySmall)
                    OutlinedTextField(
                        elKey, { elKey = it.take(300) }, Modifier.fillMaxWidth(),
                        label = { Text(if (vm.hasElevenLabsKey) "Replace ElevenLabs API key" else "ElevenLabs API key") },
                        visualTransformation = PasswordVisualTransformation(), singleLine = true
                    )
                    OutlinedTextField(
                        elVoice, { elVoice = it.take(80) }, Modifier.fillMaxWidth(),
                        label = { Text("Voice ID (default $ELEVENLABS_DEFAULT_VOICE)") }, singleLine = true
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            onClick = { vm.saveElevenLabs(elKey, elVoice); elKey = "" },
                            shape = RoundedCornerShape(9.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = Amber, contentColor = Color(0xFF1B150C))
                        ) { Text("Save ElevenLabs", fontWeight = FontWeight.SemiBold) }
                        if (vm.hasElevenLabsKey) TextButton(onClick = { vm.clearElevenLabsKey(); elKey = "" }) {
                            Text("Remove key", color = F2Rose)
                        }
                    }
                }
            }
            item { PhoneAccessCard() }
            item {
                var haUrlInput by remember(vm.haUrl) { mutableStateOf(vm.haUrl) }
                var haTokenInput by remember { mutableStateOf("") }
                val listenerOn = isNotificationListenerEnabled(this@MainActivity)
                Column(Modifier.fillMaxWidth().glass().padding(14.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                    Text("Tier 2 integrations", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, color = F2Text)
                    OutlinedTextField(
                        haUrlInput, { haUrlInput = it.take(200) }, Modifier.fillMaxWidth(),
                        label = { Text("Home Assistant URL (HTTPS or LAN)") }, singleLine = true
                    )
                    OutlinedTextField(
                        haTokenInput, { haTokenInput = it.take(400) }, Modifier.fillMaxWidth(),
                        label = { Text(if (vm.hasHaToken) "Replace Home Assistant token" else "Home Assistant token") },
                        visualTransformation = PasswordVisualTransformation(), singleLine = true
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            onClick = { vm.saveHomeAssistant(haUrlInput, haTokenInput); haTokenInput = "" },
                            shape = RoundedCornerShape(9.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = Amber, contentColor = Color(0xFF1B150C))
                        ) { Text("Save Home Assistant", fontWeight = FontWeight.SemiBold) }
                        if (vm.hasHaToken || vm.haUrl.isNotBlank()) {
                            TextButton(onClick = { vm.clearHomeAssistant(); haTokenInput = "" }) {
                                Text("Clear", color = F2Rose)
                            }
                        }
                    }
                    HorizontalDivider(color = Color(0xFF2F3A44))
                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            if (vm.obsidianVaultUri.isNotBlank()) "Obsidian vault linked" else "Obsidian vault not linked",
                            color = F2Secondary,
                            style = MaterialTheme.typography.bodySmall
                        )
                        Row {
                            TextButton(onClick = { obsidianVaultPicker.launch(null) }) { Text("Select folder", color = Ice) }
                            if (vm.obsidianVaultUri.isNotBlank()) {
                                TextButton(onClick = { vm.clearObsidianVault() }) { Text("Unlink", color = F2Rose) }
                            }
                        }
                    }
                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            vm.stagedDocument?.let { "Attached: ${it.name}" } ?: "No document attached for review",
                            color = F2Secondary,
                            style = MaterialTheme.typography.bodySmall
                        )
                        Row {
                            TextButton(onClick = { documentPicker.launch(arrayOf("application/pdf", "text/*", "image/*")) }) {
                                Text("Attach file", color = Ice)
                            }
                            if (vm.stagedDocument != null) {
                                TextButton(onClick = { vm.clearStagedDocument() }) { Text("Clear", color = F2Rose) }
                            }
                        }
                    }
                    HorizontalDivider(color = Color(0xFF2F3A44))
                    Text(
                        if (listenerOn) "Notification reader: enabled" else "Notification reader: off",
                        color = if (listenerOn) F2Green else F2Secondary,
                        style = MaterialTheme.typography.bodySmall
                    )
                    Text(
                        restrictedSettingsHelperHint(),
                        color = Quiet,
                        style = MaterialTheme.typography.bodySmall
                    )
                    TextButton(onClick = { launch(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) }) {
                        Text("Open Notification Listener access", color = Ice)
                    }
                }
            }
            item {
                Column(Modifier.fillMaxWidth().glass().padding(horizontal = 8.dp, vertical = 4.dp)) {
                    TextButton(onClick = ::openAppSettings, modifier = Modifier.fillMaxWidth()) {
                        Text("Android app permissions", Modifier.fillMaxWidth(), color = F2Text)
                    }
                    HorizontalDivider(color = Color(0xFF2F3A44))
                    TextButton(onClick = ::enableNotifications, modifier = Modifier.fillMaxWidth()) {
                        Text("Notification access", Modifier.fillMaxWidth(), color = F2Text)
                    }
                }
            }
        }
    }

    @Composable
    private fun ReminderScreen() {
        val reminders by vm.reminders.collectAsState(initial = emptyList())
        var title by rememberSaveable { mutableStateOf("") }
        var delay by rememberSaveable { mutableStateOf("") }
        var exact by rememberSaveable { mutableStateOf(false) }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp), contentPadding = PaddingValues(bottom = 16.dp)) {
            item {
                Column(Modifier.fillMaxWidth().glass().padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        title, { title = it.take(180) }, Modifier.fillMaxWidth(),
                        label = { Text("Reminder") }, singleLine = true
                    )
                    OutlinedTextField(
                        delay, { delay = it.filter(Char::isDigit).take(5) }, Modifier.fillMaxWidth(),
                        label = { Text("Minutes from now") }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        singleLine = true
                    )
                    Preference("Exact notification", exact) { enabled ->
                        exact = enabled
                        if (enabled && !vm.alarms.exactAccess()) launch(
                            Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, Uri.parse("package:" + packageName))
                        )
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            onClick = { vm.addReminder(title, delay.toIntOrNull() ?: 0, exact) },
                            shape = RoundedCornerShape(9.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = Amber, contentColor = Color(0xFF1B150C))
                        ) { Text("Schedule", fontWeight = FontWeight.SemiBold) }
                        TextButton(onClick = ::enableNotifications) { Text("Notification access", color = Ice) }
                    }
                }
            }
            items(reminders, key = { it.id }) { reminder ->
                Column(Modifier.fillMaxWidth().glass().padding(13.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(reminder.title, style = MaterialTheme.typography.titleMedium, color = F2Text)
                    Text(formatDue(reminder.due), style = MaterialTheme.typography.bodySmall, color = F2Secondary)
                    Text(
                        when {
                            reminder.fired -> "Finished"
                            !vm.alarms.notifications() -> "Notifications disabled"
                            reminder.exact && !vm.alarms.exactAccess() -> "Needs exact alarm access"
                            reminder.exact -> "Exact"
                            else -> "Approximate"
                        },
                        style = MaterialTheme.typography.labelMedium,
                        color = if (reminder.fired) F2Green else Amber
                    )
                    TextButton(onClick = { vm.removeReminder(reminder.id) }) {
                        Text(if (reminder.fired) "Remove" else "Cancel reminder", color = F2Rose)
                    }
                }
            }
        }
    }
}

@Composable
private fun Preference(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f), color = F2Text)
        Switch(checked, onChange)
    }
}

private fun formatDue(time: Long): String = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT)
    .format(Date(time))
