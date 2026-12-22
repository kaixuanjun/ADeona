package com.adeona.app.ui.screens

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.CloudUpload
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.Error
import androidx.compose.material.icons.rounded.FileDownload
import androidx.compose.material.icons.rounded.FilterList
import androidx.compose.material.icons.rounded.Flag
import androidx.compose.material.icons.rounded.History
import androidx.compose.material.icons.rounded.MarkEmailRead
import androidx.compose.material.icons.rounded.Memory
import androidx.compose.material.icons.rounded.PersonAdd
import androidx.compose.material.icons.rounded.SaveAlt
import androidx.compose.material.icons.rounded.ThumbDown
import androidx.compose.material.icons.rounded.ThumbUp
import androidx.compose.material.icons.rounded.Undo
import androidx.compose.material.icons.rounded.VerifiedUser
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.adeona.app.core.model.AppSettings
import com.adeona.app.core.model.FeedbackLabel
import com.adeona.app.core.model.HistoryItem
import com.adeona.app.core.model.MissedDocumentState
import com.adeona.app.core.model.PassedNotification
import com.adeona.app.core.policy.NotificationPolicy
import com.adeona.app.ui.components.AppCard
import com.adeona.app.ui.components.AppInitialBadge
import com.adeona.app.ui.components.CardHeader
import com.adeona.app.ui.components.EmptyState
import com.adeona.app.ui.components.ProbabilityBadge
import com.adeona.app.ui.components.StatusPill
import com.adeona.app.ui.theme.LocalBrandColors
import com.adeona.app.ui.util.ExternalFlowGuard
import com.adeona.app.ui.util.TrainingDocCounts
import com.adeona.app.ui.util.formatPercent
import com.adeona.app.ui.util.formatTimestamp
import com.adeona.app.ui.util.limitUploaderInput
import com.adeona.app.ui.util.summarizeTrainingDocument
import com.adeona.app.ui.util.trainingDocSubtitle
import com.adeona.app.ui.util.uploaderDisplayName
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** 记录页一级列表切换：已拦截 / 未拦截（AI 放行）。 */
private enum class HistoryListTab(val label: String) {
    BLOCKED("已拦截"),
    PASSED("未拦截"),
}

/** 记录页「已拦截」子筛选：全部 / 未反馈 / 误拦。 */
private enum class HistoryFilter(val label: String) {
    ALL("全部"),
    UNREVIEWED("未反馈"),
    FALSE_POSITIVE("误拦");

    fun matches(item: HistoryItem): Boolean = when (this) {
        ALL -> true
        UNREVIEWED -> item.feedback == FeedbackLabel.NONE
        FALSE_POSITIVE -> item.feedback == FeedbackLabel.FALSE_POSITIVE
    }
}

/**
 * 记录页：
 * - 一级切换「已拦截 N / 未拦截 N」；已拦截保留筛选、准确/误拦反馈、误拦后信任发送方与清空二次确认；
 * - 未拦截列出 AI 最近放行的通知，可标记为漏拦（标记即写入本机训练记录文档）；
 * - 顶部「训练记录文档」卡片显示三类已标记样本计数（漏拦 / 误拦 / 准确），
 *   可经系统保存面板「导出并清空」，也可在二次确认弹窗中「一键反馈」仅上传已标记的消息
 *   （未标记的消息不进入文档、不上传，软件也绝不会自动上传任何数据）；
 * - 已拦截记录标记「准确 / 误拦」后同样进入训练记录文档，并可「恢复到未标记」从文档移除。
 */
