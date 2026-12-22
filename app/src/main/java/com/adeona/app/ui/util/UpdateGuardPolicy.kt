package com.adeona.app.ui.util

import com.adeona.app.core.update.UpdatePhase
import com.adeona.app.core.update.UpdateUiState

/**
 * 调用 `UpdateManager.installClientUpdate()` 之后，是否保留外部流程保护（ExternalFlowGuard）。
 *
 * 保留保护意味着应用在 onPause 时不会把任务从最近任务中移除，直到用户从系统界面返回应用
 * （AppViewModel.onResume 会重置保护）。判定规则：
 * - 安装器已拉起（[launched] == true）：保留，等待用户安装完成或返回应用。
 * - 返回 false 且 `clientError` 为空、阶段也不是 [UpdatePhase.FAILED]：说明 UpdateManager
 *   已拉起「安装未知应用」授权页，需要保留到用户授权返回。
 * - 其余情况（没有可安装的更新 / APK 校验失败 / 安装器拉起失败）：立即释放保护。
 *
 * 该函数为纯函数，便于在 JVM 单测中覆盖各分支。
 */
fun shouldKeepExternalFlowGuard(launched: Boolean, state: UpdateUiState): Boolean {
    if (launched) return true
    return state.clientError.isNullOrBlank() && state.clientPhase != UpdatePhase.FAILED
}
