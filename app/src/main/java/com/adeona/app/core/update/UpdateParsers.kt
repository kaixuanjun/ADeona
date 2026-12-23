package com.adeona.app.core.update

import java.io.File
import java.security.MessageDigest

/** 更新流程中可展示给用户的受控错误；message 即中文提示。 */
class UpdateException(message: String) : Exception(message)

/** 模型覆盖目录（filesDir/ai）中必须同时存在的三个文件。 */
object ModelFileNames {
    const val ONNX = "ad_classifier.onnx"
    const val VOCAB = "vocab.json"
    const val META = "model_meta.json"
    val REQUIRED: List<String> = listOf(ONNX, VOCAB, META)
}

/** 模型清单中的单个文件。 */
data class ModelFile(
    val name: String,
    val url: String,
    val sha256: String,
    val sizeBytes: Long,
    /** 备用下载线路（国内镜像等）；与主地址共用同一 SHA-256 与大小校验。 */
    val mirrors: List<String> = emptyList()
) {
    val downloadUrls: List<String> get() = (listOf(url) + mirrors).distinct()
}

/** 模型清单（服务器 model.json）。 */
data class ModelManifest(
    val version: String,
    val files: List<ModelFile>
) {
    fun file(name: String): ModelFile? = files.firstOrNull { it.name == name }
}

/** 模型权重自带的 meta（version + modelSha256）。 */
data class ModelMeta(
    val version: String,
    val modelSha256: String
)

/** 网络与体积上限常量。 */
object UpdateLimits {
    const val CONNECT_TIMEOUT_MS = 15_000
    const val READ_TIMEOUT_MS = 30_000
    /** 清单体积很小；单个线路失败时尽快切换下一线路，避免检查更新长时间卡住。 */
    const val MANIFEST_CONNECT_TIMEOUT_MS = 6_000
    const val MANIFEST_READ_TIMEOUT_MS = 10_000
    const val MAX_REDIRECTS = 5
    const val MAX_APK_BYTES = 200L * 1024L * 1024L
    const val MAX_MODEL_TOTAL_BYTES = 10L * 1024L * 1024L
    const val MAX_MANIFEST_BYTES = 512 * 1024
    const val AUTO_CHECK_INTERVAL_MS = 12L * 60L * 60L * 1000L
}

/** 纯 Kotlin 的版本比较：数字段按数值比较，"5.1.10" > "5.1.2"；预发布标签（如 -beta）小于正式版。 */
object VersionCompare {

    private fun tokens(version: String?): List<String> {
        if (version.isNullOrBlank()) return emptyList()
        val out = ArrayList<String>()
        var i = 0
        val s = version.trim()
        while (i < s.length) {
            val c = s[i]
            if (c.isDigit()) {
                val start = i
                while (i < s.length && s[i].isDigit()) i++
                out.add(s.substring(start, i))
            } else if (c.isLetter()) {
                val start = i
                while (i < s.length && s[i].isLetter()) i++
                out.add(s.substring(start, i))
            } else {
                i++
            }
        }
        return out
    }

    private fun stripLeadingZeros(n: String): String {
        var k = 0
        while (k < n.length - 1 && n[k] == '0') k++
        return n.substring(k)
    }

    private fun compareNumeric(a: String, b: String): Int {
        val x = stripLeadingZeros(a)
        val y = stripLeadingZeros(b)
        if (x.length != y.length) return x.length.compareTo(y.length)
        return x.compareTo(y)
    }

    /** 较长版本剩余 token 的符号：非零数字 → 更大；字母标签（预发布）→ 更小；全零 → 相等。 */
    private fun remainingSign(tokens: List<String>, from: Int): Int {
        var nonZeroNumeric = false
        var alpha = false
        for (k in from until tokens.size) {
            val t = tokens[k]
            if (t[0].isDigit()) {
                if (t.any { it != '0' }) nonZeroNumeric = true
            } else {
                alpha = true
            }
        }
        return when {
            nonZeroNumeric -> 1
            alpha -> -1
            else -> 0
        }
    }

