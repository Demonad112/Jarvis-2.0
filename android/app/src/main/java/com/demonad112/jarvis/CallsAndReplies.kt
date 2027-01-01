package com.demonad112.jarvis

import android.Manifest
import android.app.ActivityOptions
import android.app.Notification
import android.app.PendingIntent
import android.app.Person
import android.app.RemoteInput
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Parcelable
import android.service.notification.StatusBarNotification
import android.telecom.TelecomManager
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withTimeoutOrNull
import java.util.Locale

// ---- Incoming calls ----

internal enum class CallChoice { Answer, Decline }

/** [answer] and [decline] do it and say what happened. Only [IncomingCalls.choose] may run them. */
internal class RingingCall(
    val id: Long,
    val key: String,
    val caller: String,
    val app: String?,
    val answer: () -> String,
    val decline: () -> String
) {
    val announcement get() = "$caller is calling${app?.let { " on $it" }.orEmpty()}."
}

/** The call that is ringing now, as its notification shows it. */
internal object IncomingCalls {
    private val current = MutableStateFlow<RingingCall?>(null)
    val ringing = current.asStateFlow()
    private var lastId = 0L

    /** The same call keeps its id when its notification is only updated. Another caller is a new question. */
    @Synchronized
    fun ring(key: String, caller: String, app: String?, answer: () -> String, decline: () -> String) {
        val now = current.value
        val id = if (now != null && now.key == key && now.caller == caller) now.id else ++lastId
        current.value = RingingCall(id, key, caller, app, answer, decline)
    }

    @Synchronized
    fun ended(key: String) {
        if (current.value?.key == key) current.value = null
    }

    @Synchronized
    fun clear() {
        current.value = null
    }

    /** Does nothing without a choice, or when the call the person was asked about no longer rings. */
    fun choose(id: Long, choice: CallChoice?): String? {
        if (choice == null) return null
        val call = current.value?.takeIf { it.id == id } ?: return "That call is no longer ringing."
        return if (choice == CallChoice.Answer) call.answer() else call.decline()
    }
}

private val answerWords = setOf("answer", "answer it", "answer the call", "answer the phone", "pick up", "pick it up",
    "accept", "accept it", "accept the call", "yes answer", "yes answer it")
private val declineWords = setOf("decline", "decline it", "decline the call", "reject", "reject it", "reject the call",
    "deny", "deny it", "deny the call", "hang up", "no decline", "no decline it")

/** Only a whole phrase counts, so "don't answer" or a stray "yes" never decides about a call. */
internal fun callChoice(text: String): CallChoice? {
    val phrase = text.lowercase(Locale.US).replace(Regex("[^a-z' ]"), " ").replace(Regex(" +"), " ").trim()
        .replace(Regex("^(?:(?:hey |hi |ok |okay )?jarvis )?(?:please )?"), "").removeSuffix(" please")
    return when (phrase) {
        in answerWords -> CallChoice.Answer
        in declineWords -> CallChoice.Decline
        else -> null
    }
}

private val answerTitles = setOf("answer", "accept", "answer call", "accept call")
private val declineTitles = setOf("decline", "reject", "decline call", "reject call")

/** The place of the answer or decline button among a call notification's button titles. */
internal fun callButton(titles: List<String>, choice: CallChoice): Int? {
    val wanted = if (choice == CallChoice.Answer) answerTitles else declineTitles
    return titles.indexOfFirst { it.trim().lowercase(Locale.US) in wanted }.takeIf { it >= 0 }
}

/**
 * [callType] is Android's own mark on a call notification: 0 unknown, 1 incoming, 2 ongoing, 3 screening.
 * [phoneAppRings] is for a phone app that shows its full ringing screen without buttons Android can name.
 */
internal fun isIncomingCall(
    category: String?, callType: Int, canAnswer: Boolean, canDecline: Boolean, phoneAppRings: Boolean
): Boolean = when (callType) {
    1 -> true
    0 -> category == "call" && ((canAnswer && canDecline) || phoneAppRings)
    else -> false
}

// ---- Replies to messages ----

