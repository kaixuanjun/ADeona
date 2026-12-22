package com.adeona.app.core.data

import com.adeona.app.core.model.FeedbackLabel
import com.adeona.app.core.model.HistoryAction
import com.adeona.app.core.model.HistoryItem
import com.adeona.app.core.model.MissedDocumentState
import com.adeona.app.core.model.PassedNotification
import com.adeona.app.core.update.JsonLite
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * task-16：统一训练记录文档（漏拦 missed_ad + 反馈 feedback 两类 source）的纯 JVM 单测。
 */
class UnifiedTrainingDocumentTest {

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

    private fun history(
        id: Long = 3L,
        packageName: String = "com.chat.app",
        appLabel: String = "聊天应用",
        title: String = "官方促销",
        text: String = "全场五折",
        adProbability: Float = 0.93f,
        modelVersion: String = "4.1.0",
        timestamp: Long = 456L,
        feedback: FeedbackLabel = FeedbackLabel.NONE
    ) = HistoryItem(
        id = id,
        packageName = packageName,
        appLabel = appLabel,
        title = title,
        text = text,
        adProbability = adProbability,
        action = HistoryAction.BLOCKED,
        reason = "ai:ad_probability",
        timestamp = timestamp,
        feedback = feedback,
        modelVersion = modelVersion
    )

    @Test
    fun `feedback line schema for correct and false positive`() {
        val correct = MissedAdDocument.toJsonlLine(history(id = 3L), FeedbackLabel.CORRECT)!!
        assertEquals(
            "{\"text\":\"官方促销 全场五折\",\"label\":1,\"source\":\"feedback\",\"app\":\"聊天应用\"," +
                "\"package\":\"com.chat.app\",\"score\":0.93,\"timestamp\":456," +
                "\"model_version\":\"4.1.0\",\"notification_id\":3}",
            correct
        )
        val wrong = MissedAdDocument.toJsonlLine(history(id = 3L), FeedbackLabel.FALSE_POSITIVE)!!
        assertTrue(wrong.contains("\"label\":0,\"source\":\"feedback\","))

        // 生成的行是合法 JSON，字段可回读
        val obj = JsonLite.parseObject(correct)
        assertEquals("feedback", obj["source"])
        assertEquals("官方促销 全场五折", obj["text"])
        assertEquals("com.chat.app", obj["package"])
        assertEquals(1L, obj["label"])
        assertEquals(3L, obj["notification_id"])

        // NONE 不进入文档
        assertNull(MissedAdDocument.toJsonlLine(history(id = 3L), FeedbackLabel.NONE))

        // 使用记录自带反馈标签的重载
        assertEquals(
            correct,
            MissedAdDocument.toJsonlLine(history(id = 3L, feedback = FeedbackLabel.CORRECT))
        )
        assertNull(MissedAdDocument.toJsonlLine(history(id = 3L, feedback = FeedbackLabel.NONE)))

        // 显式 label 优先于 item.feedback
        assertEquals(
            correct,
            MissedAdDocument.toJsonlLine(
                history(id = 3L, feedback = FeedbackLabel.FALSE_POSITIVE),
                FeedbackLabel.CORRECT
            )
        )
    }

    @Test
    fun `feedback line escapes text and stays single line`() {
        val item = history(
            id = 9L,
            title = "他说\"你好\"",
            text = "第一行\n第二行\\路径\t制表\u0001",
            appLabel = "聊\"天\n应用",
            packageName = "com.chat\\app",
            feedback = FeedbackLabel.FALSE_POSITIVE
        )
        val line = MissedAdDocument.toJsonlLine(item)!!
        val expectedText = "他说\\\"你好\\\" 第一行\\n第二行\\\\路径\\t制表\\u0001"
        val expectedApp = "聊\\\"天\\n应用"
        assertEquals(
            "{\"text\":\"$expectedText\",\"label\":0,\"source\":\"feedback\",\"app\":\"$expectedApp\"," +
                "\"package\":\"com.chat\\\\app\",\"score\":0.93,\"timestamp\":456," +
                "\"model_version\":\"4.1.0\",\"notification_id\":9}",
            line
        )
        assertEquals(1, MissedAdDocument.lines(line).size)
        val obj = JsonLite.parseObject(line)
        assertEquals("他说\"你好\" 第一行\n第二行\\路径\t制表\u0001", obj["text"])
        assertEquals(9L, MissedAdDocument.notificationIdOf(line))
        assertEquals("feedback", MissedAdDocument.sourceOf(line))
    }

