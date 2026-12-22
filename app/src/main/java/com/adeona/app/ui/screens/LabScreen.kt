package com.adeona.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Block
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Memory
import androidx.compose.material.icons.rounded.QueryStats
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.SmartToy
import androidx.compose.material.icons.automirrored.rounded.TextSnippet
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import com.adeona.app.core.model.ClassificationResult
import com.adeona.app.core.model.ModelInfo
import com.adeona.app.ui.LabUiState
import com.adeona.app.ui.components.AppCard
import com.adeona.app.ui.components.CardHeader
import com.adeona.app.ui.components.EmptyState
import com.adeona.app.ui.components.StatusPill
import com.adeona.app.ui.theme.LocalBrandColors
import com.adeona.app.ui.util.formatMetricRate
import com.adeona.app.ui.util.formatSizeMb
import java.util.Locale
import kotlin.math.roundToInt

/** 示例文本：普通短信 / 验证码 / 广告短信 / 应用营销 / 含促销词的私人对话 / 英文广告。 */
private data class LabExample(val label: String, val text: String)

private val LAB_EXAMPLES = listOf(
    LabExample(
        label = "普通短信",
        text = "妈，我今晚七点左右到家，不用等我吃饭，路上注意安全。",
    ),
    LabExample(
        label = "验证码",
        text = "【某银行】您的验证码是 482913，5 分钟内有效，请勿泄露给他人。",
    ),
    LabExample(
        label = "广告短信",
        text = "【极速购物】双十二狂欢开启！全场低至三折，满 299 减 100，回复 TD 退订。",
    ),
    LabExample(
        label = "应用营销",
        text = "您已连续签到 7 天，今日限时领取专属优惠券，新用户首单立减 20 元，点击立即查看。",
    ),
    LabExample(
        label = "含促销词的私人对话",
        text = "周末超市满减活动开始了，你要不要一起去买点水果？顺便帮我带一箱牛奶。",
    ),
    LabExample(
        label = "英文广告",
        text = "FLASH SALE! 50% OFF everything for the next 24 hours. Limited stock, shop now and save big!",
    ),
)

