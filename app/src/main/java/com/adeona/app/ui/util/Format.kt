package com.adeona.app.ui.util

import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.roundToInt

private val TIME_ONLY = DateTimeFormatter.ofPattern("HH:mm")
private val MONTH_DAY_TIME = DateTimeFormatter.ofPattern("MM-dd HH:mm")
private val FULL_DATE_TIME = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm")

/** 时间显示：今天显示时分，今年显示月日时分，更早显示完整日期。 */
fun formatTimestamp(timestamp: Long, now: Long = System.currentTimeMillis()): String {
    if (timestamp <= 0L) return "—"
    return runCatching {
        val zone = ZoneId.systemDefault()
        val dateTime = Instant.ofEpochMilli(timestamp).atZone(zone)
        val today = Instant.ofEpochMilli(now).atZone(zone).toLocalDate()
        val date = dateTime.toLocalDate()
        when {
            date == today -> dateTime.format(TIME_ONLY)
            date.year == today.year -> dateTime.format(MONTH_DAY_TIME)
            else -> dateTime.format(FULL_DATE_TIME)
        }
    }.getOrDefault("—")
}

/** 概率显示：0.932 -> "93%"，越界值收敛到 0–100。 */
fun formatPercent(probability: Float): String {
    if (probability.isNaN()) return "—"
    val pct = (probability.coerceIn(0f, 1f) * 100f).roundToInt()
    return "$pct%"
}

/** 0–1 的概率值显示为两位小数。 */
fun formatProbabilityValue(probability: Float): String =
    if (probability.isNaN()) "—" else String.format(Locale.US, "%.2f", probability)

/** 评测指标（0–1）显示为百分比；缺失显示 "—"。 */
fun formatMetricRate(value: Double?): String {
    if (value == null || value.isNaN() || value.isInfinite()) return "—"
    return String.format(Locale.US, "%.1f%%", value * 100.0)
}

/** 资产大小统一以 MB 显示；未知或非正数显示 "—"。 */
fun formatSizeMb(bytes: Long): String {
    if (bytes <= 0L) return "—"
    return String.format(Locale.US, "%.2f MB", bytes / (1024.0 * 1024.0))
}
