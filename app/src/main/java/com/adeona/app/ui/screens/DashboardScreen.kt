package com.adeona.app.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.BatteryChargingFull
import androidx.compose.material.icons.rounded.Build
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.Error
import androidx.compose.material.icons.rounded.History
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.NotificationsOff
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Science
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.SmartToy
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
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
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.adeona.app.core.model.DashboardState
import com.adeona.app.core.model.HistoryItem
import com.adeona.app.ui.components.AppCard
import com.adeona.app.ui.components.AppInitialBadge
import com.adeona.app.ui.components.CardHeader
import com.adeona.app.ui.components.EmptyState
import com.adeona.app.ui.components.ProbabilityBadge
import com.adeona.app.ui.components.StatusPill
import com.adeona.app.ui.theme.LocalBrandColors
import com.adeona.app.ui.util.formatTimestamp

/**
 * 首页：品牌与保护总开关、主状态卡、运行条件（Shizuku / 通知使用权 / AI 模型 / 电池优化）、
 * 最近拦截列表与快捷入口。只消费 DashboardState，不直接访问数据库。
 */
@Composable
fun DashboardScreen(
    dashboard: DashboardState,
    repairing: Boolean,
    onToggleProtection: (Boolean) -> Unit,
    onRefresh: () -> Unit,
    onOpenShizuku: () -> Unit,
    onRequestShizukuPermission: () -> Unit,
    onOpenNotificationSettings: () -> Unit,
    onOpenBatterySettings: () -> Unit,
    onRepairAll: () -> Unit,
    onOpenBackgroundSettings: () -> Unit,
    onWhitelistBattery: () -> Unit,
    onReloadModel: () -> Unit,
    onOpenHistory: () -> Unit,
    onOpenLab: () -> Unit,
    modifier: Modifier = Modifier,
) {
    LazyColumn(
        modifier = modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        item(key = "header") {
            DashboardHeader(onRefresh = onRefresh)
        }
        item(key = "hero") {
            ProtectionHeroCard(
                dashboard = dashboard,
                onToggleProtection = onToggleProtection,
            )
        }
        item(key = "conditions") {
            ConditionsCard(
                dashboard = dashboard,
                repairing = repairing,
                onOpenShizuku = onOpenShizuku,
                onRequestShizukuPermission = onRequestShizukuPermission,
                onOpenNotificationSettings = onOpenNotificationSettings,
                onOpenBatterySettings = onOpenBatterySettings,
                onRepairAll = onRepairAll,
                onOpenBackgroundSettings = onOpenBackgroundSettings,
                onWhitelistBattery = onWhitelistBattery,
                onReloadModel = onReloadModel,
                onRefresh = onRefresh,
            )
        }
        item(key = "recent") {
            RecentBlocksCard(
                recent = dashboard.recent,
                onOpenHistory = onOpenHistory,
            )
        }
        item(key = "shortcuts") {
            QuickEntries(onOpenHistory = onOpenHistory, onOpenLab = onOpenLab)
        }
    }
}

