package com.demonad112.jarvis

import android.Manifest
import android.app.Notification
import android.content.ContentUris
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.net.Uri
import android.os.Build
import android.provider.CalendarContract
import android.provider.ContactsContract
import android.provider.DocumentsContract
import android.provider.OpenableColumns
import android.provider.Settings
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.Call
import okhttp3.Callback
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.text.DateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

internal data class CapturedNotification(
    val key: String,
    val appPackage: String,
    val title: String,
    val text: String,
    val postedAt: Long,
    /** True for the line an app puts above its grouped notifications. */
    val groupSummary: Boolean = false
)

internal object NotificationInbox {
    const val MAX_ITEMS = 30
    private val items = ArrayDeque<CapturedNotification>()

    @Synchronized
    fun record(entry: CapturedNotification) {
        items.removeAll { it.key == entry.key }
        items.addFirst(entry)
        while (items.size > MAX_ITEMS) items.removeLast()
    }

    @Synchronized
    fun remove(key: String) {
        items.removeAll { it.key == key }
    }

    @Synchronized
    fun snapshot(limit: Int = 10): List<CapturedNotification> = items.take(limit.coerceIn(1, MAX_ITEMS))

    @Synchronized
    fun clear() = items.clear()
}

class JarvisNotificationListener : NotificationListenerService() {
    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        val item = sbn ?: return
        runCatching { noticeCallOrMessage(this, item) }
        if (item.isOngoing) return
        val extras = item.notification?.extras ?: return
        val title = extras.getCharSequence("android.title")?.toString()?.trim().orEmpty()
        val text = (extras.getCharSequence("android.bigText")
            ?: extras.getCharSequence("android.text"))?.toString()?.trim().orEmpty()
        if (title.isEmpty() && text.isEmpty()) return
        NotificationInbox.record(
            CapturedNotification(
                key = item.key,
                groupSummary = item.notification.flags and Notification.FLAG_GROUP_SUMMARY != 0,
                appPackage = item.packageName.orEmpty(),
                title = title.take(120),
                text = text.take(300),
                postedAt = item.postTime
            )
        )
        NotificationAlerts.onPosted(this, item, title, text)
    }

    override fun onNotificationRemoved(sbn: StatusBarNotification?) {
        sbn?.key?.let(NotificationInbox::remove)
        sbn?.key?.let(::forgetCallOrMessage)
        sbn?.key?.let(NotificationAlerts::onRemoved)
    }

    override fun onListenerConnected() {
        // Messages that came before JARVIS started can be answered too.
        runCatching { activeNotifications.orEmpty().sortedBy { it.postTime } }.getOrDefault(emptyList())
            .forEach { runCatching { noticeCallOrMessage(this, it) } }
    }

    override fun onListenerDisconnected() = IncomingCalls.clear()
}

internal fun isNotificationListenerEnabled(context: Context): Boolean {
    val enabled = Settings.Secure.getString(context.contentResolver, "enabled_notification_listeners")
        .orEmpty()
    return enabled.contains(context.packageName)
}

internal fun restrictedSettingsHelperHint(sdkInt: Int = Build.VERSION.SDK_INT): String =
    if (sdkInt >= 33) {
        "On Android 13–15, if Notification Access is grayed out for sideloaded APKs: " +
            "open App Info → tap the top-right ⋮ menu → Allow restricted settings, then return to Notification Access."
    } else {
        "Enable Notification Access for JARVIS in Android Settings."
    }

internal fun readRecentNotifications(context: Context, limit: Int): String {
    if (!isNotificationListenerEnabled(context)) {
        return "Notification access is off. ${restrictedSettingsHelperHint()}"
    }
    val list = NotificationInbox.snapshot(limit)
    if (list.isEmpty()) return "No recent notifications captured."
    return list.joinToString("\n") { n ->
        val header = listOf(n.appPackage.substringAfterLast('.'), n.title)
            .filter(String::isNotBlank)
            .joinToString(" — ")
        if (n.text.isNotBlank()) "$header: ${n.text}" else header
    }
}

