package com.adeona.app.service

import com.adeona.app.core.model.DashboardState
import com.adeona.app.core.model.ShizukuStatus
import com.adeona.app.core.model.Stats
import org.junit.Assert.assertEquals
import org.junit.Test

class GuardStatusTest {

    @Test
    fun reportsPausedWhenProtectionDisabled() {
        val state = DashboardState(protectionEnabled = false)
        assertEquals("保护已暂停 · 今日已拦截 0 条", guardStatusLine(state))
    }

    @Test
    fun reportsMissingNotificationAccessWhenDisconnectedAndDisabled() {
        val state = DashboardState(
            protectionEnabled = true,
            listenerEnabled = false,
            listenerConnected = false,
            modelReady = true,
            shizuku = ShizukuStatus(permission = true)
        )
        assertEquals("等待开启通知使用权 · 今日已拦截 0 条", guardStatusLine(state))
    }

    @Test
    fun connectedListenerWinsOverStaleDisabledSetting() {
        // QA-G01: external/ADB/Shizuku grant can deliver onListenerConnected
        // before Settings.Secure reflects the grant. A connected listener must
        // never keep showing “waiting for notification access”.
        val state = DashboardState(
            protectionEnabled = true,
            listenerEnabled = false,
            listenerConnected = true,
            modelReady = true,
            shizuku = ShizukuStatus(permission = true)
        )
        assertEquals("通知监听已连接 · 广告拦截已就绪 · 今日已拦截 0 条", guardStatusLine(state))
    }

    @Test
    fun reportsWaitingForListenerConnection() {
        val state = DashboardState(
            protectionEnabled = true,
            listenerEnabled = true,
            listenerConnected = false,
            modelReady = true,
            shizuku = ShizukuStatus(permission = true)
        )
        assertEquals("等待通知监听连接 · 今日已拦截 0 条", guardStatusLine(state))
    }

    @Test
    fun reportsModelLoadingBeforeShizukuState() {
        val state = DashboardState(
            protectionEnabled = true,
            listenerEnabled = true,
            listenerConnected = true,
            modelReady = false,
            shizuku = ShizukuStatus(permission = true)
        )
        assertEquals("AI 模型加载中 · 今日已拦截 0 条", guardStatusLine(state))
    }

    @Test
    fun reportsReadyWithoutShizukuBecauseSystemCancelIsEnough() {
        val state = DashboardState(
            protectionEnabled = true,
            listenerEnabled = true,
            listenerConnected = true,
            modelReady = true,
            shizuku = ShizukuStatus(permission = false),
            stats = Stats(todayBlocked = 7)
        )
        assertEquals(
            "通知监听已连接 · 广告拦截已就绪 · Shizuku 增强未开启 · 今日已拦截 7 条",
            guardStatusLine(state)
        )
    }

    @Test
    fun doesNotAppendShizukuNoteBeforeListenerAndModelAreReady() {
        val state = DashboardState(
            protectionEnabled = true,
            listenerEnabled = true,
            listenerConnected = false,
            modelReady = true,
            shizuku = ShizukuStatus(permission = false)
        )
        assertEquals("等待通知监听连接 · 今日已拦截 0 条", guardStatusLine(state))
    }

    @Test
    fun reportsReadyWhenAllSystemsAreGo() {
        val state = DashboardState(
            protectionEnabled = true,
            listenerEnabled = true,
            listenerConnected = true,
            modelReady = true,
            shizuku = ShizukuStatus(permission = true),
            stats = Stats(todayBlocked = 12)
        )
        assertEquals("通知监听已连接 · 广告拦截已就绪 · 今日已拦截 12 条", guardStatusLine(state))
    }
}