@Composable
private fun DashboardHeader(onRefresh: () -> Unit) {
    val brand = LocalBrandColors.current
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            modifier = Modifier
                .size(44.dp)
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
        Column(
            modifier = Modifier
                .weight(1f)
                .padding(start = 12.dp),
        ) {
            Text(
                text = "ADeona",
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onBackground,
            )
            Text(
                text = "端侧 AI 广告通知过滤器",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        IconButton(onClick = onRefresh) {
            Icon(
                imageVector = Icons.Rounded.Refresh,
                contentDescription = "刷新运行状态",
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun ProtectionHeroCard(
    dashboard: DashboardState,
    onToggleProtection: (Boolean) -> Unit,
) {
    val brand = LocalBrandColors.current
    val enabled = dashboard.protectionEnabled
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(28.dp))
            .background(Brush.linearGradient(listOf(brand.heroStart, brand.heroMid, brand.heroEnd))),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(20.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "保护状态",
                        style = MaterialTheme.typography.labelMedium,
                        color = brand.onHeroMuted,
                    )
                    Spacer(Modifier.height(4.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(
                            modifier = Modifier
                                .size(9.dp)
                                .clip(CircleShape)
                                .background(if (enabled) Color(0xFF86EFAC) else Color(0xFFFCD34D)),
                        )
                        Spacer(Modifier.width(8.dp))
                        Text(
                            text = if (enabled) "保护中" else "已暂停",
                            style = MaterialTheme.typography.headlineSmall,
                            fontWeight = FontWeight.Bold,
                            color = brand.onHero,
                        )
                    }
                }
                Switch(
                    checked = enabled,
                    onCheckedChange = onToggleProtection,
                    modifier = Modifier
                        .heightIn(min = 48.dp)
                        .semantics { contentDescription = "保护总开关" },
                    colors = SwitchDefaults.colors(
                        checkedThumbColor = brand.heroStart,
                        checkedTrackColor = Color.White,
                        checkedBorderColor = Color.White,
                        uncheckedThumbColor = Color.White,
                        uncheckedTrackColor = Color.White.copy(alpha = 0.18f),
                        uncheckedBorderColor = Color.White.copy(alpha = 0.7f),
                    ),
                )
            }
            Spacer(Modifier.height(6.dp))
            Text(
                text = if (enabled) {
                    "通知过滤已开启，AI 识别为广告营销的通知会被自动拦截。"
                } else {
                    "保护已暂停，所有通知都会正常显示，不会进行拦截。"
                },
                style = MaterialTheme.typography.bodyMedium,
                color = brand.onHeroMuted,
            )
            Spacer(Modifier.height(18.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                HeroStat(
                    label = "今日拦截",
                    value = dashboard.stats.todayBlocked.toString(),
                    modifier = Modifier.weight(1f),
                )
                HeroStat(
                    label = "今日扫描",
                    value = dashboard.stats.todayScanned.toString(),
                    modifier = Modifier.weight(1f),
                )
            }
            Spacer(Modifier.height(12.dp))
            Text(
                text = "累计拦截 ${dashboard.stats.totalBlocked} 条 · 累计扫描 ${dashboard.stats.totalScanned} 条 · 已反馈 ${dashboard.stats.feedbackCount} 条",
                style = MaterialTheme.typography.labelMedium,
                color = brand.onHeroMuted,
            )
        }
    }
}

@Composable
private fun HeroStat(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(18.dp))
            .background(Color.White.copy(alpha = 0.10f))
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = Color.White,
        )
        Spacer(Modifier.height(2.dp))
        Text(
            text = value,
            style = MaterialTheme.typography.headlineMedium,
            fontWeight = FontWeight.Bold,
            color = Color.White,
        )
    }
}

