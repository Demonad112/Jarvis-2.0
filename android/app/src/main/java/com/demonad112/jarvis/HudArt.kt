package com.demonad112.jarvis

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.layout.Box
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.dp
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.random.Random

internal val Graphite = Color(0xFF0A141B)
internal val Ice = Color(0xFFC3ECFF)
internal val Amber = Color(0xFFF5BE7C)
internal val Quiet = Color(0xFFADBFCA)
internal val Rail = Color(0xFF344A56)
private val Cyan = Color(0xFF7CCDEB)

internal fun Modifier.graphiteField(brushed: Boolean) = drawWithCache {
    val background = Brush.horizontalGradient(
        0f to Graphite, .32f to Color(0xFF10242E), .5f to Color(0xFF172F3D),
        .68f to Color(0xFF10242E), 1f to Graphite, endX = size.width
    )
    val overhead = Brush.radialGradient(
        listOf(Color(0xFF537F96).copy(alpha = .36f), Color.Transparent),
        center = Offset(size.width * .49f, size.height * .14f),
        radius = (size.height * .62f).coerceAtLeast(1f)
    )
    val grain = Random(21)
    val spacing = 2.4.dp.toPx()
    val lines = if (brushed) List((size.width / spacing).toInt()) { index ->
        val x = (index + grain.nextFloat()) * spacing
        x to (.025f + grain.nextFloat() * .095f)
    } else emptyList()
    val footer = Brush.verticalGradient(
        listOf(Color.Transparent, Graphite.copy(alpha = .76f)), startY = size.height * .54f,
        endY = size.height
    )
    onDrawBehind {
        drawRect(if (brushed) background else Brush.verticalGradient(
            listOf(Color(0xFF111E28), Graphite), endY = size.height
        ))
        if (brushed) {
            drawRect(overhead)
            lines.forEach { (x, intensity) ->
                drawLine(Cyan.copy(alpha = intensity), Offset(x, 0f), Offset(x, size.height), .6.dp.toPx())
            }
            drawRect(footer)
        }
    }
}

private data class Vertex(val x: Float, val y: Float, val z: Float) {
    operator fun plus(other: Vertex) = Vertex(x + other.x, y + other.y, z + other.z)

    fun unit(): Vertex {
        val length = sqrt(x * x + y * y + z * z)
        return Vertex(x / length, y / length, z / length)
    }
}

private data class Triangle(val a: Int, val b: Int, val c: Int)
private data class Edge(val a: Int, val b: Int)
private fun edge(a: Int, b: Int) = if (a < b) Edge(a, b) else Edge(b, a)

private class OrbMesh {
    val vertices: List<Vertex>
    val edges: List<Edge>

    init {
        val phi = (1f + sqrt(5f)) / 2f
        val points = mutableListOf(
            Vertex(-1f, phi, 0f), Vertex(1f, phi, 0f), Vertex(-1f, -phi, 0f), Vertex(1f, -phi, 0f),
            Vertex(0f, -1f, phi), Vertex(0f, 1f, phi), Vertex(0f, -1f, -phi), Vertex(0f, 1f, -phi),
            Vertex(phi, 0f, -1f), Vertex(phi, 0f, 1f), Vertex(-phi, 0f, -1f), Vertex(-phi, 0f, 1f)
        ).mapTo(mutableListOf()) { it.unit() }
        var faces = listOf(
            Triangle(0, 11, 5), Triangle(0, 5, 1), Triangle(0, 1, 7), Triangle(0, 7, 10),
            Triangle(0, 10, 11), Triangle(1, 5, 9), Triangle(5, 11, 4), Triangle(11, 10, 2),
            Triangle(10, 7, 6), Triangle(7, 1, 8), Triangle(3, 9, 4), Triangle(3, 4, 2),
            Triangle(3, 2, 6), Triangle(3, 6, 8), Triangle(3, 8, 9), Triangle(4, 9, 5),
            Triangle(2, 4, 11), Triangle(6, 2, 10), Triangle(8, 6, 7), Triangle(9, 8, 1)
        )
        repeat(2) {
            val midpoints = mutableMapOf<Edge, Int>()
            fun mid(a: Int, b: Int) = midpoints.getOrPut(edge(a, b)) {
                points.add((points[a] + points[b]).unit())
                points.lastIndex
            }
            faces = faces.flatMap { (a, b, c) ->
                val ab = mid(a, b)
                val bc = mid(b, c)
                val ca = mid(c, a)
                listOf(Triangle(a, ab, ca), Triangle(ab, b, bc), Triangle(ca, bc, c), Triangle(ab, bc, ca))
            }
        }
        vertices = points
        edges = faces.flatMap { (a, b, c) -> listOf(edge(a, b), edge(b, c), edge(c, a)) }.distinct()
    }
}

