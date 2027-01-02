package com.demonad112.jarvis

import android.provider.Settings
import androidx.compose.foundation.layout.Box
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.random.Random

// Approved F2 Design Tokens (from JARVIS-F2-Walkthrough.html)
internal val Graphite = Color(0xFF0A151B)
internal val F2StarfieldBg = Color(0xFF050A0D)
internal val F2GridBg = Color(0xFF0B1016)
internal val F2Text = Color(0xFFF1F5F9)
internal val F2Secondary = Color(0xFFB7C4D0)
internal val Quiet = Color(0xFF98A9BA)
internal val Rail = Color(0xFF343E48)
internal val F2Line = Color(0xFF36424E)
internal val F2Focus = Color(0xFFA3E0EF)
internal val Amber = Color(0xFFEAB36B)
internal val Ice = Color(0xFF9CDEEC)
internal val F2Green = Color(0xFF78D9B5)
internal val F2Rose = Color(0xFFF4A5AD)

private val OrbPri = Color(0xFF86C8DC)
private val OrbWire = Color(0xFFD4EAF3)
private val OrbWhite = Color(0xFFEDF7FC)
private val OrbSpeakingWhite = Color(0xFFC0ECFB)
private val OrbMuted = Color(0xFFD2949C)
private val OrbBorder = Color(0xFF27343F)
private val OrbPaper = Color(0xFFFFFDF8)

internal enum class HudBackground(val id: String, val label: String) {
    Titanium("titanium", "Cold Titanium"),
    Starfield("starfield", "Deep Starfield"),
    Grid("grid", "Graphite Grid");

    companion object {
        fun fromId(id: String?): HudBackground = entries.firstOrNull { it.id == id } ?: Titanium
    }
}

internal enum class VoiceMotion(val id: String, val label: String) {
    Calm("calm", "Restrained"),
    Expressive("expressive", "Expressive");

    companion object {
        fun fromId(id: String?): VoiceMotion = entries.firstOrNull { it.id == id } ?: Calm
    }
}

internal enum class ApprovalPlacement(val id: String, val label: String) {
    Center("center", "Center prompt"),
    Inline("inline", "Inline in chat");

    companion object {
        fun fromId(id: String?): ApprovalPlacement = entries.firstOrNull { it.id == id } ?: Center
    }
}

internal enum class OrbMode { Listening, Thinking, Speaking, Muted }

internal fun HudState.toOrbMode(): OrbMode = when (this) {
    HudState.Listening, HudState.Ready, HudState.MicStarting, HudState.Approval, HudState.Interrupted -> OrbMode.Listening
    HudState.Thinking, HudState.Writing, HudState.Acting, HudState.Connecting, HudState.Transcribing -> OrbMode.Thinking
    HudState.Speaking, HudState.PlaybackStarting -> OrbMode.Speaking
    HudState.MicOff, HudState.Setup, HudState.Error -> OrbMode.Muted
}

private data class StarPoint(val xFrac: Float, val yFrac: Float, val color: Color, val radiusDp: Float, val haloDp: Float = 0f)

private val StarfieldPoints = listOf(
    StarPoint(.06f, .02f, Color(0x59AFC8D7), 1.2f),
    StarPoint(.29f, .23f, Color(0x9EB3D9ED), 1.6f),
    StarPoint(.31f, .16f, Color(0x77C7E0EB), 1.2f),
    StarPoint(.37f, .20f, Color(0x55A6CFDA), 1.2f),
    StarPoint(.40f, .15f, Color(0xA3E2F2F8), 1.4f),
    StarPoint(.44f, .23f, Color(0x5E8DB7C3), 1.3f),
    StarPoint(.49f, .14f, Color(0x4AA1C6DF), 1.0f),
    StarPoint(.57f, .09f, Color(0x4C83A5BE), 1.0f),
    StarPoint(.58f, .17f, Color(0xBCD2E8FB), 1.1f, 3.8f),
    StarPoint(.62f, .22f, Color(0x74BEF0FA), 1.4f),
    StarPoint(.66f, .16f, Color(0x738BAFC2), 1.4f),
    StarPoint(.71f, .15f, Color(0xD0E0F1FA), 1.4f),
    StarPoint(.72f, .27f, Color(0xA6D3E7F4), 1.6f),
    StarPoint(.27f, .48f, Color(0x4CB9C8ED), 1.1f),
    StarPoint(.33f, .40f, Color(0x539BACD4), 1.0f),
    StarPoint(.69f, .50f, Color(0x6BA6D4DF), 1.2f),
    StarPoint(.28f, .66f, Color(0x9EB6D2E6), 1.4f),
    StarPoint(.33f, .69f, Color(0x6689B1CB), 1.3f),
    StarPoint(.71f, .67f, Color(0x73A0BAC9), 1.4f),
    StarPoint(.67f, .73f, Color(0xA1CCE9FA), 1.4f),
    StarPoint(.31f, .78f, Color(0xC7B1D6EF), 1.1f, 3.2f),
    StarPoint(.36f, .79f, Color(0x9ED2DCE9), 1.4f),
    StarPoint(.28f, .88f, Color(0x8CA7C6D1), 1.4f),
    StarPoint(.32f, .95f, Color(0x9C99BCCC), 1.5f),
    StarPoint(.65f, .82f, Color(0xB0D4ECF5), 1.1f, 3.4f),
    StarPoint(.70f, .91f, Color(0x9CD2E0E8), 1.4f),
    StarPoint(.60f, .95f, Color(0x84A1C9D7), 1.4f),
    StarPoint(.74f, .86f, Color(0x66A6BFDB), 1.2f)
)

