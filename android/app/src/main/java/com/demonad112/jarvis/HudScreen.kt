package com.demonad112.jarvis

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp

internal enum class HudState(val label: String) {
    Setup("Gemini setup"), Connecting("Checking Gemini"), Ready("Ready"), MicOff("Mic off"),
    MicStarting("Opening mic"), Listening("Listening"), Transcribing("Transcribing"),
    Thinking("Thinking"), Writing("Writing"), Approval("Approval needed"), Acting("Running an action"),
    Interrupted("Interrupted"), PlaybackStarting("Preparing audio"),
    Speaking("Speaking"), Error("Needs attention")
}

internal enum class LitEdge { None, Left, Right }

internal val glassShape = RoundedCornerShape(13.dp)

// C3 Core Reflection smoked-titanium glass surface from JARVIS-F2-Walkthrough.html
internal fun Modifier.glass(litEdge: LitEdge = LitEdge.None) = this
    .clip(glassShape)
    .background(
        Brush.linearGradient(
            0f to Color(0xF7151B22),
            0.58f to Color(0xF211171C),
            1f to Color(0xF911161C)
        ),
        glassShape
    )
    .border(1.dp, Rail, glassShape)
    .drawWithContent {
        drawContent()
        // Subtle warm top rim highlight (#686962)
        drawLine(
            Color(0x66686962),
            Offset(12.dp.toPx(), 0.5.dp.toPx()),
            Offset(size.width - 12.dp.toPx(), 0.5.dp.toPx()),
            strokeWidth = 1.dp.toPx()
        )
        // C3 Core Reflection gold edge sheen when requested
        if (litEdge != LitEdge.None && size.height > 40f) {
            val edgeX = if (litEdge == LitEdge.Right) size.width - 0.8.dp.toPx() else 0.8.dp.toPx()
            val coreY = size.height * 0.40f
            val sheenHalf = 48.dp.toPx().coerceAtMost(size.height * 0.42f)
            drawLine(
                Brush.verticalGradient(
                    0f to Color.Transparent,
                    0.21f to Color(0x44B78B48),
                    0.49f to Color(0xFFFFE9BC),
                    0.77f to Color(0x44B78B48),
                    1f to Color.Transparent,
                    startY = coreY - sheenHalf,
                    endY = coreY + sheenHalf
                ),
                Offset(edgeX, coreY - sheenHalf),
                Offset(edgeX, coreY + sheenHalf),
                strokeWidth = 1.2.dp.toPx()
            )
            drawCircle(
                Brush.radialGradient(
                    0f to Color(0x52EDB259),
                    0.35f to Color(0x28DA9B39),
                    0.70f to Color(0x10AA7135),
                    1f to Color.Transparent,
                    center = Offset(edgeX, coreY),
                    radius = 56.dp.toPx()
                ),
                radius = 56.dp.toPx(),
                center = Offset(edgeX, coreY)
            )
        }
    }

@Composable
internal fun HudHeader(connected: Boolean, system: () -> Unit, chat: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().glass().padding(start = 13.dp, end = 4.dp, top = 2.dp, bottom = 2.dp),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Row(
            Modifier.weight(1f),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(
                "J.A.R.V.I.S",
                modifier = Modifier.semantics { heading() },
                fontSize = 13.sp,
                letterSpacing = .14.em,
                fontWeight = FontWeight.Bold,
                color = Color(0xFFE8F2F7)
            )
            if (LocalDensity.current.fontScale <= 1.25f) {
                val dotColor = if (connected) F2Green else Amber
                val pillFill = if (connected) Color(0xFF15312B) else Color(0xFF2B251C)
                val pillBorder = if (connected) Color(0xFF31594E) else Color(0xFF6B573A)
                val pillInk = if (connected) Color(0xFFA4E5CB) else Color(0xFFF7DBA8)
                Row(
                    Modifier
                        .background(pillFill, RoundedCornerShape(20.dp))
                        .border(1.dp, pillBorder, RoundedCornerShape(20.dp))
                        .padding(horizontal = 7.dp, vertical = 3.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Canvas(Modifier.size(5.dp)) { drawCircle(dotColor) }
                    Text(
                        if (connected) "Online" else "Setup",
                        fontSize = 10.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = pillInk
                    )
                }
            }
        }
        HeaderAction("System", HudIcon.Panels, system)
        HeaderAction("Chat", HudIcon.Chat, chat)
    }
}