    @Test
    fun `same id in different sources coexists and is removed independently`() {
        val p = passed(id = 5L, timestamp = 100L)
        val h = history(id = 5L, feedback = FeedbackLabel.CORRECT)
        val doc = MissedAdDocument.upsert(MissedAdDocument.upsert("", p), h)
        assertEquals(2, MissedAdDocument.lines(doc).size)
        assertEquals(2, MissedAdDocument.count(doc))
        assertEquals(setOf(5L), MissedAdDocument.ids(doc))
        assertEquals(
            MissedDocumentState(count = 2, markedIds = setOf(5L), markedFeedbackIds = setOf(5L)),
            MissedAdDocument.state(doc)
        )
        assertEquals(
            setOf(
                MissedAdDocument.Key(MissedAdDocument.SOURCE, 5L),
                MissedAdDocument.Key(MissedAdDocument.FEEDBACK_SOURCE, 5L)
            ),
            MissedAdDocument.keys(doc)
        )

        // 旧 remove(content, id) 只删漏拦行，feedback 行保留
        val noMissed = MissedAdDocument.remove(doc, 5L)
        assertEquals(listOf(MissedAdDocument.toJsonlLine(h)), MissedAdDocument.lines(noMissed))
        assertEquals(
            MissedDocumentState(count = 1, markedIds = emptySet(), markedFeedbackIds = setOf(5L)),
            MissedAdDocument.state(noMissed)
        )

        // 按 source 精确删除 feedback 行，漏拦行保留
        val noFeedback = MissedAdDocument.remove(doc, MissedAdDocument.FEEDBACK_SOURCE, 5L)
        assertEquals(listOf(MissedAdDocument.toJsonlLine(p)), MissedAdDocument.lines(noFeedback))
        assertEquals(
            MissedDocumentState(count = 1, markedIds = setOf(5L), markedFeedbackIds = emptySet()),
            MissedAdDocument.state(noFeedback)
        )
        // 重复删除幂等；未知 id 不改动
        assertEquals(noFeedback, MissedAdDocument.remove(noFeedback, MissedAdDocument.FEEDBACK_SOURCE, 5L))
        assertEquals(noFeedback, MissedAdDocument.remove(noFeedback, MissedAdDocument.FEEDBACK_SOURCE, 99L))
    }

    @Test
    fun `feedback upsert replaces label in place and none removes only feedback line`() {
        val p = passed(id = 1L, title = "漏拦一", timestamp = 100L)
        val h = history(id = 2L, title = "误判一", timestamp = 200L, feedback = FeedbackLabel.CORRECT)
        val doc = MissedAdDocument.upsert(MissedAdDocument.upsert("", p), h)
        assertEquals(listOf(MissedAdDocument.toJsonlLine(p), MissedAdDocument.toJsonlLine(h, FeedbackLabel.CORRECT)), MissedAdDocument.lines(doc))

        // 切换标签：同 (source, id) 原地替换，不新增行
        val switched = MissedAdDocument.upsert(doc, history(id = 2L, title = "误判一", timestamp = 200L), FeedbackLabel.FALSE_POSITIVE)
        assertEquals(
            listOf(
                MissedAdDocument.toJsonlLine(p),
                MissedAdDocument.toJsonlLine(history(id = 2L, title = "误判一", timestamp = 200L), FeedbackLabel.FALSE_POSITIVE)
            ),
            MissedAdDocument.lines(switched)
        )
        assertEquals(2, MissedAdDocument.count(switched))
        assertTrue(switched.contains("\"label\":0,\"source\":\"feedback\",\"app\":\"聊天应用\",\"package\":\"com.chat.app\",\"score\":0.93,\"timestamp\":200,"))

        // 重复同标签幂等
        assertEquals(
            switched,
            MissedAdDocument.upsert(
                switched,
                history(id = 2L, title = "误判一", timestamp = 200L),
                FeedbackLabel.FALSE_POSITIVE
            )
        )

        // NONE 移除 feedback 行，漏拦行不受影响
        val cleared = MissedAdDocument.upsert(switched, history(id = 2L), FeedbackLabel.NONE)
        assertEquals(listOf(MissedAdDocument.toJsonlLine(p)), MissedAdDocument.lines(cleared))
        assertEquals(MissedDocumentState(count = 1, markedIds = setOf(1L)), MissedAdDocument.state(cleared))

        // 移除不存在的 feedback 行不改动文档
        assertEquals(doc, MissedAdDocument.upsert(doc, history(id = 99L), FeedbackLabel.NONE))
    }

