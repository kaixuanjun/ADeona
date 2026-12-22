package com.adeona.app.core.data

import com.adeona.app.core.model.MissedDocumentState
import com.adeona.app.core.model.PassedNotification
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MissedAdDocumentTest {

    private fun passed(
        id: Long = 7L,
        packageName: String = "com.shop.app",
        appLabel: String = "购物应用",
        title: String = "限时优惠",
        text: String = "点击领取",
        adProbability: Float = 0.31f,
        modelVersion: String = "4.1.0",
        timestamp: Long = 123L
    ) = PassedNotification(
        id = id,
        packageName = packageName,
        appLabel = appLabel,
        title = title,
        text = text,
        adProbability = adProbability,
        modelVersion = modelVersion,
        timestamp = timestamp
    )

    @Test
    fun `formats one line matching the contract schema`() {
        val line = MissedAdDocument.toJsonlLine(passed())
        assertEquals(
            "{\"text\":\"限时优惠 点击领取\",\"label\":1,\"source\":\"missed_ad\",\"app\":\"购物应用\"," +
                "\"package\":\"com.shop.app\",\"score\":0.31,\"timestamp\":123," +
                "\"model_version\":\"4.1.0\",\"notification_id\":7}",
            line
        )
        assertTrue(line.contains("\"label\":1"))
        assertTrue(line.contains("\"source\":\"missed_ad\""))
        assertTrue(!line.contains("\n"))
    }

    @Test
    fun `reuses FeedbackExporter score formatting and text combining`() {
        val item = passed(adProbability = 0.30000001f, title = " 标题 ", text = " 第一行\n第二行  ")
        val line = MissedAdDocument.toJsonlLine(item)
        assertTrue(line.contains("\"score\":" + FeedbackExporter.formatScore(item.adProbability) + ","))
        assertTrue(line.contains("\"score\":0.3,"))
        assertEquals("标题 第一行\n第二行", FeedbackExporter.combineText(item.title, item.text))
        assertTrue(line.contains("\"text\":\"标题 第一行\\n第二行\""))
        assertEquals("0", FeedbackExporter.formatScore(0f))
        assertEquals("1", FeedbackExporter.formatScore(1f))
    }

    @Test
    fun `combineText trims parts only and keeps inner whitespace`() {
        assertEquals("标题 正文", FeedbackExporter.combineText("  标题  ", "  正文  "))
        assertEquals("正文", FeedbackExporter.combineText("   ", "  正文  "))
        assertEquals("标题", FeedbackExporter.combineText(" 标题 ", "   "))
        assertEquals("", FeedbackExporter.combineText("  ", "  "))
        assertEquals("甲\t乙 丙  丁", FeedbackExporter.combineText("甲\t乙", "丙  丁"))
        // 只有正文带内部换行/制表时保留
        assertEquals("标题 一\n二\t三", FeedbackExporter.combineText("标题", "一\n二\t三"))
        val empty = MissedAdDocument.toJsonlLine(passed(title = "  ", text = "  "))
        assertTrue(empty.contains("\"text\":\"\""))
        val titleOnly = MissedAdDocument.toJsonlLine(passed(title = " 只有标题 ", text = ""))
        assertTrue(titleOnly.contains("\"text\":\"只有标题\""))
    }

    @Test
    fun `escapes quotes backslashes newlines tabs and control characters`() {
        val item = passed(
            title = "他说\"你好\"",
            text = "第一行\n第二行\\路径\t制表\u0001结束",
            appLabel = "购物\"应用\n换行",
            packageName = "com.shop\\app",
            modelVersion = "4.1.0-\"beta\""
        )
        val line = MissedAdDocument.toJsonlLine(item)
        val expectedText = "他说\\\"你好\\\" 第一行\\n第二行\\\\路径\\t制表\\u0001结束"
        val expectedApp = "购物\\\"应用\\n换行"
        assertEquals(
            "{\"text\":\"$expectedText\",\"label\":1,\"source\":\"missed_ad\",\"app\":\"$expectedApp\"," +
                "\"package\":\"com.shop\\\\app\",\"score\":0.31,\"timestamp\":123," +
                "\"model_version\":\"4.1.0-\\\"beta\\\"\",\"notification_id\":7}",
            line
        )
        // 转义后必须仍是单行（换行都变字面 \n），否则会破坏 JSONL 行结构
        assertEquals(1, MissedAdDocument.lines(line).size)
        assertEquals(7L, MissedAdDocument.notificationIdOf(line))
    }

    @Test
    fun `notification id inside escaped text is not mistaken for the real key`() {
        val item = passed(id = 42L, title = "{\"notification_id\":999}", text = "假 key \"notification_id\":5")
        val line = MissedAdDocument.toJsonlLine(item)
        assertTrue(line.contains("\\\"notification_id\\\":999"))
        assertEquals(42L, MissedAdDocument.notificationIdOf(line))
        assertEquals(setOf(42L), MissedAdDocument.ids(line + "\n"))
    }

    @Test
    fun `parses id and tolerates missing or malformed lines`() {
        val good = MissedAdDocument.toJsonlLine(passed(id = 5L))
        assertEquals(5L, MissedAdDocument.notificationIdOf(good))
        assertNull(MissedAdDocument.notificationIdOf("not json"))
        assertNull(MissedAdDocument.notificationIdOf("{\"text\":\"x\",\"label\":1}"))
        assertNull(MissedAdDocument.notificationIdOf("{\"notification_id\":abc}"))
        assertNull(MissedAdDocument.notificationIdOf(""))
        assertEquals(emptySet<Long>(), MissedAdDocument.ids("garbage\n\nnot json\n"))
        assertEquals(0, MissedAdDocument.count("garbage\n\nnot json\n"))
    }

    @Test
    fun `document groups lines with trailing newline and empty doc is empty`() {
        val a = passed(id = 1L, timestamp = 100L)
        val b = passed(id = 2L, timestamp = 200L)
        assertEquals("", MissedAdDocument.toDocument(emptyList()))
        // 文档保持传入顺序（倒序由仓库按 timestamp 提供），每条一行、以 \n 结尾
        assertEquals(listOf(MissedAdDocument.toJsonlLine(b), MissedAdDocument.toJsonlLine(a)), MissedAdDocument.lines(MissedAdDocument.toDocument(listOf(b, a))))
        assertTrue(MissedAdDocument.toDocument(listOf(b, a)).endsWith("\n"))
    }

    @Test
    fun `upsert writes new id at end and replaces same id in place`() {
        val a1 = passed(id = 1L, title = "旧标题", timestamp = 100L)
        val b = passed(id = 2L, title = "第二条", timestamp = 200L)
        val a2 = passed(id = 1L, title = "新标题", adProbability = 0.5f, timestamp = 300L)
        val c = passed(id = 3L, title = "第三条", timestamp = 400L)

        val doc12 = MissedAdDocument.toDocument(listOf(a1, b))
        assertEquals(setOf(1L, 2L), MissedAdDocument.ids(doc12))
        assertEquals(2, MissedAdDocument.count(doc12))

        // 同 id 替换：位置不变（id 稳定、顺序稳定），内容更新为新行
        val replaced = MissedAdDocument.upsert(doc12, a2)
        assertEquals(listOf(MissedAdDocument.toJsonlLine(a2), MissedAdDocument.toJsonlLine(b)), MissedAdDocument.lines(replaced))
        assertEquals(listOf(1L, 2L), MissedAdDocument.ids(replaced).toList())
        assertEquals(2, MissedAdDocument.count(replaced))
        assertTrue(MissedAdDocument.lines(replaced)[0].contains("\"score\":0.5,"))

        // 重复标记同一 id 幂等
        assertEquals(replaced, MissedAdDocument.upsert(replaced, a2))

        // 新 id 追加到末尾
        val appended = MissedAdDocument.upsert(replaced, c)
        assertEquals(listOf(1L, 2L, 3L), MissedAdDocument.ids(appended).toList())
        assertEquals(MissedAdDocument.toJsonlLine(c), MissedAdDocument.lines(appended)[2])
        // 空文档开始 upsert
        assertEquals(MissedAdDocument.toDocument(listOf(a2)), MissedAdDocument.upsert("", a2))
    }

    @Test
    fun `remove deletes only the matching id and is idempotent`() {
        val a = passed(id = 1L)
        val b = passed(id = 2L)
        val c = passed(id = 3L)
        val doc = MissedAdDocument.toDocument(listOf(a, b, c))

        val removedB = MissedAdDocument.remove(doc, 2L)
        assertEquals(listOf(1L, 3L), MissedAdDocument.ids(removedB).toList())
        assertEquals(2, MissedAdDocument.count(removedB))
        assertEquals(removedB, MissedAdDocument.remove(removedB, 2L))

        // 不存在的 id：结果等价于规范化原文档
        assertEquals(MissedAdDocument.sanitize(doc), MissedAdDocument.remove(doc, 99L))
        // 删空
        assertEquals("", MissedAdDocument.remove(MissedAdDocument.toDocument(listOf(a)), 1L))
        // 从空文档删除
        assertEquals("", MissedAdDocument.remove("", 1L))
    }

    @Test
    fun `counts unique valid ids and tolerates corrupt blank and duplicate lines`() {
        val line1 = MissedAdDocument.toJsonlLine(passed(id = 1L))
        val line2 = MissedAdDocument.toJsonlLine(passed(id = 2L))
        val content = "\n$line1\r\n\nnot json\n$line1\n$line2\r\n"
        val lines = MissedAdDocument.lines(content)
        assertEquals(4, lines.size) // line1, "not json", line1, line2（CR 已去掉、空行已跳过）
        assertEquals(listOf(1L, null, 1L, 2L), lines.map { MissedAdDocument.notificationIdOf(it) })
        // 唯一有效 id 计数：重复与损坏行不重复计数
        assertEquals(2, MissedAdDocument.count(content))
        assertEquals(setOf(1L, 2L), MissedAdDocument.ids(content))
        assertEquals(MissedDocumentState(count = 2, markedIds = setOf(1L, 2L)), MissedAdDocument.state(content))
    }

    @Test
    fun `sanitize drops invalid lines and keeps last content per id`() {
        val a1 = MissedAdDocument.toJsonlLine(passed(id = 1L, title = "旧"))
        val a2 = MissedAdDocument.toJsonlLine(passed(id = 1L, title = "新"))
        val b = MissedAdDocument.toJsonlLine(passed(id = 2L, title = "二"))
        val content = "$a1\nnot json\n$b\n$a2\n"
        val clean = MissedAdDocument.sanitize(content)
        assertEquals(listOf(a2, b), MissedAdDocument.lines(clean))
        assertEquals(listOf(1L, 2L), MissedAdDocument.ids(clean).toList())
        assertEquals(2, MissedAdDocument.count(clean))
        assertTrue(clean.endsWith("\n"))
        // 已规范的文档 sanitize 为幂等
        assertEquals(clean, MissedAdDocument.sanitize(clean))
        assertEquals("", MissedAdDocument.sanitize(""))
        assertEquals("", MissedAdDocument.sanitize("garbage\n\nnot json\n"))
    }

    @Test
    fun `sanitize deduplicates consecutive and non-consecutive duplicate ids by last content`() {
        val a1 = MissedAdDocument.toJsonlLine(passed(id = 1L, title = "一"))
        val a2 = MissedAdDocument.toJsonlLine(passed(id = 1L, title = "一改"))
        val b = MissedAdDocument.toJsonlLine(passed(id = 2L, title = "二"))
        val c = MissedAdDocument.toJsonlLine(passed(id = 3L, title = "三"))
        assertEquals(listOf(a2, b, c), MissedAdDocument.lines(MissedAdDocument.sanitize("$a1\n$b\n$a2\n$c\n$c\n")))
        // 每一行都能解析出唯一 id 且可重复读取
        val state = MissedAdDocument.state("$a1\n$b\n$a2\n$c\n$c\n")
        assertEquals(3, state.count)
        assertEquals(setOf(1L, 2L, 3L), state.markedIds)
    }
}
