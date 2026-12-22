package com.adeona.app.core.feedback

import com.adeona.app.core.update.JsonLite
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.MalformedURLException
import java.net.SocketTimeoutException
import java.net.URL
import java.net.UnknownHostException
import javax.net.ssl.SSLException

/** 一键反馈上传结果；[ok]=false 时 [message] 为可直接展示的中文提示，调用方应保留 pending 文档。 */
data class FeedbackUploadResult(
    val ok: Boolean,
    val message: String,
    val uploadId: String? = null,
    val accepted: Int = 0
)

/**
 * 反馈上传客户端（仅在用户明确确认后调用；不自动上传任何数据）。
 *
 * 协议 `adeona-feedback-v1`：
 * ```
 * POST <endpoint>
 * Content-Type: application/json; charset=utf-8
 * {"schema":"adeona-feedback-v1","consent":true,"uploader":"昵称或匿名",
 *  "clientVersion":"1.2.0","modelVersion":"5.0.0","document":"<已标记记录 JSONL（漏拦 missed_ad + 反馈 feedback）>"}
 * ```
 * 仅当 HTTP 2xx 且响应 JSON `ok:true` 才算成功；成功响应字段 `id`（兼容 `uploadId`）、
 * `accepted`、`message`。失败时保留 pending 文档，由调用方决定是否清空（清空只能由调用方在成功后执行）。
 * 不打印/记录任何消息正文或响应正文。
 */
object FeedbackUploader {

    const val SCHEMA = "adeona-feedback-v1"
    const val ANONYMOUS = "匿名"
    const val MAX_UPLOADER_CODE_POINTS = 32

    private const val MAX_VERSION_CODE_POINTS = 64
    private const val CONNECT_TIMEOUT_MS = 15_000
    private const val READ_TIMEOUT_MS = 30_000
    private const val MAX_RESPONSE_BYTES = 256 * 1024

    /**
     * 规范化上传者昵称：去掉换行/控制字符（含 U+2028/U+2029），trim，空白 => "匿名"，
     * 按 Unicode 码点截断到最多 32 个字符（不拆代理对），截断后再次 trim。
     */
    fun normalizeUploader(input: String): String {
        val cleaned = stripControl(input)
        var out = cleaned.trim()
        if (out.isEmpty()) return ANONYMOUS
        if (out.codePointCount(0, out.length) > MAX_UPLOADER_CODE_POINTS) {
            val end = out.offsetByCodePoints(0, MAX_UPLOADER_CODE_POINTS)
            out = out.substring(0, end)
        }
        out = out.trim()
        return out.ifEmpty { ANONYMOUS }
    }

    /**
     * 构造上传请求体 JSON。[documentJsonl] 原样作为 `document` 字符串值（只做 JSON 转义，
     * 不改动其内容）；[uploader] 先经 [normalizeUploader] 处理。
     */
    fun buildPayload(
        documentJsonl: String,
        uploader: String,
        clientVersion: String,
        modelVersion: String
    ): String {
        val safeUploader = normalizeUploader(uploader)
        val safeClient = cleanVersion(clientVersion)
        val safeModel = cleanVersion(modelVersion)
        return buildString(documentJsonl.length + 256) {
            append("{\"schema\":")
            append(JsonLite.quote(SCHEMA))
            append(",\"consent\":true")
            append(",\"uploader\":")
            append(JsonLite.quote(safeUploader))
            append(",\"clientVersion\":")
            append(JsonLite.quote(safeClient))
            append(",\"modelVersion\":")
            append(JsonLite.quote(safeModel))
            append(",\"document\":")
            append(JsonLite.quote(documentJsonl))
            append('}')
        }
    }

