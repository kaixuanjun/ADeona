package com.adeona.app.service

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import com.adeona.app.core.AppGraph
import com.adeona.app.core.model.NotificationEvent
import com.adeona.app.core.policy.AdDecision
import com.adeona.app.core.policy.NotificationPolicy
import com.adeona.app.core.policy.PolicyDecision
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicBoolean

/**
 * NotificationListenerService front-end for ADeona (docs/CONTRACTS.md section 2.7).
 *
 * Posted notifications are converted to [NotificationEvent], filtered structurally by
 * [NotificationPolicy], classified off the main thread, and cancelled only when the model
 * probability reaches the user's threshold. Every exception is swallowed (fail-open).
 */
class AdGuardListenerService : NotificationListenerService() {

    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val labelCache = ConcurrentHashMap<String, String>()
    private val connectedFlag = AtomicBoolean(false)

    override fun onCreate() {
        super.onCreate()
        try {
            if (!AppGraph.isInitialized()) AppGraph.init(applicationContext)
        } catch (t: Throwable) {
            Log.w(TAG, "AppGraph 初始化失败: ${t.javaClass.simpleName}: ${t.message}", t)
        }
    }

    override fun onListenerConnected() {
        super.onListenerConnected()
        connectedFlag.set(true)
        try {
            if (!AppGraph.isInitialized()) AppGraph.init(applicationContext)
            AppGraph.repository.onListenerConnected(true)
            AppGraph.repository.refreshSystemStatus()
            // 监听服务重新连上时顺带确认常驻通知仍在运行；进程刚被系统重建时尤其重要。
            try {
                GuardService.sync(applicationContext)
                GuardService.clearPermissionAlert(applicationContext)
            } catch (t: Throwable) {
                Log.w(TAG, "恢复常驻防护服务失败: ${t.javaClass.simpleName}: ${t.message}")
            }
            // Settings.Secure sometimes commits enabled_notification_listeners
            // slightly after the listener callback; re-read once so the guard
            // notification and dashboard converge without an Activity resume.
            serviceScope.launch {
                delay(1_200)
                if (connectedFlag.get()) {
                    try {
                        AppGraph.repository.refreshSystemStatus()
                    } catch (t: Throwable) {
                        Log.w(TAG, "延迟刷新状态失败: ${t.message}", t)
                    }
                }
            }
        } catch (t: Throwable) {
            Log.w(TAG, "onListenerConnected 处理失败: ${t.message}", t)
        }
    }

