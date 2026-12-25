package com.adeona.app.service

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.SystemClock
import android.util.Log
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.adeona.app.core.AppGraph

/**
 * 保护运行期间的权限自愈。
 *
 * 某些系统/厂商 ROM 会在运行一段时间后撤销本应用的通知运行时权限、把“所有通知”
 * 总开关关掉、解除通知使用权，或取消电池优化白名单。仅重发常驻通知无法恢复这些权限。
 * GuardService 的心跳会在检测到异常时尝试恢复：
 *  - 通知使用权：优先用已持有的 WRITE_SECURE_SETTINGS 直接写回安全设置（Shizuku 不在线也可用）；
 *    否则通过 Shizuku 执行 `cmd notification allow_listener`；
 *  - POST_NOTIFICATIONS（Android 13+ 运行时权限）
 *  - POST_NOTIFICATION app-op（应用级“所有通知”总开关）
 *  - 电池优化白名单
 *
 * Shizuku 可用时还会顺带授予一次 WRITE_SECURE_SETTINGS，为之后 Shizuku 不在线的场景
 * 留出直修通道。只在确实缺失/被关闭时执行命令；所有调用都必须放在 IO 线程。
 */
object NotificationPermissionSelfHeal {

    private const val TAG = "NotifSelfHeal"
    private const val DIRECT_GRANT_RETRY_INTERVAL_MS = 10L * 60L * 1000L

    /** 后台授予常驻直修权限的节流时间，避免每轮心跳都执行 pm grant。 */
    @Volatile
    private var lastDirectGrantAt = 0L

    data class Result(
        val attempted: Boolean,
        val repaired: Boolean,
        val detail: String
    )

