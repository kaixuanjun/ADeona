package com.adeona.app.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.History
import androidx.compose.material.icons.rounded.Science
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarDefaults
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.adeona.app.ui.screens.DashboardScreen
import com.adeona.app.ui.screens.HistoryScreen
import com.adeona.app.ui.screens.LabScreen
import com.adeona.app.ui.screens.SettingsScreen
import rikka.shizuku.Shizuku

/** 底部导航的四个标签页。 */
private enum class AppTab(val label: String, val icon: ImageVector) {
    HOME("首页", Icons.Rounded.Home),
    HISTORY("记录", Icons.Rounded.History),
    LAB("实验室", Icons.Rounded.Science),
    SETTINGS("设置", Icons.Rounded.Settings),
}

/**
 * 应用根界面：底部 4 标签导航、全局 Snackbar、Shizuku 权限回调监听与系统状态刷新。
 * UI 只与 ViewModel 交互，不直接访问数据库或仓库。
 */
@Composable
fun AppRoot(
    viewModel: AppViewModel,
    modifier: Modifier = Modifier,
) {
    val dashboard by viewModel.dashboard.collectAsStateWithLifecycle()
    val history by viewModel.history.collectAsStateWithLifecycle()
    val settings by viewModel.settings.collectAsStateWithLifecycle()
    val modelInfo by viewModel.modelInfo.collectAsStateWithLifecycle()
    val labState by viewModel.labState.collectAsStateWithLifecycle()
    val installedApps by viewModel.installedApps.collectAsStateWithLifecycle()
    val appsLoading by viewModel.appsLoading.collectAsStateWithLifecycle()
    val repairing by viewModel.repairing.collectAsStateWithLifecycle()
    val passedNotifications by viewModel.passedNotifications.collectAsStateWithLifecycle()
    val missedDocument by viewModel.missedDocument.collectAsStateWithLifecycle()
    val missedExporting by viewModel.missedExporting.collectAsStateWithLifecycle()
    val missedUploading by viewModel.missedUploading.collectAsStateWithLifecycle()
    val missedUploadError by viewModel.missedUploadError.collectAsStateWithLifecycle()
    val updateState by viewModel.updateState.collectAsStateWithLifecycle()
    val modelReady = modelInfo?.ready == true

    var selectedTabIndex by rememberSaveable { mutableIntStateOf(0) }
    val snackbarHostState = remember { SnackbarHostState() }
    val context = LocalContext.current

    // 回到前台（含从 Shizuku / 系统设置页返回）时刷新运行条件。
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) {
        viewModel.refreshSystemStatus()
    }

    // Shizuku 权限结果监听：进入组合时注册，离开时注销。请求码 1001 由 ViewModel 传入。
    DisposableEffect(viewModel) {
        val listener = Shizuku.OnRequestPermissionResultListener { requestCode, grantResult ->
            viewModel.onShizukuPermissionResult(requestCode, grantResult)
        }
        viewModel.addShizukuPermissionListener(listener)
        onDispose {
            viewModel.removeShizukuPermissionListener(listener)
        }
    }

    // 一次性操作结果 → Snackbar。
    LaunchedEffect(viewModel, snackbarHostState) {
        viewModel.messages.collect { message ->
            snackbarHostState.currentSnackbarData?.dismiss()
            snackbarHostState.showSnackbar(message = message, withDismissAction = true)
        }
    }

    // 导出分享（ACTION_SEND）请求 → Chooser；启动失败时回退到剪贴板。
    LaunchedEffect(viewModel, snackbarHostState, context) {
        viewModel.shareRequests.collect { request ->
            val shared = shareJsonl(context, request)
            val tip = if (shared) {
                "已准备分享 ${request.count} 条反馈记录，请选择要发送到的应用"
            } else {
                "没有可用的分享目标，已复制到剪贴板"
            }
            snackbarHostState.currentSnackbarData?.dismiss()
            snackbarHostState.showSnackbar(message = tip, withDismissAction = true)
        }
    }

    Scaffold(
        modifier = modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background,
        contentWindowInsets = WindowInsets.safeDrawing,
        snackbarHost = {
            SnackbarHost(hostState = snackbarHostState) { data ->
                Snackbar(
                    snackbarData = data,
                    shape = RoundedCornerShape(14.dp),
                    containerColor = MaterialTheme.colorScheme.inverseSurface,
                    contentColor = MaterialTheme.colorScheme.inverseOnSurface,
                    actionColor = MaterialTheme.colorScheme.inversePrimary,
                    dismissActionContentColor = MaterialTheme.colorScheme.inverseOnSurface,
                )
            }
        },
        bottomBar = {
            AppBottomBar(
                selectedIndex = selectedTabIndex,
                onSelect = { selectedTabIndex = it },
            )
        },
    ) { innerPadding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding),
        ) {
            when (AppTab.entries[selectedTabIndex.coerceIn(0, AppTab.entries.size - 1)]) {
                AppTab.HOME -> DashboardScreen(
                    dashboard = dashboard,
                    repairing = repairing,
                    onToggleProtection = viewModel::setProtectionEnabled,
                    onRefresh = viewModel::refreshSystemStatus,
                    onOpenShizuku = viewModel::openShizukuApp,
                    onRequestShizukuPermission = viewModel::requestShizukuPermission,
                    onOpenNotificationSettings = viewModel::openNotificationListenerSettings,
                    onOpenBatterySettings = viewModel::openBatteryOptimizationSettings,
                    onRepairAll = viewModel::repairAll,
                    onOpenBackgroundSettings = viewModel::openOemBackgroundSettings,
                    onWhitelistBattery = viewModel::whitelistBattery,
                    onReloadModel = viewModel::reloadModel,
                    onOpenHistory = { selectedTabIndex = AppTab.HISTORY.ordinal },
                    onOpenLab = { selectedTabIndex = AppTab.LAB.ordinal },
                )

                AppTab.HISTORY -> HistoryScreen(
                    history = history,
                    passed = passedNotifications,
                    missed = missedDocument,
                    settings = settings,
                    onFeedback = viewModel::submitFeedback,
                    onTrustSender = viewModel::trustSender,
                    onMarkMissed = viewModel::setMissed,
                    onExportMissed = viewModel::exportMissedDocument,
                    exportingMissed = missedExporting,
                    uploadingMissed = missedUploading,
                    missedUploadError = missedUploadError,
                    onUploadMissed = viewModel::uploadMissedDocument,
                    onDismissMissedUploadError = viewModel::clearMissedUploadError,
                    onExportFeedback = viewModel::exportFeedback,
                )

                AppTab.LAB -> LabScreen(
                    labState = labState,
                    modelInfo = modelInfo,
                    modelReady = modelReady,
                    threshold = settings.threshold,
                    onInputChange = viewModel::onLabInputChange,
                    onClassify = viewModel::classifyLab,
                    onReloadModel = viewModel::reloadModel,
                )

                AppTab.SETTINGS -> SettingsScreen(
                    settings = settings,
                    installedApps = installedApps,
                    appsLoading = appsLoading,
                    modelInfo = modelInfo,
                    modelReady = modelReady,
                    onThresholdChange = viewModel::setThreshold,
                    onResetThreshold = viewModel::resetThreshold,
                    onMonitorAllChange = viewModel::setMonitorAll,
                    onMonitoredAppToggle = viewModel::setMonitoredApp,
                    onWhitelistToggle = viewModel::setWhitelistedApp,
                    onDarkModeChange = viewModel::setDarkMode,
                    onReloadApps = viewModel::reloadInstalledApps,
                    onOpenNotificationSettings = viewModel::openAppNotificationSettings,
                    onOpenBackgroundSettings = viewModel::openOemBackgroundSettings,
                    onRequestIgnoreBatteryOptimization = viewModel::requestIgnoreBatteryOptimization,
                    onRemoveFromRecentsChange = viewModel::setRemoveFromRecentsOnLeave,
                    updateState = updateState,
                    onCheckUpdates = viewModel::checkForUpdates,
                    onDownloadClientUpdate = viewModel::downloadClientUpdate,
                    onInstallClientUpdate = {
                        viewModel.installClientUpdate()
                        Unit
                    },
                    onUpdateModel = viewModel::updateModel,
                )
            }
        }
    }
}