    @Test
    fun `upsert deduplicates duplicate keys of the same source`() {
        val a1 = MissedAdDocument.toJsonlLine(passed(id = 1L, title = "旧"))
        val a2 = MissedAdDocument.toJsonlLine(passed(id = 1L, title = "新"))
        val updated = MissedAdDocument.upsert("$a1\n$a2\n", passed(id = 1L, title = "又新"))
        assertEquals(listOf(MissedAdDocument.toJsonlLine(passed(id = 1L, title = "又新"))), MissedAdDocument.lines(updated))

        val f1 = MissedAdDocument.toJsonlLine(history(id = 2L), FeedbackLabel.CORRECT)!!
        val f2 = MissedAdDocument.toJsonlLine(history(id = 2L), FeedbackLabel.FALSE_POSITIVE)!!
        assertEquals(listOf(f2), MissedAdDocument.lines(MissedAdDocument.sanitize("$f1\n$f2\n")))
        assertEquals(listOf(f2), MissedAdDocument.lines(MissedAdDocument.upsert("$f1\n$f2\n", history(id = 2L, feedback = FeedbackLabel.FALSE_POSITIVE))))
    }

    @Test
    fun `sanitize keeps valid feedback and missed lines and drops malformed ones`() {
        val p = passed(id = 1L)
        val hC = history(id = 1L, feedback = FeedbackLabel.CORRECT)
        val hF = history(id = 2L, feedback = FeedbackLabel.FALSE_POSITIVE)
        val content = buildString {
            append(MissedAdDocument.toJsonlLine(p)).append('\n')
            append("not json").append('\n')
            append("{\"text\":\"x\",\"label\":1,\"notification_id\":5}").append('\n') // 缺 source
            append("{\"text\":\"x\",\"label\":1,\"source\":\"other\",\"notification_id\":6}").append('\n') // 非法 source
            append("{\"text\":\"x\",\"label\":1,\"source\":\"missed_ad\"}").append('\n') // 缺 id
            append(MissedAdDocument.toJsonlLine(hC)).append('\n')
            append("\n")
        }
        val clean = MissedAdDocument.sanitize(content)
        assertEquals(
            listOf(MissedAdDocument.toJsonlLine(p), MissedAdDocument.toJsonlLine(hC)),
            MissedAdDocument.lines(clean)
        )
        assertTrue(clean.endsWith("\n"))
        val s = MissedAdDocument.state(clean)
        assertEquals(2, s.count)
        assertEquals(setOf(1L), s.markedIds)
        assertEquals(setOf(1L), s.markedFeedbackIds)
        // 已规范文档 sanitize 幂等
        assertEquals(clean, MissedAdDocument.sanitize(clean))

        // 文档里已有的、DB 中已无对应行的 feedback 行同样保留
        val onlyFeedback = MissedAdDocument.sanitize("\n" + MissedAdDocument.toJsonlLine(hF) + "\r\nnot json\n")
        assertEquals(MissedAdDocument.toJsonlLine(hF) + "\n", onlyFeedback)
        assertEquals(1, MissedAdDocument.count(onlyFeedback))
        assertTrue(MissedAdDocument.state(onlyFeedback).markedIds.isEmpty())
        assertEquals(setOf(2L), MissedAdDocument.state(onlyFeedback).markedFeedbackIds)
    }

    @Test
    fun `sanitize dedupes per source-id and keeps first position with last content`() {
        val p1 = MissedAdDocument.toJsonlLine(passed(id = 1L))
        val hF2 = MissedAdDocument.toJsonlLine(history(id = 2L), FeedbackLabel.FALSE_POSITIVE)!!
        val hC1 = MissedAdDocument.toJsonlLine(history(id = 1L), FeedbackLabel.CORRECT)!!
        val fC2 = MissedAdDocument.toJsonlLine(history(id = 2L), FeedbackLabel.CORRECT)!!
        val p2 = MissedAdDocument.toJsonlLine(passed(id = 2L))

        // F2 重复：保留首次位置、最后内容 fC2；M2 与 F2 同数字 id 但不同 source，互不去重
        val clean = MissedAdDocument.sanitize("$p1\n$hF2\n$hC1\n$fC2\n$p2\n")
        assertEquals(listOf(p1, fC2, hC1, p2), MissedAdDocument.lines(clean))
        assertEquals(4, MissedAdDocument.count(clean))
        assertEquals(
            MissedDocumentState(count = 4, markedIds = setOf(1L, 2L), markedFeedbackIds = setOf(1L, 2L)),
            MissedAdDocument.state(clean)
        )
    }

