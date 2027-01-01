package com.demonad112.jarvis

import android.graphics.Bitmap
import android.os.SystemClock
import android.util.Log
import android.view.HapticFeedbackConstants
import androidx.activity.ComponentActivity
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.face.FaceDetection
import com.google.mlkit.vision.face.FaceDetectorOptions
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlin.math.abs

private const val TAG = "JarvisLook"

private const val MAX_YAW = 20f
private const val MAX_PITCH = 25f
private const val MIN_FACE_SIZE = 0.15f

private const val HOLD_MS = 1000L
private const val AWAY_MS = 1000L
private const val GAP_MS = 500L
private const val CHECK_EVERY_MS = 200L

/** When the front camera may look for a face. The HUD has to be on screen as well: only it shows [LookToTalk]. */
internal fun shouldWatchForLook(
    switchedOn: Boolean,
    cameraAllowed: Boolean,
    canListen: Boolean,
    inFront: Boolean,
    listening: Boolean,
    thinking: Boolean,
    speaking: Boolean,
    callRinging: Boolean
): Boolean = switchedOn && cameraAllowed && canListen && inFront && !listening && !thinking && !speaking && !callRinging

/** A face in the picture: how far the head is turned and tilted in degrees, and its width against the picture's shorter side. */
internal data class SeenFace(val yaw: Float, val pitch: Float, val size: Float)

/** Whether this head points at the phone from near by. It says nothing about the eyes or whose face it is. */
internal fun facesPhone(face: SeenFace): Boolean =
    abs(face.yaw) <= MAX_YAW && abs(face.pitch) <= MAX_PITCH && face.size >= MIN_FACE_SIZE

/**
 * Turns single pictures into one "looked at the phone" after about a second. It first has to see the
 * person look away, or JARVIS would listen again after every answer to someone who is still looking.
 */
internal class LookTracker {
    private var lookedAway = false
    private var facingSince: Long? = null
    private var lastFacing = 0L
    private var awaySince: Long? = null

    /** Takes what one picture shows, with its time in ms, and returns whether to start listening. */
    fun seen(facing: Boolean, now: Long): Boolean {
        // A picture or two without the face, as in a blink, does not count as looking away.
        if (facingSince != null && now - lastFacing > GAP_MS) facingSince = null
        if (!facing) {
            val since = awaySince ?: now.also { awaySince = it }
            if (now - since >= AWAY_MS) lookedAway = true
            return false
        }
        awaySince = null
        lastFacing = now
        val since = facingSince ?: now.also { facingSince = it }
        if (!lookedAway || now - since < HOLD_MS) return false
        lookedAway = false
        return true
    }
}

/** Finds faces on the phone itself, with the model that is part of the app. */
internal class FaceFinder {
    private val detector = FaceDetection.getClient(
        FaceDetectorOptions.Builder()
            .setPerformanceMode(FaceDetectorOptions.PERFORMANCE_MODE_FAST)
            .setMinFaceSize(MIN_FACE_SIZE)
            .build()
    )

    /** Blocks until the picture is checked, so not for the main thread. [rotation] turns it upright, clockwise. */
    fun find(picture: Bitmap, rotation: Int = 0): List<SeenFace> {
        val shorterSide = minOf(picture.width, picture.height).toFloat()
        return Tasks.await(detector.process(InputImage.fromBitmap(picture, rotation)), 5, TimeUnit.SECONDS).map {
            SeenFace(it.headEulerAngleY, it.headEulerAngleX, it.boundingBox.width() / shorterSide)
        }
    }
}

/**
 * Watches the front camera for someone who looks at the phone. Pictures stay in memory and are dropped
 * once checked. Call [start] and [stop] on the main thread; the callbacks come there too.
 */
internal class LookWatcher(
    private val activity: ComponentActivity,
    private val onLook: () -> Unit,
    private val onUnavailable: (String) -> Unit,
    private val camera: CameraSelector = CameraSelector.DEFAULT_FRONT_CAMERA
) {
    private var round = 0
    private var release: (() -> Unit)? = null

    /** How many pictures were checked. */
    @Volatile var checked = 0
        private set

    fun start() {
        stop()
        val mine = round
        val opening = ProcessCameraProvider.getInstance(activity.applicationContext)
        opening.addListener({
            if (mine == round) {
                try {
                    watch(opening.get(), mine)
                } catch (e: Exception) {
                    fail(e, mine)
                }
            }
        }, activity.mainExecutor)
    }

    fun stop() {
        round++
        release?.invoke()
        release = null
    }

    private fun watch(cameras: ProcessCameraProvider, mine: Int) {
        val pictures = ImageAnalysis.Builder()
            .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
            .build()
        val tracker = LookTracker()
        var next = 0L
        pictures.setAnalyzer(worker) { picture ->
            try {
                picture.use {
                    val now = SystemClock.elapsedRealtime()
                    if (now >= next) {
                        next = now + CHECK_EVERY_MS
                        val looked = tracker.seen(check(it), now)
                        checked++
                        if (looked) activity.mainExecutor.execute { if (mine == round) onLook() }
                    }
                }
            } catch (e: Exception) {
                activity.mainExecutor.execute { fail(e, mine) }
            }
        }
        release = {
            pictures.clearAnalyzer()
            cameras.unbind(pictures)
        }
        cameras.bindToLifecycle(activity, camera, pictures)
    }

    private fun check(picture: ImageProxy): Boolean =
        finder.find(picture.toBitmap(), picture.imageInfo.rotationDegrees).any(::facesPhone)

    private fun fail(reason: Exception, mine: Int) {
        if (mine != round) return
        Log.w(TAG, "The front camera cannot be used", reason)
        stop()
        onUnavailable("Look to talk can't use the front camera right now.")
    }

    private companion object {
        // Made on first use and then kept: loading the model again on every visit to the HUD is slower.
        val worker by lazy { Executors.newSingleThreadExecutor() }
        val finder by lazy { FaceFinder() }
    }
}

