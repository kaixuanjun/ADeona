package com.adeona.app.core.data

import com.adeona.app.core.model.FeedbackLabel
import com.adeona.app.core.model.HistoryItem
import java.util.Locale

/**
 * Pure-Kotlin JSONL exporter (no Android/org.json dependency, JVM-unit-testable).
 *
 * Line schema (docs/CONTRACTS.md section 2.4):
 *   {"text":"...","label":0|1,"source":"feedback","app":"...","score":0.93,"timestamp":123}
 * Only rows with feedback FALSE_POSITIVE (label 0) or CORRECT (label 1) are exported;
 * NONE rows are skipped. `text` is title + " " + text (trimmed, collapsed).
 */
object FeedbackExporter {

    fun toJsonl(items: List<HistoryItem>): String {
        val sb = StringBuilder()
        for (item in items) {
            val label = when (item.feedback) {
                FeedbackLabel.FALSE_POSITIVE -> 0
                FeedbackLabel.CORRECT -> 1
                FeedbackLabel.NONE -> continue
            }
            if (sb.isNotEmpty()) sb.append('\n')
            sb.append('{')
            sb.append("\"text\":\"").append(escape(combineText(item))).append("\",")
            sb.append("\"label\":").append(label).append(',')
            sb.append("\"source\":\"feedback\",")
            sb.append("\"app\":\"").append(escape(item.appLabel)).append("\",")
            sb.append("\"score\":").append(formatScore(item.adProbability)).append(',')
            sb.append("\"timestamp\":").append(item.timestamp)
            sb.append('}')
        }
        return sb.toString()
    }

    /**
     * title + " " + text with each part trimmed only. Internal whitespace (including
     * newlines and tabs of the original notification) is preserved so [escape] can emit
     * them as JSON escapes (`\n`, `\t`, ...); nothing is collapsed to spaces.
     */
    fun combineText(item: HistoryItem): String = combineText(item.title, item.text)

    /** 同 [combineText] 的 title/text 版本，供漏拦文档 (missed_ad) 复用同一拼接规则。 */
    fun combineText(title: String, text: String): String {
        val t = title.trim()
        val b = text.trim()
        return when {
            t.isEmpty() -> b
            b.isEmpty() -> t
            else -> "$t $b"
        }
    }

    fun formatScore(probability: Float): String {
        if (probability.isNaN()) return "0"
        val p = probability.toDouble().coerceIn(0.0, 1.0)
        val rounded = Math.round(p * 1_000_000.0) / 1_000_000.0
        val s = String.format(Locale.ROOT, "%.6f", rounded).trimEnd('0').trimEnd('.')
        return if (s.isEmpty() || s == "-") "0" else s
    }

    fun escape(value: String): String {
        val sb = StringBuilder(value.length + 8)
        for (ch in value) {
            when (ch) {
                '"' -> sb.append("\\\"")
                '\\' -> sb.append("\\\\")
                '\b' -> sb.append("\\b")
                '\u000C' -> sb.append("\\f")
                '\n' -> sb.append("\\n")
                '\r' -> sb.append("\\r")
                '\t' -> sb.append("\\t")
                else -> if (ch < ' ') {
                    sb.append(String.format(Locale.ROOT, "\\u%04x", ch.code))
                } else {
                    sb.append(ch)
                }
            }
        }
        return sb.toString()
    }

}
