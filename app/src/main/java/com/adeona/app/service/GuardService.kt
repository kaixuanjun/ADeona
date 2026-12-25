package com.adeona.app.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.SystemClock
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.adeona.app.MainActivity
import com.adeona.app.R
import com.adeona.app.core.AppGraph
import com.adeona.app.core.model.DashboardState
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * 常驻前台服务：仅用于提供“防护正在运行”的可见状态，实际通知过滤仍由
 * [AdGuardListenerService] 完成。
 *
 * 前台服务不会改变应用的通知使用权，也不会绕过系统对通知监听/Shizuku 的限制。
 * 即使模型、通知监听或 Shizuku 尚未就绪，通知也会诚实显示当前阶段。
 */
class GuardService : Service() {

    companion object {
        private const val TAG = "GuardService"
        internal const val CHANNEL_ID = "adeona_guard"
        internal const val CHANNEL_ID_FALLBACK = "adeona_guard_fallback"
        internal const val CHANNEL_ID_ALERT = "adeona_permission_alert"
        internal const val NOTIFICATION_ID = 1001
        internal const val NOTIFICATION_ID_ALERT = 1002
        internal const val ACTION_PAUSE = "com.adeona.app.action.PAUSE_GUARD"
        private const val REQUEST_OPEN = 2001
        private const val REQUEST_PAUSE = 2002
        private const val REQUEST_ALERT = 2003

        /** 权限缺失时提醒用户的节流间隔，避免每 60 秒重复打扰。 */
        private const val PERMISSION_ALERT_INTERVAL_MS = 10L * 60L * 1000L

        /** 监听重新连接后立即收起权限恢复提醒。 */
        fun clearPermissionAlert(context: Context) {
            try {
                val app = context.applicationContext ?: context
                app.getSystemService(NotificationManager::class.java)?.cancel(NOTIFICATION_ID_ALERT)
            } catch (_: Throwable) {
            }
        }

        /** 定时检查更新的心跳间隔；实际 12h 节流由 UpdateManager.autoCheckIfDue 内部按 prefs 判定。 */
        private const val UPDATE_TICK_INTERVAL_MS = 60L * 60L * 1000L

        /** 监听连接自愈检查间隔；只在权限已开启但监听未连接时请求系统重绑。 */
        internal const val LISTENER_HEALTH_INTERVAL_MS = 60L * 1000L

        /**
         * 保护开启时启动/刷新常驻通知；关闭时停止服务。
         * @return true 表示已达到目标状态（开启时启动请求已受理，关闭时已发出停止请求）。
         */
        fun sync(context: Context): Boolean {
            val app = context.applicationContext ?: context
            if (!AppGraph.isInitialized()) return false
            return if (AppGraph.repository.settings.value.enabled) {
                start(app)
            } else {
                stop(app)
                true
            }
        }

        /** @return true 表示系统已受理 startForegroundService 请求，不代表服务已完成进入前台。 */
        fun start(context: Context): Boolean {
            if (!AppGraph.isInitialized()) return false
            if (!AppGraph.repository.settings.value.enabled) return false
            val app = context.applicationContext ?: context
            // 只要保护仍开启，就续上下一次看门狗；即使本次后台启动被系统拒绝，之后还有机会恢复。
            GuardWatchdog.schedule(app)
            return try {
                ContextCompat.startForegroundService(
                    app,
                    Intent(app, GuardService::class.java).setAction("com.adeona.app.action.START_GUARD")
                )
                true
            } catch (t: Throwable) {
                // Android 12+ 后台启动限制等情况：不崩溃，由调用方据返回值如实提示。
                Log.w(TAG, "启动常驻服务失败: ${t.javaClass.simpleName}: ${t.message}")
                false
            }
        }

        fun stop(context: Context) {
            val app = context.applicationContext ?: context
            // 用户关闭保护时一并取消看门狗，避免已暂停后又被定时唤醒拉起。
            GuardWatchdog.cancel(app)
            try {
                app.stopService(Intent(app, GuardService::class.java))
            } catch (t: Throwable) {
                Log.w(TAG, "停止常驻服务失败: ${t.message}")
            }
        }
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var observeJob: Job? = null
    private var updateTickJob: Job? = null
    private var listenerHealthJob: Job? = null
    private var lastStatusText: String? = null
    private var activeChannelId: String = CHANNEL_ID
    private var lastPermissionAlertAt = 0L

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        ensureChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!AppGraph.isInitialized() || !AppGraph.repository.settings.value.enabled) {
            GuardWatchdog.cancel(applicationContext)
            stopSelf()
            return START_NOT_STICKY
        }