/** What the switch on the HUD says. Only [CameraOn] means that the camera is running. */
internal enum class LookStatus(val label: String) {
    Off("Camera off"), CameraOn("Camera on"), Paused("Camera paused"), Unavailable("Camera not available"),
    NeedsCamera("Needs camera access"), NeedsMicrophone("Needs the microphone")
}

internal fun lookStatus(
    switchedOn: Boolean,
    cameraAllowed: Boolean,
    canListen: Boolean,
    broken: Boolean,
    watching: Boolean
): LookStatus = when {
    !switchedOn -> LookStatus.Off
    !cameraAllowed -> LookStatus.NeedsCamera
    !canListen -> LookStatus.NeedsMicrophone
    broken -> LookStatus.Unavailable
    watching -> LookStatus.CameraOn
    else -> LookStatus.Paused
}

/** The switch on the HUD. Runs the camera while [canWatch] says so and the app is in front. */
@Composable
internal fun LookToTalk(
    activity: ComponentActivity,
    switchedOn: Boolean,
    onSwitch: (Boolean) -> Unit,
    cameraAllowed: Boolean,
    canListen: Boolean,
    canWatch: (inFront: Boolean) -> Boolean,
    onLook: () -> Unit,
    onUnavailable: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    val looked by rememberUpdatedState(onLook)
    val unavailable by rememberUpdatedState(onUnavailable)
    var inFront by remember { mutableStateOf(activity.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) }
    var broken by remember { mutableStateOf(false) }
    val watcher = remember {
        LookWatcher(
            activity,
            onLook = {
                activity.window.decorView.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
                looked()
            },
            onUnavailable = { broken = true; unavailable(it) }
        )
    }
    DisposableEffect(activity) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) inFront = true
            if (event == Lifecycle.Event.ON_PAUSE) inFront = false
        }
        activity.lifecycle.addObserver(observer)
        onDispose { activity.lifecycle.removeObserver(observer) }
    }
    val watching = canWatch(inFront)
    DisposableEffect(watching) {
        if (watching) {
            broken = false
            watcher.start()
        }
        onDispose { watcher.stop() }
    }
    LookSwitch(switchedOn, lookStatus(switchedOn, cameraAllowed, canListen, broken, watching), onSwitch, modifier)
}

@Composable
private fun LookSwitch(on: Boolean, status: LookStatus, onSwitch: (Boolean) -> Unit, modifier: Modifier) {
    // The same colors as the state below the orb: green for ready, amber for waiting, gray for off.
    val (accent, ink, fill) = when (status) {
        LookStatus.CameraOn -> Triple(F2Green, Color(0xFFBDE7D8), Color(0xFF15312B))
        LookStatus.Off -> Triple(Quiet, F2Secondary, Color(0xFF18222B))
        else -> Triple(Amber, Color(0xFFF7DBA8), Color(0xFF2B251C))
    }
    val shape = RoundedCornerShape(20.dp)
    Box(
        modifier
            .heightIn(min = 48.dp)
            .toggleable(
                value = on,
                interactionSource = remember { MutableInteractionSource() },
                indication = null,
                role = Role.Switch,
                onValueChange = onSwitch
            ),
        contentAlignment = Alignment.Center
    ) {
        Row(
            Modifier
                .background(fill, shape)
                .border(1.dp, accent.copy(alpha = .59f), shape)
                .padding(horizontal = 11.dp, vertical = 5.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Canvas(Modifier.size(width = 24.dp, height = 13.dp)) {
                val radius = size.height / 2
                drawRoundRect(accent.copy(alpha = if (on) .45f else .25f), cornerRadius = CornerRadius(radius))
                drawCircle(accent, radius * .74f, Offset(if (on) size.width - radius else radius, radius))
            }
            Spacer(Modifier.width(8.dp))
            Text("Look to talk", color = ink, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.width(7.dp))
            Text(status.label, color = accent, style = MaterialTheme.typography.labelSmall)
        }
    }
}
