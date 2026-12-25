package com.adeona.app.core.shizuku

import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import android.service.notification.NotificationListenerService
import android.util.Log
import androidx.core.app.NotificationManagerCompat
import com.adeona.app.core.model.ShizukuActionResult
import com.adeona.app.core.model.ShizukuStatus
import com.adeona.app.service.AdGuardListenerService
import rikka.shizuku.Shizuku
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.io.FileInputStream
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.TimeUnit

/**
 * Shizuku integration (docs/CONTRACTS.md section 2.3).
 *
 * - Binder state / permission listeners push updates into [status].
 * - Shell commands run through `moe.shizuku.server.IShizukuService#newProcess`
 *   (AIDL surface shipped transitively by dev.rikka.shizuku:api 13.1.5) with a
 *   single-thread executor + bounded waits; failures become result objects.
 * - Nothing in this class throws to callers and no code path blocks forever.
 */
class ShizukuManager(context: Context) {

    private val appContext: Context = context.applicationContext ?: context
    private val packageName: String = appContext.packageName
    private val listenerComponent: ComponentName =
        ComponentName(appContext, AdGuardListenerService::class.java)

    private val _status = MutableStateFlow(ShizukuStatus())
    val status: StateFlow<ShizukuStatus> = _status.asStateFlow()

    private val userPermissionListeners =
        CopyOnWriteArrayList<Shizuku.OnRequestPermissionResultListener>()

    private val executor = java.util.concurrent.Executors.newSingleThreadExecutor { r ->
        Thread(r, "adeona-shizuku").apply { isDaemon = true }
    }

    private val binderReceivedListener = Shizuku.OnBinderReceivedListener { safeRefresh() }
    private val binderDeadListener = Shizuku.OnBinderDeadListener { safeRefresh() }
    private val internalPermissionListener =
        Shizuku.OnRequestPermissionResultListener { requestCode, grantResult ->
            safeRefresh()
            for (listener in userPermissionListeners.toList()) {
                try {
                    listener.onRequestPermissionResult(requestCode, grantResult)
                } catch (t: Throwable) {
                    Log.w(TAG, "权限回调监听器异常: ${t.message}")
                }
            }
        }

    @Volatile
    private var listenersRegistered = false

    /** 自动发起 Shizuku 授权请求的节流时间，避免权限缺失时每轮心跳都弹窗。 */
    @Volatile
    private var lastPermissionRequestAt = 0L

    init {
        val initial = readStatus()
        _status.value = initial
        registerListeners()
        submit { refreshLocked() }
    }

    // --- public API (contract) ------------------------------------------------

    fun refresh() {
        submit { refreshLocked() }
    }

    /** Blocking variant for tests/diagnostics; callers on the main thread should use [refresh]. */
    fun refreshBlocking() {
        runOnShizukuThreadVoid { refreshLocked() }
    }

    fun requestPermission(requestCode: Int = 1001) {
        submit {
            try {
                if (isShizukuAvailable() && Shizuku.checkSelfPermission() != PackageManager.PERMISSION_GRANTED) {
                    Shizuku.requestPermission(requestCode)
                }
            } catch (t: Throwable) {
                Log.w(TAG, "requestPermission 失败: ${t.javaClass.simpleName}: ${t.message}")
            } finally {
                refreshLocked()
            }
        }
    }

    /**
     * 权限缺失时自动拉起 Shizuku 授权弹窗（例如客户端升级后系统回收 API_V23）。
     * 同一进程内按节流限制，force 供前台用户主动打开应用时立即触发。
     *
     * @return true 表示本轮已提交授权请求；false 表示已授权、Shizuku 未运行或仍在节流内。
     */
    @Synchronized
    fun requestPermissionIfNeeded(requestCode: Int = 1001, force: Boolean = false): Boolean {
        val current = _status.value
        if (current.permission || !current.running) return false
        val now = SystemClock.elapsedRealtime()
        if (!force && lastPermissionRequestAt != 0L &&
            now - lastPermissionRequestAt < PERMISSION_REQUEUST_MIN_INTERVAL_MS
        ) return false
        lastPermissionRequestAt = now
        requestPermission(requestCode)
        Log.i(TAG, "Shizuku 授权缺失，已自动发起授权请求 (force=$force)")
        return true
    }

    fun addPermissionListener(listener: Shizuku.OnRequestPermissionResultListener) {
        if (!userPermissionListeners.contains(listener)) userPermissionListeners.add(listener)
    }

    fun removePermissionListener(listener: Shizuku.OnRequestPermissionResultListener) {
        userPermissionListeners.remove(listener)
    }

