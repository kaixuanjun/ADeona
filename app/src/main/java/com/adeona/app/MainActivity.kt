package com.adeona.app

import android.Manifest
import android.app.ActivityManager
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.adeona.app.core.AppGraph
import com.adeona.app.service.GuardService
import com.adeona.app.ui.AppRoot
import com.adeona.app.ui.AppViewModel
import com.adeona.app.ui.theme.AdeonaTheme
import com.adeona.app.ui.util.ExternalFlowGuard

/**
 * 单 Activity 入口：edge-to-edge + Compose。
 * 深色主题由 AppSettings.darkMode 决定（0 跟随系统 / 1 浅色 / 2 深色）。
 */
class MainActivity : ComponentActivity() {

    private val viewModel: AppViewModel by viewModels()

    /** 每次 Activity 实例只检查一次通知权限，避免在 onResume 里重复弹窗。 */
    private var initialPermissionChecked = false

    /** Android 13+ 的状态通知权限；拒绝时服务仍运行，但状态栏不可见。 */
    private val notificationPermissionLauncher =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            ExternalFlowGuard.end()
            if (granted) {
                GuardService.sync(this)
            } else {
                Toast.makeText(
                    this,
                    "未授予通知权限：常驻防护仍在运行，但状态栏不会显示常驻通知",
                    Toast.LENGTH_LONG
                ).show()
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        syncTaskRecentsPolicy()
        setContent {
            val settings by viewModel.settings.collectAsStateWithLifecycle()
            LaunchedEffect(settings.removeFromRecentsOnLeave) {
                syncTaskRecentsPolicy(settings.removeFromRecentsOnLeave)
            }
            val darkTheme = when (settings.darkMode) {
                1 -> false
                2 -> true
                else -> isSystemInDarkTheme()
            }
            AdeonaTheme(darkTheme = darkTheme) {
                Surface(
                    modifier = Modifier.fillMaxSize(),
                    color = MaterialTheme.colorScheme.background,
                ) {
                    AppRoot(viewModel = viewModel)
                }
            }
        }
        // 通知「立即更新」点击后冷启动进入：校验 pending.apk 并拉起系统安装器。
        handleInstallUpdateIntent(intent)
    }

    /** 通知「立即更新」点击后（SingleTop）复用当前实例时处理安装动作。 */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleInstallUpdateIntent(intent)
    }

    /**
     * 处理通知 action [ACTION_INSTALL_UPDATE]：校验 pending.apk 并拉起系统安装器。
     * action 处理后立即清掉，避免配置变化/重建时重复拉起安装流程。
     */
    private fun handleInstallUpdateIntent(intent: Intent?) {
        if (intent?.action != ACTION_INSTALL_UPDATE) return
        intent.action = null
        val launched = viewModel.installClientUpdate()
        if (!launched) {
            // 授权引导页已拉起、或校验失败时，用 Toast 告知原因（此时界面可能马上被授权页覆盖）。
            val state = viewModel.updateState.value
            val message = state.message?.takeIf { it.isNotBlank() }
                ?: state.clientError?.takeIf { it.isNotBlank() }
                ?: "暂时无法安装更新，请打开 ADeona 在「设置 → 自动更新」中重新下载后再试"
            Toast.makeText(this, message, Toast.LENGTH_LONG).show()
        }
    }

    override fun onStart() {
        super.onStart()
        // 用户从系统设置返回或保护开关保持开启时，确保常驻状态通知存在。
        GuardService.sync(this)
    }

    override fun onResume() {
        super.onResume()
        // 从 SAF 文件保存面板、Shizuku 授权弹窗等外部流程返回，解除保护并按设置同步最近任务策略。
        ExternalFlowGuard.reset()
        syncTaskRecentsPolicy()
        requestInitialNotificationPermission()
    }

    /**
     * 打开最近任务时，系统先把 Activity 从 top-resumed 状态切走；部分 ROM 此时不会立刻回调
     * onPause/onStop。开启「离开后自动移出最近任务」时这里结束并移除任务；默认保留卡片，
     * 以便在厂商多任务里锁定 ADeona 防止一键清理同时杀掉后台进程。
     */
    override fun onTopResumedActivityChanged(isTopResumedActivity: Boolean) {
        super.onTopResumedActivityChanged(isTopResumedActivity)
        if (!isTopResumedActivity && !isChangingConfigurations) {
            removeTaskFromRecentsIfAllowed()
        }
    }

    /** 部分 ROM 仍会在退出前回调 onPause；与 top-resumed 回调形成双保险。 */
    override fun onPause() {
        super.onPause()
        if (!isChangingConfigurations) {
            removeTaskFromRecentsIfAllowed()
        }
    }

    override fun onUserLeaveHint() {
        super.onUserLeaveHint()
        removeTaskFromRecentsIfAllowed()
    }

    /** 兜底：个别 ROM/入口不一定回调 onUserLeaveHint，退到后台时再移除一次。 */
    override fun onStop() {
        super.onStop()
        if (!isChangingConfigurations) {
            removeTaskFromRecentsIfAllowed()
        }
    }

    private fun requestInitialNotificationPermission() {
        if (initialPermissionChecked) return
        initialPermissionChecked = true

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            // 只自动请求一次；之后用户可随时从「设置 → 常驻状态与后台 → 打开通知设置」再次开启。
            val prefs = getSharedPreferences(PREFS_UI, MODE_PRIVATE)
            if (!prefs.getBoolean(KEY_NOTIF_PERMISSION_ASKED, false)) {
                prefs.edit().putBoolean(KEY_NOTIF_PERMISSION_ASKED, true).apply()
                ExternalFlowGuard.begin()
                runCatching { notificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS) }
                    .onFailure { ExternalFlowGuard.end() }
            }
        }
    }

    private fun shouldRemoveFromRecents(): Boolean {
        return AppGraph.isInitialized() && AppGraph.repository.settings.value.removeFromRecentsOnLeave
    }

    /**
     * 按设置把当前任务标记为是否进入最近任务。默认保留任务卡片，用户可在厂商多任务界面
     * 长按/点锁把 ADeona 加入清理白名单；只有用户明确开启「离开后自动移出」时才隐藏。
     */
    private fun syncTaskRecentsPolicy(remove: Boolean = shouldRemoveFromRecents()) {
        // Android 13+：不生成最近任务截图，避免通知内容出现在多任务预览里。
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            runCatching { setRecentsScreenshotEnabled(false) }
        }
        runCatching {
            getSystemService(ActivityManager::class.java)
                ?.appTasks
                ?.forEach { task -> task.setExcludeFromRecents(remove) }
        }
    }

    private fun removeTaskFromRecentsIfAllowed() {
        // 默认保留最近任务卡片，便于厂商清理器识别锁定状态与用户手动保活。
        if (!shouldRemoveFromRecents()) return
        // 分屏时保留界面；SAF 导出、授权弹窗等需要把结果回传给当前 Activity，也不能结束它。
        if (isFinishing || isChangingConfigurations || isInMultiWindowMode || ExternalFlowGuard.isActive()) {
            return
        }
        finishAndRemoveTask()
    }

    private companion object {
        const val PREFS_UI = "adeona_ui_prefs"
        const val KEY_NOTIF_PERMISSION_ASKED = "notif_permission_asked"
        /** 与 UpdateManager 更新就绪通知的 PendingIntent action 保持一致。 */
        const val ACTION_INSTALL_UPDATE = "com.adeona.app.action.INSTALL_UPDATE"
    }
}
