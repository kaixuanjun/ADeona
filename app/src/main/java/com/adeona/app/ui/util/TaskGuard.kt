package com.adeona.app.ui.util

/**
 * 标记“需要返回结果的系统外部流程”（如 SAF 导出、Shizuku 授权弹窗、通知权限弹窗）。
 *
 * MainActivity 在用户离开应用时会移除最近任务；这些外部流程期间以及系统文件选择器/授权
 * 弹窗展示期间不能结束 Activity，否则回调会丢失、导出/授权无法完成。
 *
 * 使用可重入计数；主线程与 Compose/ViewModel 都会调用，所有访问加锁。
 * 最后一道保险：若某种 ROM 没有回调（流程卡住），记录在超时后自动失效，避免永久禁用
 * 最近任务隐藏。
 */
object ExternalFlowGuard {

    private const val STALE_TIMEOUT_MS = 5 * 60 * 1000L

    private var depth = 0
    private var startedAtNanos = 0L

    @Synchronized
    fun begin() {
        if (depth == 0) startedAtNanos = System.nanoTime()
        depth++
    }

    @Synchronized
    fun end() {
        if (depth > 0) depth--
        if (depth == 0) startedAtNanos = 0L
    }

    @Synchronized
    fun reset() {
        depth = 0
        startedAtNanos = 0L
    }

    @Synchronized
    fun isActive(): Boolean {
        if (depth <= 0) return false
        val elapsedMs = (System.nanoTime() - startedAtNanos) / 1_000_000L
        if (elapsedMs >= STALE_TIMEOUT_MS) {
            depth = 0
            startedAtNanos = 0L
            return false
        }
        return true
    }
}