internal fun readCalendarEvents(context: Context, daysAhead: Int): String {
    if (context.checkSelfPermission(Manifest.permission.READ_CALENDAR) != PERMISSION_GRANTED) {
        return "Calendar permission is not granted. Allow it under System, Settings, Phone access."
    }
    val now = System.currentTimeMillis()
    val end = now + daysAhead.coerceIn(1, 30) * 86_400_000L
    val uriBuilder = CalendarContract.Instances.CONTENT_URI.buildUpon()
    ContentUris.appendId(uriBuilder, now)
    ContentUris.appendId(uriBuilder, end)
    val projection = arrayOf(
        CalendarContract.Instances.TITLE,
        CalendarContract.Instances.BEGIN,
        CalendarContract.Instances.EVENT_LOCATION
    )
    val fmt = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT)
    val results = mutableListOf<String>()
    runCatching {
        context.contentResolver.query(
            uriBuilder.build(),
            projection,
            null,
            null,
            "${CalendarContract.Instances.BEGIN} ASC"
        )?.use { cursor ->
            while (cursor.moveToNext() && results.size < 10) {
                val title = cursor.getString(0)?.trim().takeIf { !it.isNullOrBlank() } ?: "Untitled event"
                val begin = cursor.getLong(1)
                val loc = cursor.getString(2)?.trim().takeIf { !it.isNullOrBlank() }
                val locPart = loc?.let { " @ $it" }.orEmpty()
                results += "${fmt.format(Date(begin))}: $title$locPart"
            }
        }
    }.onFailure {
        return "Could not read Android calendar events."
    }
    return if (results.isEmpty()) "No upcoming calendar events in the next $daysAhead day(s)."
    else results.joinToString("\n")
}

internal fun calendarInsertIntent(title: String, startEpochMs: Long?, location: String?): Intent =
    Intent(Intent.ACTION_INSERT).apply {
        data = CalendarContract.Events.CONTENT_URI
        putExtra(CalendarContract.Events.TITLE, title)
        if (startEpochMs != null) {
            putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, startEpochMs)
            putExtra(CalendarContract.EXTRA_EVENT_END_TIME, startEpochMs + 3_600_000L)
        }
        if (!location.isNullOrBlank()) {
            putExtra(CalendarContract.Events.EVENT_LOCATION, location)
        }
    }

internal fun lookupContacts(context: Context, query: String): String {
    if (context.checkSelfPermission(Manifest.permission.READ_CONTACTS) != PERMISSION_GRANTED) {
        return "Contacts permission is not granted. Allow it under System, Settings, Phone access."
    }
    val clean = query.trim()
    if (clean.isEmpty()) return "Provide a name to look up in contacts."
    val matches = linkedMapOf<String, MutableList<String>>()
    val pattern = "%$clean%"

    runCatching {
        context.contentResolver.query(
            ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
            arrayOf(
                ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
                ContactsContract.CommonDataKinds.Phone.NUMBER
            ),
            "${ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME} LIKE ?",
            arrayOf(pattern),
            "${ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME} ASC"
        )?.use { c ->
            while (c.moveToNext() && matches.size < 8) {
                val name = c.getString(0)?.trim().orEmpty()
                val phone = c.getString(1)?.trim().orEmpty()
                if (name.isNotEmpty() && phone.isNotEmpty()) {
                    matches.getOrPut(name) { mutableListOf() }.add(phone)
                }
            }
        }
        context.contentResolver.query(
            ContactsContract.CommonDataKinds.Email.CONTENT_URI,
            arrayOf(
                ContactsContract.CommonDataKinds.Email.DISPLAY_NAME,
                ContactsContract.CommonDataKinds.Email.ADDRESS
            ),
            "${ContactsContract.CommonDataKinds.Email.DISPLAY_NAME} LIKE ?",
            arrayOf(pattern),
            "${ContactsContract.CommonDataKinds.Email.DISPLAY_NAME} ASC"
        )?.use { c ->
            while (c.moveToNext() && matches.size < 8) {
                val name = c.getString(0)?.trim().orEmpty()
                val email = c.getString(1)?.trim().orEmpty()
                if (name.isNotEmpty() && email.isNotEmpty()) {
                    matches.getOrPut(name) { mutableListOf() }.add(email)
                }
            }
        }
    }.onFailure {
        return "Could not query Android contacts."
    }

    if (matches.isEmpty()) return "No contacts found matching \"$clean\"."
    return matches.entries.take(5).joinToString("\n") { (name, values) ->
        "$name: ${values.distinct().joinToString(", ")}"
    }
}

internal fun isAllowedHomeAssistantUrl(rawUrl: String): Boolean {
    val parsed = rawUrl.trim().toHttpUrlOrNull() ?: return false
    if (parsed.scheme == "https") return true
    if (parsed.scheme != "http") return false
    val host = parsed.host.lowercase(Locale.US)
    return host == "localhost" ||
        host.endsWith(".local") ||
        host.startsWith("192.168.") ||
        host.startsWith("10.") ||
        host.startsWith("127.") ||
        Regex("^172\\.(1[6-9]|2[0-9]|3[0-1])\\.").containsMatchIn(host)
}

