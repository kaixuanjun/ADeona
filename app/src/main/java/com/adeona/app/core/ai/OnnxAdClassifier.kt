package com.adeona.app.core.ai

import android.content.Context
import android.util.Log
import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import com.adeona.app.core.model.ClassificationResult
import com.adeona.app.core.model.ModelInfo
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.json.JSONObject
import java.io.File
import java.nio.LongBuffer
import kotlin.math.exp
import kotlin.math.max

/**
 * ONNX Runtime tiny-CNN ad text classifier (docs/CONTRACTS.md sections 1.4 / 2.2).
 *
 * - Assets: ai/vocab.json, ai/model_meta.json, ai/ad_classifier.onnx
 * - Input: input_ids int64 [1, maxLength] (maxLength from vocab/meta, default 160)
 * - Output: logits float [1, 2] = [normal, ad]; ad probability = softmax(logits)[1]
 * - Fail-open: when the model/assets are missing or anything fails at init/inference,
 *   isAd=false and adProbability=0f are returned; never throws to the caller.
 * - Thread-safe: initialization is guarded by [initLock], inference by [inferLock];
 *   OrtSession.run is serialized because a session is not documented as concurrently reusable.
 */
class OnnxAdClassifier(context: Context) : AiTextClassifier {

    private val appContext: Context = context.applicationContext ?: context

    private val _modelInfo = MutableStateFlow<ModelInfo?>(null)
    override val modelInfo: StateFlow<ModelInfo?> = _modelInfo.asStateFlow()

    private val initLock = Any()
    private val inferLock = Any()

    @Volatile
    private var ready: Boolean = false

    @Volatile
    private var lastInitAttemptMs: Long = 0L

    private var environment: OrtEnvironment? = null
    private var session: OrtSession? = null
    private var tokenizer: TextTokenizer? = null
    private var inputName: String = DEFAULT_INPUT_NAME
    private var outputName: String = DEFAULT_OUTPUT_NAME
    private var threshold: Float = DEFAULT_THRESHOLD
    private var version: String = "unavailable"

    /** 最近一次成功加载是否来自 filesDir/ai 覆盖模型（仅日志/诊断用）。 */
    @Volatile
    private var loadedFromOverride: Boolean = false

    override fun initialize() {
        synchronized(initLock) {
            if (ready) return
            val now = System.currentTimeMillis()
            if (lastInitAttemptMs != 0L && now - lastInitAttemptMs in 0 until INIT_RETRY_INTERVAL_MS) {
                return
            }
            lastInitAttemptMs = now
            try {
                loadModelLocked()
            } catch (t: Throwable) {
                safeCloseModelLocked()
                ready = false
                markNotReady()
                Log.w(TAG, "模型加载失败，保持 fail-open: ${t.javaClass.simpleName}: ${t.message}", t)
            }
        }
    }

    /**
     * 安全重载：清空 session 与初始化失败缓存后立即重新加载。
     * 覆盖目录（filesDir/ai 三件套）齐全时优先读取，否则回退 assets。
     * 重载期间 classify 因 [ready]=false 直接 fail-open；失败后 modelInfo.ready=false。
     */
    override fun reload() {
        synchronized(initLock) {
            synchronized(inferLock) {
                safeCloseModelLocked()
                ready = false
                lastInitAttemptMs = 0L
            }
            lastInitAttemptMs = System.currentTimeMillis()
            try {
                loadModelLocked()
            } catch (t: Throwable) {
                synchronized(inferLock) {
                    safeCloseModelLocked()
                    ready = false
                }
                markNotReady()
                Log.w(TAG, "模型重新加载失败，保持 fail-open: ${t.javaClass.simpleName}: ${t.message}")
            }
        }
    }

    private fun markNotReady() {
        val info = _modelInfo.value
        if (info != null && info.ready) _modelInfo.value = info.copy(ready = false)
    }

