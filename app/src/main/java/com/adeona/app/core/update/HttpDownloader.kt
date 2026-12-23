package com.adeona.app.core.update

import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.net.MalformedURLException
import java.net.SocketTimeoutException
import java.net.URL
import java.net.UnknownHostException
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLException

/**
 * 轻量 HTTPS 下载器（纯 JDK HttpURLConnection，不新增依赖）。
 *
 * - 仅允许 HTTPS（含每一次重定向），手动跟随最多 5 次重定向；
 * - connect 15s / read 30s；
 * - 超过 maxBytes 立即中止并抛出 [UpdateException]；
 * - 所有异常信息为中文可展示文本（不包含清单/用户数据正文）。
 */
object HttpDownloader {

    private const val USER_AGENT = "ADeona-Updater"

    private fun open(
        url: String,
        connectTimeoutMs: Int = UpdateLimits.CONNECT_TIMEOUT_MS,
        readTimeoutMs: Int = UpdateLimits.READ_TIMEOUT_MS
    ): HttpsURLConnection {
        var current = url.trim()
        var redirects = 0
        while (true) {
            if (!UpdateParsers.isHttpsUrl(current)) throw UpdateException("仅支持 HTTPS 地址")
            val conn: HttpsURLConnection = try {
                URL(current).openConnection() as? HttpsURLConnection
                    ?: throw UpdateException("仅支持 HTTPS 地址")
            } catch (e: MalformedURLException) {
                throw UpdateException("下载地址格式非法")
            }
            conn.instanceFollowRedirects = false
            conn.connectTimeout = connectTimeoutMs.coerceAtLeast(1_000)
            conn.readTimeout = readTimeoutMs.coerceAtLeast(1_000)
            conn.requestMethod = "GET"
            conn.useCaches = false
            conn.setRequestProperty("Accept", "*/*")
            conn.setRequestProperty("User-Agent", USER_AGENT)

            val code = try {
                conn.responseCode
            } catch (t: Throwable) {
                conn.disconnect()
                throw t
            }
            if (code in 300..399 && code != 304) {
                val location = conn.getHeaderField("Location")
                conn.disconnect()
                if (location.isNullOrBlank()) throw UpdateException("下载重定向缺少目标地址")
                redirects++
                if (redirects > UpdateLimits.MAX_REDIRECTS) throw UpdateException("下载重定向次数过多")
                val next = try {
                    URL(URL(current), location.trim()).toString()
                } catch (e: MalformedURLException) {
                    throw UpdateException("下载重定向地址非法")
                }
                if (!UpdateParsers.isHttpsUrl(next)) throw UpdateException("下载重定向必须保持 HTTPS")
                current = next
                continue
            }
            if (code != 200) {
                conn.disconnect()
                throw UpdateException("下载失败（HTTP $code）")
            }
            return conn
        }
    }

    /** 下载文本（UTF-8），最多 maxBytes 字节；用于清单/配置。 */
    fun fetchText(
        url: String,
        maxBytes: Int = UpdateLimits.MAX_MANIFEST_BYTES,
        connectTimeoutMs: Int = UpdateLimits.CONNECT_TIMEOUT_MS,
        readTimeoutMs: Int = UpdateLimits.READ_TIMEOUT_MS
    ): String {
        val conn = open(url, connectTimeoutMs, readTimeoutMs)
        try {
            val declared = conn.contentLengthLong
            if (declared > maxBytes) throw UpdateException("服务器返回的文件超过大小上限")
            val bytes = ByteArrayOutputStreamWithCap(maxBytes)
            conn.inputStream.use { input ->
                val buf = ByteArray(16 * 1024)
                while (true) {
                    val n = input.read(buf)
                    if (n < 0) break
                    if (n > 0) bytes.write(buf, 0, n, maxBytes)
                }
            }
            return String(bytes.toByteArray(), Charsets.UTF_8)
        } finally {
            try {
                conn.disconnect()
            } catch (_: Throwable) {
            }
        }
    }

    /**
     * 下载到 [destFile]（覆盖写入），最多 [maxBytes] 字节；[onProgress] 回调 (已下载, 总大小或 -1)。
     * 失败时由调用方负责删除临时文件。
     */
    fun downloadToFile(
        url: String,
        destFile: File,
        maxBytes: Long,
        onProgress: (Long, Long) -> Unit = { _, _ -> }
    ) {
        if (maxBytes <= 0) throw UpdateException("文件大小上限非法")
        val conn = open(url)
        try {
            val declared = conn.contentLengthLong
            if (declared > maxBytes) throw UpdateException("服务器返回的文件超过大小上限")
            val total = if (declared > 0) declared else -1L
            destFile.parentFile?.mkdirs()
            var downloaded = 0L
            conn.inputStream.use { input ->
                FileOutputStream(destFile).use { output ->
                    val buf = ByteArray(32 * 1024)
                    while (true) {
                        val n = input.read(buf)
                        if (n < 0) break
                        if (n == 0) continue
                        downloaded += n
                        if (downloaded > maxBytes) throw UpdateException("文件超过大小上限")
                        output.write(buf, 0, n)
                        onProgress(downloaded, total)
                    }
                    output.flush()
                }
            }
            if (total > 0 && downloaded != total) {
                throw UpdateException("下载不完整，请稍后重试")
            }
        } finally {
            try {
                conn.disconnect()
            } catch (_: Throwable) {
            }
        }
    }

    /** 把网络/IO/校验异常转成可展示的中文提示。 */
    fun userMessage(t: Throwable): String = when (t) {
        is UpdateException -> t.message ?: "更新失败"
        is UnknownHostException -> "网络不可用或无法解析更新服务器地址"
        is SocketTimeoutException -> "网络请求超时，请稍后重试"
        is SSLException -> "安全连接失败，请检查网络或稍后重试"
        is MalformedURLException -> "更新地址格式非法"
        is IOException -> "网络请求失败，请检查网络后重试"
        else -> "更新失败：" + (t.message?.take(120) ?: t.javaClass.simpleName)
    }

    private class ByteArrayOutputStreamWithCap(private val cap: Int) {
        private var buf = ByteArray(minOf(cap, 16 * 1024).coerceAtLeast(64))
        private var count = 0

        fun write(src: ByteArray, off: Int, len: Int, limit: Int) {
            if (count + len > limit) throw UpdateException("服务器返回的文件超过大小上限")
            if (count + len > buf.size) {
                var newSize = buf.size
                while (newSize < count + len) newSize *= 2
                buf = buf.copyOf(minOf(newSize, limit))
            }
            System.arraycopy(src, off, buf, count, len)
            count += len
        }

        fun toByteArray(): ByteArray = buf.copyOf(count)
    }
}