/** A conversation whose notification has a reply field. [send] gives the text to that app. */
internal class ReplyTarget(
    val key: String, val app: String, val conversation: String, val send: (String) -> Boolean
) {
    val label get() = "$conversation ($app)"
}

internal object ReplyTargets {
    private val items = ArrayDeque<ReplyTarget>()

    @Synchronized
    fun record(target: ReplyTarget) {
        items.removeAll { it.key == target.key }
        items.addFirst(target)
        while (items.size > 30) items.removeLast()
    }

    @Synchronized
    fun remove(key: String) {
        items.removeAll { it.key == key }
    }

    @Synchronized
    fun snapshot(): List<ReplyTarget> = items.toList()
}

internal data class NotificationButton(val semantic: Int, val freeText: Boolean)

/** The button that takes a written reply. Without Android's reply mark, only a message's text field counts. */
internal fun replyButton(buttons: List<NotificationButton>, isMessage: Boolean): Int? {
    val marked = buttons.indexOfFirst { it.freeText && it.semantic == Notification.Action.SEMANTIC_ACTION_REPLY }
    if (marked >= 0) return marked
    return buttons.indexOfFirst { it.freeText }.takeIf { it >= 0 && isMessage }
}

internal sealed interface ReplyPick {
    class Found(val target: ReplyTarget) : ReplyPick
    class Problem(val message: String) : ReplyPick
}

private fun words(text: String) =
    text.lowercase(Locale.getDefault()).split(Regex("[^\\p{L}\\p{N}]+")).filter(String::isNotEmpty)

/** Finds the one conversation the person means. Never guesses between two. Newest first in [targets]. */
internal fun pickReply(targets: List<ReplyTarget>, person: String, app: String?): ReplyPick {
    val wanted = words(person)
    val inApp = targets.filter { app == null || it.app.contains(app, ignoreCase = true) }.distinctBy { it.label }
    val exact = inApp.filter { words(it.conversation) == wanted }
    val found = exact.ifEmpty { inApp.filter { wanted.isNotEmpty() && words(it.conversation).containsAll(wanted) } }
    return when (found.size) {
        1 -> ReplyPick.Found(found[0])
        0 -> ReplyPick.Problem(
            "There is no open message from $person that can be answered. A new draft is possible instead."
        )
        else -> ReplyPick.Problem("Ask which one is meant: ${found.take(5).joinToString(", ") { it.label }}.")
    }
}

internal fun sendReply(action: Action.ReplyMessage): String {
    val target = action.target ?: return "The reply was not sent."
    return if (target.send(action.text)) "Gave your reply to ${target.app} for ${target.conversation}."
    else "The reply was not sent: the message from ${target.conversation} is no longer open."
}

// ---- Starting a call ----

/** Digits with an optional +, or null. Codes such as *21*…# change phone settings, so they never pass. */
internal fun dialableNumber(raw: String): String? {
    val clean = raw.trim()
    if (!Regex("\\+?[0-9 ().\\-]+").matches(clean)) return null
    val digits = clean.filter(Char::isDigit)
    return digits.takeIf { it.length in 3..15 }?.let { if (clean.startsWith("+")) "+$it" else it }
}

internal fun startCall(context: Context, action: Action.StartCall, launch: (Intent) -> Boolean): String {
    if (action.channel == CommsChannel.WhatsApp) {
        val chat = Intent(Intent.ACTION_VIEW, Uri.parse("https://wa.me/${action.number.filter(Char::isDigit)}"))
        return if (launch(chat)) "Opened the WhatsApp chat with ${action.name}. WhatsApp doesn't let other apps " +
            "start a call, so tap its call button."
        else "WhatsApp could not be opened."
    }
    val number = Uri.fromParts("tel", action.number, null)
    if (context.checkSelfPermission(Manifest.permission.CALL_PHONE) == PERMISSION_GRANTED &&
        launch(Intent(Intent.ACTION_CALL, number))
    ) return "Calling ${action.name}."
    return if (launch(Intent(Intent.ACTION_DIAL, number))) "Opened the dialer for ${action.name}; tap call there. " +
        "To let JARVIS place calls, allow Make calls under Settings, Phone access."
    else "No phone app could be opened."
}

