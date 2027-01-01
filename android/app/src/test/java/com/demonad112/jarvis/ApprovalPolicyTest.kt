package com.demonad112.jarvis

import org.junit.Assert.*
import org.junit.Test

class ApprovalPolicyTest {
    @Test fun actionsMapToExpectedApprovalCategoriesAndKeepRequiresApproval() {
        val readOnlyActions = listOf(
            Action.Battery,
            Action.WebSearch("calgary"),
            Action.WeatherReport("Calgary"),
            Action.DeviceTelemetry,
            Action.ContactsLookup("Alex"),
            Action.NotificationReader(5),
            Action.DocumentReview("Summarize"),
            Action.ListManager(ListOp.Read, "shopping", null),
            Action.ListManager(ListOp.List, "", null),
            Action.CountdownEvents(CountdownOp.Read, null, null),
            Action.CalendarControl(CalendarOp.Read, 7, null, null, null),
            Action.HomeAssistant(HomeAssistantOp.States, "light.office", null, null),
            Action.ObsidianVault(ObsidianOp.List, null, null, null),
            Action.ObsidianVault(ObsidianOp.Read, "Daily.md", null, null),
            Action.ObsidianVault(ObsidianOp.Search, null, "jarvis", null)
        )
        readOnlyActions.forEach { action ->
            assertFalse(action.requiresApproval)
            assertEquals(ApprovalCategory.ReadOnly, action.approvalCategory)
        }

        val hardwareActions = listOf(
            Action.DeviceControl(DeviceControlTarget.Flashlight, "on"),
            Action.DeviceControl(DeviceControlTarget.Volume, "50"),
            Action.DeviceControl(DeviceControlTarget.Dnd, "on"),
            Action.DeviceControl(DeviceControlTarget.Brightness, "80"),
            Action.MediaControl(MediaService.Media, MediaCommand.Pause, null),
            Action.MediaControl(MediaService.Media, MediaCommand.Next, null),
            Action.MediaControl(MediaService.Media, MediaCommand.Previous, null)
        )
        hardwareActions.forEach { action ->
            assertTrue(action.requiresApproval)
            assertEquals(ApprovalCategory.HardwareControls, action.approvalCategory)
        }

        val alarmAndReminderActions = listOf(
            Action.Remind("Tea", 5),
            Action.SetAlarmOrTimer(AlarmKind.Alarm, 7, 30, null, "Gym"),
            Action.SetAlarmOrTimer(AlarmKind.Timer, null, null, 300, "Tea")
        )
        alarmAndReminderActions.forEach { action ->
            assertTrue(action.requiresApproval)
            assertEquals(ApprovalCategory.AlarmsAndReminders, action.approvalCategory)
        }

        val listAndCountdownMutations = listOf(
            Action.ListManager(ListOp.Add, "shopping", "Milk"),
            Action.ListManager(ListOp.Remove, "shopping", "Milk"),
            Action.ListManager(ListOp.Clear, "shopping", null),
            Action.CountdownEvents(CountdownOp.Add, "Trip", "2027-06-01"),
            Action.CountdownEvents(CountdownOp.Remove, "Trip", null)
        )
        listAndCountdownMutations.forEach { action ->
            assertTrue(action.requiresApproval)
            assertEquals(ApprovalCategory.ListsAndCountdowns, action.approvalCategory)
        }

        val appLaunchActions = listOf(
            Action.OpenApp("Spotify"),
            Action.Maps("Coffee"),
            Action.SettingsScreen,
            Action.MediaControl(MediaService.YouTube, MediaCommand.Search, "lofi"),
            Action.MediaControl(MediaService.Spotify, MediaCommand.Play, "focus")
        )
        appLaunchActions.forEach { action ->
            assertTrue(action.requiresApproval)
            assertEquals(ApprovalCategory.AppLaunch, action.approvalCategory)
        }

        val outboundLockedActions = listOf(
            Action.CommsDraft(CommsChannel.Sms, "+14035550199", null, "Hi"),
            Action.CommsDraft(CommsChannel.WhatsApp, "+14035550199", null, "Hi"),
            Action.CommsDraft(CommsChannel.Email, "alex@example.com", "Hi", "Body"),
            Action.CommsDraft(CommsChannel.Call, "+14035550199", null, null),
            Action.Draft("Share text"),
            Action.CalendarControl(CalendarOp.Create, null, "Dentist", "2027-02-01T14:00:00", null),
            Action.HomeAssistant(HomeAssistantOp.CallService, "light.office", "light", "turn_on"),
            Action.ObsidianVault(ObsidianOp.Append, "Inbox.md", null, "- Item")
        )
        outboundLockedActions.forEach { action ->
            assertTrue(action.requiresApproval)
            assertEquals(ApprovalCategory.OutboundLocked, action.approvalCategory)
        }
    }

    @Test fun defaultEmptyCategoriesKeepAllMutatingActionsAskFirst() {
        val flashlight = Action.DeviceControl(DeviceControlTarget.Flashlight, "on")
        assertTrue(
            shouldAutoApprove(
                action = Action.Battery,
                enabledCategories = emptySet(),
                voiceOnly = true,
                source = InputSource.Text,
                usedUntrustedContentThisTurn = true
            )
        )
        assertFalse(
            shouldAutoApprove(
                action = flashlight,
                enabledCategories = emptySet(),
                voiceOnly = false,
                source = InputSource.Voice,
                usedUntrustedContentThisTurn = false
            )
        )
    }

