package com.demonad112.jarvis

import android.database.sqlite.SQLiteDatabase
import androidx.room.Room
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/** An update keeps the chats of the version before. Uses a database of its own. */
@RunWith(AndroidJUnit4::class)
class DeviceDbUpdateTest {
    private val app = InstrumentationRegistry.getInstrumentation().targetContext
    private val name = "update-check.db"

    @Before @After fun clean() {
        app.deleteDatabase(name)
    }

    @Test fun version2KeepsItsChats() {
        SQLiteDatabase.openOrCreateDatabase(app.getDatabasePath(name).also { it.parentFile?.mkdirs() }, null).use { db ->
            listOf(
                "CREATE TABLE `Chat` (`id` TEXT NOT NULL, `title` TEXT NOT NULL, `created` INTEGER NOT NULL, PRIMARY KEY(`id`))",
                "CREATE TABLE `Line` (`id` INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, `chatId` TEXT NOT NULL, " +
                    "`role` TEXT NOT NULL, `text` TEXT NOT NULL, FOREIGN KEY(`chatId`) REFERENCES `Chat`(`id`) " +
                    "ON UPDATE NO ACTION ON DELETE CASCADE )",
                "CREATE INDEX `index_Line_chatId` ON `Line` (`chatId`)",
                "CREATE TABLE `Reminder` (`id` TEXT NOT NULL, `title` TEXT NOT NULL, `due` INTEGER NOT NULL, " +
                    "`exact` INTEGER NOT NULL, `fired` INTEGER NOT NULL, PRIMARY KEY(`id`))",
                "CREATE TABLE `ListItem` (`id` INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, `listName` TEXT NOT NULL, " +
                    "`text` TEXT NOT NULL, `created` INTEGER NOT NULL)",
                "CREATE INDEX `index_ListItem_listName` ON `ListItem` (`listName`)",
                "CREATE TABLE `CountdownEvent` (`id` TEXT NOT NULL, `title` TEXT NOT NULL, " +
                    "`targetEpochMs` INTEGER NOT NULL, `created` INTEGER NOT NULL, PRIMARY KEY(`id`))",
                "CREATE INDEX `index_CountdownEvent_targetEpochMs` ON `CountdownEvent` (`targetEpochMs`)",
                "INSERT INTO Chat VALUES ('old', 'Before the update', 1)",
                "INSERT INTO Line (chatId, role, text) VALUES ('old', 'model', 'Still here.')"
            ).forEach(db::execSQL)
            db.version = 2
        }

        // Room compares the tables with the classes when it opens, so a wrong migration fails here.
        val db = Room.databaseBuilder(app, DeviceDb::class.java, name).addMigrations(MIGRATION_1_2, MIGRATION_2_3).build()
        try {
            val lines = runBlocking {
                db.dao().addLine(Line(chatId = "old", role = "model", text = "Battery at 80%.", local = true))
                db.dao().recent("old").asReversed()
            }
            assertEquals(listOf("Still here." to false, "Battery at 80%." to true), lines.map { it.text to it.local })
        } finally {
            db.close()
        }
    }
}
