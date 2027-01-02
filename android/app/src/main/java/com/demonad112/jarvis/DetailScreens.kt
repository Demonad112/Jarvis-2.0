package com.demonad112.jarvis

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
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
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import java.util.Locale

@Composable
internal fun ChatScreen(
    lines: List<Line>,
    reply: Draft?,
    draft: String,
    updateDraft: (String) -> Unit,
    ready: Boolean,
    state: HudState,
    active: Boolean,
    inlineReview: Pair<String, String>?,
    onApprove: () -> Unit,
    onDecline: () -> Unit,
    onStopTurn: () -> Unit,
    connect: () -> Unit,
    dictate: () -> Unit,
    send: () -> Unit,
    speak: (Line) -> Unit,
    approvalSummary: String = "Ask first"
) {
    val listState = rememberLazyListState()
    val focusManager = LocalFocusManager.current
    // Instant commands work without a Gemini key.
    val canSend = (ready || InstantCommands.match(draft) != null) &&
        !active && state != HudState.Connecting && draft.isNotBlank()
    val normalState = state == HudState.Ready || state == HudState.Setup || state == HudState.MicOff
    val keyboardVisible = WindowInsets.ime.getBottom(LocalDensity.current) > 0
    // Its saved line takes its place as soon as the list has it.
    val unsaved = reply?.takeIf { r -> lines.none { it.id == r.savedAs } }
    // Follows the text as it grows, until the person scrolls back to read.
    var follow by remember { mutableStateOf(true) }
    LaunchedEffect(listState) {
        snapshotFlow { listState.isScrollInProgress }.collect { if (!it) follow = !listState.canScrollForward }
    }
    LaunchedEffect(lines.lastOrNull()?.id, unsaved, inlineReview, keyboardVisible) {
        if (lines.lastOrNull()?.role == "user" && unsaved == null) follow = true
        val last = lines.size + (if (unsaved != null) 1 else 0) + (if (inlineReview != null) 1 else 0) - 1
        // Far past the top of the last item, so that its end is in view.
        if (last >= 0 && (follow || inlineReview != null)) listState.scrollToItem(last, 1_000_000)
    }

    Column(Modifier.fillMaxSize().glass(LitEdge.Left).padding(horizontal = 12.dp, vertical = 10.dp)) {
        if (!normalState) {
            StatePill(state)
            Spacer(Modifier.height(8.dp))
        }
        if (lines.isEmpty() && unsaved == null && inlineReview == null) {
            Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                Column(
                    Modifier.fillMaxWidth().padding(horizontal = 10.dp),
                    verticalArrangement = Arrangement.spacedBy(9.dp)
                ) {
                    if (!keyboardVisible) {
                        Text(
                            "Talk to JARVIS",
                            style = MaterialTheme.typography.headlineSmall,
                            color = F2Text,
                            modifier = Modifier.semantics { heading() }
                        )
                        Text(
                            if (ready) "Ask a question, dictate a message, or ask for a reminder."
                            else "Connect your Gemini key to send your first message.",
                            color = F2Secondary
                        )
                        if (!ready) {
                            Button(
                                onClick = connect,
                                modifier = Modifier.heightIn(min = 48.dp),
                                shape = RoundedCornerShape(9.dp),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = Ice,
                                    contentColor = Color(0xFF0B2430)
                                )
                            ) { Text("Connect Gemini", fontWeight = FontWeight.SemiBold) }
                        }
                    }
                }
            }
        } else {
            LazyColumn(
                state = listState,
                modifier = Modifier.weight(1f).fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(11.dp),
                contentPadding = PaddingValues(bottom = 12.dp)
            ) {
                items(lines, key = { it.id }) { line ->
                    MessageBubble(line.text, user = line.role == "user") {
                        TextButton(
                            onClick = { speak(line) },
                            enabled = !active,
                            modifier = Modifier.heightIn(min = 48.dp),
                            contentPadding = PaddingValues(horizontal = 6.dp)
                        ) {
                            Text("Read aloud", color = Ice)
                        }
                    }
                }
                if (unsaved != null) item(key = "reply") {
                    MessageBubble(unsaved.text, user = false) { ReplyNote(unsaved) }
                }
                if (inlineReview != null) {
                    item(key = "inline-approval") {
                        F2ApprovalCard(
                            title = inlineReview.first,
                            detail = inlineReview.second,
                            onApprove = onApprove,
                            onDecline = onDecline,
                            onStopTurn = onStopTurn
                        )
                    }
                }
            }
            if (!ready) {
                TextButton(onClick = connect, modifier = Modifier.heightIn(min = 48.dp)) {
                    Text("Connect Gemini", color = Ice)
                }
            }
        }
        HorizontalDivider(color = Color(0xFF35414C))
        if (!keyboardVisible) {
            Row(
                Modifier.fillMaxWidth().padding(top = 7.dp, bottom = 3.dp),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Symbol(HudIcon.Lock, Quiet, Modifier.size(12.dp))
                Spacer(Modifier.width(5.dp))
                Text("Phone control ", style = MaterialTheme.typography.labelSmall, color = Quiet)
                Text(
                    approvalSummary,
                    style = MaterialTheme.typography.labelSmall,
                    color = Color(0xFFE6C896),
                    fontWeight = FontWeight.SemiBold
                )
            }
        }
        Row(
            Modifier.fillMaxWidth().padding(top = 6.dp, bottom = 2.dp),
            verticalAlignment = Alignment.Bottom,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            OutlinedTextField(
                value = draft,
                onValueChange = updateDraft,
                modifier = Modifier.weight(1f),
                label = { Text("Message") },
                maxLines = 3,
                shape = RoundedCornerShape(10.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = F2Focus,
                    unfocusedBorderColor = Color(0xFF465666),
                    focusedContainerColor = Color(0xFF202B35),
                    unfocusedContainerColor = Color(0xFF202B35),
                    focusedTextColor = F2Text,
                    unfocusedTextColor = F2Text
                ),
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                keyboardActions = KeyboardActions(onSend = {
                    if (canSend) {
                        send()
                        focusManager.clearFocus()
                    }
                })
            )
            FilledTonalIconButton(
                onClick = { focusManager.clearFocus(); dictate() },
                enabled = !active,
                colors = IconButtonDefaults.filledTonalIconButtonColors(
                    containerColor = Color(0xFF202B35),
                    contentColor = Ice
                ),
                modifier = Modifier.padding(bottom = 1.dp).size(48.dp)
                    .semantics { contentDescription = "Dictate message" }
            ) {
                Symbol(HudIcon.Mic, if (active) Quiet else Ice, Modifier.size(21.dp))
            }
            FilledIconButton(
                onClick = { send(); focusManager.clearFocus() },
                enabled = canSend,
                colors = IconButtonDefaults.filledIconButtonColors(
                    containerColor = Color(0xFF324D5C),
                    contentColor = Color(0xFFC5F0FC),
                    disabledContainerColor = Color(0xFF293642),
                    disabledContentColor = Quiet
                ),
                modifier = Modifier.padding(bottom = 1.dp).size(48.dp)
                    .semantics { contentDescription = "Send message" }
            ) {
                val tint = if (canSend) Color(0xFFC5F0FC) else Quiet.copy(alpha = .55f)
                Symbol(HudIcon.Send, tint, Modifier.size(21.dp))
            }
        }
    }
}