private val orbMesh by lazy { OrbMesh() }

private data class Orbit(val stretch: Float, val angle: Float, val color: Color, val marker: Float) {
    fun position(t: Float, origin: Offset, radius: Float): Offset {
        val x = cos(t) * radius
        val y = sin(t) * radius * stretch
        return origin + Offset(x * cos(angle) - y * sin(angle), x * sin(angle) + y * cos(angle))
    }
}

private val orbits = listOf(
    Orbit(.25f, -.25f, Ice, 2.75f),
    Orbit(.54f, -.91f, Cyan, 5.64f),
    Orbit(.39f, .72f, Amber, .13f)
)

@Composable
internal fun OrbArtwork(modifier: Modifier, active: Boolean) {
    val phase = if (active) rememberInfiniteTransition(label = "Orb drift").animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(9_000, easing = LinearEasing), RepeatMode.Reverse),
        label = "Orb drift"
    ) else null

    Box(modifier.drawWithCache {
        val dimension = size.minDimension
        val origin = Offset(size.width / 2f, size.height / 2f)
        val sphere = dimension * .343f
        val ring = dimension * .476f
        val orbitRadius = sphere * 1.30f
        val tickBounds = Size(ring * 2, ring * 2)
        val tickCorner = origin - Offset(ring, ring)
        val stroke = .72.dp.toPx()
        val ambient = Brush.radialGradient(
            listOf(Color(0xFF78ACBB).copy(alpha = .24f), Color(0xFF4E91B1).copy(alpha = .12f), Color.Transparent),
            origin, sphere * 1.46f
        )
        val core = Brush.radialGradient(
            0f to Color(0xFFFFFDF3), .07f to Color(0xFFFFF3D3), .17f to Color(0xFFFFCF87).copy(alpha = .91f),
            .36f to Amber.copy(alpha = .42f), .65f to Color(0xFFB9965B).copy(alpha = .16f),
            1f to Color.Transparent, center = origin, radius = sphere * .62f
        )
        val orbitPaths = orbits.map { orbit ->
            Path().apply {
                for (step in 0..120) {
                    val (x, y) = orbit.position(step * (2 * PI / 120).toFloat(), origin, orbitRadius)
                    if (step == 0) moveTo(x, y) else lineTo(x, y)
                }
                close()
            }
        }
        val ticks = (0 until 144).filter { it in 0..17 || it in 54..89 || it >= 126 }.map { step ->
            val angle = step * (2 * PI / 144).toFloat()
            val direction = Offset(cos(angle), sin(angle))
            val tickRadius = ring * .91f
            val length = if (step % 6 == 0) dimension * .018f else dimension * .006f
            (origin + direction * tickRadius) to (origin + direction * (tickRadius + length))
        }
        val stars = Random(9).run {
            List(34) {
                val angle = nextFloat() * (2 * PI).toFloat()
                val radius = sphere * (1.03f + nextFloat() * .44f)
                Triple(origin + Offset(cos(angle), sin(angle)) * radius, nextFloat(), nextBoolean())
            }
        }
        val vertices = orbMesh.vertices
        val projected = Array(vertices.size) { Offset.Zero }
        val depth = FloatArray(vertices.size)

        onDrawBehind {
            drawCircle(ambient, sphere * 1.46f, origin)
            for (angle in listOf(-43f, 137f)) {
                drawArc(Cyan.copy(alpha = .17f), angle, 86f, false, tickCorner, tickBounds, style = Stroke(stroke))
                val inner = ring * .91f
                drawArc(Cyan.copy(alpha = .1f), angle + 3f, 80f, false,
                    origin - Offset(inner, inner), Size(inner * 2, inner * 2), style = Stroke(stroke))
            }
            ticks.forEach { (start, end) -> drawLine(Cyan.copy(alpha = .20f), start, end, stroke) }
            stars.forEach { (point, strength, warm) ->
                drawCircle((if (warm) Amber else Ice).copy(alpha = .07f + strength * .31f),
                    (.38f + strength * .85f).dp.toPx(), point)
            }
            orbitPaths.forEachIndexed { index, path ->
                drawPath(path, orbits[index].color.copy(alpha = .28f), style = Stroke(stroke))
            }

            val drift = phase?.value ?: 0f
            val yaw = .52f + drift * .085f
            val pitch = -.22f
            val roll = .11f
            val cosYaw = cos(yaw)
            val sinYaw = sin(yaw)
            val cosPitch = cos(pitch)
            val sinPitch = sin(pitch)
            val cosRoll = cos(roll)
            val sinRoll = sin(roll)
            vertices.forEachIndexed { i, point ->
                val x = point.x * cosYaw + point.z * sinYaw
                val z = point.z * cosYaw - point.x * sinYaw
                val y = point.y * cosPitch - z * sinPitch
                val facing = point.y * sinPitch + z * cosPitch
                val scale = sphere / (1f - facing * .17f)
                depth[i] = facing
                projected[i] = Offset(x * cosRoll - y * sinRoll, x * sinRoll + y * cosRoll) * scale
            }
            for (segment in orbMesh.edges) {
                val (a, b) = segment
                val facing = (depth[a] + depth[b]) / 2f
                if (facing < 0f) {
                    drawLine(Ice.copy(alpha = .035f + (1f + facing) * .16f), origin + projected[a],
                        origin + projected[b], stroke)
                }
                if (facing > .1f) {
                    drawLine(Ice.copy(alpha = .13f), origin + projected[a] * .53f,
                        origin + projected[b] * .53f, stroke * .65f)
                }
            }
            drawCircle(core, sphere * .62f, origin)
            for ((a, b) in orbMesh.edges) {
                val facing = (depth[a] + depth[b]) / 2f
                if (facing >= 0f) {
                    val start = origin + projected[a]
                    val end = origin + projected[b]
                    drawLine(Cyan.copy(alpha = .09f), start, end, stroke * 3.4f)
                    drawLine(Ice.copy(alpha = .42f + facing * .34f), start, end, stroke)
                }
            }
            projected.forEachIndexed { i, point ->
                if (depth[i] > -.08f) {
                    val node = origin + point
                    val radius = (1.08f + depth[i] * .42f).dp.toPx()
                    drawCircle(Cyan.copy(alpha = .09f), radius * 3.2f, node)
                    drawCircle(Cyan.copy(alpha = .20f), radius * 1.8f, node)
                    drawCircle(Ice.copy(alpha = .80f + depth[i] * .16f), radius, node)
                }
            }
            orbits.forEach { orbit ->
                val marker = orbit.position(orbit.marker + drift * .33f, origin, orbitRadius)
                drawCircle(orbit.color.copy(alpha = .16f), 4.dp.toPx(), marker)
                drawCircle(orbit.color, 1.45.dp.toPx(), marker)
            }
        }
    })
}

internal fun Modifier.voiceTrace(level: () -> Float) = drawWithCache {
    val bars = 71
    val step = size.width / bars
    val profile = List(bars) { index ->
        val u = index / (bars - 1f)
        val contour = 1f - abs(2f * u - 1f)
        contour * (.28f + .72f * abs(sin(index * .67f) * cos(index * .19f)))
    }
    val live = Brush.verticalGradient(listOf(Ice, Color(0xFFE9F4FA), Amber), endY = size.height)
    onDrawBehind {
        val amplitude = level()
        profile.forEachIndexed { index, shape ->
            val x = step * (index + .5f)
            val half = .45.dp.toPx() + size.height * .47f * shape * amplitude
            val start = Offset(x, center.y - half)
            val end = Offset(x, center.y + half)
            val width = (1.dp.toPx() + amplitude * .7.dp.toPx()).coerceAtMost(step * .54f)
            if (amplitude > 0f) drawLine(live, start, end, width, StrokeCap.Round)
            else drawLine(Quiet.copy(alpha = .25f + shape * .22f), start, end, width, StrokeCap.Round)
        }
    }
}