internal fun Modifier.f2Background(background: HudBackground, showAtmosphere: Boolean) = drawWithCache {
    val w = size.width.coerceAtLeast(1f)
    val h = size.height.coerceAtLeast(1f)

    // Cold Titanium (5B) layers
    val titaniumBase = Brush.horizontalGradient(
        0f to Color(0xFF09151B),
        .49f to Color(0xFF12242D),
        1f to Color(0xFF09151B),
        endX = w
    )
    val titaniumCenter = Brush.radialGradient(
        0f to Color(0xAB294858),
        .58f to Color(0x8C27414C),
        1f to Color.Transparent,
        center = Offset(w * .5f, h * .43f),
        radius = (h * .48f).coerceAtLeast(1f)
    )
    val titaniumTop = Brush.radialGradient(
        0f to Color(0xAA86B6CD),
        .33f to Color(0x68527E94),
        1f to Color.Transparent,
        center = Offset(w * .5f, 0f),
        radius = (h * .36f).coerceAtLeast(1f)
    )
    val titaniumWarm = Brush.radialGradient(
        0f to Color(0x45977957),
        1f to Color.Transparent,
        center = Offset(w * .5f, h * .44f),
        radius = (w * .55f).coerceAtLeast(1f)
    )
    val grain = Random(21)
    val spacing = 2.6.dp.toPx()
    val brushLines = if (background == HudBackground.Titanium && showAtmosphere) {
        List((w / spacing).toInt()) { i ->
            val x = (i + grain.nextFloat()) * spacing
            val bright = grain.nextBoolean()
            Triple(x, bright, if (bright) .025f + grain.nextFloat() * .07f else .05f + grain.nextFloat() * .16f)
        }
    } else emptyList()
    val bottomFade = Brush.verticalGradient(
        listOf(Color.Transparent, Graphite.copy(alpha = .78f)),
        startY = h * .58f,
        endY = h
    )

    // Deep Starfield layers
    val starGlow = Brush.radialGradient(
        0f to Color(0xFF142C38),
        .64f to Color(0xFF09161E),
        1f to Color.Transparent,
        center = Offset(w * .5f, h * .43f),
        radius = (h * .46f).coerceAtLeast(1f)
    )

    // Graphite Grid layers
    val gridGlow = Brush.radialGradient(
        0f to Color(0xFF25404B),
        .49f to Color(0xFF15232C),
        1f to F2GridBg,
        center = Offset(w * .5f, h * .42f),
        radius = (h * .52f).coerceAtLeast(1f)
    )
    val gridStep = 40.dp.toPx()

    onDrawBehind {
        when (background) {
            HudBackground.Titanium -> {
                drawRect(Graphite)
                drawRect(titaniumBase)
                if (showAtmosphere) {
                    drawRect(titaniumCenter)
                    drawRect(titaniumTop)
                    drawRect(titaniumWarm)
                    val strokeW = .65.dp.toPx()
                    brushLines.forEach { (x, bright, alpha) ->
                        val c = if (bright) Color(0xFFC5E4EF).copy(alpha = alpha) else Color(0xFF030D18).copy(alpha = alpha)
                        drawLine(c, Offset(x, 0f), Offset(x, h), strokeW)
                    }
                    drawRect(bottomFade)
                }
            }
            HudBackground.Starfield -> {
                drawRect(F2StarfieldBg)
                drawRect(starGlow)
                if (showAtmosphere) {
                    StarfieldPoints.forEach { star ->
                        val pos = Offset(star.xFrac * w, star.yFrac * h)
                        if (star.haloDp > 0f) {
                            val hr = star.haloDp.dp.toPx()
                            drawCircle(
                                Brush.radialGradient(
                                    0f to star.color.copy(alpha = .45f),
                                    1f to Color.Transparent,
                                    center = pos,
                                    radius = hr
                                ),
                                radius = hr,
                                center = pos
                            )
                        }
                        drawCircle(star.color, star.radiusDp.dp.toPx(), pos)
                    }
                }
            }
            HudBackground.Grid -> {
                drawRect(F2GridBg)
                drawRect(gridGlow)
                if (showAtmosphere) {
                    val lineColor = Color(0x1C9AB1C0)
                    val strokeW = 1.dp.toPx()
                    var x = (w / 2f) % gridStep
                    while (x < w) {
                        drawLine(lineColor, Offset(x, 0f), Offset(x, h), strokeW)
                        x += gridStep
                    }
                    var y = 0f
                    while (y < h) {
                        drawLine(lineColor, Offset(0f, y), Offset(w, y), strokeW)
                        y += gridStep
                    }
                }
            }
        }
    }
}

