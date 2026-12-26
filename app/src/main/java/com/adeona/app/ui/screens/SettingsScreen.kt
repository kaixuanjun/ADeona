package com.adeona.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Apps
import androidx.compose.material.icons.rounded.BatteryChargingFull
import androidx.compose.material.icons.rounded.BrightnessAuto
import androidx.compose.material.icons.rounded.CloudDownload
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.DarkMode
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.LightMode
import androidx.compose.material.icons.rounded.Memory
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.PrivacyTip
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.Storage
import androidx.compose.material.icons.rounded.SystemUpdate
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material.icons.rounded.Update
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.RadioButton
import androidx.compose.material3.RadioButtonDefaults
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.adeona.app.BuildConfig
import com.adeona.app.core.model.AppSettings
import com.adeona.app.core.model.ModelInfo
import com.adeona.app.core.system.OemBackgroundSettings
import com.adeona.app.core.update.UpdatePhase
import com.adeona.app.core.update.UpdateUiState
import com.adeona.app.ui.InstalledApp
import com.adeona.app.ui.components.AppCard
import com.adeona.app.ui.components.CardHeader
import com.adeona.app.ui.components.StatusPill
import com.adeona.app.ui.theme.LocalBrandColors
import com.adeona.app.ui.util.formatTimestamp
import java.util.Locale
import kotlin.math.abs

private const val THRESHOLD_MIN = 0.50f
private const val THRESHOLD_MAX = 0.95f
private const val THRESHOLD_DEFAULT = 0.75f

/**
 * 设置页：阈值、监控范围、应用白名单、深色模式、自动更新、隐私说明、关于。
 * 反馈导出已合并到「记录」页的训练记录文档卡片中。
 */