@Composable
fun HistoryScreen(
    history: List<HistoryItem>,
    passed: List<PassedNotification>,
    missed: MissedDocumentState,
    settings: AppSettings,
    onFeedback: (Long, FeedbackLabel) -> Unit,
    onTrustSender: (String) -> Unit,
    onClearHistory: () -> Unit,
    onMarkMissed: (Long, Boolean) -> Unit,
    onExportMissed: (android.net.Uri) -> Unit,
    modifier: Modifier = Modifier,
    exportingMissed: Boolean = false,
    uploadingMissed: Boolean = false,
    missedUploadError: String? = null,
    onUploadMissed: (String) -> Unit = {},
    onDismissMissedUploadError: () -> Unit = {},
) {
    var listTab by rememberSaveable { mutableStateOf(HistoryListTab.BLOCKED) }
    var filter by rememberSaveable { mutableStateOf(HistoryFilter.ALL) }
    var showClearDialog by rememberSaveable { mutableStateOf(false) }
    var showUploadDialog by rememberSaveable { mutableStateOf(false) }
    var uploaderInput by rememberSaveable { mutableStateOf("") }
    var uploaderFocused by remember { mutableStateOf(false) }

    // 训练记录文档三类样本计数（漏拦 / 误拦 / 准确）；仅用于展示，真实数据以核心层文档状态为准。
    val docCounts = remember(history, missed) { summarizeTrainingDocument(history, missed) }

    // 上传成功后 ViewModel 会清空训练记录文档（count == 0），此时自动关闭弹窗并清理输入。
    LaunchedEffect(missed.count, showUploadDialog, uploadingMissed) {
        if (showUploadDialog && missed.count == 0 && !uploadingMissed) {
            showUploadDialog = false
            uploaderInput = ""
            uploaderFocused = false
            onDismissMissedUploadError()
        }
    }

    // 系统文件保存面板（SAF）：用户选定位置后才回调 uri；取消时不产生任何操作。
    // 用 application/octet-stream 而不是 text/plain：与 .jsonl 后缀匹配，避免 DocumentsUI 追加 .txt（QA-G02）。
    val createMissedDocumentLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.CreateDocument("application/octet-stream"),
    ) { uri ->
        ExternalFlowGuard.end()
        if (uri != null) onExportMissed(uri)
    }

    val filtered = remember(history, filter) { history.filter(filter::matches) }
    val trustedLookup = remember(settings.trustedSenders) {
        settings.trustedSenders.map(NotificationPolicy::normalizeSender).toSet()
    }

    LazyColumn(
        modifier = modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item(key = "header") {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "拦截记录",
                        style = MaterialTheme.typography.headlineSmall,
                        color = MaterialTheme.colorScheme.onBackground,
                    )
                    Spacer(Modifier.height(2.dp))
                    Text(
                        text = "已拦截 ${history.size} 条 · 未拦截 ${passed.size} 条，全部保存在本机",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                if (listTab == HistoryListTab.BLOCKED) {
                    Spacer(Modifier.width(8.dp))
                    OutlinedButton(
                        onClick = { showClearDialog = true },
                        enabled = history.isNotEmpty(),
                        modifier = Modifier.heightIn(min = 48.dp),
                        contentPadding = PaddingValues(horizontal = 12.dp),
                        shape = RoundedCornerShape(14.dp),
                        colors = ButtonDefaults.outlinedButtonColors(
                            contentColor = MaterialTheme.colorScheme.error,
                            disabledContentColor = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.5f),
                        ),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.DeleteOutline,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(Modifier.width(4.dp))
                        Text(text = "清空", style = MaterialTheme.typography.labelLarge)
                    }
                }
            }
        }

        item(key = "list-tabs") {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                HistoryListTab.entries.forEach { tab ->
                    val selected = tab == listTab
                    val count = when (tab) {
                        HistoryListTab.BLOCKED -> history.size
                        HistoryListTab.PASSED -> passed.size
                    }
                    FilterChip(
                        selected = selected,
                        onClick = { listTab = tab },
                        label = { Text(text = "${tab.label} $count") },
                        leadingIcon = if (selected) {
                            {
                                Icon(
                                    imageVector = Icons.Rounded.Check,
                                    contentDescription = null,
                                    modifier = Modifier.size(16.dp),
                                )
                            }
                        } else {
                            null
                        },
                        modifier = Modifier.heightIn(min = 48.dp),
                        shape = RoundedCornerShape(50),
                        colors = FilterChipDefaults.filterChipColors(
                            containerColor = MaterialTheme.colorScheme.surface,
                            labelColor = MaterialTheme.colorScheme.onSurfaceVariant,
                            iconColor = MaterialTheme.colorScheme.onSurfaceVariant,
                            selectedContainerColor = MaterialTheme.colorScheme.primary,
                            selectedLabelColor = MaterialTheme.colorScheme.onPrimary,
                            selectedLeadingIconColor = MaterialTheme.colorScheme.onPrimary,
                        ),
                    )
                }
            }
        }

        item(key = "missed-doc") {
            MissedDocumentCard(
                counts = docCounts,
                exporting = exportingMissed,
                uploading = uploadingMissed,
                onExportClick = {
                    // 系统文件保存面板展示期间保留当前任务，否则 Activity 被移除时该 uri 回调会丢失。
                    ExternalFlowGuard.begin()
                    runCatching { createMissedDocumentLauncher.launch(missedDocumentFileName()) }
                        .onFailure { ExternalFlowGuard.end() }
                },
                onUploadClick = {
                    uploaderInput = ""
                    uploaderFocused = false
                    onDismissMissedUploadError()
                    showUploadDialog = true
                },
            )
        }

        when (listTab) {
            HistoryListTab.BLOCKED -> {
                item(key = "filters") {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        HistoryFilter.entries.forEach { entry ->
                            val selected = entry == filter
                            val count = remember(history, entry) { history.count(entry::matches) }
                            FilterChip(
                                selected = selected,
                                onClick = { filter = entry },
                                label = { Text(text = "${entry.label} $count") },
                                leadingIcon = if (selected) {
                                    {
                                        Icon(
                                            imageVector = Icons.Rounded.Check,
                                            contentDescription = null,
                                            modifier = Modifier.size(16.dp),
                                        )
                                    }
                                } else {
                                    null
                                },
                                modifier = Modifier.heightIn(min = 48.dp),
                                shape = RoundedCornerShape(50),
                                colors = FilterChipDefaults.filterChipColors(
                                    containerColor = MaterialTheme.colorScheme.surface,
                                    labelColor = MaterialTheme.colorScheme.onSurfaceVariant,
                                    iconColor = MaterialTheme.colorScheme.onSurfaceVariant,
                                    selectedContainerColor = MaterialTheme.colorScheme.primaryContainer,
                                    selectedLabelColor = MaterialTheme.colorScheme.onPrimaryContainer,
                                    selectedLeadingIconColor = MaterialTheme.colorScheme.onPrimaryContainer,
                                ),
                            )
                        }
                    }
                }

                when {
                    history.isEmpty() -> item(key = "empty") {
                        AppCard {
                            EmptyState(
                                icon = Icons.Rounded.History,
                                title = "还没有拦截记录",
                                description = "当 AI 识别到广告营销通知时会自动拦截，并在「记录」中展示。\n也可以先到「实验室」里试一条文本。",
                            )
                        }
                    }

                    filtered.isEmpty() -> item(key = "filtered-empty") {
                        AppCard {
                            EmptyState(
                                icon = Icons.Rounded.FilterList,
                                title = "没有符合条件的记录",
                                description = "当前筛选：${filter.label}",
                            )
                            TextButton(
                                onClick = { filter = HistoryFilter.ALL },
                                modifier = Modifier
                                    .align(Alignment.CenterHorizontally)
                                    .heightIn(min = 48.dp),
                            ) {
                                Text(text = "查看全部记录", style = MaterialTheme.typography.labelLarge)
                            }
                        }
                    }

                    else -> items(
                        items = filtered,
                        key = { it.id },
                    ) { item ->
                        HistoryCard(
                            item = item,
                            senderTrusted = item.title.isNotBlank() && NotificationPolicy.normalizeSender(item.title) in trustedLookup,
                            onFeedback = { label -> onFeedback(item.id, label) },
                            onTrustSender = { onTrustSender(item.title) },
                        )
                    }
                }
            }

            HistoryListTab.PASSED -> {
                if (passed.isEmpty()) {
                    item(key = "passed-empty") {
                        AppCard {
                            EmptyState(
                                icon = Icons.Rounded.MarkEmailRead,
                                title = "还没有放行的通知",
                                description = "AI 放行的通知会出现在这里；被白名单/信任发送方直接跳过的通知不在其中。",
                            )
                        }
                    }
                } else {
                    items(
                        items = passed,
                        key = { "passed-${it.id}" },
                    ) { item ->
                        val marked = item.id in missed.markedIds
                        PassedNotificationCard(
                            item = item,
                            marked = marked,
                            onToggleMissed = { onMarkMissed(item.id, !marked) },
                        )
                    }
                }
            }
        }
    }

    if (showClearDialog) {
        AlertDialog(
            onDismissRequest = { showClearDialog = false },
            icon = {
                Icon(
                    imageVector = Icons.Rounded.DeleteOutline,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.error,
                )
            },
            title = { Text(text = "清空拦截记录？") },
            text = {
                Text(
                    text = "将永久删除本机保存的 ${history.size} 条已拦截记录、${passed.size} 条未拦截（AI 放行）记录以及已提交的反馈；已标记的训练记录文档会保留。此操作不可撤销。",
                    style = MaterialTheme.typography.bodyMedium,
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        showClearDialog = false
                        onClearHistory()
                    },
                    modifier = Modifier.heightIn(min = 48.dp),
                    colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.error),
                ) {
                    Text(text = "清空记录", style = MaterialTheme.typography.labelLarge)
                }
            },
            dismissButton = {
                TextButton(
                    onClick = { showClearDialog = false },
                    modifier = Modifier.heightIn(min = 48.dp),
                ) {
                    Text(text = "取消", style = MaterialTheme.typography.labelLarge)
                }
            },
        )
    }

    if (showUploadDialog) {
        UploadMissedDialog(
            count = missed.count,
            uploaderInput = uploaderInput,
            onUploaderInputChange = { uploaderInput = it },
            uploaderFocused = uploaderFocused,
            onUploaderFocusChange = { uploaderFocused = it },
            uploading = uploadingMissed,
            error = missedUploadError,
            onConfirm = { onUploadMissed(uploaderInput) },
            onDismiss = {
                if (!uploadingMissed) {
                    showUploadDialog = false
                    uploaderInput = ""
                    uploaderFocused = false
                    onDismissMissedUploadError()
                }
            },
        )
    }
}