    override fun classify(text: String): ClassificationResult {
        val startNs = System.nanoTime()
        if (!ready) {
            try {
                initialize()
            } catch (t: Throwable) {
                Log.w(TAG, "initialize 异常: ${t.message}")
            }
        }
        if (!ready) {
            return failOpen(startNs)
        }
        synchronized(inferLock) {
            val env = environment
            val sess = session
            val tok = tokenizer
            if (!ready || env == null || sess == null || tok == null) {
                return failOpen(startNs)
            }
            return try {
                val ids = tok.encode(text)
                val shape = longArrayOf(1L, ids.size.toLong())
                val inputTensor = OnnxTensor.createTensor(env, LongBuffer.wrap(ids), shape)
                try {
                    val outputs = sess.run(mapOf(inputName to inputTensor), setOf(outputName))
                    outputs.use { result ->
                        val value = result.get(outputName).orElse(null)
                        val tensor = value as? OnnxTensor
                            ?: throw IllegalStateException("模型输出缺失或类型错误: $outputName")
                        val buffer = tensor.floatBuffer
                        val count = buffer.remaining()
                        if (count < 2) throw IllegalStateException("模型输出维度不足: $count")
                        val l0 = buffer.get(0).toDouble()
                        val l1 = buffer.get(1).toDouble()
                        if (l0.isNaN() || l1.isNaN() || l0.isInfinite() || l1.isInfinite()) {
                            throw IllegalStateException("模型输出非有限值")
                        }
                        val adProb = softmaxBinaryProbability(l0, l1)
                        if (adProb.isNaN() || adProb.isInfinite()) {
                            throw IllegalStateException("softmax 结果非法")
                        }
                        val p = adProb.coerceIn(0.0, 1.0).toFloat()
                        ClassificationResult(
                            isAd = p >= threshold,
                            adProbability = p,
                            latencyMs = elapsedMs(startNs),
                            modelVersion = version,
                            label = if (p >= threshold) "广告营销" else "正常消息"
                        )
                    }
                } finally {
                    try {
                        inputTensor.close()
                    } catch (_: Throwable) {
                    }
                }
            } catch (t: Throwable) {
                Log.w(TAG, "推理失败，fail-open: ${t.javaClass.simpleName}: ${t.message}")
                failOpen(startNs)
            }
        }
    }

    override fun close() {
        synchronized(initLock) {
            synchronized(inferLock) {
                safeCloseModelLocked()
                ready = false
                lastInitAttemptMs = 0L
            }
            val info = _modelInfo.value
            if (info != null) _modelInfo.value = info.copy(ready = false)
        }
    }

    // ---------------------------------------------------------------------

    private fun loadModelLocked() {
        val overrideDir = File(appContext.filesDir, OVERRIDE_DIR)
        val completeOverride = OVERRIDE_FILES.all { name ->
            val f = File(overrideDir, name)
            f.isFile && f.canRead() && f.length() > 0L
        }
        if (completeOverride) {
            try {
                loadModelFrom(overrideDir)
                loadedFromOverride = true
                Log.i(TAG, "已加载覆盖模型（filesDir/ai），版本 $version")
                return
            } catch (t: Throwable) {
                Log.w(TAG, "filesDir/ai 覆盖模型加载失败，回退到 assets: ${t.javaClass.simpleName}: ${t.message}")
            }
        }
        loadModelFrom(null)
        loadedFromOverride = false
        Log.i(TAG, "已加载内置模型（assets/ai），版本 $version")
    }

    private fun readModelText(dir: File?, assetPath: String): String =
        if (dir != null) {
            File(dir, File(assetPath).name).readText(Charsets.UTF_8)
        } else {
            appContext.assets.open(assetPath).bufferedReader(Charsets.UTF_8).use { it.readText() }
        }

    private fun readModelBytes(dir: File?, assetPath: String): ByteArray =
        if (dir != null) {
            File(dir, File(assetPath).name).readBytes()
        } else {
            appContext.assets.open(assetPath).use { it.readBytes() }
        }

