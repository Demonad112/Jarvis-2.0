package com.demonad112.jarvis

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.room.*
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase
import kotlinx.coroutines.flow.Flow
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

@Entity
data class Chat(@PrimaryKey val id: String, val title: String, val created: Long)

@Entity(
    foreignKeys = [ForeignKey(entity = Chat::class, parentColumns = ["id"],
        childColumns = ["chatId"], onDelete = ForeignKey.CASCADE)],
    indices = [Index("chatId")]
)
data class Line(@PrimaryKey(autoGenerate = true) val id: Long = 0, val chatId: String,
    val role: String, val text: String,
    /** Made on the phone, so Read aloud does not send it out either. */
    @ColumnInfo(defaultValue = "0") val local: Boolean = false)

@Entity
data class Reminder(@PrimaryKey val id: String, val title: String, val due: Long,
    val exact: Boolean, val fired: Boolean = false)

@Entity(indices = [Index("listName")])
data class ListItem(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val listName: String,
    val text: String,
    val created: Long
)

@Entity(indices = [Index("targetEpochMs")])
data class CountdownEvent(
    @PrimaryKey val id: String,
    val title: String,
    val targetEpochMs: Long,
    val created: Long
)

@Dao
interface DeviceDao {
    @Query("SELECT * FROM Chat ORDER BY created DESC") fun chats(): Flow<List<Chat>>
    @Query("SELECT * FROM Line WHERE chatId = :chat ORDER BY id") fun lines(chat: String): Flow<List<Line>>
    @Query("SELECT * FROM Line WHERE chatId = :chat ORDER BY id DESC LIMIT 20")
    suspend fun recent(chat: String): List<Line>
    @Insert suspend fun addChat(chat: Chat)
    @Insert suspend fun addLine(line: Line): Long
    @Query("DELETE FROM Chat WHERE id = :id") suspend fun deleteChat(id: String)
    @Query("SELECT * FROM Reminder ORDER BY due") fun reminders(): Flow<List<Reminder>>
    @Query("SELECT * FROM Reminder WHERE fired = 0") suspend fun pending(): List<Reminder>
    @Query("SELECT * FROM Reminder WHERE id = :id") suspend fun reminder(id: String): Reminder?
    @Insert suspend fun addReminder(reminder: Reminder)
    @Query("UPDATE Reminder SET fired = 1 WHERE id = :id AND fired = 0") suspend fun markFired(id: String): Int
    @Query("DELETE FROM Reminder WHERE id = :id") suspend fun removeReminder(id: String)

    // Tier 1 personal lists (shopping / work / todo)
    @Query("SELECT * FROM ListItem WHERE listName = :listName ORDER BY id")
    suspend fun listItems(listName: String): List<ListItem>
    @Query("SELECT DISTINCT listName FROM ListItem ORDER BY listName")
    suspend fun listNames(): List<String>
    @Query("SELECT * FROM ListItem ORDER BY listName, id")
    suspend fun allListItems(): List<ListItem>
    @Insert suspend fun addListItem(item: ListItem): Long
    @Query("DELETE FROM ListItem WHERE listName = :listName AND LOWER(text) = LOWER(:text)")
    suspend fun removeListItem(listName: String, text: String): Int
    @Query("DELETE FROM ListItem WHERE listName = :listName")
    suspend fun clearList(listName: String): Int

    // Tier 1 countdown events
    @Query("SELECT * FROM CountdownEvent ORDER BY targetEpochMs")
    suspend fun countdowns(): List<CountdownEvent>
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun addCountdown(event: CountdownEvent)
    @Query("DELETE FROM CountdownEvent WHERE LOWER(title) = LOWER(:title)")
    suspend fun removeCountdown(title: String): Int
}