// ---- Reading notifications ----

/** Notices a ringing call or a message that can be answered. Nothing is pressed here. */
internal fun noticeCallOrMessage(context: Context, item: StatusBarNotification) {
    val notification = item.notification ?: return
    if (item.packageName == context.packageName) return
    noticeCall(context, item, notification)
    noticeMessage(context, item, notification)
}

internal fun forgetCallOrMessage(key: String) {
    IncomingCalls.ended(key)
    ReplyTargets.remove(key)
}

private fun outsideName(text: CharSequence?): String? =
    text?.toString()?.replace(Regex("\\s+"), " ")?.trim()?.take(60)?.takeIf(String::isNotEmpty)

internal fun appLabel(context: Context, packageName: String): String = try {
    val packages = context.packageManager
    packages.getApplicationLabel(packages.getApplicationInfo(packageName, 0)).toString()
} catch (_: PackageManager.NameNotFoundException) {
    packageName.substringAfterLast('.')
}

@Suppress("DEPRECATION")
private fun noticeCall(context: Context, item: StatusBarNotification, notification: Notification) {
    val extras = notification.extras
    val buttons = notification.actions.orEmpty()
    val titles = buttons.map { it.title?.toString().orEmpty() }
    // Any app can post a notification, so nothing in it is trusted to have the right type.
    fun intent(extra: String, choice: CallChoice): PendingIntent? =
        extras.getParcelable<Parcelable>(extra) as? PendingIntent ?: callButton(titles, choice)?.let { buttons[it].actionIntent }

    val answer = intent("android.answerIntent", CallChoice.Answer)
    val decline = intent("android.declineIntent", CallChoice.Decline)
    val telecom = context.getSystemService(TelecomManager::class.java)
    // Samsung shows calls from a package of its own, not from the default phone app.
    val phoneApp = item.packageName == telecom?.defaultDialerPackage || item.packageName.endsWith(".incallui")
    if (!isIncomingCall(notification.category, extras.getInt("android.callType", 0), answer != null, decline != null,
            phoneApp && notification.fullScreenIntent != null)
    ) {
        IncomingCalls.ended(item.key)
        return
    }
    fun act(intent: PendingIntent?, choice: CallChoice): () -> String = {
        when {
            intent != null && press(context, intent) -> if (choice == CallChoice.Answer) "Answering." else "Call declined."
            phoneApp -> pressInTelecom(context, telecom, choice)
            else -> "This app doesn't let JARVIS do that. Use its own buttons."
        }
    }
    IncomingCalls.ring(
        key = item.key,
        caller = outsideName((extras.getParcelable<Parcelable>("android.callPerson") as? Person)?.name)
            ?: outsideName(extras.getCharSequence("android.title")) ?: "Someone",
        app = if (phoneApp) null else appLabel(context, item.packageName),
        answer = act(answer, CallChoice.Answer),
        decline = act(decline, CallChoice.Decline)
    )
}

/** For ordinary phone calls only, when the notification has no usable button. */
@Suppress("DEPRECATION")
private fun pressInTelecom(context: Context, telecom: TelecomManager?, choice: CallChoice): String {
    if (telecom == null || context.checkSelfPermission(Manifest.permission.ANSWER_PHONE_CALLS) != PERMISSION_GRANTED) {
        return "Allow Answer calls under Settings, Phone access first, or use the phone's own buttons."
    }
    return try {
        if (choice == CallChoice.Answer) {
            telecom.acceptRingingCall()
            "Answering."
        } else if (telecom.endCall()) "Call declined." else "Android didn't decline the call. Use the phone's own buttons."
    } catch (_: SecurityException) {
        "Android didn't allow that. Use the phone's own buttons."
    }
}