@Composable
private fun HeaderAction(label: String, icon: HudIcon, click: () -> Unit) {
    TextButton(
        onClick = click,
        modifier = Modifier.heightIn(min = 48.dp).widthIn(min = 48.dp),
        colors = ButtonDefaults.textButtonColors(contentColor = F2Text),
        contentPadding = PaddingValues(horizontal = 7.dp, vertical = 6.dp)
    ) {
        if (LocalDensity.current.fontScale <= 1.3f) {
            Symbol(icon, F2Secondary, Modifier.size(15.dp))
            Spacer(Modifier.width(5.dp))
        }
        Text(label, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
internal fun DetailHeader(title: String, back: () -> Unit, stop: (() -> Unit)?) {
    Row(
        Modifier.fillMaxWidth().glass().padding(horizontal = 4.dp, vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        IconButton(onClick = back, modifier = Modifier.size(48.dp).semantics { contentDescription = "Back" }) {
            Symbol(HudIcon.Back, Ice, Modifier.size(21.dp))
        }
        Text(
            title,
            Modifier.weight(1f).padding(horizontal = 5.dp).semantics { heading() },
            style = MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.SemiBold,
            color = F2Text
        )
        if (stop != null) {
            TextButton(
                onClick = stop,
                modifier = Modifier.heightIn(min = 48.dp),
                colors = ButtonDefaults.textButtonColors(contentColor = Amber)
            ) { Text("Stop", fontWeight = FontWeight.SemiBold) }
        }
    }
}

@Composable
internal fun HudScreen(
    state: HudState,
    connected: Boolean,
    active: Boolean,
    notice: String,
    motion: VoiceMotion,
    amplitude: () -> Float,
    primary: () -> Unit,
    stop: () -> Unit,
    localAction: (String) -> Unit,
    asked: String?,
    reply: Draft?,
    speak: (Draft) -> Unit,
    modifier: Modifier = Modifier
) {
    val orbMode = state.toOrbMode()
    BoxWithConstraints(modifier.fillMaxWidth()) {
        // The request and its reply need room, and Stop has to stay in view below them.
        val artHeight = (maxHeight * if (asked == null) .56f else .32f).coerceIn(170.dp, (maxWidth * 1.18f).coerceAtLeast(170.dp))
        Column(
            Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .heightIn(min = maxHeight)
                .padding(top = 4.dp, bottom = 10.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            OrbArtwork(
                modifier = Modifier.fillMaxWidth().height(artHeight),
                mode = orbMode,
                motion = motion,
                amplitude = amplitude
            )
            Text(
                "JARVIS",
                Modifier.padding(start = 8.dp).semantics { heading() },
                style = MaterialTheme.typography.displaySmall,
                lineHeight = 46.sp,
                fontWeight = FontWeight.SemiBold,
                letterSpacing = .245.em,
                color = F2Text,
                textAlign = TextAlign.Center
            )
            Spacer(Modifier.height(10.dp))
            StatePill(
                state = state,
                onClick = when {
                    active -> stop
                    connected && state != HudState.Connecting -> primary
                    else -> null
                }
            )
            Spacer(Modifier.height(8.dp))
            Box(
                Modifier
                    .fillMaxWidth()
                    .widthIn(max = 400.dp)
                    .padding(horizontal = 4.dp)
                    .height(34.dp)
                    .voiceTrace(orbMode, motion) {
                        when (state) {
                            HudState.Listening -> amplitude().coerceAtLeast(0.28f)
                            HudState.Speaking -> resolveLiveAmplitude(amplitude(), 0.72f)
                            else -> 0f
                        }
                    }
            )
            if (asked != null) {
                Spacer(Modifier.height(8.dp))
                LastRequest(asked, reply, canSpeak = !active, speak)
            }
            Spacer(Modifier.weight(1f))
            Spacer(Modifier.height(10.dp))
            // What an action gave back is often the reply as well.
            if (notice.isNotBlank() && notice != reply?.text) {
                StatusNotice(notice, state == HudState.Error || state == HudState.Interrupted)
                Spacer(Modifier.height(9.dp))
            }
            if (active) {
                OutlinedButton(
                    onClick = stop,
                    modifier = Modifier.heightIn(min = 50.dp).widthIn(min = 172.dp),
                    shape = RoundedCornerShape(10.dp),
                    border = ButtonDefaults.outlinedButtonBorder(enabled = true).copy(
                        brush = SolidColor(Amber.copy(alpha = .75f))
                    ),
                    colors = ButtonDefaults.outlinedButtonColors(
                        contentColor = Color(0xFFF7DBA8),
                        containerColor = Color(0xFF2B251C)
                    )
                ) {
                    Symbol(HudIcon.Stop, Amber, Modifier.size(16.dp))
                    Spacer(Modifier.width(9.dp))
                    Text("Stop", fontWeight = FontWeight.SemiBold)
                }
            } else {
                Button(
                    onClick = primary,
                    enabled = state != HudState.Connecting,
                    modifier = Modifier.heightIn(min = 50.dp).widthIn(min = 184.dp),
                    shape = RoundedCornerShape(10.dp),
                    colors = if (connected) {
                        ButtonDefaults.buttonColors(containerColor = Amber, contentColor = Color(0xFF1B150C))
                    } else {
                        ButtonDefaults.buttonColors(containerColor = Ice, contentColor = Color(0xFF0B2430))
                    }
                ) {
                    Symbol(
                        if (connected) HudIcon.Mic else HudIcon.Link,
                        if (connected) Color(0xFF1B150C) else Color(0xFF0B2430),
                        Modifier.size(17.dp)
                    )
                    Spacer(Modifier.width(8.dp))
                    Text(if (!connected) "Connect Gemini" else "Start voice", fontWeight = FontWeight.SemiBold)
                }
                if (!connected) LocalActions(localAction)
            }
            Spacer(Modifier.height(12.dp))
            HorizontalDivider(Modifier.fillMaxWidth(), color = Color(0xFF31404B))
            Spacer(Modifier.height(8.dp))
            val dotColor = when {
                orbMode == OrbMode.Muted -> F2Rose
                connected -> F2Green
                else -> Amber
            }
            val statusNote = when {
                state == HudState.Listening -> "Voice capture active · tap Stop to cancel"
                state == HudState.Thinking -> "Thinking · waiting for Gemini"
                state == HudState.Writing -> "Writing · tap Stop to interrupt"
                state == HudState.Acting -> "Running an action"
                state == HudState.Speaking -> "Speaking · tap Stop to interrupt"
                !connected -> "Personal Gemini key required"
                else -> "Voice activation ready · replies saved in Chat"
            }
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.Center,
                modifier = Modifier.padding(horizontal = 4.dp)
            ) {
                Canvas(Modifier.size(6.dp)) { drawCircle(dotColor) }
                Spacer(Modifier.width(6.dp))
                Text(
                    statusNote,
                    color = Quiet,
                    style = MaterialTheme.typography.bodySmall,
                    textAlign = TextAlign.Center
                )
            }
        }
    }
}

/** The last request and its reply, also while it is being written. Older ones are in Chat. */
@Composable
private fun LastRequest(asked: String, reply: Draft?, canSpeak: Boolean, speak: (Draft) -> Unit) {
    val scroll = key(reply?.turnId) { rememberScrollState() }
    // Follows a text that is being written. A reply that came at once is read from its start.
    val cameAtOnce = remember(reply?.turnId) { reply?.local == true || reply?.savedAs != null }
    LaunchedEffect(scroll, scroll.maxValue) {
        if (!cameAtOnce) scroll.scrollTo(scroll.maxValue)
    }
    Column(
        Modifier.fillMaxWidth().glass().padding(horizontal = 13.dp, vertical = 9.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp)
    ) {
        Text(
            asked,
            style = MaterialTheme.typography.bodySmall,
            color = Quiet,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis
        )
        if (reply != null) {
            Text(
                reply.text,
                Modifier.fillMaxWidth().heightIn(max = 150.dp).verticalScroll(scroll),
                style = MaterialTheme.typography.bodyMedium,
                color = F2Text
            )
            ReplyNote(reply)
            if (reply.savedAs != null) {
                TextButton(
                    onClick = { speak(reply) },
                    enabled = canSpeak,
                    modifier = Modifier.heightIn(min = 48.dp),
                    contentPadding = PaddingValues(horizontal = 6.dp)
                ) { Text("Read aloud", color = Ice) }
            }
        }
    }
}

/** Tells a reply that is not finished from one that is. */
@Composable
internal fun ReplyNote(reply: Draft) {
    if (reply.savedAs != null) return
    Text(
        if (reply.interrupted) "Interrupted. This reply is incomplete and is not saved." else "Writing…",
        style = MaterialTheme.typography.labelMedium,
        color = if (reply.interrupted) Amber else Quiet
    )
}

/** Requests the phone answers without Gemini. Each must be one that [InstantCommands] knows. */
internal val LOCAL_ACTIONS = listOf("Battery level", "What time is it", "Brief me", "Set a 5 minute timer")

@Composable
private fun LocalActions(send: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        TextButton(onClick = { open = true }, modifier = Modifier.heightIn(min = 48.dp)) {
            Text("Local actions", color = Ice)
        }
        DropdownMenu(open, { open = false }) {
            LOCAL_ACTIONS.forEach { request ->
                DropdownMenuItem(text = { Text(request) }, onClick = {
                    open = false
                    send(request)
                })
            }
        }
    }
}

@Composable
internal fun StatePill(state: HudState, onClick: (() -> Unit)? = null) {
    // Exact F2 voice-stack color themes
    val (accent, ink, fill) = when (state) {
        HudState.Listening, HudState.Approval, HudState.MicStarting, HudState.Interrupted ->
            Triple(Amber, Color(0xFFF7DBA8), Color(0xFF2B251C))
        HudState.Thinking, HudState.Writing, HudState.Acting, HudState.Connecting, HudState.Transcribing ->
            Triple(Color(0xFFBECEDC), Color(0xFFE3EAF0), Color(0xFF252D36))
        HudState.Speaking, HudState.PlaybackStarting ->
            Triple(Color(0xFF83CFE9), Color(0xFFC9EFF8), Color(0xFF172D39))
        HudState.MicOff, HudState.Error ->
            Triple(Color(0xFFD88B94), Color(0xFFFFC3C9), Color(0xFF302124))
        HudState.Ready ->
            Triple(F2Green, Color(0xFFBDE7D8), Color(0xFF15312B))
        HudState.Setup ->
            Triple(Quiet, F2Secondary, Color(0xFF18222B))
    }
    val shape = RoundedCornerShape(20.dp)
    val baseMod = Modifier
        .clip(shape)
        .background(fill, shape)
        .border(1.dp, accent.copy(alpha = .59f), shape)
        .let { if (onClick != null) it.clickable(onClick = onClick) else it }
        .semantics(mergeDescendants = true) { liveRegion = LiveRegionMode.Polite }
        .padding(horizontal = 13.dp, vertical = 7.dp)

    Row(baseMod, verticalAlignment = Alignment.CenterVertically) {
        if (state == HudState.MicOff) {
            Symbol(HudIcon.Mic, accent, Modifier.size(12.dp))
        } else {
            Canvas(Modifier.size(6.dp)) { drawCircle(accent) }
        }
        Spacer(Modifier.width(7.dp))
        Text(
            state.label.uppercase(),
            style = MaterialTheme.typography.labelMedium,
            color = ink,
            letterSpacing = .06.em,
            fontWeight = FontWeight.Bold
        )
    }
}

@Composable
internal fun F2ApprovalCard(
    title: String,
    detail: String,
    onApprove: () -> Unit,
    onDecline: () -> Unit,
    onStopTurn: () -> Unit,
    modifier: Modifier = Modifier
) {
    val shape = RoundedCornerShape(10.dp)
    Column(
        modifier
            .fillMaxWidth()
            .background(Color(0xFA2C261E), shape)
            .border(1.dp, Color(0xFF816C4F), shape)
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Symbol(HudIcon.Lock, Color(0xFFF3CD92), Modifier.size(14.dp))
            Text(
                "Approval needed",
                style = MaterialTheme.typography.labelMedium,
                color = Color(0xFFF3CD92),
                fontWeight = FontWeight.Bold
            )
        }
        Text(
            title,
            style = MaterialTheme.typography.titleMedium,
            color = F2Text,
            fontWeight = FontWeight.SemiBold
        )
        Text(
            detail,
            style = MaterialTheme.typography.bodyMedium,
            color = Color(0xFFE5D6BD)
        )
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.End,
            verticalAlignment = Alignment.CenterVertically
        ) {
            TextButton(
                onClick = onStopTurn,
                colors = ButtonDefaults.textButtonColors(contentColor = Quiet)
            ) { Text("Stop turn") }
            TextButton(
                onClick = onDecline,
                colors = ButtonDefaults.textButtonColors(contentColor = F2Secondary)
            ) { Text("Decline") }
            Spacer(Modifier.width(4.dp))
            Button(
                onClick = onApprove,
                shape = RoundedCornerShape(7.dp),
                colors = ButtonDefaults.buttonColors(containerColor = Amber, contentColor = Color(0xFF1B150C))
            ) { Text("Approve", fontWeight = FontWeight.SemiBold) }
        }
    }
}

@Composable
internal fun StatusNotice(text: String, error: Boolean) {
    Text(
        text,
        Modifier.fillMaxWidth().padding(top = 8.dp, start = 4.dp, end = 4.dp)
            .semantics { liveRegion = LiveRegionMode.Polite },
        color = if (error) F2Rose else Quiet,
        style = MaterialTheme.typography.bodyMedium
    )
}

internal enum class HudIcon { Panels, Chat, Back, Mic, Send, Stop, Link, Next, Lock }

@Composable
internal fun Symbol(icon: HudIcon, tint: Color, modifier: Modifier) {
    Canvas(modifier) {
        val unit = size.minDimension / 24f
        val width = 1.65f * unit
        fun pt(x: Float, y: Float) = Offset(x * unit, y * unit)
        fun line(x: Float, y: Float, toX: Float, toY: Float) {
            drawLine(tint, pt(x, y), pt(toX, toY), width, StrokeCap.Round)
        }
        fun outline(vararg points: Pair<Float, Float>) {
            val path = Path()
            points.forEachIndexed { i, (x, y) ->
                if (i == 0) path.moveTo(x * unit, y * unit)
                else path.lineTo(x * unit, y * unit)
            }
            drawPath(path, tint, style = Stroke(width, cap = StrokeCap.Round, join = StrokeJoin.Round))
        }
        when (icon) {
            HudIcon.Panels -> {
                drawRoundRect(
                    tint, pt(2f, 4f), Size(20 * unit, 16 * unit), CornerRadius(2.5f * unit),
                    style = Stroke(width)
                )
                line(8f, 4f, 8f, 20f)
                line(16f, 4f, 16f, 20f)
            }
            HudIcon.Chat -> {
                outline(3f to 17f, 3f to 5f, 21f to 5f, 21f to 17f, 9f to 17f, 3f to 21f, 3f to 17f)
                line(7f, 9f, 17f, 9f)
                line(7f, 13f, 14f, 13f)
            }
            HudIcon.Back -> {
                outline(11f to 5f, 4f to 12f, 11f to 19f)
                line(5f, 12f, 20f, 12f)
            }
            HudIcon.Next -> outline(9f to 5f, 16f to 12f, 9f to 19f)
            HudIcon.Mic -> {
                drawRoundRect(
                    tint, pt(9f, 2f), Size(6 * unit, 12 * unit), CornerRadius(3f * unit),
                    style = Stroke(width)
                )
                drawArc(
                    tint, 0f, 180f, false, pt(6f, 4f), Size(12 * unit, 15 * unit),
                    style = Stroke(width, cap = StrokeCap.Round)
                )
                line(12f, 19f, 12f, 22f)
                line(9f, 22f, 15f, 22f)
            }
            HudIcon.Send -> {
                outline(3f to 4f, 21f to 12f, 3f to 20f, 7f to 12f, 3f to 4f)
                line(7f, 12f, 20f, 12f)
            }
            HudIcon.Stop -> drawRoundRect(
                tint, pt(5f, 5f), Size(14 * unit, 14 * unit),
                CornerRadius(2f * unit)
            )
            HudIcon.Link -> {
                outline(9f to 7f, 12f to 4f, 17f to 4f, 20f to 7f, 20f to 11f, 16f to 15f)
                outline(15f to 17f, 12f to 20f, 7f to 20f, 4f to 17f, 4f to 13f, 8f to 9f)
                line(9f, 15f, 15f, 9f)
            }
            HudIcon.Lock -> {
                drawRoundRect(
                    tint, pt(5f, 10f), Size(14 * unit, 11 * unit), CornerRadius(2f * unit),
                    style = Stroke(width)
                )
                drawArc(
                    tint, 180f, 180f, false, pt(8f, 3f), Size(8 * unit, 10 * unit),
                    style = Stroke(width, cap = StrokeCap.Round)
                )
                line(8f, 8f, 8f, 10f)
                line(16f, 8f, 16f, 10f)
            }
        }
    }
}