@Composable
private fun MessageBubble(text: String, user: Boolean, belowReply: @Composable () -> Unit) {
    Box(Modifier.fillMaxWidth(), contentAlignment = if (user) Alignment.CenterEnd else Alignment.CenterStart) {
        Surface(
            modifier = Modifier.fillMaxWidth(if (user) .88f else .97f),
            color = if (user) Color(0xFF1D2C37) else Color(0xFF141B23),
            shape = RoundedCornerShape(12.dp),
            border = BorderStroke(1.dp, if (user) Color(0xFF3A4E5D) else Color(0xFF2E3A45))
        ) {
            Column(Modifier.padding(horizontal = 13.dp, vertical = 11.dp)) {
                Text(
                    if (user) "You" else "JARVIS",
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = FontWeight.Bold,
                    letterSpacing = .055.em,
                    color = if (user) Quiet else Ice
                )
                Spacer(Modifier.height(4.dp))
                SelectionContainer {
                    Text(
                        text,
                        style = MaterialTheme.typography.bodyLarge,
                        color = if (user) F2Text else Color(0xFFE5EDF4)
                    )
                }
                if (!user) belowReply()
            }
        }
    }
}

@Composable
internal fun SystemScreen(
    telemetry: DeviceTelemetry,
    ready: Boolean,
    model: String,
    micAllowed: Boolean,
    offlineSpeech: Boolean,
    systemSpeech: Boolean,
    speechOutput: Boolean,
    notifications: Boolean,
    openHistory: () -> Unit,
    openReminders: () -> Unit,
    openSettings: () -> Unit,
    network: @Composable () -> Unit
) {
    val battery = telemetry.battery
    LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp), contentPadding = PaddingValues(bottom = 16.dp)) {
        item {
            Column(Modifier.fillMaxWidth().glass(LitEdge.Right).padding(horizontal = 14.dp, vertical = 13.dp)) {
                Row(
                    Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        "Telemetry",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.SemiBold,
                        color = F2Text,
                        modifier = Modifier.semantics { heading() }
                    )
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                        Canvas(Modifier.size(6.dp)) { drawCircle(F2Green) }
                        Text("Online", style = MaterialTheme.typography.labelSmall, color = Quiet)
                    }
                }
                Spacer(Modifier.height(12.dp))
                // 2x2 F2 Circular Telemetry Gauges
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TelemetryGauge(
                        label = "BAT",
                        valueText = battery.percent?.let { "$it%" } ?: "—",
                        subText = battery.condition,
                        fraction = (battery.percent ?: 0) / 100f,
                        color = Color(0xFF9BD8E5),
                        modifier = Modifier.weight(1f)
                    )
                    TelemetryGauge(
                        label = "MEM",
                        valueText = "${telemetry.ramPercent}%",
                        subText = String.format(Locale.US, "%.1f / %.1f GB", telemetry.ramUsedGb, telemetry.ramTotalGb),
                        fraction = telemetry.ramPercent / 100f,
                        color = Amber,
                        modifier = Modifier.weight(1f)
                    )
                }
                Spacer(Modifier.height(10.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TelemetryGauge(
                        label = "STR",
                        valueText = "${telemetry.storagePercent}%",
                        subText = String.format(Locale.US, "%.0f / %.0f GB", telemetry.storageUsedGb, telemetry.storageTotalGb),
                        fraction = telemetry.storagePercent / 100f,
                        color = Color(0xFF7DD3FC),
                        modifier = Modifier.weight(1f)
                    )
                    TelemetryGauge(
                        label = "CPU",
                        valueText = "${telemetry.cpuCores}c",
                        subText = telemetry.androidVersion,
                        fraction = (telemetry.cpuCores / 16f).coerceIn(0.25f, 1f),
                        color = F2Green,
                        modifier = Modifier.weight(1f)
                    )
                }
                Spacer(Modifier.height(12.dp))
                HorizontalDivider(color = Color(0xFF394550))
                Spacer(Modifier.height(9.dp))
                Text(
                    "System details",
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    color = F2Text
                )
                Spacer(Modifier.height(4.dp))
                DetailMetricRow("Device", telemetry.deviceName)
                DetailMetricRow("Uptime", telemetry.uptime)
                DetailMetricRow(
                    "Temperature",
                    battery.temperatureC?.let { String.format(Locale.US, "%.1f °C", it) } ?: "—"
                )
                DetailMetricRow("Model", model)
            }
        }
        item {
            Column(Modifier.fillMaxWidth().glass(LitEdge.Right).padding(horizontal = 14.dp)) {
                SystemRow("Battery", battery.percent?.let { "$it% · ${battery.condition}" } ?: "Unavailable")
                HorizontalDivider(color = Color(0xFF2F3A44))
                SystemRow("Gemini", if (ready) "Key saved · $model" else "Key required")
                HorizontalDivider(color = Color(0xFF2F3A44))
                SystemRow(
                    "Microphone",
                    when {
                        !micAllowed -> "Permission required"
                        offlineSpeech -> "On-device recognition"
                        systemSpeech -> "System recognition"
                        else -> "Recognition unavailable"
                    }
                )
                HorizontalDivider(color = Color(0xFF2F3A44))
                SystemRow("Voice playback", if (speechOutput) "Offline voice ready" else "Offline voice unavailable")
                HorizontalDivider(color = Color(0xFF2F3A44))
                SystemRow("Notifications", if (notifications) "Allowed" else "Disabled")
            }
        }
        item { network() }
        item {
            Column(Modifier.fillMaxWidth().glass(LitEdge.Right).padding(horizontal = 8.dp, vertical = 4.dp)) {
                SystemLink("History", openHistory)
                HorizontalDivider(color = Color(0xFF2F3A44))
                SystemLink("Reminders", openReminders)
                HorizontalDivider(color = Color(0xFF2F3A44))
                SystemLink("Settings", openSettings)
            }
        }
    }
}