    @Test
    fun `source and id inside escaped text are not mistaken for real keys`() {
        val tricky = passed(
            id = 42L,
            title = "{\"source\":\"feedback\",\"notification_id\":999}",
            text = "假 key \"source\":\"missed_ad\""
        )
        val line = MissedAdDocument.toJsonlLine(tricky)
        assertEquals("missed_ad", MissedAdDocument.sourceOf(line))
        assertEquals(42L, MissedAdDocument.notificationIdOf(line))
        assertEquals(MissedAdDocument.Key("missed_ad", 42L), MissedAdDocument.keyOf(line))
        assertEquals(1, MissedAdDocument.count(line))
        assertEquals(
            MissedDocumentState(count = 1, markedIds = setOf(42L)),
            MissedAdDocument.state(line)
        )

        val trickyFeedback = history(
            id = 8L,
            title = "{\"source\":\"missed_ad\",\"notification_id\":1}",
            text = "x"
        )
        val fLine = MissedAdDocument.toJsonlLine(trickyFeedback, FeedbackLabel.FALSE_POSITIVE)!!
        assertEquals(MissedAdDocument.Key("feedback", 8L), MissedAdDocument.keyOf(fLine))
        assertEquals(1, MissedAdDocument.count(fLine))
    }

    @Test
    fun `empty and malformed documents have empty state`() {
        assertEquals("", MissedAdDocument.sanitize(""))
        assertEquals("", MissedAdDocument.sanitize("garbage\n\nnot json\n"))
        assertEquals(0, MissedAdDocument.count(""))
        assertEquals(0, MissedAdDocument.count("\n\n"))
        assertEquals(MissedDocumentState(), MissedAdDocument.state(""))
        assertEquals(MissedDocumentState(), MissedAdDocument.state("garbage\n\nnot json\n"))
        assertEquals(MissedAdDocument.state(""), MissedAdDocument.state(MissedAdDocument.remove("", 1L)))
        val empty = MissedDocumentState()
        assertEquals(0, empty.count)
        assertTrue(empty.markedIds.isEmpty())
        assertTrue(empty.markedFeedbackIds.isEmpty())
        assertNull(MissedAdDocument.keyOf("not json"))
        assertNull(MissedAdDocument.sourceOf("{\"source\":\"other\",\"notification_id\":1}"))
    }

    @Test
    fun `legacy missed_ad documents stay compatible when feedback rows are added`() {
        val legacyLine = MissedAdDocument.toJsonlLine(passed(id = 7L))
        val legacyDoc = "$legacyLine\n"
        assertEquals(legacyDoc, MissedAdDocument.sanitize(legacyDoc))
        assertEquals(1, MissedAdDocument.count(legacyDoc))
        assertEquals(MissedDocumentState(count = 1, markedIds = setOf(7L)), MissedAdDocument.state(legacyDoc))

        val feedbackItem = history(id = 3L, feedback = FeedbackLabel.CORRECT)
        val feedbackLine = MissedAdDocument.toJsonlLine(feedbackItem)!!
        val updated = MissedAdDocument.upsert(legacyDoc, feedbackItem)
        assertEquals(listOf(legacyLine, feedbackLine), MissedAdDocument.lines(updated))
        assertEquals(2, MissedAdDocument.count(updated))
        assertEquals(
            MissedDocumentState(count = 2, markedIds = setOf(7L), markedFeedbackIds = setOf(3L)),
            MissedAdDocument.state(updated)
        )
        // 旧版 add 漏栏后再删掉该 feedback 行，回到原漏拦文档
        assertEquals(legacyDoc, MissedAdDocument.upsert(updated, feedbackItem, FeedbackLabel.NONE))
        // 旧漏拦 doc 继续按原方式追加漏拦行
        val p8 = passed(id = 8L)
        assertEquals(
            MissedAdDocument.toDocument(listOf(passed(id = 7L), p8)),
            MissedAdDocument.upsert(legacyDoc, p8)
        )
    }
}
