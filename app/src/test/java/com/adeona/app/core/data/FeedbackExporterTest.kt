package com.adeona.app.core.data

import com.adeona.app.core.model.FeedbackLabel
import com.adeona.app.core.model.HistoryAction
import com.adeona.app.core.model.HistoryItem
import org.junit.Assert.assertEquals
import org.junit.Test

class FeedbackExporterTest {

    private fun item(
        id: Long = 1L,
        title: String = "限时优惠",
        text: String = "点击领取",
        feedback: FeedbackLabel = FeedbackLabel.CORRECT,
        score: Float = 0.93f,
        timestamp: Long = 1700000000000L
    ) = HistoryItem(
        id = id,
        packageName = "com.shop",
        appLabel = "购物应用",
        title = title,
        text = text,
        adProbability = score,
        action = HistoryAction.BLOCKED,
        reason = "AI 判定为广告营销 (p=0.93)",
        timestamp = timestamp,
        feedback = feedback,
        modelVersion = "1.0.0"
    )

    @Test
    fun `exports only labeled rows with contract schema`() {
        val out = FeedbackExporter.toJsonl(
            listOf(
                item(id = 1, feedback = FeedbackLabel.CORRECT, timestamp = 100L),
                item(id = 2, feedback = FeedbackLabel.NONE, timestamp = 200L),
                item(id = 3, feedback = FeedbackLabel.FALSE_POSITIVE, score = 0.5f, timestamp = 300L)
            )
        )
        val lines = out.split('\n')
        assertEquals(2, lines.size)
        assertEquals(
            "{\"text\":\"限时优惠 点击领取\",\"label\":1,\"source\":\"feedback\",\"app\":\"购物应用\",\"score\":0.93,\"timestamp\":100}",
            lines[0]
        )
        assertEquals(
            "{\"text\":\"限时优惠 点击领取\",\"label\":0,\"source\":\"feedback\",\"app\":\"购物应用\",\"score\":0.5,\"timestamp\":300}",
            lines[1]
        )
    }

    @Test
    fun `escapes json strings`() {
        val out = FeedbackExporter.toJsonl(
            listOf(item(title = "他说\"你好\"", text = "第一行\n第二行\\路径\t制表"))
        )
        assertEquals(
            "{\"text\":\"他说\\\"你好\\\" 第一行\\n第二行\\\\路径\\t制表\",\"label\":1,\"source\":\"feedback\",\"app\":\"购物应用\",\"score\":0.93,\"timestamp\":1700000000000}",
            out
        )
    }

    @Test
    fun `formats scores without scientific notation`() {
        assertEquals("0", FeedbackExporter.formatScore(0f))
        assertEquals("0", FeedbackExporter.formatScore(-1f))
        assertEquals("1", FeedbackExporter.formatScore(1f))
        assertEquals("1", FeedbackExporter.formatScore(2f))
        assertEquals("0.93", FeedbackExporter.formatScore(0.93f))
        assertEquals("0.000001", FeedbackExporter.formatScore(0.000001f))
        assertEquals("0", FeedbackExporter.formatScore(Float.NaN))
    }

    @Test
    fun `empty list yields empty string`() {
        assertEquals("", FeedbackExporter.toJsonl(emptyList()))
    }
}