@Composable
private fun TelemetryGauge(
    label: String,
    valueText: String,
    subText: String,
    fraction: Float,
    color: Color,
    modifier: Modifier = Modifier
) {
    val sweep = (fraction.coerceIn(0f, 1f) * 360f)
    Column(modifier, horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(74.dp), contentAlignment = Alignment.Center) {
            Canvas(Modifier.fillMaxSize()) {
                val strokeW = 5.dp.toPx()
                val inset = strokeW / 2f + 2.dp.toPx()
                val arcSize = Size(size.width - inset * 2f, size.height - inset * 2f)
                val topLeft = Offset(inset, inset)
                drawArc(
                    color = Color(0xFF394650),
                    startAngle = -90f,
                    sweepAngle = 360f,
                    useCenter = false,
                    topLeft = topLeft,
                    size = arcSize,
                    style = Stroke(strokeW)
                )
                if (sweep > 0.5f) {
                    drawArc(
                        color = color,
                        startAngle = -90f,
                        sweepAngle = sweep,
                        useCenter = false,
                        topLeft = topLeft,
                        size = arcSize,
                        style = Stroke(strokeW, cap = StrokeCap.Round)
                    )
                }
            }
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text(label, fontSize = 10.sp, color = F2Secondary)
                Text(
                    valueText,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.Bold,
                    color = F2Text,
                    fontFamily = FontFamily.Monospace
                )
            }
        }
        Spacer(Modifier.height(4.dp))
        Text(
            subText,
            style = MaterialTheme.typography.labelSmall,
            color = Quiet,
            textAlign = TextAlign.Center,
            maxLines = 1
        )
    }
}