private data class Vec3(val x: Float, val y: Float, val z: Float)
private data class Edge(val a: Int, val b: Int)
private data class GeodesicMesh(val pts: List<Vec3>, val edges: List<Edge>)

// Exact icosahedron barycentric geodesic subdivision from JARVIS-F2-Walkthrough.html
private fun buildGeodesic(n: Int): GeodesicMesh {
    val g = (1f + sqrt(5f)) / 2f
    val v = arrayOf(
        Vec3(-1f, g, 0f), Vec3(1f, g, 0f), Vec3(-1f, -g, 0f), Vec3(1f, -g, 0f),
        Vec3(0f, -1f, g), Vec3(0f, 1f, g), Vec3(0f, -1f, -g), Vec3(0f, 1f, -g),
        Vec3(g, 0f, -1f), Vec3(g, 0f, 1f), Vec3(-g, 0f, -1f), Vec3(-g, 0f, 1f)
    )
    val faces = arrayOf(
        intArrayOf(0, 11, 5), intArrayOf(0, 5, 1), intArrayOf(0, 1, 7), intArrayOf(0, 7, 10),
        intArrayOf(0, 10, 11), intArrayOf(1, 5, 9), intArrayOf(5, 11, 4), intArrayOf(11, 10, 2),
        intArrayOf(10, 7, 6), intArrayOf(7, 1, 8), intArrayOf(3, 9, 4), intArrayOf(3, 4, 2),
        intArrayOf(3, 2, 6), intArrayOf(3, 6, 8), intArrayOf(3, 8, 9), intArrayOf(4, 9, 5),
        intArrayOf(2, 4, 11), intArrayOf(6, 2, 10), intArrayOf(8, 6, 7), intArrayOf(9, 8, 1)
    )
    val pts = mutableListOf<Vec3>()
    val seen = HashMap<String, Int>()
    val edges = LinkedHashMap<Long, Edge>()

    fun add(x: Float, y: Float, z: Float): Int {
        val len = sqrt(x * x + y * y + z * z)
        val qx = x / len
        val qy = y / len
        val qz = z / len
        val key = "${(qx * 10000f).roundToInt()},${(qy * 10000f).roundToInt()},${(qz * 10000f).roundToInt()}"
        return seen.getOrPut(key) {
            pts.add(Vec3(qx, qy, qz))
            pts.lastIndex
        }
    }

    fun link(p: Int, q: Int) {
        val lo = minOf(p, q)
        val hi = maxOf(p, q)
        edges.putIfAbsent((lo.toLong() shl 32) or hi.toLong(), Edge(lo, hi))
    }

    for (face in faces) {
        val a = v[face[0]]
        val b = v[face[1]]
        val c = v[face[2]]
        val row = Array(n + 1) { i ->
            IntArray(n - i + 1) { j ->
                val w0 = (n - i - j).toFloat() / n
                val w1 = i.toFloat() / n
                val w2 = j.toFloat() / n
                add(
                    a.x * w0 + b.x * w1 + c.x * w2,
                    a.y * w0 + b.y * w1 + c.y * w2,
                    a.z * w0 + b.z * w1 + c.z * w2
                )
            }
        }
        for (i in 0 until n) {
            for (j in 0 until n - i) {
                link(row[i][j], row[i + 1][j])
                link(row[i][j], row[i][j + 1])
                link(row[i + 1][j], row[i][j + 1])
            }
        }
    }
    return GeodesicMesh(pts, edges.values.toList())
}

