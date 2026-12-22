package com.adeona.app.core.data

import com.adeona.app.core.model.FeedbackLabel
import com.adeona.app.core.model.HistoryItem
import com.adeona.app.core.model.MissedDocumentState
import com.adeona.app.core.model.PassedNotification

/**
 * 统一训练记录文档（`filesDir/missed_ads_pending.jsonl`）的纯 Kotlin 行编解码与集合变换，
 * 不依赖 Android/org.json，可直接做 JVM 单测。
 *
 * 文档收纳两类记录，共用一个文件：
 * - 漏拦行：AI 放行后被用户标记为“漏拦”的通知，`source="missed_ad"`、`label=1`；
 * - 反馈行：历史记录（AI 拦截）被用户标记为“准确/误拦”，`source="feedback"`，
 *   准确 `label=1`，误拦 `label=0`。
 *
 * 行 schema（与 [FeedbackExporter] 的 feedback 行兼容，并额外带 package/model_version/notification_id）：
 * ```
 * {"text":"标题 正文","label":1,"source":"missed_ad","app":"...","package":"...","score":0.31,"timestamp":123,"model_version":"4.1.0","notification_id":7}
 * {"text":"标题 正文","label":0,"source":"feedback","app":"...","package":"...","score":0.93,"timestamp":124,"model_version":"4.1.0","notification_id":3}
 * ```
 * - `text` 复用 [FeedbackExporter.combineText]（title + 空格 + text，各自 trim，保留内部空白），
 *   再用 [FeedbackExporter.escape] 转义；控制字符/换行会被转义，因此每条记录恒为单行。
 * - `score` 复用 [FeedbackExporter.formatScore]（去掉尾随 0，不用科学计数法）。
 * - 去重键是 `(source, notification_id)`：漏拦通知与历史记录各自独立编号，可能数字相同但互不影响。
 *
 * 文档整体：有效行按出现顺序以 `\n` 连接，非空文档以 `\n` 结尾；空文档为 `""`。
 * 本对象的所有函数对空内容/含空行/CRLF/损坏行都容错，不抛异常。
 */
object MissedAdDocument {

    /** 漏拦（AI 放行→用户标记漏拦）行的 source。 */
    const val SOURCE = "missed_ad"

    /** 反馈（已拦截历史记录→用户标记准确/误拦）行的 source。 */
    const val FEEDBACK_SOURCE = "feedback"

    /** 合法 source 集合；缺失或其它值视为损坏行。 */
    val VALID_SOURCES: Set<String> = setOf(SOURCE, FEEDBACK_SOURCE)

    /** 文档行去重键。 */
    data class Key(val source: String, val id: Long)

    /** 匹配真实 JSON 键 `"notification_id":N`；字符串值里的引号必然被转义为 `\"`，不会误命中。 */
    private val NOTIFICATION_ID_REGEX = Regex("\"notification_id\"\\s*:\\s*(-?\\d+)")

    /** 匹配真实 JSON 键 `"source":"..."`；正文里转义过的 `\"source\":\"...\"` 后面是反斜杠，不命中。 */
    private val SOURCE_REGEX = Regex("\"source\"\\s*:\\s*\"([^\"]*)\"")

    /** PassedNotification → 漏拦行单行 JSON（不含换行符）。 */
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

    /**
     * 已拦截历史记录 + 反馈标签 → 反馈行单行 JSON；[label] 为 [FeedbackLabel.NONE] 时返回 null
     * （未标记的记录不进入文档）。准确（CORRECT）→ `label=1`，误拦（FALSE_POSITIVE）→ `label=0`。
     */
    fun toJsonlLine(item: HistoryItem, label: FeedbackLabel): String? {
        val labelValue = when (label) {
            FeedbackLabel.CORRECT -> 1
            FeedbackLabel.FALSE_POSITIVE -> 0
            FeedbackLabel.NONE -> return null
        }
        val sb = StringBuilder(160)
        sb.append('{')
        sb.append("\"text\":\"").append(FeedbackExporter.escape(FeedbackExporter.combineText(item.title, item.text))).append("\",")
        sb.append("\"label\":").append(labelValue).append(',')
        sb.append("\"source\":\"").append(FEEDBACK_SOURCE).append("\",")
        sb.append("\"app\":\"").append(FeedbackExporter.escape(item.appLabel)).append("\",")
        sb.append("\"package\":\"").append(FeedbackExporter.escape(item.packageName)).append("\",")
        sb.append("\"score\":").append(FeedbackExporter.formatScore(item.adProbability)).append(',')
        sb.append("\"timestamp\":").append(item.timestamp).append(',')
        sb.append("\"model_version\":\"").append(FeedbackExporter.escape(item.modelVersion)).append("\",")
        sb.append("\"notification_id\":").append(item.id)
        sb.append('}')
        return sb.toString()
    }

