package com.demonad112.jarvis

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModelProvider
import java.text.DateFormat
import java.util.Date

private enum class Screen(val title: String) {
    HUD("JARVIS"), CHAT("Chat"), SYSTEM("System"), HISTORY("History"),
    REMINDERS("Reminders"), SETTINGS("Settings")
}

private val Scheme = darkColorScheme(
    primary = Ice, onPrimary = Color(0xFF0B2430),
    secondary = Amber, onSecondary = Color(0xFF2A1A08),
    background = Graphite, onBackground = Color(0xFFF0F6FA),
    surface = Color(0xFF141F29), surfaceVariant = Color(0xFF1D303B),
    onSurface = Color(0xFFF0F6FA), onSurfaceVariant = Quiet,
    outline = Color(0xFF758C9A), outlineVariant = Rail,
    error = Color(0xFFFFB7AD)
)

class MainActivity : ComponentActivity() {
    private val vm by lazy { ViewModelProvider(this)[JarvisModel::class.java] }
    private lateinit var voice: VoiceSession
    private var micAllowed by mutableStateOf(false)
    private var permissionDestination: Screen? = null
    private var dictated by mutableStateOf<String?>(null)
    private var foreground = false

    private val microphone = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        micAllowed = granted
        val destination = permissionDestination
        permissionDestination = null
        if (granted) destination?.let(::capture)
        else vm.report("Microphone permission declined. You can still type in Chat.", error = true)
    }
    private val notifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        vm.report(if (it) "Notifications enabled." else "Reminders require notification permission.", error = !it)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        permissionDestination = savedInstanceState?.getString("microphoneDestination")?.let(Screen::valueOf)
        voice = VoiceSession(this) { vm.report(it, error = true) }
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
        micAllowed = checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PERMISSION_GRANTED
        voice.refreshRecognition()
        vm.recoverAlarms()
    }

    override fun onStop() {
        foreground = false
        voice.cancelCapture()
        voice.stopPlayback()
        super.onStop()
    }

    override fun onDestroy() {
        voice.close()
        super.onDestroy()
    }

    private fun capture(destination: Screen) {
        if (vm.busy || vm.testing || (destination == Screen.HUD && !vm.ready)) return
        vm.report()
        voice.startCapture(vm.systemSpeech) { transcript ->
            if (destination == Screen.HUD) vm.send(transcript)
            else dictated = transcript
        }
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

    private fun stopTurn() {
        voice.cancelCapture()
        voice.stopPlayback()
        vm.stop()
        vm.report()
    }

    private fun launch(intent: Intent): Boolean = try {
        startActivity(intent)
        true
    } catch (_: android.content.ActivityNotFoundException) {
        false
    } catch (_: SecurityException) {
        false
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
        val state = when {
            voice.capture == Capture.LISTENING -> HudState.Listening
            voice.capture == Capture.STARTING -> HudState.MicStarting
            voice.capture == Capture.PROCESSING -> HudState.Transcribing
            vm.review != null -> HudState.Approval
            vm.busy -> HudState.Thinking
            voice.speaking -> HudState.Speaking
            voice.playbackPending -> HudState.PlaybackStarting
            vm.testing -> HudState.Connecting
            vm.failed -> HudState.Error
            !vm.ready -> HudState.Setup
            !micAllowed || (!voice.offlineRecognition && !(vm.systemSpeech && voice.systemRecognition)) -> HudState.MicOff
            else -> HudState.Ready
        }
        val active = voice.capture != Capture.OFF || vm.busy || voice.playbackPending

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
                draft = listOf(draft.trimEnd(), it).filter(String::isNotEmpty).joinToString(" ").take(8000)
                dictated = null
            }
        }
        LaunchedEffect(vm.spoken) {
            vm.spoken?.let { (id, text) ->
                if (foreground) voice.speak(text)
                vm.acknowledgePlayback(id)
            }
        }

        Box(Modifier.fillMaxSize().graphiteField(screen == Screen.HUD).windowInsetsPadding(WindowInsets.safeDrawing), contentAlignment = Alignment.TopCenter) {
            Column(Modifier.widthIn(max = if (screen == Screen.HUD) 540.dp else 720.dp).fillMaxSize()
                .padding(horizontal = 15.dp).padding(top = 8.dp)) {
                if (screen == Screen.HUD) {
                    HudHeader(system = { navigate(Screen.SYSTEM) }, chat = { navigate(Screen.CHAT) })
                    HudScreen(
                        state, vm.ready, active, vm.notice, { voice.amplitude },
                        primary = { if (vm.ready) requestVoice(Screen.HUD) else connect() },
                        stop = ::stopTurn,
                        modifier = Modifier.weight(1f)
                    )
                } else {
                    val title = if (screen == Screen.SETTINGS && setupFromHud) "Connect Gemini" else screen.title
                    DetailHeader(title, back = ::back, stop = if (active) ::stopTurn else null)
                    if (vm.notice.isNotBlank()) StatusNotice(vm.notice, vm.failed)
                    Spacer(Modifier.height(12.dp))
                    when (screen) {
                        Screen.CHAT -> {
                            val lines by vm.lines.collectAsState(initial = emptyList())
                            ChatScreen(
                                lines = lines, draft = draft,
                                updateDraft = { draft = it.take(8000) }, ready = vm.ready,
                                state = state, active = active, connect = ::connect,
                                dictate = { requestVoice(Screen.CHAT) },
                                send = {
                                    voice.stopPlayback()
                                    vm.send(draft)
                                    draft = ""
                                },
                                speak = { vm.report(); voice.speak(it) }
                            )
                        }
                        Screen.SYSTEM -> SystemScreen(
                            rememberBatteryStatus(this@MainActivity), vm.ready, vm.model, micAllowed,
                            voice.offlineRecognition, voice.systemRecognition && vm.systemSpeech,
                            voice.canSpeak, vm.alarms.notifications(),
                            openHistory = { navigate(Screen.HISTORY) },
                            openReminders = { navigate(Screen.REMINDERS) },
                            openSettings = { navigate(Screen.SETTINGS) }
                        )
                        Screen.HISTORY -> HistoryScreen { id ->
                            stopTurn()
                            vm.open(id)
                            draft = ""
                            navigate(Screen.CHAT)
                        }
                        Screen.REMINDERS -> ReminderScreen()
                        Screen.SETTINGS -> SettingsScreen()
                        Screen.HUD -> Unit
                    }
                }
            }
        }
        vm.review?.let { pending ->
            val reminder = pending.reminder
            val detail = when (val action = pending.action) {
                is Action.Remind -> action.title + "\n" + formatDue(requireNotNull(reminder).due) +
                    if (reminder.exact) "\nExact notification" else "\nApproximate notification"
                is Action.Maps -> "Open Maps for " + action.query
                Action.SettingsScreen -> "Open Android settings"
                is Action.Draft -> action.text
                Action.Battery -> "Read battery status"
            }
            AlertDialog(onDismissRequest = { vm.reject(pending) },
                title = { Text(if (reminder != null) "Schedule reminder?" else "Open on this phone?") },
                text = { LazyColumn { item { Text(detail) } } },
                confirmButton = { TextButton(onClick = { vm.approve(pending, ::launch) }) { Text("Approve") } },
                dismissButton = {
                    TextButton(onClick = ::stopTurn) { Text("Stop turn") }
                    TextButton(onClick = { vm.reject(pending) }) { Text("Decline") }
                })
        }
    }

    @Composable
    private fun HistoryScreen(open: (String?) -> Unit) {
        val chats by vm.chats.collectAsState(initial = emptyList())
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp), contentPadding = PaddingValues(bottom = 16.dp)) {
            item { Button(onClick = { open(null) }) { Text("New chat") } }
            if (chats.isEmpty()) item { Text("Your saved conversations will appear here.", color = Quiet) }
            items(chats, key = { it.id }) { chat ->
                var deleting by remember { mutableStateOf(false) }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    TextButton(modifier = Modifier.weight(1f), onClick = { open(chat.id) }) { Text(chat.title) }
                    TextButton(onClick = { deleting = true }) { Text("Delete") }
                }
                HorizontalDivider()
                if (deleting) AlertDialog(onDismissRequest = { deleting = false },
                    title = { Text("Delete this chat?") }, text = { Text(chat.title) },
                    confirmButton = { TextButton(onClick = { vm.delete(chat.id); deleting = false }) { Text("Delete") } },
                    dismissButton = { TextButton(onClick = { deleting = false }) { Text("Cancel") } })
            }
        }
    }
    @Composable
    private fun SettingsScreen() {
        var apiKey by remember { mutableStateOf("") }
        var model by remember(vm.model) { mutableStateOf(vm.model) }
        var words by rememberSaveable(vm.instructions) { mutableStateOf(vm.instructions) }
        var menu by remember { mutableStateOf(false) }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            item {
                Text("Gemini receives the active conversation. Enter your own AI Studio key.")
                TextButton(onClick = { launch(Intent(Intent.ACTION_VIEW, Uri.parse("https://aistudio.google.com/apikey"))) }) {
                    Text("Open Google AI Studio")
                }
                OutlinedTextField(apiKey, { apiKey = it.take(300) }, Modifier.fillMaxWidth(),
                    label = { Text(if (vm.ready) "Replace API key" else "Gemini API key") },
                    visualTransformation = PasswordVisualTransformation(), singleLine = true)
                Box {
                    TextButton(onClick = { menu = true }) { Text(model) }
                    DropdownMenu(menu, { menu = false }) {
                        MODELS.forEach { option -> DropdownMenuItem(text = { Text(option) }, onClick = {
                            model = option; menu = false
                        }) }
                    }
                }
                Row {
                    Button(enabled = !vm.testing && !vm.busy && (apiKey.isNotBlank() || vm.ready),
                        onClick = { vm.verifyKey(apiKey, model) { apiKey = "" } }) {
                        Text(if (vm.testing) "Checking…" else "Test and save")
                    }
                    if (vm.ready) TextButton(enabled = !vm.testing, onClick = { vm.removeKey(); apiKey = "" }) {
                        Text("Remove key")
                    }
                }
            }
            item {
                OutlinedTextField(words, { words = it.take(1200) }, Modifier.fillMaxWidth(),
                    label = { Text("Assistant instructions") }, maxLines = 5)
                TextButton(onClick = { vm.savePreferences(words, vm.readAloud, vm.systemSpeech) }) {
                    Text("Save instructions")
                }
                Preference("Read replies aloud", vm.readAloud) { vm.savePreferences(vm.instructions, it, vm.systemSpeech) }
                Preference("Allow system speech recognition", vm.systemSpeech) {
                    vm.savePreferences(vm.instructions, vm.readAloud, it)
                }
                Text("System speech recognition may send audio to your recognition provider.",
                    style = MaterialTheme.typography.bodySmall)
            }
            item {
                TextButton(onClick = ::openAppSettings) { Text("Android app permissions") }
                TextButton(onClick = ::enableNotifications) { Text("Notification access") }
            }
        }
    }

    @Composable
    private fun ReminderScreen() {
        val reminders by vm.reminders.collectAsState(initial = emptyList())
        var title by rememberSaveable { mutableStateOf("") }
        var delay by rememberSaveable { mutableStateOf("") }
        var exact by rememberSaveable { mutableStateOf(false) }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item {
                OutlinedTextField(title, { title = it.take(180) }, Modifier.fillMaxWidth(),
                    label = { Text("Reminder") }, singleLine = true)
                OutlinedTextField(delay, { delay = it.filter(Char::isDigit).take(5) }, Modifier.fillMaxWidth(),
                    label = { Text("Minutes from now") }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    singleLine = true)
                Preference("Exact notification", exact) { enabled ->
                    exact = enabled
                    if (enabled && !vm.alarms.exactAccess()) launch(
                        Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, Uri.parse("package:" + packageName)))
                }
                Row {
                    Button(onClick = { vm.addReminder(title, delay.toIntOrNull() ?: 0, exact) }) { Text("Schedule") }
                    TextButton(onClick = ::enableNotifications) { Text("Notification access") }
                }
            }
            items(reminders, key = { it.id }) { reminder ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp)) {
                        Text(reminder.title)
                        Text(formatDue(reminder.due))
                        Text(when {
                            reminder.fired -> "Finished"
                            !vm.alarms.notifications() -> "Notifications disabled"
                            reminder.exact && !vm.alarms.exactAccess() -> "Needs exact alarm access"
                            reminder.exact -> "Exact"
                            else -> "Approximate"
                        })
                        TextButton(onClick = { vm.removeReminder(reminder.id) }) {
                            Text(if (reminder.fired) "Remove" else "Cancel reminder")
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Preference(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f))
        Switch(checked, onChange)
    }
}

private fun formatDue(time: Long): String = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT)
    .format(Date(time))