@Composable
private fun ConditionsCard(
    dashboard: DashboardState,
    repairing: Boolean,
    onOpenShizuku: () -> Unit,
    onRequestShizukuPermission: () -> Unit,
    onOpenNotificationSettings: () -> Unit,
    onOpenBatterySettings: () -> Unit,
    onRepairAll: () -> Unit,
    onOpenBackgroundSettings: () -> Unit,
    onWhitelistBattery: () -> Unit,
    onReloadModel: () -> Unit,
    onRefresh: () -> Unit,
) {
    val brand = LocalBrandColors.current
    AppCard {
        CardHeader(
            icon = Icons.Rounded.Tune,
            title = "运行条件",
            subtitle = "以下条件就绪后，拦截才能稳定生效",
        )
        Spacer(Modifier.height(6.dp))

        // ---- Shizuku ----
        val sz = dashboard.shizuku
        val shizukuReady = sz.installed && sz.running && sz.permission
        val shizukuStatus = when {
            !sz.installed -> "未安装"
            !sz.running -> "未运行"
            !sz.permission -> "未授权"
            else -> "已就绪"
        }
        val uidText = if (sz.uid > 0) "UID ${sz.uid}" else "UID —"
        val shizukuDesc = when {
            !sz.installed -> "未检测到 Shizuku。安装并启动 Shizuku 后，可一键完成通知权限、通知使用权、电池白名单等授权，并在保护运行期间定时自愈。"
            !sz.running -> "Shizuku 服务未运行。请打开 Shizuku 应用，通过无线调试或 ADB 启动服务。"
            !sz.permission -> "Shizuku 正在运行（$uidText），还需要授予 ADeona 访问权限。"
            else -> "Shizuku 运行中（$uidText），已获得授权，可用于一键修复。"
        }
        val shizukuActionLabel: String
        val shizukuAction: () -> Unit
        when {
            !sz.installed || !sz.running -> {
                shizukuActionLabel = "启动 Shizuku"
                shizukuAction = onOpenShizuku
            }
            !sz.permission -> {
                shizukuActionLabel = "授予权限"
                shizukuAction = onRequestShizukuPermission
            }
            else -> {
                shizukuActionLabel = "打开 Shizuku"
                shizukuAction = onOpenShizuku
            }
        }
        ConditionRow(
            icon = Icons.Rounded.Build,
            title = "Shizuku",
            statusText = shizukuStatus,
            description = shizukuDesc,
            ready = shizukuReady,
            actionLabel = shizukuActionLabel,
            onAction = shizukuAction,
            actionEnabled = !repairing,
        )
        ConditionDivider()

        // ---- 通知使用权 ----
        val listenerReady = dashboard.listenerConnected
        val listenerStatus = when {
            dashboard.listenerConnected -> "已连接"
            dashboard.listenerEnabled -> "等待连接"
            else -> "未授权"
        }
        val listenerDesc = when {
            dashboard.listenerConnected -> "通知使用权已生效，ADeona 正在监听通知。"
            dashboard.listenerEnabled -> "通知使用权已开启。应用会自动请求系统重新连接监听服务；若仍显示断开，请到系统设置中关闭再开启一次通知使用权。"
            else -> "需要授予「通知使用权」。可在系统设置中开启，或使用下方「一键修复」通过 Shizuku 自动开启。"
        }
        val listenerActionLabel = when {
            dashboard.listenerConnected -> "通知设置"
            dashboard.listenerEnabled -> "去系统设置"
            else -> "去授权"
        }
        // 未连接时后台仍会定时尝试重绑；按钮直接打开系统通知使用权页，便于用户
        // 在系统/NMS 记住禁用时关闭再开启一次。仅刷新按钮无法解除这种禁用。
        val listenerAction: () -> Unit = onOpenNotificationSettings
        ConditionRow(
            icon = Icons.Rounded.NotificationsActive,
            title = "通知使用权",
            statusText = listenerStatus,
            description = listenerDesc,
            ready = listenerReady,
            actionLabel = listenerActionLabel,
            onAction = listenerAction,
            actionEnabled = !repairing,
        )
        ConditionDivider()

        // ---- AI 模型 ----
        val info = dashboard.modelInfo
        val modelReady = dashboard.modelReady || info?.ready == true
        val modelStatus = if (modelReady) "已就绪" else "未就绪"
        val modelDesc = when {
            modelReady && info != null -> "${info.name} ${info.version} · ${info.architecture}"
            modelReady -> "端侧 AI 模型已加载，可开始离线判断。"
            else -> "模型资产尚未加载完成。可直接重试；若仍未就绪，请确认安装包内的模型资产完整。"
        }
        ConditionRow(
            icon = Icons.Rounded.SmartToy,
            title = "AI 模型",
            statusText = modelStatus,
            description = modelDesc,
            ready = modelReady,
            actionLabel = if (modelReady) "运行状态" else "重试加载",
            onAction = onReloadModel,
            actionEnabled = !repairing,
        )
        ConditionDivider()

        // ---- 电池优化 ----
        val batteryReady = dashboard.batteryWhitelisted
        val batteryDesc = if (batteryReady) {
            "已加入电池优化白名单，系统不会轻易限制后台通知监听。"
        } else {
            "尚未加入电池优化白名单，部分系统可能在后台限制通知监听。"
        }
        ConditionRow(
            icon = Icons.Rounded.BatteryChargingFull,
            title = "电池优化",
            statusText = if (batteryReady) "已白名单" else "未加入",
            description = batteryDesc,
            ready = batteryReady,
            actionLabel = if (batteryReady) "系统设置" else "加入白名单",
            onAction = if (batteryReady) onOpenBatterySettings else onWhitelistBattery,
            actionEnabled = !repairing,
            showProgress = repairing && !batteryReady,
        )

        Spacer(Modifier.height(10.dp))
        Button(
            onClick = onRepairAll,
            enabled = !repairing,
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 52.dp),
            shape = RoundedCornerShape(16.dp),
            colors = androidx.compose.material3.ButtonDefaults.buttonColors(
                containerColor = MaterialTheme.colorScheme.primary,
                contentColor = MaterialTheme.colorScheme.onPrimary,
                disabledContainerColor = MaterialTheme.colorScheme.primaryContainer,
                disabledContentColor = MaterialTheme.colorScheme.onPrimaryContainer,
            ),
        ) {
            if (repairing) {
                CircularProgressIndicator(
                    modifier = Modifier.size(18.dp),
                    color = LocalContentColor.current,
                    strokeWidth = 2.dp,
                )
                Spacer(Modifier.width(10.dp))
                Text(text = "正在修复…", style = MaterialTheme.typography.labelLarge)
            } else {
                Icon(
                    imageVector = Icons.Rounded.Build,
                    contentDescription = null,
                    modifier = Modifier.size(18.dp),
                )
                Spacer(Modifier.width(8.dp))
                Text(text = "一键修复", style = MaterialTheme.typography.labelLarge)
            }
        }
        Spacer(Modifier.height(8.dp))
        Text(
            text = "通过 Shizuku 自动恢复通知权限、通知总开关、通知使用权、敏感通知权限，并加入电池优化白名单；完成后会重发常驻通知并刷新状态。保护运行期间每 60 秒检查一次，发现权限缺失会自动修复。",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (!shizukuReady) {
            Spacer(Modifier.height(6.dp))
            Text(
                text = "一键修复依赖 Shizuku 就绪，请先完成上方 Shizuku 步骤。",
                style = MaterialTheme.typography.labelSmall,
                color = brand.warning,
            )
        }
        Spacer(Modifier.height(4.dp))
        TextButton(
            onClick = onOpenBackgroundSettings,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(
                text = "清理内存后被杀？打开后台保活设置",
                style = MaterialTheme.typography.labelLarge,
            )
        }
    }
}

