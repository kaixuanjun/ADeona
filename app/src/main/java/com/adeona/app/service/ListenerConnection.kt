package com.adeona.app.service

import android.content.ComponentName
import android.content.Context
import android.os.SystemClock
import android.service.notification.NotificationListenerService
import android.util.Log
import androidx.core.app.NotificationManagerCompat
import com.adeona.app.core.AppGraph

/**
 * 通知监听服务的连接自愈入口。
 *
 * 通知使用权仍然开启时，系统偶尔会解绑监听服务（进程回收、厂商省电策略、系统组件重启），
 * 而仅刷新界面状态不会让服务重新绑定。这里统一调用
 * [NotificationListenerService.requestRebind]，由系统异步重新绑定 [AdGuardListenerService]。
 */
object ListenerConnection {

    private const val TAG = "ListenerConnection"
    private const val MIN_REBIND_INTERVAL_MS = 10_000L

    @Volatile
    private var lastRebindAt = 0L

    fun isEnabled(context: Context): Boolean {
        return try {
            NotificationManagerCompat.getEnabledListenerPackages(context.applicationContext)
                .contains(context.applicationContext.packageName)
        } catch (t: Throwable) {
            Log.w(TAG, "读取通知使用权失败: ${t.javaClass.simpleName}: ${t.message}")
            false
        }
    }

    /**
     * 请求系统重新绑定通知监听服务。
     *
     * @param force 为 true 时不受 10 秒节流限制（断连回调、手动刷新使用）。
     */
    @Synchronized
    fun requestRebind(context: Context, force: Boolean = false): Boolean {
        val app = context.applicationContext ?: context
        val now = SystemClock.elapsedRealtime()
        val elapsed = now - lastRebindAt
        if (!force && lastRebindAt != 0L && elapsed in 0 until MIN_REBIND_INTERVAL_MS) {
            return false
        }
        return try {
            NotificationListenerService.requestRebind(
                ComponentName(app, AdGuardListenerService::class.java)
            )
            lastRebindAt = now
            Log.i(TAG, "已请求系统重新绑定通知监听服务 (force=$force)")
            true
        } catch (t: Throwable) {
            Log.w(TAG, "请求重新绑定监听服务失败: ${t.javaClass.simpleName}: ${t.message}")
            false
        }
    }

    /**
     * 本进程是否已实际收到系统的监听服务连接回调。
     *
     * [isEnabled] 只反映 `enabled_notification_listeners` 设置是否存在；系统/NMS 仍可能
     * 拒绝该监听器（例如用户显式关闭通知使用权后应用又把设置写了回去）。真正能收到
     * 通知必须以本回调状态为准。
     */
    fun isConnected(): Boolean {
        return try {
            AppGraph.isInitialized() && AppGraph.repository.dashboard.value.listenerConnected
        } catch (_: Throwable) {
            false
        }
    }

    /**
     * 当通知使用权已开启、但本进程还没有收到监听服务连接回调时，请求系统重新绑定。
     * 权限未开启或已经连接时不执行任何操作。
     */
    fun reconnectIfNeeded(context: Context, force: Boolean = false): Boolean {
        val app = context.applicationContext ?: context
        if (!isEnabled(app)) return false
        if (isConnected()) return false
        return requestRebind(app, force)
    }
}
