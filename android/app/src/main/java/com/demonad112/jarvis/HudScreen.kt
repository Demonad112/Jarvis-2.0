package com.demonad112.jarvis

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp

internal enum class HudState(val label: String) {
    Setup("Gemini setup"), Connecting("Checking Gemini"), Ready("Ready"), MicOff("Mic off"),
    MicStarting("Opening mic"), Listening("Listening"), Transcribing("Transcribing"),
    Thinking("Thinking"), Approval("Approval needed"), PlaybackStarting("Preparing audio"),
    Speaking("Speaking"), Error("Needs attention")
}

internal val glassShape = RoundedCornerShape(15.dp)

internal fun Modifier.glass() = this
    .background(
        Brush.horizontalGradient(listOf(Color(0xF019232D), Color(0xF0111A22))),
        glassShape
    )
    .border(1.dp, Rail, glassShape)

@Composable
internal fun HudHeader(system: () -> Unit, chat: () -> Unit) {
    Row(Modifier.fillMaxWidth().glass().padding(start = 13.dp, end = 4.dp, top = 2.dp, bottom = 2.dp),
        horizontalArrangement = Arrangement.spacedBy(3.dp), verticalAlignment = Alignment.CenterVertically) {
        Text("J.A.R.V.I.S", modifier = Modifier.weight(1f).semantics { heading() },
            fontSize = 13.sp, letterSpacing = .15.em, fontWeight = FontWeight.Bold)
        HeaderAction("System", HudIcon.Panels, system)
        HeaderAction("Chat", HudIcon.Chat, chat)
    }
}

