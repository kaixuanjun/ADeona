package com.adeona.app.ui.util

import com.adeona.app.core.update.UpdatePhase
import com.adeona.app.core.update.UpdateUiState
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateGuardPolicyTest {

    @Test
    fun launchedInstallerKeepsGuard() {
        assertTrue(
            shouldKeepExternalFlowGuard(
                launched = true,
                state = UpdateUiState(clientPhase = UpdatePhase.INSTALLING),
            )
        )
    }

    @Test
    fun guidancePageKeepsGuard() {
        // UpdateManager 拉起「安装未知应用」授权页：返回 false、clientError 为空、阶段保持待安装。
        assertTrue(
            shouldKeepExternalFlowGuard(
                launched = false,
                state = UpdateUiState(
                    clientPhase = UpdatePhase.READY_TO_INSTALL,
                    clientError = null,
                    message = "请先允许 ADeona 安装未知来源应用，返回后再点一次安装",
                ),
            )
        )
    }

    @Test
    fun failedInstallReleasesGuard() {
        assertFalse(
            shouldKeepExternalFlowGuard(
                launched = false,
                state = UpdateUiState(
                    clientPhase = UpdatePhase.FAILED,
                    clientError = "安装包校验失败，请重新下载",
                ),
            )
        )
    }

    @Test
    fun installedButNoPendingApkReleasesGuard() {
        assertFalse(
            shouldKeepExternalFlowGuard(
                launched = false,
                state = UpdateUiState(
                    clientPhase = UpdatePhase.FAILED,
                    clientError = "没有可安装的更新，请先检查并下载新版本",
                ),
            )
        )
    }

    @Test
    fun readyPhaseWithoutErrorButFallbackFailureIsTreatedAsGuidance() {
        // 仅当 clientError 为空且非 FAILED 才保留：回退拉起失败时 clientError 非空，立即释放。
        assertFalse(
            shouldKeepExternalFlowGuard(
                launched = false,
                state = UpdateUiState(
                    clientPhase = UpdatePhase.READY_TO_INSTALL,
                    clientError = "请在系统设置中允许 ADeona 安装未知应用后重试",
                ),
            )
        )
    }
}