@Composable
fun SettingsScreen(
    settings: AppSettings,
    installedApps: List<InstalledApp>,
    appsLoading: Boolean,
    modelInfo: ModelInfo?,
    modelReady: Boolean,
    onThresholdChange: (Float) -> Unit,
    onResetThreshold: () -> Unit,
    onMonitorAllChange: (Boolean) -> Unit,
    onMonitoredAppToggle: (String, Boolean) -> Unit,
    onWhitelistToggle: (String, Boolean) -> Unit,
    onDarkModeChange: (Int) -> Unit,
    onReloadApps: () -> Unit,
    onOpenNotificationSettings: () -> Unit,
    onOpenBackgroundSettings: () -> Unit,
    onRequestIgnoreBatteryOptimization: () -> Unit,
    onRemoveFromRecentsChange: (Boolean) -> Unit,
    updateState: UpdateUiState,
    onCheckUpdates: () -> Unit,
    onDownloadClientUpdate: () -> Unit,
    onInstallClientUpdate: () -> Unit,
    onUpdateModel: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var monitorQuery by rememberSaveable { mutableStateOf("") }
    var whitelistQuery by rememberSaveable { mutableStateOf("") }
    val monitorApps = remember(installedApps, monitorQuery) { filterApps(installedApps, monitorQuery) }
    val whitelistApps = remember(installedApps, whitelistQuery) { filterApps(installedApps, whitelistQuery) }

    LazyColumn(
        modifier = modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        item(key = "header") {
            Column(modifier = Modifier.fillMaxWidth()) {
                Text(
                    text = "设置",
                    style = MaterialTheme.typography.headlineSmall,
                    color = MaterialTheme.colorScheme.onBackground,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    text = "判定阈值、监控范围、白名单与外观",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        item(key = "threshold") {
            ThresholdCard(
                threshold = settings.threshold,
                onThresholdChange = onThresholdChange,
                onResetThreshold = onResetThreshold,
            )
        }

        item(key = "monitor") {
            MonitorScopeCard(
                monitorAllApps = settings.monitorAllApps,
                monitoredPackages = settings.monitoredPackages,
                apps = monitorApps,
                totalApps = installedApps.size,
                appsLoading = appsLoading,
                query = monitorQuery,
                onQueryChange = { monitorQuery = it },
                onMonitorAllChange = onMonitorAllChange,
                onToggle = onMonitoredAppToggle,
                onReloadApps = onReloadApps,
            )
        }

        item(key = "whitelist") {
            WhitelistCard(
                whitelistedPackages = settings.whitelistedPackages,
                apps = whitelistApps,
                totalApps = installedApps.size,
                appsLoading = appsLoading,
                query = whitelistQuery,
                onQueryChange = { whitelistQuery = it },
                onToggle = onWhitelistToggle,
                onReloadApps = onReloadApps,
            )
        }

        item(key = "appearance") {
            AppearanceCard(
                darkMode = settings.darkMode,
                onDarkModeChange = onDarkModeChange,
            )
        }

        item(key = "update") {
            UpdateCard(
                state = updateState,
                onCheckUpdates = onCheckUpdates,
                onDownloadClientUpdate = onDownloadClientUpdate,
                onInstallClientUpdate = onInstallClientUpdate,
                onUpdateModel = onUpdateModel,
            )
        }

        item(key = "guard") {
            GuardCard(
                removeFromRecentsOnLeave = settings.removeFromRecentsOnLeave,
                onRemoveFromRecentsChange = onRemoveFromRecentsChange,
                onOpenNotificationSettings = onOpenNotificationSettings,
                onOpenBackgroundSettings = onOpenBackgroundSettings,
                onRequestIgnoreBatteryOptimization = onRequestIgnoreBatteryOptimization,
            )
        }

        item(key = "privacy") {
            PrivacyCard()
        }

        item(key = "about") {
            AboutCard(modelInfo = modelInfo, modelReady = modelReady)
        }
    }
}

private fun filterApps(apps: List<InstalledApp>, query: String): List<InstalledApp> {
    val q = query.trim()
    if (q.isEmpty()) return apps
    return apps.filter { app ->
        app.label.contains(q, ignoreCase = true) || app.packageName.contains(q, ignoreCase = true)
    }
}

// ---------------------------------------------------------------------------
// 阈值
// ---------------------------------------------------------------------------

@Composable
private fun ThresholdCard(
    threshold: Float,
    onThresholdChange: (Float) -> Unit,
    onResetThreshold: () -> Unit,
) {
    val value = threshold.coerceIn(THRESHOLD_MIN, THRESHOLD_MAX)
    AppCard {
        CardHeader(
            icon = Icons.Rounded.Tune,
            title = "判定阈值",
            subtitle = "广告概率达到或超过该值时拦截；越高越保守、越不易误拦",
        )
        Spacer(Modifier.height(14.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = "当前阈值",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.weight(1f),
            )
            Text(
                text = String.format(Locale.US, "%.2f", value),
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.primary,
            )
        }
        Slider(
            value = value,
            onValueChange = onThresholdChange,
            valueRange = THRESHOLD_MIN..THRESHOLD_MAX,
            steps = 44,
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 48.dp),
            colors = SliderDefaults.colors(
                thumbColor = MaterialTheme.colorScheme.primary,
                activeTrackColor = MaterialTheme.colorScheme.primary,
                inactiveTrackColor = MaterialTheme.colorScheme.primaryContainer,
                activeTickColor = MaterialTheme.colorScheme.onPrimary.copy(alpha = 0.65f),
                inactiveTickColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.45f),
            ),
        )
        Row(modifier = Modifier.fillMaxWidth()) {
            Text(
                text = "0.50 · 更积极拦截",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.weight(1f),
            )
            Text(
                text = "0.95 · 更保守",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.End,
                modifier = Modifier.weight(1f),
            )
        }
        Spacer(Modifier.height(10.dp))
        Text(
            text = "阈值越高越保守，越不容易误拦正常消息，但可能放过更多广告；阈值越低拦截越积极，误拦风险也会上升。默认值 0.75。",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (abs(value - THRESHOLD_DEFAULT) > 0.001f) {
            TextButton(
                onClick = onResetThreshold,
                modifier = Modifier
                    .align(Alignment.End)
                    .heightIn(min = 48.dp),
            ) {
                Text(text = "恢复默认 0.75", style = MaterialTheme.typography.labelLarge)
            }
        }
    }
}

// ---------------------------------------------------------------------------
// 监控范围
// ---------------------------------------------------------------------------

@Composable
private fun MonitorScopeCard(
    monitorAllApps: Boolean,
    monitoredPackages: Set<String>,
    apps: List<InstalledApp>,
    totalApps: Int,
    appsLoading: Boolean,
    query: String,
    onQueryChange: (String) -> Unit,
    onMonitorAllChange: (Boolean) -> Unit,
    onToggle: (String, Boolean) -> Unit,
    onReloadApps: () -> Unit,
) {
    val brand = LocalBrandColors.current
    AppCard {
        CardHeader(
            icon = Icons.Rounded.Apps,
            title = "监控范围",
            subtitle = "选择哪些应用的通知参与广告判断",
        )
        Spacer(Modifier.height(10.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "监控全部应用",
                    style = MaterialTheme.typography.titleSmall,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    text = if (monitorAllApps) "分析所有应用的通知（推荐）" else "仅分析下方勾选的应用",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Spacer(Modifier.width(12.dp))
            Switch(
                checked = monitorAllApps,
                onCheckedChange = onMonitorAllChange,
                modifier = Modifier
                    .heightIn(min = 48.dp)
                    .semantics { contentDescription = "监控全部应用开关" },
            )
        }

        if (!monitorAllApps) {
            Spacer(Modifier.height(10.dp))
            Surface(
                color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.7f),
                shape = RoundedCornerShape(12.dp),
            ) {
                Text(
                    text = "已选 ${monitoredPackages.size} 个应用 · 白名单内的应用始终不会被拦截。",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 12.dp, vertical = 8.dp),
                )
            }
            if (monitoredPackages.isEmpty()) {
                Spacer(Modifier.height(6.dp))
                Text(
                    text = "尚未选择任何应用，当前不会有通知被分析。",
                    style = MaterialTheme.typography.bodySmall,
                    color = brand.warning,
                )
            }
            Spacer(Modifier.height(10.dp))
            AppSearchField(
                value = query,
                onValueChange = onQueryChange,
                placeholder = "搜索应用名称或包名",
                description = "搜索要监控的应用",
            )
            Spacer(Modifier.height(8.dp))
            AppPickerContent(
                apps = apps,
                totalApps = totalApps,
                appsLoading = appsLoading,
                selected = monitoredPackages,
                onToggle = onToggle,
                onReloadApps = onReloadApps,
                emptyFilteredText = "没有匹配「${query.trim()}」的应用",
            )
        }
    }
}

// ---------------------------------------------------------------------------
// 应用白名单
// ---------------------------------------------------------------------------

@Composable
private fun WhitelistCard(
    whitelistedPackages: Set<String>,
    apps: List<InstalledApp>,
    totalApps: Int,
    appsLoading: Boolean,
    query: String,
    onQueryChange: (String) -> Unit,
    onToggle: (String, Boolean) -> Unit,
    onReloadApps: () -> Unit,
) {
    AppCard {
        CardHeader(
            icon = Icons.Rounded.Shield,
            title = "应用白名单",
            subtitle = "白名单内的应用通知永远不会被拦截 · 已选 ${whitelistedPackages.size} 个",
        )
        Spacer(Modifier.height(10.dp))
        AppSearchField(
            value = query,
            onValueChange = onQueryChange,
            placeholder = "搜索应用名称或包名",
            description = "搜索要加入白名单的应用",
        )
        Spacer(Modifier.height(8.dp))
        AppPickerContent(
            apps = apps,
            totalApps = totalApps,
            appsLoading = appsLoading,
            selected = whitelistedPackages,
            onToggle = onToggle,
            onReloadApps = onReloadApps,
            emptyFilteredText = "没有匹配「${query.trim()}」的应用",
        )
    }
}

@Composable
private fun AppSearchField(
    value: String,
    onValueChange: (String) -> Unit,
    placeholder: String,
    description: String,
) {
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = Modifier
            .fillMaxWidth()
            .semantics { contentDescription = description },
        placeholder = { Text(text = placeholder, style = MaterialTheme.typography.bodyMedium) },
        leadingIcon = {
            Icon(
                imageVector = Icons.Rounded.Search,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        },
        singleLine = true,
        shape = RoundedCornerShape(14.dp),
        textStyle = MaterialTheme.typography.bodyMedium,
        colors = OutlinedTextFieldDefaults.colors(
            focusedBorderColor = MaterialTheme.colorScheme.primary,
            unfocusedBorderColor = MaterialTheme.colorScheme.outline.copy(alpha = 0.7f),
            focusedContainerColor = MaterialTheme.colorScheme.surface,
            unfocusedContainerColor = MaterialTheme.colorScheme.surface,
            cursorColor = MaterialTheme.colorScheme.primary,
        ),
    )
}

@Composable
private fun AppPickerContent(
    apps: List<InstalledApp>,
    totalApps: Int,
    appsLoading: Boolean,
    selected: Set<String>,
    onToggle: (String, Boolean) -> Unit,
    onReloadApps: () -> Unit,
    emptyFilteredText: String,
) {
    when {
        appsLoading -> Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            CircularProgressIndicator(
                modifier = Modifier.size(18.dp),
                strokeWidth = 2.dp,
            )
            Spacer(Modifier.width(10.dp))
            Text(
                text = "正在读取已安装应用…",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        totalApps == 0 -> Column(modifier = Modifier.fillMaxWidth()) {
            Text(
                text = "未读取到带启动器入口的应用，可重新读取一次。",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(vertical = 8.dp),
            )
            TextButton(
                onClick = onReloadApps,
                modifier = Modifier.heightIn(min = 48.dp),
            ) {
                Icon(
                    imageVector = Icons.Rounded.Refresh,
                    contentDescription = null,
                    modifier = Modifier.size(18.dp),
                )
                Spacer(Modifier.width(6.dp))
                Text(text = "重新读取应用", style = MaterialTheme.typography.labelLarge)
            }
        }

        apps.isEmpty() -> Text(
            text = emptyFilteredText,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(vertical = 12.dp),
        )

        else -> LazyColumn(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(max = 320.dp),
            verticalArrangement = Arrangement.spacedBy(2.dp),
        ) {
            items(items = apps, key = { it.packageName }) { app ->
                AppPickerRow(
                    app = app,
                    checked = app.packageName in selected,
                    onCheckedChange = { onToggle(app.packageName, it) },
                )
            }
        }
    }
}

@Composable
private fun AppPickerRow(
    app: InstalledApp,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 52.dp)
            .clip(RoundedCornerShape(12.dp))
            .toggleable(
                value = checked,
                role = Role.Checkbox,
                onValueChange = onCheckedChange,
            )
            .padding(horizontal = 4.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Checkbox(
            checked = checked,
            onCheckedChange = null,
            colors = CheckboxDefaults.colors(
                checkedColor = MaterialTheme.colorScheme.primary,
                uncheckedColor = MaterialTheme.colorScheme.outline,
                checkmarkColor = MaterialTheme.colorScheme.onPrimary,
            ),
        )
        Spacer(Modifier.width(8.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = app.label,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
                text = app.packageName,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

// ---------------------------------------------------------------------------
// 常驻状态与后台
// ---------------------------------------------------------------------------

@Composable
private fun GuardCard(
    removeFromRecentsOnLeave: Boolean,
    onRemoveFromRecentsChange: (Boolean) -> Unit,
    onOpenNotificationSettings: () -> Unit,
    onOpenBackgroundSettings: () -> Unit,
    onRequestIgnoreBatteryOptimization: () -> Unit,
) {
    AppCard {
        CardHeader(
            icon = Icons.Rounded.NotificationsActive,
            title = "常驻状态与后台",
            subtitle = if (removeFromRecentsOnLeave) {
                "状态栏可见 · 多任务卡片已隐藏"
            } else {
                "状态栏可见 · 保留最近任务卡片（可锁定防清理）"
            },
        )
        Spacer(Modifier.height(10.dp))
        Text(
            text = "保护开启时，状态栏会持续显示「ADeona 常驻防护运行中」，并实时展示通知监听、AI 模型与 Shizuku 的就绪状态；通知上可以直接暂停保护。",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(6.dp))
        Text(
            text = "常驻前台服务会提高进程存活优先级，但部分手机的一键清理仍会同时结束未锁定的后台应用和最近任务。建议保留最近任务卡片，并在系统多任务界面把 ADeona 锁定；同时允许自启动、将电池/后台设为「无限制」。",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(6.dp))
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .toggleable(
                    value = removeFromRecentsOnLeave,
                    role = Role.Switch,
                    onValueChange = onRemoveFromRecentsChange,
                )
                .padding(vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "隐藏多任务卡片（先上锁，再开启）",
                    style = MaterialTheme.typography.bodyMedium,
                )
                Text(
                    text = if (removeFromRecentsOnLeave) {
                        "已开启：离开应用后卡片会从最近任务隐藏，防护继续运行。下次要重新锁定时，先关闭本开关，锁好后再开启。"
                    } else {
                        "先在多任务界面把 ADeona 锁定，再回来打开本开关；离开应用即隐藏卡片，防护继续运行。"
                    },
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Spacer(Modifier.width(8.dp))
            Switch(
                checked = removeFromRecentsOnLeave,
                onCheckedChange = null,
            )
        }
        Spacer(Modifier.height(6.dp))
        Text(
            text = "${OemBackgroundSettings.vendorLabel()}后台保活设置：${OemBackgroundSettings.guide()}",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(4.dp))
        Column(modifier = Modifier.align(Alignment.End)) {
            TextButton(
                onClick = onOpenBackgroundSettings,
                modifier = Modifier.heightIn(min = 48.dp),
                contentPadding = PaddingValues(horizontal = 12.dp),
            ) {
                Icon(
                    imageVector = Icons.Rounded.Shield,
                    contentDescription = null,
                    modifier = Modifier.size(18.dp),
                )
                Spacer(Modifier.width(6.dp))
                Text(text = "打开后台保活设置", style = MaterialTheme.typography.labelLarge)
            }
            TextButton(
                onClick = onRequestIgnoreBatteryOptimization,
                modifier = Modifier.heightIn(min = 48.dp),
                contentPadding = PaddingValues(horizontal = 12.dp),
            ) {
                Icon(
                    imageVector = Icons.Rounded.BatteryChargingFull,
                    contentDescription = null,
                    modifier = Modifier.size(18.dp),
                )
                Spacer(Modifier.width(6.dp))
                Text(text = "忽略电池优化", style = MaterialTheme.typography.labelLarge)
            }
            TextButton(
                onClick = onOpenNotificationSettings,
                modifier = Modifier.heightIn(min = 48.dp),
                contentPadding = PaddingValues(horizontal = 12.dp),
            ) {
                Icon(
                    imageVector = Icons.Rounded.NotificationsActive,
                    contentDescription = null,
                    modifier = Modifier.size(18.dp),
                )
                Spacer(Modifier.width(6.dp))
                Text(text = "打开通知设置", style = MaterialTheme.typography.labelLarge)
            }
        }
    }
}

// ---------------------------------------------------------------------------
// 深色模式
// ---------------------------------------------------------------------------

@Composable
private fun AppearanceCard(
    darkMode: Int,
    onDarkModeChange: (Int) -> Unit,
) {
    AppCard {
        CardHeader(
            icon = Icons.Rounded.DarkMode,
            title = "深色模式",
            subtitle = "跟随系统，或固定为浅色 / 深色",
        )
        Spacer(Modifier.height(6.dp))
        DarkModeOption(
            label = "跟随系统",
            description = "随系统的深色模式自动切换",
            icon = Icons.Rounded.BrightnessAuto,
            selected = darkMode == 0,
            onClick = { onDarkModeChange(0) },
        )
        DarkModeOption(
            label = "浅色",
            description = "始终使用浅色主题",
            icon = Icons.Rounded.LightMode,
            selected = darkMode == 1,
            onClick = { onDarkModeChange(1) },
        )
        DarkModeOption(
            label = "深色",
            description = "始终使用深色主题，适合夜间",
            icon = Icons.Rounded.DarkMode,
            selected = darkMode == 2,
            onClick = { onDarkModeChange(2) },
        )
    }
}

@Composable
private fun DarkModeOption(
    label: String,
    description: String,
    icon: ImageVector,
    selected: Boolean,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 56.dp)
            .clip(RoundedCornerShape(14.dp))
            .selectable(
                selected = selected,
                role = Role.RadioButton,
                onClick = onClick,
            )
            .padding(horizontal = 4.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(
            selected = selected,
            onClick = null,
            colors = RadioButtonDefaults.colors(
                selectedColor = MaterialTheme.colorScheme.primary,
                unselectedColor = MaterialTheme.colorScheme.outline,
            ),
        )
        Spacer(Modifier.width(6.dp))
        Icon(
            imageVector = icon,
            contentDescription = null,
            tint = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.size(20.dp),
        )
        Spacer(Modifier.width(10.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = label,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
                text = description,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

// ---------------------------------------------------------------------------
// 自动更新（客户端 APK + 离线模型）
// ---------------------------------------------------------------------------

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun UpdateCard(
    state: UpdateUiState,
    onCheckUpdates: () -> Unit,
    onDownloadClientUpdate: () -> Unit,
    onInstallClientUpdate: () -> Unit,
    onUpdateModel: () -> Unit,
) {
    val clientPhase = state.clientPhase
    val modelPhase = state.modelPhase
    val downloadingClient = clientPhase == UpdatePhase.DOWNLOADING
    val busyModel = modelPhase == UpdatePhase.DOWNLOADING || modelPhase == UpdatePhase.APPLYING
    val checkingModel = state.checking && modelPhase == UpdatePhase.IDLE

    val checkEnabled = !state.checking && !downloadingClient && !busyModel &&
        clientPhase != UpdatePhase.CHECKING && clientPhase != UpdatePhase.INSTALLING &&
        modelPhase != UpdatePhase.CHECKING
    val showDownload = state.client != null && (
        clientPhase == UpdatePhase.AVAILABLE ||
            clientPhase == UpdatePhase.FAILED ||
            downloadingClient
        )
    val canDownload = state.client != null && !downloadingClient &&
        (clientPhase == UpdatePhase.AVAILABLE || clientPhase == UpdatePhase.FAILED)
    val showInstall = clientPhase == UpdatePhase.READY_TO_INSTALL || clientPhase == UpdatePhase.INSTALLING
    val canInstall = clientPhase == UpdatePhase.READY_TO_INSTALL ||
        clientPhase == UpdatePhase.INSTALLING

    val currentModel = state.modelVersion?.takeIf { it.isNotBlank() }
    val latestModel = state.latestModelVersion?.takeIf { it.isNotBlank() }
    val canUpdateModel = latestModel != null && latestModel != currentModel &&
        !busyModel && modelPhase != UpdatePhase.CHECKING

    AppCard {
        CardHeader(
            icon = Icons.Rounded.SystemUpdate,
            title = "自动更新",
            subtitle = "自动检查每 12 小时一次；模型自动下载并校验安装；客户端下载完成后通知你手动确认安装；更新检查只下载版本信息与模型，不会上传任何用户数据",
        )
        Spacer(Modifier.height(12.dp))

        UpdateStreamRow(
            label = "客户端",
            current = "当前 ${state.currentVersionName}",
            latest = state.client?.let { client ->
                val size = if (client.sizeBytes > 0) " · ${formatUpdateSize(client.sizeBytes)}" else ""
                "最新 ${client.versionName}$size"
            } ?: "最新版本未获取",
            phaseText = when {
                state.checking && clientPhase == UpdatePhase.IDLE -> "检查中…"
                downloadingClient -> "下载中 ${state.clientProgress}%"
                else -> updatePhaseText(clientPhase)
            },
            phaseContainer = updatePhaseContainer(clientPhase, state.checking),
            phaseContent = updatePhaseContent(clientPhase, state.checking),
        )
        Spacer(Modifier.height(10.dp))
        UpdateStreamRow(
            label = "离线模型",
            current = "当前 ${currentModel ?: "未就绪"}",
            latest = latestModel?.let { "最新 $it" } ?: "最新版本未获取",
            phaseText = when {
                checkingModel -> "检查中…"
                modelPhase == UpdatePhase.DOWNLOADING -> "下载中 ${state.modelProgress}%"
                modelPhase == UpdatePhase.APPLYING -> "校验并应用中…"
                else -> updatePhaseText(modelPhase)
            },
            phaseContainer = updatePhaseContainer(modelPhase, checkingModel),
            phaseContent = updatePhaseContent(modelPhase, checkingModel),
        )

        if (downloadingClient) {
            Spacer(Modifier.height(10.dp))
            LinearProgressIndicator(
                progress = { (state.clientProgress / 100f).coerceIn(0f, 1f) },
                modifier = Modifier.fillMaxWidth(),
                color = MaterialTheme.colorScheme.primary,
                trackColor = MaterialTheme.colorScheme.surfaceVariant,
            )
        }
        if (busyModel) {
            Spacer(Modifier.height(10.dp))
            LinearProgressIndicator(
                progress = { (state.modelProgress / 100f).coerceIn(0f, 1f) },
                modifier = Modifier.fillMaxWidth(),
                color = MaterialTheme.colorScheme.secondary,
                trackColor = MaterialTheme.colorScheme.surfaceVariant,
            )
        }
        if (clientPhase == UpdatePhase.INSTALLING) {
            Spacer(Modifier.height(10.dp))
            Text(
                text = "已拉起系统安装器，请在系统界面确认安装；返回后再次点击「安装更新」即可重新打开。",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        val errors = listOfNotNull(
            state.clientError?.takeIf { it.isNotBlank() },
            state.modelError?.takeIf { it.isNotBlank() },
        ).distinct()
        errors.forEach { error ->
            Spacer(Modifier.height(8.dp))
            Text(
                text = error,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.error,
            )
        }
        val info = state.message?.takeIf { it.isNotBlank() }?.takeIf { it !in errors }
        if (info != null) {
            Spacer(Modifier.height(8.dp))
            Text(
                text = info,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        if (state.lastCheckedAt > 0 && errors.isEmpty() && info == null) {
            Spacer(Modifier.height(8.dp))
            Text(
                text = "上次检查：${formatTimestamp(state.lastCheckedAt)}",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        Spacer(Modifier.height(12.dp))
        FlowRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Button(
                onClick = onCheckUpdates,
                enabled = checkEnabled,
                modifier = Modifier.heightIn(min = 48.dp),
                shape = RoundedCornerShape(14.dp),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
            ) {
                if (state.checking) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(16.dp),
                        strokeWidth = 2.dp,
                        color = MaterialTheme.colorScheme.onPrimary,
                    )
                } else {
                    Icon(
                        imageVector = Icons.Rounded.Refresh,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                    )
                }
                Spacer(Modifier.width(6.dp))
                Text(text = if (state.checking) "检查中…" else "检查更新", style = MaterialTheme.typography.labelLarge)
            }
            if (showDownload) {
                OutlinedButton(
                    onClick = onDownloadClientUpdate,
                    enabled = canDownload,
                    modifier = Modifier.heightIn(min = 48.dp),
                    shape = RoundedCornerShape(14.dp),
                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
                ) {
                    if (downloadingClient) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(16.dp),
                            strokeWidth = 2.dp,
                            color = MaterialTheme.colorScheme.primary,
                        )
                    } else {
                        Icon(
                            imageVector = Icons.Rounded.CloudDownload,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                    }
                    Spacer(Modifier.width(6.dp))
                    Text(
                        text = if (downloadingClient) "下载中…" else "下载更新",
                        style = MaterialTheme.typography.labelLarge,
                    )
                }
            }
            if (showInstall) {
                OutlinedButton(
                    onClick = onInstallClientUpdate,
                    enabled = canInstall,
                    modifier = Modifier.heightIn(min = 48.dp),
                    shape = RoundedCornerShape(14.dp),
                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
                ) {
                    Icon(
                        imageVector = Icons.Rounded.SystemUpdate,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(text = "安装更新", style = MaterialTheme.typography.labelLarge)
                }
            }
            OutlinedButton(
                onClick = onUpdateModel,
                enabled = canUpdateModel,
                modifier = Modifier.heightIn(min = 48.dp),
                shape = RoundedCornerShape(14.dp),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
            ) {
                if (busyModel) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(16.dp),
                        strokeWidth = 2.dp,
                        color = MaterialTheme.colorScheme.primary,
                    )
                } else {
                    Icon(
                        imageVector = Icons.Rounded.Update,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                    )
                }
                Spacer(Modifier.width(6.dp))
                Text(
                    text = when {
                        modelPhase == UpdatePhase.DOWNLOADING -> "下载中…"
                        modelPhase == UpdatePhase.APPLYING -> "应用中…"
                        else -> "更新模型"
                    },
                    style = MaterialTheme.typography.labelLarge,
                )
            }
        }
    }
}

@Composable
private fun UpdateStreamRow(
    label: String,
    current: String,
    latest: String,
    phaseText: String,
    phaseContainer: Color,
    phaseContent: Color,
) {
    Column(modifier = Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = label,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.weight(1f),
            )
            StatusPill(
                text = phaseText,
                container = phaseContainer,
                content = phaseContent,
            )
        }
        Spacer(Modifier.height(2.dp))
        Text(
            text = "$current · $latest",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

private fun updatePhaseText(phase: UpdatePhase): String = when (phase) {
    UpdatePhase.IDLE -> "未检查"
    UpdatePhase.CHECKING -> "检查中…"
    UpdatePhase.UP_TO_DATE -> "已是最新"
    UpdatePhase.AVAILABLE -> "有新版本"
    UpdatePhase.DOWNLOADING -> "下载中…"
    UpdatePhase.READY_TO_INSTALL -> "待安装"
    UpdatePhase.INSTALLING -> "等待系统安装"
    UpdatePhase.APPLYING -> "应用中…"
    UpdatePhase.FAILED -> "失败"
}

@Composable
private fun updatePhaseContainer(phase: UpdatePhase, checking: Boolean): Color {
    val scheme = MaterialTheme.colorScheme
    return when {
        checking || phase == UpdatePhase.CHECKING -> scheme.primaryContainer
        phase == UpdatePhase.FAILED -> scheme.errorContainer
        phase == UpdatePhase.AVAILABLE || phase == UpdatePhase.READY_TO_INSTALL -> scheme.secondaryContainer
        phase == UpdatePhase.DOWNLOADING || phase == UpdatePhase.APPLYING || phase == UpdatePhase.INSTALLING -> scheme.primaryContainer
        else -> scheme.surfaceVariant
    }
}

@Composable
private fun updatePhaseContent(phase: UpdatePhase, checking: Boolean): Color {
    val scheme = MaterialTheme.colorScheme
    return when {
        checking || phase == UpdatePhase.CHECKING -> scheme.onPrimaryContainer
        phase == UpdatePhase.FAILED -> scheme.onErrorContainer
        phase == UpdatePhase.AVAILABLE || phase == UpdatePhase.READY_TO_INSTALL -> scheme.onSecondaryContainer
        phase == UpdatePhase.DOWNLOADING || phase == UpdatePhase.APPLYING || phase == UpdatePhase.INSTALLING -> scheme.onPrimaryContainer
        else -> scheme.onSurfaceVariant
    }
}

private fun formatUpdateSize(bytes: Long): String {
    if (bytes <= 0L) return "—"
    val mb = bytes / (1024.0 * 1024.0)
    return if (mb >= 1.0) {
        String.format(Locale.US, "%.1f MB", mb)
    } else {
        String.format(Locale.US, "%.0f KB", bytes / 1024.0)
    }
}

// ---------------------------------------------------------------------------
// 隐私说明
// ---------------------------------------------------------------------------

@Composable
private fun PrivacyCard() {
    AppCard {
        CardHeader(
            icon = Icons.Rounded.PrivacyTip,
            title = "隐私说明",
            subtitle = "通知文本只在本机推理；联网仅用于你主动触发的更新与反馈",
        )
        Spacer(Modifier.height(8.dp))
        PrivacyRow(
            icon = Icons.Rounded.CloudOff,
            title = "通知内容与反馈不会自动上传",
            description = "网络仅在你主动点击「检查更新 / 下载更新 / 更新模型」，或在二次确认弹窗中点击「同意并上传」后使用；前者只访问更新服务获取版本与安装包，后者只上传已标记为漏拦、误拦或准确的消息，未标记的消息不会上传，软件也绝不会自动上传。",
        )
        PrivacyRow(
            icon = Icons.Rounded.Memory,
            title = "文本仅在本机推理",
            description = "通知标题与正文只在本机 ONNX 模型中完成广告判断，不联网、不经过云端。",
        )
        PrivacyRow(
            icon = Icons.Rounded.Storage,
            title = "历史仅保存在本地 SQLite",
            description = "拦截记录与反馈保存在设备本地数据库，可随时在「记录」页清空。",
        )
        PrivacyRow(
            icon = Icons.Rounded.Description,
            title = "放行通知与训练记录文档仅在本机留存",
            description = "为便于复查，AI 放行的通知最多在本机保留最近 200 条；在「未拦截」标记漏拦、在「已拦截」标记准确 / 误拦的消息写入本机待导出文档，手动导出删除或一键反馈成功后才清空；软件不会自动上传。",
        )
    }
}

@Composable
private fun PrivacyRow(
    icon: ImageVector,
    title: String,
    description: String,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 8.dp),
        verticalAlignment = Alignment.Top,
    ) {
        Box(
            modifier = Modifier
                .size(32.dp)
                .clip(RoundedCornerShape(10.dp))
                .background(MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.7f)),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(18.dp),
            )
        }
        Spacer(Modifier.width(10.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Spacer(Modifier.height(2.dp))
            Text(
                text = description,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

// ---------------------------------------------------------------------------
// 关于 / 版本
// ---------------------------------------------------------------------------

@Composable
private fun AboutCard(
    modelInfo: ModelInfo?,
    modelReady: Boolean,
) {
    val brand = LocalBrandColors.current
    AppCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                modifier = Modifier
                    .size(46.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(Brush.linearGradient(listOf(brand.heroStart, brand.heroEnd))),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.Shield,
                    contentDescription = null,
                    tint = Color.White,
                    modifier = Modifier.size(24.dp),
                )
            }
            Spacer(Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "ADeona",
                    style = MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    text = "版本 ${BuildConfig.VERSION_NAME}（Build ${BuildConfig.VERSION_CODE}）",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        Spacer(Modifier.height(12.dp))
        Text(
            text = "纯端侧离线广告通知过滤器：AI 识别广告营销通知并自动拦截，正常消息完全放行。无需 root，可配合 Shizuku 完成一键授权。",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (modelInfo != null) {
            Spacer(Modifier.height(8.dp))
            val suffix = if (modelReady || modelInfo.ready) "" else " · 未就绪"
            Text(
                text = "端侧模型：${modelInfo.name} ${modelInfo.version}$suffix",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}