/**
 * 生成训练记录文档的建议文件名：adeona_missed_yyyyMMdd_HHmmss.jsonl（点击导出时生成）。
 * 文件名前缀保持不变，与文档/QA 报告中的既有描述兼容；文档内容已包含漏拦 / 误拦 / 准确三类样本。
 */
private fun missedDocumentFileName(): String {
    val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
    return "adeona_missed_$stamp.jsonl"
}

/**
 * 训练记录文档卡片：显示三类已标记样本计数（漏拦 / 误拦 / 准确）与待导出总数；
 * 说明“在未拦截标漏拦、在已拦截标准确/误拦即写入本机待导出文档；导出/上传成功后原文档清空开始新一轮”。
 * 「导出并清空」与「一键反馈」并排（FlowRow 在大字体下自动换行，不截断按钮文字）。
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun MissedDocumentCard(
    counts: TrainingDocCounts,
    exporting: Boolean,
    uploading: Boolean,
    onExportClick: () -> Unit,
    onUploadClick: () -> Unit,
) {
    AppCard {
        CardHeader(
            icon = Icons.Rounded.SaveAlt,
            title = "训练记录文档",
            subtitle = trainingDocSubtitle(counts),
        )
        Spacer(Modifier.height(10.dp))
        Text(
            text = "在「未拦截」列表里标记漏拦、在「已拦截」列表里标记「准确」或「误拦」，消息就会立即写入本机待导出文档。你可以「导出并清空」保存到本机文件，也可以「一键反馈」在确认后仅上传已标记的消息；未标记的消息不会进入文档、不会上传，软件也绝不会自动上传任何数据。导出或上传成功后原文档清空，开始新一轮记录。",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(12.dp))
        FlowRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Button(
                onClick = onExportClick,
                enabled = !counts.isEmpty && !exporting && !uploading,
                modifier = Modifier.heightIn(min = 48.dp),
                shape = RoundedCornerShape(14.dp),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
            ) {
                if (exporting) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(18.dp),
                        strokeWidth = 2.dp,
                        color = LocalContentColor.current,
                    )
                } else {
                    Icon(
                        imageVector = Icons.Rounded.FileDownload,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                    )
                }
                Spacer(Modifier.width(8.dp))
                Text(
                    text = if (exporting) "正在导出…" else "导出并清空",
                    style = MaterialTheme.typography.labelLarge,
                )
            }
            OutlinedButton(
                onClick = onUploadClick,
                enabled = !counts.isEmpty && !uploading && !exporting,
                modifier = Modifier.heightIn(min = 48.dp),
                shape = RoundedCornerShape(14.dp),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
            ) {
                if (uploading) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(18.dp),
                        strokeWidth = 2.dp,
                        color = LocalContentColor.current,
                    )
                } else {
                    Icon(
                        imageVector = Icons.Rounded.CloudUpload,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                    )
                }
                Spacer(Modifier.width(8.dp))
                Text(
                    text = if (uploading) "正在上传…" else "一键反馈",
                    style = MaterialTheme.typography.labelLarge,
                )
            }
        }
        if (counts.isEmpty) {
            Spacer(Modifier.height(8.dp))
            Text(
                text = "先在「未拦截」标记漏拦，或在「已拦截」标记「准确 / 误拦」，才有可导出或反馈的内容。",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

/**
 * 「一键反馈」二次确认弹窗：明确告知仅上传已标记的漏拦 / 误拦 / 准确三类消息，
 * 未标记的消息不上传、软件绝不自动上传；上传人留空则匿名（灰色 placeholder）。
 * 上传进行中不可关闭、不可重复提交。
 */