@Composable
private fun DetailMetricRow(label: String, value: String) {
    Row(
        Modifier.fillMaxWidth().padding(vertical = 3.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(label, style = MaterialTheme.typography.bodySmall, color = F2Secondary)
        Text(
            value,
            style = MaterialTheme.typography.bodySmall,
            color = F2Text,
            fontFamily = FontFamily.Monospace,
            textAlign = TextAlign.End
        )
    }
}

@Composable
private fun SystemRow(label: String, value: String) {
    Row(
        Modifier.fillMaxWidth().padding(vertical = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(label, Modifier.weight(.44f), style = MaterialTheme.typography.titleSmall, color = F2Text)
        Text(value, Modifier.weight(.56f), style = MaterialTheme.typography.bodyMedium, color = Quiet)
    }
}

@Composable
private fun SystemLink(label: String, open: () -> Unit) {
    TextButton(
        onClick = open,
        modifier = Modifier.fillMaxWidth().heightIn(min = 50.dp),
        colors = ButtonDefaults.textButtonColors(contentColor = F2Text),
        contentPadding = PaddingValues(horizontal = 7.dp, vertical = 8.dp)
    ) {
        Text(label, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
        Symbol(HudIcon.Next, Quiet, Modifier.size(18.dp))
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun ActionApprovalsCard(
    enabledCategories: Set<ApprovalCategory>,
    voiceOnly: Boolean,
    onSelectCategories: (Set<ApprovalCategory>) -> Unit,
    onToggleCategory: (ApprovalCategory, Boolean) -> Unit,
    onVoiceOnlyChange: (Boolean) -> Unit
) {
    val sanitized = sanitizeAutoApproveCategories(enabledCategories)
    val allLocalCategories = CONFIGURABLE_APPROVAL_CATEGORIES.toSet()
    val askFirstSelected = sanitized.isEmpty()
    val autoSafeSelected = sanitized == AUTO_SAFE_CATEGORIES
    val allLocalSelected = sanitized == allLocalCategories

    Column(
        Modifier.fillMaxWidth().glass().padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text(
            "Action Approvals",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.SemiBold,
            color = F2Text
        )
        Text(
            "Choose which low-risk local actions can run immediately without an approval prompt.",
            style = MaterialTheme.typography.bodySmall,
            color = F2Secondary
        )
        FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(
                selected = askFirstSelected,
                onClick = { onSelectCategories(emptySet()) },
                label = { Text("Ask First (Default)") }
            )
            FilterChip(
                selected = autoSafeSelected,
                onClick = { onSelectCategories(AUTO_SAFE_CATEGORIES) },
                label = { Text("Auto-Safe") }
            )
            FilterChip(
                selected = allLocalSelected,
                onClick = { onSelectCategories(allLocalCategories) },
                label = { Text("All Local") }
            )
        }
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(
                "Ask First (Default): Confirm before changing device settings, reminders, or drafts.",
                style = MaterialTheme.typography.labelSmall,
                color = if (askFirstSelected) F2Text else Quiet
            )
            Text(
                "Auto-Safe: Auto-run flashlight, volume, brightness, DND, timers, reminders, and lists; still ask before clearing a list, messages, calls, or opening apps.",
                style = MaterialTheme.typography.labelSmall,
                color = if (autoSafeSelected) F2Text else Quiet
            )
            Text(
                "All Local: Auto-run all local actions including opening apps, Maps, and Settings; outbound messages, calls, and drafts always ask first.",
                style = MaterialTheme.typography.labelSmall,
                color = if (allLocalSelected) F2Text else Quiet
            )
        }
        HorizontalDivider(color = Color(0xFF2F3A44))
        Row(
            Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text("Voice commands only", style = MaterialTheme.typography.bodyMedium, color = F2Text)
                Text(
                    "Only auto-approve spoken voice turns; typed chat turns still ask first.",
                    style = MaterialTheme.typography.labelSmall,
                    color = Quiet
                )
            }
            Switch(checked = voiceOnly, onCheckedChange = onVoiceOnlyChange)
        }
        HorizontalDivider(color = Color(0xFF2F3A44))
        CONFIGURABLE_APPROVAL_CATEGORIES.forEach { category ->
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(category.label, style = MaterialTheme.typography.bodyMedium, color = F2Text)
                    Text(category.description, style = MaterialTheme.typography.labelSmall, color = Quiet)
                }
                Switch(
                    checked = category in sanitized,
                    onCheckedChange = { enabled -> onToggleCategory(category, enabled) }
                )
            }
        }
        HorizontalDivider(color = Color(0xFF2F3A44))
        Row(
            Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Symbol(HudIcon.Lock, Color(0xFFF3CD92), Modifier.size(14.dp))
            Text(
                "Outbound communications (SMS, WhatsApp, email, calls, share sheet) and actions after web search always require manual confirmation.",
                style = MaterialTheme.typography.labelSmall,
                color = Color(0xFFE6C896)
            )
        }
    }
}
