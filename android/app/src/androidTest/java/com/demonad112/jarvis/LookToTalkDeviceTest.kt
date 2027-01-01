package com.demonad112.jarvis

import android.Manifest
import android.content.ComponentName
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Matrix
import android.os.SystemClock
import android.util.Log
import androidx.camera.core.CameraSelector
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.util.concurrent.atomic.AtomicReference

/** Run by voice_check.sh. */
@RunWith(AndroidJUnit4::class)
class LookToTalkDeviceTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext

    @Test fun findsAFaceThatLooksStraightAhead() {
        // Eileen Collins, NASA portrait, public domain.
        val portrait = instrumentation.context.assets.open("portrait.jpg").use(BitmapFactory::decodeStream)
        val finder = FaceFinder()
        val face = finder.find(portrait).single()
        val mirrored = finder.find(portrait.turned { postScale(-1f, 1f) }).single()
        Log.i("JarvisLook", "portrait $face, mirrored $mirrored")
        assertTrue("$face", facesPhone(face))
        // The person looks straight ahead, so the head is not turned either way round.
        assertEquals(0f, face.yaw, 10f)
        assertEquals(0f, mirrored.yaw, 10f)

        // As from a camera that is mounted sideways in the phone.
        val sideways = finder.find(portrait.turned { postRotate(-90f) }, rotation = 90).single()
        assertEquals(face.yaw, sideways.yaw, 5f)

        val wall = Bitmap.createBitmap(480, 640, Bitmap.Config.ARGB_8888).apply { eraseColor(Color.GRAY) }
        assertTrue(finder.find(wall).isEmpty())
    }

    @Test fun usageStatisticsUploaderIsLeftOut() {
        assertThrows(PackageManager.NameNotFoundException::class.java) {
            app.packageManager.getServiceInfo(
                ComponentName(app, "com.google.android.datatransport.runtime.backends.TransportBackendDiscovery"),
                0
            )
        }
    }

    @Test fun cameraDeliversPicturesAndStops() {
        assumeTrue(app.packageManager.hasSystemFeature(PackageManager.FEATURE_CAMERA_ANY))
        instrumentation.uiAutomation.grantRuntimePermission(app.packageName, Manifest.permission.CAMERA)
        val failure = AtomicReference<String>()
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            lateinit var watcher: LookWatcher
            scenario.onActivity {
                // Any camera: an emulator often has only the back one.
                watcher = LookWatcher(it, onLook = {}, onUnavailable = failure::set, CameraSelector.Builder().build())
                watcher.start()
            }
            val deadline = SystemClock.elapsedRealtime() + 30_000
            while (watcher.checked < 3 && failure.get() == null && SystemClock.elapsedRealtime() < deadline) {
                SystemClock.sleep(100)
            }
            assertNull(failure.get())
            assertTrue("Only ${watcher.checked} pictures", watcher.checked >= 3)

            scenario.onActivity { watcher.stop() }
            SystemClock.sleep(1000) // Lets a picture that is being checked finish.
            val atStop = watcher.checked
            SystemClock.sleep(1000)
            assertEquals(atStop, watcher.checked)
        }
    }

    private fun Bitmap.turned(how: Matrix.() -> Unit) =
        Bitmap.createBitmap(this, 0, 0, width, height, Matrix().apply(how), true)
}