    /** a > b → 正数；相等 → 0；a < b → 负数。空版本视为最小。 */
    fun compare(a: String?, b: String?): Int {
        val ta = tokens(a)
        val tb = tokens(b)
        var i = 0
        while (i < ta.size && i < tb.size) {
            val x = ta[i]
            val y = tb[i]
            val xNum = x[0].isDigit()
            val yNum = y[0].isDigit()
            val r = when {
                xNum && yNum -> compareNumeric(x, y)
                !xNum && !yNum -> x.lowercase().compareTo(y.lowercase())
                xNum -> 1
                else -> -1
            }
            if (r != 0) return r
            i++
        }
        return when {
            ta.size == tb.size -> 0
            ta.size > tb.size -> remainingSign(ta, i)
            else -> -remainingSign(tb, i)
        }
    }

    fun isNewer(latest: String?, current: String?): Boolean = compare(latest, current) > 0
}

/** 清单/配置解析（纯 Kotlin，可在 JVM 单测中直接验证）。 */
object UpdateParsers {

    private const val MAX_TEXT_FIELD = 4000
    private const val MAX_MIRRORS = 8
    private const val MAX_MIRROR_URL_LENGTH = 2048

    fun isHttpsUrl(url: String): Boolean {
        val u = url.trim()
        if (!u.startsWith("https://")) return false
        if (u.length <= "https://".length) return false
        if (u.any { it.isWhitespace() || it.isISOControl() }) return false
        return true
    }

    fun isSha256Hex(value: String): Boolean =
        value.length == 64 && value.all { it in '0'..'9' || it in 'a'..'f' || it in 'A'..'F' }

    private fun requireObject(v: Any?, what: String): Map<String, Any?> =
        v as? Map<String, Any?> ?: throw UpdateException("${what}格式错误")

    private fun optString(obj: Map<String, Any?>, key: String): String? {
        val v = obj[key] ?: return null
        return v as? String ?: throw UpdateException("字段 $key 必须是字符串")
    }

    private fun optLong(obj: Map<String, Any?>, key: String): Long? {
        val v = obj[key] ?: return null
        return when (v) {
            is Long -> v
            is Double -> if (v == Math.floor(v) && !v.isInfinite()) v.toLong() else null
            else -> null
        } ?: throw UpdateException("字段 $key 必须是整数")
    }

    /**
     * 解析可选 mirrors 数组：只保留 HTTPS 地址，去重并限制条数；无效条目直接忽略，
     * 保证一个坏镜像不会让整份更新清单失效。
     */
    private fun parseMirrors(obj: Map<String, Any?>): List<String> {
        val raw = obj["mirrors"] ?: return emptyList()
        val list = raw as? List<*> ?: return emptyList()
        val out = ArrayList<String>()
        for (item in list) {
            val url = (item as? String)?.trim() ?: continue
            if (url.length > MAX_MIRROR_URL_LENGTH || !isHttpsUrl(url)) continue
            if (!out.contains(url)) out.add(url)
            if (out.size >= MAX_MIRRORS) break
        }
        return out
    }

