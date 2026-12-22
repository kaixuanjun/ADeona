package com.adeona.app.ui.util

import com.adeona.app.core.model.FeedbackLabel
import com.adeona.app.core.model.HistoryAction
import com.adeona.app.core.model.HistoryItem
import com.adeona.app.core.model.MissedDocumentState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class TrainingDocSummaryTest {

    private fun history(
        id: Long,
        feedback: FeedbackLabel,
    ) = HistoryItem(
        id = id,
        packageName = "com.example.app",
        appLabel = "测试应用",
        title = "标题$id",
        text = "正文$id",
        adProbability = 0.9f,
        action = HistoryAction.BLOCKED,
        reason = "test",
        timestamp = 1_000L + id,
        feedback = feedback,
        modelVersion = "test-1.0",
    )

    @Test
    fun emptyDocumentShowsNoRecordsSubtitle() {
        val counts = summarizeTrainingDocument(emptyList(), MissedDocumentState())
        assertTrue(counts.isEmpty)
        assertEquals(0, counts.total)
        assertEquals("暂无待导出的记录", trainingDocSubtitle(counts))
    }

    @Test
    fun emptyDocumentIgnoresStaleMarks() {
        // 文档清空后即便残留标记集合，也应显示 0 条。
        val counts = summarizeTrainingDocument(
            listOf(history(1, FeedbackLabel.CORRECT)),
            MissedDocumentState(count = 0, markedIds = setOf(9), markedFeedbackIds = setOf(1)),
        )
        assertTrue(counts.isEmpty)
        assertEquals("暂无待导出的记录", trainingDocSubtitle(counts))
    }

    @Test
    fun countsThreeKindsFromMarksAndHistory() {
        val history = listOf(
            history(1, FeedbackLabel.CORRECT),
            history(2, FeedbackLabel.FALSE_POSITIVE),
            history(3, FeedbackLabel.NONE),
            history(4, FeedbackLabel.CORRECT),
            history(5, FeedbackLabel.FALSE_POSITIVE),
        )
        val doc = MissedDocumentState(
            count = 5,
            markedIds = setOf(101L, 102L),
            markedFeedbackIds = setOf(1L, 2L, 3L, 4L),
        )
        val counts = summarizeTrainingDocument(history, doc)
        assertEquals(5, counts.total)
        assertEquals(2, counts.missed)
        assertEquals(1, counts.falsePositive)
        assertEquals(2, counts.correct)
        assertEquals("待导出 5 条 · 漏拦 2 / 误拦 1 / 准确 2", trainingDocSubtitle(counts))
    }

    @Test
    fun staleFeedbackMarksNotInHistoryAreNotCounted() {
        val history = listOf(history(1, FeedbackLabel.CORRECT))
        val doc = MissedDocumentState(
            count = 4,
            markedIds = setOf(7L),
            markedFeedbackIds = setOf(1L, 99L, 100L),
        )
        val counts = summarizeTrainingDocument(history, doc)
        assertEquals(4, counts.total)
        assertEquals(1, counts.missed)
        assertEquals(0, counts.falsePositive)
        assertEquals(1, counts.correct)
        assertEquals(2, counts.known)
        assertEquals("待导出 4 条 · 漏拦 1 / 误拦 0 / 准确 1", trainingDocSubtitle(counts))
    }

    @Test
    fun unmarkedFeedbackIsNotCounted() {
        val history = listOf(
            history(1, FeedbackLabel.CORRECT),
            history(2, FeedbackLabel.FALSE_POSITIVE),
        )
        val doc = MissedDocumentState(count = 1, markedIds = setOf(50L))
        val counts = summarizeTrainingDocument(history, doc)
        assertEquals(1, counts.total)
        assertEquals(1, counts.missed)
        assertEquals(0, counts.falsePositive)
        assertEquals(0, counts.correct)
        assertFalse(counts.isEmpty)
    }

    @Test
    fun negativeTotalIsTreatedAsEmpty() {
        val counts = summarizeTrainingDocument(
            emptyList(),
            MissedDocumentState(count = -3, markedIds = setOf(1L)),
        )
        assertTrue(counts.isEmpty)
        assertEquals("暂无待导出的记录", trainingDocSubtitle(counts))
    }
}