private data class DustSpec(val angle: Float, val dist: Float, val size: Float, val key: Float)
private data class OrbitSpec(val deg: Float, val rx: Float, val ry: Float, val warm: Boolean, val startDeg: Float)

private object F2SphereGeometry {
    val shell: GeodesicMesh by lazy { buildGeodesic(4) } // 162 nodes, 480 wires
    val inner: GeodesicMesh by lazy { buildGeodesic(3) } // 92 nodes, 270 wires
    val dust: List<DustSpec> by lazy {
        fun noise(i: Int, k: Double): Float {
            val s = sin(i * k + 1.7) * 43758.5453
            return (s - floor(s)).toFloat()
        }
        List(34) { i ->
            DustSpec(
                angle = noise(i, 12.99) * (2f * PI.toFloat()),
                dist = 1.04f + noise(i, 78.23) * .5f,
                size = .7f + noise(i, 31.7) * 1.1f,
                key = noise(i, 5.13)
            )
        }
    }
    val orbits = listOf(
        OrbitSpec(-9f, 1.34f, .40f, false, 158f),
        OrbitSpec(-52f, 1.24f, .60f, false, 24f),
        OrbitSpec(40f, 1.20f, .52f, true, 312f)
    )
}

internal const val LIVE_AMPLITUDE_THRESHOLD = 0.02f

internal fun resolveLiveAmplitude(live: Float, fallback: Float): Float =
    if (live.isFinite() && live > LIVE_AMPLITUDE_THRESHOLD) live.coerceIn(0f, 1f) else fallback

