package com.adeona.app.core.update

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** 自动更新纯逻辑单测（不依赖 Android / Context / 网络）。 */
class UpdateLogicTest {

    private val shaA = "a".repeat(64)
    private val shaB = "b".repeat(64)
    private val shaC = "c".repeat(64)

    // ---- 版本比较 ----

    @Test
    fun `version compare treats numeric segments numerically`() {
        assertTrue(VersionCompare.isNewer("5.1.10", "5.1.2"))
        assertFalse(VersionCompare.isNewer("5.1.2", "5.1.10"))
        assertTrue(VersionCompare.isNewer("5.2.0", "5.1.99"))
        assertTrue(VersionCompare.isNewer("6.0.0", "5.9.9"))
        assertEquals(0, VersionCompare.compare("5.1", "5.1.0"))
        assertEquals(0, VersionCompare.compare("05.01", "5.1"))
    }

    @Test
    fun `version compare handles prerelease and null as smallest`() {
        assertFalse(VersionCompare.isNewer("5.1.0-beta", "5.1.0"))
        assertTrue(VersionCompare.isNewer("5.1.0", "5.1.0-beta"))
        assertTrue(VersionCompare.isNewer("5.1.0", null))
        assertTrue(VersionCompare.isNewer("5.1.0", ""))
        assertFalse(VersionCompare.isNewer("5.1.0", "5.1.0"))
        assertFalse(VersionCompare.isNewer(null, "5.1.0"))
    }

    // ---- 客户端清单 ----

    @Test
    fun `parseClient accepts a valid manifest`() {
        val json = """
            {"versionCode":5,"versionName":"1.3.0","apkUrl":"https://example.com/a.apk",
             "sha256":"$shaA","sizeBytes":12345,"notes":"修复若干问题"}
        """.trimIndent()
        val c = UpdateParsers.parseClient(json)
        assertEquals(5, c.versionCode)
        assertEquals("1.3.0", c.versionName)
        assertEquals("https://example.com/a.apk", c.apkUrl)
        assertEquals(shaA, c.sha256)
        assertEquals(12345L, c.sizeBytes)
        assertEquals("修复若干问题", c.notes)
    }

    @Test
    fun `parseClient normalizes sha to lowercase and tolerates missing optional fields`() {
        val json = """{"versionCode":4,"versionName":"1.2.0","apkUrl":"https://example.com/a.apk","sha256":"${"A".repeat(64)}"}"""
        val c = UpdateParsers.parseClient(json)
        assertEquals("a".repeat(64), c.sha256)
        assertEquals(0L, c.sizeBytes)
        assertEquals("", c.notes)
    }

    @Test
    fun `parseClient rejects invalid manifests with chinese messages`() {
        fun fails(json: String): String {
            try {
                UpdateParsers.parseClient(json)
            } catch (e: UpdateException) {
                return e.message ?: ""
            }
            throw AssertionError("expected UpdateException")
        }
        val ok = """"versionCode":5,"versionName":"1.3.0","apkUrl":"https://example.com/a.apk","sha256":"$shaA""""
        assertTrue(fails("{$ok").startsWith("客户端清单解析失败"))
        assertTrue(fails("""{"versionName":"1.3.0","apkUrl":"https://example.com/a.apk","sha256":"$shaA"}""").contains("versionCode"))
        assertTrue(fails("""{"versionCode":0,"versionName":"1.3.0","apkUrl":"https://example.com/a.apk","sha256":"$shaA"}""").contains("versionCode"))
        assertTrue(fails("""{"versionCode":5,"versionName":"1.3.0","apkUrl":"http://example.com/a.apk","sha256":"$shaA"}""").contains("HTTPS"))
        assertTrue(fails("""{"versionCode":5,"versionName":"1.3.0","apkUrl":"https://example.com/a.apk","sha256":"xyz"}""").contains("sha256"))
        assertTrue(fails("""{"versionCode":5,"versionName":"1.3.0","apkUrl":"https://example.com/a.apk","sha256":"$shaA","sizeBytes":-1}""").contains("sizeBytes"))
        assertTrue(fails("""{"versionCode":5,"versionName":"1.3.0","apkUrl":"https://example.com/a.apk","sha256":"$shaA","sizeBytes":${UpdateLimits.MAX_APK_BYTES + 1}}""").contains("200MB"))
    }

    // ---- 模型清单 ----

    private fun modelFileJson(name: String, sha: String = shaA, size: Long = 100): String =
        """{"name":"$name","url":"https://example.com/$name","sha256":"$sha","sizeBytes":$size}"""