@Composable
private fun ConditionDivider() {
    HorizontalDivider(
        modifier = Modifier.padding(vertical = 2.dp),
        thickness = 1.dp,
        color = MaterialTheme.colorScheme.outlineVariant,
    )
}

@Composable
private fun ConditionRow(
    icon: ImageVector,
    title: String,
    statusText: String,
    description: String,
    ready: Boolean,
    actionLabel: String,
    onAction: () -> Unit,
    actionEnabled: Boolean = true,
    showProgress: Boolean = false,
) {
    val brand = LocalBrandColors.current
    val pillContainer = if (ready) brand.successContainer else brand.warningContainer
    val pillContent = if (ready) brand.onSuccessContainer else brand.onWarningContainer
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 10.dp),
        verticalAlignment = Alignment.Top,
    ) {
        Box(
            modifier = Modifier
                .size(36.dp)
                .clip(RoundedCornerShape(12.dp))
                .background(pillContainer),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = pillContent,
                modifier = Modifier.size(20.dp),
            )
        }
        Spacer(Modifier.width(12.dp))
        Column(modifier = Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleSmall,
                    color = MaterialTheme.colorScheme.onSurface,
                    modifier = Modifier.weight(1f),
                )
                Spacer(Modifier.width(8.dp))
                StatusPill(
                    text = statusText,
                    container = pillContainer,
                    content = pillContent,
                    icon = if (ready) Icons.Rounded.CheckCircle else Icons.Rounded.Error,
                )
            }
            Spacer(Modifier.height(2.dp))
            Text(
                text = description,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            TextButton(
                onClick = onAction,
                enabled = actionEnabled,
                modifier = Modifier
                    .align(Alignment.End)
                    .heightIn(min = 48.dp),
                contentPadding = PaddingValues(horizontal = 12.dp),
            ) {
                if (showProgress) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(16.dp),
                        color = LocalContentColor.current,
                        strokeWidth = 2.dp,
                    )
                    Spacer(Modifier.width(8.dp))
                }
                Text(text = actionLabel, style = MaterialTheme.typography.labelLarge)
            }
        }
    }
}

