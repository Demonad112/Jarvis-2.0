package com.demonad112.jarvis

import android.graphics.Rect
import android.media.AudioManager
import android.net.ConnectivityManager
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.view.accessibility.AccessibilityNodeInfo
import androidx.lifecycle.ViewModelProvider
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/** In airplane mode, with a Gemini key saved. Run by voice_check.sh, apart from the tests that need internet. */
@RunWith(AndroidJUnit4::class)
class OfflineCommandsDeviceTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext
    private val vault = KeyVault(app)
    private var prepared = false

    @Before fun goOffline() {
        // On a phone in use, leave the saved key alone.
        assumeTrue(vault.read() == null)
        prepared = true
        vault.save("not-a-real-key")
        shell("cmd connectivity airplane-mode enable")
        val connectivity = app.getSystemService(ConnectivityManager::class.java)
        waitUntil("The network is still there") { connectivity.activeNetwork == null }
    }

    @After fun goOnline() {
        if (!prepared) return
        vault.clear()
        shell("cmd connectivity airplane-mode disable")
    }

    @Test fun everydayWordingAsksAndWorks() {
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            lateinit var vm: JarvisModel
            scenario.onActivity { vm = ViewModelProvider(it)[JarvisModel::class.java] }

            instrumentation.runOnMainSync { vm.send("can you turn it up a little", InputSource.Voice) }
            waitUntil("No question appeared") { vm.review != null }
            assertEquals(Action.DeviceControl(DeviceControlTarget.Volume, "up"), vm.review?.action)

            // A tap on the card beside its buttons changes nothing.
            val card = Rect().also { node("Approval needed").getBoundsInScreen(it) }
            shell("input tap ${card.centerX()} ${card.centerY()}")
            SystemClock.sleep(1000)
            assertNotNull("The tap on the card declined", vm.review)

            val approve = Rect().also { node("Approve").getBoundsInScreen(it) }
            shell("input tap ${approve.centerX()} ${approve.centerY()}")
            waitUntil("The request did not end") { !vm.busy }
            assertEquals("Media volume increased.", lastReply(vm))

            // An approval that comes after Stop changes nothing.
            val audio = app.getSystemService(AudioManager::class.java)
            val volume = audio.getStreamVolume(AudioManager.STREAM_MUSIC)
            instrumentation.runOnMainSync { vm.send("volume down", InputSource.Voice) }
            waitUntil("No question appeared") { vm.review != null }
            instrumentation.runOnMainSync {
                val question = requireNotNull(vm.review)
                vm.stop()
                vm.approve(question) { true }
            }
            SystemClock.sleep(1000)
            assertEquals(volume, audio.getStreamVolume(AudioManager.STREAM_MUSIC))
            assertTrue("The stopped request goes on", !vm.busy && vm.review == null && vm.spoken == null)

            instrumentation.runOnMainSync { vm.send("battery level", InputSource.Text) }
            waitUntil("The request did not end") { !vm.busy }
            assertTrue(lastReply(vm), lastReply(vm).startsWith("Battery"))
            assertTrue("The reply would be sent to a cloud voice", lastLine(vm).local)

            instrumentation.runOnMainSync { vm.send("Play some jazz", InputSource.Voice) }
            waitUntil("The request did not end") { !vm.busy }
            assertTrue(lastReply(vm), "heard \"Play some jazz\"" in lastReply(vm))

            val chat = requireNotNull(vm.selected.value)
            instrumentation.runOnMainSync { vm.delete(chat) }
            waitUntil("The test chat is still there") { runBlocking { vm.chats.first() }.none { it.id == chat } }
        }
    }

    private fun lastLine(vm: JarvisModel) = runBlocking { vm.lines.first { it.isNotEmpty() } }.last { it.role == "model" }
    private fun lastReply(vm: JarvisModel) = lastLine(vm).text

    private fun node(text: String): AccessibilityNodeInfo {
        fun find(from: AccessibilityNodeInfo?): AccessibilityNodeInfo? {
            if (from == null || from.text?.toString() == text) return from
            return (0 until from.childCount).firstNotNullOfOrNull { find(from.getChild(it)) }
        }
        var found: AccessibilityNodeInfo? = null
        waitUntil("\"$text\" is not on the screen") {
            found = find(instrumentation.uiAutomation.rootInActiveWindow)
            found != null
        }
        return requireNotNull(found)
    }

    private fun waitUntil(problem: String, done: () -> Boolean) {
        val deadline = SystemClock.elapsedRealtime() + 20_000
        while (!done()) {
            assertTrue(problem, SystemClock.elapsedRealtime() < deadline)
            SystemClock.sleep(100)
        }
    }

    private fun shell(command: String) {
        ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation.executeShellCommand(command)).use { it.readBytes() }
    }
}