@Composable
private fun AppBottomBar(
    selectedIndex: Int,
    onSelect: (Int) -> Unit,
) {
    val colors = NavigationBarItemDefaults.colors(
        selectedIconColor = MaterialTheme.colorScheme.onPrimaryContainer,
        selectedTextColor = MaterialTheme.colorScheme.primary,
        indicatorColor = MaterialTheme.colorScheme.primaryContainer,
        unselectedIconColor = MaterialTheme.colorScheme.onSurfaceVariant,
        unselectedTextColor = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(MaterialTheme.colorScheme.surface),
    ) {
        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.7f))
        NavigationBar(
            containerColor = MaterialTheme.colorScheme.surface,
            tonalElevation = 0.dp,
            windowInsets = NavigationBarDefaults.windowInsets,
        ) {
            AppTab.entries.forEachIndexed { index, tab ->
                NavigationBarItem(
                    selected = selectedIndex == index,
                    onClick = { onSelect(index) },
                    icon = {
                        Icon(
                            imageVector = tab.icon,
                            contentDescription = null,
                        )
                    },
                    label = {
                        Text(
                            text = tab.label,
                            style = MaterialTheme.typography.labelMedium,
                            maxLines = 1,
                        )
                    },
                    alwaysShowLabel = true,
                    colors = colors,
                )
            }
        }
    }
}

/**
 * 通过 ACTION_SEND 调起系统分享面板发送 JSONL 文本。
 * @return true 表示分享面板已成功启动；false 表示无可用目标或启动失败（调用方提示剪贴板回退）。
 */
private fun shareJsonl(context: Context, request: ShareRequest): Boolean {
    val send = Intent(Intent.ACTION_SEND).apply {
        type = "text/plain"
        putExtra(Intent.EXTRA_SUBJECT, "ADeona 反馈数据")
        putExtra(Intent.EXTRA_TEXT, request.jsonl)
    }
    val chooser = Intent.createChooser(send, "分享反馈数据").apply {
        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
    val started = runCatching { context.startActivity(chooser) }.isSuccess
    if (!started) {
        val clipboard = context.getSystemService(ClipboardManager::class.java)
        runCatching {
            clipboard?.setPrimaryClip(ClipData.newPlainText("ADeona 反馈 JSONL", request.jsonl))
        }
    }
    return started
}