@Composable
private fun RecentBlocksCard(
    recent: List<HistoryItem>,
    onOpenHistory: () -> Unit,
) {
    AppCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                modifier = Modifier
                    .size(36.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.7f)),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.NotificationsOff,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.size(20.dp),
                )
            }
            Spacer(Modifier.width(10.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "最近拦截",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Text(
                    text = if (recent.isEmpty()) "最新的拦截记录会显示在这里" else "展示最近 ${minOf(recent.size, RECENT_LIMIT)} 条",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            TextButton(
                onClick = onOpenHistory,
                modifier = Modifier.heightIn(min = 48.dp),
                contentPadding = PaddingValues(horizontal = 8.dp),
            ) {
                Text(text = "全部记录", style = MaterialTheme.typography.labelLarge)
                Icon(
                    imageVector = Icons.Rounded.ChevronRight,
                    contentDescription = null,
                    modifier = Modifier.size(18.dp),
                )
            }
        }
        val items = recent.take(RECENT_LIMIT)
        if (items.isEmpty()) {
            EmptyState(
                icon = Icons.Rounded.Shield,
                title = "暂无拦截记录",
                description = "当 AI 识别到广告营销通知时会自动拦截，并显示在这里。\n也可以先到「实验室」里试一条文本。",
            )
        } else {
            Spacer(Modifier.height(4.dp))
            items.forEachIndexed { index, item ->
                if (index > 0) {
                    HorizontalDivider(
                        modifier = Modifier.padding(vertical = 2.dp),
                        thickness = 1.dp,
                        color = MaterialTheme.colorScheme.outlineVariant,
                    )
                }
                RecentBlockRow(item)
            }
        }
    }
}

@Composable
private fun RecentBlockRow(item: HistoryItem) {
    val appName = item.appLabel.ifBlank { item.packageName }
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 10.dp),
        verticalAlignment = Alignment.Top,
    ) {
        AppInitialBadge(label = appName)
        Spacer(Modifier.width(12.dp))
        Column(modifier = Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    text = appName,
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.primary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f, fill = false),
                )
                Spacer(Modifier.width(8.dp))
                Text(
                    text = formatTimestamp(item.timestamp),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                )
            }
            Spacer(Modifier.height(2.dp))
            Text(
                text = item.title.ifBlank { "（无标题）" },
                style = MaterialTheme.typography.titleSmall,
                color = if (item.title.isBlank()) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (item.text.isNotBlank()) {
                Spacer(Modifier.height(2.dp))
                Text(
                    text = item.text,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
        Spacer(Modifier.width(10.dp))
        ProbabilityBadge(probability = item.adProbability)
    }
}

@Composable
private fun QuickEntries(
    onOpenHistory: () -> Unit,
    onOpenLab: () -> Unit,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        ShortcutCard(
            icon = Icons.Rounded.History,
            title = "拦截记录",
            subtitle = "查看历史与反馈",
            onClick = onOpenHistory,
            modifier = Modifier.weight(1f),
        )
        ShortcutCard(
            icon = Icons.Rounded.Science,
            title = "实验室",
            subtitle = "离线测试模型判断",
            onClick = onOpenLab,
            modifier = Modifier.weight(1f),
        )
    }
}

@Composable
private fun ShortcutCard(
    icon: ImageVector,
    title: String,
    subtitle: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val shape = RoundedCornerShape(20.dp)
    Card(
        modifier = modifier
            .clip(shape)
            .clickable(role = Role.Button, onClick = onClick),
        shape = shape,
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surface,
            contentColor = MaterialTheme.colorScheme.onSurface,
        ),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(40.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(MaterialTheme.colorScheme.primaryContainer),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = icon,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.onPrimaryContainer,
                    modifier = Modifier.size(22.dp),
                )
            }
            Spacer(Modifier.height(10.dp))
            Text(
                text = title,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Spacer(Modifier.height(2.dp))
            Text(
                text = subtitle,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

private const val RECENT_LIMIT = 4
