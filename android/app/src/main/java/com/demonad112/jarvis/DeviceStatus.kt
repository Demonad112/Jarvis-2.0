package com.demonad112.jarvis

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue

internal data class BatteryStatus(val percent: Int?, val condition: String)

internal fun batteryStatus(context: Context): BatteryStatus =
    batteryStatus(context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)))

private fun batteryStatus(intent: Intent?): BatteryStatus {
    val level = intent?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
    val scale = intent?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
    val condition = when (intent?.getIntExtra(BatteryManager.EXTRA_STATUS, -1)) {
        BatteryManager.BATTERY_STATUS_CHARGING -> "Charging"
        BatteryManager.BATTERY_STATUS_FULL -> "Full"
        BatteryManager.BATTERY_STATUS_DISCHARGING, BatteryManager.BATTERY_STATUS_NOT_CHARGING -> "Not charging"
        else -> "Charging status unavailable"
    }
    return BatteryStatus(if (level >= 0 && scale > 0) 100 * level / scale else null, condition)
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