@Composable
private fun UploadMissedDialog(
    count: Int,
    uploaderInput: String,
    onUploaderInputChange: (String) -> Unit,
    uploaderFocused: Boolean,
    onUploaderFocusChange: (Boolean) -> Unit,
    uploading: Boolean,
    error: String?,
    onConfirm: () -> Unit,
    onDismiss: () -> Unit,
) {
    val display = uploaderDisplayName(uploaderInput, uploaderFocused)
    AlertDialog(
        onDismissRequest = { if (!uploading) onDismiss() },
        icon = {
            Icon(
                imageVector = Icons.Rounded.CloudUpload,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
            )
        },
        title = { Text(text = "一键反馈") },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Text(
                    text = "将上传已标记为漏拦、误拦或准确的 $count 条消息，用于帮助 ADeona 训练和更新模型。请确认这些标记都是你愿意分享的数据；未标记的消息不会上传，软件也绝不会自动上传任何数据。",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                OutlinedTextField(
                    value = uploaderInput,
                    onValueChange = { onUploaderInputChange(limitUploaderInput(it)) },
                    modifier = Modifier
                        .fillMaxWidth()
                        .onFocusChanged { onUploaderFocusChange(it.isFocused) },
                    enabled = !uploading,
                    singleLine = true,
                    label = { Text(text = "上传人（选填）") },
                    placeholder = {
                        // 留空即匿名：未输入时显示灰色“匿名”占位，按焦点调整灰阶。
                        Text(
                            text = "匿名",
                            color = MaterialTheme.colorScheme.onSurfaceVariant.copy(
                                alpha = if (uploaderFocused) 0.45f else 0.72f,
                            ),
                        )
                    },
                    supportingText = {
                        Text(
                            text = "留空将匿名上传；填写昵称后会出现在模型更新感谢名单中",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    },
                )
                Text(
                    text = "将以上传人「${display.text}」上传 $count 条已标记消息",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                if (!error.isNullOrBlank()) {
                    Text(
                        text = error,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.error,
                    )
                }
                if (uploading) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                        Spacer(Modifier.width(8.dp))
                        Text(
                            text = "正在上传…",
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = onConfirm,
                enabled = count > 0 && !uploading,
                modifier = Modifier.heightIn(min = 48.dp),
                shape = RoundedCornerShape(14.dp),
            ) {
                if (uploading) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(18.dp),
                        strokeWidth = 2.dp,
                        color = LocalContentColor.current,
                    )
                    Spacer(Modifier.width(8.dp))
                }
                Text(
                    text = if (uploading) "正在上传…" else "同意并上传",
                    style = MaterialTheme.typography.labelLarge,
                )
            }
        },
        dismissButton = {
            TextButton(
                onClick = onDismiss,
                enabled = !uploading,
                modifier = Modifier.heightIn(min = 48.dp),
            ) {
                Text(text = "取消", style = MaterialTheme.typography.labelLarge)
            }
        },
    )
}