@Composable
internal fun OrbArtwork(
    modifier: Modifier,
    mode: OrbMode,
    motion: VoiceMotion,
    amplitude: () -> Float
) {
    val context = LocalContext.current
    val animationsEnabled = remember(context) {
        runCatching {
            Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) > 0f
        }.getOrDefault(true)
    }

    var simTime by remember { mutableFloatStateOf(2.4f) }
    var rot by remember { mutableFloatStateOf(0.31f) }
    var smoothAmp by remember { mutableFloatStateOf(0f) }

    LaunchedEffect(mode, motion, animationsEnabled) {
        if (!animationsEnabled || mode == OrbMode.Muted) return@LaunchedEffect
        var lastNanos = 0L
        val speedScale = if (motion == VoiceMotion.Expressive) 1.0f else 0.40f
        while (true) {
            withFrameNanos { now ->
                if (lastNanos != 0L) {
                    val dt = ((now - lastNanos) / 1_000_000_000f).coerceIn(0f, 0.1f) * speedScale
                    simTime += dt
                    val extra = when (mode) {
                        OrbMode.Thinking -> 0.60f
                        OrbMode.Speaking -> 0.28f
                        else -> 0f
                    }
                    rot += dt * (0.12f + extra)
                    val target = when (mode) {
                        OrbMode.Listening -> resolveLiveAmplitude(
                            amplitude(),
                            0.28f * (0.64f + 0.36f * abs(sin(simTime * 3.1f) * cos(simTime * 1.7f)))
                        )
                        OrbMode.Speaking -> resolveLiveAmplitude(
                            amplitude(),
                            0.68f * (0.64f + 0.36f * abs(sin(simTime * 3.1f) * cos(simTime * 1.7f)))
                        )
                        OrbMode.Thinking -> 0.05f
                        OrbMode.Muted -> 0f
                    }
                    smoothAmp += (target - smoothAmp) * 0.35f
                }
                lastNanos = now
            }
        }
    }

    Box(modifier.drawWithCache {
        val shellPts = F2SphereGeometry.shell.pts
        val shellEdges = F2SphereGeometry.shell.edges
        val innerPts = F2SphereGeometry.inner.pts
        val innerEdges = F2SphereGeometry.inner.edges
        val projShellX = FloatArray(shellPts.size)
        val projShellY = FloatArray(shellPts.size)
        val projShellZ = FloatArray(shellPts.size)
        val projInnerX = FloatArray(innerPts.size)
        val projInnerY = FloatArray(innerPts.size)
        val projInnerZ = FloatArray(innerPts.size)

        onDrawBehind {
            val w = size.width
            val h = size.height
            if (w <= 1f || h <= 1f) return@onDrawBehind

            val cx = w / 2f
            val cy = h * .51f
            val r = minOf(w / 3.12f, h / 2.32f, 214.dp.toPx()).coerceAtLeast(36.dp.toPx())
            val muted = mode == OrbMode.Muted
            val thinking = mode == OrbMode.Thinking
            val speaking = mode == OrbMode.Speaking
            val t = simTime
            val amp = if (muted) 0f else smoothAmp

            val wireColor = when {
                muted -> OrbMuted
                speaking -> OrbSpeakingWhite
                else -> OrbWire
            }
            val coreColor = if (thinking) OrbPri else Amber
            val whiteColor = if (speaking) OrbSpeakingWhite else OrbWhite

            // 0. Static framing calibration arcs (exact F2 arcs())
            val arcRadius = r * min(1f, w / (r * 3.9f))
            drawCalibrationArcs(cx, cy, arcRadius, w / 2f - 3.dp.toPx())

            // Ambient radial glow behind sphere
            if (!muted) {
                drawGlow(cx, cy, r * 1.5f, OrbPri, 0.34f)
            }

            // 1. Behind sphere: 3 tilted orbital rings + 34 drifting dust particles (Listening / Ready)
            if (!muted && !thinking && !speaking) {
                val orbitStroke = 1.dp.toPx()
                for (orbit in F2SphereGeometry.orbits) {
                    val oColor = if (orbit.warm) Amber else OrbWire
                    val radTilt = orbit.deg * PI.toFloat() / 180f
                    val ca = cos(radTilt)
                    val sa = sin(radTilt)
                    val rx = r * orbit.rx
                    val ry = r * orbit.ry
                    val head = t * 0.22f + orbit.startDeg * PI.toFloat() / 180f
                    val segments = 48
                    val twoPi = 2f * PI.toFloat()
                    for (i in 0 until segments) {
                        val a0 = head - ((i + 1.15f) / segments) * twoPi
                        val a1 = head - (i.toFloat() / segments) * twoPi
                        val x0 = cos(a0) * rx
                        val y0 = sin(a0) * ry
                        val x1 = cos(a1) * rx
                        val y1 = sin(a1) * ry
                        val p0 = Offset(cx + x0 * ca - y0 * sa, cy + x0 * sa + y0 * ca)
                        val p1 = Offset(cx + x1 * ca - y1 * sa, cy + x1 * sa + y1 * ca)
                        val alpha = (0.10f + 0.55f * (1f - i.toFloat() / segments).pow(1.6f)).coerceIn(0f, 1f)
                        drawLine(oColor.copy(alpha = alpha), p0, p1, orbitStroke)
                    }
                    val sx = cos(head) * rx
                    val sy = sin(head) * ry
                    val sat = Offset(cx + sx * ca - sy * sa, cy + sx * sa + sy * ca)
                    drawGlow(sat.x, sat.y, r * 0.075f, oColor, 0.75f)
                    drawCircle(whiteColor, maxOf(1.6.dp.toPx(), r * 0.013f), sat)
                }
                for (d in F2SphereGeometry.dust) {
                    val b = d.angle + t * 0.02f * (d.key - 0.5f)
                    val dc = if (d.key > 0.72f) Amber else OrbWire
                    drawCircle(
                        dc.copy(alpha = (0.25f + 0.5f * d.key).coerceIn(0f, 1f)),
                        (d.size * 0.8f).dp.toPx(),
                        Offset(cx + cos(b) * d.dist * r, cy + sin(b) * d.dist * r * 0.86f)
                    )
                }
            }

            // Project outer and inner geodesic shells
            val bigR = r * when {
                muted -> 0.90f
                thinking -> 0.93f
                else -> 1f + 0.03f * amp
            }
            val tip = 0.22f
            projectPoints(shellPts, cx, cy, bigR, rot, tip, projShellX, projShellY, projShellZ)
            projectPoints(innerPts, cx, cy, bigR * 0.55f, -rot * 1.4f, -tip, projInnerX, projInnerY, projInnerZ)

            val dim = if (muted) 0.55f else 1f

            // 2. Back of outer shell
            val backWidth = maxOf(0.6f, r * 0.005f)
            drawWebBand(projShellX, projShellY, projShellZ, shellEdges, -2f, -0.35f, wireColor, 0.13f * dim, backWidth)
            drawWebBand(projShellX, projShellY, projShellZ, shellEdges, -0.35f, 0.05f, wireColor, 0.24f * dim, backWidth)
            val backNodeR = maxOf(0.9f, r * 0.0085f)
            for (i in shellPts.indices) {
                if (projShellZ[i] < -0.05f) {
                    drawCircle(wireColor.copy(alpha = 0.32f * dim), backNodeR, Offset(projShellX[i], projShellY[i]))
                }
            }

            // Core of light
            if (!muted) {
                val q = r * (if (speaking) 0.70f + 0.20f * amp else 0.62f + 0.12f * amp)
                val hot = if (speaking) 0.16f else 0.06f
                drawCircle(
                    Brush.radialGradient(
                        0f to OrbPaper,
                        hot to OrbPaper.copy(alpha = 0.96f),
                        (hot + 0.13f) to coreColor.copy(alpha = 0.82f),
                        0.50f to coreColor.copy(alpha = 0.27f),
                        1f to coreColor.copy(alpha = 0f),
                        center = Offset(cx, cy),
                        radius = q
                    ),
                    radius = q,
                    center = Offset(cx, cy)
                )
            }

            // Inner counter-rotating geodesic(3) shell
            val innerWidth = maxOf(0.5f, r * 0.0036f)
            drawWebBand(projInnerX, projInnerY, projInnerZ, innerEdges, -2f, 0f, wireColor, 0.12f * dim, innerWidth)
            drawWebBand(projInnerX, projInnerY, projInnerZ, innerEdges, 0f, 2f, wireColor, (if (thinking) 0.60f else 0.42f) * dim, innerWidth)
            val innerNodeR = maxOf(0.8f, r * 0.0065f)
            for (i in innerPts.indices) {
                if (projInnerZ[i] > 0f) {
                    drawCircle(wireColor.copy(alpha = 0.55f * dim), innerNodeR, Offset(projInnerX[i], projInnerY[i]))
                }
            }

            // 3. Front of outer shell
            val frontWidth = maxOf(0.8f, r * 0.0068f)
            drawWebBand(projShellX, projShellY, projShellZ, shellEdges, 0.05f, 0.55f, wireColor, ((0.60f + 0.20f * amp) * dim).coerceIn(0f, 1f), frontWidth)
            drawWebBand(projShellX, projShellY, projShellZ, shellEdges, 0.55f, 2f, wireColor, ((0.82f + 0.18f * amp) * dim).coerceIn(0f, 1f), frontWidth)
            for (i in shellPts.indices) {
                val z = projShellZ[i]
                if (z < -0.05f) continue
                val s = maxOf(1.3f, r * (0.0115f + 0.009f * z))
                if (!muted) drawGlow(projShellX[i], projShellY[i], s * 5f, OrbPri, 0.62f)
                val nc = if (muted) wireColor else whiteColor
                drawCircle(nc.copy(alpha = if (muted) 0.71f else 0.95f), s, Offset(projShellX[i], projShellY[i]))
            }

            // 4. State ring at 1.2r (exact F2 state ring geometry)
            val ringR = r * 1.2f
            when {
                muted -> {
                    val dash = PathEffect.dashPathEffect(floatArrayOf(11.dp.toPx(), 10.dp.toPx()), 0f)
                    drawCircle(
                        wireColor.copy(alpha = 0.75f),
                        radius = ringR,
                        center = Offset(cx, cy),
                        style = Stroke(width = 1.6.dp.toPx(), pathEffect = dash)
                    )
                    drawLine(
                        wireColor,
                        Offset(cx - r * 0.34f, cy),
                        Offset(cx + r * 0.34f, cy),
                        strokeWidth = maxOf(3.dp.toPx(), r * 0.026f),
                        cap = StrokeCap.Round
                    )
                }
                thinking -> {
                    drawCircle(OrbPri.copy(alpha = 0.30f), ringR, Offset(cx, cy), style = Stroke(1.dp.toPx()))
                    val arcBounds = Size(ringR * 2f, ringR * 2f)
                    val arcTopLeft = Offset(cx - ringR, cy - ringR)
                    val arcStroke = maxOf(2.2.dp.toPx(), r * 0.018f)
                    for (i in 0 until 3) {
                        val startDeg = ((t * 1.2f) * 180f / PI.toFloat()) + i * 120f
                        val sweepDeg = 46f
                        drawArc(
                            OrbPri.copy(alpha = 0.95f),
                            startAngle = startDeg,
                            sweepAngle = sweepDeg,
                            useCenter = false,
                            topLeft = arcTopLeft,
                            size = arcBounds,
                            style = Stroke(arcStroke, cap = StrokeCap.Round)
                        )
                        val tipRad = (startDeg + sweepDeg) * PI.toFloat() / 180f
                        val tx = cx + cos(tipRad) * ringR
                        val ty = cy + sin(tipRad) * ringR
                        drawGlow(tx, ty, r * 0.09f, OrbPri, 0.80f)
                        drawCircle(whiteColor, maxOf(2.4.dp.toPx(), r * 0.02f), Offset(tx, ty))
                    }
                }
                speaking -> {
                    val barStroke = maxOf(1.6.dp.toPx(), r * 0.013f)
                    val twoPi = 2f * PI.toFloat()
                    for (i in 0 until 72) {
                        val a = (i / 72f) * twoPi
                        val barH = r * (0.025f + (0.04f + 0.12f * amp) * abs(sin(a * 3f + t * 3.4f) * cos(a * 5f - t * 2f)))
                        val c = if (i % 2 == 1) Amber else whiteColor
                        drawLine(
                            c.copy(alpha = 0.90f),
                            Offset(cx + cos(a) * ringR, cy + sin(a) * ringR),
                            Offset(cx + cos(a) * (ringR + barH), cy + sin(a) * (ringR + barH)),
                            strokeWidth = barStroke,
                            cap = StrokeCap.Round
                        )
                    }
                }
            }
        }
    })
}

