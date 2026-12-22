package com.adeona.app.core.policy

import com.adeona.app.core.model.AppSettings
import com.adeona.app.core.model.NotificationEvent
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class NotificationPolicyTest {

    private fun event(
        packageName: String = "com.example.app",
        title: String = "限时优惠",
        text: String = "全场五折，点击领取",
        bigText: String = "",
        subText: String = "",
        category: String? = null,
        isOngoing: Boolean = false,
        isGroupSummary: Boolean = false
    ) = NotificationEvent(
        packageName = packageName,
        appLabel = "Example",
        title = title,
        text = text,
        bigText = bigText,
        subText = subText,
        category = category,
        isOngoing = isOngoing,
        isGroupSummary = isGroupSummary
    )

    @Test
    fun `ordinary commerce notification is classified`() {
        assertEquals(PolicyDecision.Classify, NotificationPolicy.evaluate(event(), AppSettings(), "com.adeona.app"))
    }

    @Test
    fun `sms and chat notifications are never skipped`() {
        val sms = event(packageName = "com.android.mms", title = "10086", text = "【中国移动】验证码 123456，请勿泄露。")
        assertEquals(PolicyDecision.Classify, NotificationPolicy.evaluate(sms, AppSettings(), "com.adeona.app"))
        val wechat = event(packageName = "com.tencent.mm", title = "张三", text = "在吗？")
        assertEquals(PolicyDecision.Classify, NotificationPolicy.evaluate(wechat, AppSettings(), "com.adeona.app"))
    }

    @Test
    fun `structural passthrough conditions`() {
        val s = AppSettings()
        assertTrue(NotificationPolicy.evaluate(event(packageName = "com.adeona.app"), s, "com.adeona.app") is PolicyDecision.Passthrough)
        assertTrue(NotificationPolicy.evaluate(event(), s.copy(enabled = false), "com.adeona.app") is PolicyDecision.Passthrough)
        assertTrue(NotificationPolicy.evaluate(event(isOngoing = true), s, "com.adeona.app") is PolicyDecision.Passthrough)
        assertTrue(NotificationPolicy.evaluate(event(isGroupSummary = true), s, "com.adeona.app") is PolicyDecision.Passthrough)
        for (cat in listOf("call", "alarm", "transport", "progress", "CATEGORY_CALL")) {
            assertTrue(cat, NotificationPolicy.evaluate(event(category = cat), s, "com.adeona.app") is PolicyDecision.Passthrough)
        }
        assertTrue(NotificationPolicy.evaluate(event(title = " ", text = " ", subText = ""), s, "com.adeona.app") is PolicyDecision.Passthrough)
        assertTrue(NotificationPolicy.evaluate(event(packageName = "com.shop"), s.copy(whitelistedPackages = setOf("com.shop")), "com.adeona.app") is PolicyDecision.Passthrough)
        assertTrue(NotificationPolicy.evaluate(event(packageName = "com.shop"), s.copy(monitorAllApps = false, monitoredPackages = setOf("com.other")), "com.adeona.app") is PolicyDecision.Passthrough)
        assertEquals(PolicyDecision.Classify, NotificationPolicy.evaluate(event(packageName = "com.shop"), s.copy(monitorAllApps = false, monitoredPackages = setOf("com.shop")), "com.adeona.app"))
        assertTrue(NotificationPolicy.evaluate(event(title = "  张三  "), s.copy(trustedSenders = setOf("张三")), "com.adeona.app") is PolicyDecision.Passthrough)
        assertTrue(NotificationPolicy.evaluate(event(packageName = "android"), s, "com.adeona.app") is PolicyDecision.Passthrough)
        assertTrue(NotificationPolicy.evaluate(event(packageName = "com.android.systemui"), s, "com.adeona.app") is PolicyDecision.Passthrough)
    }

    @Test
    fun `normalizeSender trims and lowercases with Locale ROOT`() {
        assertEquals("张三", NotificationPolicy.normalizeSender("  张三  "))
        assertEquals("10086", NotificationPolicy.normalizeSender(" 10086 "))
        assertEquals("abc", NotificationPolicy.normalizeSender("ABC"))
        assertEquals("i̇stanbul", NotificationPolicy.normalizeSender("İstanbul"))
        assertEquals("", NotificationPolicy.normalizeSender("   "))
    }

    @Test
    fun `buildClassifyText prefers bigText when it adds content`() {
        assertEquals(
            "标题 正文内容 副标题",
            NotificationPolicy.buildClassifyText(event(title = "标题", text = "正文", bigText = "正文内容", subText = "副标题"))
        )
        assertEquals(
            "标题 正文",
            NotificationPolicy.buildClassifyText(event(title = "标题", text = "正文", bigText = "正文"))
        )
        assertEquals(
            "标题 正文",
            NotificationPolicy.buildClassifyText(event(title = "标题", text = "正文", bigText = "短"))
        )
        // Contract "折叠空白": each part is trimmed and internal whitespace runs collapse
        // to ONE space, so " 正  文 " keeps its internal space: "标题 正 文".
        assertEquals(
            "标题 正 文",
            NotificationPolicy.buildClassifyText(event(title = "  标题 ", text = " 正  文 "))
        )
        // Unicode whitespace (U+3000) is collapsed as well.
        assertEquals(
            "标题 正文",
            NotificationPolicy.buildClassifyText(event(title = "标题\u3000", text = "\u3000正文"))
        )
        assertEquals("china bank", NotificationPolicy.normalizeSender("China\u3000 Bank"))
    }
}
