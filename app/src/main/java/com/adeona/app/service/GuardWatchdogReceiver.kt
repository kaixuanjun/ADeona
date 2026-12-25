package com.adeona.app.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log
import com.adeona.app.core.AppGraph
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/**
 * 看门狗唤醒入口：即使 GuardService 已被系统回收，也会重新拉起常驻服务，
 * 请求重新绑定通知监听，并在 Shizuku 可用时补一次权限自愈。
 */
class GuardWatchdogReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent?) {
        if (intent?.action != GuardWatchdog.ACTION_WATCHDOG) return
        val app = context.applicationContext ?: context
        val pendingResult = goAsync()
        try {
            if (!AppGraph.isInitialized()) AppGraph.init(app)
            if (!AppGraph.repository.settings.value.enabled) {
                GuardWatchdog.cancel(app)
                pendingResult.finish()
                return
            }
        } catch (t: Throwable) {
            Log.w(TAG, "看门狗初始化失败: ${t.javaClass.simpleName}: ${t.message}")
            pendingResult.finish()
            return
        }

        // 先安排下一轮，确保后续即使本轮修复异常也不会让看门狗断链。
        GuardWatchdog.schedule(app)
        try {
            GuardService.start(app)
            ListenerConnection.reconnectIfNeeded(app, force = true)
        } catch (t: Throwable) {
            Log.w(TAG, "看门狗拉起常驻服务失败: ${t.javaClass.simpleName}: ${t.message}")
        }

        // 权限修复可能包含 Shizuku shell 往返，放到 IO 线程；修复完成后再次拉起服务。
        scope.launch {
            try {
                val heal = NotificationPermissionSelfHeal.repairIfNeeded(app)
                if (heal.repaired) {
                    Log.i(TAG, "看门狗权限自愈: ${heal.detail}")
                }
                if (ListenerConnection.isEnabled(app)) {
                    ListenerConnection.reconnectIfNeeded(app, force = true)
                }
                GuardService.start(app)
            } catch (t: Throwable) {
                Log.w(TAG, "看门狗自愈失败: ${t.javaClass.simpleName}: ${t.message}")
            } finally {
                try {
                    pendingResult.finish()
                } catch (_: Throwable) {
                }
            }
        }
    }

    private companion object {
        private const val TAG = "GuardWatchdog"
        private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    }
}