    @Test
    fun `parseModel accepts array and object forms with all three files`() {
        val arrayJson = """
            {"version":"5.1.0","files":[
              ${modelFileJson("ad_classifier.onnx")},
              ${modelFileJson("vocab.json")},
              ${modelFileJson("model_meta.json")}
            ]}
        """.trimIndent()
        val m1 = UpdateParsers.parseModel(arrayJson)
        assertEquals("5.1.0", m1.version)
        assertEquals(ModelFileNames.REQUIRED, m1.files.map { it.name })
        assertEquals(300L, m1.files.sumOf { it.sizeBytes })

        val objectJson = """
            {"version":"5.1.0","files":{
              "vocab.json":{"url":"https://example.com/vocab.json","sha256":"$shaB","sizeBytes":50},
              "model_meta.json":{"url":"https://example.com/model_meta.json","sha256":"$shaC","sizeBytes":10},
              "ad_classifier.onnx":{"url":"https://example.com/ad_classifier.onnx","sha256":"$shaA","sizeBytes":1000}
            }}
        """.trimIndent()
        val m2 = UpdateParsers.parseModel(objectJson)
        assertEquals(ModelFileNames.REQUIRED, m2.files.map { it.name })
        assertEquals(shaA, m2.file("ad_classifier.onnx")?.sha256)
    }

    @Test
    fun `parseModel rejects unknown duplicate missing and oversized entries`() {
        fun fails(json: String): String {
            try {
                UpdateParsers.parseModel(json)
            } catch (e: UpdateException) {
                return e.message ?: ""
            }
            throw AssertionError("expected UpdateException")
        }
        val unknown = """{"version":"5.1.0","files":[${modelFileJson("ad_classifier.onnx")},${modelFileJson("vocab.json")},${modelFileJson("model_meta.json")},${modelFileJson("evil.bin")}]}"""
        assertTrue(fails(unknown).contains("未知文件"))
        val dup = """{"version":"5.1.0","files":[${modelFileJson("ad_classifier.onnx")},${modelFileJson("ad_classifier.onnx")},${modelFileJson("vocab.json")},${modelFileJson("model_meta.json")}]}"""
        assertTrue(fails(dup).contains("重复"))
        val missing = """{"version":"5.1.0","files":[${modelFileJson("ad_classifier.onnx")},${modelFileJson("vocab.json")}]}"""
        assertTrue(fails(missing).contains("缺少文件"))
        val zeroSize = """{"version":"5.1.0","files":[${modelFileJson("ad_classifier.onnx", size = 0)},${modelFileJson("vocab.json")},${modelFileJson("model_meta.json")}]}"""
        assertTrue(fails(zeroSize).contains("sizeBytes"))
        val huge = """{"version":"5.1.0","files":[${modelFileJson("ad_classifier.onnx", size = 4_000_000)},${modelFileJson("vocab.json", size = 4_000_000)},${modelFileJson("model_meta.json", size = 4_000_000)}]}"""
        assertTrue(fails(huge).contains("10MB"))
        assertTrue(fails("""{"version":"","files":[]}""").contains("version"))
        assertTrue(fails("not json").startsWith("模型清单解析失败"))
    }

    @Test
    fun `parseClient accepts mirrors with dedupe and invalid entries ignored`() {
        val json = """
            {"versionCode":8,"versionName":"1.4.0","apkUrl":"https://pages.example/client.apk",
             "sha256":"$shaA","sizeBytes":100,
             "mirrors":[
               "https://ghproxy.example/https://github.com/x.apk",
               "http://insecure.example/x.apk",
               "https://pages.example/client.apk",
               "https://ghproxy.example/https://github.com/x.apk",
               "https://second.example/x.apk",
               123,
               "https://third.example/x.apk"
             ]}
        """.trimIndent()
        val c = UpdateParsers.parseClient(json)
        assertEquals(
            listOf(
                "https://pages.example/client.apk",
                "https://ghproxy.example/https://github.com/x.apk",
                "https://second.example/x.apk",
                "https://third.example/x.apk",
            ),
            c.downloadUrls,
        )
        assertEquals(3, c.mirrors.size)
        // 非数组 mirrors 视为未配置，不影响主清单解析。
        val nonArray = UpdateParsers.parseClient(
            """{"versionCode":8,"versionName":"1.4.0","apkUrl":"https://pages.example/a.apk","sha256":"$shaA","mirrors":"oops"}"""
        )
        assertEquals(emptyList<String>(), nonArray.mirrors)
    }

    @Test
    fun `parseModel accepts per-file mirrors and caps them`() {
        val mirrors = (1..10).joinToString(",") { "\"https://m$it.example/f\"" }
        val file = """{"name":"ad_classifier.onnx","url":"https://pages.example/f","sha256":"$shaA","sizeBytes":100,"mirrors":[$mirrors]}"""
        val json = """{"version":"5.3.3","files":[$file,${modelFileJson("vocab.json")},${modelFileJson("model_meta.json")}]}"""
        val m = UpdateParsers.parseModel(json)
        val f = m.file("ad_classifier.onnx")!!
        assertEquals(8, f.mirrors.size)
        assertEquals("https://pages.example/f", f.downloadUrls.first())
        assertEquals(9, f.downloadUrls.size)
        assertTrue(f.downloadUrls.contains("https://m8.example/f"))
        assertEquals(emptyList<String>(), m.file("vocab.json")!!.mirrors)
    }

    // ---- config / meta / 一致性 ----

