package com.demonad112.jarvis

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModelProvider
import java.text.DateFormat
import java.util.Date

private val Ice = Color(0xFF94D9F5)
private val Scheme = darkColorScheme(primary = Ice, onPrimary = Color(0xFF10232D),
    background = Color(0xFF111518), surface = Color(0xFF1B2227),
    surfaceVariant = Color(0xFF263039), onSurface = Color(0xFFE9EFF2))

class MainActivity : ComponentActivity() {
    private val vm by lazy { ViewModelProvider(this)[JarvisModel::class.java] }
    private var recognizer: SpeechRecognizer? = null
    private var tts: TextToSpeech? = null
    private var canSpeak = false
    private var listening by mutableStateOf(false)
    private var dictated by mutableStateOf<String?>(null)
    private val microphone = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        if (it) startListening() else vm.notice = "Microphone permission declined. You can still type."
    }
    private val notifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        vm.notice = if (it) "Notifications enabled." else "Reminders require notification permission."
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        tts = TextToSpeech(this) { status ->
            val engine = tts
            if (status == TextToSpeech.SUCCESS && engine != null) {
                val voice = engine.voices?.firstOrNull {
                    !it.isNetworkConnectionRequired && it.locale.language == resources.configuration.locales[0].language
                }
                canSpeak = voice != null && engine.setVoice(voice) == TextToSpeech.SUCCESS
            }
        }
        setContent {
            MaterialTheme(colorScheme = Scheme) {
                Surface(Modifier.fillMaxSize()) { JarvisScreen() }
            }
        }
    }

    override fun onResume() {
        super.onResume()
        vm.recoverAlarms()
    }

    override fun onStop() {
        endListening()
        tts?.stop()
        super.onStop()
    }

    override fun onDestroy() {
        tts?.shutdown()
        super.onDestroy()
    }

    private fun speak(text: String) {
        if (!canSpeak) {
            vm.notice = "Install an offline Android speech voice for this language to play replies."
            return
        }
        endListening()
        tts?.speak(text.take(TextToSpeech.getMaxSpeechInputLength()), TextToSpeech.QUEUE_FLUSH, null, "reply")
    }

    private fun launch(intent: Intent): Boolean = try {
        startActivity(intent)
        true
    } catch (_: android.content.ActivityNotFoundException) {
        false
    } catch (_: SecurityException) {
        false
    }

    private fun enableNotifications() {
        if (android.os.Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED
        ) {
            notifications.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            launch(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
        }
    }

    private fun startListening() {
        if (recognizer != null) return
        try {
            val local = SpeechRecognizer.isOnDeviceRecognitionAvailable(this)
            if (!local && (!vm.systemSpeech || !SpeechRecognizer.isRecognitionAvailable(this))) {
                vm.notice = "Offline speech is unavailable. Type a message or enable system recognition in Settings."
                return
            }
            tts?.stop()
            val engine = if (local) SpeechRecognizer.createOnDeviceSpeechRecognizer(this)
                else SpeechRecognizer.createSpeechRecognizer(this)
            recognizer = engine
            engine.setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) = Unit
                override fun onBeginningOfSpeech() = Unit
                override fun onRmsChanged(rmsdB: Float) = Unit
                override fun onBufferReceived(buffer: ByteArray?) = Unit
                override fun onEndOfSpeech() { listening = false }
                override fun onPartialResults(partialResults: Bundle?) = Unit
                override fun onEvent(eventType: Int, params: Bundle?) = Unit
                override fun onError(error: Int) {
                    if (recognizer !== engine) return
                    vm.notice = "No transcript received. Try again or type your message."
                    endListening()
                }
                override fun onResults(results: Bundle?) {
                    if (recognizer !== engine) return
                    dictated = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                    endListening()
                }
            })
            listening = true
            engine.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM))
        } catch (_: RuntimeException) {
            endListening()
            vm.notice = "Android speech recognition is unavailable."
        }
    }

    private fun endListening() {
        val engine = recognizer
        recognizer = null
        listening = false
        engine?.destroy()
    }

    @Composable
    private fun JarvisScreen() {
        var screen by rememberSaveable { mutableStateOf("Chat") }
        var draft by rememberSaveable { mutableStateOf("") }
        val chats by vm.chats.collectAsState(initial = emptyList())
        val lines by vm.lines.collectAsState(initial = emptyList())
        val status = when {
            listening -> "Listening"
            vm.review != null -> "Waiting for approval"
            vm.busy -> "Thinking"
            vm.ready -> "Ready"
            else -> "Set up Gemini"
        }
        LaunchedEffect(dictated) { dictated?.let { draft = it; dictated = null } }
        LaunchedEffect(vm.spoken) { vm.spoken?.second?.let(::speak) }
        Scaffold(bottomBar = {
            NavigationBar {
                for ((label, symbol) in listOf("Chat" to "◉", "History" to "≡", "Reminders" to "◷", "Settings" to "⚙")) {
                    NavigationBarItem(screen == label, { endListening(); screen = label },
                        icon = { Text(symbol) }, label = { Text(label, maxLines = 1) })
                }
            }
        }) { padding ->
            Column(Modifier.fillMaxSize().padding(padding).imePadding().padding(horizontal = 16.dp)) {
                Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Orb(status)
                    Column(Modifier.weight(1f).padding(start = 12.dp)) {
                        Text("JARVIS", style = MaterialTheme.typography.headlineSmall)
                        Text(status, color = Ice, style = MaterialTheme.typography.labelMedium)
                    }
                    TextButton(onClick = { endListening(); tts?.stop(); vm.stop() }) { Text("Stop") }
                }
                if (vm.notice.isNotBlank()) Text(vm.notice, Modifier.padding(bottom = 8.dp),
                    style = MaterialTheme.typography.bodySmall)
                when (screen) {
                    "Chat" -> {
                        val listState = rememberLazyListState()
                        LaunchedEffect(lines.size) { if (lines.isNotEmpty()) listState.scrollToItem(lines.lastIndex) }
                        if (!vm.ready) TextButton(onClick = { screen = "Settings" }) { Text("Connect your Gemini API key") }
                        HorizontalDivider(color = Scheme.surfaceVariant)
                        LazyColumn(state = listState, modifier = Modifier.weight(1f).fillMaxWidth(),
                            verticalArrangement = Arrangement.spacedBy(10.dp), contentPadding = PaddingValues(vertical = 12.dp)) {
                            items(lines, key = { it.id }) { line ->
                                Card(colors = CardDefaults.cardColors(containerColor =
                                    if (line.role == "user") Scheme.surfaceVariant else Scheme.surface)) {
                                    Column(Modifier.fillMaxWidth().padding(13.dp)) {
                                        Text(if (line.role == "user") "You" else "JARVIS", color = Ice)
                                        Text(line.text)
                                        if (line.role == "model") TextButton(onClick = { speak(line.text) }) {
                                            Text("Read aloud")
                                        }
                                    }
                                }
                            }
                        }
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            OutlinedTextField(draft, { draft = it.take(8000) }, Modifier.weight(1f),
                                label = { Text("Message") }, maxLines = 4)
                            TextButton(enabled = !vm.busy, onClick = {
                                if (recognizer != null) endListening() else microphone.launch(Manifest.permission.RECORD_AUDIO)
                            }) { Text(if (listening) "Cancel mic" else "Mic") }
                            Button(enabled = vm.ready && !vm.busy && !vm.testing && draft.isNotBlank(),
                                onClick = { endListening(); vm.send(draft); draft = "" }) { Text("Send") }
                        }
                    }
                    "History" -> LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        item { Button(onClick = { vm.open(null); draft = ""; screen = "Chat" }) { Text("New chat") } }
                        items(chats, key = { it.id }) { chat ->
                            var deleting by remember { mutableStateOf(false) }
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                TextButton(modifier = Modifier.weight(1f), onClick = {
                                    vm.open(chat.id); draft = ""; screen = "Chat"
                                }) { Text(chat.title) }
                                TextButton(onClick = { deleting = true }) { Text("Delete") }
                            }
                            if (deleting) AlertDialog(onDismissRequest = { deleting = false },
                                title = { Text("Delete this chat?") }, text = { Text(chat.title) },
                                confirmButton = { TextButton(onClick = { vm.delete(chat.id); deleting = false }) { Text("Delete") } },
                                dismissButton = { TextButton(onClick = { deleting = false }) { Text("Cancel") } })
                        }
                    }
                    "Reminders" -> ReminderScreen()
                    "Settings" -> SettingsScreen()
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
                dismissButton = { TextButton(onClick = { vm.reject(pending) }) { Text("Cancel") } })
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
            item { TextButton(onClick = ::enableNotifications) { Text("Notification access") } }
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

@Composable
private fun Orb(state: String) {
    val color = when (state) {
        "Thinking", "Listening" -> Ice
        "Waiting for approval" -> Color(0xFFF8C685)
        else -> Ice.copy(alpha = 0.65f)
    }
    Canvas(Modifier.size(48.dp)) {
        val radius = size.minDimension * 0.36f
        drawCircle(color, radius, style = Stroke(1.4.dp.toPx()))
        drawOval(color, Offset(center.x - radius * .45f, center.y - radius),
            Size(radius * .9f, radius * 2), style = Stroke(1.dp.toPx()))
        drawLine(color, Offset(center.x - radius, center.y), Offset(center.x + radius, center.y),
            strokeWidth = 1.dp.toPx())
    }
}

private fun formatDue(time: Long): String = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT)
    .format(Date(time))