/**
 * 实验室：多行输入 + 示例 Chips + 离线判断；展示判断结果与端侧模型信息/评测指标。
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LabScreen(
    labState: LabUiState,
    modelInfo: ModelInfo?,
    modelReady: Boolean,
    threshold: Float,
    onInputChange: (String) -> Unit,
    onClassify: () -> Unit,
    onReloadModel: () -> Unit,
    modifier: Modifier = Modifier,
) {
    LazyColumn(
        modifier = modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        item(key = "header") {
            Column(modifier = Modifier.fillMaxWidth()) {
                Text(
                    text = "实验室",
                    style = MaterialTheme.typography.headlineSmall,
                    color = MaterialTheme.colorScheme.onBackground,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    text = "不发送任何数据到网络，直接调用端侧模型判断一段文本",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        item(key = "input") {
            AppCard {
                CardHeader(
                    icon = Icons.AutoMirrored.Rounded.TextSnippet,
                    title = "测试通知文本",
                    subtitle = "粘贴或输入一条通知的标题与正文",
                )
                Spacer(Modifier.height(12.dp))
                OutlinedTextField(
                    value = labState.input,
                    onValueChange = onInputChange,
                    modifier = Modifier.fillMaxWidth(),
                    enabled = !labState.loading,
                    label = { Text(text = "通知文本") },
                    placeholder = { Text(text = "例如：【XX商城】年中大促，全场五折…") },
                    minLines = 4,
                    maxLines = 8,
                    isError = labState.error != null,
                    shape = RoundedCornerShape(16.dp),
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Default),
                    supportingText = {
                        Text(
                            text = labState.error ?: "${labState.input.length} 字 · 文本仅在本机推理",
                            color = if (labState.error != null) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    },
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = MaterialTheme.colorScheme.primary,
                        unfocusedBorderColor = MaterialTheme.colorScheme.outline.copy(alpha = 0.7f),
                        focusedContainerColor = MaterialTheme.colorScheme.surface,
                        unfocusedContainerColor = MaterialTheme.colorScheme.surface,
                        disabledContainerColor = MaterialTheme.colorScheme.surface,
                        disabledBorderColor = MaterialTheme.colorScheme.outlineVariant,
                        disabledTextColor = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.7f),
                        cursorColor = MaterialTheme.colorScheme.primary,
                        focusedLabelColor = MaterialTheme.colorScheme.primary,
                        unfocusedLabelColor = MaterialTheme.colorScheme.onSurfaceVariant,
                    ),
                )
                Spacer(Modifier.height(6.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "示例文本",
                            style = MaterialTheme.typography.titleSmall,
                            color = MaterialTheme.colorScheme.onSurface,
                        )
                        Text(
                            text = "点击任意示例即填入输入框",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    if (labState.input.isNotEmpty() && !labState.loading) {
                        TextButton(
                            onClick = { onInputChange("") },
                            modifier = Modifier.heightIn(min = 48.dp),
                            contentPadding = PaddingValues(horizontal = 10.dp),
                        ) {
                            Text(text = "清空输入", style = MaterialTheme.typography.labelLarge)
                        }
                    }
                }
                Spacer(Modifier.height(4.dp))
                FlowRow(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(0.dp),
                ) {
                    LAB_EXAMPLES.forEach { example ->
                        val selected = labState.input == example.text
                        FilterChip(
                            selected = selected,
                            onClick = { if (!labState.loading) onInputChange(example.text) },
                            enabled = !labState.loading,
                            label = { Text(text = example.label) },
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
                                containerColor = MaterialTheme.colorScheme.surfaceVariant,
                                labelColor = MaterialTheme.colorScheme.onSurfaceVariant,
                                iconColor = MaterialTheme.colorScheme.onSurfaceVariant,
                                selectedContainerColor = MaterialTheme.colorScheme.primaryContainer,
                                selectedLabelColor = MaterialTheme.colorScheme.onPrimaryContainer,
                                selectedLeadingIconColor = MaterialTheme.colorScheme.onPrimaryContainer,
                            ),
                        )
                    }
                }
                Spacer(Modifier.height(14.dp))
                Button(
                    onClick = onClassify,
                    enabled = !labState.loading,
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 54.dp),
                    shape = RoundedCornerShape(16.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.primary,
                        contentColor = MaterialTheme.colorScheme.onPrimary,
                        disabledContainerColor = MaterialTheme.colorScheme.primaryContainer,
                        disabledContentColor = MaterialTheme.colorScheme.onPrimaryContainer,
                    ),
                ) {
                    if (labState.loading) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(20.dp),
                            color = LocalContentColor.current,
                            strokeWidth = 2.dp,
                        )
                        Spacer(Modifier.width(10.dp))
                        Text(text = "正在离线判断…", style = MaterialTheme.typography.labelLarge)
                    } else {
                        Icon(
                            imageVector = Icons.Rounded.AutoAwesome,
                            contentDescription = null,
                            modifier = Modifier.size(20.dp),
                        )
                        Spacer(Modifier.width(8.dp))
                        Text(text = "离线判断", style = MaterialTheme.typography.labelLarge)
                    }
                }
            }
        }

        item(key = "result-title") {
            Text(
                text = "判断结果",
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onBackground,
                modifier = Modifier.padding(start = 4.dp),
            )
        }

        item(key = "result") {
            AppCard {
                val result = labState.result
                when {
                    labState.loading -> {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(vertical = 18.dp),
                            horizontalAlignment = Alignment.CenterHorizontally,
                        ) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(32.dp),
                                strokeWidth = 3.dp,
                            )
                            Spacer(Modifier.height(12.dp))
                            Text(
                                text = "模型正在本机推理…",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }

                    result == null -> {
                        EmptyState(
                            icon = Icons.Rounded.QueryStats,
                            title = "等待测试",
                            description = "输入或选择示例文本后点击「离线判断」，结果会显示在这里。",
                        )
                    }

                    else -> {
                        LabResultContent(result = result, threshold = threshold)
                    }
                }
            }
        }

        item(key = "model") {
            ModelCard(
                modelInfo = modelInfo,
                modelReady = modelReady,
                onReloadModel = onReloadModel,
            )
        }
    }
}

@Composable
private fun LabResultContent(
    result: ClassificationResult,
    threshold: Float,
) {
    val brand = LocalBrandColors.current
    val probability = if (result.adProbability.isNaN()) 0f else result.adProbability.coerceIn(0f, 1f)
    val isAd = result.isAd
    val verdict = result.label.ifBlank { if (isAd) "广告营销" else "正常消息" }
    val verdictContainer = if (isAd) MaterialTheme.colorScheme.errorContainer else brand.successContainer
    val verdictContent = if (isAd) MaterialTheme.colorScheme.onErrorContainer else brand.onSuccessContainer
    val barColor = if (isAd) MaterialTheme.colorScheme.error else brand.success
    val safeThreshold = threshold.coerceIn(0f, 1f)
    val wouldBlock = probability >= safeThreshold

    Column(modifier = Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                modifier = Modifier
                    .size(44.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(verdictContainer),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = if (isAd) Icons.Rounded.Block else Icons.Rounded.CheckCircle,
                    contentDescription = null,
                    tint = verdictContent,
                    modifier = Modifier.size(24.dp),
                )
            }
            Spacer(Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "模型判定",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    text = verdict,
                    style = MaterialTheme.typography.headlineSmall,
                    fontWeight = FontWeight.Bold,
                    color = MaterialTheme.colorScheme.onSurface,
                )
            }
            Spacer(Modifier.width(8.dp))
            StatusPill(
                text = if (isAd) "广告营销" else "正常消息",
                container = verdictContainer,
                content = verdictContent,
                icon = if (isAd) Icons.Rounded.Block else Icons.Rounded.CheckCircle,
            )
        }

        Spacer(Modifier.height(16.dp))
        Row(verticalAlignment = Alignment.Bottom) {
            Text(
                text = "广告概率",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.weight(1f),
            )
            Text(
                text = "${(probability * 100f).roundToInt()}%",
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface,
            )
        }
        Spacer(Modifier.height(8.dp))
        LinearProgressIndicator(
            progress = { probability },
            modifier = Modifier
                .fillMaxWidth()
                .height(10.dp)
                .clip(RoundedCornerShape(50)),
            color = barColor,
            trackColor = MaterialTheme.colorScheme.surfaceVariant,
            strokeCap = StrokeCap.Round,
        )
        Spacer(Modifier.height(8.dp))
        Text(
            text = "当前阈值 ${String.format(Locale.US, "%.2f", safeThreshold)}：概率达到阈值时运行期会拦截，当前判断为「${if (wouldBlock) "会拦截" else "会放行"}」。",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        Spacer(Modifier.height(14.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            ResultMetaTile(
                label = "耗时",
                value = "${result.latencyMs} ms",
                modifier = Modifier.weight(1f),
            )
            ResultMetaTile(
                label = "模型版本",
                value = result.modelVersion.ifBlank { "—" },
                modifier = Modifier.weight(1f),
            )
        }
    }
}

@Composable
private fun ResultMetaTile(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.7f),
    ) {
        Column(modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp)) {
            Text(
                text = label,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(2.dp))
            Text(
                text = value,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface,
            )
        }
    }
}

@Composable
private fun ModelCard(
    modelInfo: ModelInfo?,
    modelReady: Boolean,
    onReloadModel: () -> Unit,
) {
    val brand = LocalBrandColors.current
    val effectiveReady = modelReady || modelInfo?.ready == true

    AppCard {
        CardHeader(
            icon = Icons.Rounded.Memory,
            title = "端侧模型",
            subtitle = "ONNX Runtime · 本机离线推理",
        )
        Spacer(Modifier.height(12.dp))

        if (modelInfo == null || !effectiveReady) {
            EmptyState(
                icon = Icons.Rounded.SmartToy,
                title = "模型未就绪",
                description = "模型资产尚未加载成功。可尝试重新加载；若仍未就绪，请确认安装包内的模型资产完整。",
                action = {
                    OutlinedButton(
                        onClick = onReloadModel,
                        modifier = Modifier.heightIn(min = 48.dp),
                        shape = RoundedCornerShape(14.dp),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Refresh,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(Modifier.width(6.dp))
                        Text(text = "重新加载模型", style = MaterialTheme.typography.labelLarge)
                    }
                },
            )
            return@AppCard
        }

        val info = modelInfo ?: return@AppCard
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = info.name.ifBlank { "未命名模型" },
                    style = MaterialTheme.typography.titleLarge,
                    fontWeight = FontWeight.Bold,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    text = "版本 ${info.version.ifBlank { "—" }}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Spacer(Modifier.width(8.dp))
            StatusPill(
                text = "已就绪",
                container = brand.successContainer,
                content = brand.onSuccessContainer,
                icon = Icons.Rounded.CheckCircle,
            )
        }
        Spacer(Modifier.height(12.dp))
        KeyValueRow(label = "架构", value = info.architecture.ifBlank { "—" })
        KeyValueRow(label = "量化", value = info.quantization.ifBlank { "—" })
        KeyValueRow(label = "资产大小", value = formatSizeMb(info.sizeBytes))
        KeyValueRow(label = "判定阈值", value = String.format(Locale.US, "%.2f", info.threshold))
        KeyValueRow(label = "词表 / 最大长度", value = "${info.vocabSize} / ${info.maxLength}")
        KeyValueRow(label = "输入类型", value = "CharText · 标题 + 正文")

        Spacer(Modifier.height(12.dp))
        Text(
            text = "评测指标",
            style = MaterialTheme.typography.titleSmall,
            color = MaterialTheme.colorScheme.onSurface,
        )
        Spacer(Modifier.height(8.dp))

        val metrics = info.metrics
        val fixedSpecs = listOf(
            MetricSpec("accuracy", "准确率"),
            MetricSpec("precision", "精确率"),
            MetricSpec("recall", "召回率"),
            MetricSpec("f1", "F1"),
            MetricSpec("macroF1", "宏平均 F1"),
            MetricSpec("falsePositiveRate", "误拦率"),
            MetricSpec("falseNegativeRate", "漏拦率"),
            MetricSpec("auc", "AUC"),
        )
        fixedSpecs.chunked(2).forEach { rowSpecs ->
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(IntrinsicSize.Min),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                rowSpecs.forEach { spec ->
                    MetricTile(
                        label = spec.label,
                        value = formatMetricRate(metrics[spec.key]),
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxHeight(),
                    )
                }
                if (rowSpecs.size == 1) {
                    Spacer(Modifier.weight(1f))
                }
            }
            Spacer(Modifier.height(10.dp))
        }

        val samples = metrics["testSamples"]
        Text(
            text = buildString {
                append("指标来自离线测试集")
                if (samples != null && !samples.isNaN()) {
                    append("（${samples.roundToInt()} 条样本）")
                }
                append("；模型阈值可在「设置」中调整。")
            },
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

private data class MetricSpec(val key: String, val label: String)

@Composable
private fun KeyValueRow(label: String, value: String) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 4.dp),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.weight(0.34f),
        )
        Spacer(Modifier.width(12.dp))
        Text(
            text = value,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.weight(0.66f),
        )
    }
}

@Composable
private fun MetricTile(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f),
    ) {
        Column(modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp)) {
            Text(
                text = label,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(2.dp))
            Text(
                text = value,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface,
            )
        }
    }
}