    private fun loadModelFrom(overrideDir: File?) {
        val metaJson = readModelText(overrideDir, META_PATH)
        val meta = JSONObject(metaJson)
        val vocabJson = readModelText(overrideDir, VOCAB_PATH)
        val vocab = JSONObject(vocabJson)

        val tokenArray = vocab.optJSONArray("tokens")
            ?: throw IllegalStateException("vocab.json 缺少 tokens 数组")
        val tokens = ArrayList<String>(tokenArray.length())
        for (i in 0 until tokenArray.length()) {
            tokens.add(tokenArray.optString(i, ""))
        }
        if (tokens.size < 4) throw IllegalStateException("vocab.json tokens 数量不足: ${tokens.size}")
        if (tokens[0] != TextTokenizer.TOKEN_PAD || tokens[1] != TextTokenizer.TOKEN_UNK ||
            tokens[2] != TextTokenizer.TOKEN_URL || tokens[3] != TextTokenizer.TOKEN_NUM
        ) {
            throw IllegalStateException("vocab.json 特殊 token 不符合契约(0=<pad>,1=<unk>,2=<url>,3=<num>)")
        }
        val maxLength = vocab.optInt("maxLength", meta.optInt("maxLength", TextTokenizer.DEFAULT_MAX_LENGTH))
        if (maxLength <= 0) throw IllegalStateException("非法 maxLength: $maxLength")
        val newTokenizer = TextTokenizer(tokens, maxLength)

        val metaMaxLength = meta.optInt("maxLength", maxLength)
        if (metaMaxLength != maxLength) {
            Log.w(TAG, "vocab.maxLength=$maxLength 与 model_meta.maxLength=$metaMaxLength 不一致，采用 vocab")
        }
        val metaVocabSize = meta.optInt("vocabSize", tokens.size)
        if (metaVocabSize != tokens.size) {
            Log.w(TAG, "vocab 大小 ${tokens.size} 与 model_meta.vocabSize=$metaVocabSize 不一致")
        }

        val metrics = LinkedHashMap<String, Double>()
        meta.optJSONObject("metrics")?.let { m ->
            for (key in m.keys()) {
                val v = m.optDouble(key, Double.NaN)
                if (!v.isNaN()) metrics[key] = v
            }
        }
        val rawThreshold = meta.optDouble("threshold", DEFAULT_THRESHOLD.toDouble())
        val parsedThreshold = if (rawThreshold.isNaN() || rawThreshold.isInfinite()) DEFAULT_THRESHOLD
        else rawThreshold.coerceIn(0.0, 1.0).toFloat()
        val parsedVersion = meta.optString("version", "unknown").ifBlank { "unknown" }
        val info = ModelInfo(
            name = meta.optString("name", "AdeonaTinyCNN").ifBlank { "AdeonaTinyCNN" },
            version = parsedVersion,
            maxLength = maxLength,
            vocabSize = tokens.size,
            architecture = meta.optString("architecture", ""),
            quantization = meta.optString("quantization", ""),
            sizeBytes = meta.optLong("sizeBytes", 0L),
            threshold = parsedThreshold,
            metrics = metrics,
            ready = false
        )

        val modelBytes = readModelBytes(overrideDir, MODEL_PATH)
        if (modelBytes.isEmpty()) throw IllegalStateException("模型文件为空")

        val env = OrtEnvironment.getEnvironment()
        val options = OrtSession.SessionOptions()
        val newSession = try {
            env.createSession(modelBytes, options)
        } finally {
            try {
                options.close()
            } catch (_: Throwable) {
            }
        }

        val resolvedInput: String
        val resolvedOutput: String
        try {
            val wantInput = meta.optString("inputName", DEFAULT_INPUT_NAME).ifBlank { DEFAULT_INPUT_NAME }
            val wantOutput = meta.optString("outputName", DEFAULT_OUTPUT_NAME).ifBlank { DEFAULT_OUTPUT_NAME }
            resolvedInput = when {
                newSession.inputNames.contains(wantInput) -> wantInput
                newSession.inputNames.contains(DEFAULT_INPUT_NAME) -> DEFAULT_INPUT_NAME
                else -> newSession.inputNames.firstOrNull() ?: throw IllegalStateException("模型没有输入")
            }
            resolvedOutput = when {
                newSession.outputNames.contains(wantOutput) -> wantOutput
                newSession.outputNames.contains(DEFAULT_OUTPUT_NAME) -> DEFAULT_OUTPUT_NAME
                else -> newSession.outputNames.firstOrNull() ?: throw IllegalStateException("模型没有输出")
            }
        } catch (t: Throwable) {
            try {
                newSession.close()
            } catch (_: Throwable) {
            }
            throw t
        }

        // Swap only after everything succeeded.
        safeCloseModelLocked()
        environment = env
        session = newSession
        tokenizer = newTokenizer
        inputName = resolvedInput
        outputName = resolvedOutput
        threshold = parsedThreshold
        version = parsedVersion
        ready = true
        _modelInfo.value = info.copy(ready = true)
    }

    private fun safeCloseModelLocked() {
        val s = session
        session = null
        if (s != null) {
            try {
                s.close()
            } catch (_: Throwable) {
            }
        }
    }

    private fun failOpen(startNs: Long): ClassificationResult = ClassificationResult(
        isAd = false,
        adProbability = 0f,
        latencyMs = elapsedMs(startNs),
        modelVersion = version,
        label = "正常消息"
    )

    private fun elapsedMs(startNs: Long): Long = (System.nanoTime() - startNs) / 1_000_000L

    private fun softmaxBinaryProbability(normalLogit: Double, adLogit: Double): Double {
        val m = max(normalLogit, adLogit)
        val e0 = exp(normalLogit - m)
        val e1 = exp(adLogit - m)
        return e1 / (e0 + e1)
    }

    companion object {
        private const val TAG = "OnnxAdClassifier"
        private const val VOCAB_PATH = "ai/vocab.json"
        private const val META_PATH = "ai/model_meta.json"
        private const val MODEL_PATH = "ai/ad_classifier.onnx"
        private const val OVERRIDE_DIR = "ai"
        private val OVERRIDE_FILES = listOf("ad_classifier.onnx", "vocab.json", "model_meta.json")
        private const val DEFAULT_INPUT_NAME = "input_ids"
        private const val DEFAULT_OUTPUT_NAME = "logits"
        private const val DEFAULT_THRESHOLD = 0.75f
        private const val INIT_RETRY_INTERVAL_MS = 2_000L
    }
}