@Composable
private fun HeaderAction(label: String, icon: HudIcon, click: () -> Unit) {
    TextButton(onClick = click, modifier = Modifier.heightIn(min = 48.dp).widthIn(min = 48.dp),
        colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onSurface),
        contentPadding = PaddingValues(horizontal = 7.dp, vertical = 6.dp)) {
        if (androidx.compose.ui.platform.LocalDensity.current.fontScale <= 1.3f) {
            Symbol(icon, Quiet, Modifier.size(16.dp))
            Spacer(Modifier.width(6.dp))
        }
        Text(label, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
internal fun DetailHeader(title: String, back: () -> Unit, stop: (() -> Unit)?) {
    Row(Modifier.fillMaxWidth().glass().padding(horizontal = 4.dp, vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically) {
        IconButton(onClick = back, modifier = Modifier.size(48.dp).semantics { contentDescription = "Back" }) {
            Symbol(HudIcon.Back, Ice, Modifier.size(21.dp))
        }
        Text(title, Modifier.weight(1f).padding(horizontal = 5.dp).semantics { heading() },
            style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
        if (stop != null) {
            TextButton(onClick = stop, modifier = Modifier.heightIn(min = 48.dp)) { Text("Stop") }
        }
    }
}

@Composable
internal fun HudScreen(
    state: HudState,
    connected: Boolean,
    active: Boolean,
    notice: String,
    amplitude: () -> Float,
    primary: () -> Unit,
    stop: () -> Unit,
    modifier: Modifier = Modifier
) {
    BoxWithConstraints(modifier.fillMaxWidth()) {
        val artHeight = (maxHeight * .62f).coerceIn(156.dp, (maxWidth * 1.22f).coerceAtLeast(156.dp))
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).heightIn(min = maxHeight)
                .padding(top = 5.dp, bottom = 12.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            OrbArtwork(
                Modifier.fillMaxWidth().height(artHeight),
                active = state == HudState.Listening || state == HudState.Thinking || state == HudState.Speaking
            )
            Text("JARVIS", Modifier.padding(start = 8.dp).semantics { heading() },
                style = MaterialTheme.typography.displaySmall, lineHeight = 48.sp,
                fontWeight = FontWeight.SemiBold, letterSpacing = .24.em, textAlign = TextAlign.Center)
            Spacer(Modifier.height(10.dp))
            StatePill(state)
            Spacer(Modifier.height(9.dp))
            Box(Modifier.fillMaxWidth().padding(horizontal = 4.dp).height(29.dp)
                .voiceTrace { if (state == HudState.Listening) amplitude() else 0f })
            Spacer(Modifier.weight(1f))
            Spacer(Modifier.height(10.dp))
            if (notice.isNotBlank()) {
                StatusNotice(notice, state == HudState.Error)
                Spacer(Modifier.height(9.dp))
            }
            if (active) {
                OutlinedButton(onClick = stop, modifier = Modifier.heightIn(min = 50.dp).widthIn(min = 164.dp),
                    border = ButtonDefaults.outlinedButtonBorder(enabled = true).copy(
                        brush = androidx.compose.ui.graphics.SolidColor(Amber.copy(alpha = .7f))),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = Amber, containerColor = Color(0xFF282119))) {
                    Symbol(HudIcon.Stop, Amber, Modifier.size(16.dp))
                    Spacer(Modifier.width(9.dp))
                    Text("Stop")
                }
            } else {
                Button(onClick = primary, enabled = state != HudState.Connecting,
                    modifier = Modifier.heightIn(min = 50.dp).widthIn(min = 176.dp)) {
                    Symbol(if (connected) HudIcon.Mic else HudIcon.Link,
                        MaterialTheme.colorScheme.onPrimary, Modifier.size(17.dp))
                    Spacer(Modifier.width(8.dp))
                    Text(if (!connected) "Connect Gemini" else "Start voice")
                }
            }
            Spacer(Modifier.height(12.dp))
            HorizontalDivider(Modifier.fillMaxWidth(), color = Rail)
            Spacer(Modifier.height(10.dp))
            val statusNote = when {
                state == HudState.Listening -> "Microphone active"
                state == HudState.Thinking -> "Waiting for Gemini"
                state == HudState.Speaking -> "Playing reply"
                !connected -> "Personal Gemini key required"
                else -> "Tap to speak. Replies appear in Chat."
            }
            Text(statusNote, color = Quiet, style = MaterialTheme.typography.bodySmall,
                textAlign = TextAlign.Center, modifier = Modifier.padding(horizontal = 4.dp))
        }
    }
}

@Composable
internal fun StatePill(state: HudState) {
    val tint = when (state) {
        HudState.Listening, HudState.Approval, HudState.MicStarting -> Amber
        HudState.Error -> MaterialTheme.colorScheme.error
        HudState.Ready -> Color(0xFF9EDFCB)
        HudState.MicOff, HudState.Setup -> Quiet
        else -> Ice
    }
    val fill = if (state == HudState.Listening || state == HudState.Approval) Color(0xFF2D2418)
        else Color(0xFF121D25)
    val shape = RoundedCornerShape(50)
    Row(Modifier.background(fill, shape).border(1.dp, tint.copy(alpha = .48f), shape)
        .semantics(mergeDescendants = true) { liveRegion = LiveRegionMode.Polite }
        .padding(horizontal = 13.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Canvas(Modifier.size(6.dp)) { drawCircle(tint) }
        Spacer(Modifier.width(7.dp))
        Text(state.label.uppercase(), style = MaterialTheme.typography.labelMedium,
            color = tint, letterSpacing = .095.em, fontWeight = FontWeight.Bold)
    }
}

@Composable
internal fun StatusNotice(text: String, error: Boolean) {
    Text(text, Modifier.fillMaxWidth().padding(top = 8.dp, start = 4.dp, end = 4.dp)
        .semantics { liveRegion = LiveRegionMode.Polite },
        color = if (error) MaterialTheme.colorScheme.error else Quiet,
        style = MaterialTheme.typography.bodyMedium)
}

internal enum class HudIcon { Panels, Chat, Back, Mic, Send, Stop, Link, Next }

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
            points.forEachIndexed { i, (x, y) -> if (i == 0) path.moveTo(x * unit, y * unit)
                else path.lineTo(x * unit, y * unit) }
            drawPath(path, tint, style = Stroke(width, cap = StrokeCap.Round, join = StrokeJoin.Round))
        }
        when (icon) {
            HudIcon.Panels -> {
                drawRoundRect(tint, pt(2f, 4f), Size(20 * unit, 16 * unit), CornerRadius(2.5f * unit),
                    style = Stroke(width))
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
                drawRoundRect(tint, pt(9f, 2f), Size(6 * unit, 12 * unit), CornerRadius(3f * unit),
                    style = Stroke(width))
                drawArc(tint, 0f, 180f, false, pt(6f, 4f), Size(12 * unit, 15 * unit),
                    style = Stroke(width, cap = StrokeCap.Round))
                line(12f, 19f, 12f, 22f)
                line(9f, 22f, 15f, 22f)
            }
            HudIcon.Send -> {
                outline(3f to 4f, 21f to 12f, 3f to 20f, 7f to 12f, 3f to 4f)
                line(7f, 12f, 20f, 12f)
            }
            HudIcon.Stop -> drawRoundRect(tint, pt(5f, 5f), Size(14 * unit, 14 * unit),
                CornerRadius(2f * unit))
            HudIcon.Link -> {
                outline(9f to 7f, 12f to 4f, 17f to 4f, 20f to 7f, 20f to 11f, 16f to 15f)
                outline(15f to 17f, 12f to 20f, 7f to 20f, 4f to 17f, 4f to 13f, 8f to 9f)
                line(9f, 15f, 15f, 9f)
            }
        }
    }
}
