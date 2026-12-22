package com.adeona.app.core.data

import com.adeona.app.core.model.MissedDocumentState
import com.adeona.app.core.model.PassedNotification

/**
 * 漏拦文档（`filesDir/missed_ads_pending.jsonl`）的纯 Kotlin 行编解码与集合变换，
 * 不依赖 Android/org.json，可直接做 JVM 单测。
 *
 * 行 schema（与 [FeedbackExporter] 的 feedback 行一致，并额外带 package/model_version/notification_id）：
 * ```
 * {"text":"标题 正文","label":1,"source":"missed_ad","app":"...","package":"...","score":0.31,"timestamp":123,"model_version":"4.1.0","notification_id":7}
 * ```
 * - `text` 复用 [FeedbackExporter.combineText]（title + 空格 + text，各自 trim，保留内部空白），
 *   再用 [FeedbackExporter.escape] 转义；控制字符/换行会被转义，因此每条记录恒为单行。
 * - `score` 复用 [FeedbackExporter.formatScore]（去掉尾随 0，不用科学计数法）。
 *
 * 文档整体：有效行按出现顺序以 `\n` 连接，非空文档以 `\n` 结尾；空文档为 `""`。
 * 本对象的所有函数对空内容/含空行/CRLF/损坏行都容错，不抛异常。
 */
object MissedAdDocument {

    const val SOURCE = "missed_ad"

    /** 匹配真实 JSON 键 `"notification_id":N`；字符串值里的引号必然被转义为 `\"`，不会误命中。 */
    private val NOTIFICATION_ID_REGEX = Regex("\"notification_id\"\\s*:\\s*(-?\\d+)")

    /** PassedNotification → 单行 JSON（不含换行符）。 */
    fun toJsonlLine(item: PassedNotification): String {
        val sb = StringBuilder(160)
        sb.append('{')
        sb.append("\"text\":\"").append(FeedbackExporter.escape(FeedbackExporter.combineText(item.title, item.text))).append("\",")
        sb.append("\"label\":1,")
        sb.append("\"source\":\"").append(SOURCE).append("\",")
        sb.append("\"app\":\"").append(FeedbackExporter.escape(item.appLabel)).append("\",")
        sb.append("\"package\":\"").append(FeedbackExporter.escape(item.packageName)).append("\",")
        sb.append("\"score\":").append(FeedbackExporter.formatScore(item.adProbability)).append(',')
        sb.append("\"timestamp\":").append(item.timestamp).append(',')
        sb.append("\"model_version\":\"").append(FeedbackExporter.escape(item.modelVersion)).append("\",")
        sb.append("\"notification_id\":").append(item.id)
        sb.append('}')
        return sb.toString()
    }

    /** 一组记录的文档文本（每条一行、`\n` 结尾；空集合为 `""`）。 */
    fun toDocument(items: Iterable<PassedNotification>): String = join(items.map { toJsonlLine(it) })

    /** 把文档文本拆成有效行：去 CR、跳过空行。 */
    fun lines(content: String): List<String> =
        content.split('\n').map { it.trimEnd('\r') }.filter { it.isNotBlank() }

    /** 用 `\n` 连接有效行；非空时以 `\n` 结尾。 */
    fun join(lines: List<String>): String =
        if (lines.isEmpty()) "" else lines.joinToString("\n") + "\n"

    /** 读取一行里的 notification_id；缺失/损坏返回 null。 */
    fun notificationIdOf(line: String): Long? {
        val match = NOTIFICATION_ID_REGEX.find(line) ?: return null
        return match.groupValues[1].toLongOrNull()
    }

    /**
     * 有效条数：非空且能解析出 notification_id 的唯一 id 数。
     * 正常文档中每个 id 至多一行，因此等于文档行数；对损坏/重复行也给出稳定结果。
     */
    fun count(content: String): Int = ids(content).size

    /** 文档中出现过的全部 notification_id（保持出现顺序）。 */
    fun ids(content: String): Set<Long> {
        val out = LinkedHashSet<Long>()
        for (line in lines(content)) {
            notificationIdOf(line)?.let { out.add(it) }
        }
        return out
    }

    /** 由文档文本派生 [MissedDocumentState]。 */
    fun state(content: String): MissedDocumentState = MissedDocumentState(
        count = count(content),
        markedIds = ids(content)
    )

    /**
     * 规范化文档：丢弃无 notification_id 的损坏行；同一 id 出现多次时保留最后一次内容
     * （位置沿用首次出现处）。结果与 [join] 的格式一致。
     */
    fun sanitize(content: String): String {
        val kept = ArrayList<String>()
        val indexById = HashMap<Long, Int>()
        for (line in lines(content)) {
            val id = notificationIdOf(line) ?: continue
            val existing = indexById[id]
            if (existing != null) {
                kept[existing] = line
            } else {
                indexById[id] = kept.size
                kept.add(line)
            }
        }
        return join(kept)
    }

    /**
     * 标记（写入或替换）一条记录：已存在同 notification_id 的行则原地替换（保持顺序/id 稳定），
     * 否则追加到末尾。重复标记同一 id 结果幂等。
     */
    fun upsert(content: String, item: PassedNotification): String {
        val line = toJsonlLine(item)
        val current = lines(content).toMutableList()
        val existing = current.indexOfFirst { notificationIdOf(it) == item.id }
        if (existing >= 0) {
            current[existing] = line
        } else {
            current.add(line)
        }
        return join(current)
    }

    /** 取消标记：删除 notification_id 等于 [id] 的所有行；不存在时原样返回规范化文本。 */
    fun remove(content: String, id: Long): String {
        val kept = lines(content).filter { notificationIdOf(it) != id }
        return join(kept)
    }
}
