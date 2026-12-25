package com.adeona.app.core.shizuku

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ShizukuCommandsTest {

    @Test
    fun `allow listener command matches contract exactly`() {
        assertEquals(
            "cmd notification allow_listener com.adeona.app/com.adeona.app.service.AdGuardListenerService",
            ShizukuCommands.allowListener()
        )
        assertEquals(
            "com.adeona.app/com.adeona.app.service.AdGuardListenerService",
            ShizukuCommands.LISTENER_COMPONENT
        )
    }

    @Test
    fun `sensitive notification app-op command`() {
        assertEquals(
            "appops set com.adeona.app RECEIVE_SENSITIVE_NOTIFICATIONS allow",
            ShizukuCommands.sensitiveNotificationAppOp()
        )
        assertEquals(
            "appops set com.example.other RECEIVE_SENSITIVE_NOTIFICATIONS allow",
            ShizukuCommands.sensitiveNotificationAppOp("com.example.other")
        )
    }

    @Test
    fun `battery whitelist command`() {
        assertEquals(
            "dumpsys deviceidle whitelist +com.adeona.app",
            ShizukuCommands.batteryWhitelist()
        )
    }

    @Test
    fun `post notification permission and app-op commands`() {
        assertEquals(
            "pm grant com.adeona.app android.permission.POST_NOTIFICATIONS",
            ShizukuCommands.grantPostNotificationPermission()
        )
        assertEquals(
            "appops set com.adeona.app POST_NOTIFICATION allow",
            ShizukuCommands.postNotificationAppOp()
        )
        assertEquals(
            "pm grant com.example.other android.permission.POST_NOTIFICATIONS",
            ShizukuCommands.grantPostNotificationPermission("com.example.other")
        )
        assertEquals(
            "appops set com.example.other POST_NOTIFICATION allow",
            ShizukuCommands.postNotificationAppOp("com.example.other")
        )
        assertEquals(
            "pm grant com.adeona.app android.permission.WRITE_SECURE_SETTINGS",
            ShizukuCommands.grantWriteSecureSettings()
        )
        assertEquals(
            "pm grant com.example.other android.permission.WRITE_SECURE_SETTINGS",
            ShizukuCommands.grantWriteSecureSettings("com.example.other")
        )
    }

    @Test
    fun `cancel notification command places id before package`() {
        assertEquals(
            "cmd notification cancel 10086 com.example.app",
            ShizukuCommands.cancelNotification("com.example.app", 10086)
        )
        assertEquals(
            "cmd notification cancel 7 com.adeona.app",
            ShizukuCommands.cancelNotification("com.adeona.app", 7)
        )
    }

    @Test
    fun `shell argv uses sh dash c`() {
        assertArrayEquals(
            arrayOf("sh", "-c", "dumpsys deviceidle whitelist +com.adeona.app"),
            ShizukuCommands.shellArgs(ShizukuCommands.batteryWhitelist())
        )
    }

    @Test
    fun `app-op is gated to android 15 and newer`() {
        assertFalse(ShizukuCommands.isAppOpSupported(26))
        assertFalse(ShizukuCommands.isAppOpSupported(34))
        assertTrue(ShizukuCommands.isAppOpSupported(35))
        assertTrue(ShizukuCommands.isAppOpSupported(36))
    }
}
