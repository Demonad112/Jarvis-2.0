package com.demonad112.jarvis

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.room.*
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
    val role: String, val text: String)

@Entity
data class Reminder(@PrimaryKey val id: String, val title: String, val due: Long,
    val exact: Boolean, val fired: Boolean = false)

@Dao
interface DeviceDao {
    @Query("SELECT * FROM Chat ORDER BY created DESC") fun chats(): Flow<List<Chat>>
    @Query("SELECT * FROM Line WHERE chatId = :chat ORDER BY id") fun lines(chat: String): Flow<List<Line>>
    @Query("SELECT * FROM Line WHERE chatId = :chat ORDER BY id DESC LIMIT 20")
    suspend fun recent(chat: String): List<Line>
    @Insert suspend fun addChat(chat: Chat)
    @Insert suspend fun addLine(line: Line)
    @Query("DELETE FROM Chat WHERE id = :id") suspend fun deleteChat(id: String)
    @Query("SELECT * FROM Reminder ORDER BY due") fun reminders(): Flow<List<Reminder>>
    @Query("SELECT * FROM Reminder WHERE fired = 0") suspend fun pending(): List<Reminder>
    @Query("SELECT * FROM Reminder WHERE id = :id") suspend fun reminder(id: String): Reminder?
    @Insert suspend fun addReminder(reminder: Reminder)
    @Query("UPDATE Reminder SET fired = 1 WHERE id = :id AND fired = 0") suspend fun markFired(id: String): Int
    @Query("DELETE FROM Reminder WHERE id = :id") suspend fun removeReminder(id: String)
}

@Database(entities = [Chat::class, Line::class, Reminder::class], version = 1, exportSchema = false)
abstract class DeviceDb : RoomDatabase() {
    abstract fun dao(): DeviceDao
    companion object {
        @Volatile private var instance: DeviceDb? = null
        fun open(context: Context): DeviceDb = instance ?: synchronized(this) {
            instance ?: Room.databaseBuilder(context.applicationContext, DeviceDb::class.java,
                "jarvis.db").build().also { instance = it }
        }
    }
}

class KeyVault(context: Context) {
    private val prefs = context.getSharedPreferences("credential", Context.MODE_PRIVATE)
    private val alias = "jarvis_provider_v1"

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