private fun projectPoints(
    pts: List<Vec3>,
    cx: Float,
    cy: Float,
    r: Float,
    rot: Float,
    tip: Float,
    outX: FloatArray,
    outY: FloatArray,
    outZ: FloatArray
) {
    val a = cos(rot)
    val b = sin(rot)
    val c = cos(tip)
    val d = sin(tip)
    for (i in pts.indices) {
        val p = pts[i]
        val x1 = p.x * a + p.z * b
        val z1 = p.z * a - p.x * b
        val y1 = p.y * c - z1 * d
        val depth = p.y * d + z1 * c
        val f = 4.2f / (4.2f - depth)
        outX[i] = cx + x1 * r * f
        outY[i] = cy + y1 * r * f
        outZ[i] = depth
    }
}

private fun DrawScope.drawGlow(x: Float, y: Float, radius: Float, color: Color, alpha: Float) {
    if (radius <= 0.5f) return
    drawCircle(
        Brush.radialGradient(
            0f to color.copy(alpha = alpha.coerceIn(0f, 1f)),
            0.35f to color.copy(alpha = (alpha * 0.32f).coerceIn(0f, 1f)),
            1f to color.copy(alpha = 0f),
            center = Offset(x, y),
            radius = radius
        ),
        radius = radius,
        center = Offset(x, y)
    )
}