/**
 * 未拦截（AI 放行）通知卡片：应用徽标、应用名、广告概率、时间、标题/正文、模型版本与“漏拦”标记。
 */
@Composable
private fun PassedNotificationCard(
    item: PassedNotification,
    marked: Boolean,
    onToggleMissed: () -> Unit,
) {
    val appName = item.appLabel.ifBlank { item.packageName }

    AppCard {
        Row(verticalAlignment = Alignment.Top) {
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
                    StatusPill(
                        text = "广告概率 ${formatPercent(item.adProbability)}",
                        container = MaterialTheme.colorScheme.secondaryContainer,
                        content = MaterialTheme.colorScheme.onSecondaryContainer,
                        modifier = Modifier.semantics {
                            contentDescription =
                                "当时广告概率 ${formatPercent(item.adProbability)}，未达到拦截阈值"
                        },
                    )
                }
                Spacer(Modifier.height(2.dp))
                Text(
                    text = formatTimestamp(item.timestamp),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        Spacer(Modifier.height(10.dp))
        Text(
            text = item.title.ifBlank { "（无标题）" },
            style = MaterialTheme.typography.titleMedium,
            color = if (item.title.isBlank()) {
                MaterialTheme.colorScheme.onSurfaceVariant
            } else {
                MaterialTheme.colorScheme.onSurface
            },
        )
        if (item.text.isNotBlank()) {
            Spacer(Modifier.height(4.dp))
            Text(
                text = item.text,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 6,
                overflow = TextOverflow.Ellipsis,
            )
        }
        Spacer(Modifier.height(10.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(
                imageVector = Icons.Rounded.Memory,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.size(14.dp),
            )
            Spacer(Modifier.width(4.dp))
            Text(
                text = "模型 ${item.modelVersion.ifBlank { "—" }}",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Spacer(Modifier.height(10.dp))
        if (marked) {
            StatusPill(
                text = "已记为漏拦 · 已写入待导出文档",
                container = MaterialTheme.colorScheme.primaryContainer,
                content = MaterialTheme.colorScheme.onPrimaryContainer,
                icon = Icons.Rounded.CheckCircle,
            )
            Spacer(Modifier.height(8.dp))
        }
        FeedbackButton(
            label = if (marked) "恢复到未标记" else "标记为漏拦",
            selected = marked,
            selectedContainer = MaterialTheme.colorScheme.primaryContainer,
            selectedContent = MaterialTheme.colorScheme.onPrimaryContainer,
            unselectedContent = MaterialTheme.colorScheme.primary,
            icon = if (marked) Icons.Rounded.Undo else Icons.Rounded.Flag,
            onClick = onToggleMissed,
            modifier = Modifier
                .fillMaxWidth()
                .semantics {
                    stateDescription = if (marked) "已标记为漏拦，可恢复到未标记" else "未标记为漏拦"
                },
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun HistoryCard(
    item: HistoryItem,
    senderTrusted: Boolean,
    onFeedback: (FeedbackLabel) -> Unit,
    onTrustSender: () -> Unit,
) {
    val brand = LocalBrandColors.current
    val appName = item.appLabel.ifBlank { item.packageName }
    val isCorrect = item.feedback == FeedbackLabel.CORRECT
    val isFalsePositive = item.feedback == FeedbackLabel.FALSE_POSITIVE

    AppCard {
        Row(verticalAlignment = Alignment.Top) {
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
                    ProbabilityBadge(probability = item.adProbability)
                }
                Spacer(Modifier.height(2.dp))
                Text(
                    text = formatTimestamp(item.timestamp),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        Spacer(Modifier.height(10.dp))
        Text(
            text = item.title.ifBlank { "（无标题）" },
            style = MaterialTheme.typography.titleMedium,
            color = if (item.title.isBlank()) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface,
        )
        if (item.text.isNotBlank()) {
            Spacer(Modifier.height(4.dp))
            Text(
                text = item.text,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 6,
                overflow = TextOverflow.Ellipsis,
            )
        }
        Spacer(Modifier.height(10.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(
                imageVector = Icons.Rounded.Memory,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.size(14.dp),
            )
            Spacer(Modifier.width(4.dp))
            Text(
                text = "模型 ${item.modelVersion.ifBlank { "—" }}",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        if (isCorrect || isFalsePositive) {
            Spacer(Modifier.height(6.dp))
            // 已标记状态 + 明确的「恢复到未标记」按钮：点击即把该条样本从训练记录文档移除并重置为未标记。
            FlowRow(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                if (isCorrect) {
                    StatusPill(
                        text = "已加入训练文档 · 准确",
                        container = brand.successContainer,
                        content = brand.onSuccessContainer,
                        icon = Icons.Rounded.CheckCircle,
                    )
                } else {
                    StatusPill(
                        text = "已加入训练文档 · 误拦",
                        container = MaterialTheme.colorScheme.errorContainer,
                        content = MaterialTheme.colorScheme.onErrorContainer,
                        icon = Icons.Rounded.Error,
                    )
                }
                TextButton(
                    onClick = { onFeedback(FeedbackLabel.NONE) },
                    modifier = Modifier.heightIn(min = 48.dp),
                    contentPadding = PaddingValues(horizontal = 10.dp),
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Undo,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                    )
                    Spacer(Modifier.width(4.dp))
                    Text(text = "恢复到未标记", style = MaterialTheme.typography.labelLarge)
                }
            }
        }
        Spacer(Modifier.height(10.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            FeedbackButton(
                label = "准确",
                selected = isCorrect,
                selectedContainer = brand.success,
                selectedContent = brand.onSuccess,
                unselectedContent = MaterialTheme.colorScheme.primary,
                icon = Icons.Rounded.ThumbUp,
                onClick = { if (!isCorrect) onFeedback(FeedbackLabel.CORRECT) },
                modifier = Modifier.weight(1f),
            )
            FeedbackButton(
                label = "误拦",
                selected = isFalsePositive,
                selectedContainer = MaterialTheme.colorScheme.errorContainer,
                selectedContent = MaterialTheme.colorScheme.onErrorContainer,
                unselectedContent = MaterialTheme.colorScheme.error,
                icon = Icons.Rounded.ThumbDown,
                onClick = { if (!isFalsePositive) onFeedback(FeedbackLabel.FALSE_POSITIVE) },
                modifier = Modifier.weight(1f),
            )
        }
        if (isFalsePositive && item.title.isNotBlank()) {
            Spacer(Modifier.height(4.dp))
            if (senderTrusted) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        imageVector = Icons.Rounded.VerifiedUser,
                        contentDescription = null,
                        tint = brand.success,
                        modifier = Modifier.size(18.dp),
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(
                        text = "已信任此发送方，后续通知将直接放行",
                        style = MaterialTheme.typography.labelMedium,
                        color = brand.success,
                        modifier = Modifier.weight(1f),
                    )
                }
            } else {
                TextButton(
                    onClick = onTrustSender,
                    modifier = Modifier
                        .align(Alignment.End)
                        .heightIn(min = 48.dp),
                    contentPadding = PaddingValues(horizontal = 12.dp),
                ) {
                    Icon(
                        imageVector = Icons.Rounded.PersonAdd,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(text = "信任此发送方", style = MaterialTheme.typography.labelLarge)
                }
            }
        }
    }
}

@Composable
private fun FeedbackButton(
    label: String,
    selected: Boolean,
    selectedContainer: Color,
    selectedContent: Color,
    unselectedContent: Color,
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val shape = RoundedCornerShape(14.dp)
    if (selected) {
        Button(
            onClick = onClick,
            modifier = modifier.heightIn(min = 48.dp),
            shape = shape,
            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
            colors = ButtonDefaults.buttonColors(
                containerColor = selectedContainer,
                contentColor = selectedContent,
            ),
        ) {
            Icon(imageVector = icon, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(6.dp))
            Text(text = label, style = MaterialTheme.typography.labelLarge)
        }
    } else {
        OutlinedButton(
            onClick = onClick,
            modifier = modifier.heightIn(min = 48.dp),
            shape = shape,
            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = unselectedContent),
        ) {
            Icon(imageVector = icon, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(6.dp))
            Text(text = label, style = MaterialTheme.typography.labelLarge)
        }
    }
}