private fun noticeMessage(context: Context, item: StatusBarNotification, notification: Notification) {
    val buttons = notification.actions.orEmpty().toList() + Notification.WearableExtender(notification).actions
    val index = replyButton(
        buttons.map { button ->
            NotificationButton(button.semanticAction, button.remoteInputs.orEmpty().any { it.allowFreeFormInput })
        },
        isMessage = notification.category == Notification.CATEGORY_MESSAGE
    )
    val conversation = outsideName(notification.extras.getCharSequence("android.conversationTitle"))
        ?: outsideName(notification.extras.getCharSequence("android.title"))
    if (index == null || conversation == null) {
        ReplyTargets.remove(item.key)
        return
    }
    val button = buttons[index]
    ReplyTargets.record(
        ReplyTarget(item.key, appLabel(context, item.packageName), conversation) { text ->
            val inputs = button.remoteInputs.orEmpty()
            val field = inputs.first { it.allowFreeFormInput }
            val filled = Intent().addFlags(Intent.FLAG_RECEIVER_FOREGROUND)
            RemoteInput.addResultsToIntent(inputs, filled, Bundle().apply { putCharSequence(field.resultKey, text) })
            RemoteInput.setResultsSource(filled, RemoteInput.SOURCE_FREE_FORM_INPUT)
            button.actionIntent != null && press(context, button.actionIntent, filled)
        }
    )
}

/** Presses a notification's button. False if the notification is gone. */
@Suppress("DEPRECATION")
private fun press(context: Context, button: PendingIntent, filled: Intent? = null): Boolean = try {
    // From Android 14, the app in front must allow the button to open the other app's screen.
    val options = if (Build.VERSION.SDK_INT < 34) null else ActivityOptions.makeBasic()
        .setPendingIntentBackgroundActivityStartMode(ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED)
        .toBundle()
    button.send(context, 0, filled, null, null, null, options)
    true
} catch (_: PendingIntent.CanceledException) {
    false
}

// ---- The question on screen ----

/** Says who is calling, listens once for "answer" or "decline", and shows the same choice as buttons. */
@Composable
internal fun IncomingCallPrompt(
    voice: VoiceSession,
    say: (String) -> Unit,
    canListen: () -> Boolean,
    listen: (heard: (String) -> Unit) -> Unit,
    report: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    val ringing by IncomingCalls.ringing.collectAsState()
    var hidden by remember { mutableStateOf(0L) }
    val call = ringing?.takeIf { it.id != hidden } ?: return
    fun choose(choice: CallChoice?) {
        IncomingCalls.choose(call.id, choice)?.let(report)
        if (choice != null) hidden = call.id
    }

    var listening by remember(call.id) { mutableStateOf(false) }
    LaunchedEffect(call.id) {
        say("${call.announcement} Answer or decline?")
        withTimeoutOrNull(15_000) { snapshotFlow { voice.playbackPending }.first { !it } }
        if (!canListen()) return@LaunchedEffect
        listening = true
        listen { text ->
            listening = false
            val choice = callChoice(text)
            if (choice == null) report("Say answer or decline, or tap a button.") else choose(choice)
        }
    }
    DisposableEffect(call.id) {
        onDispose { if (listening) voice.cancelCapture() }
    }

    val shape = RoundedCornerShape(10.dp)
    Column(
        modifier.fillMaxWidth().background(Color(0xFA2C261E), shape).border(1.dp, Color(0xFF816C4F), shape)
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Text(call.announcement, style = MaterialTheme.typography.titleMedium, color = F2Text, fontWeight = FontWeight.SemiBold)
        Text("Say answer or decline, or tap.", style = MaterialTheme.typography.bodyMedium, color = Color(0xFFE5D6BD))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End, verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = { hidden = call.id }) { Text("Let it ring", color = Quiet) }
            TextButton(onClick = { choose(CallChoice.Decline) }) { Text("Decline", color = F2Rose) }
            Spacer(Modifier.width(4.dp))
            Button(
                onClick = { choose(CallChoice.Answer) },
                shape = RoundedCornerShape(7.dp),
                colors = ButtonDefaults.buttonColors(containerColor = Amber, contentColor = Color(0xFF1B150C))
            ) { Text("Answer", fontWeight = FontWeight.SemiBold) }
        }
    }
}