private fun DrawScope.drawWebBand(
    px: FloatArray,
    py: FloatArray,
    pz: FloatArray,
    edges: List<Edge>,
    lo: Float,
    hi: Float,
    color: Color,
    alpha: Float,
    strokeWidth: Float
) {
    val path = Path()
    for (e in edges) {
        val z = (pz[e.a] + pz[e.b]) * 0.5f
        if (z >= lo && z < hi) {
            path.moveTo(px[e.a], py[e.a])
            path.lineTo(px[e.b], py[e.b])
        }
    }
    drawPath(path, color.copy(alpha = alpha.coerceIn(0f, 1f)), style = Stroke(width = strokeWidth))
}

private fun DrawScope.drawCalibrationArcs(cx: Float, cy: Float, r: Float, room: Float) {
    val strokeBase = 1.2f
    for (sideDeg in listOf(0f, 180f)) {
        val sideRad = sideDeg * PI.toFloat() / 180f
        fun arc(k: Float, halfDeg: Float, alpha: Float) {
            val rad = r * k
            drawArc(
                OrbBorder.copy(alpha = alpha),
                startAngle = sideDeg - halfDeg,
                sweepAngle = halfDeg * 2f,
                useCenter = false,
                topLeft = Offset(cx - rad, cy - rad),
                size = Size(rad * 2f, rad * 2f),
                style = Stroke(strokeBase)
            )
        }
        arc(1.74f, 44f, 0.95f)
        arc(1.86f, 31f, 0.70f)
        var d = -43f
        while (d <= 43.01f) {
            val idx = ((d + 43f) / 1.25f).roundToInt()
            val isLong = idx % 8 == 2
            val a = sideRad + d * PI.toFloat() / 180f
            val q = r * 1.665f
            val tickLen = r * (if (isLong) 0.075f else 0.026f)
            drawLine(
                OrbBorder.copy(alpha = if (isLong) 1f else 0.7f),
                Offset(cx + cos(a) * q, cy + sin(a) * q),
                Offset(cx + cos(a) * (q - tickLen), cy + sin(a) * (q - tickLen)),
                strokeWidth = if (isLong) 1.2f else 1f
            )
            d += 1.25f
        }
        for (cap in listOf(-31f, 31f)) {
            val a = sideRad + cap * PI.toFloat() / 180f
            drawLine(
                OrbBorder.copy(alpha = 0.8f),
                Offset(cx + cos(a) * r * 1.86f, cy + sin(a) * r * 1.86f),
                Offset(cx + cos(a) * r * 1.79f, cy + sin(a) * r * 1.79f),
                strokeWidth = 1.2f
            )
        }
        val wingStart = cx + cos(sideRad) * r * 1.86f
        val wingEnd = cx + cos(sideRad) * min(r * 2.02f, room.coerceAtLeast(r * 1.86f))
        drawLine(OrbBorder.copy(alpha = 0.8f), Offset(wingStart, cy), Offset(wingEnd, cy), strokeWidth = 1.2f)
    }
}