    fun parseClient(json: String): ClientUpdate {
        val root = try {
            JsonLite.parseObject(json)
        } catch (e: JsonLite.JsonException) {
            throw UpdateException("客户端清单解析失败：${e.message}")
        }
        val versionCode = optLong(root, "versionCode")
            ?: throw UpdateException("客户端清单缺少 versionCode")
        if (versionCode <= 0 || versionCode > Int.MAX_VALUE) throw UpdateException("客户端清单 versionCode 非法")
        val versionName = (optString(root, "versionName") ?: "").trim()
        if (versionName.isEmpty() || versionName.length > 64) throw UpdateException("客户端清单 versionName 非法")
        val apkUrl = (optString(root, "apkUrl") ?: "").trim()
        if (!isHttpsUrl(apkUrl)) throw UpdateException("客户端清单 apkUrl 必须是 HTTPS 地址")
        val sha = (optString(root, "sha256") ?: "").trim().lowercase()
        if (!isSha256Hex(sha)) throw UpdateException("客户端清单 sha256 非法")
        val size = optLong(root, "sizeBytes") ?: 0L
        if (size < 0) throw UpdateException("客户端清单 sizeBytes 非法")
        if (size > UpdateLimits.MAX_APK_BYTES) throw UpdateException("客户端安装包超过 200MB 上限")
        val notes = (optString(root, "notes") ?: "").take(MAX_TEXT_FIELD)
        return ClientUpdate(
            versionCode = versionCode.toInt(),
            versionName = versionName,
            apkUrl = apkUrl,
            sha256 = sha,
            sizeBytes = size,
            notes = notes,
            mirrors = parseMirrors(root).filter { it != apkUrl }
        )
    }

    fun parseModel(json: String): ModelManifest {
        val root = try {
            JsonLite.parseObject(json)
        } catch (e: JsonLite.JsonException) {
            throw UpdateException("模型清单解析失败：${e.message}")
        }
        val version = (optString(root, "version") ?: "").trim()
        if (version.isEmpty() || version.length > 64) throw UpdateException("模型清单 version 非法")
        val filesRaw = root["files"] ?: throw UpdateException("模型清单缺少 files")
        val entries = ArrayList<Pair<String, Map<String, Any?>>>()
        when (filesRaw) {
            is Map<*, *> -> {
                @Suppress("UNCHECKED_CAST")
                val obj = filesRaw as Map<String, Any?>
                for (key in obj.keys) {
                    entries.add(key to requireObject(obj[key], "模型文件 $key "))
                }
            }
            is List<*> -> {
                for ((idx, item) in filesRaw.withIndex()) {
                    val o = requireObject(item, "模型文件列表第 ${idx + 1} 项")
                    val name = (optString(o, "name") ?: "").trim()
                    if (name.isEmpty()) throw UpdateException("模型清单 files 数组缺少 name")
                    entries.add(name to o)
                }
            }
            else -> throw UpdateException("模型清单 files 必须是对象或数组")
        }
        val byName = LinkedHashMap<String, ModelFile>()
        for ((name, o) in entries) {
            if (name !in ModelFileNames.REQUIRED) throw UpdateException("模型清单包含未知文件：$name")
            if (byName.containsKey(name)) throw UpdateException("模型清单文件重复：$name")
            val url = (optString(o, "url") ?: "").trim()
            if (!isHttpsUrl(url)) throw UpdateException("模型文件 $name 的下载地址必须是 HTTPS")
            val sha = (optString(o, "sha256") ?: "").trim().lowercase()
            if (!isSha256Hex(sha)) throw UpdateException("模型文件 $name 的 sha256 非法")
            val size = optLong(o, "sizeBytes")
                ?: throw UpdateException("模型文件 $name 缺少 sizeBytes")
            if (size <= 0 || size > UpdateLimits.MAX_MODEL_TOTAL_BYTES) {
                throw UpdateException("模型文件 $name 的 sizeBytes 非法")
            }
            byName[name] = ModelFile(name, url, sha, size, parseMirrors(o).filter { it != url })
        }
        for (required in ModelFileNames.REQUIRED) {
            if (!byName.containsKey(required)) throw UpdateException("模型清单缺少文件：$required")
        }
        val files = ModelFileNames.REQUIRED.map { byName.getValue(it) }
        val total = files.sumOf { it.sizeBytes }
        if (total > UpdateLimits.MAX_MODEL_TOTAL_BYTES) throw UpdateException("模型文件总大小超过 10MB 上限")
        return ModelManifest(version = version, files = files)
    }