    @Test
    fun `parseConfigEndpoint only returns https endpoints`() {
        assertEquals("https://api.example.com/v1/feedback", UpdateParsers.parseConfigEndpoint("""{"feedbackEndpoint":" https://api.example.com/v1/feedback "}"""))
        assertNull(UpdateParsers.parseConfigEndpoint("""{"feedbackEndpoint":"http://api.example.com/v1/feedback"}"""))
        assertNull(UpdateParsers.parseConfigEndpoint("""{"feedbackEndpoint":""}"""))
        assertNull(UpdateParsers.parseConfigEndpoint("""{"other":1}"""))
        assertNull(UpdateParsers.parseConfigEndpoint("not json"))
        assertNull(UpdateParsers.parseConfigEndpoint("""{"feedbackEndpoint":"https://example.com/${"a".repeat(600)}"}"""))
    }

    @Test
    fun `parseModelMeta and consistency check`() {
        val meta = UpdateParsers.parseModelMeta("""{"version":"5.1.0","modelSha256":"${"AB".repeat(32)}"}""")
        assertEquals("5.1.0", meta.version)
        assertEquals("ab".repeat(32), meta.modelSha256)
        val manifest = UpdateParsers.parseModel(
            """{"version":"5.1.0","files":[${modelFileJson("ad_classifier.onnx", sha = meta.modelSha256)},${modelFileJson("vocab.json")},${modelFileJson("model_meta.json")}]}"""
        )
        assertNull(UpdateParsers.checkModelMetaConsistency(manifest, meta))

        val wrongVersion = UpdateParsers.checkModelMetaConsistency(manifest, meta.copy(version = "5.2.0"))
        assertTrue(wrongVersion != null && wrongVersion.contains("版本"))
        val wrongSha = UpdateParsers.checkModelMetaConsistency(manifest, meta.copy(modelSha256 = shaB))
        assertTrue(wrongSha != null && wrongSha.contains("哈希"))
        // meta 未写哈希时只校验版本
        assertNull(UpdateParsers.checkModelMetaConsistency(manifest, meta.copy(modelSha256 = "")))
        // 别名 sha256 也可解析
        assertEquals(shaA, UpdateParsers.parseModelMeta("""{"version":"5.1.0","sha256":"$shaA"}""").modelSha256)
    }

    // ---- sha256 / 文件校验 ----

    @Test
    fun `sha256 matches known vector for bytes and file`() {
        val abc = UpdateHash.sha256Hex("abc".toByteArray(Charsets.UTF_8))
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", abc)
        assertEquals("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", UpdateHash.sha256Hex(ByteArray(0)))

        val tmp = File.createTempFile("adeona-update-test-", ".bin")
        try {
            tmp.writeBytes("abc".toByteArray(Charsets.UTF_8))
            assertEquals(abc, UpdateHash.sha256Hex(tmp))
            assertTrue(UpdateHash.isFileVerified(tmp, abc.uppercase(), 3))
            assertFalse(UpdateHash.isFileVerified(tmp, abc, 4))
            assertFalse(UpdateHash.isFileVerified(tmp, shaB, 3))
            assertFalse(UpdateHash.isFileVerified(File(tmp.parentFile, "missing-${System.nanoTime()}"), abc, 3))
        } finally {
            tmp.delete()
        }
    }

    // ---- 模型回滚与应用决策 ----

    @Test
    fun `model apply check rolls back when not ready or version mismatches`() {
        assertFalse(ModelApplyCheck.shouldRollbackAfterReload(true, "5.1.0", "5.1.0"))
        assertTrue(ModelApplyCheck.shouldRollbackAfterReload(false, "5.1.0", "5.1.0"))
        assertTrue(ModelApplyCheck.shouldRollbackAfterReload(false, null, "5.1.0"))
        assertTrue(ModelApplyCheck.shouldRollbackAfterReload(true, "5.0.0", "5.1.0"))
        assertTrue(ModelApplyCheck.shouldRollbackAfterReload(true, null, "5.1.0"))
    }

    @Test
    fun `override planning only backs up present files and requires all three`() {
        assertEquals(emptyList<String>(), ModelApplyCheck.existingOverrides(emptyList()))
        assertEquals(listOf("ad_classifier.onnx", "vocab.json"), ModelApplyCheck.existingOverrides(listOf("vocab.json", "ad_classifier.onnx", "other.txt")))
        assertFalse(ModelApplyCheck.hasCompleteOverride(listOf("ad_classifier.onnx", "vocab.json")))
        assertTrue(ModelApplyCheck.hasCompleteOverride(listOf("model_meta.json", "vocab.json", "ad_classifier.onnx")))
    }

    @Test
    fun `https url helper rejects control chars and non https schemes`() {
        assertTrue(UpdateParsers.isHttpsUrl("https://example.com/x"))
        assertFalse(UpdateParsers.isHttpsUrl("http://example.com/x"))
        assertFalse(UpdateParsers.isHttpsUrl("https://"))
        assertFalse(UpdateParsers.isHttpsUrl("https://example.com/a b"))
        assertFalse(UpdateParsers.isHttpsUrl("https://example.com/\u0000"))
        assertFalse(UpdateParsers.isSha256Hex("abc"))
        assertTrue(UpdateParsers.isSha256Hex(shaA.uppercase()))
    }
}