// Exact 83-bar F2 voice visualizer (envelope + contour + state palette)
internal fun Modifier.voiceTrace(
    mode: OrbMode,
    motion: VoiceMotion,
    level: () -> Float
) = drawWithCache {
    val bars = 83
    val step = size.width / bars
    val envelopes = FloatArray(bars) { i ->
        sin(PI.toFloat() * i / (bars - 1f)).coerceAtLeast(0f).pow(1.3f)
    }
    val contours = FloatArray(bars) { i ->
        abs(sin(i * 0.36f) * cos(i * 0.14f))
    }
    val voiceColor = when (mode) {
        OrbMode.Listening -> Amber
        OrbMode.Thinking -> Color(0xFFBECEDC)
        OrbMode.Speaking -> Color(0xFF83CFE9)
        OrbMode.Muted -> Color(0xFFD88B94)
    }
    val liveBrush = Brush.verticalGradient(
        0.40f to Color(0xFFE8F1F5),
        0.65f to voiceColor,
        endY = size.height
    )
    onDrawBehind {
        val raw = level().coerceIn(0f, 1f)
        val motionFloor = if (motion == VoiceMotion.Expressive) 0.25f else 0.60f
        val barWidth = (step * 0.56f).coerceIn(1.dp.toPx(), 2.6.dp.toPx())
        for (i in 0 until bars) {
            val x = step * (i + 0.5f)
            val env = envelopes[i]
            val baseHeight = 1.dp.toPx() + env * (4.dp.toPx() + 24.dp.toPx() * contours[i])
            val alpha = (0.22f + 0.78f * env).coerceIn(0f, 1f)
            val half = when (mode) {
                OrbMode.Muted -> 0.5.dp.toPx()
                OrbMode.Thinking -> (baseHeight * 0.30f).coerceAtMost(size.height * 0.45f)
                OrbMode.Listening, OrbMode.Speaking -> {
                    val scale = if (raw > 0.01f) (motionFloor + (1f - motionFloor) * raw) else 0.42f
                    (baseHeight * 0.5f * scale).coerceAtMost(size.height * 0.48f)
                }
            }
            val start = Offset(x, center.y - half)
            val end = Offset(x, center.y + half)
            when (mode) {
                OrbMode.Muted -> drawLine(voiceColor.copy(alpha = 0.45f), start, end, barWidth, StrokeCap.Round)
                OrbMode.Thinking -> drawLine(voiceColor.copy(alpha = alpha * 0.50f), start, end, barWidth, StrokeCap.Round)
                OrbMode.Listening, OrbMode.Speaking -> {
                    if (raw > 0.01f) {
                        drawLine(liveBrush, start, end, barWidth, StrokeCap.Round, alpha = alpha)
                    } else {
                        drawLine(voiceColor.copy(alpha = alpha * 0.45f), start, end, barWidth, StrokeCap.Round)
                    }
                }
            }
        }
    }
}