        try {
            ensureChannel()
            val initial = AppGraph.repository.dashboard.value
            startForegroundCompat(buildNotification(initial))
            lastStatusText = guardStatusLine(initial)
            GuardWatchdog.schedule(applicationContext)
        } catch (t: Throwable) {
            Log.w(TAG, "进入前台失败: ${t.javaClass.simpleName}: ${t.message}")
            stopSelf()
            return START_NOT_STICKY
        }

        // 每次 onStart 都会重新进入前台；dashboard 订阅只保留一份。
        if (observeJob?.isActive != true) {
            observeJob = scope.launch {
                while (isActive) {
                    var shouldStop = false
                    try {
                        AppGraph.repository.dashboard.collect { state ->
                            if (!state.protectionEnabled) {
                                shouldStop = true
                                stopSelf()
                                return@collect
                            }
                            updateNotification(state)
                        }
                    } catch (t: kotlinx.coroutines.CancellationException) {
                        throw t
                    } catch (t: Throwable) {
                        // 订阅偶发异常不应连累常驻服务被销毁；短暂等待后重新订阅。
                        Log.w(TAG, "常驻状态订阅异常结束: ${t.javaClass.simpleName}: ${t.message}")
                    }
                    if (shouldStop || !AppGraph.repository.settings.value.enabled) break
                    delay(5_000L)
                }
            }
        }

        // 定时触发自动更新检查：复用 AppGraph 单例，绝不重复创建 UpdateManager；
        // autoCheckIfDue() 自带 12h 节流（prefs lastAutoCheckAt）并在 IO 协程执行，不阻塞主线程。
        if (updateTickJob?.isActive != true) {
            updateTickJob = scope.launch {
                while (isActive) {
                    try {
                        if (AppGraph.isInitialized()) AppGraph.updateManager.autoCheckIfDue()
                    } catch (t: Throwable) {
                        Log.w(TAG, "定时检查更新调度失败: ${t.javaClass.simpleName}: ${t.message}")
                    }
                    delay(UPDATE_TICK_INTERVAL_MS)
                }
            }
        }

