package com.adeona.app.core.policy

import com.adeona.app.core.model.AppSettings
import com.adeona.app.core.model.NotificationEvent
import java.util.Locale

/**
 * Structural passthrough policy. It only skips notifications that are structurally
 * never ads (own app, ongoing, group summary, calls/alarms/transport/progress, empty,
 * whitelisted, unmonitored, trusted sender, system-critical packages). It must never
 * classify ads by keywords or regular expressions; SMS/chat notifications are never skipped.
 */
sealed interface PolicyDecision {
    data object Classify : PolicyDecision
    data class Passthrough(val reason: String) : PolicyDecision
}

object NotificationPolicy {

    /** Categories that are structurally functional. */
    val PASSTHROUGH_CATEGORIES: Set<String> = setOf(
        "call", "alarm", "transport", "progress"
    )

    /** System-critical packages whose notifications are functional by nature. */
    val SYSTEM_CRITICAL_PACKAGES: Set<String> = setOf(
        "android",
        "com.android.systemui",
        "com.android.settings",
        "com.android.providers.downloads",
        "com.android.permissioncontroller",
        "com.google.android.permissioncontroller"
    )

    fun evaluate(
        event: NotificationEvent,
        settings: AppSettings,
        ownPackage: String = "com.adeona.app"
    ): PolicyDecision {
        if (event.packageName == ownPackage) return PolicyDecision.Passthrough("自身应用")
        if (!settings.enabled) return PolicyDecision.Passthrough("拦截已关闭")
        if (event.isOngoing) return PolicyDecision.Passthrough("常驻通知")
        if (event.isGroupSummary) return PolicyDecision.Passthrough("组摘要")
        val rawCategory = event.category?.trim()?.lowercase(Locale.ROOT)
        val category = rawCategory?.removePrefix("category_")
        if (category != null && category in PASSTHROUGH_CATEGORIES) {
            return PolicyDecision.Passthrough("系统功能类通知($category)")
        }
        if (isEmptyText(event)) return PolicyDecision.Passthrough("空文本")
        if (event.packageName in settings.whitelistedPackages) return PolicyDecision.Passthrough("白名单应用")
        if (!settings.monitorAllApps && event.packageName !in settings.monitoredPackages) {
            return PolicyDecision.Passthrough("未监控应用")
        }
        val sender = normalizeSender(event.title)
        if (sender.isNotEmpty() && sender in settings.trustedSenders) {
            return PolicyDecision.Passthrough("可信发送方")
        }
        if (event.packageName in SYSTEM_CRITICAL_PACKAGES) {
            return PolicyDecision.Passthrough("系统关键包")
        }
        return PolicyDecision.Classify
    }

    /** Text fed to the classifier: title + body (bigText preferred if it adds content) + subText. */
    fun buildClassifyText(event: NotificationEvent): String {
        val body = pickBody(event)
        val sb = StringBuilder()
        appendPart(sb, event.title)
        appendPart(sb, body)
        appendPart(sb, event.subText)
        return sb.toString()
    }

    /** Sender normalization used for trusted sender matching and storage. */
    fun normalizeSender(sender: String): String {
        if (sender.isBlank()) return ""
        return sender.trim().replace(WHITESPACE_RUN, " ").lowercase(Locale.ROOT)
    }

    private fun pickBody(event: NotificationEvent): String {
        val text = event.text
        val big = event.bigText
        if (big.isBlank()) return text
        if (text.isBlank()) return big
        return if (big.contains(text) || big.length > text.length) big else text
    }

    private fun isEmptyText(event: NotificationEvent): Boolean =
        event.title.isBlank() && event.text.isBlank() && event.bigText.isBlank() && event.subText.isBlank()

    private fun appendPart(sb: StringBuilder, part: String) {
        val trimmed = part.trim().replace(WHITESPACE_RUN, " ")
        if (trimmed.isEmpty()) return
        if (sb.isNotEmpty()) sb.append(' ')
        sb.append(trimmed)
    }

    /**
     * Unicode whitespace runs (incl. U+3000 / U+00A0 / U+0085, matching Python's `str.split()`
     * view of whitespace) collapsed to a single ASCII space.
     *
     * Explicit character class on purpose: Android's java.util.regex rejects the `(?U)`
     * flag (P0 on API 34) and `\s` alone is ASCII-only there. `\s` inside the class still
     * covers ASCII VT/FF/CR/LF/tab; the escapes cover the Unicode White_Space code points
     * plus U+001C–U+001F.
     */
    private val WHITESPACE_RUN =
        Regex("[\\s\\u0085\\u00A0\\u1680\\u2000-\\u200A\\u2028\\u2029\\u202F\\u205F\\u3000\\u001C-\\u001F]+")
}
