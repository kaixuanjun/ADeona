package com.adeona.app.ui.util

import com.adeona.app.core.model.FeedbackLabel
import com.adeona.app.core.model.HistoryItem
import com.adeona.app.core.model.MissedDocumentState

/**
 * 训练记录文档（本机待导出 JSONL）的三类样本计数，供记录页顶部卡片展示。
 *
 * 文档里的三类样本：
 * - 漏拦（missed）：在「未拦截」列表里标记为漏拦的放行通知（[MissedDocumentState.markedIds]）；
 * - 误拦（falsePositive）/ 准确（correct）：在「已拦截」列表里标记的反馈行，
 *   由 [MissedDocumentState.markedFeedbackIds] 与本次展示的历史记录求交集得出；
 * - 其余可能存在的旧行 / 无效行只计入 [total]，不计入任何一类。
 *
 * 纯 Kotlin，无 Android 依赖，便于 JVM 单测。
 */
data class TrainingDocCounts(
    val total: Int = 0,
    val missed: Int = 0,
    val falsePositive: Int = 0,
    val correct: Int = 0,
) {
    val isEmpty: Boolean get() = total <= 0
    val known: Int get() = missed + falsePositive + correct
}

/**
 * 计算训练记录文档的三类计数。
 * [history] 为已拦截历史列表（无条数上限）；[doc] 为核心层 MissedDocumentState 快照。
 */
fun summarizeTrainingDocument(
    history: List<HistoryItem>,
    doc: MissedDocumentState,
): TrainingDocCounts {
    val total = doc.count.coerceAtLeast(0)
    if (total == 0) return TrainingDocCounts()
    val markedFeedback = doc.markedFeedbackIds
    var correct = 0
    var falsePositive = 0
    for (item in history) {
        if (item.id !in markedFeedback) continue
        when (item.feedback) {
            FeedbackLabel.CORRECT -> correct++
            FeedbackLabel.FALSE_POSITIVE -> falsePositive++
            FeedbackLabel.NONE -> Unit
        }
    }
    return TrainingDocCounts(
        total = total,
        missed = doc.markedIds.size,
        falsePositive = falsePositive,
        correct = correct,
    )
}

/**
 * 顶部卡片副标题：
 * - 0 条：「暂无待导出的记录」；
 * - 有数据：「待导出 N 条 · 漏拦 a / 误拦 b / 准确 c」。
 * 文档里若残留无法归属的历史行，各类计数之和可能小于 N，此时仍如实显示各类计数。
 */
fun trainingDocSubtitle(counts: TrainingDocCounts): String = if (counts.isEmpty) {
    "暂无待导出的记录"
} else {
    "待导出 ${counts.total} 条 · 漏拦 ${counts.missed} / 误拦 ${counts.falsePositive} / 准确 ${counts.correct}"
}
