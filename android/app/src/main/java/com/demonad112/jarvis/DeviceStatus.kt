package com.demonad112.jarvis

import android.app.ActivityManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import android.os.Environment
import android.os.StatFs
import android.os.SystemClock
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import kotlinx.coroutines.delay
import java.util.Locale

internal data class BatteryStatus(
    val percent: Int?,
    val condition: String,
    val temperatureC: Float? = null
)

internal data class DeviceTelemetry(
    val battery: BatteryStatus,
    val ramUsedGb: Float,
    val ramTotalGb: Float,
    val ramPercent: Int,
    val storageUsedGb: Float,
    val storageTotalGb: Float,
    val storagePercent: Int,
    val cpuCores: Int,
    val uptime: String,
    val deviceName: String,
    val androidVersion: String
)

internal fun batteryStatus(context: Context): BatteryStatus =
    batteryStatus(context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)))

private fun batteryStatus(intent: Intent?): BatteryStatus {
    val level = intent?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
    val scale = intent?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
    val tempTenths = intent?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, Int.MIN_VALUE) ?: Int.MIN_VALUE
    val condition = when (intent?.getIntExtra(BatteryManager.EXTRA_STATUS, -1)) {
        BatteryManager.BATTERY_STATUS_CHARGING -> "Charging"
        BatteryManager.BATTERY_STATUS_FULL -> "Full"
        BatteryManager.BATTERY_STATUS_DISCHARGING, BatteryManager.BATTERY_STATUS_NOT_CHARGING -> "Not charging"
        else -> "Charging status unavailable"
    }
    val temperatureC = if (tempTenths != Int.MIN_VALUE && tempTenths > -500 && tempTenths < 1500) {
        tempTenths / 10f
    } else null
    return BatteryStatus(
        percent = if (level >= 0 && scale > 0) 100 * level / scale else null,
        condition = condition,
        temperatureC = temperatureC
    )
}

internal fun readDeviceTelemetry(context: Context, battery: BatteryStatus): DeviceTelemetry {
    val am = context.getSystemService(Context.ACTIVITY_SERVICE) as? ActivityManager
    val memInfo = ActivityManager.MemoryInfo()
    am?.getMemoryInfo(memInfo)
    val bytesPerGb = 1024f * 1024f * 1024f
    val ramTotalGb = (memInfo.totalMem / bytesPerGb).coerceAtLeast(0.1f)
    val ramUsedGb = ((memInfo.totalMem - memInfo.availMem).coerceAtLeast(0L) / bytesPerGb)
    val ramPercent = if (memInfo.totalMem > 0L) {
        (((memInfo.totalMem - memInfo.availMem).coerceAtLeast(0L) * 100L) / memInfo.totalMem)
            .toInt().coerceIn(0, 100)
    } else 0

    val (storageUsedGb, storageTotalGb, storagePercent) = runCatching {
        val stat = StatFs(Environment.getDataDirectory().path)
        val total = stat.totalBytes
        val avail = stat.availableBytes
        val used = (total - avail).coerceAtLeast(0L)
        val pct = if (total > 0L) ((used * 100L) / total).toInt().coerceIn(0, 100) else 0
        Triple(used / bytesPerGb, (total / bytesPerGb).coerceAtLeast(0.1f), pct)
    }.getOrDefault(Triple(0f, 1f, 0))

    val elapsedSec = (SystemClock.elapsedRealtime() / 1000L).coerceAtLeast(0L)
    val hours = elapsedSec / 3600L
    val minutes = (elapsedSec % 3600L) / 60L
    val seconds = elapsedSec % 60L
    val uptime = String.format(Locale.US, "%02d:%02d:%02d", hours, minutes, seconds)

    val manufacturer = Build.MANUFACTURER.orEmpty().trim()
    val model = Build.MODEL.orEmpty().trim()
    val deviceName = if (model.startsWith(manufacturer, ignoreCase = true)) model
    else listOf(manufacturer, model).filter(String::isNotEmpty).joinToString(" ")

    return DeviceTelemetry(
        battery = battery,
        ramUsedGb = ramUsedGb,
        ramTotalGb = ramTotalGb,
        ramPercent = ramPercent,
        storageUsedGb = storageUsedGb,
        storageTotalGb = storageTotalGb,
        storagePercent = storagePercent,
        cpuCores = Runtime.getRuntime().availableProcessors().coerceAtLeast(1),
        uptime = uptime,
        deviceName = deviceName.ifBlank { "Android device" },
        androidVersion = "Android ${Build.VERSION.RELEASE}"
    )
}

@Composable
internal fun rememberBatteryStatus(context: Context): BatteryStatus {
    var status by remember(context) { mutableStateOf(batteryStatus(context)) }
    DisposableEffect(context) {
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(context: Context, intent: Intent) {
                status = batteryStatus(intent)
            }
        }
        context.registerReceiver(receiver, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        onDispose { context.unregisterReceiver(receiver) }
    }
    return status
}

@Composable
internal fun rememberDeviceTelemetry(context: Context): DeviceTelemetry {
    val battery = rememberBatteryStatus(context)
    var tick by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(5_000L)
            tick += 1
        }
    }
    return remember(context, battery, tick) { readDeviceTelemetry(context, battery) }
}