        // 前台服务存活期间持续检查监听连接：系统解绑或监听进程重启后，主动请求重新绑定，
        // 不依赖用户重新开关通知使用权或手动刷新界面。
        try {
            ListenerConnection.reconnectIfNeeded(applicationContext, force = true)
        } catch (t: Throwable) {
            Log.w(TAG, "启动时请求监听重绑失败: ${t.javaClass.simpleName}: ${t.message}")
        }
        if (listenerHealthJob?.isActive != true) {
            listenerHealthJob = scope.launch {
                while (isActive) {
                    try {
                        if (AppGraph.isInitialized() && AppGraph.repository.dashboard.value.protectionEnabled) {
                            // 部分系统/ROM 会在运行一段时间后撤销通知权限、通知使用权或“所有通知”
                            // 总开关。Shizuku 可用时按需恢复这些权限；只在 IO 线程执行 shell 命令。
                            val heal = withContext(Dispatchers.IO) {
                                // 即使当前权限全部正常，也趁 Shizuku 在线预先授予直修权限，
                                // 这样之后 Shizuku 停止时通知使用权被回收仍可自动恢复。
                                NotificationPermissionSelfHeal.armDirectWriterIfPossible(applicationContext)
                                NotificationPermissionSelfHeal.repairIfNeeded(applicationContext)
                            }
                            if (heal.repaired) {
                                Log.i(TAG, "通知权限自愈: ${heal.detail}")
                            }
                            // 通道被系统/用户置为禁用时改用备用通道，避免常驻通知永久不可见。
                            ensureChannel()
                            ListenerConnection.reconnectIfNeeded(applicationContext)
                            // Android 14 起用户可划掉前台服务通知（部分厂商 ROM 亦如此）。
                            // 服务仍在运行时周期性重新发布常驻通知，避免通知永久消失。
                            repostNotification(AppGraph.repository.dashboard.value)
                            maintainPermissionAlert()
                        }
                    } catch (t: Throwable) {
                        Log.w(TAG, "监听连接自愈检查失败: ${t.javaClass.simpleName}: ${t.message}")
                    }
                    delay(LISTENER_HEALTH_INTERVAL_MS)
                }
            }
        }
        return START_STICKY
    }

    override fun onTaskRemoved(rootIntent: Intent?) {
        // 用户从最近任务移除界面时保护仍应持续；补一次看门狗与前台服务请求。
        try {
            GuardWatchdog.schedule(applicationContext)
            start(applicationContext)
        } catch (t: Throwable) {
            Log.w(TAG, "任务移除后恢复常驻服务失败: ${t.javaClass.simpleName}: ${t.message}")
        }
        super.onTaskRemoved(rootIntent)
    }

    override fun onDestroy() {
        clearPermissionAlert(applicationContext)
        lastPermissionAlertAt = 0L
        observeJob?.cancel()
        observeJob = null
        updateTickJob?.cancel()
        updateTickJob = null
        listenerHealthJob?.cancel()
        listenerHealthJob = null
        lastStatusText = null
        scope.cancel()
        try {
            getSystemService(NotificationManager::class.java)?.cancel(NOTIFICATION_ID)
        } catch (_: Throwable) {
        }
        super.onDestroy()
    }

    private fun ensureChannel() {
        val manager = getSystemService(NotificationManager::class.java) ?: return
        ensureChannel(manager, CHANNEL_ID, "常驻防护状态")
        val primary = manager.getNotificationChannel(CHANNEL_ID)
        if (primary != null && primary.importance != NotificationManager.IMPORTANCE_NONE) {
            activeChannelId = CHANNEL_ID
            return
        }
        // 系统/厂商 ROM 可能把主状态通道 importance 置为 NONE，此时 notify 不会显示。
        // 备用通道在首次需要时才创建，主通道正常时不会多出通知设置项。
        ensureChannel(manager, CHANNEL_ID_FALLBACK, "常驻防护状态（备用）")
        val fallback = manager.getNotificationChannel(CHANNEL_ID_FALLBACK)
        val previous = activeChannelId
        activeChannelId = if (fallback != null &&
            fallback.importance != NotificationManager.IMPORTANCE_NONE
        ) {
            CHANNEL_ID_FALLBACK
        } else {
            CHANNEL_ID
        }
        if (activeChannelId != previous) {
            Log.w(TAG, "主通知渠道被禁用，已切换到备用渠道: $activeChannelId")
        }
    }

    private fun ensureChannel(
        manager: NotificationManager,
        id: String,
        name: String,
        importance: Int = NotificationManager.IMPORTANCE_LOW
    ) {
        if (manager.getNotificationChannel(id) != null) return
        val channel = NotificationChannel(id, name, importance).apply {
            description = "显示 ADeona 防护服务是否正在运行"
            setShowBadge(false)
            lockscreenVisibility = Notification.VISIBILITY_PRIVATE
        }
        manager.createNotificationChannel(channel)
    }

    @Suppress("DEPRECATION")
    private fun startForegroundCompat(notification: Notification) {
        when {
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE -> startForeground(
                NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
            )
            // API 29–33 不识别 specialUse 位；显式传 NONE，避免旧系统按 manifest 类型校验失败。
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q -> startForeground(
                NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_NONE
            )
            else -> startForeground(NOTIFICATION_ID, notification)
        }
    }

    private fun updateNotification(state: DashboardState) {
        try {
            val status = guardStatusLine(state)
            if (status == lastStatusText) return
            val manager = getSystemService(NotificationManager::class.java) ?: return
            manager.notify(NOTIFICATION_ID, buildNotification(state))
            lastStatusText = status
        } catch (t: Throwable) {
            Log.w(TAG, "刷新常驻通知失败: ${t.message}")
        }
    }

    /** 不受状态文案去重影响，强制重发常驻通知（用户划掉通知后恢复显示）。 */
    private fun repostNotification(state: DashboardState) {
        try {
            val manager = getSystemService(NotificationManager::class.java) ?: return
            manager.notify(NOTIFICATION_ID, buildNotification(state))
            lastStatusText = guardStatusLine(state)
        } catch (t: Throwable) {
            Log.w(TAG, "重发常驻通知失败: ${t.message}")
        }
    }

    /**
     * 权限无法自动恢复时，用独立的提醒通知明确告知用户；不能只依赖常驻状态通知
     * （它可能被划掉、主通道被禁用，或系统已撤销通知使用权）。
     */
    private fun maintainPermissionAlert() {
        val app = applicationContext
        // 仅看安全设置还不够：系统/NMS 可能仍禁用监听器（设置里却有组件名），此时
        // listenerConnected=false。只有实际连上并持续收到通知回调才算权限正常。
        val listenerMissing = !ListenerConnection.isEnabled(app) || !ListenerConnection.isConnected()
        val notificationsMissing = !NotificationPermissionSelfHeal.postNotificationsGranted(app) ||
            !NotificationPermissionSelfHeal.appNotificationsEnabled(app)
        if (!listenerMissing && !notificationsMissing) {
            if (lastPermissionAlertAt != 0L) {
                clearPermissionAlert(app)
                lastPermissionAlertAt = 0L
            }
            return
        }
        val now = SystemClock.elapsedRealtime()
        if (lastPermissionAlertAt != 0L &&
            now - lastPermissionAlertAt < PERMISSION_ALERT_INTERVAL_MS
        ) {
            return
        }
        lastPermissionAlertAt = now
        postPermissionAlert(listenerMissing, notificationsMissing)
    }

    private fun postPermissionAlert(listenerMissing: Boolean, notificationsMissing: Boolean) {
        try {
            val manager = getSystemService(NotificationManager::class.java) ?: return
            ensureChannel(
                manager,
                CHANNEL_ID_ALERT,
                "权限恢复提醒",
                NotificationManager.IMPORTANCE_HIGH
            )
            val alert = manager.getNotificationChannel(CHANNEL_ID_ALERT)
            val channelId = if (alert != null &&
                alert.importance != NotificationManager.IMPORTANCE_NONE
            ) {
                CHANNEL_ID_ALERT
            } else {
                activeChannelId
            }
            val reason = when {
                listenerMissing && notificationsMissing -> "通知使用权和通知总开关均被关闭"
                listenerMissing -> "通知使用权已失效"
                else -> "应用通知被关闭"
            }
            val openIntent = PendingIntent.getActivity(
                this,
                REQUEST_ALERT,
                Intent(this, MainActivity::class.java).apply {
                    flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
                },
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            )
            val notification = NotificationCompat.Builder(this, channelId)
                .setSmallIcon(R.drawable.ic_stat_guard)
                .setContentTitle("ADeona 需要恢复通知权限")
                .setContentText(reason)
                .setStyle(
                    NotificationCompat.BigTextStyle()
                        .bigText("$reason，ADeona 目前无法拦截广告。点按打开应用并重新授权。")
                )
                .setContentIntent(openIntent)
                .setAutoCancel(true)
                .setOngoing(false)
                .setOnlyAlertOnce(false)
                .setShowWhen(true)
                .setCategory(NotificationCompat.CATEGORY_STATUS)
                .setPriority(NotificationCompat.PRIORITY_HIGH)
                .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
                .build()
            manager.notify(NOTIFICATION_ID_ALERT, notification)
            Log.w(TAG, "通知权限缺失，已发出恢复提醒: $reason")
        } catch (t: Throwable) {
            Log.w(TAG, "发出权限恢复提醒失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    private fun buildNotification(state: DashboardState): Notification {
        val openIntent = PendingIntent.getActivity(
            this,
            REQUEST_OPEN,
            Intent(this, MainActivity::class.java).apply {
                flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            },
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val pauseIntent = PendingIntent.getBroadcast(
            this,
            REQUEST_PAUSE,
            Intent(this, GuardActionReceiver::class.java).setAction(ACTION_PAUSE),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val status = guardStatusLine(state)
        return NotificationCompat.Builder(this, activeChannelId)
            .setSmallIcon(R.drawable.ic_stat_guard)
            .setContentTitle("ADeona 常驻防护运行中")
            .setContentText(status)
            .setStyle(
                NotificationCompat.BigTextStyle()
                    .bigText("$status\n离开应用后会自动从最近任务移除，常驻防护继续运行；点按打开应用。")
            )
            .setContentIntent(openIntent)
            .setOngoing(true)
            .setAutoCancel(false)
            .setOnlyAlertOnce(true)
            .setShowWhen(false)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .addAction(R.drawable.ic_stat_guard, "暂停保护", pauseIntent)
            .build()
    }
}