    /** 解析 update/config.json，返回合法的 HTTPS feedbackEndpoint；不可用返回 null。 */
    fun parseConfigEndpoint(json: String): String? {
        return try {
            val root = JsonLite.parseObject(json)
            val ep = (root["feedbackEndpoint"] as? String)?.trim() ?: return null
            if (isHttpsUrl(ep) && ep.length <= 512) ep else null
        } catch (_: Throwable) {
            null
        }
    }

    /** 解析模型 meta（version / modelSha256 / sha256 别名）。 */
    fun parseModelMeta(json: String): ModelMeta {
        val root = try {
            JsonLite.parseObject(json)
        } catch (e: JsonLite.JsonException) {
            throw UpdateException("模型 meta 解析失败：${e.message}")
        }
        val version = (optString(root, "version") ?: "").trim()
        if (version.isEmpty()) throw UpdateException("模型 meta 缺少 version")
        val sha = (optString(root, "modelSha256") ?: optString(root, "sha256") ?: "").trim().lowercase()
        if (sha.isNotEmpty() && !isSha256Hex(sha)) throw UpdateException("模型 meta 的 modelSha256 非法")
        return ModelMeta(version = version, modelSha256 = sha)
    }

    /** 校验下载后的 meta 与清单一致；返回 null 表示通过，否则返回中文错误。 */
    fun checkModelMetaConsistency(manifest: ModelManifest, meta: ModelMeta): String? {
        if (meta.version != manifest.version) {
            return "模型 meta 版本（${meta.version}）与清单版本（${manifest.version}）不一致"
        }
        val expectedOnnxSha = manifest.file(ModelFileNames.ONNX)?.sha256 ?: return "模型清单缺少 onnx"
        if (meta.modelSha256.isNotEmpty() && !meta.modelSha256.equals(expectedOnnxSha, ignoreCase = true)) {
            return "模型 meta 的 modelSha256 与清单 onnx 哈希不一致"
        }
        return null
    }
}

/** SHA-256 与文件校验（纯 JVM，可在单测中直接验证）。 */
object UpdateHash {

    fun sha256Hex(bytes: ByteArray): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
        return toHex(digest)
    }

    fun sha256Hex(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buf = ByteArray(64 * 1024)
            while (true) {
                val n = input.read(buf)
                if (n < 0) break
                if (n > 0) digest.update(buf, 0, n)
            }
        }
        return toHex(digest.digest())
    }

    private fun toHex(bytes: ByteArray): String {
        val sb = StringBuilder(bytes.size * 2)
        for (b in bytes) {
            val v = b.toInt() and 0xFF
            sb.append(HEX[v ushr 4]).append(HEX[v and 0x0F])
        }
        return sb.toString()
    }

    private const val HEX = "0123456789abcdef"

    /** 校验文件哈希（以及已知时的字节数）。 */
    fun isFileVerified(file: File, expectedSha256: String, expectedSizeBytes: Long): Boolean {
        if (!file.isFile) return false
        if (expectedSizeBytes > 0 && file.length() != expectedSizeBytes) return false
        return sha256Hex(file).equals(expectedSha256.trim(), ignoreCase = true)
    }
}

/** 模型应用/回滚的纯决策（不依赖 Android，可单测）。 */
object ModelApplyCheck {

    /** reload 后必须 ready 且版本与目标一致，否则回滚。 */
    fun shouldRollbackAfterReload(modelReady: Boolean, loadedVersion: String?, expectedVersion: String): Boolean {
        return !modelReady || loadedVersion != expectedVersion
    }

    /** 备份/覆盖规划：aiDir 中已存在的覆盖文件才需要备份；三件套齐全才算“有覆盖模型”。 */
    fun existingOverrides(presentNames: Collection<String>): List<String> =
        ModelFileNames.REQUIRED.filter { presentNames.contains(it) }

    fun hasCompleteOverride(presentNames: Collection<String>): Boolean =
        ModelFileNames.REQUIRED.all { presentNames.contains(it) }
}
