package com.demonad112.jarvis

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp

@Composable
internal fun ChatScreen(
    lines: List<Line>,
    draft: String,
    updateDraft: (String) -> Unit,
    ready: Boolean,
    state: HudState,
    active: Boolean,
    connect: () -> Unit,
    dictate: () -> Unit,
    send: () -> Unit,
    speak: (String) -> Unit
) {
    val listState = rememberLazyListState()
    val focusManager = LocalFocusManager.current
    val canSend = ready && !active && state != HudState.Connecting && draft.isNotBlank()
    val normalState = state == HudState.Ready || state == HudState.Setup || state == HudState.MicOff
    val keyboardVisible = WindowInsets.ime.getBottom(androidx.compose.ui.platform.LocalDensity.current) > 0
    val atEnd by remember { derivedStateOf { !listState.canScrollForward } }
    LaunchedEffect(lines.lastOrNull()?.id) {
        if (lines.isNotEmpty()) listState.scrollToItem(lines.lastIndex)
    }
    LaunchedEffect(keyboardVisible) {
        if (keyboardVisible && atEnd && lines.isNotEmpty()) listState.scrollToItem(lines.lastIndex)
    }

    Column(Modifier.fillMaxSize()) {
        if (!normalState) {
            StatePill(state)
            Spacer(Modifier.height(8.dp))
        }
        if (lines.isEmpty()) {
            Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                Column(Modifier.fillMaxWidth().padding(horizontal = 14.dp),
                    verticalArrangement = Arrangement.spacedBy(9.dp)) {
                    if (!keyboardVisible) {
                        Text("Talk to JARVIS", style = MaterialTheme.typography.headlineSmall,
                            modifier = Modifier.semantics { heading() })
                        Text(if (ready) "Ask a question, dictate a message, or ask for a reminder."
                            else "Connect your Gemini key to send your first message.", color = Quiet)
                        if (!ready) FilledTonalButton(onClick = connect,
                            modifier = Modifier.heightIn(min = 48.dp)) { Text("Connect Gemini") }
                    }
                }
            }
        } else {
            LazyColumn(state = listState, modifier = Modifier.weight(1f).fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(12.dp), contentPadding = PaddingValues(bottom = 14.dp)) {
                items(lines, key = { it.id }) { line ->
                    MessageBubble(line, !active) { speak(line.text) }
                }
            }
            if (!ready) TextButton(onClick = connect, modifier = Modifier.heightIn(min = 48.dp)) {
                Text("Connect Gemini")
            }
        }
        HorizontalDivider(color = Rail)
        Row(Modifier.fillMaxWidth().padding(top = 8.dp, bottom = 8.dp),
            verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(
                value = draft, onValueChange = updateDraft, modifier = Modifier.weight(1f),
                label = { Text("Message") }, maxLines = 3, shape = RoundedCornerShape(14.dp),
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                keyboardActions = KeyboardActions(onSend = {
                    if (canSend) { send(); focusManager.clearFocus() }
                })
            )
            FilledTonalIconButton(onClick = { focusManager.clearFocus(); dictate() }, enabled = !active,
                modifier = Modifier.padding(bottom = 1.dp).size(48.dp)
                    .semantics { contentDescription = "Dictate message" }) {
                Symbol(HudIcon.Mic, if (active) Quiet else Ice, Modifier.size(21.dp))
            }
            FilledIconButton(onClick = { send(); focusManager.clearFocus() }, enabled = canSend,
                modifier = Modifier.padding(bottom = 1.dp).size(48.dp).semantics { contentDescription = "Send message" }) {
                val tint = if (canSend) MaterialTheme.colorScheme.onPrimary else Quiet.copy(alpha = .55f)
                Symbol(HudIcon.Send, tint, Modifier.size(21.dp))
            }
        }
    }
}

@Composable
private fun MessageBubble(line: Line, canSpeak: Boolean, play: () -> Unit) {
    val user = line.role == "user"
    Box(Modifier.fillMaxWidth(), contentAlignment = if (user) Alignment.CenterEnd else Alignment.CenterStart) {
        Surface(
            modifier = Modifier.fillMaxWidth(if (user) .86f else .96f),
            color = if (user) Color(0xFF203642) else Color(0xFF131F29),
            shape = RoundedCornerShape(15.dp),
            border = BorderStroke(1.dp, Rail)
        ) {
            Column(Modifier.padding(horizontal = 14.dp, vertical = 12.dp)) {
                Text(if (user) "You" else "JARVIS", style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.Bold, color = if (user) Ice else Amber)
                Spacer(Modifier.height(5.dp))
                SelectionContainer { Text(line.text, style = MaterialTheme.typography.bodyLarge) }
                if (!user) TextButton(onClick = play, enabled = canSpeak,
                    modifier = Modifier.heightIn(min = 48.dp), contentPadding = PaddingValues(horizontal = 6.dp)) {
                    Text("Read aloud")
                }
            }
        }
    }
}

@Composable
internal fun SystemScreen(
    battery: BatteryStatus,
    ready: Boolean,
    model: String,
    micAllowed: Boolean,
    offlineSpeech: Boolean,
    systemSpeech: Boolean,
    speechOutput: Boolean,
    notifications: Boolean,
    openHistory: () -> Unit,
    openReminders: () -> Unit,
    openSettings: () -> Unit
) {
    LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp), contentPadding = PaddingValues(bottom = 16.dp)) {
        item {
            Column(Modifier.fillMaxWidth().glass().padding(horizontal = 14.dp)) {
                SystemRow("Battery", battery.percent?.let { "$it% · ${battery.condition}" } ?: "Unavailable")
                HorizontalDivider()
                SystemRow("Gemini", if (ready) "Key saved · $model" else "Key required")
                HorizontalDivider()
                SystemRow("Microphone", when {
                    !micAllowed -> "Permission required"
                    offlineSpeech -> "On-device recognition"
                    systemSpeech -> "System recognition"
                    else -> "Recognition unavailable"
                })
                HorizontalDivider()
                SystemRow("Voice playback", if (speechOutput) "Offline voice ready" else "Offline voice unavailable")
                HorizontalDivider()
                SystemRow("Notifications", if (notifications) "Allowed" else "Disabled")
            }
        }
        item {
            Column(Modifier.fillMaxWidth().glass().padding(horizontal = 8.dp, vertical = 4.dp)) {
                SystemLink("History", openHistory)
                HorizontalDivider()
                SystemLink("Reminders", openReminders)
                HorizontalDivider()
                SystemLink("Settings", openSettings)
            }
        }
    }
}

@Composable
private fun SystemRow(label: String, value: String) {
    Row(Modifier.fillMaxWidth().padding(vertical = 13.dp), horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(.44f), style = MaterialTheme.typography.titleSmall)
        Text(value, Modifier.weight(.56f), style = MaterialTheme.typography.bodyMedium, color = Quiet)
    }
}

@Composable
private fun SystemLink(label: String, open: () -> Unit) {
    TextButton(onClick = open, modifier = Modifier.fillMaxWidth().heightIn(min = 50.dp),
        contentPadding = PaddingValues(horizontal = 7.dp, vertical = 8.dp)) {
        Text(label, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
        Symbol(HudIcon.Next, Quiet, Modifier.size(18.dp))
    }
}
