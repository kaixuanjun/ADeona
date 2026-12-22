package com.adeona.app.core.feedback

import com.adeona.app.core.update.JsonLite
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** 反馈上传纯逻辑单测：归一化、载荷构造、入参校验失败路径（不触网）。 */
class FeedbackUploaderTest {

    @Test
    fun `normalizeUploader blanks to anonymous and strips control characters`() {
        assertEquals("匿名", FeedbackUploader.normalizeUploader(""))
        assertEquals("匿名", FeedbackUploader.normalizeUploader(" \t\n\r "))
        assertEquals("alice", FeedbackUploader.normalizeUploader("  alice\u0000  "))
        assertEquals("张三", FeedbackUploader.normalizeUploader("\u0007张三\u0008"))
        assertEquals("bob smith", FeedbackUploader.normalizeUploader("bob smith"))
    }

    @Test
    fun `normalizeUploader truncates by unicode code points not utf16 units`() {
        val thirtyThree = "测".repeat(33)
        val cut = FeedbackUploader.normalizeUploader(thirtyThree)
        assertEquals(32, cut.codePointCount(0, cut.length))
        assertEquals("测".repeat(32), cut)

        // 每个 emoji 是 2 个 UTF-16 char、1 个 code point：32 个 emoji 必须完整保留，不能截断半个代理对
        val emojis = "😀".repeat(40)
        val cutEmoji = FeedbackUploader.normalizeUploader(emojis)
        assertEquals(32, cutEmoji.codePointCount(0, cutEmoji.length))
        assertEquals("😀".repeat(32), cutEmoji)
        assertFalse(cutEmoji.contains('\uFFFD'))
    }

    @Test
    fun `buildPayload produces contract-shaped json with escaped document`() {
        val document = "{\"text\":\"限时 \\\"促销\\\" \\n\",\"label\":1}\n"
        val payload = FeedbackUploader.buildPayload(document, "  tester\u0001 ", "1.2.0", "5.0.0")
        val obj = JsonLite.parseObject(payload)
        assertEquals("adeona-feedback-v1", obj["schema"])
        assertEquals(true, obj["consent"])
        assertEquals("tester", obj["uploader"])
        assertEquals("1.2.0", obj["clientVersion"])
        assertEquals("5.0.0", obj["modelVersion"])
        assertEquals(document, obj["document"])
        // document 必须是原样 JSONL 字符串（解析后仍能逐行解析）
        val firstLine = (obj["document"] as String).trimEnd('\n')
        assertEquals("限时 \"促销\" \n", JsonLite.parseObject(firstLine)["text"])
    }

    @Test
    fun `buildPayload applies uploader normalization before writing`() {
        val payload = FeedbackUploader.buildPayload("{\"text\":\"x\"}\n", "   ", "1.2.0", "5.0.0")
        assertEquals("匿名", JsonLite.parseObject(payload)["uploader"])
    }

    @Test
    fun `upload fails fast on empty endpoint without network`() = runBlocking {
        val r = FeedbackUploader.upload("", "{\"text\":\"x\"}\n", "tester", "1.2.0", "5.0.0")
        assertFalse(r.ok)
        assertTrue(r.message.isNotBlank())
        assertEquals(null, r.uploadId)
        assertEquals(0, r.accepted)
    }

    @Test
    fun `upload rejects non https endpoint without network`() = runBlocking {
        val r = FeedbackUploader.upload("http://example.invalid/v1/feedback", "{\"text\":\"x\"}\n", "tester", "1.2.0", "5.0.0")
        assertFalse(r.ok)
        assertTrue(r.message.isNotBlank())
    }

    @Test
    fun `upload rejects malformed endpoint and empty document`() = runBlocking {
        val badUrl = FeedbackUploader.upload("not a url", "{\"text\":\"x\"}\n", "tester", "1.2.0", "5.0.0")
        assertFalse(badUrl.ok)
        assertTrue(badUrl.message.isNotBlank())

        val emptyDoc = FeedbackUploader.upload("https://example.invalid/v1/feedback", "", "tester", "1.2.0", "5.0.0")
        assertFalse(emptyDoc.ok)
        assertNotNull(emptyDoc.message)
        assertTrue(emptyDoc.message.isNotBlank())
    }
}