    /** 读取应用通知运行时权限（Android 13+ 才有 POST_NOTIFICATIONS）。 */
    fun postNotificationsGranted(context: Context): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return true
        return try {
            ContextCompat.checkSelfPermission(
                context.applicationContext,
                Manifest.permission.POST_NOTIFICATIONS
            ) == PackageManager.PERMISSION_GRANTED
        } catch (t: Throwable) {
            Log.w(TAG, "读取通知运行时权限失败: ${t.javaClass.simpleName}: ${t.message}")
            false
        }
    }

    /** 应用级通知总开关（包括运行时权限、app-op 和系统设置的总开关）。 */
    fun appNotificationsEnabled(context: Context): Boolean {
        return try {
            NotificationManagerCompat.from(context.applicationContext).areNotificationsEnabled()
        } catch (t: Throwable) {
            Log.w(TAG, "读取通知总开关失败: ${t.javaClass.simpleName}: ${t.message}")
            false
        }
    }

    /**
     * 趁 Shizuku 可用时提前授予 WRITE_SECURE_SETTINGS，让之后 Shizuku 不在线时仍有直修通道。
     *
     * 权限已持有或 Shizuku 未运行/未授权时立即返回；授予失败按 10 分钟节流，
     * 避免每轮心跳都执行同一条 shell 命令。应在后台线程调用。
     *
     * @return true 表示当前已经持有直修权限。
     */
    fun armDirectWriterIfPossible(context: Context): Boolean {
        val app = context.applicationContext ?: context
        if (NotificationAccessWriter.canWrite(app)) return true
        if (!AppGraph.isInitialized()) return false
        val status = AppGraph.shizuku.status.value
        if (!status.running || !status.permission) return false
        val now = SystemClock.elapsedRealtime()
        if (lastDirectGrantAt != 0L &&
            now - lastDirectGrantAt < DIRECT_GRANT_RETRY_INTERVAL_MS
        ) return false
        lastDirectGrantAt = now
        val grant = AppGraph.shizuku.grantWriteSecureSettings()
        if (grant.success) {
            Log.i(TAG, "已提前授予常驻直修权限 WRITE_SECURE_SETTINGS")
        } else {
            Log.w(TAG, "提前授予常驻直修权限失败: ${grant.output.ifBlank { "未知错误" }}")
        }
        return grant.success
    }

    /** 是否存在应交给 Shizuku 恢复的权限缺失。 */
    fun needsRepair(context: Context): Boolean {
        val app = context.applicationContext ?: context
        if (!postNotificationsGranted(app)) return true
        if (!appNotificationsEnabled(app)) return true
        if (!ListenerConnection.isEnabled(app) || !ListenerConnection.isConnected()) return true
        val shizuku = if (AppGraph.isInitialized()) AppGraph.shizuku else return false
        return !shizuku.isBatteryWhitelisted()
    }

    /**
     * 检查并在必要时通过 Shizuku 恢复权限。不抛异常；Shizuku 未运行/未授权时
     * 直接返回未尝试，等待用户授权或 Shizuku 恢复后由下一轮心跳再试。
     */
    @Synchronized
    fun repairIfNeeded(context: Context, force: Boolean = false): Result {
        val app = context.applicationContext ?: context
        try {
            if (!AppGraph.isInitialized()) return Result(false, false, "应用尚未初始化")
            if (!AppGraph.repository.settings.value.enabled) {
                return Result(false, false, "保护未开启")
            }
            if (!force && !needsRepair(app)) return Result(false, false, "权限正常")

            val details = mutableListOf<String>()
            var attempted = false
            var repaired = false

            // 1) 已持有常驻直修权限时，先直接写回监听设置并验证实际重连；这条路径不依赖 Shizuku 在线。
            var listenerHandled = false
            val listenerOperational =
                ListenerConnection.isEnabled(app) && ListenerConnection.isConnected()
            if (!listenerOperational && NotificationAccessWriter.canWrite(app)) {
                attempted = true
                val direct = NotificationAccessWriter.ensureEnabled(app)
                if (direct.success) {
                    repaired = true
                    listenerHandled = true
                    details += "通知使用权=已通过常驻直修恢复"
                    Log.i(TAG, "通知使用权缺失，已通过常驻直修权限恢复（无需 Shizuku 在线）")
                } else {
                    details += "直修=${direct.detail}"
                    Log.w(TAG, "直修通知使用权失败: ${direct.detail}")
                }
            }
            if (!needsRepair(app)) {
                if (attempted) {
                    val detail = details.joinToString("; ")
                    Log.i(TAG, "权限自愈: $detail")
                    return Result(true, true, detail)
                }
                return Result(false, false, "权限正常")
            }

            val shizuku = AppGraph.shizuku
            val status = shizuku.status.value
            if (!status.permission) {
                if (!status.installed) {
                    Log.i(TAG, "检测到权限缺失，但 Shizuku 未安装；跳过本轮")
                    return Result(attempted, repaired, withDetail(details, "Shizuku 未安装"))
                }
                if (!status.running) {
                    Log.i(TAG, "检测到权限缺失，但 Shizuku 未运行；等待其重新连接")
                    return Result(attempted, repaired, withDetail(details, "Shizuku 未运行"))
                }
                // 客户端升级（系统会移除旧包再安装新包）会回收 API_V23 运行时权限。
                // 此时先用 Shizuku 自身重新拉起授权弹窗；用户允许后下一轮心跳即可恢复监听等权限。
                val requested = shizuku.requestPermissionIfNeeded()
                Log.i(
                    TAG,
                    if (requested) "检测到 Shizuku 授权被回收，已自动发起授权请求；等待用户允许"
                    else "等待 Shizuku 授权（用户在授权弹窗中允许后将自动恢复）"
                )
                return Result(
                    attempted,
                    repaired,
                    withDetail(
                        details,
                        if (requested) "已自动发起 Shizuku 授权请求" else "等待 Shizuku 授权"
                    )
                )
            }
            if (!status.running) {
                Log.i(TAG, "检测到权限缺失，但 Shizuku 未运行；跳过本轮")
                return Result(attempted, repaired, withDetail(details, "Shizuku 未运行"))
            }
            if (force && !needsRepair(app)) {
                return Result(attempted, repaired, withDetail(details, "权限正常"))
            }

            // 2) Shizuku 可用时后台授予常驻直修权限，为之后 Shizuku 不在线留出直修通道。
            if (!NotificationAccessWriter.canWrite(app)) {
                armDirectWriterIfPossible(app)
            }

            // 3) 刚拿到直修权限时再试一次，尽量不依赖 Shizuku 的 allow_listener 命令。
            if (!listenerHandled &&
                !(ListenerConnection.isEnabled(app) && ListenerConnection.isConnected()) &&
                NotificationAccessWriter.canWrite(app)
            ) {
                attempted = true
                val direct = NotificationAccessWriter.ensureEnabled(app)
                if (direct.success) {
                    repaired = true
                    listenerHandled = true
                    details += "通知使用权=已通过常驻直修恢复"
                    Log.i(TAG, "通知使用权缺失，已通过常驻直修权限恢复（无需 Shizuku 在线）")
                } else {
                    details += "直修=${direct.detail}"
                    Log.w(TAG, "直修通知使用权失败: ${direct.detail}")
                }
            }

            if (!postNotificationsGranted(app)) {
                attempted = true
                val result = shizuku.grantPostNotificationPermission()
                if (result.success) repaired = true
                details += "POST_NOTIFICATIONS=${if (result.success) "已授予" else result.output.ifBlank { "失败" }}"
            }
            if (!appNotificationsEnabled(app)) {
                attempted = true
                val result = shizuku.grantPostNotificationAppOp()
                if (result.success) repaired = true
                details += "通知总开关=${if (result.success) "已恢复" else result.output.ifBlank { "失败" }}"
            }
            if (!listenerHandled &&
                !(ListenerConnection.isEnabled(app) && ListenerConnection.isConnected())
            ) {
                attempted = true
                val result = shizuku.grantNotificationListener()
                if (result.success) repaired = true
                details += "通知使用权=${if (result.success) "已授予" else result.output.ifBlank { "失败" }}"
            }
            if (!shizuku.isBatteryWhitelisted()) {
                attempted = true
                val result = shizuku.whitelistBattery()
                if (result.success) repaired = true
                details += "电池白名单=${if (result.success) "已加入" else result.output.ifBlank { "失败" }}"
            }
            if (attempted) {
                Log.i(TAG, "权限自愈: " + details.joinToString("; "))
            }
            return Result(attempted, repaired, details.joinToString("; "))
        } catch (t: Throwable) {
            Log.w(TAG, "权限自愈异常: ${t.javaClass.simpleName}: ${t.message}")
            return Result(false, false, t.message ?: "未知错误")
        }
    }

    private fun withDetail(details: List<String>, tail: String): String =
        (details + tail).joinToString("; ")
}