    /** 使用记录自带反馈标签的便捷重载；未标记返回 null。 */
    fun toJsonlLine(item: HistoryItem): String? = toJsonlLine(item, item.feedback)

    /** 一组漏拦记录的文档文本（每条一行、`\n` 结尾；空集合为 `""`）。 */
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

    /** 读取一行里的合法 source（missed_ad / feedback）；缺失或非法返回 null。 */
    fun sourceOf(line: String): String? {
        val match = SOURCE_REGEX.find(line) ?: return null
        val source = match.groupValues[1]
        return if (source in VALID_SOURCES) source else null
    }

    /** 一行的去重键；缺 notification_id 或 source 非法时返回 null（该行被视作损坏行）。 */
    fun keyOf(line: String): Key? {
        val id = notificationIdOf(line) ?: return null
        val source = sourceOf(line) ?: return null
        return Key(source, id)
    }

    /** 文档中的全部去重键（保持出现顺序）。 */
    fun keys(content: String): Set<Key> {
        val out = LinkedHashSet<Key>()
        for (line in lines(content)) {
            keyOf(line)?.let { out.add(it) }
        }
        return out
    }

    /**
     * 有效条数：非空且能解析出 (source, notification_id) 的唯一键数。
     * 正常文档中每个键至多一行，因此等于文档行数；对损坏/重复行也给出稳定结果。
     */
    fun count(content: String): Int = keys(content).size

    /** 文档中出现过的全部 notification_id（两类 source 合并，保持出现顺序）。 */
    fun ids(content: String): Set<Long> {
        val out = LinkedHashSet<Long>()
        for (key in keys(content)) {
            out.add(key.id)
        }
        return out
    }

    /** 由文档文本派生 [MissedDocumentState]：count 为全部有效行数，两组 id 按 source 分开。 */
    fun state(content: String): MissedDocumentState {
        val missed = LinkedHashSet<Long>()
        val feedback = LinkedHashSet<Long>()
        for (line in lines(content)) {
            val key = keyOf(line) ?: continue
            if (key.source == SOURCE) missed.add(key.id) else feedback.add(key.id)
        }
        return MissedDocumentState(
            count = missed.size + feedback.size,
            markedIds = missed,
            markedFeedbackIds = feedback
        )
    }

    /**
     * 规范化文档：丢弃无 notification_id 或 source 非法的损坏行；同 (source, id) 出现多次时
     * 保留最后一次内容（位置沿用首次出现处）。结果与 [join] 的格式一致。
     */
    fun sanitize(content: String): String {
        val kept = ArrayList<String>()
        val indexByKey = HashMap<Key, Int>()
        for (line in lines(content)) {
            val key = keyOf(line) ?: continue
            val existing = indexByKey[key]
            if (existing != null) {
                kept[existing] = line
            } else {
                indexByKey[key] = kept.size
                kept.add(line)
            }
        }
        return join(kept)
    }

    private fun upsertLine(content: String, key: Key, line: String): String {
        val out = ArrayList<String>()
        var placed = false
        for (existing in lines(content)) {
            if (keyOf(existing) == key) {
                if (!placed) {
                    out.add(line)
                    placed = true
                }
                // 其余同键重复行丢弃（幂等、保持规范化）
            } else {
                out.add(existing)
            }
        }
        if (!placed) out.add(line)
        return join(out)
    }

    /**
     * 标记（写入或替换）一条漏拦记录：已存在同 id 的 `missed_ad` 行则原地替换（保持顺序），
     * 否则追加到末尾。只影响 `missed_ad` 行，不触碰同 id 的 `feedback` 行。重复标记同一 id 幂等。
     */
    fun upsert(content: String, item: PassedNotification): String {
        return upsertLine(content, Key(SOURCE, item.id), toJsonlLine(item))
    }

    /**
     * 写入/替换一条反馈记录（`source="feedback"`）；[label] 为 NONE 时等价于移除该 feedback 行。
     * 只影响 `feedback` 行，不触碰同 id 的 `missed_ad` 行。重复同一标记幂等。
     */
    fun upsert(content: String, item: HistoryItem, label: FeedbackLabel = item.feedback): String {
        val line = toJsonlLine(item, label) ?: return remove(content, FEEDBACK_SOURCE, item.id)
        return upsertLine(content, Key(FEEDBACK_SOURCE, item.id), line)
    }

    /** 取消漏拦标记：只删除 `missed_ad` 且 id 匹配的行；不存在时原样返回规范化文本。 */
    fun remove(content: String, id: Long): String = remove(content, SOURCE, id)

    /** 按 (source, id) 精确删除对应行；不存在时原样返回规范化文本。 */
    fun remove(content: String, source: String, id: Long): String {
        val key = Key(source, id)
        val kept = lines(content).filter { keyOf(it) != key }
        return join(kept)
    }
}