    fun isNotificationListenerEnabled(): Boolean {
        return try {
            val flat = Settings.Secure.getString(
                appContext.contentResolver, "enabled_notification_listeners"
            ) ?: ""
            val ours = flat.split(':').any { entry ->
                val cn = ComponentName.unflattenFromString(entry) ?: return@any false
                cn.packageName == packageName &&
                    cn.className == AdGuardListenerService::class.java.name
            }
            if (ours) true
            else try {
                NotificationManagerCompat.getEnabledListenerPackages(appContext).contains(packageName)
            } catch (_: Throwable) {
                false
            }
        } catch (t: Throwable) {
            Log.w(TAG, "读取通知监听开关失败: ${t.message}")
            false
        }
    }

    /**
     * Grants notification listener access through Shizuku shell, then requests a listener
     * rebind. On Android 15+ (API 35) the RECEIVE_SENSITIVE_NOTIFICATIONS app-op is also
     * attempted; on older releases (including API 34 where QA saw the op unknown) this step
     * is skipped and never blocks the rest.
     */
    fun grantNotificationListener(): ShizukuActionResult {
        val grantResult = runOnShizukuThread { execShellCommandLocked(ShizukuCommands.allowListener()) }
        val rebindOk = requestRebindSafely()
        if (!grantResult.success) {
            refreshBlocking()
            return ShizukuActionResult(false, grantResult.output)
        }
        // 顺带授予常驻直修权限：以后即使 Shizuku 服务停止，也能直接写回监听设置。
        // 这是增强项，失败不影响本次 allow_listener 的成功结果。
        val directGrantResult = runOnShizukuThread {
            execShellCommandLocked(ShizukuCommands.grantWriteSecureSettings(packageName))
        }
        // Android 15+ only; on API 34 the op is unknown and the step is skipped entirely.
        val appOpResult = if (ShizukuCommands.isAppOpSupported(Build.VERSION.SDK_INT)) {
            runOnShizukuThread {
                execShellCommandLocked(ShizukuCommands.sensitiveNotificationAppOp(packageName))
            }
        } else {
            null
        }
        val output = buildString {
            append(grantResult.output)
            if (appOpResult != null) append("; appops: ").append(appOpResult.output)
            append("; directGrant=").append(
                if (directGrantResult.success) "ok" else directGrantResult.output
            )
            append("; rebind=").append(rebindOk)
        }
        refreshBlocking()
        return ShizukuActionResult(success = true, output = output)
    }

    /**
     * 一次性授予 `WRITE_SECURE_SETTINGS`，为通知使用权提供不依赖 Shizuku 在线的直修通道。
     */
    fun grantWriteSecureSettings(): ShizukuActionResult {
        return runOnShizukuThread {
            execShellCommandLocked(ShizukuCommands.grantWriteSecureSettings(packageName))
        }
    }