    @Test fun voiceOnlyEnforcesVoiceOriginAndUntrustedContentBlocksAutoApproval() {
        val flashlight = Action.DeviceControl(DeviceControlTarget.Flashlight, "on")
        val enabled = setOf(ApprovalCategory.HardwareControls)

        assertTrue(
            shouldAutoApprove(
                action = flashlight,
                enabledCategories = enabled,
                voiceOnly = true,
                source = InputSource.Voice,
                usedUntrustedContentThisTurn = false
            )
        )
        assertFalse(
            shouldAutoApprove(
                action = flashlight,
                enabledCategories = enabled,
                voiceOnly = true,
                source = InputSource.Text,
                usedUntrustedContentThisTurn = false
            )
        )
        assertTrue(
            shouldAutoApprove(
                action = flashlight,
                enabledCategories = enabled,
                voiceOnly = false,
                source = InputSource.Text,
                usedUntrustedContentThisTurn = false
            )
        )
        assertFalse(
            shouldAutoApprove(
                action = flashlight,
                enabledCategories = enabled,
                voiceOnly = false,
                source = InputSource.Voice,
                usedUntrustedContentThisTurn = true
            )
        )
    }

    @Test fun outboundLockedActionsAreNeverAutoApprovedUnderAnySettings() {
        val allCategories = ApprovalCategory.entries.toSet()
        val lockedActions = listOf(
            Action.CommsDraft(CommsChannel.Sms, "+14035550199", null, "On my way"),
            Action.CommsDraft(CommsChannel.WhatsApp, "+14035550199", null, "Hey"),
            Action.CommsDraft(CommsChannel.Email, "alex@example.com", "Update", "Done"),
            Action.CommsDraft(CommsChannel.Call, "+14035550199", null, null),
            Action.Draft("Draft share")
        )
        lockedActions.forEach { action ->
            assertFalse(
                "OutboundLocked action must never auto-approve: $action",
                shouldAutoApprove(
                    action = action,
                    enabledCategories = allCategories,
                    voiceOnly = false,
                    source = InputSource.Voice,
                    usedUntrustedContentThisTurn = false
                )
            )
        }
        assertFalse(ApprovalCategory.OutboundLocked in CONFIGURABLE_APPROVAL_CATEGORIES)
        assertFalse(ApprovalCategory.OutboundLocked in sanitizeAutoApproveCategories(allCategories))
        assertFalse(ApprovalCategory.ReadOnly in sanitizeAutoApproveCategories(allCategories))
    }

    @Test fun clearingAListAlwaysAsks() {
        fun auto(op: ListOp, item: String?) = shouldAutoApprove(
            action = Action.ListManager(op, "shopping", item),
            enabledCategories = ApprovalCategory.entries.toSet(),
            voiceOnly = false,
            source = InputSource.Voice,
            usedUntrustedContentThisTurn = false
        )
        assertFalse(auto(ListOp.Clear, null))
        assertTrue(auto(ListOp.Add, "Milk"))
    }

    @Test fun onlyToolsThatReadOutsideTextCountAsUntrusted() {
        val untrusted = listOf(
            Action.WebSearch("calgary"),
            Action.NotificationReader(5),
            Action.ObsidianVault(ObsidianOp.Read, "Daily.md", null, null),
            Action.ObsidianVault(ObsidianOp.Search, null, "jarvis", null),
            Action.DocumentReview("Summarize"),
            Action.CalendarControl(CalendarOp.Read, 7, null, null, null),
            Action.ContactsLookup("Alex"),
            Action.HomeAssistant(HomeAssistantOp.States, "light.office", null, null)
        )
        untrusted.forEach { assertTrue("$it", it.readsUntrustedContent) }

        val trusted = listOf(
            Action.Battery,
            Action.CurrentTime,
            Action.DeviceTelemetry,
            Action.WeatherReport("Calgary"),
            Action.ListManager(ListOp.Read, "shopping", null),
            Action.ObsidianVault(ObsidianOp.List, null, null, null),
            Action.Remind("Tea", 5),
            Action.DeviceControl(DeviceControlTarget.Flashlight, "on")
        )
        trusted.forEach { assertFalse("$it", it.readsUntrustedContent) }
    }

    @Test fun policySummaryReflectsAskFirstPresetsAndVoiceMode() {
        assertEquals("Ask first", formatApprovalPolicySummary(emptySet(), voiceOnly = true))
        assertEquals("Ask first", formatApprovalPolicySummary(emptySet(), voiceOnly = false))
        assertEquals("Auto-Safe (voice)", formatApprovalPolicySummary(AUTO_SAFE_CATEGORIES, voiceOnly = true))
        assertEquals("Auto-Safe", formatApprovalPolicySummary(AUTO_SAFE_CATEGORIES, voiceOnly = false))
        assertEquals(
            "All local (voice)",
            formatApprovalPolicySummary(CONFIGURABLE_APPROVAL_CATEGORIES.toSet(), voiceOnly = true)
        )
        assertEquals(
            "Custom · 1 (voice)",
            formatApprovalPolicySummary(setOf(ApprovalCategory.HardwareControls), voiceOnly = true)
        )
    }
}
