package com.demonad112.jarvis

import android.Manifest
import android.annotation.SuppressLint
import android.app.*
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import androidx.core.app.NotificationManagerCompat
import kotlinx.coroutines.*

internal class Reminders(private val context: Context) {
    private val alarm = context.getSystemService(AlarmManager::class.java)
    private val dao = DeviceDb.open(context).dao()

    fun exactAccess() = alarm.canScheduleExactAlarms()
    fun notifications() = (Build.VERSION.SDK_INT < 33 ||
        context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) &&
        NotificationManagerCompat.from(context).areNotificationsEnabled() &&
        context.getSystemService(NotificationManager::class.java).getNotificationChannel(CHANNEL)
            ?.importance != NotificationManager.IMPORTANCE_NONE

    private fun pending(id: String) = PendingIntent.getBroadcast(context, 0,
        Intent(context, ReminderReceiver::class.java).setAction(DELIVER)
            .setData(Uri.parse("jarvis-reminder://alarm/$id")),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    suspend fun add(reminder: Reminder) {
        check(notifications()) { "Enable notifications before scheduling a reminder." }
        check(reminder.due > System.currentTimeMillis()) { "The selected time has passed." }
        dao.addReminder(reminder)
        try {
            schedule(reminder)
        } catch (error: Exception) {
            withContext(NonCancellable) { dao.removeReminder(reminder.id) }
            throw error
        }
    }

    @SuppressLint("ScheduleExactAlarm")
    private fun schedule(reminder: Reminder) {
        if (reminder.exact) {
            check(exactAccess()) { "Exact alarm access is off. Choose an approximate reminder." }
            alarm.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, reminder.due, pending(reminder.id))
        } else {
            alarm.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, reminder.due, pending(reminder.id))
        }
    }

    suspend fun recover() {
        for (reminder in dao.pending()) {
            if (!reminder.exact || exactAccess()) {
                try {
                    schedule(reminder)
                } catch (_: SecurityException) {
                    // Permission may be revoked between the check and scheduling.
                } catch (_: IllegalStateException) {
                    // Keep the row so settings can recover after access changes.
                }
            }
        }
    }

    suspend fun remove(id: String) {
        dao.removeReminder(id)
        alarm.cancel(pending(id))
        context.getSystemService(NotificationManager::class.java).cancel(id, 0)
    }

    @SuppressLint("MissingPermission")
    suspend fun deliver(id: String) {
        val reminder = dao.reminder(id) ?: return
        if (dao.markFired(id) != 1 || !notifications()) return
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "JARVIS reminders",
            NotificationManager.IMPORTANCE_DEFAULT))
        val open = PendingIntent.getActivity(context, 0, Intent(context, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE)
        manager.notify(id, 0, Notification.Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.ic_orb).setContentTitle("JARVIS reminder")
            .setContentText(reminder.title).setStyle(Notification.BigTextStyle().bigText(reminder.title))
            .setVisibility(Notification.VISIBILITY_PRIVATE).setAutoCancel(true).setContentIntent(open).build())
    }

    companion object {
        const val DELIVER = "com.demonad112.jarvis.DELIVER"
        const val CHANNEL = "reminders"
    }
}

class ReminderReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val pending = goAsync()
        CoroutineScope(Dispatchers.IO).launch {
            try {
                when (intent.action) {
                    Reminders.DELIVER -> intent.data?.lastPathSegment?.let { Reminders(context).deliver(it) }
                    Intent.ACTION_BOOT_COMPLETED, AlarmManager.ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED ->
                        Reminders(context).recover()
                }
            } finally {
                pending.finish()
            }
        }
    }
}