    /**
     * Grants the runtime POST_NOTIFICATIONS permission through Shizuku shell.
     * Only Android 13+ has this runtime permission; older releases return a failure
     * result without touching anything.
     */
    fun grantPostNotificationPermission(): ShizukuActionResult {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
            return ShizukuActionResult(
                false,
                "POST_NOTIFICATIONS 仅 Android 13 (API 33)+ 支持，当前 API ${Build.VERSION.SDK_INT}"
            )
        }
        return runOnShizukuThread {
            execShellCommandLocked(
                ShizukuCommands.grantPostNotificationPermission(packageName)
            )
        }
    }

    /**
     * Re-allows the app-level POST_NOTIFICATION app-op. This complements pm grant when
     * a ROM/user turned off all notifications for the app (the runtime permission can
     * still look granted while notifications are suppressed).
     */
    fun grantPostNotificationAppOp(): ShizukuActionResult {
        return runOnShizukuThread {
            execShellCommandLocked(
                ShizukuCommands.postNotificationAppOp(packageName)
            )
        }
    }

    /**
     * Android 15+ only: `appops set <pkg> RECEIVE_SENSITIVE_NOTIFICATIONS allow`.
     * Returns a failure result without throwing when the op is unknown or Shizuku is down.
     */
    fun grantSensitiveNotificationAppOp(): ShizukuActionResult {
        if (!ShizukuCommands.isAppOpSupported(Build.VERSION.SDK_INT)) {
            return ShizukuActionResult(
                false,
                "RECEIVE_SENSITIVE_NOTIFICATIONS 仅 Android 15 (API 35)+ 支持，当前 API ${Build.VERSION.SDK_INT}"
            )
        }
        return runOnShizukuThread {
            execShellCommandLocked(ShizukuCommands.sensitiveNotificationAppOp(packageName))
        }
    }

    fun whitelistBattery(): ShizukuActionResult {
        val result = runOnShizukuThread {
            execShellCommandLocked(ShizukuCommands.batteryWhitelist(packageName))
        }
        if (!result.success) Log.w(TAG, "电池白名单命令失败: ${result.output}")
        return result
    }

    fun isBatteryWhitelisted(): Boolean {
        return try {
            val pm = appContext.getSystemService(Context.POWER_SERVICE) as? PowerManager
            pm?.isIgnoringBatteryOptimizations(packageName) ?: false
        } catch (t: Throwable) {
            Log.w(TAG, "读取电池白名单状态失败: ${t.message}")
            false
        }
    }

    /**
     * Optional enhancement: try to cancel a notification through Shizuku's shell
     * (`cmd notification cancel ...`). Not supported uniformly across ROMs; always fails
     * safely with `false` and the main path stays NotificationListenerService.cancelNotification.
     */
    fun cancelViaShizuku(packageName: String, tag: String?, id: Int): Boolean {
        val res = runOnShizukuThread {
            if (!isShizukuAvailable() || Shizuku.checkSelfPermission() != PackageManager.PERMISSION_GRANTED) {
                ShizukuActionResult(false, "Shizuku 未运行或未授权")
            } else {
                execShellCommandLocked(ShizukuCommands.cancelNotification(packageName, id))
            }
        }
        return res.success
    }

    fun requestRebind() {
        requestRebindSafely()
    }

    fun close() {
        try {
            if (listenersRegistered) {
                listenersRegistered = false
                Shizuku.removeBinderReceivedListener(binderReceivedListener)
                Shizuku.removeBinderDeadListener(binderDeadListener)
            }
            Shizuku.removeRequestPermissionResultListener(internalPermissionListener)
        } catch (t: Throwable) {
            Log.w(TAG, "移除 Shizuku 监听器失败: ${t.message}")
        }
        userPermissionListeners.clear()
        try {
            executor.shutdownNow()
        } catch (_: Throwable) {
        }
    }

    // --- internals ------------------------------------------------------------

    private fun registerListeners() {
        try {
            Shizuku.addBinderReceivedListenerSticky(binderReceivedListener)
            Shizuku.addBinderDeadListener(binderDeadListener)
            Shizuku.addRequestPermissionResultListener(internalPermissionListener)
            listenersRegistered = true
        } catch (t: Throwable) {
            Log.w(TAG, "注册 Shizuku 监听器失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    private fun safeRefresh() {
        submit { refreshLocked() }
    }

    private fun submit(block: () -> Unit) {
        try {
            executor.execute {
                try {
                    block()
                } catch (t: Throwable) {
                    Log.w(TAG, "Shizuku 后台任务异常: ${t.javaClass.simpleName}: ${t.message}")
                }
            }
        } catch (t: Throwable) {
            Log.w(TAG, "提交 Shizuku 后台任务失败: ${t.message}")
        }
    }

    /** Runs [block] on the Shizuku executor and waits up to 10s for its result. */
    private fun <T> runOnShizukuThread(block: () -> T, fallback: () -> T): T {
        return try {
            executor.submit<T> { block() }.get(10, TimeUnit.SECONDS)
        } catch (t: Throwable) {
            Log.w(TAG, "Shizuku 任务执行失败: ${t.javaClass.simpleName}: ${t.message}")
            fallback()
        }
    }

    /** Runs [block] on the Shizuku executor and waits; on failure returns a failed action. */
    private fun runOnShizukuThread(block: () -> ShizukuActionResult): ShizukuActionResult =
        runOnShizukuThread(block) {
            ShizukuActionResult(false, "Shizuku 任务执行失败")
        }

    private fun runOnShizukuThreadVoid(block: () -> Unit) {
        try {
            executor.submit { block() }.get(10, TimeUnit.SECONDS)
        } catch (t: Throwable) {
            Log.w(TAG, "Shizuku 任务执行失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    private fun readStatus(): ShizukuStatus {
        return try {
            val installed = isPackageInstalled(SHIZUKU_PACKAGE)
            val running = try {
                Shizuku.pingBinder()
            } catch (_: Throwable) {
                false
            }
            if (!running) {
                ShizukuStatus(installed = installed, running = false, permission = false, uid = -1)
            } else {
                val permission = try {
                    Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED
                } catch (_: Throwable) {
                    false
                }
                val uid = try {
                    val u = Shizuku.getUid()
                    if (u > 0) u else -1
                } catch (_: Throwable) {
                    -1
                }
                ShizukuStatus(installed = true, running = true, permission = permission, uid = uid)
            }
        } catch (t: Throwable) {
            ShizukuStatus()
        }
    }

    private fun refreshLocked() {
        try {
            _status.value = readStatus()
        } catch (t: Throwable) {
            Log.w(TAG, "刷新 Shizuku 状态失败: ${t.message}")
        }
    }

    private fun isPackageInstalled(pkg: String): Boolean {
        return try {
            if (Build.VERSION.SDK_INT >= 33) {
                appContext.packageManager.getPackageInfo(pkg, PackageManager.PackageInfoFlags.of(0))
            } else {
                @Suppress("DEPRECATION")
                appContext.packageManager.getPackageInfo(pkg, 0)
            }
            true
        } catch (_: Throwable) {
            false
        }
    }

    private fun isShizukuAvailable(): Boolean = try {
        Shizuku.pingBinder()
    } catch (_: Throwable) {
        false
    }

    private fun requestRebindSafely(): Boolean {
        return try {
            NotificationListenerService.requestRebind(listenerComponent)
            true
        } catch (t: Throwable) {
            Log.w(TAG, "requestRebind 失败: ${t.message}")
            false
        }
    }

    /**
     * Must run on the Shizuku single-thread executor. Spawns reader threads for stdout/stderr
     * (so a verbose command cannot deadlock on a full pipe), waits for exit with a cap, then
     * falls back to destroying the remote process if it does not finish in time.
     */
    private fun execShellCommandLocked(command: String): ShizukuActionResult {
        if (!isShizukuAvailable()) return ShizukuActionResult(false, "Shizuku 未运行")
        if (Shizuku.checkSelfPermission() != PackageManager.PERMISSION_GRANTED) {
            return ShizukuActionResult(false, "Shizuku 权限未授权")
        }
        return try {
            val service = moe.shizuku.server.IShizukuService.Stub.asInterface(Shizuku.getBinder())
                ?: return ShizukuActionResult(false, "无法获取 Shizuku binder")
            val process = service.newProcess(ShizukuCommands.shellArgs(command), null, null)
            val outBuilder = StringBuilder()
            val errBuilder = StringBuilder()
            val stdout = process.inputStream
            val stderr = process.errorStream
            val outThread = Thread({
                try {
                    android.os.ParcelFileDescriptor.AutoCloseInputStream(stdout)
                        .bufferedReader(Charsets.UTF_8).use { r ->
                            outBuilder.append(r.readText())
                        }
                } catch (_: Throwable) {
                }
            }, "adeona-shizuku-stdout").apply { isDaemon = true; start() }
            val errThread = Thread({
                try {
                    android.os.ParcelFileDescriptor.AutoCloseInputStream(stderr)
                        .bufferedReader(Charsets.UTF_8).use { r ->
                            errBuilder.append(r.readText())
                        }
                } catch (_: Throwable) {
                }
            }, "adeona-shizuku-stderr").apply { isDaemon = true; start() }

            val waitThread = Thread({
                try {
                    process.waitFor()
                } catch (_: Throwable) {
                }
            }, "adeona-shizuku-wait").apply { isDaemon = true; start() }
            waitThread.join(WAIT_TIMEOUT_MS)
            if (waitThread.isAlive) {
                try {
                    process.destroy()
                } catch (_: Throwable) {
                }
                try {
                    waitThread.join(1_000L)
                } catch (_: Throwable) {
                }
            }
            outThread.join(1_000L)
            errThread.join(1_000L)
            val out = outBuilder.toString().trim()
            val err = errBuilder.toString().trim()
            val combined = if (err.isEmpty() || out.contains(err)) out else if (out.isEmpty()) err else "$out $err"
            val exitCode = try {
                process.exitValue()
            } catch (_: Throwable) {
                -1
            }
            val ok = exitCode == 0 && !waitThread.isAlive
            ShizukuActionResult(ok, combined.ifEmpty { if (ok) "ok" else "exit=$exitCode" })
        } catch (t: Throwable) {
            Log.w(TAG, "执行 Shizuku 命令失败: ${t.javaClass.simpleName}: ${t.message}")
            ShizukuActionResult(false, "${t.javaClass.simpleName}: ${t.message ?: "未知错误"}")
        }
    }

    companion object {
        private const val TAG = "ShizukuManager"
        private const val SHIZUKU_PACKAGE = "moe.shizuku.privileged.api"
        private const val WAIT_TIMEOUT_MS = 8_000L
        /** 自动授权请求的节流间隔；升级后首次启动立即触发，用户拒绝后 15 分钟内不重复打扰。 */
        private const val PERMISSION_REQUEUST_MIN_INTERVAL_MS = 15L * 60L * 1000L
    }
}