internal class HomeAssistantClient(
    private val client: OkHttpClient = OkHttpClient.Builder()
        .callTimeout(15, TimeUnit.SECONDS)
        .followRedirects(false)
        .followSslRedirects(false)
        .retryOnConnectionFailure(false)
        .build()
) {
    suspend fun getState(baseUrl: String, token: String, entityId: String?): String {
        val cleanBase = baseUrl.trim().trimEnd('/')
        val cleanToken = token.trim()
        if (!isAllowedHomeAssistantUrl(cleanBase)) {
            throw ProviderError("Configure a valid Home Assistant HTTPS or LAN URL in Settings.")
        }
        if (cleanToken.isEmpty()) {
            throw ProviderError("Add a Home Assistant Long-Lived Access Token in Settings.")
        }
        val endpoint = if (entityId.isNullOrBlank()) "$cleanBase/api/states"
        else "$cleanBase/api/states/${entityId.trim()}"
        val request = Request.Builder()
            .url(endpoint)
            .header("Authorization", "Bearer $cleanToken")
            .get()
            .build()
        val body = execute(request)
        return if (!entityId.isNullOrBlank()) {
            val obj = JSONObject(body)
            val id = obj.optString("entity_id", entityId)
            val state = obj.optString("state", "unknown")
            val name = obj.optJSONObject("attributes")?.optString("friendly_name").takeIf { !it.isNullOrBlank() }
            if (name != null) "$name ($id): $state" else "$id: $state"
        } else {
            val arr = JSONArray(body)
            val summary = (0 until minOf(arr.length(), 12)).mapNotNull { i ->
                val obj = arr.optJSONObject(i) ?: return@mapNotNull null
                val id = obj.optString("entity_id").takeIf(String::isNotBlank) ?: return@mapNotNull null
                val state = obj.optString("state", "unknown")
                "$id=$state"
            }
            if (summary.isEmpty()) "No Home Assistant entities returned."
            else "Home Assistant states (${arr.length()} total, showing ${summary.size}): ${summary.joinToString(", ")}"
        }
    }

    suspend fun callService(
        baseUrl: String,
        token: String,
        domain: String,
        service: String,
        entityId: String?
    ): String {
        val cleanBase = baseUrl.trim().trimEnd('/')
        val cleanToken = token.trim()
        if (!isAllowedHomeAssistantUrl(cleanBase)) {
            throw ProviderError("Configure a valid Home Assistant HTTPS or LAN URL in Settings.")
        }
        if (cleanToken.isEmpty()) {
            throw ProviderError("Add a Home Assistant Long-Lived Access Token in Settings.")
        }
        val payload = JSONObject().apply {
            if (!entityId.isNullOrBlank()) put("entity_id", entityId.trim())
        }
        val request = Request.Builder()
            .url("$cleanBase/api/services/$domain/$service")
            .header("Authorization", "Bearer $cleanToken")
            .post(payload.toString().toRequestBody("application/json".toMediaType()))
            .build()
        execute(request)
        val target = entityId?.let { " on $it" }.orEmpty()
        return "Home Assistant service $domain.$service executed$target."
    }

    private suspend fun execute(request: Request): String = suspendCancellableCoroutine { continuation ->
        val call = client.newCall(request)
        continuation.invokeOnCancellation { call.cancel() }
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                continuation.resumeWithException(ProviderError("Home Assistant is unreachable."))
            }

            override fun onResponse(call: Call, response: Response) {
                val outcome = runCatching {
                    response.use { resp ->
                        if (!resp.isSuccessful) {
                            val msg = when (resp.code) {
                                401, 403 -> "Home Assistant rejected the access token."
                                404 -> "Home Assistant entity or service was not found."
                                else -> "Home Assistant returned HTTP ${resp.code}."
                            }
                            throw ProviderError(msg)
                        }
                        resp.body?.string().orEmpty()
                    }
                }
                outcome.fold(continuation::resume) {
                    continuation.resumeWithException(
                        it as? ProviderError ?: ProviderError("Home Assistant returned an unreadable response.")
                    )
                }
            }
        })
    }
}

internal object ObsidianVaultClient {
    private fun listMarkdownChildren(context: Context, treeUri: Uri): List<Pair<String, Uri>> {
        val docId = DocumentsContract.getTreeDocumentId(treeUri)
        val childrenUri = DocumentsContract.buildChildDocumentsUriUsingTree(treeUri, docId)
        val notes = mutableListOf<Pair<String, Uri>>()
        context.contentResolver.query(
            childrenUri,
            arrayOf(
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_MIME_TYPE
            ),
            null,
            null,
            null
        )?.use { c ->
            while (c.moveToNext()) {
                val id = c.getString(0) ?: continue
                val name = c.getString(1) ?: continue
                val mime = c.getString(2).orEmpty()
                if (mime != DocumentsContract.Document.MIME_TYPE_DIR &&
                    name.endsWith(".md", ignoreCase = true)
                ) {
                    val uri = DocumentsContract.buildDocumentUriUsingTree(treeUri, id)
                    notes += name to uri
                }
            }
        }
        return notes.sortedBy { it.first.lowercase(Locale.US) }
    }