internal val MIGRATION_1_2 = object : Migration(1, 2) {
    override fun migrate(db: SupportSQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS `ListItem` (" +
                "`id` INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, " +
                "`listName` TEXT NOT NULL, " +
                "`text` TEXT NOT NULL, " +
                "`created` INTEGER NOT NULL)"
        )
        db.execSQL(
            "CREATE INDEX IF NOT EXISTS `index_ListItem_listName` ON `ListItem` (`listName`)"
        )
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS `CountdownEvent` (" +
                "`id` TEXT NOT NULL, " +
                "`title` TEXT NOT NULL, " +
                "`targetEpochMs` INTEGER NOT NULL, " +
                "`created` INTEGER NOT NULL, " +
                "PRIMARY KEY(`id`))"
        )
        db.execSQL(
            "CREATE INDEX IF NOT EXISTS `index_CountdownEvent_targetEpochMs` ON `CountdownEvent` (`targetEpochMs`)"
        )
    }
}

internal val MIGRATION_2_3 = object : Migration(2, 3) {
    override fun migrate(db: SupportSQLiteDatabase) {
        db.execSQL("ALTER TABLE `Line` ADD COLUMN `local` INTEGER NOT NULL DEFAULT 0")
    }
}

@Database(
    entities = [Chat::class, Line::class, Reminder::class, ListItem::class, CountdownEvent::class],
    version = 3,
    exportSchema = false
)
abstract class DeviceDb : RoomDatabase() {
    abstract fun dao(): DeviceDao
    companion object {
        @Volatile private var instance: DeviceDb? = null
        fun open(context: Context): DeviceDb = instance ?: synchronized(this) {
            instance ?: Room.databaseBuilder(context.applicationContext, DeviceDb::class.java, "jarvis.db")
                .addMigrations(MIGRATION_1_2, MIGRATION_2_3)
                .build()
                .also { instance = it }
        }
    }
}

open class SecretVault(
    context: Context,
    prefName: String,
    private val alias: String
) {
    private val prefs = context.getSharedPreferences(prefName, Context.MODE_PRIVATE)

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(alias, null) as? SecretKey)?.let { return it }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").run {
            init(KeyGenParameterSpec.Builder(alias,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
            generateKey()
        }
    }

    @Synchronized fun save(value: String) {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val encrypted = cipher.doFinal(value.toByteArray(Charsets.UTF_8))
        check(prefs.edit().putString("iv", Base64.encodeToString(cipher.iv, Base64.NO_WRAP))
            .putString("value", Base64.encodeToString(encrypted, Base64.NO_WRAP)).commit())
    }

    @Synchronized fun read(): String? {
        val value = prefs.getString("value", null) ?: return null
        val iv = Base64.decode(prefs.getString("iv", "") ?: "", Base64.NO_WRAP)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, iv))
        return cipher.doFinal(Base64.decode(value, Base64.NO_WRAP)).toString(Charsets.UTF_8)
    }

    @Synchronized fun clear() {
        check(prefs.edit().clear().commit())
        KeyStore.getInstance("AndroidKeyStore").apply { load(null); deleteEntry(alias) }
    }
}

class KeyVault(context: Context) : SecretVault(context, "credential", "jarvis_provider_v1")

internal class ApprovalPrefs(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun readEnabledCategories(): Set<ApprovalCategory> {
        val raw = prefs.getStringSet(KEY_AUTO_APPROVE_CATEGORIES, emptySet()).orEmpty()
        val byName = ApprovalCategory.entries.associateBy { it.name }
        val parsed = raw.mapNotNullTo(mutableSetOf()) { byName[it] }
        return sanitizeAutoApproveCategories(parsed)
    }

    fun writeEnabledCategories(categories: Set<ApprovalCategory>) {
        val sanitized = sanitizeAutoApproveCategories(categories)
        prefs.edit()
            .putStringSet(KEY_AUTO_APPROVE_CATEGORIES, sanitized.mapTo(mutableSetOf()) { it.name })
            .apply()
    }

    fun readVoiceOnly(): Boolean = prefs.getBoolean(KEY_AUTO_APPROVE_VOICE_ONLY, true)

    fun writeVoiceOnly(voiceOnly: Boolean) {
        prefs.edit().putBoolean(KEY_AUTO_APPROVE_VOICE_ONLY, voiceOnly).apply()
    }

    companion object {
        private const val PREFS_NAME = "jarvis_approval_policy"
        const val KEY_AUTO_APPROVE_CATEGORIES = "auto_approve_categories"
        const val KEY_AUTO_APPROVE_VOICE_ONLY = "auto_approve_voice_only"
    }
}
