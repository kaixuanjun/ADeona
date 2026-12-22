package com.adeona.app.core

import android.content.Context
import android.util.Log
import com.adeona.app.core.ai.AiTextClassifier
import com.adeona.app.core.ai.OnnxAdClassifier
import com.adeona.app.core.data.AppRepository
import com.adeona.app.core.shizuku.ShizukuManager
import com.adeona.app.core.update.UpdateManager

/**
 * Process-wide singletons (docs/CONTRACTS.md section 2.3).
 * [init] is idempotent: repeating it with the same application context is a no-op.
 */
object AppGraph {

    private const val TAG = "AppGraph"

    lateinit var appContext: Context
        private set

    lateinit var repository: AppRepository
        private set

    lateinit var classifier: AiTextClassifier
        private set

    lateinit var shizuku: ShizukuManager
        private set

    lateinit var updateManager: UpdateManager
        private set

    private val lock = Any()

    @Volatile
    private var initialized = false

    fun init(context: Context) {
        val appCtx = context.applicationContext ?: context
        synchronized(lock) {
            if (initialized) {
                if (appContext === appCtx) return
                // Different Application instance (e.g. test harness): tear down old graph.
                teardownLocked()
            }
            appContext = appCtx
            classifier = OnnxAdClassifier(appCtx)
            shizuku = ShizukuManager(appCtx)
            repository = AppRepository(appCtx, classifier, shizuku)
            updateManager = UpdateManager(appCtx, classifier)
            initialized = true
            // Warm the model off the main thread; classification fails open until ready.
            try {
                Thread({ try { classifier.initialize() } catch (_: Throwable) { } }, "adeona-model-warmup")
                    .apply { isDaemon = true; start() }
            } catch (t: Throwable) {
                Log.w(TAG, "模型预热线程启动失败: ${t.message}")
            }
        }
    }

    fun isInitialized(): Boolean = initialized

    /** Non-throwing lookups used by components that may run before/without full init. */
    internal fun classifierOrNull(): AiTextClassifier? = if (initialized) classifier else null

    internal fun shizukuOrNull(): ShizukuManager? = if (initialized) shizuku else null

    private fun teardownLocked() {
        try {
            updateManager.close()
        } catch (_: Throwable) {
        }
        try {
            repository.close()
        } catch (_: Throwable) {
        }
        try {
            classifier.close()
        } catch (_: Throwable) {
        }
        try {
            shizuku.close()
        } catch (_: Throwable) {
        }
        initialized = false
    }
}
