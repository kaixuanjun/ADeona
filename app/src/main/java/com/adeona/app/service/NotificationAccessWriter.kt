package com.adeona.app.service

import android.Manifest
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.SystemClock
import android.provider.Settings
import android.util.Log
import androidx.core.content.ContextCompat

/**
 * 直接写入系统安全设置的通知使用权自修通道。
 *
 * 通常恢复通知使用权需要 Shizuku 执行 `cmd notification allow_listener`；但 Shizuku
 * 服务在重启、被系统回收或用户未启动时，这条路径就不存在了。若本应用已经持有
 * [Manifest.permission.WRITE_SECURE_SETTINGS]（由 Shizuku 一键修复在可用时通过
 * `pm grant` 后台授予一次，或经 adb 手动授予），即使 Shizuku 不在线，也能把本应用
 * 重新写回 `enabled_notification_listeners`，由系统重新绑定监听服务。
 *
 * 设置写入失败/未生效时返回失败结果，由调用方回退到 Shizuku 路径或用户提醒。
 */
object NotificationAccessWriter {

    private const val TAG = "NotifAccessWriter"
    private const val SECURE_KEY = "enabled_notification_listeners"
    private const val RECONNECT_WAIT_MS = 2_500L
    private const val RECONNECT_POLL_MS = 100L

    data class Result(val success: Boolean, val detail: String)

    fun canWrite(context: Context): Boolean {
        val app = context.applicationContext ?: context
        return try {
            ContextCompat.checkSelfPermission(app, Manifest.permission.WRITE_SECURE_SETTINGS) ==
                PackageManager.PERMISSION_GRANTED
        } catch (t: Throwable) {
            Log.w(TAG, "读取 WRITE_SECURE_SETTINGS 状态失败: ${t.javaClass.simpleName}: ${t.message}")
            false
        }
    }

    /**
     * 确保 [Settings.Secure] 中的监听器列表包含本应用组件，并请求系统重新绑定监听服务。
     *
     * 只有真正收到系统连接回调（[ListenerConnection.isConnected]）才返回成功。仅把组件名写回
     * 设置并不代表系统允许该监听器：用户显式关闭通知使用权后，NMS 会记住 user-set 禁用，
     * 此时设置里即使出现本应用，监听服务仍不会被连接。
     *
     * 可安全重复调用，不抛异常；可能阻塞最多 [RECONNECT_WAIT_MS] 等待重连。
     */
    @Synchronized
    fun ensureEnabled(context: Context): Result {
        val app = context.applicationContext ?: context
        if (!canWrite(app)) return Result(false, "未授予 WRITE_SECURE_SETTINGS")
        val ours = ComponentName(app.packageName, AdGuardListenerService::class.java.name)
            .flattenToString()
        return try {
            val current = Settings.Secure.getString(app.contentResolver, SECURE_KEY) ?: ""
            val entries = current.split(':')
                .map { it.trim() }
                .filter { it.isNotEmpty() }
                .toMutableList()
            var wrote = false
            if (entries.none { isOurs(it, app.packageName) }) {
                entries.add(ours)
                Settings.Secure.putString(
                    app.contentResolver,
                    SECURE_KEY,
                    entries.joinToString(":")
                )
                wrote = true
            }
            val saved = Settings.Secure.getString(app.contentResolver, SECURE_KEY) ?: ""
            val present = saved.split(':').any { isOurs(it.trim(), app.packageName) }
            if (!present) return Result(false, "安全设置未写入")

            ListenerConnection.requestRebind(app, force = true)
            val deadline = SystemClock.elapsedRealtime() + RECONNECT_WAIT_MS
            while (SystemClock.elapsedRealtime() < deadline) {
                if (ListenerConnection.isConnected()) {
                    return Result(true, if (wrote) "已写回安全设置并重新连接" else "已重新连接监听服务")
                }
                try {
                    Thread.sleep(RECONNECT_POLL_MS)
                } catch (_: InterruptedException) {
                    Thread.currentThread().interrupt()
                    break
                }
            }
            Log.w(TAG, "安全设置已存在=${present}，但系统未重新连接监听服务")
            Result(false, "系统未重新连接监听服务（通知使用权可能被系统记住禁用）")
        } catch (t: Throwable) {
            Log.w(TAG, "直接恢复通知使用权失败: ${t.javaClass.simpleName}: ${t.message}")
            Result(false, "${t.javaClass.simpleName}: ${t.message ?: "未知错误"}")
        }
    }

    private fun isOurs(entry: String, packageName: String): Boolean {
        if (entry.isEmpty()) return false
        val decoded = Uri.decode(entry)
        val cn = ComponentName.unflattenFromString(decoded) ?: return false
        return cn.packageName == packageName &&
            cn.className == AdGuardListenerService::class.java.name
    }
}
