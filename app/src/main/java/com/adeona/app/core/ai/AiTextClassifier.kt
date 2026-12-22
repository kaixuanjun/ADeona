package com.adeona.app.core.ai

import com.adeona.app.core.model.ClassificationResult
import com.adeona.app.core.model.ModelInfo
import kotlinx.coroutines.flow.StateFlow

/**
 * On-device text classifier contract (docs/CONTRACTS.md section 2.2).
 */
interface AiTextClassifier {
    val modelInfo: StateFlow<ModelInfo?>

    /** Loads the model. Idempotent and safe to call from any thread. */
    fun initialize()

    /** 同步、线程安全；调用方在 Dispatchers.Default 执行。 */
    fun classify(text: String): ClassificationResult

    /**
     * 重新加载模型（例如模型文件被更新管理器覆盖后）。默认实现 close() 后 initialize()；
     * 实现类可覆盖为安全的重载：清空失败缓存并重新加载，失败期间 classify 保持 fail-open。
     */
    fun reload() {
        close()
        initialize()
    }

    fun close()
}