    override fun onListenerDisconnected() {
        super.onListenerDisconnected()
        connectedFlag.set(false)
        try {
            if (AppGraph.isInitialized()) AppGraph.repository.onListenerConnected(false)
        } catch (t: Throwable) {
            Log.w(TAG, "onListenerDisconnected 处理失败: ${t.message}", t)
        }
        // 断连是权限被回收的最早信号：立刻安排看门狗并在后台尝试用 Shizuku 自愈，
        // 不等待 GuardService 的 60 秒心跳（此时 GuardService 也可能已被系统回收）。
        try {
            GuardWatchdog.schedule(applicationContext)
            serviceScope.launch {
                try {
                    if (!AppGraph.isInitialized() ||
                        !AppGraph.repository.settings.value.enabled
                    ) {
                        return@launch
                    }
                    val heal = withContext(Dispatchers.IO) {
                        NotificationPermissionSelfHeal.repairIfNeeded(applicationContext)
                    }
                    if (heal.repaired) {
                        Log.i(TAG, "监听断开后权限自愈: ${heal.detail}")
                    }
                    GuardService.sync(applicationContext)
                } catch (t: Throwable) {
                    Log.w(TAG, "监听断开后立即自愈失败: ${t.javaClass.simpleName}: ${t.message}")
                }
            }
        } catch (t: Throwable) {
            Log.w(TAG, "监听断开后安排自愈失败: ${t.javaClass.simpleName}: ${t.message}")
        }

        // 厂商 ROM 或系统组件重启后，onListenerDisconnected 可能不会自动触发重新绑定。
        // 只要通知使用权仍然开启，就主动请求系统重绑，并做几次退避重试。
        try {
            if (ListenerConnection.isEnabled(applicationContext)) {
                ListenerConnection.requestRebind(applicationContext, force = true)
                serviceScope.launch {
                    for (waitMs in longArrayOf(2_000L, 8_000L, 20_000L)) {
                        delay(waitMs)
                        if (connectedFlag.get() || !ListenerConnection.isEnabled(applicationContext)) {
                            return@launch
                        }
                        ListenerConnection.requestRebind(applicationContext, force = true)
                    }
                }
            }
        } catch (t: Throwable) {
            Log.w(TAG, "监听断开后请求重绑失败: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        if (sbn == null) return
        try {
            if (!AppGraph.isInitialized()) AppGraph.init(applicationContext)
            val repository = AppGraph.repository
            val event = buildEvent(sbn)
            val settings = repository.settings.value
            val ownPackage = applicationContext.packageName
            val decision = NotificationPolicy.evaluate(event, settings, ownPackage)
            if (decision !is PolicyDecision.Classify) return

            val classifyText = NotificationPolicy.buildClassifyText(event)
            val classifier = AppGraph.classifier
            val key = sbn.key
            val notificationId = sbn.id
            val tag = sbn.tag

            serviceScope.launch {
                try {
                    if (classifier.modelInfo.value?.ready != true) {
                        classifier.initialize()
                    }
                    if (classifier.modelInfo.value?.ready != true) {
                        Log.w(TAG, "模型未就绪，fail-open 跳过: ${event.packageName}")
                        return@launch
                    }
                    val result = withContext(Dispatchers.Default) { classifier.classify(classifyText) }
                    if (classifier.modelInfo.value?.ready != true) {
                        Log.w(TAG, "模型状态异常，fail-open 跳过: ${event.packageName}")
                        return@launch
                    }
                    val threshold = repository.settings.value.threshold
                    val pText = String.format(Locale.ROOT, "%.2f", result.adProbability)
                    if (AdDecision.shouldBlock(result.adProbability, threshold)) {
                        var cancelled = false
                        try {
                            if (!key.isNullOrEmpty()) {
                                cancelNotification(key)
                            } else {
                                cancelNotification(event.packageName, tag, notificationId)
                            }
                            cancelled = true
                        } catch (t: Throwable) {
                            Log.w(TAG, "cancelNotification 失败: ${t.message}")
                        }
                        if (cancelled && !key.isNullOrEmpty()) {
                            // cancelNotification() returns void and some ROMs drop the request
                            // silently. Confirm against activeNotifications before recording success
                            // and before spending a Shizuku shell round-trip.
                            delay(250)
                            cancelled = try {
                                activeNotifications?.none { it.key == key } ?: true
                            } catch (_: Throwable) {
                                true
                            }
                        }
                        if (!cancelled) {
                            // Optional Shizuku fallback; never blocks the main path.
                            cancelled = try {
                                AppGraph.shizuku.cancelViaShizuku(event.packageName, tag, notificationId)
                            } catch (_: Throwable) {
                                false
                            }
                        }
                        if (!cancelled) {
                            Log.w(TAG, "通知撤销未确认: pkg=${event.packageName} id=$notificationId")
                        }
                        val reason = if (cancelled) {
                            "AI 判定为广告营销 (p=$pText)"
                        } else {
                            "AI 判定为广告营销但撤销失败 (p=$pText)"
                        }
                        repository.recordClassification(event, result, true, reason)
                    } else {
                        repository.recordClassification(
                            event, result, false, "AI 判定为正常消息 (p=$pText)"
                        )
                    }
                } catch (t: Throwable) {
                    Log.w(TAG, "通知分类失败，fail-open: ${t.javaClass.simpleName}: ${t.message}", t)
                }
            }
        } catch (t: Throwable) {
            Log.w(TAG, "onNotificationPosted 处理失败: ${t.javaClass.simpleName}: ${t.message}", t)
        }
    }

    override fun onDestroy() {
        try {
            if (AppGraph.isInitialized()) {
                AppGraph.repository.onListenerConnected(false)
            }
        } catch (_: Throwable) {
        }
        // 服务被系统回收/销毁但通知使用权仍开启时，主动要求系统重新绑定，
        // 避免只剩“权限已开启”而监听长期断开的状态。
        try {
            if (ListenerConnection.isEnabled(applicationContext)) {
                ListenerConnection.requestRebind(applicationContext, force = true)
            }
        } catch (_: Throwable) {
        }
        try {
            serviceScope.cancel()
        } catch (_: Throwable) {
        }
        super.onDestroy()
    }

    // --- internals ------------------------------------------------------------

    private fun buildEvent(sbn: StatusBarNotification): NotificationEvent {
        val notification: Notification? = sbn.notification
        val extras = notification?.extras
        val flags = notification?.flags ?: 0
        val hasReply = try {
            notification?.actions?.any { action -> !action.remoteInputs.isNullOrEmpty() } == true
        } catch (_: Throwable) {
            false
        }
        return NotificationEvent(
            packageName = sbn.packageName ?: "",
            appLabel = resolveAppLabel(sbn.packageName ?: ""),
            title = extras?.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty(),
            text = extras?.getCharSequence(Notification.EXTRA_TEXT)?.toString().orEmpty(),
            bigText = extras?.getCharSequence(Notification.EXTRA_BIG_TEXT)?.toString().orEmpty(),
            subText = extras?.getCharSequence(Notification.EXTRA_SUB_TEXT)?.toString().orEmpty(),
            category = notification?.category,
            postedAt = sbn.postTime,
            isOngoing = (flags and Notification.FLAG_ONGOING_EVENT) != 0,
            isGroupSummary = (flags and Notification.FLAG_GROUP_SUMMARY) != 0,
            hasReplyAction = hasReply,
            notificationKey = sbn.key ?: "",
            notificationId = sbn.id,
            tag = sbn.tag
        )
    }

    private fun resolveAppLabel(pkg: String): String {
        if (pkg.isEmpty()) return ""
        labelCache[pkg]?.let { return it }
        val label = try {
            val pm = packageManager
            val info = pm.getApplicationInfo(pkg, 0)
            pm.getApplicationLabel(info).toString().ifBlank { pkg }
        } catch (_: Throwable) {
            pkg
        }
        labelCache[pkg] = label
        return label
    }

    companion object {
        private const val TAG = "AdGuardListener"
    }
}