    fun listNotes(context: Context, treeUri: Uri): String = runCatching {
        val notes = listMarkdownChildren(context, treeUri)
        if (notes.isEmpty()) "No Markdown notes found in the selected Obsidian vault root."
        else "Vault notes (${notes.size}): ${notes.take(25).joinToString(", ") { it.first }}"
    }.getOrElse { "Could not read the Obsidian vault folder. Re-select it in Settings." }

    fun readNote(context: Context, treeUri: Uri, noteName: String): String = runCatching {
        val normalized = if (noteName.endsWith(".md", ignoreCase = true)) noteName else "$noteName.md"
        val match = listMarkdownChildren(context, treeUri).firstOrNull { (name, _) ->
            name.equals(normalized, ignoreCase = true) || name.equals(noteName, ignoreCase = true)
        } ?: return "No note named \"$noteName\" found in vault."
        val text = context.contentResolver.openInputStream(match.second)?.bufferedReader()?.use { it.readText() }
            .orEmpty().trim()
        if (text.isEmpty()) "${match.first} is empty." else "${match.first}:\n${text.take(3000)}"
    }.getOrElse { "Could not read note \"$noteName\" from Obsidian vault." }

    fun searchNotes(context: Context, treeUri: Uri, query: String): String = runCatching {
        val needle = query.trim()
        val hits = mutableListOf<String>()
        for ((name, uri) in listMarkdownChildren(context, treeUri)) {
            if (hits.size >= 8) break
            if (name.contains(needle, ignoreCase = true)) {
                hits += name
                continue
            }
            val text = context.contentResolver.openInputStream(uri)?.bufferedReader()?.use { it.readText() }.orEmpty()
            if (text.contains(needle, ignoreCase = true)) {
                hits += name
            }
        }
        if (hits.isEmpty()) "No vault notes matched \"$needle\"."
        else "Matching vault notes: ${hits.joinToString(", ")}."
    }.getOrElse { "Could not search the Obsidian vault." }

    fun appendOrCreateNote(context: Context, treeUri: Uri, noteName: String, content: String): String = runCatching {
        val safeName = noteName.trim().replace('/', '_').replace('\\', '_')
        val fileName = if (safeName.endsWith(".md", ignoreCase = true)) safeName else "$safeName.md"
        val existing = listMarkdownChildren(context, treeUri).firstOrNull { (name, _) ->
            name.equals(fileName, ignoreCase = true)
        }
        if (existing != null) {
            context.contentResolver.openOutputStream(existing.second, "wa")?.bufferedWriter()?.use { writer ->
                writer.append("\n")
                writer.append(content)
            } ?: return "Could not open \"${existing.first}\" for writing."
            "Appended to Obsidian note \"${existing.first}\"."
        } else {
            val parentDocId = DocumentsContract.getTreeDocumentId(treeUri)
            val parentUri = DocumentsContract.buildDocumentUriUsingTree(treeUri, parentDocId)
            val createdUri = DocumentsContract.createDocument(
                context.contentResolver,
                parentUri,
                "text/markdown",
                fileName
            ) ?: return "Could not create note \"$fileName\" in Obsidian vault."
            context.contentResolver.openOutputStream(createdUri, "w")?.bufferedWriter()?.use { writer ->
                writer.write(content)
            }
            "Created Obsidian note \"$fileName\"."
        }
    }.getOrElse { "Could not write to the Obsidian vault. Re-select it in Settings." }
}

internal data class StagedDocument(
    val name: String,
    val mimeType: String,
    val bytes: ByteArray
)

internal fun readStagedDocument(context: Context, uri: Uri, maxBytes: Int = 4 * 1024 * 1024): StagedDocument? {
    val resolver = context.contentResolver
    val mime = resolver.getType(uri)?.takeIf(String::isNotBlank) ?: "application/octet-stream"
    var name = uri.lastPathSegment?.substringAfterLast('/') ?: "document"
    resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
        if (c.moveToFirst()) {
            c.getString(0)?.takeIf(String::isNotBlank)?.let { name = it }
        }
    }
    val bytes = resolver.openInputStream(uri)?.use { input ->
        val raw = input.readBytes()
        if (raw.size > maxBytes) return null
        raw
    } ?: return null
    if (bytes.isEmpty()) return null
    return StagedDocument(name = name.take(120), mimeType = mime, bytes = bytes)
}
