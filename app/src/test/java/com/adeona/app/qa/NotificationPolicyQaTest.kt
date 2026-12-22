package com.adeona.app.qa

import com.adeona.app.core.model.AppSettings
import com.adeona.app.core.model.NotificationEvent
import com.adeona.app.core.policy.NotificationPolicy
import com.adeona.app.core.policy.PolicyDecision
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Independent QA contract tests for NotificationPolicy (docs/CONTRACTS.md 2.2).
 * Assertions cover the documented skip conditions, precedence and the fact that
 * SMS/chat/normal notifications are never structurally skipped.
 */
class NotificationPolicyQaTest {

    private val base = NotificationEvent(
        packageName = "com.tencent.mm",
        appLabel = "微信",
        title = "张三",
        text = "明天开会",
        category = "msg"
    )
    private val all = AppSettings(enabled = true, monitorAllApps = true)

    private fun isClassify(event: NotificationEvent, settings: AppSettings = all, own: String = "com.adeona.app"): Boolean =
        NotificationPolicy.evaluate(event, settings, own) is PolicyDecision.Classify

    private fun assertPassthrough(
        event: NotificationEvent,
        settings: AppSettings = all,
        own: String = "com.adeona.app"
    ) {
        val d = NotificationPolicy.evaluate(event, settings, own)
        assertTrue("expected passthrough but was $d", d is PolicyDecision.Passthrough)
        assertTrue((d as PolicyDecision.Passthrough).reason.isNotBlank())
    }

    @Test fun normalSmsAndChatAreClassified() {
        assertTrue(isClassify(base))
        assertTrue(isClassify(base.copy(packageName = "com.android.mms", category = "msg")))
        assertTrue(isClassify(base.copy(title = "10086", text = "【中国移动】您的流量已用尽，回复1办理流量包")))
    }

    @Test fun adTextIsNotStructurallySkipped() {
        val ad = base.copy(
            packageName = "com.taobao.taobao",
            title = "淘宝",
            text = "限时秒杀 全场五折 立即抢购，点击领取优惠券"
        )
        assertTrue(isClassify(ad))
    }

    @Test fun ownPackageIsSkippedFirstEvenIfDisabled() {
        assertPassthrough(base.copy(packageName = "com.adeona.app"), all.copy(enabled = false))
        assertPassthrough(base.copy(packageName = "com.adeona.app"))
    }

    @Test fun disabledMonitorIsSkipped() {
        assertPassthrough(base, all.copy(enabled = false))
        assertTrue(isClassify(base, all.copy(enabled = true)))
    }

    @Test fun ongoingAndGroupSummarySkipped() {
        assertPassthrough(base.copy(isOngoing = true))
        assertPassthrough(base.copy(isGroupSummary = true))
    }

    @Test fun functionalCategoriesSkippedCaseInsensitively() {
        for (cat in listOf("call", "alarm", "transport", "progress", " CALL ", "Progress")) {
            assertPassthrough(base.copy(category = cat))
        }
        assertTrue(isClassify(base.copy(category = "msg")))
        assertTrue(isClassify(base.copy(category = null)))
        assertTrue(isClassify(base.copy(category = "email")))
    }

    @Test fun emptyTextSkippedOnlyWhenAllTextFieldsBlank() {
        assertPassthrough(base.copy(title = " ", text = "\t", bigText = "", subText = ""))
        assertTrue(isClassify(base.copy(title = "", text = "hello")))
        assertTrue(isClassify(base.copy(title = "", text = "", bigText = "big only")))
        assertTrue(isClassify(base.copy(title = "", text = "", bigText = "", subText = "sub only")))
    }

    @Test fun whitelistedPackageSkipped() {
        assertPassthrough(base, all.copy(whitelistedPackages = setOf("com.tencent.mm")))
    }

    @Test fun monitorAllAppsFalseHonorsMonitoredPackages() {
        assertPassthrough(base, all.copy(monitorAllApps = false, monitoredPackages = emptySet()))
        assertTrue(isClassify(base, all.copy(monitorAllApps = false, monitoredPackages = setOf("com.tencent.mm"))))
        assertPassthrough(base, all.copy(monitorAllApps = false, monitoredPackages = setOf("com.other")))
    }

    @Test fun trustedSenderNormalizedCollapseAndLower() {
        val settings = all.copy(trustedSenders = setOf("china bank"))
        assertPassthrough(base.copy(title = "  China   Bank  "), settings)
        // Trusted sender only applies to title; body containing it does not skip.
        assertTrue(isClassify(base.copy(text = "China Bank"), settings))
    }

    @Test fun systemCriticalPackagesSkippedLast() {
        for (pkg in listOf(
            "android", "com.android.systemui", "com.android.settings",
            "com.android.providers.downloads",
            "com.android.permissioncontroller",
            "com.google.android.permissioncontroller"
        )) {
            assertPassthrough(base.copy(packageName = pkg))
        }
        // Whitelist hit is still passthrough; an ownPackage override makes own check explicit.
        assertPassthrough(base.copy(packageName = "android"), all.copy(enabled = false))
        assertTrue(isClassify(base.copy(packageName = "com.android.mms")))
    }

    @Test fun ownPackageParameterIsHonored() {
        assertPassthrough(base, all, own = "com.tencent.mm")
        assertTrue(isClassify(base.copy(packageName = "com.adeona.app"), all, own = "com.other"))
    }

    @Test fun buildClassifyTextCombinesTitleBodySubText() {
        val event = base.copy(
            title = " 标题 ",
            text = "正文",
            bigText = "标题 正文\n更多内容",
            subText = " 补充 "
        )
        // Contract 2.5: all whitespace in the composed text is collapsed, so the
        // newline inside bigText becomes a single space.
        assertEquals("标题 标题 正文 更多内容 补充", NotificationPolicy.buildClassifyText(event))
        assertEquals(
            "标题 正文 补充",
            NotificationPolicy.buildClassifyText(event.copy(bigText = ""))
        )
        assertEquals(
            "标题 big-only",
            NotificationPolicy.buildClassifyText(event.copy(text = "", bigText = "big-only", subText = ""))
        )
        // bigText shorter than text and not containing it -> text wins
        assertEquals(
            "标题 longer-text",
            NotificationPolicy.buildClassifyText(event.copy(text = "longer-text", bigText = "big", subText = ""))
        )
        // bigText contains text even if not longer -> big wins
        assertEquals(
            "标题 pre 正文 post",
            NotificationPolicy.buildClassifyText(event.copy(text = "正文", bigText = "pre 正文 post", subText = ""))
        )
    }

    @Test fun normalizeSenderTrimsCollapsesUnicodeWhitespaceAndLowercases() {
        // CONTRACTS 2.5 (updated): trim + collapse Unicode whitespace runs to one
        // ASCII space + lowercase(Locale.ROOT). U+3000 is Unicode whitespace.
        assertEquals("", NotificationPolicy.normalizeSender("   "))
        assertEquals("china bank", NotificationPolicy.normalizeSender("  China   Bank  "))
        assertEquals("china bank", NotificationPolicy.normalizeSender("  China\u3000 Bank  "))
    }
}
