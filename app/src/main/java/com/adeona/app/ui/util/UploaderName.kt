package com.adeona.app.ui.util

/** 上传人昵称的最大显示长度（按 Unicode 码点计），与核心层 FeedbackUploader.normalizeUploader 的上限一致。 */
const val MAX_UPLOADER_LENGTH = 32

/**
 * 「一键反馈」弹窗里上传人输入框的展示结果。
 *
 * @property text 输入框占位或摘要文字
 * @property isPlaceholder true 表示当前为灰色“匿名”占位（输入为空或全空白）
 */
data class UploaderDisplay(
    val text: String,
    val isPlaceholder: Boolean,
)

/** 去掉控制字符与 Unicode 行/段分隔符，与核心层上传人规范化口径保持一致。 */
private fun stripControl(input: String): String = buildString(input.length) {
    var i = 0
    while (i < input.length) {
        val cp = input.codePointAt(i)
        i += Character.charCount(cp)
        if (Character.isISOControl(cp) || cp == 0x2028 || cp == 0x2029) continue
        appendCodePoint(cp)
    }
}

/**
 * 限制输入框内容：去掉控制字符，并按码点截断到 [MAX_UPLOADER_LENGTH]。
 * 不做 trim，避免用户输入名字中间的空格时被吞掉。
 */
fun limitUploaderInput(input: String): String {
    val cleaned = stripControl(input)
    if (cleaned.codePointCount(0, cleaned.length) <= MAX_UPLOADER_LENGTH) return cleaned
    return cleaned.substring(0, cleaned.offsetByCodePoints(0, MAX_UPLOADER_LENGTH))
}

/**
 * 计算上传人输入框的展示文本。
 *
 * - 空串 / 仅空白字符 → “匿名”，以灰色占位显示（聚焦与否文本都不变）；
 * - 否则 → 去除首尾空白，并按 Unicode 码点截断到 [MAX_UPLOADER_LENGTH] 个字符（不拆代理对，
 *   与上传层 FeedbackUploader.normalizeUploader 一致）。
 * - [focused] 仅供调用方决定占位灰阶：聚焦时用更浅的灰，失焦时用常规灰。
 */
@Suppress("UNUSED_PARAMETER")
fun uploaderDisplayName(input: String, focused: Boolean): UploaderDisplay {
    var trimmed = stripControl(input).trim()
    if (trimmed.isEmpty()) {
        return UploaderDisplay(text = "匿名", isPlaceholder = true)
    }
    if (trimmed.codePointCount(0, trimmed.length) > MAX_UPLOADER_LENGTH) {
        trimmed = trimmed.substring(0, trimmed.offsetByCodePoints(0, MAX_UPLOADER_LENGTH))
    }
    trimmed = trimmed.trim()
    if (trimmed.isEmpty()) {
        return UploaderDisplay(text = "匿名", isPlaceholder = true)
    }
    return UploaderDisplay(text = trimmed, isPlaceholder = false)
}
