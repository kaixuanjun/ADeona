package com.adeona.app.core.model

/**
 * Core data models shared by the runtime, repository and UI layers.
 *
 * Signatures follow docs/CONTRACTS.md section 2.1 verbatim; do not rename fields.
 */
enum class HistoryAction { BLOCKED, ALLOWED }

enum class FeedbackLabel { NONE, CORRECT, FALSE_POSITIVE }

data class NotificationEvent(
    val packageName: String,
    val appLabel: String,
    val title: String,
    val text: String,
    val bigText: String = "",
    val subText: String = "",
    val category: String? = null,
    val postedAt: Long = System.currentTimeMillis(),
    val isOngoing: Boolean = false,
    val isGroupSummary: Boolean = false,
    val hasReplyAction: Boolean = false,
    val notificationKey: String = "",
    val notificationId: Int = 0,
    val tag: String? = null
)

data class ClassificationResult(
    val isAd: Boolean,
    val adProbability: Float,
    val latencyMs: Long,
    val modelVersion: String,
    val label: String = if (isAd) "广告营销" else "正常消息"
)

data class HistoryItem(
    val id: Long,
    val packageName: String,
    val appLabel: String,
    val title: String,
    val text: String,
    val adProbability: Float,
    val action: HistoryAction,
    val reason: String,
    val timestamp: Long,
    val feedback: FeedbackLabel = FeedbackLabel.NONE,
    val modelVersion: String = ""
)

/** AI 放行（未拦截）的通知，供记录页“未拦截列表”展示与漏拦标记。 */
data class PassedNotification(
    val id: Long,
    val packageName: String,
    val appLabel: String,
    val title: String,
    val text: String,
    val adProbability: Float,
    val modelVersion: String,
    val timestamp: Long
)

/**
 * 统一训练记录文档（待导出文档）的状态：
 * - [count]：文档内有效记录总数（漏拦 + 反馈两类 source）；
 * - [markedIds]：漏拦（source=`missed_ad`）记录的 notification_id 集合；
 * - [markedFeedbackIds]：反馈（source=`feedback`，即历史记录被标记为准确/误拦）记录的历史 id 集合。
 */
data class MissedDocumentState(
    val count: Int = 0,
    val markedIds: Set<Long> = emptySet(),
    val markedFeedbackIds: Set<Long> = emptySet()
)

data class ModelInfo(
    val name: String,
    val version: String,
    val maxLength: Int,
    val vocabSize: Int,
    val architecture: String,
    val quantization: String,
    val sizeBytes: Long,
    val threshold: Float,
    val metrics: Map<String, Double> = emptyMap(),
    val ready: Boolean = false
)

data class AppSettings(
    val enabled: Boolean = true,
    val threshold: Float = 0.75f,
    val monitorAllApps: Boolean = true,
    val monitoredPackages: Set<String> = emptySet(),
    val whitelistedPackages: Set<String> = emptySet(),
    val trustedSenders: Set<String> = emptySet(),
    val storeAllowedHistory: Boolean = false,
    val darkMode: Int = 0, // 0 跟随系统, 1 浅色, 2 深色
    /** 离开应用后是否自动结束并移除最近任务卡片。默认保留卡片，便于在厂商最近任务里锁定以防一键清理。 */
    val removeFromRecentsOnLeave: Boolean = false,
    val onboarded: Boolean = false
)

data class ShizukuStatus(
    val installed: Boolean = false,
    val running: Boolean = false,
    val permission: Boolean = false,
    val uid: Int = -1
)

data class ShizukuActionResult(val success: Boolean, val output: String)

data class Stats(
    val totalScanned: Int = 0,
    val totalBlocked: Int = 0,
    val todayBlocked: Int = 0,
    val todayScanned: Int = 0,
    val feedbackCount: Int = 0,
    val falsePositives: Int = 0,
    val correctFeedback: Int = 0
)

data class DashboardState(
    val protectionEnabled: Boolean = true,
    val listenerConnected: Boolean = false,
    val listenerEnabled: Boolean = false,
    val shizuku: ShizukuStatus = ShizukuStatus(),
    val batteryWhitelisted: Boolean = false,
    val modelReady: Boolean = false,
    val modelInfo: ModelInfo? = null,
    val settings: AppSettings = AppSettings(),
    val stats: Stats = Stats(),
    val recent: List<HistoryItem> = emptyList()
)