    /**
     * 上传已标记记录 JSONL（统一训练记录文档）。永不抛出：超时/非 2xx/网络错误/坏响应都返回 ok=false 的可展示信息。
     * 成功且 ok:true 时调用方负责调用 repository.clearMissedDocument() 清空 pending 文档。
     */
    suspend fun upload(
        endpoint: String,
        documentJsonl: String,
        uploader: String,
        clientVersion: String,
        modelVersion: String
    ): FeedbackUploadResult = withContext(Dispatchers.IO) {
        val url = endpoint.trim()
        if (url.isEmpty()) {
            return@withContext FeedbackUploadResult(false, "尚未配置反馈上传地址，请稍后再试")
        }
        val parsed = try {
            URL(url)
        } catch (e: MalformedURLException) {
            return@withContext FeedbackUploadResult(false, "反馈上传地址格式非法")
        }
        if (!parsed.protocol.equals("https", ignoreCase = true)) {
            return@withContext FeedbackUploadResult(false, "反馈上传地址必须使用 HTTPS")
        }
        if (documentJsonl.isBlank()) {
            return@withContext FeedbackUploadResult(false, "没有可上传的已标记记录")
        }
        val payload = buildPayload(documentJsonl, uploader, clientVersion, modelVersion)
        val bytes = payload.toByteArray(Charsets.UTF_8)
        var conn: HttpURLConnection? = null
        try {
            conn = (parsed.openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                doOutput = true
                useCaches = false
                instanceFollowRedirects = false
                connectTimeout = CONNECT_TIMEOUT_MS
                readTimeout = READ_TIMEOUT_MS
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                setRequestProperty("Accept", "application/json")
                setRequestProperty("User-Agent", "ADeona/" + cleanVersion(clientVersion).ifEmpty { "0" })
                setFixedLengthStreamingMode(bytes.size)
            }
            conn.outputStream.use { it.write(bytes) }
            val code = conn.responseCode
            val stream: InputStream? = if (code in 200..299) conn.inputStream else conn.errorStream
            val body = if (stream != null) {
                stream.use { readLimited(it, MAX_RESPONSE_BYTES) }
            } else {
                ""
            }
            if (code !in 200..299) {
                val detail = parseErrorDetail(body)
                val msg = if (detail != null) "上传失败：$detail" else "上传失败（HTTP $code），待上传记录已保留"
                return@withContext FeedbackUploadResult(false, msg)
            }
            val obj = try {
                JsonLite.parseObject(body)
            } catch (_: Throwable) {
                return@withContext FeedbackUploadResult(false, "上传失败：服务器响应格式异常，待上传记录已保留")
            }
            val ok = obj["ok"] as? Boolean
            if (ok != true) {
                val detail = (obj["error"] as? String) ?: (obj["message"] as? String)
                val msg = if (!detail.isNullOrBlank()) {
                    "上传失败：" + sanitizeMessage(detail)
                } else {
                    "上传失败：服务器未确认接收，待上传记录已保留"
                }
                return@withContext FeedbackUploadResult(false, msg)
            }
            val uploadId = uploadIdOf(obj)
            val accepted = acceptedOf(obj)
            val serverMessage = (obj["message"] as? String)?.let { sanitizeMessage(it) }
            val message = if (!serverMessage.isNullOrBlank()) serverMessage
            else "已提交 $accepted 条标记记录，感谢反馈"
            FeedbackUploadResult(ok = true, message = message, uploadId = uploadId, accepted = accepted)
        } catch (t: Throwable) {
            FeedbackUploadResult(false, messageFor(t))
        } finally {
            try {
                conn?.disconnect()
            } catch (_: Throwable) {
            }
        }
    }

    // ------------------------------------------------------------------ helpers

    private fun stripControl(input: String): String {
        val sb = StringBuilder(input.length)
        var i = 0
        while (i < input.length) {
            val cp = input.codePointAt(i)
            i += Character.charCount(cp)
            if (Character.isISOControl(cp) || cp == 0x2028 || cp == 0x2029) continue
            sb.appendCodePoint(cp)
        }
        return sb.toString()
    }

    private fun cleanVersion(version: String): String {
        var out = stripControl(version).trim()
        if (out.codePointCount(0, out.length) > MAX_VERSION_CODE_POINTS) {
            out = out.substring(0, out.offsetByCodePoints(0, MAX_VERSION_CODE_POINTS))
        }
        return out
    }

    private fun sanitizeMessage(msg: String): String {
        val cleaned = stripControl(msg).replace(Regex("\\s+"), " ").trim()
        if (cleaned.isEmpty()) return ""
        val cps = cleaned.codePointCount(0, cleaned.length)
        return if (cps > 200) cleaned.substring(0, cleaned.offsetByCodePoints(0, 200)) else cleaned
    }

    private fun readLimited(input: InputStream, cap: Int): String {
        val out = ByteArrayOutputStream()
        val buf = ByteArray(8 * 1024)
        var total = 0
        while (true) {
            val n = input.read(buf)
            if (n < 0) break
            if (n == 0) continue
            val take = minOf(n, cap - total)
            if (take > 0) {
                out.write(buf, 0, take)
                total += take
            }
            if (total >= cap) break
        }
        return String(out.toByteArray(), Charsets.UTF_8)
    }

    private fun parseErrorDetail(body: String): String? {
        val obj = try {
            JsonLite.parseObject(body)
        } catch (_: Throwable) {
            return null
        }
        val detail = when (val e = obj["error"] ?: obj["message"]) {
            is String -> e
            is Map<*, *> -> (e["code"] as? String) ?: (e["message"] as? String)
            else -> null
        } ?: return null
        val cleaned = sanitizeMessage(detail)
        return cleaned.ifEmpty { null }
    }

    private fun uploadIdOf(obj: Map<String, Any?>): String? {
        for (key in listOf("id", "uploadId")) {
            when (val v = obj[key]) {
                is String -> if (v.isNotBlank()) return v.take(128)
                is Long -> return v.toString()
                is Int -> return v.toString()
            }
        }
        return null
    }

    private fun acceptedOf(obj: Map<String, Any?>): Int = when (val v = obj["accepted"]) {
        is Long -> v.coerceIn(0, Int.MAX_VALUE.toLong()).toInt()
        is Int -> v.coerceAtLeast(0)
        is Double -> if (v.isFinite() && v >= 0) v.toInt() else 0
        else -> 0
    }

    private fun messageFor(t: Throwable): String = when (t) {
        is UnknownHostException -> "网络不可用或无法解析反馈服务器地址，待上传记录已保留"
        is SocketTimeoutException -> "上传超时，请稍后重试；待上传记录已保留"
        is SSLException -> "安全连接失败，请检查网络后重试；待上传记录已保留"
        is MalformedURLException -> "反馈上传地址格式非法"
        else -> "上传失败：" + (t.message?.take(120) ?: t.javaClass.simpleName) + "；待上传记录已保留"
    }
}
